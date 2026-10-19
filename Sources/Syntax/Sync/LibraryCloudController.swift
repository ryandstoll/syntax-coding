import AppKit
import CloudKit
import Combine

/// Native CloudKit owns networking; the engine remains the only database writer.
@MainActor final class LibraryCloudController: ObservableObject {
    @Published private(set) var connection: SyntaxCloudConnection?
    @Published private(set) var summary=Record()
    @Published private(set) var busy=false
    @Published private(set) var message="On this Mac"
    @Published private(set) var transfer=CloudTransferProgress(phase:"Ready")
    @Published private(set) var syncStarted:Date?
    @Published var error: String?
    @Published private(set) var libraries: [SyntaxCloudLibrary]=[]
    @Published private(set) var members: [SyntaxCloudMember]=[]
    @Published private(set) var reservationExpires=Date.distantPast
    @Published private(set) var invitationURL: URL?
    private weak var store: AppStore?
    private var loop: Task<Void,Never>?
    private var activityTask:Task<Void,Never>?
    private var syncTask:Task<Void,Error>?
    private let operations=CloudOperationPool()
    private var retryNotBefore=Date.distantPast
    private var failureCount=0
    private var root: URL?
    private var holder=UUID().uuidString.lowercased()
    private var sharingKnown=false
    private var reservationTask:Task<Date,Error>?
    private var queuedInvitation: CKShare.Metadata?
    let mutations: Set<String>=["set_person_role","save_record","save_profile","save_relationship","save_research_field","import_transcript","codebook_save","codebook_delete","codebook_restore","codebook_draft","codebook_draft_discard","codebook_draft_publish","configuration_save","configuration_archive","link_project_person","link_project_organization","permit_codebook","queue_run","queue_experiment","manual_save","select_target","annotation","pricing_refresh","estimate_run"]
    var containerID: String? { guard AppEnvironment.current.isProduction else { return nil }; return Bundle.main.object(forInfoDictionaryKey:"SyntaxCloudKitContainer") as? String }
    var available: Bool { containerID != nil }
    var shared: Bool { connection != nil && (!sharingKnown || connection?.shared == true || connection?.scope == "shared") }
    var editing: Bool { reservationExpires>Date() }
    var libraryLabel: String { connection == nil ? "On this Mac" : shared ? "Shared library" : "iCloud library" }
    init(store: AppStore? = nil, connection: SyntaxCloudConnection? = nil, root: URL? = nil) { self.store=store;self.connection=connection;self.root=root }
    private func call(_ method: String,_ params: [String:Any]=[:]) async throws -> Record {
        guard let store else { throw SyntaxCloudError("The local library is unavailable.") }
        try Task.checkCancellation()
        let result=Record(try await store.engine.call(method,params))
        try Task.checkCancellation();return result
    }
    private var directory: URL { (root ?? store!.engine.library).appendingPathComponent("Workspace Sync") }
    private func transport() throws -> SyntaxCloudTransport {
        guard let connection,connection.container==containerID,["private","shared"].contains(connection.scope),UUID(uuidString:connection.workspace) != nil,connection.zone=="Syntax-"+connection.workspace,!connection.account.isEmpty else { throw SyntaxCloudError("Install the signed iCloud-enabled Syntax release to connect.") }
        let value=SyntaxCloudTransport(connection:connection,directory:directory,pool:operations)
        value.progress={ [weak self] in self?.updateProgress($0) };return value
    }
    private func saveConnection() throws {
        guard let connection else { return }
        try FileManager.default.createDirectory(at:directory,withIntermediateDirectories:true)
        try JSONEncoder().encode(connection).write(to:directory.appendingPathComponent("Cloud Connection.json"),options:.atomic)
    }
    func attach() async {
        guard AppEnvironment.current.isProduction else { message="iCloud is disabled in development and QA.";return }
        guard let store else { return }
        if root != store.engine.library {
            guard !busy else { return }
            root=store.engine.library;reservationExpires = .distantPast;members=[];libraries=[];error=nil;sharingKnown=false;holder=UUID().uuidString.lowercased()
            connection=nil
            let path=directory.appendingPathComponent("Cloud Connection.json")
            if FileManager.default.fileExists(atPath:path.path) {
                do { connection=try JSONDecoder().decode(SyntaxCloudConnection.self,from:Data(contentsOf:path));sharingKnown=true }
                catch { self.error="The saved iCloud connection needs recovery. Its file was retained. "+error.localizedDescription }
            }
            await refresh()
        }
        guard loop==nil else { return }
        loop=Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for:.seconds(30));guard let self,!Task.isCancelled else { return }
                if self.connection?.enabled==true,Date()>=self.retryNotBefore,!self.busy,self.store?.installingUpdate != true,self.store?.managingLibrary != true {
                    do { try await self.synchronize() } catch { self.failed(error) }
                }
            }
        }
    }
    func refresh() async {
        do {
            summary=try await call("sync_status")
            guard connection?.workspace==nil || connection?.workspace==summary.string("workspace") else { throw SyntaxCloudError("The saved cloud connection belongs to a different library. Sync is stopped.") }
            message=connection == nil ? "On this Mac" : connection?.enabled==true ? "Ready to sync" : "Sync paused"
            if connection?.enabled==true,available { try await refreshMembers() }
        } catch { failed(error) }
    }
    private func updateProgress(_ value:CloudTransferProgress) {
        transfer=value
        CloudSyncDiagnostics.record(directory:directory,phase:value.phase,completed:value.completed,total:value.total)
    }
    private func finishedActivity() {
        if let syncStarted { CloudSyncDiagnostics.record(directory:directory,phase:connection?.enabled==false ? "Paused":"Finished",seconds:Date().timeIntervalSince(syncStarted)) }
        busy=false;syncStarted=nil
        if connection?.enabled==false { message="Sync paused";transfer = .init(phase:"Sync paused") }
    }
    private func failed(_ error: Error) {
        CloudSyncDiagnostics.record(directory:directory,phase:transfer.phase,error:error)
        if error is CancellationError || (error as? CKError)?.code == .operationCancelled {
            message=connection?.enabled==false ? "Sync paused":"Sync stopped";return
        }
        failureCount+=1
        retryNotBefore=Date().addingTimeInterval(max(CloudImmutableUploader.serverRetryAfter(error) ?? 0,min(300,Double(failureCount)*30)))
        self.error=error.localizedDescription;message="Sync needs attention"
        if error is SyntaxCloudAccountChanged { connection?.enabled=false;try? saveConnection();reservationExpires = .distantPast }
    }
    func perform(_ operation: @escaping () async throws -> Void) {
        guard !busy,store?.installingUpdate != true,store?.managingLibrary != true else { return }
        busy=true;error=nil;syncStarted=Date()
        activityTask=Task {
            defer { finishedActivity();activityTask=nil }
            do { try await operation();try Task.checkCancellation() } catch { failed(error) }
        }
    }
    func connect() {
        perform {
            guard let id=self.containerID else { throw SyntaxCloudError("Install the signed iCloud-enabled build to connect.") }
            let local=try await self.call("sync_status")
            let container=CKContainer(identifier:id)
            guard try await self.operations.value({ try await container.accountStatus() }) == .available else { throw SyntaxCloudError("Sign in to iCloud in System Settings first.") }
            if self.connection==nil {
                let workspace=local.string("workspace")
                let c=SyntaxCloudConnection(container:id,workspace:workspace,zone:"Syntax-"+workspace,owner:CKCurrentUserDefaultName,scope:"private",account:try await self.operations.value({try await container.userRecordID()}).recordName,enabled:true)
                try await SyntaxCloudTransport(connection:c,directory:self.directory,pool:self.operations).prepareOwner(workspace:workspace,name:self.store?.libraryName ?? "Research library")
                try Task.checkCancellation();self.connection=c
            } else { try await self.transport().checkAccount();try Task.checkCancellation();self.connection?.enabled=true }
            if !local.bool("enabled") { self.summary=try await self.call("sync_enable") }
            try self.saveConnection();try await self.synchronizeBody()
        }
    }
    func pause() {
        guard connection != nil else { return }
        let prior=connection?.enabled;connection?.enabled=false
        do { try saveConnection() } catch { connection?.enabled=prior ?? true;failed(error);return }
        reservationExpires = .distantPast
        activityTask?.cancel();syncTask?.cancel();reservationTask?.cancel();operations.cancelAll()
        message=busy ? "Pausing sync…":"Sync paused";error=nil
        updateProgress(.init(phase:busy ? "Pausing sync · finishing any local save":"Sync paused"))
    }
    func synchronize() async throws {
        guard !busy,connection?.enabled==true else { return }
        busy=true;error=nil;syncStarted=Date()
        let task=Task { try await self.synchronizeBody() };syncTask=task
        defer { finishedActivity();syncTask=nil }
        try await task.value
    }
    func syncNow() { perform { try await self.synchronizeBody() } }
    private func synchronizeBody() async throws {
        guard connection?.enabled==true,let store,!store.installingUpdate else { return }
        updateProgress(.init(phase:"Checking iCloud connection"))
        let identity=try await call("sync_status")
        guard connection?.workspace==identity.string("workspace") else { throw SyntaxCloudError("The cloud connection belongs to another library. Sync is stopped.") }
        let cloud=try transport();try await cloud.checkAccount();try await refreshMembers()
        let name=try await cloud.libraryName()
        if name != store.libraryName {
            store.storage=try await call("sync_name",["name":name]);store.libraryCatalog.remember(store.storage);store.libraries=store.libraryCatalog.entries
        }
        if editing { try await reserve() }
        message="Syncing…"
        updateProgress(.init(phase:"Preparing local changes"))
        let capture=try await call("sync_capture");summary=capture
        let packets=try await outgoing()
        for (index,packet) in packets.enumerated() {
            try Task.checkCancellation()
            cloud.progress={ [weak self] value in
                var value=value
                if packets.count>1 { value.phase+=" · change \(index+1) of \(packets.count)" }
                self?.updateProgress(value)
            }
            try await cloud.upload(packet);_ = try await call("sync_published",["id":packet.id])
        }
        cloud.progress={ [weak self] in self?.updateProgress($0) }
        try await cloud.download { path in _ = try await self.call("sync_receive",["path":path.path]) }
        summary=try await call("sync_status");try Task.checkCancellation();connection?.lastSync=Date();try saveConnection();failureCount=0;retryNotBefore = .distantPast
        message=summary.records("conflicts").isEmpty && summary.int("waiting")==0 && summary.records("failures").isEmpty ? "Up to date" : "Sync needs attention"
        error=summary.string("error").isEmpty ? nil : summary.string("error")
        await store.refresh()
    }
    private func outgoing() async throws -> [SyntaxSyncPacket] {
        let value=try await call("sync_pending")
        return try JSONDecoder().decode([SyntaxSyncPacket].self,from:JSONSerialization.data(withJSONObject:value.values["packets"] ?? []))
    }
    func beforeMutation(_ method: String) async throws {
        guard mutations.contains(method) else { return }
        if shared {
            guard connection?.enabled==true else { throw SyntaxCloudError("Resume sync before editing this shared library.") }
            if !editing || reservationExpires.timeIntervalSinceNow<45 { try await reserve() }
        }
    }
    private func reserve() async throws {
        if let reservationTask { reservationExpires=try await reservationTask.value;return }
        let task=Task<Date,Error> {
            let cloud=try self.transport();let result=try await cloud.reservation("acquire",holder:self.holder,name:NSFullUserName()+" · "+(Host.current().localizedName ?? "Mac"))
            guard result.0==self.holder else { throw SyntaxCloudError("Editing is reserved on another Mac.") }
            _ = try await self.call("sync_policy",["library_id":self.connection!.workspace,"expires_at":result.1.timeIntervalSince1970])
            return result.1
        }
        reservationTask=task;defer { reservationTask=nil }
        reservationExpires=try await task.value
    }
    func reserveEditing() { perform { try await self.reserve() } }
    func releaseEditing() {
        perform {
            guard self.store?.sheet==nil else { throw SyntaxCloudError("Save and close the editor before finishing shared-library editing.") }
            try await self.synchronizeBody()
            _ = try await self.transport().reservation("release",holder:self.holder,name:"")
            self.reservationExpires = .distantPast
            _ = try await self.call("sync_policy",[:])
        }
    }
    private func refreshMembers() async throws {
        let cloud=try transport();let share=try await cloud.share()
        connection?.shared=connection?.scope=="shared" || share?.participants.contains(where:{$0.role != .owner})==true;sharingKnown=true;try saveConnection()
        store?.rememberCurrentLibrary()
        members=(share?.participants ?? []).map { p in
            let name=p.userIdentity.nameComponents.map { PersonNameComponentsFormatter().string(from:$0) } ?? p.userIdentity.lookupInfo?.emailAddress ?? "Invited member"
            return SyntaxCloudMember(id:p.userIdentity.userRecordID?.recordName ?? UUID().uuidString,name:p.role == .owner ? name+" (owner)" : name,permission:p.permission == .readOnly ? "Read only":"Can edit",status:p.acceptanceStatus == .accepted ? "Accepted":"Invited")
        }
    }
    func invite(email: String,readOnly: Bool) {
        perform {
            guard let store=self.store,store.sheet==nil else { throw SyntaxCloudError("Finish editing before sharing the library.") }
            try await self.synchronizeBody()
            self.invitationURL=try await self.transport().invitation(email:email,name:store.libraryName,readOnly:readOnly)
            try await self.refreshMembers()
        }
    }
    func removeMember(_ id: String) { perform { try await self.transport().removeMember(id);try await self.refreshMembers() } }
    func findLibraries() {
        perform {
            guard let id=self.containerID else { throw SyntaxCloudError("Install the signed iCloud-enabled build first.") }
            let container=CKContainer(identifier:id);guard try await self.operations.value({ try await container.accountStatus() }) == .available else { throw SyntaxCloudError("Sign in to iCloud in System Settings first.") }
            var choices=[SyntaxCloudLibrary]()
            for (scope,db) in [("private",container.privateCloudDatabase),("shared",container.sharedCloudDatabase)] {
                for zone in try await db.allRecordZones() where zone.zoneID.zoneName.hasPrefix("Syntax-") {
                    let r=try await db.record(for:.init(recordName:"workspace",zoneID:zone.zoneID))
                    guard let workspace=r["workspaceID"] as? String,UUID(uuidString:workspace) != nil,zone.zoneID.zoneName=="Syntax-"+workspace,r["protocolVersion"] as? Int==1 else { continue }
                    choices.append(.init(id:workspace,name:r["name"] as? String ?? "Research library",zone:zone.zoneID,scope:scope))
                }
            }
            self.libraries=choices.sorted{$0.name<$1.name}
        }
    }
    func download(_ choice: SyntaxCloudLibrary) { perform { try await self.install(choice) } }
    private func install(_ choice: SyntaxCloudLibrary) async throws {
        guard let store,let id=containerID,!store.storageLocked else { throw SyntaxCloudError("Finish editing and pause local coding before opening another library.") }
        if store.libraries.contains(where: { entry in
            guard let data=try? Data(contentsOf:URL(fileURLWithPath:entry.path).appendingPathComponent("Workspace Sync/Cloud Connection.json")),let c=try? JSONDecoder().decode(SyntaxCloudConnection.self,from:data) else { return false };return c.workspace==choice.id
        }) { throw SyntaxCloudError("This library is already on this Mac. Select it from the library menu.") }
        let location=LibraryCatalog.defaultLibrary.deletingLastPathComponent().appendingPathComponent(UUID().uuidString+".syntaxlibrary")
        let result=try await call("library_create",["path":location.path,"name":choice.name]);root=location
        connection=nil;reservationExpires = .distantPast
        do {
            _ = try await call("sync_enable",["workspace":choice.id])
            let container=CKContainer(identifier:id)
            connection=SyntaxCloudConnection(container:id,workspace:choice.id,zone:choice.zone.zoneName,owner:choice.zone.ownerName,scope:choice.scope,account:try await self.operations.value({try await container.userRecordID()}).recordName,enabled:true,shared:choice.scope=="shared")
            try saveConnection();await store.acceptLibrary(result);try await synchronizeBody()
        } catch { await store.acceptLibrary(result);throw error }
    }
    func join(url: String) {
        perform {
            guard let id=self.containerID,let link=URL(string:url),link.scheme=="https",link.host=="www.icloud.com" || link.host=="icloud.com" else { throw SyntaxCloudError("Paste an iCloud sharing invitation link.") }
            let metadata=try await CKContainer(identifier:id).shareMetadata(for:link);try await self.acceptBody(metadata)
        }
    }
    func accept(_ metadata: CKShare.Metadata) { perform { try await self.acceptBody(metadata) } }
    private func acceptBody(_ metadata: CKShare.Metadata) async throws {
        guard let id=containerID,metadata.containerIdentifier==id,metadata.share.recordID.zoneID.zoneName.hasPrefix("Syntax-"),let workspace=metadata.share.recordID.zoneID.zoneName.split(separator:"-").dropFirst().joined(separator:"-") as String?,UUID(uuidString:workspace) != nil else { throw SyntaxCloudError("This invitation belongs to another app or is invalid.") }
        guard store?.sheet==nil,store?.active != true else { queuedInvitation=metadata;throw SyntaxCloudError("An invitation is waiting. Finish editing and pause local coding, then accept it in Settings → Storage.") }
        let results=try await CKContainer(identifier:id).accept([metadata]);guard let result=results[metadata] else { throw SyntaxCloudError("Apple did not confirm the invitation.") };_ = try result.get()
        try await install(.init(id:workspace,name:metadata.share[CKShare.SystemFieldKey.title] as? String ?? "Shared research",zone:metadata.share.recordID.zoneID,scope:"shared"));queuedInvitation=nil
    }
    var hasWaitingInvitation: Bool { queuedInvitation != nil }
    func acceptWaiting() { if let queuedInvitation { accept(queuedInvitation) } }
    func resolve(_ id: String,version: String) {
        perform {
            if self.shared { try await self.reserve() }
            self.summary=try await self.call("sync_resolve",["id":id,"version_id":version]);try await self.synchronizeBody()
        }
    }
    func rename(_ name:String) async throws {
        if connection != nil { try await transport().renameLibrary(name) }
    }
    func prepareForLibraryChange() async throws {
        guard !busy else { throw SyntaxCloudError("Let the library finish syncing before switching libraries.") }
        if editing { try await synchronize();_ = try await transport().reservation("release",holder:holder,name:"");reservationExpires = .distantPast }
    }
}
