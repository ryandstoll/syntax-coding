import SwiftUI
import EighthClimeDesign
struct RunsView:View {
    @EnvironmentObject var store:AppStore
    let queue:Bool
    var experimentID:String?=nil
    var initialRunID:String?=nil
    @State private var selected:String?
    @State private var detail=Record()
    @State private var loadGeneration=0
    var rows:[Record] {
        let runs=store.runs.filter { run in
            if let experimentID { let conditions=store.snapshot.records("experiment_conditions");return conditions.contains{$0.id==run.string("experiment_condition_id") && $0.string("experiment_id")==experimentID} }
            return queue || run.string("kind")=="coding"
        }
        return queue ? runs.filter{!["completed","completed_with_failures"].contains($0.string("state")) && $0.string("execution_mode")=="model"}:runs
    }
    var body:some View {
        VStack(spacing:0) {
            if experimentID != nil { DesktopControlBand { Text("Conditions & repetitions").font(EighthClimeType.label(13));Spacer() } }
            else if queue { DesktopControlBand { Text("\(rows.count) queued runs").foregroundStyle(EighthClimeTheme.secondary);Spacer();Text("Concurrency is shared within each run").foregroundStyle(EighthClimeTheme.secondary) } }
            if rows.isEmpty { EmptyPage(title:queue ? "The queue is empty":"No coding runs yet",message:queue ? "Start or queue a coding run to track its progress here.":"Runs preserve their settings, requests, responses and execution history.",icon:queue ? "list.bullet.rectangle":"clock.arrow.circlepath") }
            else { HSplitView {
                DesktopRecordList(rows:rows,selection:$selected) { run,isSelected in VStack(alignment:.leading,spacing:4) { Text(run.title).lineLimit(1);Text(run.string("state").replacingOccurrences(of:"_",with:" ").capitalized+" · \(run.int("valid_count")) completed · \(run.int("active_count")) active").font(EighthClimeType.body(11)).foregroundStyle(isSelected ? EighthClimeTheme.onSelection.opacity(0.75):EighthClimeTheme.secondary).lineLimit(1) }.padding(.vertical,8) }.frame(minWidth:260,idealWidth:300,maxWidth:380)
                if detail.object("run").id.isEmpty { EmptyPage(title:"Choose a run",message:"Inspect its configuration, progress, failures, and individual coding tasks.") }
                else { RunDetailView(detail:detail).id(detail.object("run").id).frame(minWidth:500) }
            } }
        }.onAppear { if let initialRunID { selected=initialRunID;load(initialRunID) } }.onChange(of:selected) { _,id in
            if let id { load(id) }
            else { loadGeneration+=1;detail=Record() }
        }
        .onReceive(store.$snapshot) { _ in if let id=selected { load(id) } }
    }
    func load(_ id:String) {
        loadGeneration+=1;let generation=loadGeneration
        if detail.object("run").id != id { detail=Record() }
        Task {
            do { let value=try await store.call("run_detail",["id":id]);guard selected==id,generation==loadGeneration else { return };detail=value }
            catch { if selected==id,generation==loadGeneration { store.error=error.localizedDescription } }
        }
    }
}
