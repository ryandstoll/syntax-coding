import SwiftUI
import EighthClimeDesign

struct ExecutionConfiguration {
    var prompts=Set<String>()
    var model="gpt-6.1-sol"
    var reasoning="high"
    var concurrency="8"
    var preceding="1"
    var following="0"
    var basedOn=""
    init(defaults:Record=Record()) {
        if !defaults.string("default_model").isEmpty { model=defaults.string("default_model") }
        if !defaults.string("default_reasoning").isEmpty { reasoning=defaults.string("default_reasoning") }
        if defaults.int("default_concurrency")>0 { concurrency=String(defaults.int("default_concurrency")) }
    }
    mutating func apply(_ record:Record) {
        guard let raw=record.string("settings_json").data(using:.utf8),let values=(try? JSONSerialization.jsonObject(with:raw)) as? [String:Any] else { return }
        prompts=Set(values["prompt_ids"] as? [String] ?? [])
        model=values["model"] as? String ?? "";reasoning=values["reasoning"] as? String ?? ""
        concurrency=String(values["concurrency"] as? Int ?? 8);preceding=String(values["preceding"] as? Int ?? 1);following=String(values["following"] as? Int ?? 0);basedOn=record.id
    }
    func payload(promptOrder:[Record],manual:Bool=false) throws -> [String:Any] {
        guard let n=Int(concurrency),n>0,n<=Int(Int32.max),let p=Int(preceding),p>=0,p<=Int(Int32.max),let f=Int(following),f>=0,f<=Int(Int32.max) else { throw UpdateFailure.message("Concurrency must be a positive integer; context counts must be nonnegative integers.") }
        guard !model.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty,!reasoning.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty else { throw UpdateFailure.message("Enter the exact model and reasoning effort.") }
        guard !prompts.isEmpty,prompts.isSubset(of:Set(promptOrder.map(\.id))) else { throw UpdateFailure.message("Choose available published codebook versions.") }
        var values:[String:Any] = ["prompt_ids":promptOrder.filter{prompts.contains($0.id)}.map(\.id),"model":model,"reasoning":reasoning,"concurrency":n,"preceding":p,"following":f]
        if !manual && !basedOn.isEmpty { values["based_on_preset_version_id"]=basedOn }
        return values
    }
}

struct SavedConfigurationPicker:View {
    @EnvironmentObject var store:AppStore
    @Binding var draft:ExecutionConfiguration
    private var rows:[Record] { store.snapshot.records("configuration_presets").filter{$0.string("archived_at").isEmpty} }
    var body:some View {
        HStack(spacing:12) {
            Text("Saved configuration").font(EighthClimeType.label(13))
            Picker("Saved configuration",selection:Binding(get:{draft.basedOn},set:{id in if let row=rows.first(where:{$0.id==id}) { draft.apply(row) } else { draft.basedOn="" } })) {
                Text("Custom settings").tag("")
                ForEach(rows) { row in Text(row.string("preset_name")+" · v\(row.int("version"))").tag(row.id) }
            }.labelsHidden().frame(maxWidth:360)
            Spacer(minLength:0)
        }
    }
}
struct ExecutionConfigurationFields:View {
    @Binding var draft:ExecutionConfiguration
    var body:some View {
        VStack(alignment:.leading,spacing:14) {
            HStack { Field(title:"Exact model identifier",text:$draft.model);Field(title:"Reasoning effort",text:$draft.reasoning) }
            HStack { Field(title:"Shared concurrency",text:$draft.concurrency);Field(title:"Preceding blocks",text:$draft.preceding);Field(title:"Following blocks",text:$draft.following) }
        }
    }
}
struct PromptSelection:View {
    @EnvironmentObject var store:AppStore
    @Binding var selected:Set<String>
    var showDetails=false
    var body:some View {
        VStack(alignment:.leading,spacing:10) {
            ForEach(store.snapshot.records("prompts")) { prompt in
                Toggle(isOn:Binding(get:{selected.contains(prompt.id)},set:{enabled in
                    if enabled { for row in store.snapshot.records("prompts").filter({$0.string("dimension_id")==prompt.string("dimension_id")}) { selected.remove(row.id) };selected.insert(prompt.id) } else { selected.remove(prompt.id) }
                })) {
                    let version=prompt.string("codebook_version")+" · "+prompt.string("prompt_version")
                    if showDetails {
                        VStack(alignment:.leading,spacing:5) {
                            Text(prompt.string("dimension_name")).font(EighthClimeType.label())
                            Text(version).foregroundStyle(.secondary)
                            if prompt.string("coding_contract") != "syntax-assessment-v2" {
                                Text("Previous request format · Update in Codebook Studio before model coding").font(EighthClimeType.caption).foregroundStyle(.secondary)
                            }
                        }
                    } else { Text(prompt.string("dimension_name")+" · "+version) }
                }.toggleStyle(.checkbox).padding(.vertical,showDetails ? 7:0)
            }
        }
    }
}
