import AppKit
import SwiftUI
import EighthClimeDesign

struct CloudLibrarySettingsView: View {
    @EnvironmentObject private var store: AppStore
    @ObservedObject var cloud: LibraryCloudController
    @State private var confirmConnect=false
    @State private var invite=false
    @State private var join=false
    @State private var email=""
    @State private var readOnly=false
    @State private var browsing=false
    @State private var conflict: Record?
    @State private var removing: SyntaxCloudMember?
    var body: some View {
        VStack(alignment:.leading,spacing:24) {
            SettingsSection(title:"Sync") {
                SettingsValueRow("Status",value:cloud.message)
                if let connection=cloud.connection {
                    SettingsValueRow("Library",value:store.libraryName)
                    SettingsValueRow("Pending changes",value:cloud.summary.int("pending_uploads").formatted())
                    if let date=connection.lastSync { SettingsValueRow("Last synced",value:date.formatted(date:.abbreviated,time:.shortened)) }
                    HStack(spacing:10) {
                        Button("Sync now") { cloud.syncNow() }.disabled(!connection.enabled || cloud.busy || !cloud.available)
                        if connection.enabled { Button("Pause sync") { cloud.pause() }.disabled(!cloud.available) }
                        else { Button("Resume sync") { cloud.connect() }.disabled(cloud.busy || !cloud.available) }
                    }
                } else {
                    Button("Connect this library to iCloud…") { confirmConnect=true }.disabled(!cloud.available || cloud.busy || store.storageLocked)
                }
                if cloud.busy {
                    HStack(alignment:.top,spacing:10) {
                        ProgressView().controlSize(.small)
                        VStack(alignment:.leading,spacing:4) {
                            Text(cloud.transfer.phase)
                            if !cloud.transfer.detail.isEmpty { Text(cloud.transfer.detail).font(EighthClimeType.caption).foregroundStyle(.secondary) }
                        }
                    }.accessibilityElement(children:.combine)
                }
                HStack(alignment:.top,spacing:24) {
                    policy("Syncs to iCloud",rows:["Research records and relationships","Transcripts and prepared source text","Codebooks, prompts and configurations","Results, evidence and saved coding history"])
                    policy("Stays on this Mac",rows:["Account credentials and device settings","Coding processes and execution queue","Runtime files","Export and backup destinations"])
                }.padding(.top,12)
                Text("Local copies remain available offline. Coding runs execute on the Mac that starts them.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                if !cloud.available { Text("This local build has no iCloud access. Install the signed cloud-enabled release to connect.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
            }
            SettingsSection(title:"People and Macs") {
                Text("Your personal libraries use your Apple Account. Invited members can access every project in a shared library.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                HStack(spacing:10) {
                    Button("Connect Another Mac…") { browsing=true }
                    Button("Join Shared Library…") { join=true }
                    if cloud.connection?.scope=="private" { Button("Invite Someone…") { invite=true }.disabled(cloud.connection?.enabled != true) }
                }.disabled(!cloud.available || cloud.busy || store.storageLocked)
                if cloud.hasWaitingInvitation { Button("Accept waiting invitation…") { cloud.acceptWaiting() }.disabled(cloud.busy || store.storageLocked) }
                if cloud.shared {
                    HStack(spacing:10) {
                        Text(cloud.editing ? "Editing reserved on this Mac":"Shared library is available to browse")
                        Spacer()
                        if cloud.editing { Button("Finish editing") { cloud.releaseEditing() } }
                        else { Button("Reserve editing") { cloud.reserveEditing() } }
                    }.disabled(cloud.busy || cloud.connection?.enabled != true)
                    Text("An editing reservation is acquired automatically when you save.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                }
                ForEach(cloud.members) { member in
                    HStack {
                        VStack(alignment:.leading,spacing:3) { Text(member.name);Text(member.permission+" · "+member.status).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
                        Spacer()
                        if cloud.connection?.scope=="private",!member.name.hasSuffix("(owner)") { Button("Remove…") { removing=member }.disabled(cloud.busy) }
                    }
                }
            }
            if !cloud.summary.records("conflicts").isEmpty || cloud.summary.int("waiting")>0 || !cloud.summary.records("failures").isEmpty || cloud.error != nil {
                SettingsSection(title:"Needs attention") {
                    ForEach(cloud.summary.records("conflicts")) { item in
                        HStack { VStack(alignment:.leading,spacing:3) { Text(conflictTitle(item));Text(item.string("reason")).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) };Spacer();Button("Compare…") { conflict=item } }
                    }
                    if cloud.summary.int("waiting")>0 { Text("\(cloud.summary.int("waiting").formatted()) changes waiting for earlier history").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
                    ForEach(cloud.summary.records("failures")) { item in Text(item.string("error")).foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled) }
                    if let error=cloud.error { Text(error).foregroundStyle(EighthClimeTheme.danger).textSelection(.enabled) }
                }
            }
        }
        .confirmationDialog("Connect this library to iCloud?",isPresented:$confirmConnect,titleVisibility:.visible) { Button("Connect and sync") { cloud.connect() };Button("Cancel",role:.cancel) {} } message: { Text("This uploads this library’s research records, transcripts, codebooks, coding results, and saved history to your private Syntax library in iCloud. Local copies remain available.") }
        .sheet(isPresented:$invite) {
            EighthClimeSheet("Invite to Shared Library",subtitle:store.libraryName) {
                VStack(alignment:.leading,spacing:16) {
                    EighthClimeLabeledField("Apple Account email",text:$email)
                    Toggle("Read-only access",isOn:$readOnly).toggleStyle(.checkbox)
                    Text("The invitation gives access to the entire library, including every project and its saved history.").foregroundStyle(EighthClimeTheme.secondary)
                    if let url=cloud.invitationURL { Text(url.absoluteString).textSelection(.enabled);Button("Copy invitation link") { NSPasteboard.general.clearContents();NSPasteboard.general.setString(url.absoluteString,forType:.string) } }
                    if let error=cloud.error { Text(error).foregroundStyle(EighthClimeTheme.danger) }
                    if cloud.busy { ProgressView().controlSize(.small) }
                }.padding(24)
            } footer: { Spacer();Button("Done") { invite=false };Button("Create invitation") { cloud.invite(email:email,readOnly:readOnly) }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(cloud.busy || email.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty) }.frame(width:560,height:440).modifier(EighthClimeInterface())
        }
        .sheet(isPresented:$join) { JoinLibraryView(cloud:cloud).environmentObject(store) }
        .sheet(isPresented:$browsing) { CloudLibraryBrowser(cloud:cloud).environmentObject(store) }
        .sheet(item:$conflict) { item in SyncConflictView(conflict:item,cloud:cloud).modifier(EighthClimeInterface()) }
        .alert("Remove library access?",isPresented:Binding(get:{removing != nil},set:{if !$0 { removing=nil }})) { Button("Cancel",role:.cancel) { removing=nil };Button("Remove access",role:.destructive) { if let removing { cloud.removeMember(removing.id) };removing=nil } } message: { Text("This stops future access through iCloud. It does not erase copies previously downloaded by the member.") }
    }
    private func policy(_ title:String,rows:[String])->some View {
        VStack(alignment:.leading,spacing:8) {
            Text(title).font(EighthClimeType.label(13))
            ForEach(rows,id:\.self) { Text($0).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
        }.frame(maxWidth:.infinity,alignment:.leading)
    }
    private func conflictTitle(_ value: Record) -> String {
        let current=value.object("current")
        return [current.string("display_name"),current.string("name"),current.string("title")].first(where:{!$0.isEmpty}) ?? value.string("table").replacingOccurrences(of:"_",with:" ").capitalized
    }
}

private struct SyncConflictView: View {
    let conflict: Record
    @ObservedObject var cloud: LibraryCloudController
    @Environment(\.dismiss) private var dismiss
    @State private var selected=""
    var body: some View {
        EighthClimeSheet("Review Library Changes",subtitle:conflict.string("table").replacingOccurrences(of:"_",with:" ").capitalized) {
            ScrollView {
                VStack(alignment:.leading,spacing:18) {
                    Text("Choose the record to use. Every alternative remains in the library’s sync history.").foregroundStyle(EighthClimeTheme.secondary)
                    ForEach(conflict.records("alternatives")) { alternative in
                        VStack(alignment:.leading,spacing:10) {
                            HStack { Button { selected=alternative.id } label: { Label(alternative.string("device"),systemImage:selected==alternative.id ? "largecircle.fill.circle":"circle") }.buttonStyle(.plain);Spacer() }
                            if let value=alternative.values["value"] as? [String:Any] {
                                ForEach(value.keys.sorted(),id:\.self) { key in
                                    if !key.hasSuffix("_id"),key != "id" { VStack(alignment:.leading,spacing:3) { Text(key.replacingOccurrences(of:"_",with:" ").capitalized).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary);Text(value[key] is NSNull ? "—":String(describing:value[key]!)).textSelection(.enabled) } }
                                }
                            } else { Text("Record removed") }
                        }.padding(16).frame(maxWidth:.infinity,alignment:.leading).background(EighthClimeTheme.quiet)
                    }
                    if let error=cloud.error { Text(error).foregroundStyle(EighthClimeTheme.danger) }
                }.padding(24)
            }
        } footer: { Spacer();Button("Cancel") { dismiss() };Button("Use selected record") { cloud.resolve(conflict.id,version:selected);dismiss() }.disabled(selected.isEmpty || cloud.busy) }.frame(width:760,height:620)
    }
}
