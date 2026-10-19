import SwiftUI
import EighthClimeDesign

struct LibrarySelector:View {
    @EnvironmentObject private var store:AppStore
    @State private var managing=false
    private var entries:[LibraryEntry] { store.libraries.isEmpty ? [LibraryEntry(path:store.engine.library.path,name:store.libraryName,kind:store.libraryKind)] : store.libraries }
    var body:some View {
        VStack(alignment:.leading,spacing:4) {
            Menu {
                ForEach(entries) { library in
                    Button {
                        if library.path != store.engine.library.path { store.manageLibrary("library_open",["path":library.path]) }
                    } label: {
                        Label { Text(library.name) } icon: { ClimeMenuIcon(library.path==store.engine.library.path ? "checkmark":library.icon) }
                    }.help(library.path)
                }
                Divider()
                Button("New Library…") { store.chooseLibrary(create:true) }
                Button("Open Library…") { store.chooseLibrary(create:false) }
                Button("Manage libraries…") { managing=true }
            } label: {
                HStack {
                    ClimeMenuIcon(LibraryEntry.icon(for:store.libraryKind))
                    Text(store.libraryName).font(EighthClimeType.label(13)).lineLimit(1)
                    Spacer()
                    ClimeMenuIcon("chevron.down").font(EighthClimeType.caption)
                }
            }.menuStyle(.borderlessButton).disabled(store.storageLocked || store.cloud.busy).accessibilityLabel("Library, "+store.libraryName)
            Text(LibraryEntry.label(for:store.libraryKind)).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary).lineLimit(1)
            if store.cloud.connection != nil,(store.cloud.busy || store.cloud.error != nil || store.cloud.connection?.enabled==false) {
                Text(store.cloud.error == nil ? store.cloud.message:"Sync needs attention").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary).lineLimit(1)
            }
        }.frame(maxWidth:.infinity,alignment:.leading)
        .sheet(isPresented:$managing) { LibraryManagerView().environmentObject(store) }
    }
}
