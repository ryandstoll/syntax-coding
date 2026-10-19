import CloudKit
import Foundation

/// Explicit marked synthetic fixture only. Normal launch never invokes this path.
@MainActor enum CloudLibraryVerification {
    static func run(_ store:AppStore) async {
        let root=store.engine.library
        let output=root.appendingPathComponent("Cloud Verification.json")
        var report:[String:Any]=["status":"RUNNING","synthetic_only":true,"model_calls":0,"research_data_uploaded":false,"second_mac_and_second_account":"Not exercised by this one-Mac automated test"]
        let replica=EngineClient(library:root.deletingLastPathComponent().appendingPathComponent("Cloud Replica.syntaxlibrary"))
        replica.blankLibrary=true;replica.deviceOverride=UUID().uuidString.lowercased()
        func call(_ client:EngineClient,_ method:String,_ p:[String:Any]=[:]) async throws -> Record { Record(try await client.call(method,p)) }
        func save() { if let data=try? JSONSerialization.data(withJSONObject:report,options:[.prettyPrinted,.sortedKeys]) { try? data.write(to:output,options:.atomic) } }
        save()
        do {
            guard CommandLine.arguments.contains("--library"),let id=Bundle.main.object(forInfoDictionaryKey:"SyntaxCloudKitContainer") as? String else { throw SyntaxCloudError("Cloud verification requires an explicit library and signed cloud build.") }
            let marker=Record(try JSONSerialization.jsonObject(with:Data(contentsOf:root.appendingPathComponent("Synthetic Cloud Fixture.json"))) as? [String:Any] ?? [:])
            guard marker.int("format")==1,marker.bool("synthetic_only"),SyntaxCloudTransport.validDigest(marker.string("source_asset_id")) else { throw SyntaxCloudError("An empty marked synthetic fixture is required.") }
            let hash=marker.string("source_asset_id"),source=root.appendingPathComponent("Assets/sha256/"+hash.prefix(2)+"/"+hash)
            guard SyntaxCloudTransport.digest(try Data(contentsOf:source))==hash else { throw SyntaxCloudError("Synthetic source checksum mismatch.") }
            var snapshot=try await call(store.engine,"snapshot")
            guard snapshot.records("people").allSatisfy({$0.string("display_name").hasPrefix("Synthetic")}),snapshot.records("projects").count==1,snapshot.records("runs").isEmpty else { throw SyntaxCloudError("Verification refused a populated or unmarked research library.") }
            let run=try await call(store.engine,"queue_run",["name":"Synthetic cloud coding","project_id":marker.string("project_id"),"preparation_ids":[marker.string("preparation_id")],"prompt_ids":[marker.string("prompt_id")],"model":"gpt-6.1-sol","reasoning":"high","concurrency":2,"manual":true])
            let detail=try await call(store.engine,"run_detail",["id":run.string("run_id")])
            for task in detail.records("tasks") {
                _ = try await call(store.engine,"manual_save",["task_id":task.id,"outcome":"Codes Assigned","assignments":[["code":"EXAMPLE","source_sentence_ids":["S001"]]],"author":"Synthetic cloud test"])
            }
            let local=try await call(store.engine,"sync_enable"),workspace=local.string("workspace")
            let container=CKContainer(identifier:id)
            guard try await container.accountStatus() == .available else { throw SyntaxCloudError("Sign in to iCloud in System Settings to verify the signed build.") }
            let connection=SyntaxCloudConnection(container:id,workspace:workspace,zone:"Syntax-"+workspace,owner:CKCurrentUserDefaultName,scope:"private",account:try await container.userRecordID().recordName,enabled:true)
            let a=SyntaxCloudTransport(connection:connection,directory:root.appendingPathComponent("Workspace Sync"))
            try await a.prepareOwner(workspace:workspace,name:"Syntax synthetic verification")
            _ = try await call(replica,"sync_enable",["workspace":workspace])
            let b=SyntaxCloudTransport(connection:connection,directory:replica.library.appendingPathComponent("Workspace Sync"))
            func sync(_ client:EngineClient,_ cloud:SyntaxCloudTransport) async throws {
                _ = try await call(client,"sync_capture")
                let pending=try await call(client,"sync_pending")
                let packets=try JSONDecoder().decode([SyntaxSyncPacket].self,from:JSONSerialization.data(withJSONObject:pending.values["packets"] ?? []))
                for p in packets { try await cloud.upload(p);_ = try await call(client,"sync_published",["id":p.id]) }
                try await cloud.download { file in _ = try await call(client,"sync_receive",["path":file.path]) }
            }
            try await sync(store.engine,a);try await sync(replica,b)
            let counts=try await call(replica,"descriptives")
            guard counts.int("assessment_count")==4,counts.int("assignment_count")==4 else { throw SyntaxCloudError("Cloud result counts differ.") }
            _ = try await call(replica,"verify_library")
            report["complete_transfer_and_evidence"]=true;save()
            // Capture both offline edits before either client downloads the other.
            _ = try await call(store.engine,"save_record",["kind":"people","fields":["id":marker.string("person_id"),"display_name":"Synthetic cloud participant"]])
            _ = try await call(store.engine,"sync_capture")
            _ = try await call(replica,"save_record",["kind":"people","fields":["id":marker.string("person_id"),"display_name":"Synthetic participant","notes":"Synthetic offline edit"]])
            _ = try await call(replica,"sync_capture")
            try await sync(store.engine,a);try await sync(replica,b);try await sync(store.engine,a)
            snapshot=try await call(store.engine,"snapshot")
            guard let person=snapshot.records("people").first(where:{$0.id==marker.string("person_id")}),person.string("display_name")=="Synthetic cloud participant",person.string("notes")=="Synthetic offline edit" else { throw SyntaxCloudError("Independent changes did not combine.") }
            report["offline_return_and_independent_merge"]=true;save()
            _ = try await call(store.engine,"save_record",["kind":"people","fields":["id":marker.string("person_id"),"display_name":"Synthetic alternative A"]]);_ = try await call(store.engine,"sync_capture")
            _ = try await call(replica,"save_record",["kind":"people","fields":["id":marker.string("person_id"),"display_name":"Synthetic alternative B"]]);_ = try await call(replica,"sync_capture")
            try await sync(store.engine,a);try await sync(replica,b);try await sync(store.engine,a)
            let state=try await call(store.engine,"sync_status")
            guard let conflict=state.records("conflicts").first,let alternative=conflict.records("alternatives").first(where:{$0.object("value").string("display_name")=="Synthetic alternative B"}) else { throw SyntaxCloudError("Concurrent alternatives were not retained.") }
            _ = try await call(store.engine,"sync_resolve",["id":conflict.id,"version_id":alternative.id]);try await sync(store.engine,a);try await sync(replica,b)
            guard (try await call(replica,"sync_status")).records("conflicts").isEmpty else { throw SyntaxCloudError("Resolution did not converge.") }
            report["conflict_preservation_and_resolution"]=true;save()
            let first=UUID().uuidString,second=UUID().uuidString
            _ = try await a.reservation("acquire",holder:first,name:"Synthetic A")
            var denied=false
            do { _ = try await b.reservation("acquire",holder:second,name:"Synthetic B") } catch { denied=true }
            guard denied else { throw SyntaxCloudError("Two editing reservations were granted.") }
            _ = try await a.reservation("release",holder:first,name:"");_ = try await b.reservation("acquire",holder:second,name:"Synthetic B")
            let stale=try await a.reservation("release",holder:first,name:"");guard stale.0==second else { throw SyntaxCloudError("An earlier reservation released its successor.") }
            _ = try await b.reservation("release",holder:second,name:"")
            report["competing_reservations_and_protected_release"]=true;save()
            let share=CKShare(recordZoneID:a.zoneID);share[CKShare.SystemFieldKey.title]="Syntax synthetic verification" as CKRecordValue;share.publicPermission = .none
            guard let saved=try await a.database.save(share) as? CKShare,saved.publicPermission == .none,saved.participants.allSatisfy({$0.role == .owner}),saved.url != nil else { throw SyntaxCloudError("The owner-only sharing schema check failed.") }
            report["sharing_schema_owner_only"]=true;report["participants_invited"]=0
            _ = try await call(replica,"verify_library");report["status"]="PASS";report["environment"]=Bundle.main.object(forInfoDictionaryKey:"SyntaxCloudKitEnvironment") ?? "Unavailable";report["container"]=id;report["workspace"]=workspace
            store.notice="Synthetic iCloud verification passed. No research data was uploaded."
        } catch { report["status"]="FAIL";report["error"]=error.localizedDescription;store.error="Synthetic iCloud verification: "+error.localizedDescription }
        replica.stop();save()
    }
}
