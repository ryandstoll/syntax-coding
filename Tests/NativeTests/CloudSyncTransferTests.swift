import XCTest
import CloudKit
@testable import Syntax

@MainActor private final class FakeCloudRecords: CloudRecordClient {
    var records: [CKRecord.ID: CKRecord] = [:]
    var fetches = [[CKRecord.ID]](), saves = [[CKRecord]]()
    var requestedKeys = [[String]?]()
    var maxFetchCount:Int?
    var partialOnce = false, loseResponseOnce = false
    var rejected=Set<String>()
    var onSave: (() -> Void)?
    func fetch(_ ids: [CKRecord.ID], keys: [String]?) async throws -> [CKRecord.ID: Result<CKRecord, Error>] {
        try Task.checkCancellation(); fetches.append(ids); requestedKeys.append(keys)
        if let maxFetchCount,ids.count>maxFetchCount { throw CKError(.limitExceeded) }
        return Dictionary(uniqueKeysWithValues: ids.map { id in (id, records[id].map(Result.success) ?? .failure(CKError(.unknownItem))) })
    }
    func save(_ values: [CKRecord]) async throws -> [CKRecord.ID: Result<CKRecord, Error>] {
        try Task.checkCancellation(); saves.append(values); onSave?()
        var result = [CKRecord.ID: Result<CKRecord, Error>]()
        for (index, record) in values.enumerated() {
            if rejected.contains(record.recordID.recordName) { result[record.recordID] = .failure(CKError(.permissionFailure)) }
            else if partialOnce && index > 0 { result[record.recordID] = .failure(CKError(.serviceUnavailable, userInfo: [CKErrorRetryAfterKey: 0])) }
            else { records[record.recordID] = record; result[record.recordID] = .success(record) }
        }
        partialOnce = false
        if loseResponseOnce { loseResponseOnce = false; throw CKError(.networkFailure, userInfo: [CKErrorRetryAfterKey: 0]) }
        return result
    }
}
@MainActor final class CloudSyncTransferTests: XCTestCase {
    private func fixture(_ count: Int, root: URL) throws -> [CloudUploadItem] {
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        return try (0..<count).map { i in
            let bytes = Data("Fictional immutable chunk \(i)".utf8), digest = CloudUploadReceipts.hash(bytes), url = root.appendingPathComponent(digest)
            try bytes.write(to: url); return .init(type: "SyntaxBlob", name: "blob-" + digest, file: url, digest: digest, bytes: bytes.count)
        }
    }
    private func temporary() throws -> URL {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        addTeardownBlock { try? FileManager.default.removeItem(at: root) }; return root
    }
    private func uploader(_ client: FakeCloudRecords, root: URL, namespace: String = "fictional-account/zone/workspace") throws -> CloudImmutableUploader {
        let value = CloudImmutableUploader(client: client, receipts: try CloudUploadReceipts(directory: root, namespace: namespace), zone: .init(zoneName: "Fictional", ownerName: CKCurrentUserDefaultName))
        value.wait = { _ in try Task.checkCancellation() }; return value
    }
    func test583ChunksUse12BatchedCallsAndRestartUsesNoCalls() async throws {
        let root = try temporary(), files = try fixture(583, root: root), client = FakeCloudRecords()
        let first = try uploader(client, root: root); var progress = [CloudTransferProgress]()
        first.progress = { progress.append($0) }; try await first.upload(files)
        XCTAssertEqual(client.fetches.count, 6); XCTAssertEqual(client.saves.count, 6)
        XCTAssertTrue(client.fetches.allSatisfy { $0.count <= 100 }); XCTAssertTrue(client.requestedKeys.allSatisfy { $0 == ["digest"] })
        XCTAssertEqual(progress.last?.completed, 583)
        try await uploader(client, root: root).upload(files)
        XCTAssertEqual(client.fetches.count, 6); XCTAssertEqual(client.saves.count, 6)
        XCTAssertEqual(client.records.count, 583)
    }
    func testPartialSavePersistsOnlyConfirmedRecordsAndRetriesRemainder() async throws {
        let root = try temporary(), files = try fixture(5, root: root), client = FakeCloudRecords(); client.partialOnce = true
        try await uploader(client, root: root).upload(files)
        XCTAssertEqual(client.saves.map(\.count), [5, 4]); XCTAssertEqual(client.records.count, 5)
        try await uploader(client, root: root).upload(files); XCTAssertEqual(client.saves.count, 2)
    }
    func testLostSaveResponseReconcilesExistingImmutableRecords() async throws {
        let root = try temporary(), files = try fixture(4, root: root), client = FakeCloudRecords(); client.loseResponseOnce = true
        try await uploader(client, root: root).upload(files)
        XCTAssertEqual(client.fetches.count, 2); XCTAssertEqual(client.saves.count, 1)
        XCTAssertEqual(client.records.count, 4)
    }
    func testReceiptsCannotLeakAcrossAccountOrZone() async throws {
        let root = try temporary(), files = try fixture(2, root: root), a = FakeCloudRecords(), b = FakeCloudRecords()
        try await uploader(a, root: root, namespace: "account-A/zone-A").upload(files)
        try await uploader(b, root: root, namespace: "account-B/zone-A").upload(files)
        XCTAssertEqual(b.saves.count, 1)
    }
    func testCorruptLocalFileAndConflictingCloudDigestNeverOverwrite() async throws {
        let root = try temporary(), files = try fixture(2, root: root), client = FakeCloudRecords(), sender = try uploader(client, root: root)
        let record = CKRecord(recordType: "SyntaxBlob", recordID: .init(recordName: files[0].name, zoneID: sender.zone)); record["digest"] = "different" as CKRecordValue
        client.records[record.recordID] = record
        do { try await sender.upload(files); XCTFail("Must reject conflicting record") } catch { }
        XCTAssertTrue(client.saves.isEmpty)
        client.records = [:]; try await sender.upload(files)
        try Data("changed".utf8).write(to: files[0].file)
        do { try await sender.upload(files); XCTFail("Receipt must not hide local corruption") } catch { }
        XCTAssertEqual(client.saves.count, 1)
    }
    func testByteBudgetSplitsSmallRecordCount() throws {
        let root = try temporary(), item = try fixture(1, root: root)[0]
        let files = (0..<4).map { i in CloudUploadItem(type: item.type, name: "\(i)", file: item.file, digest: item.digest, bytes: 8 * 1024 * 1024) }
        XCTAssertEqual(CloudImmutableUploader.batches(files).map(\.count), [2, 2])
    }
    func testCancellationStopsBeforeNextBatchAndRestartSkipsFirstBatch() async throws {
        let root = try temporary(), files = try fixture(205, root: root), client = FakeCloudRecords(), sender = try uploader(client, root: root)
        var task: Task<Void, Error>!
        sender.progress = { if $0.completed == 100 { task.cancel() } }
        task = Task { try await sender.upload(files) }
        do { try await task.value; XCTFail("Expected cancellation") } catch is CancellationError { }
        XCTAssertEqual(client.records.count, 100)
        try await uploader(client, root: root).upload(files)
        XCTAssertEqual(client.fetches.map(\.count), [100, 100, 5]); XCTAssertEqual(client.records.count, 205)
    }
    func testPauseCancelsSuspendedRequestAndPersistsDisabledConnection() async throws {
        let root = try temporary(), pool = CloudOperationPool()
        let connection = SyntaxCloudConnection(container: "fictional", workspace: UUID().uuidString, zone: "fictional", owner: "fictional", scope: "private", account: "fictional", enabled: true)
        let controller = LibraryCloudController(connection: connection, root: root)
        var began = false
        controller.perform {
            let _: Void = try await pool.value { began = true; try await Task.sleep(for: .seconds(30)) }
        }
        while !began { await Task.yield() }
        XCTAssertTrue(controller.busy)
        let started = Date(); controller.pause()
        for _ in 0..<100 where controller.busy { try await Task.sleep(for: .milliseconds(5)) }
        XCTAssertFalse(controller.busy); XCTAssertLessThan(Date().timeIntervalSince(started), 1)
        XCTAssertEqual(controller.message, "Sync paused"); XCTAssertNil(controller.error)
        let saved = try JSONDecoder().decode(SyntaxCloudConnection.self, from: Data(contentsOf: root.appendingPathComponent("Workspace Sync/Cloud Connection.json")))
        XCTAssertFalse(saved.enabled)
    }
    func testCancellationDuringRetryWaitAndServerRetryLimits() async throws {
        XCTAssertNil(CloudImmutableUploader.retryDelay(CKError(.requestRateLimited, userInfo: [CKErrorRetryAfterKey: 90]), attempt: 1))
        XCTAssertEqual(CloudImmutableUploader.retryDelay(CKError(.requestRateLimited, userInfo: [CKErrorRetryAfterKey: 12]), attempt: 1), 12)
        XCTAssertNil(CloudImmutableUploader.retryDelay(CKError(.networkFailure), attempt: 3))
        XCTAssertNil(CloudImmutableUploader.retryDelay(CKError(.permissionFailure), attempt: 1))
        let root = try temporary(), files = try fixture(4, root: root), client = FakeCloudRecords(); client.partialOnce = true
        let sender = try uploader(client, root: root); var waiting = false
        sender.wait = { _ in waiting = true; try await Task.sleep(for: .seconds(30)) }
        let task = Task { try await sender.upload(files) }
        while !waiting { await Task.yield() }; task.cancel()
        do { try await task.value; XCTFail("Expected cancelled backoff") } catch is CancellationError { }
        try await uploader(client, root: root).upload(files)
        XCTAssertEqual(client.saves.map(\.count), [4, 3])
    }
    func testJournalPublishedOnlyAfterAllFileChunksAndLegacyFormatIsUnchanged() async throws {
        let root=try temporary(),client=FakeCloudRecords(),files=try fixture(5,root:root.appendingPathComponent("Blobs"))
        let payload=try JSONSerialization.data(withJSONObject:["files":files.map{["chunks":[$0.digest],"bytes":$0.bytes]}],options:.sortedKeys)
        let hash=CloudUploadReceipts.hash(payload),path=root.appendingPathComponent("packet.json");try payload.write(to:path)
        let connection=SyntaxCloudConnection(container:"fictional",workspace:UUID().uuidString,zone:"fictional",owner:CKCurrentUserDefaultName,scope:"private",account:"fictional",enabled:true)
        let packet=SyntaxSyncPacket(id:hash,path:path.path,blobs:files.map{.init(id:$0.digest,path:$0.file.path)})
        client.rejected=[files[0].name]
        let sender=SyntaxCloudTransport(connection:connection,directory:root,client:client)
        do { try await sender.upload(packet);XCTFail("Expected failed file upload") } catch { }
        XCTAssertFalse(client.records.keys.contains{$0.recordName=="change-"+hash})
        client.rejected=[]
        client.onSave={
            if client.saves.last!.contains(where:{$0.recordType=="SyntaxChange"}) {
                XCTAssertTrue(files.allSatisfy{file in client.records.keys.contains{$0.recordName==file.name}})
            }
        }
        try await SyntaxCloudTransport(connection:connection,directory:root,client:client).upload(packet)
        let record=client.records.first{$0.key.recordName=="change-"+hash}!.value
        let manifest=try JSONSerialization.jsonObject(with:Data(contentsOf:(record["payload"] as! CKAsset).fileURL!)) as! [String:Any]
        XCTAssertEqual(manifest["format"] as? Int,1)
        XCTAssertEqual(Set(manifest.keys),["format","packet_id","sha256","chunks"])
        XCTAssertEqual(manifest["packet_id"] as? String,hash)
    }
    func testServerSizeLimitSplitsBatchWithoutChangingData() async throws {
        let root=try temporary(),files=try fixture(25,root:root),client=FakeCloudRecords();client.maxFetchCount=10
        try await uploader(client,root:root).upload(files)
        XCTAssertEqual(client.records.count,25)
        XCTAssertTrue(client.saves.allSatisfy{$0.count<=10})
    }
    func testWatchdogReleasesWaitAndCancelsLateWork() async throws {
        let pool=CloudOperationPool();pool.watchdogSeconds=0.02
        var completed=false
        let started=Date()
        do {
            let _:Void=try await pool.value { try await Task.sleep(for:.seconds(10));completed=true }
            XCTFail("Expected timeout")
        } catch is CloudSyncTimeout { }
        XCTAssertLessThan(Date().timeIntervalSince(started),1)
        try await Task.sleep(for:.milliseconds(30));XCTAssertFalse(completed)
    }
    func testDiagnosticsContainOnlyStageCountsTimingAndErrorCode() throws {
        let root = try temporary()
        for _ in 0..<1000 { CloudSyncDiagnostics.record(directory: root, phase: "Uploading", completed: 1, total: 40, seconds: 0.2, error: CKError(.networkFailure)) }
        let data = try Data(contentsOf: root.appendingPathComponent("Cloud Sync Diagnostics.jsonl"))
        XCTAssertLessThan(data.count, 150 * 1024)
        for line in data.split(separator: 10) {
            let item = try JSONSerialization.jsonObject(with: Data(line)) as! [String: Any]
            XCTAssertTrue(Set(item.keys).isSubset(of: ["at", "phase", "completed", "total", "duration_seconds", "error_type", "cloudkit_code"]))
        }
    }
}
