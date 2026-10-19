import CloudKit
import Foundation

/// A continuation can be completed by Apple's callback, cancellation, or the watchdog, exactly once.
final class CloudOperationResult<Value>: @unchecked Sendable {
    private let lock = NSLock()
    private var continuation: CheckedContinuation<Value, Error>?
    private var result: Result<Value, Error>?
    func install(_ value: CheckedContinuation<Value, Error>) {
        lock.lock()
        if let result { lock.unlock(); value.resume(with: result) }
        else { continuation = value; lock.unlock() }
    }
    func finish(_ value: Result<Value, Error>) {
        lock.lock(); guard result == nil else { lock.unlock(); return }
        result = value; let pending = continuation; continuation = nil; lock.unlock()
        pending?.resume(with: value)
    }
}
final class CloudResultBag<Key: Hashable, Value>: @unchecked Sendable {
    private let lock = NSLock(); private var values: [Key: Value] = [:]
    func set(_ key: Key, _ value: Value) { lock.lock(); values[key] = value; lock.unlock() }
    func snapshot() -> [Key: Value] { lock.lock(); defer { lock.unlock() }; return values }
}
final class CloudAsyncWorker: @unchecked Sendable {
    private let lock=NSLock();private var task:Task<Void,Never>?;private var cancelled=false
    func install(_ task:Task<Void,Never>) { lock.lock();self.task=task;let stop=cancelled;lock.unlock();if stop { task.cancel() } }
    func cancel() { lock.lock();cancelled=true;let pending=task;lock.unlock();pending?.cancel() }
}
@MainActor final class CloudOperationPool {
    private var operations: [UUID: CKOperation] = [:]
    var watchdogSeconds:Double=125
    private(set) var requestsStarted=0
    func cancelAll() { for operation in operations.values { operation.cancel() } }
    /// Account and identity APIs have no public CKOperation handle. Bound the caller's wait;
    /// a late result only completes this private gate and cannot resume cancelled app work.
    func value<Value>(_ operation: @escaping @MainActor () async throws -> Value) async throws -> Value {
        try Task.checkCancellation()
        let state = CloudOperationResult<Value>(), worker=CloudAsyncWorker()
        let timeout = DispatchWorkItem { state.finish(.failure(CloudSyncTimeout()));worker.cancel() }
        DispatchQueue.global().asyncAfter(deadline: .now() + watchdogSeconds, execute: timeout)
        defer { timeout.cancel() }
        let value:Value = try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { continuation in
                state.install(continuation)
                worker.install(Task { do { try Task.checkCancellation(); state.finish(.success(try await operation())) } catch { state.finish(.failure(error)) } })
            }
        } onCancel: { state.finish(.failure(CancellationError()));worker.cancel() }
        try Task.checkCancellation();return value
    }
    func run<Value>(_ operation: CKDatabaseOperation, database: CKDatabase, setup: (CloudOperationResult<Value>) -> Void) async throws -> Value {
        try Task.checkCancellation()
        let state = CloudOperationResult<Value>(), id = UUID()
        operation.configuration.timeoutIntervalForRequest = 30
        operation.configuration.timeoutIntervalForResource = 120
        operation.configuration.qualityOfService = .userInitiated
        setup(state); operations[id] = operation
        let timeout = DispatchWorkItem { state.finish(.failure(CloudSyncTimeout())); operation.cancel() }
        DispatchQueue.global().asyncAfter(deadline: .now() + watchdogSeconds, execute: timeout)
        defer { timeout.cancel(); operations.removeValue(forKey: id) }
        let value:Value = try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { continuation in
                state.install(continuation)
                if Task.isCancelled { state.finish(.failure(CancellationError())); operation.cancel() }
                else { requestsStarted+=1;database.add(operation) }
            }
        } onCancel: { state.finish(.failure(CancellationError())); operation.cancel() }
        try Task.checkCancellation();return value
    }
}
struct CloudChangePage {
    var records: [CKRecord] = []
    var deleted: [CKRecord.ID] = []
    var token: CKServerChangeToken
    var more: Bool
}
@MainActor final class CloudKitRecordClient: CloudRecordClient {
    let database: CKDatabase
    let pool: CloudOperationPool
    init(database: CKDatabase, pool: CloudOperationPool) { self.database = database; self.pool = pool }
    func fetch(_ ids: [CKRecord.ID], keys: [String]?) async throws -> [CKRecord.ID: Result<CKRecord, Error>] {
        let operation = CKFetchRecordsOperation(recordIDs: ids); operation.desiredKeys = keys
        let bag = CloudResultBag<CKRecord.ID, Result<CKRecord, Error>>()
        return try await pool.run(operation, database: database) { state in
            operation.perRecordResultBlock = { bag.set($0, $1) }
            operation.fetchRecordsResultBlock = { result in
                switch result {
                case .success: state.finish(.success(bag.snapshot()))
                case .failure(let error) where (error as? CKError)?.code == .partialFailure: state.finish(.success(bag.snapshot()))
                case .failure(let error): state.finish(.failure(error))
                }
            }
        }
    }
    func save(_ records: [CKRecord]) async throws -> [CKRecord.ID: Result<CKRecord, Error>] {
        let operation = CKModifyRecordsOperation(recordsToSave: records)
        operation.savePolicy = .ifServerRecordUnchanged; operation.isAtomic = false
        let bag = CloudResultBag<CKRecord.ID, Result<CKRecord, Error>>()
        return try await pool.run(operation, database: database) { state in
            operation.perRecordSaveBlock = { bag.set($0, $1) }
            operation.modifyRecordsResultBlock = { result in
                switch result {
                case .success: state.finish(.success(bag.snapshot()))
                // Keep successful per-record receipts even when the overall request failed.
                case .failure(let error) where !bag.snapshot().isEmpty:
                    var outcomes=bag.snapshot()
                    for record in records where outcomes[record.recordID]==nil { outcomes[record.recordID] = .failure(error) }
                    state.finish(.success(outcomes))
                case .failure(let error): state.finish(.failure(error))
                }
            }
        }
    }
    func changes(zone: CKRecordZone.ID, since token: CKServerChangeToken?) async throws -> CloudChangePage {
        let config = CKFetchRecordZoneChangesOperation.ZoneConfiguration()
        config.previousServerChangeToken = token; config.desiredKeys = ["digest"]; config.resultsLimit = 200
        let operation = CKFetchRecordZoneChangesOperation(recordZoneIDs: [zone], configurationsByRecordZoneID: [zone: config])
        operation.fetchAllChanges = false
        let records = CloudResultBag<CKRecord.ID, Result<CKRecord, Error>>()
        let removed = CloudResultBag<CKRecord.ID, Bool>()
        let zones = CloudResultBag<CKRecordZone.ID, Result<CloudChangePage, Error>>()
        return try await pool.run(operation, database: database) { state in
            operation.recordWasChangedBlock = { records.set($0, $1) }
            operation.recordWithIDWasDeletedBlock = { id, _ in removed.set(id, true) }
            operation.recordZoneFetchResultBlock = { id, result in
                zones.set(id, result.map { CloudChangePage(token: $0.serverChangeToken, more: $0.moreComing) })
            }
            operation.fetchRecordZoneChangesResultBlock = { result in
                do {
                    try result.get()
                    guard let outcome = zones.snapshot()[zone] else { throw SyntaxCloudError("iCloud did not return a change token.") }
                    var page = try outcome.get()
                    page.records = try records.snapshot().values.map { try $0.get() }
                    page.deleted = Array(removed.snapshot().keys); state.finish(.success(page))
                } catch { state.finish(.failure(error)) }
            }
        }
    }
}
