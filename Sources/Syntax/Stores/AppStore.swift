import AppKit
import Combine
import Foundation
@MainActor final class AppStore: ObservableObject {
    @Published var snapshot=Record()
    @Published var savedCodebook:Record?
    @Published var route:Destination = .results
    @Published var sheet:AppSheet?
    @Published var error:String?
    @Published var notice:String?
    @Published var busy=false
    @Published var connected=Record()
    @Published var projectFilter=""
    @Published var participantFilter=""
    @Published var sessionFilter=""
    @Published var dimensionFilter=""
    @Published var runFilter=""
    @Published var codeFilter=""
    @Published var query=""
    @Published var resultTab="Assessments"
    @Published var rows:[Record]=[]
    @Published var total=0
    @Published var page=0
    @Published var descriptives=Record()
    @Published var evidence=Record()
    @Published var selectedAssessment:String?
    var pendingResultAssessment:String?
    @Published var pendingImportPaths:[String]=[]
    private var importReady=false
    @Published var pendingRunSetup=false
    @Published var pendingImportSetup=false
    @Published var researchSelection:String?
    @Published var initialPreparations=Set<String>()
    @Published var storage=Record()
    @Published var installingUpdate=false
    @Published var updatePrepared=false
    @Published var automaticBackupRunning=false
    @Published var managingLibrary=false
    @Published var libraryGeneration=UUID()
    @Published var libraries:[LibraryEntry]=[]
    let libraryCatalog=LibraryCatalog()
    private var started=false
    var libraryName:String { storage.string("name").isEmpty ? "Research library" : storage.string("name") }
    var libraryKind:String { cloud.connection == nil ? "local" : cloud.shared ? "shared":"personal" }
    func rememberCurrentLibrary() { libraryCatalog.remember(storage,kind:libraryKind);libraries=libraryCatalog.entries }
    var storageLocked:Bool { active || managingLibrary || automaticBackupRunning || installingUpdate || busy || sheet != nil || runs.contains { $0.bool("is_local") && $0.string("state")=="queued" && $0.string("execution_mode")=="model" } }
    private var cloudSubscription:AnyCancellable?
    lazy var cloud:LibraryCloudController = {
        let value=LibraryCloudController(store:self)
        cloudSubscription=value.objectWillChange.sink { [weak self] _ in self?.objectWillChange.send() }
        return value
    }()
    let engine:EngineClient
    private var refreshTask:Task<Void,Never>?
    var libraryEntries:[LibraryEntry] {
        libraries.isEmpty ? [LibraryEntry(path:engine.library.path,name:libraryName,kind:libraryKind)] : libraries
    }
    func sessionIDs(for project:String)->Set<String> {
        Set(snapshot.records("project_sessions").filter{$0.string("project_id")==project}.map{$0.string("session_id")})
    }
    func transcripts(for project:String,preparedOnly:Bool=false)->[Record] {
        let sessions=sessionIDs(for:project)
        return transcripts.filter{sessions.contains($0.string("session_id")) && (!preparedOnly || !$0.string("preparation_id").isEmpty)}
    }
    var projects:[Record] { snapshot.records("projects") }
    var transcripts:[Record] { snapshot.records("transcripts") }
    var people:[Record] { snapshot.records("people") }
    var dimensions:[Record] { snapshot.records("dimensions") }
    var runs:[Record] { snapshot.records("runs") }
    var active:Bool { runs.contains { $0.bool("is_local") && ["running","preflight","pausing","cancelling"].contains($0.string("state")) } }
    var filters:[String:Any] { ["project_id":projectFilter,"person_id":participantFilter,"session_id":sessionFilter,"dimension_id":dimensionFilter,"run_id":runFilter,"code_id":codeFilter,"query":query] }
    init() {
        let args=ProcessInfo.processInfo.arguments
        let library:URL
        if let i=args.firstIndex(of:"--library") ?? args.firstIndex(of:"--verification-library"),args.count>i+1 { library=URL(fileURLWithPath:args[i+1]) }
        else if let selected=libraryCatalog.selected { library=selected }
        else if AppEnvironment.current.isProduction, let root=Bundle.main.object(forInfoDictionaryKey:"SyntaxDevelopmentRoot") as? String,FileManager.default.fileExists(atPath:root+"/Development Library/Workspace.syntaxlibrary/Research.sqlite") { library=URL(fileURLWithPath:root).appendingPathComponent("Development Library/Workspace.syntaxlibrary") }
        else { library=LibraryCatalog.defaultLibrary }
        engine=EngineClient(library:library)
        engine.onEvent={ [weak self] event in
            guard let self else { return }
            switch event["event"] as? String {
            case "ready":
                self.cloud.mutations=Set(event["mutations"] as? [String] ?? [])
                self.scheduleRefresh()
            case "changed":self.scheduleRefresh()
            case "auth_url":if let string=event["url"] as? String,let url=URL(string:string) { NSWorkspace.shared.open(url) }
            case "service_error":self.error=event["error"] as? String
            case "storage_busy":self.automaticBackupRunning=event["busy"] as? Bool ?? false
            case "storage_updated":Task { await self.refreshStorage() }
            case "storage_error":self.notice="Automatic backup needs attention. Open Settings → Storage."
            default:break
            }
        }
    }
    func start() async {
        guard !started else { return };started=true
        do {
            if let selected=libraryCatalog.selected,!FileManager.default.fileExists(atPath:selected.appendingPathComponent("Research.sqlite").path) {
                throw NSError(domain:"Syntax",code:1,userInfo:[NSLocalizedDescriptionKey:"The selected library is unavailable at "+selected.path+". Reconnect its storage and reopen Syntax. No replacement library was created."])
            }
            try engine.start();await refresh();await refreshStorage()
            if AppEnvironment.current.simulated { connected=try await call("account",["action":"status"]) }
            // Explicit --library launches are isolated fixtures and never migrate or
            // alter the user's selected-library preference.
            if AppEnvironment.current.isProduction,!ProcessInfo.processInfo.arguments.contains("--library"),libraryCatalog.selected==nil,
               let root=Bundle.main.object(forInfoDictionaryKey:"SyntaxDevelopmentRoot") as? String,
               engine.library.path.hasPrefix(root+"/Development Library/"),!active {
                let destination=LibraryCatalog.defaultLibrary
                if !FileManager.default.fileExists(atPath:destination.path) {
                    do {
                        let moved=try await call("library_move",["destination":destination.path])
                        await acceptLibrary(moved)
                        notice="Library moved to Application Support and verified. The original development copy was retained."
                    } catch { notice="Your library remains at its original location. Move it in Settings → Storage when ready. "+error.localizedDescription }
                }
            }
            libraryCatalog.remember(storage);libraries=libraryCatalog.entries
            _=try await call("storage_tick");await refreshStorage()
            await cloud.attach();rememberCurrentLibrary()
            if ProcessInfo.processInfo.arguments.contains("--verify-cloud") { await CloudLibraryVerification.run(self) }
            importReady=true;if !pendingImportPaths.isEmpty && sheet==nil { importFiles() }
        } catch { self.error=error.localizedDescription }
    }
    func refreshStorage() async {
        do { storage=try await call("storage_status") } catch { self.error=error.localizedDescription }
    }
    func acceptLibrary(_ status:Record) async {
        refreshTask?.cancel();engine.library=URL(fileURLWithPath:status.string("library_path"));storage=status
        snapshot=Record();rows=[];total=0;page=0;evidence=Record();descriptives=Record();selectedAssessment=nil
        pendingResultAssessment=nil;researchSelection=nil;savedCodebook=nil;initialPreparations=[]
        projectFilter="";participantFilter="";sessionFilter="";dimensionFilter="";runFilter="";codeFilter="";query=""
        route = .results;libraryGeneration=UUID();connected=Record()
        libraryCatalog.remember(status);libraries=libraryCatalog.entries
        await refresh();await refreshStorage();await cloud.attach();rememberCurrentLibrary()
    }
    func manageLibrary(_ method:String,_ params:[String:Any]=[:]) {
        guard !storageLocked && !cloud.busy else { error="Finish editing, pause the queue, and let active coding finish before managing libraries.";return }
        managingLibrary=true
        Task {
            defer { managingLibrary=false }
            do {
                try await cloud.prepareForLibraryChange()
                if method=="library_rename",let name=params["name"] as? String { try await cloud.rename(name) }
                let result:Record
                if !engine.running,["library_open","library_create"].contains(method),let path=params["path"] as? String {
                    let exists=FileManager.default.fileExists(atPath:URL(fileURLWithPath:path).appendingPathComponent("Research.sqlite").path)
                    guard (method=="library_open" && exists) || (method=="library_create" && !FileManager.default.fileExists(atPath:path)) else {
                        throw NSError(domain:"Syntax",code:1,userInfo:[NSLocalizedDescriptionKey:"Choose an existing complete library to open, or a new location to create one."])
                    }
                    guard !FileManager.default.fileExists(atPath:URL(fileURLWithPath:path).appendingPathComponent("Backup Manifest.json").path) else {
                        throw NSError(domain:"Syntax",code:1,userInfo:[NSLocalizedDescriptionKey:"Restore this backup before opening it."])
                    }
                    engine.library=URL(fileURLWithPath:path);try engine.start()
                    result=try await call("storage_status")
                    importReady=true
                } else { result=try await call(method,params) }
                if ["library_open","library_create","library_move"].contains(method) { await acceptLibrary(result) }
                else { await refreshStorage();rememberCurrentLibrary() }
                if method=="library_move" { notice="Library moved and verified. The original copy was retained at "+result.string("original_path") }
            } catch { self.error=error.localizedDescription }
        }
    }
    func chooseLibrary(create:Bool) {
        guard !storageLocked else { return }
        if create {
            let panel=NSSavePanel();panel.title="New Syntax library";panel.nameFieldStringValue="Research.syntaxlibrary";panel.canCreateDirectories=true
            if panel.runModal() == .OK,let url=panel.url { manageLibrary("library_create",["path":url.path,"name":url.deletingPathExtension().lastPathComponent]) }
        } else {
            let panel=NSOpenPanel();panel.title="Open Syntax library";panel.canChooseDirectories=true;panel.canChooseFiles=false;panel.treatsFilePackagesAsDirectories=true
            if panel.runModal() == .OK,let url=panel.url { manageLibrary("library_open",["path":url.path]) }
        }
    }
    func call(_ method:String,_ params:[String:Any]=[:]) async throws -> Record {
        try await cloud.beforeMutation(method)
        return Record(try await engine.call(method,params))
    }
    func perform(_ operation:@escaping () async throws -> Void) {
        Task { busy=true;defer { busy=false };do { try await operation() } catch { self.error=error.localizedDescription } }
    }
    func scheduleRefresh() {
        refreshTask?.cancel()
        refreshTask=Task {
            try? await Task.sleep(for:.milliseconds(150))
            guard !Task.isCancelled else { return }
            refreshTask=nil
            await refresh()
        }
    }
    func refresh() async {
        guard !installingUpdate else { return }
        // A save may explicitly await the refresh already scheduled by its changed event.
        refreshTask?.cancel()
        refreshTask=nil
        do { snapshot=try await call("snapshot");await loadResults() } catch { self.error=error.localizedDescription }
    }
    func loadResults() async {
        guard !installingUpdate else { return }
        do {
            if resultTab=="Descriptives" { descriptives=try await call("descriptives",["filters":filters]) }
            else { let result=try await call(resultTab=="Assignments" ? "assignments":"results",["filters":filters,"offset":page*250,"limit":250]);rows=result.records("rows");total=result.int("total") }
        } catch { self.error=error.localizedDescription }
    }
    func inspect(_ id:String) {
        selectedAssessment=id
        perform { self.evidence=try await self.call("assessment_detail",["id":id]) }
    }
    func openRunResults(_ run:Record,assessmentID:String?=nil) {
        perform {
            var location:Record?
            if let assessmentID { location=try await self.call("run_result_location",["run_id":run.id,"id":assessmentID]) }
            self.pendingResultAssessment=assessmentID
            self.selectedAssessment=nil;self.evidence=Record()
            self.query="";self.codeFilter="";self.participantFilter="";self.sessionFilter="";self.dimensionFilter=""
            self.projectFilter=run.string("project_id");self.runFilter=run.id
            self.resultTab="Assessments";self.page=location?.int("page") ?? 0
            self.route = .results
        }
    }
    func permitCodebooks(_ promptIDs:Set<String>,for project:String) async throws {
        let versions=Set(snapshot.records("prompts").filter{promptIDs.contains($0.id)}.map{$0.string("codebook_version_id")})
        for version in versions {
            _=try await call("permit_codebook",["project_id":project,"codebook_version_id":version])
        }
    }
    func saveRecord(_ kind:String,_ fields:[String:Any]) async throws { _=try await call("save_record",["kind":kind,"fields":fields]);await refresh() }
    func browseFolder(_ path:String) { NSWorkspace.shared.open(URL(fileURLWithPath:path)) }
    func exportData() {
        let panel=NSSavePanel();panel.title="Export coding data";panel.nameFieldStringValue="Syntax Data "+ISO8601DateFormatter().string(from:Date()).replacingOccurrences(of:":",with:"-");panel.canCreateDirectories=true
        if panel.runModal() == .OK,let url=panel.url { perform { let r=try await self.call("export",["destination":url.path,"filters":self.filters]);self.notice="Exported \(r.int("assessments")) assessments and \(r.int("assignments")) assignments.";self.browseFolder(url.path) } }
    }
    func exportResearch(_ projectID:String?=nil) {
        let panel=NSSavePanel();panel.title="Export research records";panel.nameFieldStringValue="Syntax Research "+ISO8601DateFormatter().string(from:Date()).replacingOccurrences(of:":",with:"-");panel.canCreateDirectories=true
        if panel.runModal() == .OK,let url=panel.url {
            perform {
                let filters:[String:Any]=projectID.map{["project_id":$0]} ?? [:]
                let result=try await self.call("export",["kind":"research","destination":url.path,"filters":filters])
                self.notice="Research export complete: \(result.int("people")) people; \(result.int("organizations")) organization records."
                self.browseFolder(url.path)
            }
        }
    }
    func receiveImports(_ paths:[String]) {
        guard !paths.isEmpty else { return }
        pendingImportPaths += paths.filter { !pendingImportPaths.contains($0) }
        if importReady && sheet==nil { importFiles() }
    }
    func importFiles() { guard !managingLibrary && !installingUpdate else { return };sheet=AppSheet(kind:.importing) }
    func importFromRunSetup() { pendingImportSetup=true;sheet=nil }
    func newRun(_ preps:Set<String>=[]) { guard !managingLibrary && !installingUpdate else { return };initialPreparations=preps;sheet=AppSheet(kind:.run) }
}
