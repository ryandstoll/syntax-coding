import AppKit
import SwiftUI
import EighthClimeDesign
struct ImportWizard:View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) var dismiss
    @State private var drafts:[ImportDraft]=[]
    @State private var selected=0
    @State private var project=""
    @State private var batchStatus:String?
    @State private var working=false
    @State private var progress=""
    @State private var childKind:String?
    @State private var continueToRun=true
    @State private var preparedIDs=Set<String>()
    private var readyDrafts:[ImportDraft] { drafts.filter(\.ready) }
    private var canImport:Bool { !readyDrafts.isEmpty && readyDrafts.allSatisfy { $0.confirmed && !(($0.projectID.isEmpty ? project:$0.projectID).isEmpty) } && !working }
    var body:some View {
        EighthClimeSheet("Import transcripts",subtitle:"Confirm each transcript’s research details. Syntax prepares the source internally.") {
            VStack(alignment:.leading,spacing:16) {
                HStack { SelectRecord(label:"Research project",rows:store.projects,selection:$project,empty:"Choose research project");Button("New project…") { childKind="projects" };Spacer();Button("Add files or folders…") { choose() } }
                if drafts.isEmpty { EmptyPage(title:"Choose transcripts to import",message:"Select a Verbatim Syntax handoff, portable project, JSON or speaker-labeled text transcript, or verified prepared folder.",action:"Choose transcripts…",perform:choose) }
                else {
                    HSplitView {
                        DesktopRecordList(rows:drafts,selection:Binding<UUID?>(get:{drafts.indices.contains(selected) ? drafts[selected].id:nil},set:{id in if let i=drafts.firstIndex(where:{$0.id==id}) { selected=i } })) { draft,isSelected in VStack(alignment:.leading,spacing:4) { Text(draft.title).lineLimit(2);Text(draft.status).font(EighthClimeType.caption).foregroundStyle(isSelected ? EighthClimeTheme.onSelection.opacity(0.75):EighthClimeTheme.secondary) }.padding(.vertical,8) }.frame(width:230)
                        ScrollView { if drafts.indices.contains(selected) { selectedTranscript(selected) } }.frame(minWidth:460)
                    }
                }
                if drafts.contains(where: { $0.issue != nil || $0.needsRecheck }) {
                    Text("Files needing attention remain here. You can import the ready transcripts separately.").font(EighthClimeType.caption).foregroundStyle(.secondary)
                }
                if !progress.isEmpty { HStack { ProgressView().controlSize(.small);Text(progress) } }
                if let batchStatus { Text(batchStatus).foregroundStyle(.secondary).textSelection(.enabled) }
            }.padding(24).disabled(working)
        } footer:{Toggle("Set up coding after import",isOn:$continueToRun).toggleStyle(.checkbox);Spacer();Button(preparedIDs.isEmpty ? "Cancel":"Done") { if preparedIDs.isEmpty { dismiss() } else { finishImport() } }.disabled(working);Button(working ? "Preparing…":preparedIDs.isEmpty ? "Import & prepare":"Import ready files") { prepare() }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(!canImport)}
        .task { await loadPending() }
        .onChange(of:store.pendingImportPaths) { _,paths in if !paths.isEmpty && !working { Task { await loadPending() } } }
        .frame(width:1000,height:740).onAppear { project=store.projectFilter.isEmpty ? store.projects.first?.id ?? "":store.projectFilter }
        .sheet(isPresented:Binding(get:{childKind != nil},set:{if !$0 { childKind=nil }})) {
            if childKind=="people" || childKind=="organizations" { ResearchProfileEditor(kind:childKind ?? "people",record:nil) }
            else { RecordEditor(kind:childKind ?? "projects",record:nil) }
        }
    }
    @ViewBuilder func selectedTranscript(_ index:Int)->some View {
        if drafts[index].imported {
            VStack(alignment:.leading,spacing:12) { Text(drafts[index].title).font(EighthClimeType.heading(19));Text("Imported and prepared. This file will not be imported again when you retry the remaining files.") }.padding(18)
        } else {
            VStack(alignment:.leading,spacing:16) {
                if let issue=drafts[index].issue {
                    Text("Needs attention").font(EighthClimeType.heading(19))
                    Text(issue).foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled)
                }
                if drafts[index].isText {
                    ImportTextOptions(format:$drafts[index].textFormat,labels:$drafts[index].speakerLabels,needsRecheck:drafts[index].needsRecheck,working:working) {
                        Task { await recheck(index) }
                    }
                } else if drafts[index].issue != nil {
                    Button("Recheck transcript") { Task { await recheck(index) } }.disabled(working)
                }
                if drafts[index].issue == nil && !drafts[index].needsRecheck { transcriptFields(index) }
            }.padding(18)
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
            EighthClimeRule()
            Toggle("I checked the detected speakers and turns",isOn:$drafts[index].confirmed).toggleStyle(.checkbox)
            ImportSourcePreview(preview:drafts[index].preview)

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
            drafts.append(ImportDraft(path:path,preview:Record(),title:URL(fileURLWithPath:path).deletingPathExtension().lastPathComponent))
            await inspectDraft(drafts.count-1)
        }
    }
    func recheck(_ index:Int) async {
        guard !working,!drafts[index].imported else { return }
        working=true;defer { working=false }
        await inspectDraft(index)
    }
    func inspectDraft(_ index:Int) async {
        let path=drafts[index].path
        drafts[index].confirmed=false
        do {
            var params:[String:Any]=["path":path]
            if drafts[index].isText { params["text_options"]=drafts[index].textOptions }
            let preview=try await store.call("inspect_import",params)
            var draft=drafts[index];if draft.preview.values.isEmpty { draft.title=preview.string("title") };draft.preview=preview;draft.issue=nil
            draft.appliedFormat=draft.textFormat;draft.appliedLabels=draft.speakerLabels
            let suggestions=preview.object("research_suggestions")
            draft.existingTranscript=preview.object("existing_transcript").id
            draft.sessionID=preview.object("existing_transcript").string("session_id")
            if draft.sessionID.isEmpty { draft.sessionID=suggestions.string("session_id") }
            if draft.projectID.isEmpty { draft.projectID=suggestions.string("project_id") }
            if draft.date.isEmpty { draft.date=suggestions.string("occurred_on") }
            if draft.sessionType.isEmpty { draft.sessionType=suggestions.string("session_type_id") }
            if draft.sessionNumber.isEmpty { draft.sessionNumber=suggestions.string("session_number") }
            if draft.externalReference.isEmpty { draft.externalReference=suggestions.string("external_reference") }
            if let session=store.snapshot.records("sessions").first(where:{$0.id==draft.sessionID}) { draft.title=session.title;draft.sessionType=session.string("session_type_id");draft.date=session.string("occurred_on");draft.sessionNumber=session.string("session_number");draft.externalReference=session.string("external_reference") }
            for speaker in preview.records("speakers") {
                let previous=preview.records("existing_speakers").first{$0.string("source_speaker_id")==speaker.id}
                if draft.roles[speaker.id]==nil { draft.roles[speaker.id]=speaker.string("role") }
                if let previous,!previous.string("person_id").isEmpty { draft.people[speaker.id]=previous.string("person_id") }
                else if let person=suggestions.object("people").values[speaker.id] as? String { draft.people[speaker.id]=person }
                else if draft.people[speaker.id]==nil && preview.string("format") != "verbatim-handoff-v1" { let matches=store.people.filter{$0.title.caseInsensitiveCompare(speaker.string("label")) == .orderedSame};if matches.count==1 { draft.people[speaker.id]=matches[0].id } }
            }
            drafts[index]=draft
        } catch { drafts[index].issue=diagnostic(error,path:path) }
    }
    func diagnostic(_ error:Error,path:String)->String {
        let message=error.localizedDescription
        let name=URL(fileURLWithPath:path).lastPathComponent
        return message.contains(name) ? message : name+"\n"+message
    }
    func finishImport() {
        store.projectFilter=project;store.initialPreparations=preparedIDs;store.pendingRunSetup=continueToRun;store.route = .transcripts;dismiss()
    }
    func prepare() {
        working=true;batchStatus=nil
        let eligible=drafts.indices.filter { drafts[$0].ready && drafts[$0].confirmed }
        Task {
            defer { working=false;progress="" }
            for (number,index) in eligible.enumerated() {
                let draft=drafts[index]
                progress="Preparing \(number+1) of \(eligible.count) · \(draft.title)"
                do {
                    var speakers:[String:Any]=[:]
                    for sp in draft.preview.records("speakers") {
                        var value:[String:Any]=["role":draft.roles[sp.id] ?? sp.string("role")]
                        if let person=draft.people[sp.id],!person.isEmpty { value["person_id"]=person }
                        speakers[sp.id]=value
                    }
                    var params:[String:Any]=["path":draft.path,"project_id":draft.projectID.isEmpty ? project:draft.projectID,"session_title":draft.title,"session_type_id":draft.sessionType,"occurred_on":draft.date,"session_number":draft.sessionNumber,"external_reference":draft.externalReference,"update_session_details":draft.updateDetails,"speakers":speakers,"confirmed_content":true,"preview_sha256":draft.preview.string("preview_sha256")]
                    if draft.isText { params["text_options"]=draft.textOptions }
                    if !draft.sessionID.isEmpty { params["session_id"]=draft.sessionID }
                    if !draft.existingTranscript.isEmpty { params["existing_transcript_id"]=draft.existingTranscript }
                    let result=try await store.call("import_transcript",params);preparedIDs.insert(result.string("preparation_id"));drafts[index].imported=true
                } catch { drafts[index].issue=diagnostic(error,path:draft.path);drafts[index].confirmed=false }
            }
            await store.refresh()
            if drafts.allSatisfy(\.imported) {
                finishImport()
            } else {
                batchStatus="\(drafts.filter(\.imported).count) transcripts imported."
                if let next=drafts.firstIndex(where:{ !$0.imported }) { selected=next }
            }
        }
    }
}
