import SwiftUI
import EighthClimeDesign
struct RunSetup:View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) var dismiss
    @State private var execution=ExecutionConfiguration()
    @State private var savingConfiguration=false
    @State private var step=0
    @State private var project=""
    @State private var preparations=Set<String>()
    @State private var prompts=Set<String>()
    @State private var name=""
    @State private var model="gpt-6.1-sol"
    @State private var reasoning="high"
    @State private var concurrency="8"
    @State private var before="1"
    @State private var after="0"
    @State private var manual=false
    @State private var useRerun=false
    @State private var sessionTypes:[String:String]=[:]
    @State private var localError:String?
    @State private var working=false
    let steps=["Transcripts","Session details","Codebooks","Execution & start"]
    var candidates:[Record] {
        let ids=Set(store.snapshot.records("project_sessions").filter{$0.string("project_id")==project}.map{$0.string("session_id")})
        return store.transcripts.filter{ids.contains($0.string("session_id"))}
    }
    var selected:[Record] { candidates.filter{preparations.contains($0.string("preparation_id"))} }
    var body:some View {
        EighthClimeSheet("New coding run",subtitle:"A shared concurrency limit spans all selected transcripts and dimensions.") {
            HStack(alignment:.top,spacing:24) {
                VStack(alignment:.leading,spacing:20) { ForEach(Array(steps.enumerated()),id:\.offset) { i,title in HStack(spacing:10) { Text(String(i+1)).monospacedDigit();Text(title) }.foregroundStyle(step==i ? EighthClimeTheme.ink:EighthClimeTheme.secondary) };Spacer() }.frame(width:160).padding(24)
                Divider()
                ScrollView { VStack(alignment:.leading,spacing:20) {
                    Text(steps[step]).font(EighthClimeType.heading(20))
                    switch step {
                    case 0:
                        HStack { SelectRecord(label:"Project",rows:store.projects,selection:$project,empty:"Choose project");Button("Select all") { preparations=Set(candidates.map{$0.string("preparation_id")}) }.disabled(candidates.isEmpty) }
                        if candidates.isEmpty {
                            VStack(alignment:.leading,spacing:12) {
                                Text(project.isEmpty ? "Choose a project with transcripts, or import transcripts to get started." : "This project has no prepared transcripts yet.").foregroundStyle(.secondary)
                                Button("Import transcripts…") { store.importFromRunSetup() }
                            }
                        }
                        ForEach(candidates) { transcript in Toggle(isOn:Binding(get:{preparations.contains(transcript.string("preparation_id"))},set:{if $0 { preparations.insert(transcript.string("preparation_id")) } else { preparations.remove(transcript.string("preparation_id")) }})) { VStack(alignment:.leading,spacing:5) { Text(transcript.title);Text("\(transcript.int("focal_count")) focal responses · source revision \(transcript.int("revision_number"))").foregroundStyle(.secondary) } }.toggleStyle(.checkbox).padding(.vertical,6) }
                    case 1:
                        ForEach(selected) { transcript in VStack(alignment:.leading,spacing:10) { Text(transcript.title).font(EighthClimeType.label());Text(transcript.string("session_title")).foregroundStyle(.secondary);SelectRecord(label:"Session type for "+transcript.title,rows:store.snapshot.records("session_types"),selection:Binding(get:{sessionTypes[transcript.string("session_id")] ?? transcript.string("session_type_id")},set:{sessionTypes[transcript.string("session_id")]=$0}),empty:"Unknown session type");EighthClimeRule() } }
                    case 2:
                        SavedConfigurationPicker(draft:$execution)
                        Text("Choose one version per dimension. Selected versions will be enabled for this project when the run is queued.").foregroundStyle(.secondary)
                        ForEach(store.snapshot.records("prompts")) { prompt in Toggle(isOn:Binding(get:{prompts.contains(prompt.id)},set:{value in
                            if value { let dim=prompt.string("dimension_id");for other in store.snapshot.records("prompts").filter({$0.string("dimension_id")==dim}) { prompts.remove(other.id) };prompts.insert(prompt.id) } else { prompts.remove(prompt.id) }
                        })) { VStack(alignment:.leading,spacing:5) { Text(prompt.string("dimension_name")).font(EighthClimeType.label());Text(prompt.string("codebook_version")+" · "+prompt.string("prompt_version")).foregroundStyle(.secondary);if prompt.string("coding_contract") != "syntax-assessment-v2" { Text("Previous request format · Update in Codebook Studio before model coding").font(EighthClimeType.caption).foregroundStyle(.secondary) } } }.toggleStyle(.checkbox).padding(.vertical,7) }
                    default:
                        Field(title:"Run name",text:$name)
                        Toggle("Manual coding (no model requests)",isOn:$manual).toggleStyle(.checkbox)
                        if !manual {
                            if store.snapshot.records("prompts").contains(where:{prompts.contains($0.id) && $0.string("coding_contract") != "syntax-assessment-v2"}) {
                                Text("A selected prompt uses the previous request format. Create or select an updated prompt in Codebook Studio before queuing model coding.").foregroundStyle(EighthClimeTheme.danger)
                            }
                            SavedConfigurationPicker(draft:$execution)
                            ExecutionConfigurationFields(draft:$execution)
                            Button("Save as reusable configuration…") { execution.prompts=prompts;savingConfiguration=true }
                            Text("Context counts must match the selected prompt versions. Each focal response and retry uses a fresh independent session.").foregroundStyle(.secondary)
                            Toggle("Use completed rerun results",isOn:$useRerun).toggleStyle(.checkbox)
                            Text("Connection tests run at the selected concurrency before participant coding. Tokens and timing are recorded separately.").foregroundStyle(.secondary)
                        }
                        EighthClimeRule();Text("\(selected.count) transcript(s) · \(prompts.count) dimension(s) · \(selected.reduce(0){$0+$1.int("focal_count")}*prompts.count) focal assessments").font(EighthClimeType.label())
                    }
                    if let localError { Text(localError).foregroundStyle(EighthClimeTheme.danger) }
                }.frame(maxWidth:.infinity,alignment:.leading).padding(24) }
            }
        } footer:{Spacer();Button("Cancel") { dismiss() }.disabled(working);if step>0 { Button("Back") { step-=1 } };Button(step==3 ? manual ? "Create manual coding set":"Queue coding run":"Continue") { next() }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(working || (step==0 && (project.isEmpty || selected.isEmpty)) || (step==2 && prompts.isEmpty))}
        .sheet(isPresented:$savingConfiguration) { ConfigurationEditor(initial:execution) }
        .onChange(of:execution.basedOn) { _,id in if !id.isEmpty { prompts=execution.prompts } }
        .frame(width:970,height:660).onAppear { project=store.projectFilter.isEmpty ? store.projects.first?.id ?? "":store.projectFilter;preparations=store.initialPreparations;name="Coding run "+Date().formatted(date:.abbreviated,time:.shortened);let settings=store.snapshot.object("settings");model=settings.string("default_model").isEmpty ? "gpt-6.1-sol":settings.string("default_model");reasoning=settings.string("default_reasoning").isEmpty ? "high":settings.string("default_reasoning");concurrency=String(settings.int("default_concurrency")==0 ? 8:settings.int("default_concurrency"));execution.model=model;execution.reasoning=reasoning;execution.concurrency=concurrency }
    }
    func next() {
        localError=nil
        if step==0 { guard !project.isEmpty && !selected.isEmpty else { localError="Choose a project and at least one prepared transcript.";return };step=1;return }
        if step==1 {
            working=true;Task { defer { working=false };do { for transcript in selected { let sid=transcript.string("session_id");if let type=sessionTypes[sid] { _=try await store.call("save_record",["kind":"sessions","fields":["id":sid,"title":transcript.string("session_title"),"session_type_id":type.isEmpty ? NSNull():type as Any]]) } };step=2 } catch { localError=error.localizedDescription } };return
        }
        if step==2 { guard !prompts.isEmpty else { localError="Choose at least one codebook version.";return };step=3;return }
        guard let n=Int(execution.concurrency),n>0,let p=Int(execution.preceding),p>=0,let f=Int(execution.following),f>=0 else { localError="Concurrency must be positive; context counts must be nonnegative integers.";return }
        working=true
        Task { defer { working=false };do {
            for id in prompts { if let prompt=store.snapshot.records("prompts").first(where:{$0.id==id}) { _=try await store.call("permit_codebook",["project_id":project,"codebook_version_id":prompt.string("codebook_version_id")]) } }
            _=try await store.call("queue_run",["project_id":project,"name":name,"preparation_ids":selected.map{$0.string("preparation_id")},"prompt_ids":store.snapshot.records("prompts").filter{prompts.contains($0.id)}.map(\.id),"model":execution.model,"reasoning":execution.reasoning,"based_on_preset_version_id":manual ? "":execution.basedOn,"concurrency":n,"preceding":p,"following":f,"manual":manual,"use_rerun_results":useRerun]);await store.refresh();store.route = manual ? .runs:.queue;dismiss()
        } catch { localError=error.localizedDescription } }
    }
}
