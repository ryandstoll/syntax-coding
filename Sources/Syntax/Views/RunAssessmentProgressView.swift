import SwiftUI
import EighthClimeDesign

struct RunAssessmentProgressView: View {
    let detail: Record
    @Binding var statusFilter: String
    @State private var query = ""
    @State private var selected: String?
    private var tasks: [Record] { detail.records("tasks") }
    private var rows: [Record] { RunPresentation.filtered(tasks,status:statusFilter,query:query) }
    var body: some View {
        VStack(alignment:.leading,spacing:14) {
            Text("Assessment progress").font(EighthClimeType.heading(17))
            HStack(spacing:10) {
                Picker("Assessment status",selection:$statusFilter) {
                    ForEach(["All statuses","Completed","Running","Pending","Failed or invalid"],id:\.self) { Text($0).tag($0) }
                }.labelsHidden().accessibilityLabel("Assessment status").fixedSize()
                DesktopSearchField(title:"Find block, participant, or session",query:$query).frame(maxWidth:280)
                Spacer(minLength:0)
            }
            ZStack {
                DesktopTable(rows:rows,selection:$selected,columns:[
                    DesktopTableColumn(id:"participant",title:"Participant / session",width:250,minimum:190,value:{$0.string("participant")},detail:{$0.string("session_title")}),
                    DesktopTableColumn(id:"dimension",title:"Dimension",width:120,minimum:118,value:{$0.string("dimension_key")}),
                    DesktopTableColumn(id:"block",title:"Block",width:95,minimum:90,monospaced:true,value:{$0.string("block_label")}),
                    DesktopTableColumn(id:"status",title:"Status",width:160,minimum:145,value:{RunPresentation.status($0.string("status"))}),
                    DesktopTableColumn(id:"attempts",title:"Attempts",width:115,minimum:110,value:{String($0.int("attempt_count"))})
                ],rowHeight:50)
                if rows.isEmpty { Text("No assessments match these filters.").foregroundStyle(EighthClimeTheme.secondary).padding(24).background(EighthClimeTheme.canvas) }
            }.frame(height:min(300,max(110,CGFloat(rows.count)*51+38)))
            Text(rows.count==tasks.count ? "\(tasks.count) assessments" : "\(rows.count) of \(tasks.count) assessments").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
            if let task=rows.first(where:{$0.id==selected}) {
                EighthClimeRule()
                RunExecutionInspector(run:detail.object("run"),task:task,attempts:detail.records("attempts").filter{$0.string("task_id")==task.id}).id(task.id)
            } else {
                Text("Select an assessment to inspect its execution.").foregroundStyle(EighthClimeTheme.secondary)
            }
        }
        .task { reconcileSelection() }
        .onChange(of:statusFilter) { _,_ in reconcileSelection() }
        .onChange(of:rows.map(\.id)) { _,_ in reconcileSelection() }
        .onChange(of:query) { _,_ in reconcileSelection() }
    }
    private func reconcileSelection() {
        if !rows.contains(where:{$0.id==selected}) { selected=rows.first?.id }
    }
}
