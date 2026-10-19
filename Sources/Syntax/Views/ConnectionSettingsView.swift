import AppKit
import SwiftUI
import EighthClimeDesign

struct ConnectionSettingsView:View {
    @EnvironmentObject private var store:AppStore
    @State private var model=""
    @State private var reasoning=""
    @State private var concurrency=""
    @State private var customModel=false
    @State private var customReasoning=false
    @State private var loaded=false
    @State private var checking=false
    @State private var feedback=""
    @State private var failed=false
    @State private var prices=false
    @State private var pricing=Record()
    @FocusState private var focused:DefaultField?
    private enum DefaultField:Hashable { case model,reasoning,concurrency }
    private var models:[String] { ModelChoices.identifiers(store.connected.records("models")) }
    private var efforts:[String] { ModelChoices.reasoning(model,rows:store.connected.records("models")) }
    var body:some View {
        ScrollView {
            VStack(alignment:.leading,spacing:24) {
                VStack(alignment:.leading,spacing:16) {
                    HStack(spacing:12) {
                        ClimeIcon("person.crop.circle",size:20)
                        Text(AppEnvironment.current.simulated ? "Simulated coding":"ChatGPT").font(EighthClimeType.label(14))
                        Spacer()
                        if checking { ProgressView().controlSize(.small) }
                        Text(store.connected.bool("connected") ? "Connected":store.connected.values.isEmpty ? "Not checked":"Not connected").foregroundStyle(EighthClimeTheme.secondary)
                        Button("Check connection") { check("status") }.disabled(checking)
                        Button("Sign in…") { check("login") }.disabled(checking || AppEnvironment.current.simulated)
                    }
                    Text(AppEnvironment.current.simulated ? "Local simulated responses. No account is accessed and no model is called.":(AppEnvironment.current.isProduction ? "Uses your ChatGPT account through the official local Codex CLI.":"Uses your separate development ChatGPT connection through the official local Codex CLI.")).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                }.padding(20).overlay { Rectangle().strokeBorder(EighthClimeTheme.line) }
                SettingsSection(title:"New coding runs") {
                    SettingsRow(title:"Model") {
                        VStack(alignment:.leading,spacing:8) {
                            Picker("Model",selection:Binding(get:{ModelChoices.choice(model,available:models,custom:customModel)},set:{value in
                                if value==ModelChoices.custom { customModel=true }
                                else { customModel=false;model=value;save(.model) }
                            })) {
                                ForEach(models,id:\.self) { Text($0).tag($0) }
                                Text("Custom identifier…").tag(ModelChoices.custom)
                            }.labelsHidden().fixedSize(horizontal:true,vertical:false).frame(maxWidth:340,alignment:.leading)
                            if ModelChoices.choice(model,available:models,custom:customModel)==ModelChoices.custom {
                                TextField("Exact model identifier",text:$model).focused($focused,equals:.model).onSubmit { focused=nil }.accessibilityLabel("Exact model identifier").frame(maxWidth:420)
                            }
                        }
                    }
                    SettingsRow(title:"Reasoning effort") {
                        VStack(alignment:.leading,spacing:8) {
                            Picker("Reasoning effort",selection:Binding(get:{ModelChoices.choice(reasoning,available:efforts,custom:customReasoning)},set:{value in
                                if value==ModelChoices.custom { customReasoning=true }
                                else { customReasoning=false;reasoning=value;save(.reasoning) }
                            })) {
                                ForEach(efforts,id:\.self) { Text($0).tag($0) }
                                Text("Custom effort…").tag(ModelChoices.custom)
                            }.labelsHidden().fixedSize(horizontal:true,vertical:false).frame(maxWidth:220,alignment:.leading)
                            if ModelChoices.choice(reasoning,available:efforts,custom:customReasoning)==ModelChoices.custom {
                                TextField("Exact reasoning effort",text:$reasoning).focused($focused,equals:.reasoning).onSubmit { focused=nil }.accessibilityLabel("Exact reasoning effort").frame(maxWidth:220)
                            }
                        }
                    }
                    SettingsRow(title:"Shared concurrency") {
                        TextField("Shared concurrency",text:$concurrency).focused($focused,equals:.concurrency).onSubmit { focused=nil }.frame(width:140)
                    }
                    Text("Any positive whole number, shared across transcripts and dimensions within a run. Defaults apply to new runs; existing runs retain their settings.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                    if models.isEmpty { Text("Check the connection to populate model and reasoning menus. Saved custom values remain available.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
                }.disabled(!loaded)
                SettingsSection(title:"API cost estimates") {
                    HStack {
                        VStack(alignment:.leading,spacing:6) {
                            Text("Published model rates")
                            if !pricing.string("checked_at").isEmpty { Text("Checked "+CostFormatting.date(pricing.string("checked_at"))).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
                        }
                        Spacer();Button("Price table…") { prices=true }
                    }
                    Text("Estimates use each run’s model and saved rates. ChatGPT processing does not expose a separate API bill.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                }
                HStack {
                    Text("Codex executable").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                    Spacer();Button("Choose executable…") { chooseCLI() }
                }
                if !feedback.isEmpty { Text(feedback).font(EighthClimeType.caption).foregroundStyle(failed ? EighthClimeTheme.danger:EighthClimeTheme.secondary).textSelection(.enabled) }
            }.padding(24)
        }
        .task(id:store.libraryGeneration) { await load() }
        .onChange(of:focused) { old,_ in if let old { save(old) } }
        .onDisappear { if let focused { save(focused) } }
        .sheet(isPresented:$prices,onDismiss:{ Task { pricing=(try? await store.call("pricing_catalog")) ?? Record() } }) {
            EighthClimeSheet("API pricing",subtitle:"Published rates used for model-specific cost estimates.") {
                PricingSettingsView().environmentObject(store).padding(24)
            } footer: { Spacer();Button("Done") { prices=false }.keyboardShortcut(.cancelAction) }.frame(width:900,height:760)
        }
    }
    private func load() async {
        loaded=false
        do {
            let current=try await store.call("snapshot");guard !Task.isCancelled else { return }
            let settings=current.object("settings");focused=nil
            model=settings.string("default_model");reasoning=settings.string("default_reasoning");concurrency=String(max(1,settings.int("default_concurrency")))
            customModel=false;customReasoning=false;feedback="";loaded=true
            pricing=(try? await store.call("pricing_catalog")) ?? Record()
        } catch { failed=true;feedback=error.localizedDescription }
    }
    private func save(_ field:DefaultField) {
        guard loaded else { return }
        let key:String;let value:Any
        switch field {
        case .model:
            guard !model.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty else { failed=true;feedback="Enter a model identifier.";return };key="default_model";value=model
        case .reasoning:
            guard !reasoning.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty else { failed=true;feedback="Enter a reasoning effort.";return };key="default_reasoning";value=reasoning
        case .concurrency:
            guard let count=Int(concurrency),count>0 else { failed=true;feedback="Concurrency must be a positive integer.";return };key="default_concurrency";value=count
        }
        guard String(describing:store.snapshot.object("settings").values[key] ?? "") != String(describing:value) else { return }
        let generation=store.libraryGeneration
        Task {
            guard generation==store.libraryGeneration else { return }
            do { _=try await store.call("setting",["key":key,"value":value]);await store.refresh();guard generation==store.libraryGeneration else { return };failed=false;feedback="Default saved." }
            catch { guard generation==store.libraryGeneration else { return };failed=true;feedback=error.localizedDescription }
        }
    }
    private func check(_ action:String) {
        checking=true;feedback="";let generation=store.libraryGeneration
        Task {
            defer { checking=false }
            do {
                let result=try await store.call("account",["action":action]);guard generation==store.libraryGeneration else { return }
                store.connected=result;failed = !result.bool("connected");feedback=failed ? "Sign in using a ChatGPT account.":"Connected. Model access is checked again before coding."
            } catch { guard generation==store.libraryGeneration else { return };failed=true;feedback=error.localizedDescription }
        }
    }
    private func chooseCLI() {
        let panel=NSOpenPanel();panel.title="Choose official Codex executable"
        if panel.runModal() == .OK,let url=panel.url {
            Task { do { _=try await store.call("setting",["key":"codex_path","value":url.path]);failed=false;feedback="Codex executable saved." } catch { failed=true;feedback=error.localizedDescription } }
        }
    }
}
