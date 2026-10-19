import SwiftUI
import EighthClimeDesign

struct RunExecutionInspector: View {
    @EnvironmentObject var store:AppStore
    let run:Record
    let task:Record
    let attempts:[Record]
    @State private var tab="Attempts"
    @State private var selectedAttempt:String?
    @State private var artifact=Record()
    @State private var error=""
    private var ordered:[Record] { attempts.sorted{$0.int("number") < $1.int("number")} }
    private var attempt:Record { ordered.first{$0.id==selectedAttempt} ?? ordered.last ?? Record() }
    private var key:String { [attempt.id,attempt.string("state"),attempt.string("finished_at"),attempt.string("raw_response_asset_id"),attempt.string("diagnostics_asset_id")].joined(separator:"|") }
    private var plan:Record { Record((try? JSONSerialization.jsonObject(with:Data(run.string("configuration_snapshot_json").utf8))) as? [String:Any] ?? [:]) }
    var body:some View {
        VStack(alignment:.leading,spacing:16) {
            HStack(alignment:.center,spacing:12) {
                VStack(alignment:.leading,spacing:5) {
                    Text(task.string("dimension_key")+" · "+task.string("block_label")).font(EighthClimeType.heading(15))
                    Text(task.string("participant")+" · "+task.string("session_title")).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                    if task.string("transcript_title") != task.string("session_title") { Text(task.string("transcript_title")).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
                }
                Spacer(minLength:0)
                if !task.string("assessment_id").isEmpty {
                    Button("View coding result") { store.openRunResults(run,assessmentID:task.string("assessment_id")) }
                } else if run.string("execution_mode")=="manual" {
                    Button("Code response…") { store.perform { let data=try await store.call("task_detail",["id":task.id]);store.sheet=AppSheet(kind:.manual(data)) } }
                }
            }
            EighthClimeSegmentedControl("Execution details",values:["Attempts","Original response","Diagnostics"],selection:$tab).frame(width:340)
            if tab=="Attempts" { attemptHistory }
            else {
                if ordered.count > 1 {
                    Picker("Attempt",selection:Binding(get:{attempt.id},set:{selectedAttempt=$0})) {
                        ForEach(ordered) { a in Text("\(a.int("number")) · "+RunPresentation.status(a.string("state"))).tag(a.id) }
                    }.frame(maxWidth:280,alignment:.leading)
                } else if !attempt.id.isEmpty { Text("Attempt \(attempt.int("number")) · "+RunPresentation.status(attempt.string("state"))).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
                if tab=="Original response" { originalResponse }
                else { diagnostics }
            }
            if !error.isEmpty { Text(error).foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled) }
        }.font(EighthClimeType.body(13))
        .task(id:key) {
            artifact=Record();error=""
            guard !attempt.id.isEmpty else { return }
            do {
                let value=try await store.call("run_attempt_detail",["run_id":run.id,"task_id":task.id,"id":attempt.id])
                guard !Task.isCancelled else { return };artifact=value
            } catch { if !Task.isCancelled { self.error=error.localizedDescription } }
        }
    }
    @ViewBuilder private var attemptHistory:some View {
        if ordered.isEmpty {
            Text(run.string("execution_mode")=="manual" ? "No model requests. This is a manual coding run." : "No attempts yet.").foregroundStyle(EighthClimeTheme.secondary)
            if !task.string("status_reason").isEmpty { Text(task.string("status_reason")).foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled) }
        } else {
            TimelineView(.periodic(from:.now,by:1)) { context in
                DesktopTable(rows:ordered,selection:Binding(get:{attempt.id},set:{selectedAttempt=$0}),columns:[
                    DesktopTableColumn(id:"number",title:"Attempt",width:105,minimum:105,value:{String($0.int("number"))}),
                    DesktopTableColumn(id:"state",title:"Status",width:170,minimum:140,value:{RunPresentation.status($0.string("state"))}),
                    DesktopTableColumn(id:"duration",title:"Request time",width:130,minimum:125,value:{RunMeasurements.duration(RunPresentation.requestTime($0,now:context.date,runState:run.string("state")))}),
                    DesktopTableColumn(id:"started",title:"Started",width:150,minimum:135,value:{time($0.string("started_at"))})
                ],rowHeight:36)
            }.frame(height:min(190,CGFloat(ordered.count)*37+38))
            if attempt.string("state")=="valid" { Text("Output validation passed.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
            else if !attempt.string("error_details").isEmpty { Text(attempt.string("error_details")).foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled) }
        }
    }
    @ViewBuilder private var originalResponse:some View {
        if !attempt.id.isEmpty && artifact.object("attempt").id.isEmpty && error.isEmpty {
            Text("Loading saved response…").foregroundStyle(EighthClimeTheme.secondary)
        } else if let raw=artifact.values["raw_response"] as? String {
            if raw.isEmpty { Text("An empty response was received.").foregroundStyle(EighthClimeTheme.secondary) }
            else { source(raw) }
        } else {
            Text(attempt.id.isEmpty ? "No request has been submitted." : ["running","dispatched"].contains(attempt.string("state")) ? "Response has not arrived yet." : "No saved response was received.").foregroundStyle(EighthClimeTheme.secondary)
        }
    }
    private var diagnostics:some View {
        VStack(alignment:.leading,spacing:10) {
            field("Status",RunPresentation.status(attempt.id.isEmpty ? task.string("status"):attempt.string("state")))
            field("Model requested",plan.string("model"))
            field("Reasoning requested",plan.string("reasoning"))
            if !attempt.id.isEmpty {
                field("Effective model",attempt.string("effective_model"))
                field("Effective reasoning",attempt.string("effective_reasoning"))
                field("Service tier",attempt.string("effective_service_tier"))
                field("Started",CostFormatting.date(attempt.string("started_at")))
                field("Finished",CostFormatting.date(attempt.string("finished_at")))
                field("Session ID",attempt.string("session_id"))
                field("Exit status",(attempt.values["exit_status"] as? NSNumber)?.stringValue ?? "")
                if !attempt.string("error_details").isEmpty { Text(attempt.string("error_details")).foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled) }
                if !artifact.string("diagnostics").isEmpty { source(artifact.string("diagnostics")) }
                if !artifact.string("folder").isEmpty { Button("Show saved attempt files") { store.browseFolder(artifact.string("folder")) } }
            }
        }
    }
    private func source(_ value:String)->some View {
        ScrollView { Text(value).font(.system(size:12,design:.monospaced)).textSelection(.enabled).frame(maxWidth:.infinity,alignment:.leading).padding(12) }.frame(minHeight:90,maxHeight:240).background(EighthClimeTheme.quiet)
    }
    private func field(_ label:String,_ value:String)->some View {
        HStack(alignment:.firstTextBaseline,spacing:16) { Text(label).foregroundStyle(EighthClimeTheme.secondary).frame(width:145,alignment:.leading);Text(value.isEmpty ? "Unavailable":value).textSelection(.enabled).frame(maxWidth:.infinity,alignment:.leading) }
    }
    private func time(_ value:String)->String {
        guard let date=RunPresentation.date(value) else { return "Unavailable" }
        let formatter=DateFormatter();formatter.timeStyle = .medium;return formatter.string(from:date)
    }
}
