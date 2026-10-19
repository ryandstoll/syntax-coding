import AppKit
import SwiftUI
import EighthClimeDesign
struct ImportDraft:Identifiable {
    var id=UUID();var path:String;var preview:Record;var title:String;var sessionType="";var date="";var existingTranscript="";var sessionID=""
    var roles:[String:String]=[:];var people:[String:String]=[:]
    var projectID="";var sessionNumber="";var externalReference="";var updateDetails=false
}
struct ImportWizard:View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) var dismiss
    @State private var drafts:[ImportDraft]=[]
    @State private var selected=0
    @State private var project=""
    @State private var localError:String?
    @State private var working=false
    @State private var progress=""
    @State private var childKind:String?
    @State private var continueToRun=true
    var body:some View {
        EighthClimeSheet("Import transcripts",subtitle:"Confirm each transcript’s research details. Syntax prepares the source internally.") {
            VStack(alignment:.leading,spacing:16) {
                HStack { SelectRecord(label:"Research project",rows:store.projects,selection:$project,empty:"Choose research project");Button("New project…") { childKind="projects" };Spacer();Button("Add files or folders…") { choose() } }
                if drafts.isEmpty { EmptyPage(title:"Choose transcripts to import",message:"Select a Verbatim Syntax handoff, portable project, JSON or research-text export, or verified prepared folder.",action:"Choose transcripts…",perform:choose) }
                else {
                    HSplitView {
                        DesktopRecordList(rows:drafts,selection:Binding<UUID?>(get:{drafts.indices.contains(selected) ? drafts[selected].id:nil},set:{id in if let i=drafts.firstIndex(where:{$0.id==id}) { selected=i } })) { draft,isSelected in VStack(alignment:.leading,spacing:4) { Text(draft.preview.string("title")).lineLimit(2);Text("\(draft.preview.int("passage_count")) passages").font(EighthClimeType.caption).foregroundStyle(isSelected ? EighthClimeTheme.onSelection.opacity(0.75):EighthClimeTheme.secondary) }.padding(.vertical,8) }.frame(width:230)
                        ScrollView { if drafts.indices.contains(selected) { transcriptFields(selected) } }.frame(minWidth:460)
                    }
                }
                if !progress.isEmpty { HStack { ProgressView().controlSize(.small);Text(progress) } }
                if let localError { Text(localError).foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled) }
            }.padding(24)
        } footer:{Toggle("Set up coding after import",isOn:$continueToRun).toggleStyle(.checkbox);Spacer();Button("Cancel") { dismiss() }.disabled(working);Button(working ? "Preparing…":"Import & prepare") { prepare() }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(drafts.isEmpty || (project.isEmpty && drafts.contains(where:{$0.projectID.isEmpty})) || working)}
        .task { await loadPending() }
        .onChange(of:store.pendingImportPaths) { _,paths in if !paths.isEmpty && !working { Task { await loadPending() } } }
        .frame(width:1000,height:740).onAppear { project=store.projectFilter.isEmpty ? store.projects.first?.id ?? "":store.projectFilter }
        .sheet(isPresented:Binding(get:{childKind != nil},set:{if !$0 { childKind=nil }})) {
            if childKind=="people" || childKind=="organizations" { ResearchProfileEditor(kind:childKind ?? "people",record:nil) }
            else { RecordEditor(kind:childKind ?? "projects",record:nil) }
        }
    }
    func transcriptFields(_ index:Int)->some View {
        VStack(alignment:.leading,spacing:16) {
            Text(drafts[index].preview.string("title")).font(EighthClimeType.heading(19))
            SelectRecord(label:"Research project for this transcript",rows:store.projects,selection:$drafts[index].projectID,empty:"Use batch project")
            SelectRecord(label:"Session",rows:store.snapshot.records("sessions"),selection:Binding(get:{drafts[index].sessionID},set:{value in drafts[index].sessionID=value;applySession(index)}),empty:"New session").disabled(!drafts[index].existingTranscript.isEmpty)
            Field(title:"Session title",text:$drafts[index].title).disabled(!drafts[index].sessionID.isEmpty)
            if !drafts[index].sessionID.isEmpty && drafts[index].preview.string("format")=="verbatim-handoff-v1" {
                Toggle("Update this session’s details",isOn:$drafts[index].updateDetails).toggleStyle(.checkbox)
                    .onChange(of:drafts[index].updateDetails) { _,value in if value { applySourceSession(index) } }
            }
            HStack { VStack(alignment:.leading,spacing:6) { Text("Session type");SelectRecord(label:"Session type",rows:store.snapshot.records("session_types"),selection:$drafts[index].sessionType,empty:"Unknown") };Field(title:"Date (YYYY-MM-DD, optional)",text:$drafts[index].date) }.disabled(!drafts[index].sessionID.isEmpty && !drafts[index].updateDetails)
            if drafts[index].preview.string("format")=="verbatim-handoff-v1" {
                Field(title:"Session number (optional)",text:$drafts[index].sessionNumber).disabled(!drafts[index].sessionID.isEmpty && !drafts[index].updateDetails)
                Field(title:"Session reference (optional)",text:$drafts[index].externalReference).disabled(!drafts[index].sessionID.isEmpty && !drafts[index].updateDetails)
            }
            SelectRecord(label:"Link to existing transcript",rows:store.transcripts,selection:Binding(get:{drafts[index].existingTranscript},set:{value in drafts[index].existingTranscript=value;if let transcript=store.transcripts.first(where:{$0.id==value}) { drafts[index].sessionID=transcript.string("session_id");applySession(index) } }),empty:"New transcript")
            EighthClimeRule();Text("Speakers").font(EighthClimeType.label(16))
            ForEach(drafts[index].preview.records("speakers")) { speaker in
                VStack(alignment:.leading,spacing:8) {
                    Text(speaker.string("label")).font(EighthClimeType.label(13))
                    if let reference=drafts[index].preview.object("metadata").values["speaker:"+speaker.id] as? String { Text("Study reference: "+reference).font(EighthClimeType.caption).foregroundStyle(.secondary) }
                    HStack {
                        Picker("Role",selection:Binding(get:{drafts[index].roles[speaker.id] ?? speaker.string("role")},set:{value in
                            drafts[index].roles[speaker.id]=value
                            if PersonRole.values.contains(value),let linked=store.people.first(where:{$0.id==drafts[index].people[speaker.id]}),linked.string("role") != value { drafts[index].people[speaker.id]="" }
                        })) { Text("Choose role").tag("unassigned");Text("Participant").tag("participant");Text("Guide").tag("guide");Text("Other").tag("other") }.frame(width:160)
                        SelectRecord(label:"Person for "+speaker.string("label"),rows:PersonRole.choices(store.people,role:drafts[index].roles[speaker.id] ?? speaker.string("role"),selected:drafts[index].people[speaker.id] ?? ""),selection:Binding(get:{drafts[index].people[speaker.id] ?? ""},set:{drafts[index].people[speaker.id]=$0}),empty:"Link to person")
                    }
                }
            }
            Button("New person…") { childKind="people" }
            ForEach(Array((drafts[index].preview.values["warnings"] as? [String] ?? []).enumerated()),id:\.offset) { _,warning in Text(warning).foregroundStyle(.secondary) }
            if !drafts[index].preview.object("metadata").values.isEmpty {
                EighthClimeRule();Text("Source metadata").font(EighthClimeType.label(16))
                ForEach(drafts[index].preview.object("metadata").values.keys.filter { !($0.hasPrefix("speaker:")) }.sorted(),id:\.self) { key in Text(metadataLabel(key)+": "+String(describing:drafts[index].preview.object("metadata").values[key] ?? "" )).foregroundStyle(.secondary) }
            }
            EighthClimeRule();Text("Source preview").font(EighthClimeType.label(16))
            ForEach(Array(drafts[index].preview.records("sample").enumerated()),id:\.offset) { _,sample in Text(drafts[index].preview.records("speakers").first(where: { $0.id == sample.string("speaker") })?.string("label") ?? sample.string("speaker")).font(EighthClimeType.caption).foregroundStyle(.secondary);Text(sample.string("text")).textSelection(.enabled) }
        }.padding(18)
    }
    func metadataLabel(_ key:String)->String {
        let names=["reference_namespace":"Reference system","project_reference":"Research project reference","organization_reference":"Organization reference","session_reference":"Session reference","session_date":"Session date","session_type":"Session type","session_number":"Session number"]
        return names[key] ?? (key.hasPrefix("custom:") ? String(key.dropFirst(7)):key.replacingOccurrences(of:"_",with:" "))
    }
    func applySession(_ index:Int) {
        if let session=store.snapshot.records("sessions").first(where:{$0.id==drafts[index].sessionID}) { drafts[index].title=session.title;drafts[index].sessionType=session.string("session_type_id");drafts[index].date=session.string("occurred_on");drafts[index].sessionNumber=session.string("session_number");drafts[index].externalReference=session.string("external_reference") }
    }
    func choose() {
        let panel=NSOpenPanel();panel.title="Choose transcripts or portable projects";panel.canChooseFiles=true;panel.canChooseDirectories=true;panel.allowsMultipleSelection=true
        if panel.runModal() == .OK { store.receiveImports(panel.urls.map(\.path));Task { await loadPending() } }
    }
    func applySourceSession(_ index:Int) {
        let source=drafts[index].preview.object("research_suggestions")
        if !source.string("occurred_on").isEmpty { drafts[index].date=source.string("occurred_on") }
        if !source.string("session_type_id").isEmpty { drafts[index].sessionType=source.string("session_type_id") }
        if !source.string("session_number").isEmpty { drafts[index].sessionNumber=source.string("session_number") }
        if !source.string("external_reference").isEmpty { drafts[index].externalReference=source.string("external_reference") }
    }
    func loadPending() async {
        guard !working else { return };working=true;defer { working=false }
        while !store.pendingImportPaths.isEmpty {
            let path=store.pendingImportPaths.removeFirst()
            guard !drafts.contains(where:{$0.path==path}) else { continue }
            do {
                let preview=try await store.call("inspect_import",["path":path]);var draft=ImportDraft(path:path,preview:preview,title:preview.string("title"))
                let suggestions=preview.object("research_suggestions")
                draft.existingTranscript=preview.object("existing_transcript").id
                draft.sessionID=preview.object("existing_transcript").string("session_id")
                if draft.sessionID.isEmpty { draft.sessionID=suggestions.string("session_id") }
                draft.projectID=suggestions.string("project_id")
                draft.date=suggestions.string("occurred_on");draft.sessionType=suggestions.string("session_type_id");draft.sessionNumber=suggestions.string("session_number");draft.externalReference=suggestions.string("external_reference")
                if let session=store.snapshot.records("sessions").first(where:{$0.id==draft.sessionID}) { draft.title=session.title;draft.sessionType=session.string("session_type_id");draft.date=session.string("occurred_on");draft.sessionNumber=session.string("session_number");draft.externalReference=session.string("external_reference") }
                for speaker in preview.records("speakers") {
                    let previous=preview.records("existing_speakers").first{$0.string("source_speaker_id")==speaker.id}
                    draft.roles[speaker.id]=speaker.string("role")
                    if let previous,!previous.string("person_id").isEmpty { draft.people[speaker.id]=previous.string("person_id") }
                    else if let person=suggestions.object("people").values[speaker.id] as? String { draft.people[speaker.id]=person }
                    else if preview.string("format") != "verbatim-handoff-v1" { let matches=store.people.filter{$0.title.caseInsensitiveCompare(speaker.string("label")) == .orderedSame};if matches.count==1 { draft.people[speaker.id]=matches[0].id } }
                }
                drafts.append(draft)
            } catch { localError=error.localizedDescription }
        }
    }
    func prepare() {
        working=true;localError=nil
        Task {
            defer { working=false;progress="" }
            var prepared=Set<String>()
            do {
                for (i,draft) in drafts.enumerated() {
                    progress="Preparing \(i+1) of \(drafts.count) · \(draft.title)"
                    var speakers:[String:Any]=[:]
                    for sp in draft.preview.records("speakers") {
                        var value:[String:Any]=["role":draft.roles[sp.id] ?? sp.string("role")]
                        if let person=draft.people[sp.id],!person.isEmpty { value["person_id"]=person }
                        speakers[sp.id]=value
                    }
                    var params:[String:Any]=["path":draft.path,"project_id":draft.projectID.isEmpty ? project:draft.projectID,"session_title":draft.title,"session_type_id":draft.sessionType,"occurred_on":draft.date,"session_number":draft.sessionNumber,"external_reference":draft.externalReference,"update_session_details":draft.updateDetails,"speakers":speakers,"confirmed_content":true]
                    if !draft.sessionID.isEmpty { params["session_id"]=draft.sessionID }
                    if !draft.existingTranscript.isEmpty { params["existing_transcript_id"]=draft.existingTranscript }
                    let result=try await store.call("import_transcript",params);prepared.insert(result.string("preparation_id"))
                }
                await store.refresh();store.projectFilter=project;store.initialPreparations=prepared;store.pendingRunSetup=continueToRun;store.route = .transcripts;dismiss()
            } catch { localError="Some earlier imports may have completed. "+error.localizedDescription;await store.refresh() }
        }
    }
}
