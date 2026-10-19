import AppKit
import Foundation

@MainActor enum UpdatePreparation {
    static func isBusy(_ store:AppStore)->Bool {
        store.cloud.busy || store.active || store.busy || store.managingLibrary || store.automaticBackupRunning || store.sheet != nil
    }
    static func prepare(_ store:AppStore) async throws {
        guard !isBusy(store) else { throw UpdateFailure.message("Finish the active operation before installing the update.") }
        try await store.cloud.prepareForLibraryChange()
        store.installingUpdate=true
        do {
            let result=try await store.call("update_prepare")
            guard result.bool("prepared") && result.bool("database_closed") else { throw UpdateFailure.message("The library did not close safely.") }
            store.updatePrepared=true
        } catch { throw error }
    }
    static func unlock(_ store:AppStore) async {
        if store.installingUpdate || store.updatePrepared {
            do { _=try await store.call("update_abort");store.updatePrepared=false;store.installingUpdate=false;await store.refresh() }
            catch { store.error="Could not reopen the library after the update was canceled. Quit and reopen Syntax. "+error.localizedDescription }
        }
    }
}
