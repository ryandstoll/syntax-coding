import AppKit
import SwiftUI
import EighthClimeDesign

struct ExperimentDetailView:View {
    @EnvironmentObject var store:AppStore
    let id:String
    @State private var data=Record()
    @State private var tab="Comparison"
    @State private var selectedRun:String?
    @State private var generation=0
    var body:some View {
        VStack(spacing:0) {
            DesktopControlBand {
                Text(data.object("experiment").title).font(EighthClimeType.heading(18)).lineLimit(1)
                Spacer()
                Button("Export experiment…") { export() }.disabled(data.records("runs").isEmpty)
            }
            DesktopControlBand { EighthClimeSegmentedControl("Experiment view",values:["Comparison","Runs"],selection:$tab).frame(width:250);Spacer();if selectedRun != nil && tab=="Comparison" { Button("View selected run") { tab="Runs" } } }
            if tab=="Runs" { RunsView(queue:false,experimentID:id,initialRunID:selectedRun).id(selectedRun) }
            else {
                VStack(alignment:.leading,spacing:16) {
                    Text("Condition runs").font(EighthClimeType.label())
                    DesktopTable(rows:data.records("runs"),selection:$selectedRun,columns:columns,rowHeight:48,activate:{row in selectedRun=row.id;tab="Runs"}).frame(height:min(340,max(160,CGFloat(data.records("runs").count)*48+36)))
                    ScrollView { VStack(alignment:.leading,spacing:18) {
                        Text("Paired agreement").font(EighthClimeType.heading(17))
                        Text("Matches compare the same prepared response and dimension within each repetition. Missing results are excluded. Agreement does not establish correctness.").foregroundStyle(EighthClimeTheme.secondary)
                        ForEach(Array(data.records("comparisons").enumerated()),id:\.offset) { _,pair in
                            VStack(alignment:.leading,spacing:8) {
                                Text(pair.string("left_condition")+" / "+pair.string("right_condition")+" · repetition \(pair.int("repetition"))").font(EighthClimeType.label())
                                HStack(spacing:24) { measure("Matched assessments",pair.int("matched_assessments"));measure("Same outcome",pair.int("outcome_matches"));measure("Same code set",pair.int("code_set_matches"));measure("Same evidence",pair.int("exact_evidence_matches")) }
                                if pair.int("unmatched_assessments")>0 { Text("\(pair.int("unmatched_assessments")) results without a match").foregroundStyle(EighthClimeTheme.secondary) }
                            };EighthClimeRule()
                        }
                        if let run=data.records("runs").first(where:{$0.id==selectedRun}) {
                            Text("Selected condition settings").font(EighthClimeType.heading(17))
                            Text(run.string("model")+" · "+run.string("reasoning")+" · concurrency \(run.int("concurrency")) · context \(run.int("preceding")) before / \(run.int("following")) after").textSelection(.enabled)
                            ForEach(Array(run.records("dimensions").enumerated()),id:\.offset) { _,dimension in Text(dimension.string("dimension_key")+" · "+dimension.string("codebook_version")+" · "+dimension.string("prompt_version")) }
                            Text("Input: "+RunMeasurements.tokens(run.values["input_tokens"])+" · cached: "+RunMeasurements.tokens(run.values["cached_input_tokens"])).foregroundStyle(EighthClimeTheme.secondary)
                            Text("Output: "+RunMeasurements.tokens(run.values["output_tokens"])+" · reasoning: "+RunMeasurements.tokens(run.values["reasoning_tokens"])).foregroundStyle(EighthClimeTheme.secondary)
                        }
                    }.frame(maxWidth:760,alignment:.leading) }
                }.padding(24)
            }
        }.task { load() }.onReceive(store.$snapshot) { _ in load() }
    }
    private var columns:[DesktopTableColumn] { [
        DesktopTableColumn(id:"condition",title:"Condition",width:220,minimum:200,value:{$0.string("condition_name")},detail:{"Repetition \($0.int("repetition")) · "+RunPresentation.state($0.string("state"))}),
        DesktopTableColumn(id:"model",title:"Model / reasoning",width:180,minimum:170,value:{$0.string("model")},detail:{$0.string("reasoning")+" · \($0.int("concurrency")) concurrent"}),
        DesktopTableColumn(id:"valid",title:"Assessments",width:135,minimum:130,value:{"\($0.int("valid_count")) / \($0.int("total_assessments"))"},detail:{$0.int("failed_count")>0 ? "\($0.int("failed_count")) failed":""}),
        DesktopTableColumn(id:"coded",title:"With codes",width:130,minimum:125,value:{String($0.int("coded_count"))}),
        DesktopTableColumn(id:"assignments",title:"Assignments",width:145,minimum:140,value:{String($0.int("assignment_count"))}),
        DesktopTableColumn(id:"time",title:"Elapsed",width:110,minimum:110,value:{RunMeasurements.duration($0.values["elapsed_seconds"])})
    ] }
    private func measure(_ title:String,_ value:Int)->some View { VStack(alignment:.leading,spacing:5) { Text(value.formatted()).font(EighthClimeType.heading(19)).monospacedDigit();Text(title).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) } }
    private func load() {
        generation+=1;let current=generation
        Task { do { let value=try await store.call("experiment_detail",["id":id]);guard current==generation else { return };data=value } catch { if current==generation { store.error=error.localizedDescription } } }
    }
    private func export() {
        let panel=NSSavePanel();panel.title="Export experiment";panel.nameFieldStringValue="Syntax Experiment "+String(id.prefix(8));panel.canCreateDirectories=true
        if panel.runModal() == .OK,let url=panel.url { store.perform { let result=try await store.call("experiment_export",["id":id,"destination":url.path]);store.notice="Exported \(result.int("runs")) condition runs and their comparisons.";store.browseFolder(url.path) } }
    }
}
