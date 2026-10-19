import SwiftUI
import EighthClimeDesign

struct CloudLibraryBrowser:View {
    @EnvironmentObject private var store:AppStore
    @Environment(\.dismiss) private var dismiss
    @ObservedObject var cloud:LibraryCloudController
    @State private var searched=false
    var body:some View {
        EighthClimeSheet("Connect Another Mac",subtitle:"Open an existing iCloud library as a separate local copy.") {
            VStack(alignment:.leading,spacing:16) {
                Text("Use the same Apple Account for your own libraries, or accept an invitation to a shared library.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                HStack { Button("Find my libraries") { searched=true;cloud.findLibraries() }.disabled(cloud.busy || !cloud.available);if cloud.busy { ProgressView().controlSize(.small) };Spacer() }
                ScrollView {
                    VStack(spacing:0) {
                        ForEach(cloud.libraries) { library in
                            HStack {
                                ClimeIcon(library.scope=="shared" ? "person.2":"person.crop.circle")
                                VStack(alignment:.leading,spacing:4) { Text(library.name).font(EighthClimeType.label(13));Text(library.scope=="shared" ? "Shared with you":"Your Apple Account").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
                                Spacer()
                                Button("Open on this Mac") { cloud.download(library) }.disabled(cloud.busy || store.storageLocked || library.id==cloud.summary.string("workspace"))
                            }.padding(14)
                            EighthClimeRule()
                        }
                        if cloud.libraries.isEmpty { Text(searched && !cloud.busy ? "No libraries found for this Apple Account.":"Find your libraries to choose one to open.").foregroundStyle(EighthClimeTheme.secondary).frame(maxWidth:.infinity,minHeight:110) }
                    }
                }.overlay { Rectangle().strokeBorder(EighthClimeTheme.line) }
                if let error=cloud.error { Text(error).foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled) }
                if !cloud.available { Text("Install the signed iCloud-enabled build to connect.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
            }.padding(24)
        } footer: { Spacer();Button("Done") { dismiss() }.keyboardShortcut(.cancelAction) }.frame(width:640,height:450)
        .onChange(of:store.libraryGeneration) { _,_ in dismiss() }
    }
}

struct JoinLibraryView:View {
    @EnvironmentObject private var store:AppStore
    @Environment(\.dismiss) private var dismiss
    @ObservedObject var cloud:LibraryCloudController
    @State private var link=""
    var body:some View {
        EighthClimeSheet("Join Shared Library",subtitle:"Syntax") {
            VStack(alignment:.leading,spacing:16) {
                EighthClimeLabeledField("Invitation link",text:$link)
                Text("The library opens as a separate local copy. Your existing libraries stay in place.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                if let error=cloud.error { Text(error).foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled) }
                if cloud.busy { ProgressView().controlSize(.small) }
            }.padding(24)
        } footer: {
            Spacer();Button("Cancel") { dismiss() }.keyboardShortcut(.cancelAction)
            Button("Join library") { cloud.join(url:link) }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(cloud.busy || !cloud.available || store.storageLocked || link.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
        }.frame(width:560,height:310).onChange(of:store.libraryGeneration) { _,_ in dismiss() }
    }
}
