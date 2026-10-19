import AppKit
import SwiftUI
import EighthClimeDesign

struct ExperimentsView:View {
    @EnvironmentObject var store:AppStore
    @State private var selected:String?
    @State private var setup=false
    var body:some View {
        VStack(spacing:0) {
            ScreenActions { Button("New experiment…") { setup=true }.buttonStyle(EighthClimeButtonStyle(.primary)) }
            if store.snapshot.records("experiments").isEmpty { EmptyPage(title:"No experiments yet",message:"Compare execution settings or codebook versions on the same transcripts and dimensions. Each repetition uses independent coding requests.",action:"New experiment…",perform:{setup=true},icon:"line.3.horizontal.decrease") }
            else { HSplitView {
                DesktopRecordList(rows:store.snapshot.records("experiments"),selection:$selected) { row,chosen in
                    VStack(alignment:.leading,spacing:5) { Text(row.title).lineLimit(2);Text(store.projects.first{$0.id==row.string("project_id")}?.title ?? "").font(EighthClimeType.caption).foregroundStyle(chosen ? EighthClimeTheme.onSelection.opacity(0.75):EighthClimeTheme.secondary) }.padding(.vertical,8)
                }.frame(minWidth:210,idealWidth:250,maxWidth:400)
                if let selected { ExperimentDetailView(id:selected).id(selected) }
                else { EmptyPage(title:"Choose an experiment",message:"View condition settings, progress, processing descriptives and paired agreement.") }
            } }
        }.sheet(isPresented:$setup) { ExperimentSetup() }
    }
}
struct ExperimentCondition:Identifiable {
    var id=UUID()
    var name=""
    var execution=ExecutionConfiguration()
}
struct ExperimentSetup:View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) var dismiss
    @State private var name="New experiment"
    @State private var purpose=""
    @State private var project=""
    @State private var repetitions="1"
    @State private var preparations=Set<String>()
    @State private var conditions=[ExperimentCondition(name:"Condition 1"),ExperimentCondition(name:"Condition 2")]
    @State private var localError:String?
    @State private var working=false
    private var candidates:[Record] {
        let sessions=Set(store.snapshot.records("project_sessions").filter{$0.string("project_id")==project}.map{$0.string("session_id")})
        return store.transcripts.filter{sessions.contains($0.string("session_id")) && !$0.string("preparation_id").isEmpty}
    }
    private var differences:[String] {
        var result:[String]=[]
        for (label,values) in [("Model",conditions.map{$0.execution.model}),("Reasoning",conditions.map{$0.execution.reasoning}),("Concurrency",conditions.map{$0.execution.concurrency}),("Preceding blocks",conditions.map{$0.execution.preceding}),("Following blocks",conditions.map{$0.execution.following})] {
            if Set(values).count>1 { result.append(label+": "+zip(conditions,values).map{$0.name+" · "+$1}.joined(separator:"; ")) }
        }
        if Set(conditions.map{$0.execution.prompts.sorted().joined(separator:",")}).count>1 { result.append("Codebook / prompt versions differ between conditions.") }
        return result
    }
    var body:some View {
        EighthClimeSheet("New experiment",subtitle:"Conditions and repetitions run sequentially. Concurrency is shared within the active condition run.") {
            ScrollView { VStack(alignment:.leading,spacing:20) {
                HStack { Field(title:"Experiment name",text:$name);SelectRecord(label:"Project",rows:store.projects,selection:$project,empty:"Choose project");Field(title:"Repetitions per condition",text:$repetitions).frame(width:170) }
                Field(title:"Purpose (optional)",text:$purpose)
                HStack { Text("Transcripts").font(EighthClimeType.heading(17));Spacer();Button("Select all") { preparations=Set(candidates.map{$0.string("preparation_id")}) }.disabled(candidates.isEmpty) }
                if candidates.isEmpty { Text("Choose a project with prepared transcripts.").foregroundStyle(EighthClimeTheme.secondary) }
                ForEach(candidates) { transcript in Toggle(transcript.title,isOn:Binding(get:{preparations.contains(transcript.string("preparation_id"))},set:{if $0 { preparations.insert(transcript.string("preparation_id")) } else { preparations.remove(transcript.string("preparation_id")) }})).toggleStyle(.checkbox) }
                EighthClimeRule()
                Text("What differs").font(EighthClimeType.label())
                if differences.isEmpty { Text("Settings are identical. This can compare independent repeated coding.").foregroundStyle(EighthClimeTheme.secondary) }
                ForEach(differences,id:\.self) { Text($0).textSelection(.enabled) }
                ForEach($conditions) { $condition in
                    VStack(alignment:.leading,spacing:14) {
                        EighthClimeRule()
                        Field(title:"Condition name",text:$condition.name)
                        SavedConfigurationPicker(draft:$condition.execution)
                        PromptSelection(selected:$condition.execution.prompts)
                        ExecutionConfigurationFields(draft:$condition.execution)
                    }
                }
                HStack { Button("Add condition") { conditions.append(ExperimentCondition(name:"Condition \(conditions.count+1)",execution:conditions.last?.execution ?? ExecutionConfiguration())) };if conditions.count>2 { Button("Remove last condition") { conditions.removeLast() } } }
                Text("Each condition must use the same dimensions and prepared transcripts. Versions and compatible context counts may differ. Experiment results remain separate from selected coding results.").foregroundStyle(EighthClimeTheme.secondary)
                if let reps=Int(repetitions),reps>0 { Text("\(conditions.count) conditions × \(reps) repetitions · \(preparations.count) transcripts").font(EighthClimeType.label()) }
                if let localError { Text(localError).foregroundStyle(EighthClimeTheme.danger) }
            }.padding(24) }
        } footer:{Spacer();Button("Cancel") { dismiss() }.disabled(working);Button(working ? "Freezing…":"Queue experiment") { start() }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(working || preparations.isEmpty)}
        .frame(width:1000,height:740).onChange(of:project) { _,_ in preparations=[] }
        .onAppear {
            project=store.projectFilter.isEmpty ? store.projects.first?.id ?? "":store.projectFilter
            let defaults=store.snapshot.object("settings")
            for index in conditions.indices {
                conditions[index].execution.model=defaults.string("default_model")
                conditions[index].execution.reasoning=defaults.string("default_reasoning")
                conditions[index].execution.concurrency=String(max(1,defaults.int("default_concurrency")))
                if let prompt=store.snapshot.records("prompts").first { conditions[index].execution.prompts=[prompt.id] }
            }
        }
    }
    private func start() {
        do {
            guard let reps=Int(repetitions),reps>0,reps<=Int(Int32.max),!project.isEmpty,!preparations.isEmpty else { throw UpdateFailure.message("Choose a project, transcripts, and positive repetition count.") }
            let values=try conditions.map { condition -> [String:Any] in var value=try condition.execution.payload(promptOrder:store.snapshot.records("prompts"));value["name"]=condition.name;return value }
            working=true;Task { defer { working=false };do {
                for id in Set(conditions.flatMap{$0.execution.prompts}) { if let prompt=store.snapshot.records("prompts").first(where:{$0.id==id}) { _=try await store.call("permit_codebook",["project_id":project,"codebook_version_id":prompt.string("codebook_version_id")]) } }
                _=try await store.call("queue_experiment",["name":name,"purpose":purpose,"project_id":project,"preparation_ids":candidates.filter{preparations.contains($0.string("preparation_id"))}.map{$0.string("preparation_id")},"conditions":values,"repetitions":reps]);await store.refresh();dismiss()
            } catch { localError=error.localizedDescription } }
        } catch { localError=error.localizedDescription }
    }
}
