import SwiftUI
import EighthClimeDesign

struct ProjectResearchFields:View {
    @EnvironmentObject var store:AppStore
    let projectID:String
    private var fields:[Record] { store.snapshot.records("research_fields").filter{$0.string("project_id")==projectID} }
    var body:some View {
        VStack(alignment:.leading,spacing:18) {
            HStack {
                Text("Optional research fields").font(EighthClimeType.heading(18));Spacer()
                Button("New research field…") { store.sheet=AppSheet(kind:.researchField(projectID,nil)) }
            }
            Text("Define fields for this project’s people, organizations, or relationships. Values are entered in their record editors and included in exports.").foregroundStyle(.secondary)
            if fields.isEmpty { Text("No research fields yet.").foregroundStyle(.secondary) }
            ScrollView { VStack(alignment:.leading,spacing:18) {
                ForEach(fields) { field in
                    HStack(alignment:.top) {
                        VStack(alignment:.leading,spacing:6) {
                            Text(field.string("label")).font(EighthClimeType.label())
                            Text((researchLocations.first{$0.0==field.string("target_kind")}?.1 ?? "Record")+" · "+field.string("data_type").replacingOccurrences(of:"_",with:" ")).foregroundStyle(.secondary)
                            Text("Export name: "+field.string("field_key")).font(.system(size:12,design:.monospaced))
                        }
                        Spacer();Button("Edit…") { store.sheet=AppSheet(kind:.researchField(projectID,field)) }
                    };EighthClimeRule()
                }
            } }
        }.padding(24)
    }
}

struct ResearchFieldEditor:View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) private var dismiss
    let projectID:String
    var record:Record?
    @State private var label=""
    @State private var key=""
    @State private var kind="people"
    @State private var type="text"
    @State private var options=""
    @State private var error:String?
    @State private var saving=false
    private let types=[("text","Text"),("number","Number"),("date","Date"),("choice","Single choice"),("multiple_choice","Multiple choice")]
    var body:some View {
        EighthClimeSheet(record==nil ? "New research field":"Edit research field",subtitle:store.projects.first{$0.id==projectID}?.title ?? "Project") {
            ScrollView { VStack(alignment:.leading,spacing:18) {
                Field(title:"Field label",text:$label)
                Field(title:"Stable export name",text:$key).disabled(record != nil)
                Text("Start with a letter; use letters, numbers, and underscores. This name identifies the field in exports.").foregroundStyle(.secondary)
                Picker("Field belongs to",selection:$kind) { ForEach(researchLocations,id:\.0) { Text($0.1).tag($0.0) } }.disabled(record != nil)
                Picker("Field type",selection:$type) { ForEach(types,id:\.0) { Text($0.1).tag($0.0) } }.disabled(record != nil)
                if type=="choice" || type=="multiple_choice" {
                    Text("Choices (one per line)").font(EighthClimeType.label(12))
                    TextEditor(text:$options).frame(height:150).border(EighthClimeTheme.line).accessibilityLabel("Choices, one per line")
                }
                if record != nil { Text("The location, export name, and type stay fixed. You can update the label and add choices; choices already in use are preserved.").foregroundStyle(.secondary) }
            }.padding(24) }
        } footer: {
            if let error { Label(error,systemImage:"exclamationmark.circle").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.danger).frame(maxWidth:360,alignment:.leading) }
            Spacer();Button("Cancel") { dismiss() }.disabled(saving)
            Button(saving ? "Saving…":"Save field") { save() }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(saving || label.isEmpty || key.isEmpty)
        }.frame(width:670,height:650).onAppear {
            if let record { label=record.string("label");key=record.string("field_key");kind=record.string("target_kind");type=record.string("data_type");options=((try? JSONSerialization.jsonObject(with:Data(record.string("options_json").utf8))) as? [String] ?? []).joined(separator:"\n") }
        }
    }
    private func save() {
        var request:[String:Any]=["project_id":projectID,"label":label,"field_key":key,"target_kind":kind,"data_type":type,"options":options.components(separatedBy:.newlines).map{$0.trimmingCharacters(in:.whitespaces)}.filter{!$0.isEmpty}]
        if let record { request["id"]=record.id }
        saving=true;error=nil
        Task { defer { saving=false };do { _=try await store.call("save_research_field",request);await store.refresh();dismiss() } catch { self.error=error.localizedDescription } }
    }
}
