import SwiftUI
import EighthClimeDesign

struct ConfigurationEditor:View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) var dismiss
    var source:Record?
    var initial:ExecutionConfiguration?=nil
    var didSave:((Record)->Void)?=nil
    @State private var draft=ExecutionConfiguration()
    @State private var name=""
    @State private var baseVersion=""
    @State private var working=false
    @State private var error:String?
    var body:some View {
        EighthClimeSheet(source==nil ? "New configuration":"New configuration version",subtitle:"Published codebooks and explicit execution settings. Saving does not start coding.") {
            ScrollView { VStack(alignment:.leading,spacing:18) {
                Field(title:"Configuration name",text:$name)
                Text("Dimensions / published versions").font(EighthClimeType.label())
                PromptSelection(selected:$draft.prompts)
                EighthClimeRule();ExecutionConfigurationFields(draft:$draft)
                Text("Context counts must match the selected prompts. Concurrency is shared across all transcripts and dimensions. Each request uses a fresh Codex session through ChatGPT.").foregroundStyle(EighthClimeTheme.secondary)
                if let error { Text(error).foregroundStyle(EighthClimeTheme.danger) }
            }.padding(24) }
        } footer: {
            Spacer();Button("Cancel") { dismiss() }.disabled(working)
            Button(working ? "Saving…":"Save configuration") { save() }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(working || source?.string("archived_at").isEmpty==false)
        }.frame(width:780,height:650).onAppear {
            if let source { draft.apply(source);name=source.string("preset_name");baseVersion=store.snapshot.records("configuration_presets").first{$0.string("preset_id")==source.string("preset_id")}?.id ?? source.id }
            else if let initial { draft=initial }
            else { let defaults=store.snapshot.object("settings");draft.model=defaults.string("default_model");draft.reasoning=defaults.string("default_reasoning");draft.concurrency=String(max(1,defaults.int("default_concurrency"))) }
        }
    }
    private func save() {
        do {
            var payload=try draft.payload(promptOrder:store.snapshot.records("prompts"));payload["name"]=name
            if let source { payload["preset_id"]=source.string("preset_id");payload["base_version_id"]=baseVersion }
            working=true;Task { defer { working=false };do { let saved=try await store.call("configuration_save",payload);await store.refresh();didSave?(saved);dismiss() } catch { self.error=error.localizedDescription } }
        } catch { self.error=error.localizedDescription }
    }
}
