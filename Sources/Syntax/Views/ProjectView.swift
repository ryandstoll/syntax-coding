import SwiftUI
import EighthClimeDesign
struct ProjectView:View {
    @EnvironmentObject var store:AppStore
    let id:String
    @State private var tab="Transcripts"
    var project:Record { store.projects.first{$0.id==id} ?? Record() }
    var body:some View {
        VStack(spacing:0) {
            ScreenActions {
                Button("Export records…") { store.exportResearch(id) }
                Button("Edit project…") { store.sheet=AppSheet(kind:.record("projects",project)) }
                Button("Import…") { store.importFiles() }
                Button("New coding run…") { store.newRun() }.buttonStyle(EighthClimeButtonStyle(.primary))
            }
            DesktopControlBand { EighthClimeSegmentedControl("Project records",values:["Transcripts","People","Sessions","Organizations","Codebooks","Research fields"],selection:$tab);Spacer(minLength:0) }
            switch tab {
            case "Transcripts":TranscriptsView(project:id,showHeader:false)
            case "People":
                VStack(alignment:.leading,spacing:16) {
                    Button("Add person to project…") { store.sheet=AppSheet(kind:.record("project_people",Record(["project_id":id]))) }
                    ForEach(store.snapshot.records("project_people").filter{$0.string("project_id")==id}) { link in HStack { Text(store.people.first{$0.id==link.string("person_id")}?.title ?? "Person");Spacer();Text(link.string("project_person_code"));Text(PersonRole.title(store.people.first{$0.id==link.string("person_id")}?.string("role") ?? "")).foregroundStyle(.secondary);Button("Edit relationship…") { store.sheet=AppSheet(kind:.record("project_people",link)) } }.padding(.vertical,8) }
                    Spacer()
                }.padding(24)
            case "Research fields":ProjectResearchFields(projectID:id)
            case "Sessions":
                let sessionIDs=Set(store.snapshot.records("project_sessions").filter{$0.string("project_id")==id}.map{$0.string("session_id")})
                Table(store.snapshot.records("sessions").filter{sessionIDs.contains($0.id)}) {
                    TableColumn("Session") { row in Button(row.title) { store.sheet=AppSheet(kind:.record("sessions",row)) }.buttonStyle(.plain) }
                    TableColumn("Date") { Text($0.string("occurred_on")) }
                    TableColumn("Type") { row in Text(store.snapshot.records("session_types").first{$0.id==row.string("session_type_id")}?.title ?? "Unknown") }
                }.tableStyle(.inset(alternatesRowBackgrounds:false))
            case "Organizations":
                VStack(alignment:.leading,spacing:16) {
                    Button("Add organization…") { store.sheet=AppSheet(kind:.record("project_organizations",Record(["project_id":id]))) }
                    ForEach(store.snapshot.records("project_organizations").filter{$0.string("project_id")==id}) { row in HStack { Text(row.string("organization_name"));Spacer();Text(row.string("role")).foregroundStyle(.secondary);Button("Edit relationship…") { store.sheet=AppSheet(kind:.record("project_organizations",row)) } }.padding(.vertical,8) };Spacer()
                }.padding(24)
            default:
                ScrollView { VStack(alignment:.leading,spacing:18) {
                    Text("Codebook versions enabled for this project").font(EighthClimeType.heading(18))
                    ForEach(store.snapshot.records("prompts")) { prompt in
                        let enabled=store.snapshot.records("project_codebooks").contains{$0.string("project_id")==id && $0.string("codebook_version_id")==prompt.string("codebook_version_id")}
                        HStack { VStack(alignment:.leading) { Text(prompt.string("dimension_name"));Text(prompt.string("codebook_version")+" · "+prompt.string("prompt_version")).foregroundStyle(.secondary) };Spacer();if enabled { Text("Enabled").foregroundStyle(.secondary) } else { Button("Enable") { store.perform { _=try await store.call("permit_codebook",["project_id":id,"codebook_version_id":prompt.string("codebook_version_id")]);await store.refresh() } } } }
                    }
                }.padding(24) }
            }
        }
    }
}
