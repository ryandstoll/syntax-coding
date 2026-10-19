import Foundation
import CloudKit
import CryptoKit

struct CloudTransferProgress {
    var phase: String
    var completed = 0
    var total = 0
    var detail: String { total > 0 ? "\(completed.formatted()) of \(total.formatted()) items confirmed" : "" }
}
struct CloudSyncTimeout: LocalizedError {
    var errorDescription: String? { "iCloud did not finish its request within two minutes. Confirmed progress is saved; try Sync now when the connection is available." }
}
@MainActor protocol CloudRecordClient {
    func fetch(_ ids: [CKRecord.ID], keys: [String]?) async throws -> [CKRecord.ID: Result<CKRecord, Error>]
    func save(_ records: [CKRecord]) async throws -> [CKRecord.ID: Result<CKRecord, Error>]
    func changes(zone:CKRecordZone.ID,since token:CKServerChangeToken?) async throws -> CloudChangePage
}
extension CloudRecordClient {
    func changes(zone:CKRecordZone.ID,since token:CKServerChangeToken?) async throws -> CloudChangePage { throw SyntaxCloudError("Change transport is unavailable.") }
}
struct CloudUploadItem {
    let type: String
    let name: String
    let file: URL
    let digest: String
    let bytes: Int
}
/// Receipts are local, namespace-scoped evidence of immutable items confirmed by Apple.
/// They are never synchronized, and never replace the content checks on local files.
@MainActor final class CloudUploadReceipts {
    private let url: URL
    private let namespace: String
    private var confirmed: [String: String] = [:]
    init(directory: URL, namespace: String) throws {
        url = directory.appendingPathComponent("Cloud Upload Receipts.json")
        self.namespace = Self.hash(Data(namespace.utf8))
        if FileManager.default.fileExists(atPath: url.path) {
            let data = try Data(contentsOf: url)
            guard let saved = try JSONSerialization.jsonObject(with: data) as? [String: Any], saved["format"] as? Int == 1,
                  let identity = saved["namespace"] as? String, let records = saved["records"] as? [String: String] else {
                throw SyntaxCloudError("The local upload receipts need recovery. Pending research data was retained.")
            }
            if identity == self.namespace { confirmed = records }
        }
    }
    static func hash(_ data: Data) -> String { SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined() }
    func contains(_ item: CloudUploadItem) -> Bool { confirmed[item.name] == item.digest }
    func record(_ items: [CloudUploadItem]) throws {
        guard !items.isEmpty else { return }
        var next = confirmed
        for item in items { next[item.name] = item.digest }
        let data = try JSONSerialization.data(withJSONObject: ["format": 1, "namespace": namespace, "records": next], options: .sortedKeys)
        try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        try data.write(to: url, options: .atomic)
        confirmed = next
    }
}
/// Batches keep the original cloud format. Confirm partial successes before surfacing errors.
@MainActor final class CloudImmutableUploader {
    static let batchCount = 100
    static let batchBytes = 16 * 1024 * 1024
    let client: CloudRecordClient
    let receipts: CloudUploadReceipts
    let zone: CKRecordZone.ID
    var progress: (CloudTransferProgress) -> Void = { _ in }
    var wait: (Double) async throws -> Void = { try await Task.sleep(for: .seconds($0)) }
    init(client: CloudRecordClient, receipts: CloudUploadReceipts, zone: CKRecordZone.ID) {
        self.client = client; self.receipts = receipts; self.zone = zone
    }
    static func batches(_ items: [CloudUploadItem]) -> [[CloudUploadItem]] {
        var result = [[CloudUploadItem]](), batch = [CloudUploadItem](), bytes = 0
        for item in items {
            if !batch.isEmpty && (batch.count >= batchCount || bytes + item.bytes > batchBytes) { result.append(batch); batch = []; bytes = 0 }
            batch.append(item); bytes += item.bytes
        }
        if !batch.isEmpty { result.append(batch) }; return result
    }
    static func serverRetryAfter(_ error:Error) -> Double? {
        guard let error=error as? CKError else { return nil }
        let value=error.retryAfterSeconds ?? (error.userInfo[CKErrorRetryAfterKey] as? NSNumber)?.doubleValue
        return value.flatMap{$0.isFinite && $0>=0 ? $0:nil}
    }
    static func retryDelay(_ error: Error, attempt: Int) -> Double? {
        guard attempt < 3, let error = error as? CKError,
              [.networkUnavailable, .networkFailure, .serviceUnavailable, .requestRateLimited, .zoneBusy, .batchRequestFailed].contains(error.code) else { return nil }
        let delay = serverRetryAfter(error) ?? Double(attempt * 2)
        // Do not retry sooner than Apple permits; long waits remain a visible error.
        return delay.isFinite && delay <= 60 ? max(0, delay) : nil
    }
    func upload(_ all: [CloudUploadItem]) async throws {
        var unique = [String: CloudUploadItem]()
        for (index,item) in all.enumerated() {
            if index%40==0 { await Task.yield() };try Task.checkCancellation()
            guard CloudUploadReceipts.hash(try Data(contentsOf:item.file))==item.digest else { throw SyntaxCloudError("A local upload file changed. Upload stopped.") }
            if let old = unique[item.name], (old.digest != item.digest || old.type != item.type) { throw SyntaxCloudError("Conflicting immutable upload identities.") }
            unique[item.name] = item
        }
        let items = unique.values.sorted { $0.name < $1.name }
        func report() { progress(.init(phase: "Uploading files", completed: items.filter { receipts.contains($0) }.count, total: items.count)) }
        report()
        for batch in Self.batches(items.filter { !receipts.contains($0) }) {
            var attempt = 0
            while true {
                try Task.checkCancellation(); attempt += 1
                do { try await sendOrSplit(batch.filter { !receipts.contains($0) }); report(); break }
                catch {
                    report()
                    guard let delay = Self.retryDelay(error, attempt: attempt) else { throw error }
                    progress(.init(phase: "Waiting for iCloud · retry \(attempt + 1) of 3 in \(Int(ceil(delay)))s", completed: items.filter { receipts.contains($0) }.count, total: items.count))
                    try await wait(delay)
                }
            }
        }
    }
    private func sendOrSplit(_ items:[CloudUploadItem]) async throws {
        do { try await send(items) }
        catch let error as CKError where error.code == .limitExceeded && items.count>1 {
            let middle=items.count/2
            try await sendOrSplit(Array(items[..<middle]).filter{!receipts.contains($0)})
            try await sendOrSplit(Array(items[middle...]).filter{!receipts.contains($0)})
        }
    }
    private func matching(_ record: CKRecord, _ item: CloudUploadItem) throws {
        guard record.recordType == item.type, record["digest"] as? String == item.digest else {
            throw SyntaxCloudError("A cloud archive identity has conflicting contents. Existing records were not replaced.")
        }
    }
    private func send(_ items: [CloudUploadItem]) async throws {
        guard !items.isEmpty else { return }; try Task.checkCancellation()
        let ids = items.map { CKRecord.ID(recordName: $0.name, zoneID: zone) }
        let fetched = try await client.fetch(ids, keys: ["digest"])
        try Task.checkCancellation()
        var known = [CloudUploadItem](), missing = [CloudUploadItem](), failure: Error?
        for (item, id) in zip(items, ids) {
            switch fetched[id] {
            case .success(let record): do { try matching(record, item); known.append(item) } catch { failure = error }
            case .failure(let error) where (error as? CKError)?.code == .unknownItem: missing.append(item)
            case .failure(let error): failure = error
            case nil: failure = SyntaxCloudError("iCloud did not confirm every requested record. Progress is retained.")
            }
        }
        try receipts.record(known)
        if let failure { throw failure }
        try Task.checkCancellation()
        let records = try missing.map { item -> CKRecord in
            guard CloudUploadReceipts.hash(try Data(contentsOf: item.file)) == item.digest else { throw SyntaxCloudError("A local upload file changed. Upload stopped.") }
            let record = CKRecord(recordType: item.type, recordID: .init(recordName: item.name, zoneID: zone))
            record["digest"] = item.digest as CKRecordValue; record["payload"] = CKAsset(fileURL: item.file); return record
        }
        guard !records.isEmpty else { return }
        let saved = try await client.save(records)
        known = []; failure = nil
        for item in missing {
            let id = CKRecord.ID(recordName: item.name, zoneID: zone)
            switch saved[id] {
            case .success(let record): do { try matching(record, item); known.append(item) } catch { failure = error }
            case .failure(let error):
                if let ck = error as? CKError, ck.code == .serverRecordChanged, let record = ck.serverRecord {
                    do { try matching(record, item); known.append(item) } catch { failure = error }
                } else { failure = error }
            case nil: failure = SyntaxCloudError("iCloud did not confirm every uploaded record. Resume will reconcile their identities.")
            }
        }
        // Even if a different record failed or cancellation arrived after saving, retain all confirmations.
        try receipts.record(known)
        if let failure { throw failure }
        try Task.checkCancellation()
    }
}
