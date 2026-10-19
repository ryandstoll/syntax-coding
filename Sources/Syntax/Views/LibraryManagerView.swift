import AppKit
import SwiftUI
import EighthClimeDesign

struct LibraryManagerView:View {
    @EnvironmentObject private var store:AppStore
    @Environment(\.dismiss) private var dismiss
    @State private var rename=false
    @State private var name=""
    @State private var browsing=false
    @State private var joining=false
    private var locked:Bool { store.storageLocked || store.cloud.busy }
    private var entries:[LibraryEntry] { store.libraries.isEmpty ? [LibraryEntry(path:store.engine.library.path,name:store.libraryName,kind:store.libraryKind)] : store.libraries }
    var body:some View {
        EighthClimeSheet("Libraries",subtitle:"Each library keeps its own projects, transcripts, codebooks and coding history.") {
            ScrollView {
                VStack(alignment:.leading,spacing:16) {
                    VStack(spacing:0) {
                        ForEach(entries) { library in libraryRow(library);EighthClimeRule() }
                        HStack {
                            Menu {
                                Button("New Library…") { store.chooseLibrary(create:true) }
                                Button("Open Library…") { store.chooseLibrary(create:false) }
                                Divider()
                                Button("Join Shared Library…") { joining=true }.disabled(!store.cloud.available)
                            } label: { ClimeMenuIcon("plus").frame(width:26,height:26) }.menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize().help("Add Library").accessibilityLabel("Add Library").disabled(locked)
                            Spacer()
                            Button("Connect Another Mac…") { browsing=true }.disabled(locked || !store.cloud.available)
                        }.padding(8).background(EighthClimeTheme.panel)
                    }.overlay { Rectangle().strokeBorder(EighthClimeTheme.line) }
                    Text("Opening another library keeps this one in place. Account connections and device settings stay on this Mac.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                    if store.managingLibrary || store.cloud.busy { HStack { ProgressView().controlSize(.small);Text("Verifying library…") } }
                    if let error=store.error { Text(error).foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled) }
                }.padding(24)
            }
        } footer: { Spacer();Button("Done") { dismiss() }.keyboardShortcut(.cancelAction) }
        .frame(width:700,height:470)
        .sheet(isPresented:$browsing) { CloudLibraryBrowser(cloud:store.cloud).environmentObject(store) }
        .sheet(isPresented:$joining) { JoinLibraryView(cloud:store.cloud).environmentObject(store) }
        .alert("Rename library",isPresented:$rename) {
            TextField("Library name",text:$name)
            Button("Cancel",role:.cancel) {}
            Button("Save") { store.manageLibrary("library_rename",["name":name]) }.disabled(name.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
        }
        .onChange(of:store.libraryGeneration) { _,_ in dismiss() }
    }
    private func libraryRow(_ library:LibraryEntry)->some View {
        let current=library.path==store.engine.library.path
        let kind=current ? store.libraryKind:library.kind
        let exists=FileManager.default.fileExists(atPath:library.path+"/Research.sqlite")
        return HStack(spacing:16) {
            Button {
                if !current { store.manageLibrary("library_open",["path":library.path]) }
            } label: {
                HStack(spacing:16) {
                    ClimeIcon(LibraryEntry.icon(for:kind),size:20)
                    VStack(alignment:.leading,spacing:4) { Text(library.name).font(EighthClimeType.label(13));Text(exists ? LibraryEntry.label(for:kind):"Unavailable on this Mac").font(EighthClimeType.caption) }
                    Spacer()
                    if current { Text("Current").font(EighthClimeType.caption) }
                }.contentShape(Rectangle())
            }.buttonStyle(.plain).disabled(locked || !exists).accessibilityLabel(library.name+", "+LibraryEntry.label(for:kind)+(current ? ", Current":""))
            Menu {
                Button("Show in Finder") { store.browseFolder(library.path) }.disabled(!exists)
                if current {
                    Button("Rename…") { name=store.libraryName;rename=true }.disabled(locked || store.cloud.connection?.scope=="shared")
                    Button("Move…") { move() }.disabled(locked)
                } else {
                    Button("Open Library") { store.manageLibrary("library_open",["path":library.path]) }.disabled(locked || !exists)
                }
            } label: { ClimeMenuIcon("ellipsis",inverted:current).frame(width:26,height:26) }.menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize().accessibilityLabel("Library Options, "+library.name)
        }.padding(14).help(library.path).foregroundStyle(current ? EighthClimeTheme.onSelection:EighthClimeTheme.ink).background(current ? EighthClimeTheme.ink:.clear)
    }
    private func move() {
        let panel=NSSavePanel();panel.title="Move library";panel.nameFieldStringValue=store.engine.library.lastPathComponent;panel.canCreateDirectories=true
        if panel.runModal() == .OK,let url=panel.url { store.manageLibrary("library_move",["destination":url.path]) }
    }
}
