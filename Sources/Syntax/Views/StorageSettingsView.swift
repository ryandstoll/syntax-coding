import AppKit
import SwiftUI
import EighthClimeDesign

struct StorageSettingsView: View {
    @EnvironmentObject private var store: AppStore
    @State private var working = false
    @State private var message = ""
    @State private var failed = false
    @State private var managing = false
    @State private var selectedBackup: String?
    @State private var restored: String?
    private var locked: Bool { store.storageLocked || store.cloud.busy || working }
    private var backups: [Record] { store.storage.records("backups") }
    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:24) {
                section("Library") {
                    SettingsValueRow("Name",value:store.libraryName)
                    SettingsValueRow("Library",value:LibraryEntry.label(for:store.libraryKind))
                    Button("Manage libraries…") { managing=true }
                }
                EighthClimeRule()
                CloudLibrarySettingsView(cloud:store.cloud)
                section("Backups") {
                    Toggle("Back up automatically when the library changes",isOn:Binding(get:{store.storage.bool("automatic_enabled")},set:{configure(["automatic_enabled":$0])})).disabled(locked)
                    Text("Once daily when idle. Keeps 7 daily and 4 weekly snapshots, plus manual and migration backups.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                    Text(store.storage.string("backup_destination").isEmpty ? "Destination: Backups folder inside this library" : "Destination: "+store.storage.string("backup_destination")).textSelection(.enabled)
                    HStack(spacing:10) {
                        Button("Choose destination…") { chooseDestination() }.disabled(locked)
                        if !store.storage.string("backup_destination").isEmpty { Button("Use library folder") { configure(["backup_destination":""]) }.disabled(locked) }
                        Button("Back up now") { operation("backup") { r in "Backup verified: "+r.string("path") } }.disabled(locked)
                    }
                    Text("Choose a folder on another disk to protect against loss of this Mac’s storage.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                    if !store.storage.string("last_backup_at").isEmpty {
                        Text("Last backup: "+CostFormatting.date(store.storage.string("last_backup_at"))).foregroundStyle(EighthClimeTheme.secondary)
                    }
                    if !store.storage.string("last_error").isEmpty {
                        Label(store.storage.string("last_error"),systemImage:"exclamationmark.circle").foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled)
                    }
                }
                EighthClimeRule()
                section("Recovery") {
                    HStack(spacing:10) {
                        Button("Verify library") { operation("verify_library") { "Integrity verified: \($0.int("assets").formatted()) managed assets." } }.disabled(locked)
                        Button("Restore backup…") { restore(source:nil) }.disabled(locked)
                    }
                    Text("Restore creates a separate, verified library. Your current library and the backup remain in place.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                    if let restored {
                        HStack {
                            Text("Restored library is ready.")
                            Button("Open restored library") { store.manageLibrary("library_open",["path":restored]);self.restored=nil }.disabled(locked)
                            Button("Show in Finder") { store.browseFolder(restored) }
                        }
                    }
                }
                if !backups.isEmpty {
                    section("Backup history") {
                        VStack(spacing:0) {
                            HStack { Text("Created").frame(maxWidth:.infinity,alignment:.leading);Text("Type").frame(width:100,alignment:.leading);Text("Files").frame(width:80,alignment:.trailing) }.font(EighthClimeType.label(12)).foregroundStyle(EighthClimeTheme.secondary).padding(10)
                            EighthClimeRule()
                            ScrollView {
                                LazyVStack(spacing:0) {
                                    ForEach(backups) { backup in
                                        Button { selectedBackup=backup.id } label: {
                                            HStack { Text(CostFormatting.date(backup.string("created_at"))).frame(maxWidth:.infinity,alignment:.leading);Text(backup.string("kind").capitalized).frame(width:100,alignment:.leading);Text(backup.int("files").formatted()).frame(width:80,alignment:.trailing).monospacedDigit() }.padding(10).contentShape(Rectangle())
                                        }.buttonStyle(.plain).foregroundStyle(selectedBackup==backup.id ? EighthClimeTheme.onSelection : EighthClimeTheme.ink).background(selectedBackup==backup.id ? EighthClimeTheme.ink : .clear)
                                        EighthClimeRule()
                                    }
                                }
                            }.frame(height:160)
                        }
                        HStack(spacing:10) {
                            Button("Show backup") { if let selectedBackup { store.browseFolder(selectedBackup) } }.disabled(selectedBackup==nil)
                            Button("Verify backup") { if let selectedBackup { operation("backup_verify",["path":selectedBackup]) { _ in "Backup integrity verified." } } }.disabled(selectedBackup==nil || locked)
                            Button("Restore selected…") { restore(source:selectedBackup) }.disabled(selectedBackup==nil || locked)
                        }
                    }
                }
                if working || store.managingLibrary || store.automaticBackupRunning { HStack { ProgressView().controlSize(.small);Text("Verifying and saving…") } }
                if !message.isEmpty { Text(message).foregroundStyle(failed ? EighthClimeTheme.danger : EighthClimeTheme.secondary).textSelection(.enabled) }
                if store.active { Text("Pause coding and let active requests finish before changing storage.").foregroundStyle(EighthClimeTheme.secondary) }
            }.frame(maxWidth:.infinity,alignment:.leading).padding(24)
        }.task(id:store.libraryGeneration) { selectedBackup=nil;message="";restored=nil;await store.refreshStorage() }
        .sheet(isPresented:$managing) { LibraryManagerView().environmentObject(store) }
    }
    private func section<Content:View>(_ title:String,@ViewBuilder content:()->Content)->some View {
        VStack(alignment:.leading,spacing:12) { Text(title).font(EighthClimeType.label(13));content() }
    }
    private func operation(_ method:String,_ params:[String:Any]=[:],success:@escaping (Record)->String) {
        guard !locked else { return };working=true;store.managingLibrary=true;message=""
        Task {
            defer { working=false;store.managingLibrary=false }
            do { let result=try await store.call(method,params);message=success(result);failed=false;await store.refreshStorage() }
            catch { failed=true;message=error.localizedDescription;await store.refreshStorage() }
        }
    }
    private func configure(_ values:[String:Any]) { operation("storage_configure",values) { _ in "Backup settings saved." } }
    private func chooseDestination() {
        let panel=NSOpenPanel();panel.title="Choose backup destination";panel.canChooseDirectories=true;panel.canChooseFiles=false;panel.canCreateDirectories=true
        if panel.runModal() == .OK,let url=panel.url { configure(["backup_destination":url.path]) }
    }
    private func restore(source:String?) {
        var path=source
        if path==nil {
            let panel=NSOpenPanel();panel.title="Choose a Syntax backup";panel.canChooseDirectories=true;panel.canChooseFiles=false;panel.treatsFilePackagesAsDirectories=true
            guard panel.runModal() == .OK,let url=panel.url else { return };path=url.path
        }
        let save=NSSavePanel();save.title="Restore into a new library";save.nameFieldStringValue="Restored Research.syntaxlibrary";save.canCreateDirectories=true
        guard save.runModal() == .OK,let url=save.url,let path else { return }
        operation("library_restore",["source":path,"destination":url.path]) { result in restored=result.string("path");return "Restored and verified. Open it when you are ready." }
    }
}
