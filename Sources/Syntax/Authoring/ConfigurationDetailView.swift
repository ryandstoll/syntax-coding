import SwiftUI
import EighthClimeDesign

struct ConfigurationDetailView:View {
    @EnvironmentObject private var store:AppStore
    let record:Record
    let versions:[Record]
    @Binding var version:String?
    let newVersion:()->Void
    private var draft:ExecutionConfiguration { var value=ExecutionConfiguration();value.apply(record);return value }
    var body:some View {
        ScrollView {
            VStack(alignment:.leading,spacing:24) {
                HStack(alignment:.top) {
                    Text(record.string("preset_name")).font(EighthClimeType.heading(18)).textSelection(.enabled)
                    Spacer()
                    Button("New version…",action:newVersion).disabled(!record.string("archived_at").isEmpty)
                }
                HStack {
                    Text("Version").font(EighthClimeType.label(13))
                    Picker("Version",selection:Binding(get:{record.id},set:{version=$0})) {
                        ForEach(versions) { value in Text("v\(value.int("version")) · "+CostFormatting.date(value.string("created_at"))).tag(value.id) }
                    }.labelsHidden()
                }
                SettingsSection(title:"Execution") {
                    SettingsValueRow("Model",value:draft.model)
                    SettingsValueRow("Reasoning effort",value:draft.reasoning)
                    SettingsValueRow("Shared concurrency",value:draft.concurrency)
                    SettingsValueRow("Preceding blocks",value:draft.preceding)
                    SettingsValueRow("Following blocks",value:draft.following)
                }
                SettingsSection(title:"Dimensional codebooks") {
                    ForEach(store.snapshot.records("prompts").filter{draft.prompts.contains($0.id)}) { prompt in
                        VStack(alignment:.leading,spacing:4) {
                            Text(prompt.string("dimension_name")).font(EighthClimeType.label(13))
                            Text(prompt.string("codebook_version")+" · "+prompt.string("prompt_version")).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                        }
                    }
                }
                Text("Saved versions are retained. Create a new version to change these settings; existing coding runs keep their frozen configuration.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                if !record.string("archived_at").isEmpty { Text("Archived configurations remain available for inspection. Restore this configuration to create another version.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
            }.padding(.leading,20).padding(.vertical,12)
        }
    }
}
