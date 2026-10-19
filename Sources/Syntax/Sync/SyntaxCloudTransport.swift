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
    let container: CKContainer
    let connection: SyntaxCloudConnection
    let directory: URL
    var database: CKDatabase { connection.scope == "shared" ? container.sharedCloudDatabase : container.privateCloudDatabase }
    var zoneID: CKRecordZone.ID { .init(zoneName: connection.zone, ownerName: connection.owner) }
    private var tokenURL: URL { directory.appendingPathComponent("Cloud Change Token") }
    init(connection: SyntaxCloudConnection, directory: URL) {
        self.connection=connection; self.directory=directory; container=CKContainer(identifier:connection.container)
    }
    static func validDigest(_ h: String) -> Bool { h.count == 64 && h.allSatisfy { $0.isHexDigit && !$0.isUppercase } }
    static func digest(_ data: Data) -> String { SHA256.hash(data:data).map { String(format:"%02x",$0) }.joined() }
    func checkAccount() async throws {
        guard try await container.accountStatus() == .available else { throw SyntaxCloudError("Sign in to iCloud in System Settings. Your local research remains available.") }
        guard try await container.userRecordID().recordName == connection.account else { throw SyntaxCloudAccountChanged() }
    }
    func ensureZone() async throws {
        guard connection.scope == "private" else { return }
        _ = try await database.save(CKRecordZone(zoneID:zoneID))
    }
    func prepareOwner(workspace: String, name: String) async throws {
        try await ensureZone()
        let id=CKRecord.ID(recordName:"workspace",zoneID:zoneID)
        if let existing=try await existingRecord(id) {
            guard existing["workspaceID"] as? String==workspace, existing["protocolVersion"] as? Int==1 else { throw SyntaxCloudError("The cloud zone already contains a different workspace.") }; return
        }
        let record=CKRecord(recordType:"SyntaxLibrary",recordID:id)
        record["workspaceID"]=workspace as CKRecordValue; record["name"]=name as CKRecordValue; record["protocolVersion"]=1 as CKRecordValue
        do { _ = try await database.save(record) }
        catch let error as CKError where error.code == .serverRecordChanged {
            guard let existing=error.serverRecord, existing["workspaceID"] as? String==workspace, existing["protocolVersion"] as? Int==1 else { throw error }
        }
    }
    func saveImmutable(type: String, name: String, file: URL) async throws {
        let data=try Data(contentsOf:file); let digest=Self.digest(data)
        if type=="SyntaxBlob", name != "blob-"+digest { throw SyntaxCloudError("A local workspace chunk failed its checksum. Upload stopped.") }
        let id=CKRecord.ID(recordName:name,zoneID:zoneID)
        if let existing=try await existingRecord(id) {
            guard existing["digest"] as? String == digest else { throw SyntaxCloudError("A cloud archive identity has conflicting contents. Sync stopped without replacing it.") }; return
        }
        let r=CKRecord(recordType:type,recordID:id); r["digest"]=digest as CKRecordValue; r["payload"]=CKAsset(fileURL:file)
        do { _ = try await database.save(r) }
        catch let error as CKError where error.code == .serverRecordChanged {
            guard let existing=error.serverRecord, existing["digest"] as? String == digest else { throw error }
        }
    }
    private func existingRecord(_ id: CKRecord.ID) async throws -> CKRecord? {
        do { return try await database.record(for:id) }
        catch let error as CKError where error.code == .unknownItem { return nil }
    }
    func upload(_ packet: SyntaxSyncPacket) async throws {
        for b in packet.blobs { try Task.checkCancellation(); try await saveImmutable(type:"SyntaxBlob",name:"blob-"+b.id,file:URL(fileURLWithPath:b.path)) }
        // Journal packets also use chunks, so importing many transcripts does not create an oversized CKAsset.
        let bytes=try Data(contentsOf:URL(fileURLWithPath:packet.path)); let chunkSize=8*1024*1024
        var chunks=[String]()
        for start in stride(from:0,to:bytes.count,by:chunkSize) {
            let chunk=bytes.subdata(in:start..<min(start+chunkSize,bytes.count)); let hash=Self.digest(chunk)
            let file=directory.appendingPathComponent("Blobs/"+hash)
            if !FileManager.default.fileExists(atPath:file.path) { try chunk.write(to:file,options:.atomic) }
            try await saveImmutable(type:"SyntaxBlob",name:"blob-"+hash,file:file); chunks.append(hash)
        }
        let manifest:[String:Any]=["format":1,"packet_id":packet.id,"sha256":Self.digest(bytes),"chunks":chunks]
        let file=directory.appendingPathComponent("Transport-"+packet.id+".json")
        try JSONSerialization.data(withJSONObject:manifest,options:[.sortedKeys]).write(to:file,options:.atomic)
        try await saveImmutable(type:"SyntaxChange",name:"change-"+packet.id,file:file)
    }
    private func chunk(_ hash: String) async throws -> Data {
        guard hash.count==64, hash.allSatisfy({ $0.isHexDigit && !$0.isUppercase }) else { throw SyntaxCloudError("Invalid cloud chunk reference.") }
        let local=directory.appendingPathComponent("Blobs/"+hash)
        if FileManager.default.fileExists(atPath:local.path) {
            let bytes=try Data(contentsOf:local)
            if Self.digest(bytes)==hash { return bytes }
        }
        let record=try await database.record(for:CKRecord.ID(recordName:"blob-"+hash,zoneID:zoneID)); let bytes=try verifiedAsset(record)
        guard Self.digest(bytes)==hash else { throw SyntaxCloudError("Cloud chunk checksum mismatch.") }
        try bytes.write(to:local,options:.atomic); return bytes
    }
    private func token() throws -> CKServerChangeToken? {
        guard FileManager.default.fileExists(atPath:tokenURL.path) else { return nil }
        return try NSKeyedUnarchiver.unarchivedObject(ofClass:CKServerChangeToken.self,from:Data(contentsOf:tokenURL))
    }
    private func verifiedAsset(_ record: CKRecord) throws -> Data {
        guard let asset=record["payload"] as? CKAsset, let file=asset.fileURL, let hash=record["digest"] as? String else { throw SyntaxCloudError("A cloud archive is missing its file or checksum.") }
        let data=try Data(contentsOf:file)
        guard Self.digest(data)==hash else { throw SyntaxCloudError("A downloaded cloud file failed its checksum.") }; return data
    }
    func download(receive: (URL) async throws -> Void) async throws {
        var current=try token(); var more=true; var reset=false
        while more {
            try Task.checkCancellation()
            let page: (modificationResultsByID: [CKRecord.ID: Result<CKDatabase.RecordZoneChange.Modification,Error>], deletions: [CKDatabase.RecordZoneChange.Deletion], changeToken: CKServerChangeToken, moreComing: Bool)
            do { page=try await database.recordZoneChanges(inZoneWith:zoneID,since:current) }
            catch let error as CKError where error.code == .changeTokenExpired && !reset { current=nil; reset=true; continue }
            var packets=[URL]()
            for (_,result) in page.modificationResultsByID {
                let record=try result.get().record
                if record.recordType=="SyntaxBlob" {
                    let bytes=try verifiedAsset(record); let name=record.recordID.recordName
                    guard name=="blob-"+Self.digest(bytes) else { throw SyntaxCloudError("A cloud chunk has an invalid identity.") }
                    try bytes.write(to:directory.appendingPathComponent("Blobs/"+String(name.dropFirst(5))),options:.atomic)
                } else if record.recordType=="SyntaxChange" {
                    let manifestBytes=try verifiedAsset(record); let name=record.recordID.recordName
                    guard name.hasPrefix("change-"), name.count==71,
                          let manifest=try JSONSerialization.jsonObject(with:manifestBytes) as? [String:Any],
                          Set(manifest.keys)==Set(["format","packet_id","sha256","chunks"]), manifest["format"] as? Int==1,
                          manifest["packet_id"] as? String==String(name.dropFirst(7)), let hash=manifest["sha256"] as? String,
                          let hashes=manifest["chunks"] as? [String], !hashes.isEmpty, hashes.count <= 1024 else { throw SyntaxCloudError("A cloud change has an invalid identity or format.") }
                    var bytes=Data()
                    for part in hashes { bytes.append(try await chunk(part)); guard bytes.count <= 256 * 1024 * 1024 else { throw SyntaxCloudError("Oversized cloud workspace manifest.") } }
                    guard Self.digest(bytes)==hash, Self.digest(bytes)==String(name.dropFirst(7)) else { throw SyntaxCloudError("A workspace journal failed its checksum.") }
                    let path=directory.appendingPathComponent("Incoming-"+String(name.dropFirst(7))+".json")
                    try bytes.write(to:path,options:.atomic); packets.append(path)
                }
            }
            // Fetch referenced chunks directly when pagination delivers a packet before its blobs.
            for path in packets {
                let snapshot = try JSONDecoder().decode(SyntaxSyncEnvelope.self, from: Data(contentsOf: path))
                guard snapshot.files.count <= 100_000, snapshot.files.allSatisfy({ $0.chunks.count <= 100_000 && $0.chunks.allSatisfy(Self.validDigest) }) else { throw SyntaxCloudError("Invalid cloud file manifest.") }
                for file in snapshot.files {
                    for hash in file.chunks { _ = try await chunk(hash) }
                }
                try await receive(path); try FileManager.default.removeItem(at:path)
            }
            // Verbatim does not delete immutable cloud journal entries. Deletions require attention.
            if page.deletions.contains(where: { $0.recordID.recordName.hasPrefix("change-") || $0.recordID.recordName.hasPrefix("blob-") }) { throw SyntaxCloudError("Workspace archives were removed from iCloud. Sync stopped; local research was retained.") }
            let bytes=try NSKeyedArchiver.archivedData(withRootObject:page.changeToken,requiringSecureCoding:true)
            try bytes.write(to:tokenURL,options:.atomic); current=page.changeToken; more=page.moreComing
        }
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
