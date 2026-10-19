import AppKit
import CloudKit
import SwiftUI
import EighthClimeDesign
@main struct SyntaxApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate
    @StateObject private var store=AppStore()
    @StateObject private var updates=AppUpdateController()
    @AppStorage("appearance",store:AppEnvironment.current.defaults) private var appearance="System"
    private var colorScheme:ColorScheme? { appearance=="Light" ? .light:appearance=="Dark" ? .dark:nil }
    init() { EighthClimeFonts.register() }
    var body:some Scene {
        WindowGroup(AppEnvironment.current.label,id:"workspace") {
            ContentView().environmentObject(store).environmentObject(updates).modifier(EighthClimeInterface()).preferredColorScheme(colorScheme).frame(minWidth:1040,minHeight:650).onAppear { AppDelegate.store=store;AppDelegate.updates=updates;updates.attach(store);store.receiveImports(AppDelegate.pendingImportPaths);AppDelegate.pendingImportPaths=[];if let metadata=AppDelegate.pendingShare { AppDelegate.pendingShare=nil;store.cloud.accept(metadata) } }.task { await store.start() }.onOpenURL { url in if url.isFileURL { store.receiveImports([url.path]) } }
        }.defaultSize(width:1400,height:900)
        .commands {
            CommandGroup(after:.appInfo) { UpdateMenuCommand(updates:updates) }
            CommandGroup(after:.newItem) {
                Button("Import transcripts…") { store.importFiles() }.keyboardShortcut("i",modifiers:[.command,.shift])
                Button("New coding run…") { store.newRun() }.keyboardShortcut("n",modifiers:[.command,.shift])
                Divider()
                Button("New library…") { store.chooseLibrary(create:true) }.disabled(store.storageLocked)
                Button("Open library…") { store.chooseLibrary(create:false) }.disabled(store.storageLocked)
                Divider()
                Button("New dimension…") { store.sheet=AppSheet(kind:.codebook(nil)) }
            }
            CommandGroup(after:.importExport) { Button("Export coding data…") { store.exportData() }.keyboardShortcut("e",modifiers:[.command,.shift]) }
        }
        Settings { SettingsView().environmentObject(store).environmentObject(updates).modifier(EighthClimeInterface()).preferredColorScheme(colorScheme).frame(width:900,height:760) }
    }
}
@MainActor final class AppDelegate:NSObject,NSApplicationDelegate {
    static weak var store:AppStore?
    static weak var updates:AppUpdateController?
    static var pendingImportPaths:[String]=[]
    static var pendingShare:CKShare.Metadata?
    func application(_ application:NSApplication,userDidAcceptCloudKitShareWith metadata:CKShare.Metadata) {
        guard AppEnvironment.current.isProduction else { return }
        if let store=Self.store { store.cloud.accept(metadata) } else { Self.pendingShare=metadata }
    }
    func application(_ application:NSApplication,open urls:[URL]) {
        let paths=urls.filter(\.isFileURL).map(\.path)
        if let store=Self.store { store.receiveImports(paths) } else { Self.pendingImportPaths += paths }
    }
    func application(_ sender:NSApplication,openFiles filenames:[String]) {
        if let store=Self.store { store.receiveImports(filenames) } else { Self.pendingImportPaths += filenames }
        sender.reply(toOpenOrPrint:.success)
    }
    func applicationDidFinishLaunching(_ notification:Notification) { NSApp.setActivationPolicy(.regular);NSApp.activate(ignoringOtherApps:true) }
    func applicationShouldTerminate(_ sender:NSApplication)->NSApplication.TerminateReply {
        if Self.store?.updatePrepared==true { Self.store?.engine.stop();return .terminateNow }
        if Self.store?.installingUpdate==true { return .terminateCancel }
        if Self.updates?.hasPendingInstallation==true {
            let alert=NSAlert();alert.messageText="An update is waiting to install";alert.informativeText="Finish or cancel unfinished coding runs, then let Syntax verify its recovery backup before installing. The current app stays available for those runs.";alert.addButton(withTitle:"Keep Syntax Open");alert.runModal();return .terminateCancel
        }
        if Self.store?.cloud.busy==true || Self.store?.active==true || Self.store?.managingLibrary==true || Self.store?.automaticBackupRunning==true {
            let alert=NSAlert();alert.messageText="Work is still in progress";alert.informativeText="Let storage operations finish, or pause coding and let active requests finish before quitting Syntax.";alert.addButton(withTitle:"Keep Syntax Open");alert.runModal();return .terminateCancel
        }
        Self.store?.engine.stop();return .terminateNow
    }
}

private struct UpdateMenuCommand:View {
    @ObservedObject var updates:AppUpdateController
    @Environment(\.openSettings) private var openSettings
    var body:some View {
        Button("Check for Updates…") {
            if updates.connected { updates.checkForUpdates() }
            else { AppEnvironment.current.defaults.set("general",forKey:"settingsTab");openSettings() }
        }.disabled(updates.working)
    }
}
