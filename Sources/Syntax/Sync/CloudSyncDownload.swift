import CloudKit
import Foundation

extension SyntaxCloudTransport {
    /// Change pages fetch metadata only. Payloads are fetched in batches when not already verified locally.
    func download(receive: (URL) async throws -> Void) async throws {
        var current = try token(), more = true, reset = false
        while more {
            try Task.checkCancellation(); progress(.init(phase: "Checking incoming changes"))
            let page: CloudChangePage
            do { page = try await client.changes(zone: zoneID, since: current) }
            catch let error as CKError where error.code == .changeTokenExpired && !reset { current = nil; reset = true; continue }
            if page.deleted.contains(where: { $0.recordName.hasPrefix("change-") || $0.recordName.hasPrefix("blob-") }) {
                throw SyntaxCloudError("Workspace archives were removed from iCloud. Sync stopped; local research was retained.")
            }
            let changed = page.records.filter { $0.recordType == "SyntaxChange" }
            var manifests = [CKRecord]()
            for start in stride(from: 0, to: changed.count, by: CloudImmutableUploader.batchCount) {
                try Task.checkCancellation()
                let ids = changed[start..<min(start + CloudImmutableUploader.batchCount, changed.count)].map(\.recordID)
                let fetched = try await client.fetch(ids, keys: nil)
                for id in ids {
                    guard let result = fetched[id] else { throw SyntaxCloudError("iCloud did not return an incoming change.") }
                    manifests.append(try result.get())
                }
            }
            for (index, record) in manifests.enumerated() {
                try Task.checkCancellation()
                let manifestBytes = try verifiedAsset(record), name = record.recordID.recordName
                guard name.hasPrefix("change-"), name.count == 71,
                      let manifest = try JSONSerialization.jsonObject(with: manifestBytes) as? [String: Any],
                      Set(manifest.keys) == Set(["format", "packet_id", "sha256", "chunks"]), manifest["format"] as? Int == 1,
                      manifest["packet_id"] as? String == String(name.dropFirst(7)), let hash = manifest["sha256"] as? String,
                      let hashes = manifest["chunks"] as? [String], !hashes.isEmpty, hashes.count <= 1024 else {
                    throw SyntaxCloudError("A cloud change has an invalid identity or format.")
                }
                try await fetchChunks(hashes)
                var bytes = Data()
                for part in hashes {
                    bytes.append(try Data(contentsOf: directory.appendingPathComponent("Blobs/" + part)))
                    guard bytes.count <= 256 * 1024 * 1024 else { throw SyntaxCloudError("Oversized cloud workspace manifest.") }
                }
                guard Self.digest(bytes) == hash, hash == String(name.dropFirst(7)) else { throw SyntaxCloudError("A workspace journal failed its checksum.") }
                let snapshot = try JSONDecoder().decode(SyntaxSyncEnvelope.self, from: bytes)
                guard snapshot.files.count <= 100_000, snapshot.files.allSatisfy({ $0.chunks.count <= 100_000 && $0.chunks.allSatisfy(Self.validDigest) }) else {
                    throw SyntaxCloudError("Invalid cloud file manifest.")
                }
                var sizes=[String:Int]()
                for file in snapshot.files {
                    if let bytes=file.bytes {
                        guard bytes>=0,bytes<=file.chunks.count*8*1024*1024 else { throw SyntaxCloudError("Invalid incoming file size.") }
                        for (i,hash) in file.chunks.enumerated() { sizes[hash]=max(sizes[hash] ?? 0,min(8*1024*1024,max(0,bytes-i*8*1024*1024))) }
                    }
                }
                try await fetchChunks(snapshot.files.flatMap(\.chunks),sizes:sizes)
                try Task.checkCancellation(); progress(.init(phase: "Saving incoming changes", completed: index, total: manifests.count))
                let path = directory.appendingPathComponent("Incoming-" + hash + ".json")
                try bytes.write(to: path, options: .atomic)
                try await receive(path)
                try FileManager.default.removeItem(at: path)
            }
            // Advance only after every journal on the page has been durably received.
            try Task.checkCancellation()
            try NSKeyedArchiver.archivedData(withRootObject: page.token, requiringSecureCoding: true)
                .write(to: directory.appendingPathComponent("Cloud Change Token"), options: .atomic)
            current = page.token; more = page.more
        }
    }
    private func fetchChunks(_ hashes: [String],sizes:[String:Int]=[:]) async throws {
        let hashes = Set(hashes).sorted()
        guard hashes.allSatisfy(Self.validDigest) else { throw SyntaxCloudError("Invalid cloud chunk reference.") }
        var missing=[String]()
        for (index,hash) in hashes.enumerated() {
            if index%40==0 { await Task.yield() };try Task.checkCancellation()
            let path=directory.appendingPathComponent("Blobs/"+hash)
            if !FileManager.default.fileExists(atPath:path.path) { missing.append(hash) }
            else if Self.digest(try Data(contentsOf:path)) != hash { missing.append(hash) }
        }
        var done = hashes.count - missing.count
        progress(.init(phase: "Downloading saved data", completed: done, total: hashes.count))
        let planned=missing.map { CloudUploadItem(type:"SyntaxBlob",name:$0,file:directory,digest:$0,bytes:sizes[$0] ?? 8*1024*1024) }
        for batch in CloudImmutableUploader.batches(planned) {
            try Task.checkCancellation()
            let part=batch.map(\.name)
            let ids = part.map { CKRecord.ID(recordName: "blob-" + $0, zoneID: zoneID) }
            let fetched = try await client.fetch(ids, keys: nil)
            var failure: Error?
            for (hash, id) in zip(part, ids) {
                do {
                    guard let result = fetched[id] else { throw SyntaxCloudError("iCloud did not return a referenced file.") }
                    let record = try result.get(), bytes = try verifiedAsset(record)
                    guard record.recordType == "SyntaxBlob", Self.digest(bytes) == hash, bytes.count <= 8 * 1024 * 1024 else { throw SyntaxCloudError("Cloud chunk checksum mismatch.") }
                    try bytes.write(to: directory.appendingPathComponent("Blobs/" + hash), options: .atomic); done += 1
                } catch { failure = error }
            }
            progress(.init(phase: "Downloading saved data", completed: done, total: hashes.count))
            if let failure { throw failure }
        }
    }
}
