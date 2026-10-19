import SwiftUI
import EighthClimeDesign

struct RunDetailView:View {
    @EnvironmentObject var store:AppStore
    let detail:Record
    @State private var statusFilter="All statuses"
    private var run:Record { detail.object("run") }
    private var blockedReason:String {
        guard run.string("state")=="blocked",let event=detail.records("events").first(where:{$0.string("kind")=="run_blocked"}),let values=(try? JSONSerialization.jsonObject(with:Data(event.string("payload_json").utf8))) as? [String:Any] else { return "" }
        return values["error"] as? String ?? ""
    }
    var body:some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment:.leading,spacing:24) {
                    HStack(alignment:.top,spacing:20) {
                        VStack(alignment:.leading,spacing:5) {
                            Text(run.title).font(EighthClimeType.heading(22))
                            Text(RunPresentation.state(run.string("state"))+(RunPresentation.liveStates.contains(run.string("state")) ? " · Results so far":"")).foregroundStyle(EighthClimeTheme.secondary)
                        }
                        Spacer(minLength:0)
                        actions
                    }
                    VStack(alignment:.leading,spacing:24) {
                        RunSummaryView(summary:detail.object("summary"),runState:run.string("state")) {
                            statusFilter="Failed or invalid"
                            withAnimation { proxy.scrollTo("assessment-progress",anchor:.top) }
                        }
                        if !run.bool("is_local") {
                            Text("Processing Mac: "+run.string("owner_device_name")+". Progress and results reflect the latest library sync. Run controls are available on that Mac.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                        }
                        if run.string("state")=="blocked" {
                            Text(blockedReason.isEmpty ? "Processing is blocked. Inspect the assessment failures and saved run files before resuming.":blockedReason).foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled)
                        } else if run.string("state")=="paused" {
                            Text("Paused. Remaining assessments will continue when you resume.").foregroundStyle(EighthClimeTheme.secondary)
                        } else if run.string("state")=="cancelled" {
                            Text("Cancelled. Completed results and execution history are retained.").foregroundStyle(EighthClimeTheme.secondary)
                        }
                        Button("View this run’s coding results") { store.openRunResults(run) }
                        EighthClimeRule()
                        RunProcessingView(detail:detail)
                        EighthClimeRule()
                        RunAssessmentProgressView(detail:detail,statusFilter:$statusFilter).id("assessment-progress")
                        EighthClimeRule()
                        targetSelection
                    }.frame(maxWidth:680,alignment:.leading)
                }.padding(24).frame(maxWidth:.infinity,alignment:.leading)
            }
        }
    }
    private var actions:some View {
        Menu("Actions") {
            Button("Pause") { action("pause") }.disabled(!run.bool("is_local") || !["queued","running","preflight"].contains(run.string("state")))
            Button("Resume") { action("resume") }.disabled(!run.bool("is_local") || !["paused","blocked","cancelled"].contains(run.string("state")))
            Button("Cancel pending work") { action("cancel") }.disabled(!run.bool("is_local") || run.string("state").hasPrefix("completed"))
            Button("Stop active requests & cancel") { action("stop") }.disabled(!run.bool("is_local") || !["running","preflight","pausing"].contains(run.string("state")))
            Divider()
            Button("Show saved run files") { store.browseFolder(detail.string("folder")) }.disabled(false)
        }.fixedSize()
    }
    private var targetSelection:some View {
        VStack(alignment:.leading,spacing:16) {
            Text("Results by transcript and dimension").font(EighthClimeType.heading(17))
            ForEach(detail.records("targets")) { target in
                HStack(spacing:16) {
                    VStack(alignment:.leading,spacing:4) { Text(target.string("transcript_title"));Text(target.string("dimension_name")+" · "+target.string("version")).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
                    Spacer(minLength:0)
                    Button("Use these results") { store.perform { _=try await store.call("select_target",["id":target.id]);await store.refresh();store.notice="Selected this transcript/dimension result set." } }
                }
            }
        }
    }
    private func action(_ verb:String) { store.perform { _=try await store.call("run_action",["run_id":run.id,"action":verb]);await store.refresh() } }
}
