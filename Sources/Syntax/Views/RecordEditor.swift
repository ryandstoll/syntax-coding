import SwiftUI
import EighthClimeDesign
struct RecordEditor:View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) var dismiss
    let kind:String;var record:Record?
    @State private var name="";@State private var code="";@State private var reference="";@State private var notes=""
    @State private var person="";@State private var organization="";@State private var project="";@State private var role="participant"
    @State private var cohort="";@State private var start="";@State private var end="";@State private var job="";@State private var department="";@State private var sessionType=""
    @State private var sessionNumber=""
    @State private var localError:String?;@State private var saving=false
    var title:String { ["projects":"Project","people":"Person","organizations":"Organization","sessions":"Session","affiliations":"Affiliation","project_people":"Project membership","project_organizations":"Project organization"][kind] ?? "Record" }
    var body:some View {
        EighthClimeSheet(title,subtitle:record?.id.isEmpty==false ? "Edit details":"Create a persistent research record") {
            ScrollView { VStack(alignment:.leading,spacing:16) {
                if ["project_people","project_organizations"].contains(kind) { SelectRecord(label:"Project",rows:store.projects,selection:$project,empty:"Choose project") }
                if ["project_people","affiliations"].contains(kind) { SelectRecord(label:"Person",rows:store.people,selection:$person,empty:"Choose person") }
                if ["affiliations","project_organizations"].contains(kind) { SelectRecord(label:"Organization",rows:store.snapshot.records("organizations"),selection:$organization,empty:"Choose organization") }
                if ["project_people","affiliations","project_organizations"].contains(kind) {
                    if kind != "project_people" { Field(title:"Role",text:$role) }
                    if kind=="project_people" { Field(title:"Project person code",text:$code);Field(title:"Cohort (optional)",text:$cohort) }
                    HStack { Field(title:"Starts on (YYYY-MM-DD, optional)",text:$start);Field(title:"Ends on (optional)",text:$end) }
                    if kind=="affiliations" { Field(title:"Job title (optional)",text:$job);Field(title:"Department (optional)",text:$department) }
                } else {
                    Field(title:kind=="people" ? "Display name or pseudonym":"Name",text:$name)
                    if kind=="people" { PersonRoleField(role:$role) }
                    if kind != "people" { Field(title:"Reference code (automatic if blank)",text:$code) }
                    Field(title:"External reference (optional)",text:$reference)
                    if kind=="sessions" { SelectRecord(label:"Session type",rows:store.snapshot.records("session_types"),selection:$sessionType,empty:"Unknown session type");Field(title:"Session date (YYYY-MM-DD, optional)",text:$start);Field(title:"Session number (optional)",text:$sessionNumber) }
                }
                Text("Notes (optional)").font(EighthClimeType.label(12));TextEditor(text:$notes).frame(height:100).border(EighthClimeTheme.line)
                if let localError { Text(localError).foregroundStyle(EighthClimeTheme.danger) }
            }.padding(24) }
        } footer:{Spacer();Button("Cancel") { dismiss() };Button(saving ? "Saving…":"Save") { save() }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(saving)}
        .frame(width:620,height:580).onAppear { fill() }
    }
    func fill() {
        guard let r=record else { return };name=r.title;code=r.string(kind=="projects" ? "project_code":kind=="sessions" ? "session_code":"organization_code");reference=r.string("external_reference");notes=r.string("notes");project=r.string("project_id");person=r.string("person_id");organization=r.string("organization_id");role=r.string("role").isEmpty ? kind=="project_organizations" ? "research partner":kind=="affiliations" ? "employee":"participant":r.string("role");start=r.string(kind=="sessions" ? "occurred_on":"starts_on");end=r.string("ends_on");cohort=r.string("cohort");job=r.string("job_title");department=r.string("department");sessionType=r.string("session_type_id");sessionNumber=r.string("session_number")
        if record?.id.isEmpty==true { name="" }
    }
    func save() {
        saving=true
        Task {
            defer { saving=false }
            do {
                var fields:[String:Any]=["external_reference":reference,"notes":notes]
                if let id=record?.id,!id.isEmpty { fields["id"]=id }
                if kind=="project_people" || kind=="project_organizations" {
                    let params:[String:Any]=["project_id":project,"person_id":person,"organization_id":organization,"role":role,"code":code,"cohort":cohort,"starts_on":start,"ends_on":end]
                    _=try await store.call(kind=="project_people" ? "link_project_person":"link_project_organization",params)
                } else {
                    switch kind {
                    case "people":fields["display_name"]=name;fields["role"]=role
                    case "projects":fields["name"]=name;fields["project_code"]=code;fields["description"]=notes
                    case "organizations":fields["name"]=name;fields["organization_code"]=code
                    case "sessions":fields["session_number"]=sessionNumber;fields["title"]=name;fields["session_code"]=code;fields["session_type_id"]=sessionType.isEmpty ? NSNull():sessionType as Any;fields["occurred_on"]=start.isEmpty ? NSNull():start as Any
                    default:fields=["person_id":person,"organization_id":organization,"role":role,"job_title":job,"department":department,"starts_on":start.isEmpty ? NSNull():start as Any,"ends_on":end.isEmpty ? NSNull():end as Any,"notes":notes]
                    }
                    try await store.saveRecord(kind,fields)
                }
                await store.refresh();dismiss()
            } catch { localError=error.localizedDescription }
        }
    }
}
