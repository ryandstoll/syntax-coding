import Foundation
import Combine

/// Serialize autosaves so an older completion cannot overwrite newer keystrokes.
@MainActor final class CodebookDraftStore:ObservableObject {
    @Published var message=""
    @Published var failure:String?
    private(set) var id=""
    private(set) var revision=0
    private var pending:[String:Any]?
    private var task:Task<Void,Never>?
    private var disabled=false
    func restore(_ source:Record?) {
        id=source?.string("draft_id") ?? "";revision=source?.int("draft_revision") ?? 0
        if !id.isEmpty { message="Draft saved" }
    }
    func enqueue(_ request:[String:Any],store:AppStore) {
        guard !disabled else { return };pending=request;message="Saving draft…";failure=nil
        guard task==nil else { return }
        task=Task {
            try? await Task.sleep(nanoseconds:450_000_000)
            while let value=pending,!disabled {
                pending=nil
                do {
                    var params:[String:Any] = ["request":value]
                    if !id.isEmpty { params["id"]=id;params["revision"]=revision }
                    let saved=try await store.call("codebook_draft",params)
                    id=saved.id;revision=saved.int("revision");message="Draft saved"
                } catch { failure=error.localizedDescription;message="Draft not saved";break }
            }
            task=nil
        }
    }
    func flush(_ request:[String:Any],store:AppStore) async throws {
        enqueue(request,store:store)
        await task?.value
        if let failure { throw UpdateFailure.message(failure) }
        guard !id.isEmpty else { throw UpdateFailure.message("The draft has not been saved.") }
    }
    func finish() { disabled=true;pending=nil }
}
