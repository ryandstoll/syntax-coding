import Foundation
import CloudKit
import CryptoKit

struct SyntaxCloudAccountChanged: LocalizedError {
    var errorDescription: String? { "This Mac’s iCloud account changed. Sync is paused to keep workspaces separate. Sign back in to the account that connected this workspace." }
}
/// Immutable content-addressed packets and file chunks in one shareable custom zone.
/// Tokens advance only after the caller has durably received every packet on a page.
@MainActor
final class SyntaxCloudTransport {
    lazy var container=CKContainer(identifier:connection.container)
    let connection: SyntaxCloudConnection
    let directory: URL
    var database: CKDatabase { connection.scope == "shared" ? container.sharedCloudDatabase : container.privateCloudDatabase }
    var zoneID: CKRecordZone.ID { .init(zoneName: connection.zone, ownerName: connection.owner) }
    let pool: CloudOperationPool
    var progress: (CloudTransferProgress) -> Void = { _ in }
    private let injectedClient:CloudRecordClient?
    var client:CloudRecordClient { injectedClient ?? CloudKitRecordClient(database: database, pool: pool) }
    private var immutableUploader: CloudImmutableUploader?
    private var tokenURL: URL { directory.appendingPathComponent("Cloud Change Token") }
    init(connection: SyntaxCloudConnection, directory: URL, pool: CloudOperationPool? = nil, client:CloudRecordClient? = nil) {
        self.injectedClient=client;self.pool=pool ?? CloudOperationPool(); self.connection=connection; self.directory=directory
    }
    static func validDigest(_ h: String) -> Bool { h.count == 64 && h.allSatisfy { $0.isHexDigit && !$0.isUppercase } }
    static func digest(_ data: Data) -> String { SHA256.hash(data:data).map { String(format:"%02x",$0) }.joined() }
    func checkAccount() async throws {
        guard try await pool.value({ try await self.container.accountStatus() }) == .available else { throw SyntaxCloudError("Sign in to iCloud in System Settings. Your local research remains available.") }
        guard try await pool.value({ try await self.container.userRecordID() }).recordName == connection.account else { throw SyntaxCloudAccountChanged() }
    }
    func ensureZone() async throws {
        guard connection.scope == "private" else { return }
        let operation=CKModifyRecordZonesOperation(recordZonesToSave:[CKRecordZone(zoneID:zoneID)])
        let _:Void = try await pool.run(operation,database:database) { state in
            operation.modifyRecordZonesResultBlock={ state.finish($0) }
        }
    }
    func prepareOwner(workspace: String, name: String) async throws {
        try await ensureZone()
        let id=CKRecord.ID(recordName:"workspace",zoneID:zoneID)
        if let existing=try await existingRecord(id) {
            guard existing["workspaceID"] as? String==workspace, existing["protocolVersion"] as? Int==1 else { throw SyntaxCloudError("The cloud zone already contains a different workspace.") }; return
        }
        let record=CKRecord(recordType:"SyntaxLibrary",recordID:id)
        record["workspaceID"]=workspace as CKRecordValue; record["name"]=name as CKRecordValue; record["protocolVersion"]=1 as CKRecordValue
        do { _ = try await saveRecord(record) }
        catch let error as CKError where error.code == .serverRecordChanged {
            guard let existing=error.serverRecord, existing["workspaceID"] as? String==workspace, existing["protocolVersion"] as? Int==1 else { throw error }
        }
    }
    private func uploader() throws -> CloudImmutableUploader {
        if let immutableUploader { return immutableUploader }
        let namespace=[connection.container,connection.account,connection.scope,connection.owner,connection.zone,connection.workspace].joined(separator:"\n")
        let receipts=try CloudUploadReceipts(directory:directory,namespace:namespace)
        let value=CloudImmutableUploader(client:client,receipts:receipts,zone:zoneID)
        value.progress={ [weak self] in self?.progress($0) };immutableUploader=value;return value
    }
    func saveImmutable(type: String, name: String, file: URL) async throws {
        try await uploader().upload([try item(type:type,name:name,file:file)])
    }
    private func item(type:String,name:String,file:URL) throws -> CloudUploadItem {
        let bytes=try Data(contentsOf:file),hash=Self.digest(bytes)
        guard type != "SyntaxBlob" || name=="blob-"+hash else { throw SyntaxCloudError("A local workspace chunk failed its checksum. Upload stopped.") }
        return .init(type:type,name:name,file:file,digest:hash,bytes:bytes.count)
    }
    func existingRecord(_ id: CKRecord.ID) async throws -> CKRecord? {
        let results=try await client.fetch([id],keys:nil)
        switch results[id] {
        case .success(let record):return record
        case .failure(let error) where (error as? CKError)?.code == .unknownItem:return nil
        case .failure(let error):throw error
        case nil:throw SyntaxCloudError("iCloud did not confirm the requested library record.")
        }
    }
    func saveRecord(_ record:CKRecord) async throws -> CKRecord {
        let results=try await client.save([record])
        guard let result=results[record.recordID] else { throw SyntaxCloudError("iCloud did not confirm the library update.") }
        return try result.get()
    }
    func upload(_ packet: SyntaxSyncPacket) async throws {
        try Task.checkCancellation()
        progress(.init(phase:"Preparing saved data"))
        var items=[CloudUploadItem]()
        for (index,blob) in packet.blobs.enumerated() {
            if index%40==0 { await Task.yield() };try Task.checkCancellation()
            items.append(try item(type:"SyntaxBlob",name:"blob-"+blob.id,file:URL(fileURLWithPath:blob.path)))
        }
        let bytes=try Data(contentsOf:URL(fileURLWithPath:packet.path))
        guard Self.digest(bytes)==packet.id else { throw SyntaxCloudError("A saved sync journal changed. Upload stopped.") }
        var chunks=[String]()
        for start in stride(from:0,to:bytes.count,by:8*1024*1024) {
            try Task.checkCancellation()
            let data=bytes.subdata(in:start..<min(start+8*1024*1024,bytes.count)),hash=Self.digest(data)
            let file=directory.appendingPathComponent("Blobs/"+hash)
            if !FileManager.default.fileExists(atPath:file.path) { try data.write(to:file,options:.atomic) }
            items.append(try item(type:"SyntaxBlob",name:"blob-"+hash,file:file));chunks.append(hash)
        }
        try await uploader().upload(items)
        try Task.checkCancellation()
        let manifest:[String:Any]=["format":1,"packet_id":packet.id,"sha256":Self.digest(bytes),"chunks":chunks]
        let file=directory.appendingPathComponent("Transport-"+packet.id+".json")
        try JSONSerialization.data(withJSONObject:manifest,options:[.sortedKeys]).write(to:file,options:.atomic)
        progress(.init(phase:"Publishing saved change"))
        let sender=try uploader();sender.progress={ _ in }
        defer { sender.progress={ [weak self] in self?.progress($0) } }
        try await sender.upload([try item(type:"SyntaxChange",name:"change-"+packet.id,file:file)])
    }
    func token() throws -> CKServerChangeToken? {
        guard FileManager.default.fileExists(atPath:tokenURL.path) else { return nil }
        return try NSKeyedUnarchiver.unarchivedObject(ofClass:CKServerChangeToken.self,from:Data(contentsOf:tokenURL))
    }
    func verifiedAsset(_ record: CKRecord) throws -> Data {
        guard let asset=record["payload"] as? CKAsset, let file=asset.fileURL, let hash=record["digest"] as? String else { throw SyntaxCloudError("A cloud archive is missing its file or checksum.") }
        let data=try Data(contentsOf:file)
        guard Self.digest(data)==hash else { throw SyntaxCloudError("A downloaded cloud file failed its checksum.") }; return data
    }
    func invitation(email: String, name: String, readOnly: Bool = false) async throws -> URL {
        guard connection.scope == "private" else { throw SyntaxCloudError("Only the workspace owner can invite another Apple Account.") }
        let shareID=CKRecord.ID(recordName:CKRecordNameZoneWideShare,zoneID:zoneID)
        let share: CKShare
        if let existing=try await existingRecord(shareID) as? CKShare { share=existing }
        else { share=CKShare(recordZoneID:zoneID); share[CKShare.SystemFieldKey.title]=name as CKRecordValue; share.publicPermission = .none }
        let results=try await container.shareParticipants(forEmailAddresses:[email])
        guard let result=results[email] else { throw SyntaxCloudError("Apple could not find that sharing participant.") }
        let participant=try result.get(); participant.permission = readOnly ? .readOnly : .readWrite; share.addParticipant(participant)
        let saved: CKRecord
        do { saved = try await database.save(share) }
        catch { throw SyntaxCloudError(error.localizedDescription) }
        guard let url=(saved as? CKShare)?.url else { throw SyntaxCloudError("Apple did not return an invitation link.") }; return url
    }
}
