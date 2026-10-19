import AppKit
import Combine
import Sparkle

@MainActor final class AppUpdateController: NSObject, ObservableObject, SPUUpdaterDelegate, @preconcurrency SPUStandardUserDriverDelegate {
    @Published private(set) var enabled=false
    @Published private(set) var connected = false
    @Published private(set) var working = false
    @Published private(set) var preparingInstallation = false
    @Published private(set) var installationPrepared = false
    @Published private(set) var availableVersion: String?
    @Published private(set) var message = "Connect this Mac to receive private Syntax updates."
    @Published var automaticChecks: Bool { didSet { defaults.set(automaticChecks, forKey: "syntaxAutomaticUpdateChecks"); controller?.updater.automaticallyChecksForUpdates = automaticChecks } }
    @Published private(set) var lastChecked: Date?
    var showSettings: (() -> Void)?
    private weak var store: AppStore?
    private let defaults: UserDefaults
    private let credentials = UpdateCredentialStore()
    private var token: String?
    private var controller: SPUStandardUpdaterController?
    private var subscriptions = Set<AnyCancellable>()
    private var pendingInstall: (() -> Void)?
    private var preparationTask: Task<Void, Never>?
    private var started = false

    init(defaults: UserDefaults = AppEnvironment.current.defaults) {
        self.defaults = defaults
        automaticChecks = AppEnvironment.current.isProduction ? (defaults.object(forKey: "syntaxAutomaticUpdateChecks") as? Bool ?? true) : false
        super.init()
    }
    func attach(_ store: AppStore) {
        self.store = store
        guard !started else { return }; started = true
        // Never contact production or read production credentials from test/QA hosts.
        guard AppEnvironment.current.isProduction, Bundle.main.bundleIdentifier == "io.pathways.syntax", !CommandLine.arguments.contains("--library"), Bundle.main.object(forInfoDictionaryKey:"SyntaxDistribution") as? Bool == true else {
            message="Private updates are available in the installed, signed Syntax release.";return
        }
        enabled=true
        do { if let token = try credentials.read() { try start(token) } }
        catch { message = error.localizedDescription }
    }
    private func start(_ token: String) throws {
        self.token = token
        if controller == nil {
            controller = SPUStandardUpdaterController(startingUpdater: false, updaterDelegate: self, userDriverDelegate: self)
            controller?.updater.publisher(for: \.canCheckForUpdates).sink { [weak self] canCheck in self?.working = !canCheck }.store(in: &subscriptions)
        }
        guard let updater = controller?.updater else { return }
        updater.httpHeaders = ["Authorization": "Bearer " + token]
        updater.automaticallyChecksForUpdates = automaticChecks
        updater.automaticallyDownloadsUpdates = false
        updater.sendsSystemProfile = false
        updater.updateCheckInterval = 24 * 60 * 60
        if !connected { try updater.start() }
        connected = true; lastChecked = updater.lastUpdateCheckDate
        message = "This Mac is connected to private Syntax updates."
    }
    func activate(_ input: String) async -> Bool {
        guard enabled, !working, pendingInstall == nil else { return false }
        working = true; defer { working = false }
        do {
            let token = try UpdateAccess.normalized(input)
            try await UpdateAccessSession().validate(token)
            try credentials.write(token)
            try start(token)
            return true
        } catch { message = error.localizedDescription; return false }
    }
    func checkForUpdates() {
        guard connected, let controller else { showSettings?(); return }
        guard controller.updater.canCheckForUpdates else { return }
        availableVersion = nil
        controller.checkForUpdates(nil)
    }
    func feedURLString(for updater: SPUUpdater) -> String? { UpdateAccess.feed.absoluteString }
    func updater(_ updater: SPUUpdater, mayPerform updateCheck: SPUUpdateCheck) throws {
        guard connected, token != nil else { throw UpdateFailure.message("Connect this Mac in Settings → General → Updates before checking for updates.") }
    }
    func updater(_ updater: SPUUpdater, shouldProceedWithUpdate item: SUAppcastItem, updateCheck: SPUUpdateCheck) throws {
        guard UpdateAccess.permitted(item.fileURL), item.releaseNotesURL == nil || UpdateAccess.permitted(item.releaseNotesURL) else {
            throw UpdateFailure.message("The update feed contains an unexpected download address.")
        }
    }
    var supportsGentleScheduledUpdateReminders: Bool { true }
    func standardUserDriverShouldHandleShowingScheduledUpdate(_ update: SUAppcastItem, andInImmediateFocus immediateFocus: Bool) -> Bool { false }
    func standardUserDriverWillHandleShowingUpdate(_ handleShowingUpdate: Bool, forUpdate update: SUAppcastItem, state: SPUUserUpdateState) {
        if !state.userInitiated { availableVersion = update.displayVersionString; message = "Syntax \(update.displayVersionString) is available. Choose Check for Updates to review it." }
    }
    func updater(_ updater: SPUUpdater, didAbortWithError error: Error) {
        preparationTask?.cancel(); pendingInstall = nil
        if let store { Task { await UpdatePreparation.unlock(store) } };preparingInstallation = false
        installationPrepared = false
    }
    func updater(_ updater: SPUUpdater, didFinishUpdateCycleFor updateCheck: SPUUpdateCheck, error: Error?) {
        lastChecked = updater.lastUpdateCheckDate
        if let error {
            let ns = error as NSError
            if ns.domain == SUSparkleErrorDomain && ns.code == SUError.noUpdateError.rawValue { message = "Syntax is up to date." }
            else { message = "Could not complete the update. Check this Mac’s activation code and connection, then try again." }
        }
    }
    func updater(_ updater: SPUUpdater, shouldPostponeRelaunchForUpdate item: SUAppcastItem, untilInvokingBlock installHandler: @escaping () -> Void) -> Bool {
        pendingInstall = installHandler
        prepareInstallation()
        return true
    }
    func updater(_ updater:SPUUpdater, willInstallUpdateOnQuit item:SUAppcastItem, immediateInstallationBlock installHandler:@escaping ()->Void)->Bool {
        pendingInstall=installHandler
        prepareInstallation()
        return true
    }
    func prepareInstallation() {
        guard pendingInstall != nil, preparationTask == nil, let store else { return }
        preparationTask = Task { [weak self] in
            guard let self else { return }
            defer { preparationTask = nil }
            do {
                while true {
                    if UpdatePreparation.isBusy(store) {
                        message="Update downloaded. Waiting for coding, editing, or storage work to finish."
                    } else {
                        let readiness=try await store.call("update_status")
                        if readiness.bool("ready") { break }
                        message="Update downloaded. Finish or cancel unfinished runs to install it. Paused runs keep their current execution version."
                    }
                    try await Task.sleep(for:.seconds(1))
                }
                preparingInstallation=true
                NSApp.keyWindow?.makeFirstResponder(nil)
                message="Verifying a recovery backup and closing the library…"
                try await UpdatePreparation.prepare(store)
                try Task.checkCancellation()
                installationPrepared=true
                let install=pendingInstall;pendingInstall=nil
                install?()
            } catch {
                await UpdatePreparation.unlock(store)
                preparingInstallation=false;installationPrepared=false
                message=Task.isCancelled ? "Update canceled. Your work remains saved." : "Update paused: "+error.localizedDescription+" Choose Finish Update to try again."
            }
        }
    }
    var hasPendingInstallation: Bool { pendingInstall != nil || preparationTask != nil }
    var canFinishInstallation: Bool { pendingInstall != nil && preparationTask == nil }
}
