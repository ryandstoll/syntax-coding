import SwiftUI
import EighthClimeDesign

struct ConfigurationsView:View {
    @EnvironmentObject private var store:AppStore
    @State private var selected:String?
    @State private var version:String?
    @State private var editing:ConfigurationSelection?
    @State private var archived=false
    private var all:[Record] { store.snapshot.records("configuration_presets") }
    private var rows:[Record] {
        var seen=Set<String>()
        return all.filter { row in (archived != row.string("archived_at").isEmpty) && seen.insert(row.string("preset_id")).inserted }
    }
    private var versions:[Record] { all.filter{$0.string("preset_id")==selected} }
    private var record:Record? { versions.first{$0.id==version} ?? versions.first }
    var body:some View {
        HSplitView {
            VStack(spacing:0) {
                Picker("Configurations",selection:Binding(get:{archived},set:{archived=$0;selected=nil;version=nil})) { Text("Active").tag(false);Text("Archived").tag(true) }.pickerStyle(.segmented).labelsHidden().padding(10)
                EighthClimeRule()
                GeometryReader { viewport in
                    ScrollView {
                        VStack(spacing:0) {
                            ForEach(rows) { row in configurationRow(row);EighthClimeRule() }
                            if rows.isEmpty { Text(archived ? "No archived configurations":"No saved configurations").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary).padding(14) }
                        }.frame(maxWidth:.infinity,minHeight:viewport.size.height,alignment:.topLeading)
                        .background { Color.clear.contentShape(Rectangle()).onTapGesture { selected=nil;version=nil } }
                    }
                }
                HStack {
                    Button("New configuration",ecIcon:"plus") { editing=ConfigurationSelection(source:nil) }.labelStyle(.iconOnly).help("New configuration")
                    Button(archived ? "Restore configuration":"Archive configuration",ecIcon:archived ? "arrow.clockwise":"minus") { archive() }.labelStyle(.iconOnly).help(archived ? "Restore configuration":"Archive configuration").disabled(record==nil || store.busy)
                    Spacer()
                }.buttonStyle(EighthClimeIconButtonStyle(size:.compact)).padding(8).background(EighthClimeTheme.panel)
            }.frame(minWidth:230,idealWidth:260,maxWidth:300).overlay { Rectangle().strokeBorder(EighthClimeTheme.line) }
            if let record {
                ConfigurationDetailView(record:record,versions:versions,version:$version) { editing=ConfigurationSelection(source:record) }.frame(minWidth:450)
            } else {
                VStack(spacing:14) {
                    Text(rows.isEmpty ? (archived ? "No archived configurations":"No saved configurations"):"Choose a configuration").font(EighthClimeType.heading(18))
                    Text("Save codebook versions and execution settings for future runs or experiment conditions.").font(EighthClimeType.body(13)).foregroundStyle(EighthClimeTheme.secondary).multilineTextAlignment(.center).frame(maxWidth:360)
                    if !archived { Button("New configuration…") { editing=ConfigurationSelection(source:nil) }.buttonStyle(EighthClimeButtonStyle(.primary)) }
                }.frame(maxWidth:.infinity,maxHeight:.infinity).frame(minWidth:450)
            }
        }.padding(24)
        .sheet(item:$editing) { selection in
            ConfigurationEditor(source:selection.source,didSave:{ saved in archived=false;selected=saved.string("preset_id");version=saved.id }).environmentObject(store)
        }
        .onChange(of:store.libraryGeneration) { _,_ in selected=nil;version=nil;editing=nil;archived=false }
        .onReceive(store.$snapshot) { _ in if let selected,!rows.contains(where:{$0.string("preset_id")==selected}) { self.selected=nil;version=nil } }
    }
    private func configurationRow(_ row:Record)->some View {
        var draft=ExecutionConfiguration();draft.apply(row)
        let id=row.string("preset_id");let current=selected==id
        return Button { selected=id;version=nil } label: {
            VStack(alignment:.leading,spacing:5) {
                Text(row.string("preset_name")).font(EighthClimeType.label(13)).lineLimit(2)
                Text("v\(row.int("version")) · "+draft.model).font(EighthClimeType.caption).lineLimit(1)
                Text(draft.reasoning+" · "+draft.concurrency+" concurrent").font(EighthClimeType.caption).lineLimit(1)
            }.frame(maxWidth:.infinity,alignment:.leading).padding(14).contentShape(Rectangle())
                .foregroundStyle(current ? EighthClimeTheme.onSelection:EighthClimeTheme.ink).background(current ? EighthClimeTheme.ink:.clear)
        }.buttonStyle(.plain).accessibilityLabel(row.string("preset_name")+", version \(row.int("version"))").accessibilityAddTraits(current ? .isSelected:[])
    }
    private func archive() {
        guard let record else { return }
        let shouldArchive = !archived
        store.perform { _=try await store.call("configuration_archive",["id":record.string("preset_id"),"archived":shouldArchive]);await store.refresh();selected=nil;version=nil }
    }
}
private struct ConfigurationSelection:Identifiable { let id=UUID();let source:Record? }
