import CloudKit
import Foundation

struct SyntaxCloudError: LocalizedError {
    let message: String
    init(_ message: String) { self.message=message }
    var errorDescription: String? { message }
}
struct SyntaxCloudConnection: Codable {
    var container: String; var workspace: String; var zone: String; var owner: String
    var scope: String; var account: String; var enabled: Bool; var lastSync: Date?
    var shared: Bool = false
}
struct SyntaxSyncBlob: Decodable { let id: String; let path: String }
struct SyntaxSyncPacket: Decodable { let id: String; let path: String; let blobs: [SyntaxSyncBlob] }
struct SyntaxSyncEnvelope: Decodable { struct File: Decodable { let chunks: [String] }; let files: [File] }
struct SyntaxCloudLibrary: Identifiable { let id: String; let name: String; let zone: CKRecordZone.ID; let scope: String }
struct SyntaxCloudMember: Identifiable { let id: String; let name: String; let permission: String; let status: String }

extension SyntaxCloudTransport {
    func libraryName() async throws -> String {
        try await checkAccount()
        let r=try await database.record(for: .init(recordName:"workspace",zoneID:zoneID))
        guard r["workspaceID"] as? String == connection.workspace,r["protocolVersion"] as? Int == 1,let name=r["name"] as? String else { throw SyntaxCloudError("This cloud library requires another Syntax version.") }
        return name
    }
    func share() async throws -> CKShare? {
        try await checkAccount()
        do { return try await database.record(for: .init(recordName:CKRecordNameZoneWideShare,zoneID:zoneID)) as? CKShare }
        catch let error as CKError where error.code == .unknownItem { return nil }
    }
    func renameLibrary(_ name:String) async throws {
        try await checkAccount()
        guard connection.scope=="private" else { throw SyntaxCloudError("Only the library owner can rename this iCloud library.") }
        let r=try await database.record(for:.init(recordName:"workspace",zoneID:zoneID))
        r["name"]=name as CKRecordValue
        var records=[r]
        if let share=try await share() { share[CKShare.SystemFieldKey.title]=name as CKRecordValue;records.append(share) }
        let result=try await database.modifyRecords(saving:records,deleting:[],savePolicy:.ifServerRecordUnchanged,atomically:true)
        for record in records { guard let saved=result.saveResults[record.recordID] else { throw SyntaxCloudError("Apple did not confirm the rename.") };_ = try saved.get() }
    }
    func removeMember(_ id: String) async throws {
        guard connection.scope == "private",let share=try await share(),let member=share.participants.first(where:{$0.userIdentity.userRecordID?.recordName==id}),member.role != .owner else { throw SyntaxCloudError("Only the library owner can remove an invited member.") }
        share.removeParticipant(member);_ = try await database.save(share)
    }
    func reservation(_ action: String, holder: String, name: String) async throws -> (String,Date) {
        try await checkAccount()
        let id=CKRecord.ID(recordName:"editing-reservation",zoneID:zoneID)
        let r: CKRecord
        do { r=try await database.record(for:id) }
        catch let error as CKError where error.code == .unknownItem { r=CKRecord(recordType:"SyntaxReservation",recordID:id) }
        let current=r["holderID"] as? String ?? "",expires=r["expiresAt"] as? Date ?? .distantPast
        if action=="release" {
            guard current==holder else { return (current,expires) }
            r["holderID"]="" as CKRecordValue;r["expiresAt"]=Date.distantPast as CKRecordValue
        } else {
            guard current==holder || expires<Date() else { throw SyntaxCloudError("Editing is reserved by \(r["editorName"] as? String ?? "another Mac"). You can browse and export while they finish.") }
            r["holderID"]=holder as CKRecordValue;r["editorName"]=name as CKRecordValue;r["expiresAt"]=Date().addingTimeInterval(120) as CKRecordValue
        }
        let result=try await database.modifyRecords(saving:[r],deleting:[],savePolicy:.ifServerRecordUnchanged,atomically:true)
        guard let saved=result.saveResults[id] else { throw SyntaxCloudError("Apple did not confirm the editing reservation.") }
        let record=try saved.get();return (record["holderID"] as? String ?? "",record["expiresAt"] as? Date ?? .distantPast)
    }
}
