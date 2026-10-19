import SwiftUI
import EighthClimeDesign
struct ResultsView:View {
    @EnvironmentObject var store:AppStore
    @State private var selection:String?
    @State private var inspector=true
    var body:some View {
        VStack(spacing:0) {
            ScreenActions {
                DesktopSearchField(title:"Search results",query:$store.query,submit:{reload()}).frame(width:200)
                Button("Export…") { store.exportData() }
                Button("Import…") { store.importFiles() }
                Button("New coding run…") { store.newRun() }.buttonStyle(EighthClimeButtonStyle(.primary))
                Button("Evidence inspector",ecIcon:"sidebar.right") { inspector.toggle() }.labelStyle(.iconOnly).buttonStyle(EighthClimeIconButtonStyle()).help("Evidence inspector")
            }
            DesktopControlBand(trailingInset:DesktopLayout.actionTrailingInset) {
                EighthClimeSegmentedControl("Results view",values:["Assessments","Assignments","Descriptives"],selection:$store.resultTab).frame(width:355)
                if !store.codeFilter.isEmpty { Button("Clear code filter") { store.codeFilter="" } }
                Spacer()
                Menu("Result set") {
                    Button("Selected results") { store.runFilter="" }
                    ForEach(store.runs) { run in Button(run.title) { store.runFilter=run.id } }
                }.fixedSize()
            }
            filters
            EighthClimeRule()
            if store.resultTab=="Descriptives" { DescriptivesView().padding(24).frame(maxWidth:.infinity,maxHeight:.infinity,alignment:.topLeading) }
            else if store.rows.isEmpty {
                EmptyPage(title:"No coding results in this scope",message:store.runs.isEmpty ? "Import transcripts and start a coding run. Results will appear here with their supporting language.":"Choose another scope or inspect a run to see its progress and failures.",action:store.transcripts.isEmpty ? "Import transcripts…":"New coding run…",perform:{if store.transcripts.isEmpty { store.importFiles() } else { store.newRun() }},icon:"tablecells")
            } else {
                HSplitView {
                    VStack(spacing:0) {
                        if store.resultTab=="Assessments" {
                            DesktopTable(rows:store.rows,selection:$selection,columns:[
                                DesktopTableColumn(id:"participant",title:"Participant / session",width:220,minimum:170,value:{$0.string("participant").isEmpty ? "Unlinked speaker":$0.string("participant")},detail:{$0.string("session_title")}),
                                DesktopTableColumn(id:"block",title:"Block",width:80,monospaced:true,value:{$0.string("block_label")}),
                                DesktopTableColumn(id:"dimension",title:"Dimension",width:150,minimum:110,value:{$0.string("dimension_key")+" · "+$0.string("codebook_version")}),
                                DesktopTableColumn(id:"outcome",title:"Outcome",width:230,minimum:180,value:{$0.string("outcome")},detail:{"\($0.int("assignment_count")) assignments · \($0.string("origin").capitalized)"})
                            ],rowHeight:54)
                        } else {
                            DesktopTable(rows:store.rows,selection:$selection,columns:[
                                DesktopTableColumn(id:"code",title:"Code",width:220,minimum:180,monospaced:true,value:{$0.string("code_key")}),
                                DesktopTableColumn(id:"dimension",title:"Dimension",width:145,minimum:125,value:{$0.string("dimension_key")+" · "+$0.string("codebook_version")}),
                                DesktopTableColumn(id:"support",title:"Supporting text",width:400,minimum:220,lines:3,value:{$0.string("supporting_text")}),
                                DesktopTableColumn(id:"participant",title:"Participant / session",width:220,minimum:180,value:{$0.string("participant")},detail:{$0.string("session_title")})
                            ],rowHeight:66)
                        }
                        HStack { Text("\(store.page*250+1)–\(store.page*250+store.rows.count) of \(store.total)").foregroundStyle(.secondary);Spacer();Button("Previous") { store.page-=1;Task { await store.loadResults() } }.disabled(store.page==0);Button("Next") { store.page+=1;Task { await store.loadResults() } }.disabled((store.page+1)*250>=store.total) }.padding(14)
                    }.frame(minWidth:480)
                    if inspector { EvidenceView().frame(minWidth:290,idealWidth:330,maxWidth:420) }
                }
            }
        }
        .onChange(of:selection) { _,id in
            guard let id,let row=store.rows.first(where:{$0.id==id}) else { return }
            store.inspect(store.resultTab=="Assignments" ? row.string("assessment_id"):id)
        }
        .task {
            await store.loadResults()
            if let id=store.pendingResultAssessment,store.rows.contains(where:{$0.id==id}) {
                store.pendingResultAssessment=nil;selection=id;inspector=true
            }
        }
        .onChange(of:store.resultTab) { _,_ in reload() }
        .onChange(of:store.projectFilter) { _,_ in reload() }
        .onChange(of:store.participantFilter) { _,_ in reload() }
        .onChange(of:store.sessionFilter) { _,_ in reload() }
        .onChange(of:store.dimensionFilter) { _,_ in reload() }
        .onChange(of:store.runFilter) { _,_ in reload() }
        .onChange(of:store.codeFilter) { _,_ in reload() }
    }
    var filters:some View {
        HStack(spacing:10) {
            SelectRecord(label:"Project",rows:store.projects,selection:$store.projectFilter,empty:"All projects")
            SelectRecord(label:"Participant",rows:store.people,selection:$store.participantFilter,empty:"All participants")
            SelectRecord(label:"Session",rows:store.snapshot.records("sessions"),selection:$store.sessionFilter,empty:"All sessions")
            SelectRecord(label:"Dimension",rows:store.dimensions,selection:$store.dimensionFilter,empty:"All dimensions")
            Spacer(minLength:0)
        }.padding(.horizontal,24).padding(.vertical,10).background(EighthClimeTheme.panel)
    }
    func reload() { selection=nil;store.page=0;store.evidence=Record();Task { await store.loadResults() } }
}
struct DescriptivesView:View {
    @EnvironmentObject var store:AppStore
    var body:some View {
        let outcomes=store.descriptives.records("outcomes")
        ScrollView {
            VStack(alignment:.leading,spacing:24) {
                LazyVGrid(columns:[GridItem(.adaptive(minimum:180),spacing:24,alignment:.leading)],alignment:.leading,spacing:20) {
                    SmallValue(title:"Total assessments",value:String(store.descriptives.int("assessment_count")))
                    SmallValue(title:"Assessments with codes",value:String(outcomes.first(where:{$0.string("outcome")=="Codes Assigned"})?.int("n") ?? 0))
                    SmallValue(title:"Total assignments",value:String(store.descriptives.int("assignment_count")))
                    SmallValue(title:"No applicable code",value:String(outcomes.first(where:{$0.string("outcome")=="No Applicable Code"})?.int("n") ?? 0))
                    SmallValue(title:"Insufficient evidence",value:String(outcomes.first(where:{$0.string("outcome")=="Insufficient Evidence"})?.int("n") ?? 0))
                }
                Text("Each assessment evaluates one response for one dimension. An assessment can produce multiple assignments.").foregroundStyle(EighthClimeTheme.secondary)
                EighthClimeRule()
                Text("Code frequencies").font(EighthClimeType.heading(18))
                HStack { Text("Code");Spacer();Text("Assessments").frame(width:130);Text("Assignments").frame(width:110) }.foregroundStyle(.secondary)
                ForEach(store.descriptives.records("codes")) { code in
                    HStack { Button { store.codeFilter=code.id;store.resultTab="Assessments" } label:{ VStack(alignment:.leading,spacing:4) { Text(code.string("code_key")).monospaced();Text(code.string("dimension_key")+" · "+code.string("codebook_version")).foregroundStyle(.secondary).font(EighthClimeType.caption) } }.buttonStyle(.plain);Spacer();Text(String(code.int("response_count"))).frame(width:130);Text(String(code.int("assignment_count"))).frame(width:110) }
                }
                Text("An assessment is counted once per code. Separate applications of the same code to different passages count as separate assignments.").foregroundStyle(.secondary)
            }.frame(maxWidth:.infinity,alignment:.topLeading)
        }
    }
}
struct EvidenceView:View {
    @EnvironmentObject var store:AppStore
    @State private var tab="Evidence"
    @State private var note=""
    var body:some View {
        let data=store.evidence;let task=data.object("task");let assessment=data.object("assessment")
        VStack(alignment:.leading,spacing:16) {
            EighthClimeSegmentedControl("Inspector",values:["Evidence","Details","History"],selection:$tab)
            if assessment.id.isEmpty { Text("Select an assessment to inspect its source language.").foregroundStyle(.secondary);Spacer() }
            else { ScrollView {
                VStack(alignment:.leading,spacing:18) {
                    Text(task.string("dimension_key")+" · "+task.string("block_label")).font(EighthClimeType.label(15));Text(assessment.string("outcome")).foregroundStyle(.secondary)
                    if tab=="Evidence" {
                        ForEach(Array(data.records("context").enumerated()),id:\.offset) { _,block in VStack(alignment:.leading,spacing:6) { Text(block.int("position")<0 ? "PRECEDING · "+block.string("speaker_label"):"FOLLOWING · "+block.string("speaker_label")).font(EighthClimeType.caption).foregroundStyle(.secondary);Text(block.string("full_text")).font(EighthClimeType.body(16)).textSelection(.enabled) } }
                        EighthClimeRule();Text("FOCAL RESPONSE").font(EighthClimeType.caption).foregroundStyle(.secondary);Text(task.string("full_text")).font(EighthClimeType.body(16)).textSelection(.enabled)
                        EighthClimeRule()
                        ForEach(data.records("assignments")) { assignment in VStack(alignment:.leading,spacing:6) { Text(assignment.string("code_key")).font(.system(size:12,weight:.medium,design:.monospaced));Text(assignment.records("sentences").map{$0.string("sentence_label")}.joined(separator:", ")).foregroundStyle(.secondary);Text(assignment.string("supporting_text")).font(EighthClimeType.body(16)).textSelection(.enabled) } }
                        Button("Revise coding…") { store.sheet=AppSheet(kind:.manual(data)) }
                        TextField("Optional note",text:$note).textFieldStyle(EighthClimeFieldStyle())
                        HStack { Button("Save note") { annotate("note") }.disabled(note.isEmpty);Button("Flag") { annotate("flag") };Button("Unflag") { annotate("unflag") } }
                    } else if tab=="Details" {
                        Text("Assessment ID").foregroundStyle(.secondary);Text(assessment.id).textSelection(.enabled);Text("Origin: "+assessment.string("origin"));Text("The complete submitted request").font(EighthClimeType.label());Text(data.string("request").isEmpty ? "Manual assessment; no model request.":data.string("request")).font(.system(size:11,design:.monospaced)).textSelection(.enabled)
                    } else {
                        ForEach(data.records("history")) { revision in VStack(alignment:.leading,spacing:4) { Text(revision.string("origin").capitalized+" · "+revision.string("outcome"));Text(revision.string("created_at")).foregroundStyle(.secondary);Text(revision.string("change_reason")) } }
                        ForEach(data.records("annotations")) { note in VStack(alignment:.leading,spacing:4) { Text(note.string("kind").capitalized+" · "+note.string("author"));Text(note.string("body"));Text(note.string("created_at")).foregroundStyle(.secondary) } }
                    }
                }.frame(maxWidth:.infinity,alignment:.leading)
            } }
        }.padding(20).background(EighthClimeTheme.panel)
    }
    func annotate(_ kind:String) { let task=store.evidence.object("task").id;store.perform { _=try await store.call("annotation",["task_id":task,"kind":kind,"body":note,"author":NSUserName()]);note="";if let id=store.selectedAssessment { store.evidence=try await store.call("assessment_detail",["id":id]) } } }
}
