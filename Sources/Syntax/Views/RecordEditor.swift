import SwiftUI
import EighthClimeDesign
struct RecordEditor:View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) var dismiss
    enum Kind:String { case project="projects", session="sessions" }
    let kind:Kind
    let record:Record?
    @State private var name="";@State private var code="";@State private var reference="";@State private var notes=""
    @State private var start=""
    @State private var sessionType=""
    @State private var sessionNumber=""
    @State private var localError:String?;@State private var saving=false
    private var title:String { kind == .project ? "Project" : "Session" }
    var body:some View {
        EighthClimeSheet(title,subtitle:record?.id.isEmpty==false ? "Edit details":"Create a persistent research record") {
            ScrollView { VStack(alignment:.leading,spacing:16) {
                Field(title:"Name",text:$name)
                Field(title:"Reference code (automatic if blank)",text:$code)
                Field(title:"External reference (optional)",text:$reference)
                if kind == .session {
                    SelectRecord(label:"Session type",rows:store.snapshot.records("session_types"),selection:$sessionType,empty:"Unknown session type")
                    Field(title:"Session date (YYYY-MM-DD, optional)",text:$start)
                    Field(title:"Session number (optional)",text:$sessionNumber)
                }
                Text("Notes (optional)").font(EighthClimeType.label(12));TextEditor(text:$notes).frame(height:100).border(EighthClimeTheme.line)
                if let localError { Text(localError).foregroundStyle(EighthClimeTheme.danger) }
            }.padding(24) }
        } footer:{Spacer();Button("Cancel") { dismiss() };Button(saving ? "Saving…":"Save") { save() }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(saving)}
        .frame(width:620,height:580).onAppear { fill() }
    }
    private func fill() {
        guard let record else { return }
        name=record.id.isEmpty ? "" : record.title
        code=record.string(kind == .project ? "project_code" : "session_code")
        reference=record.string("external_reference")
        notes=record.string("notes")
        start=record.string("occurred_on")
        sessionType=record.string("session_type_id")
        sessionNumber=record.string("session_number")
    }
    private func save() {
        saving=true
        Task {
            defer { saving=false }
            do {
                var fields:[String:Any]=["external_reference":reference,"notes":notes]
                if let id=record?.id,!id.isEmpty { fields["id"]=id }
                switch kind {
                case .project:
                    fields["name"]=name
                    fields["project_code"]=code
                    fields["description"]=notes
                case .session:
                    fields["session_number"]=sessionNumber
                    fields["title"]=name
                    fields["session_code"]=code
                    fields["session_type_id"]=sessionType.isEmpty ? NSNull():sessionType as Any
                    fields["occurred_on"]=start.isEmpty ? NSNull():start as Any
                }
                try await store.saveRecord(kind.rawValue,fields)
                dismiss()
            } catch { localError=error.localizedDescription }
        }
    }
}
