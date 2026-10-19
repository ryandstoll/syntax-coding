import Foundation
import CloudKit

/// Explicit signed test host. Creates and removes only its own new, synthetic zone.
@main struct CloudSyncLiveVerification {
    @MainActor static func main() async {
        guard CommandLine.arguments.count == 3, CommandLine.arguments[1] == "--output", CommandLine.arguments[2].hasPrefix("/"),
              Bundle.main.bundleIdentifier == "io.pathways.syntax", Bundle.main.object(forInfoDictionaryKey: "SyntaxCloudKitContainer") as? String == "iCloud.io.pathways.syntax" else { return }
        let output=URL(fileURLWithPath:CommandLine.arguments[2]),workspace=UUID().uuidString.lowercased(),started=Date()
        var report:[String:Any]=["status":"RUNNING","synthetic_only":true,"research_data_uploaded":false,"model_calls":0,"workspace":workspace]
        var cloud:SyntaxCloudTransport?
        func save() { try? JSONSerialization.data(withJSONObject:report,options:[.prettyPrinted,.sortedKeys]).write(to:output.appendingPathComponent("Cloud Integration.json"),options:.atomic) }
        do {
            try FileManager.default.createDirectory(at:output,withIntermediateDirectories:true);save()
            let container=CKContainer(identifier:"iCloud.io.pathways.syntax"),pool=CloudOperationPool()
            guard try await pool.value({try await container.accountStatus()}) == .available else { throw SyntaxCloudError("iCloud account unavailable.") }
            let account=try await pool.value({try await container.userRecordID()})
            let connection=SyntaxCloudConnection(container:"iCloud.io.pathways.syntax",workspace:workspace,zone:"Syntax-"+workspace,owner:CKCurrentUserDefaultName,scope:"private",account:account.recordName,enabled:true)
            let a=output.appendingPathComponent("Sender"),b=output.appendingPathComponent("Receiver")
            for folder in [a,b] { try FileManager.default.createDirectory(at:folder.appendingPathComponent("Blobs"),withIntermediateDirectories:true) }
            let sender=SyntaxCloudTransport(connection:connection,directory:a,pool:pool);cloud=sender
            try await sender.prepareOwner(workspace:workspace,name:"Temporary Syntax sync verification")
            var blobs=[SyntaxSyncBlob](),files=[[String:Any]]()
            for i in 0..<583 {
                var bytes=Data("Synthetic transfer verification \(i)\n".utf8);bytes.append(Data(repeating:UInt8(i%251),count:4096))
                let hash=SyntaxCloudTransport.digest(bytes),file=a.appendingPathComponent("Blobs/"+hash)
                try bytes.write(to:file);blobs.append(.init(id:hash,path:file.path));files.append(["sha256":hash,"bytes":bytes.count,"chunks":[hash]])
            }
            let packet=try JSONSerialization.data(withJSONObject:["files":files,"synthetic_transfer_only":true],options:.sortedKeys),id=SyntaxCloudTransport.digest(packet),file=a.appendingPathComponent(id+".json")
            try packet.write(to:file)
            let item=SyntaxSyncPacket(id:id,path:file.path,blobs:blobs)
            sender.progress={ value in report["stage"]=value.phase;report["completed"]=value.completed;report["total"]=value.total;save() }
            var clock=Date();let firstRequests=pool.requestsStarted
            try await sender.upload(item)
            report["upload_seconds"]=Date().timeIntervalSince(clock);report["upload_operations"]=pool.requestsStarted-firstRequests;save()
            // Recreate the transport, proving the receipts survive a process-style restart.
            let restarted=SyntaxCloudTransport(connection:connection,directory:a,pool:pool);clock=Date();let retryRequests=pool.requestsStarted
            try await restarted.upload(item)
            report["restart_seconds"]=Date().timeIntervalSince(clock);report["restart_operations"]=pool.requestsStarted-retryRequests;save()
            guard pool.requestsStarted==retryRequests else { throw SyntaxCloudError("Restart unexpectedly retransferred confirmed records.") }
            let receiver=SyntaxCloudTransport(connection:connection,directory:b,pool:pool);clock=Date();let downloadRequests=pool.requestsStarted
            var received=0
            try await receiver.download { url in
                guard try Data(contentsOf:url)==packet else { throw SyntaxCloudError("Received journal differs.") };received+=1
            }
            guard received==1 else { throw SyntaxCloudError("Expected exactly one journal.") }
            for blob in blobs {
                guard SyntaxCloudTransport.digest(try Data(contentsOf:b.appendingPathComponent("Blobs/"+blob.id)))==blob.id else { throw SyntaxCloudError("Received bytes differ.") }
            }
            report["download_seconds"]=Date().timeIntervalSince(clock);report["download_operations"]=pool.requestsStarted-downloadRequests
            report["verified_file_chunks"]=583;report["journal_bytes"]=packet.count;report["status"]="PASS"
        } catch { report["status"]="FAIL";report["error"]=error.localizedDescription }
        if let cloud {
            do {
                let operation=CKModifyRecordZonesOperation(recordZoneIDsToDelete:[cloud.zoneID])
                let _:Void=try await cloud.pool.run(operation,database:cloud.database) { state in operation.modifyRecordZonesResultBlock={state.finish($0)} }
                report["temporary_zone_removed"]=true
            } catch { report["temporary_zone_removed"]=false;report["cleanup_error"]=error.localizedDescription }
        }
        report["elapsed_seconds"]=Date().timeIntervalSince(started);report["stage"]="Finished";save()
    }
}
