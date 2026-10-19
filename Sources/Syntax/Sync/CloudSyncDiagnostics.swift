import Foundation
import CloudKit

/// Bounded device-local diagnostics. No text, paths, account IDs or credentials are recorded.
enum CloudSyncDiagnostics {
    static func record(directory: URL, phase: String, completed: Int = 0, total: Int = 0, seconds: Double? = nil, error: Error? = nil) {
        var entry: [String: Any] = ["at": ISO8601DateFormatter().string(from: Date()), "phase": phase, "completed": completed, "total": total]
        if let seconds { entry["duration_seconds"] = seconds }
        if let error { entry["error_type"] = error is CancellationError ? "cancelled" : error is CloudSyncTimeout ? "timeout" : "request_failed"; if let ck = error as? CKError { entry["cloudkit_code"] = ck.code.rawValue } }
        do {
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            let url = directory.appendingPathComponent("Cloud Sync Diagnostics.jsonl")
            var bytes = (try? Data(contentsOf: url)) ?? Data()
            if bytes.count > 128 * 1024 { bytes = Data(bytes.suffix(64 * 1024)); if let newline = bytes.firstIndex(of: 10) { bytes.removeSubrange(...newline) } }
            bytes.append(try JSONSerialization.data(withJSONObject: entry, options: .sortedKeys)); bytes.append(10)
            try bytes.write(to: url, options: .atomic)
        } catch { /* Diagnostic I/O must not change research or sync acceptance. */ }
    }
}
