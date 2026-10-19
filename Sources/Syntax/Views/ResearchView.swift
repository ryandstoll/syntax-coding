import SwiftUI
import EighthClimeDesign

struct ResearchView: View {
    @EnvironmentObject var store: AppStore
    @State private var tab = "People"
    @State private var query = ""
    @State private var project = ""
    @State private var role = ""
    @State private var organization = ""
    @State private var organizationType = ""
    private var isPerson: Bool { tab == "People" }
    private var hasFilters: Bool { !query.isEmpty || !project.isEmpty || (isPerson ? !role.isEmpty || !organization.isEmpty : !organizationType.isEmpty) }
    var body: some View {
        let directory = ResearchDirectory(snapshot: store.snapshot, projectID: project)
        let data = isPerson ? directory.people : directory.organizations
        let visible = ResearchDirectory.filtered(data, query: query, project: project, role: isPerson ? role : "", organization: isPerson ? organization : "", type: isPerson ? "" : organizationType)
        VStack(spacing: 0) {
            ScreenActions {
                DesktopSearchField(title: isPerson ? "Search people" : "Search organizations", query: $query).frame(width: 220)
                Button("Export records…") { store.exportResearch() }
                Button(isPerson ? "New person…" : "New organization…") {
                    store.sheet = AppSheet(kind: .record(isPerson ? "people" : "organizations", nil))
                }.buttonStyle(EighthClimeButtonStyle(.primary))
            }
            DesktopControlBand {
                EighthClimeSegmentedControl("Research records", values: ["People", "Organizations"], selection: $tab).frame(width: 280)
                Spacer()
                Text("\(visible.count) of \(data.count) \(isPerson ? "people" : "organizations")").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
            }
            DesktopControlBand {
                HStack(spacing: 10) {
                    Picker("Project", selection: $project) {
                        Text("All projects").tag("")
                        ForEach(store.projects) { Text($0.title).tag($0.id) }
                    }.labelsHidden().accessibilityLabel("Project").fixedSize()
                    if isPerson {
                        Picker("Role", selection: $role) {
                            Text("All roles").tag("")
                            ForEach(directory.roles, id: \.self) { Text($0.capitalized).tag($0) }
                            Text("Needs role").tag(ResearchDirectory.unspecified)
                        }.labelsHidden().accessibilityLabel("Role").fixedSize()
                        Picker("Organization affiliation", selection: $organization) {
                            Text("All organizations").tag("")
                            ForEach(store.snapshot.records("organizations")) { Text($0.title).tag($0.id) }
                        }.labelsHidden().accessibilityLabel("Organization affiliation").fixedSize()
                    } else {
                        Picker("Organization type", selection: $organizationType) {
                            Text("All types").tag("")
                            ForEach(directory.types, id: \.self) { Text($0.capitalized).tag($0) }
                            Text("Not specified").tag(ResearchDirectory.unspecified)
                        }.labelsHidden().accessibilityLabel("Organization type").fixedSize()
                    }
                    if hasFilters { Button("Clear filters") { clearFilters() } }
                }
                Spacer(minLength: 0)
            }
            if data.isEmpty {
                EmptyPage(title: isPerson ? "No people yet" : "No organizations yet", message: "Create records with project relationships, organization affiliations, and optional research information.", icon: "person.2")
            } else if visible.isEmpty {
                EmptyPage(title: isPerson ? "No matching people" : "No matching organizations", message: "Try another search or clear the filters.", action: "Clear filters", perform: { clearFilters() }, icon: "magnifyingglass")
            } else {
                HSplitView {
                    DesktopTable(rows: visible, selection: $store.researchSelection, columns: columns, rowHeight: 54)
                        .id(tab).frame(minWidth: 560)
                    VStack(spacing: 0) {
                        if let record = data.first(where: { $0.id == store.researchSelection }) {
                            ResearchRecordDetail(record: record, isPerson: isPerson).id(record.id)
                        } else {
                            EmptyPage(title: isPerson ? "Select a person" : "Select an organization", message: "View details and edit their relationships and research information.")
                        }
                    }.frame(minWidth: 350, idealWidth: 430, maxWidth: 550)
                }
            }
        }
        .onChange(of: tab) { _, _ in store.researchSelection = nil; query = "" }
        .onChange(of: visible.map(\.id)) { _, ids in
            if let selected = store.researchSelection, !ids.contains(selected) { store.researchSelection = nil }
        }
    }
    private var columns: [DesktopTableColumn] {
        let name = DesktopTableColumn(id: "name", title: "Name", width: 215, minimum: 160, value: { $0.title }, detail: { $0.string("directory_reference") })
        if isPerson {
            return [name,
                DesktopTableColumn(id: "roles", title: "Role", width: 150, minimum: 130, lines: 2, value: { $0.string("directory_role_lines") }),
                DesktopTableColumn(id: "organizations", title: "Organizations", width: 210, minimum: 155, lines: 2, value: { $0.string("directory_organizations").isEmpty ? "—" : $0.string("directory_organizations") }),
                DesktopTableColumn(id: "projects", title: "Projects", width: 190, minimum: 145, lines: 2, value: { $0.string("directory_projects").isEmpty ? "—" : $0.string("directory_projects") })]
        }
        return [name,
            DesktopTableColumn(id: "type", title: "Type", width: 155, minimum: 120, lines: 2, value: { $0.string("organization_type").isEmpty ? "—" : $0.string("organization_type") }),
            DesktopTableColumn(id: "sector", title: "Sector / location", width: 210, minimum: 160, value: { $0.string("industry").isEmpty ? "—" : $0.string("industry") }, detail: { $0.string("location") }),
            DesktopTableColumn(id: "projects", title: "Projects", width: 190, minimum: 145, lines: 2, value: { $0.string("directory_projects").isEmpty ? "—" : $0.string("directory_projects") }, detail: { $0.string("directory_project_roles") })]
    }
    private func clearFilters() { query = ""; project = ""; role = ""; organization = ""; organizationType = "" }
}

struct ResearchRecordDetail:View {
    @EnvironmentObject var store:AppStore
    let record:Record
    let isPerson:Bool
    @State private var savingRole=false
    @State private var roleError:String?
    private var kind:String { isPerson ? "people":"organizations" }
    private var memberships:[Record] { store.snapshot.records(isPerson ? "project_people":"project_organizations").filter{$0.string(isPerson ? "person_id":"organization_id")==record.id} }
    private var affiliations:[Record] { store.snapshot.records("affiliations").filter{$0.string(isPerson ? "person_id":"organization_id")==record.id} }
    private var slots:[ResearchSlot] {
        let definitions=store.snapshot.records("research_fields")
        var slots=researchSlots(definitions,kind:kind,recordID:record.id,projects:Set(memberships.map{$0.string("project_id")}),context:isPerson ? "Person":"Organization")
        for row in memberships { slots+=researchSlots(definitions,kind:isPerson ? "project_people":"project_organizations",recordID:row.id,projects:[row.string("project_id")],context:"Project relationship") }
        for row in affiliations {
            let projects=Set(store.snapshot.records("project_people").filter{$0.string("person_id")==row.string("person_id")}.map{$0.string("project_id")})
            slots+=researchSlots(definitions,kind:"affiliations",recordID:row.id,projects:projects,context:"Affiliation · "+row.string("organization_name"))
        }
        return slots
    }
    var body:some View {
        ScrollView { VStack(alignment:.leading,spacing:24) {
            Text(record.title).font(EighthClimeType.heading(22))
            if isPerson {
                PersonRoleField(role:Binding(get:{record.string("role")},set:{value in
                    guard value != record.string("role") else { return }
                    savingRole=true;roleError=nil
                    Task {
                        defer { savingRole=false }
                        do { _=try await store.call("set_person_role",["id":record.id,"role":value]);await store.refresh() }
                        catch { roleError=error.localizedDescription }
                    }
                })).disabled(savingRole)
                if record.string("role").isEmpty { Text("Choose this person’s role. Existing session roles stay unchanged.").font(EighthClimeType.caption).foregroundStyle(.secondary) }
                if let roleError { Text(roleError).foregroundStyle(EighthClimeTheme.danger) }
            }
            Button(isPerson ? "Edit person…":"Edit organization…") { store.sheet=AppSheet(kind:.record(kind,record)) }
            ResearchSection(title:"Details") {
                detail("Reference code",record.string("organization_code"))
                detail("External reference",record.string("external_reference"))
                detail("Organization type",record.string("organization_type"))
                detail("Industry or sector",record.string("industry"))
                detail("Location",record.string("location"))
                detail("Notes",record.string("notes"))
                Text("Syntax ID: "+record.id).font(.system(size:10,design:.monospaced)).foregroundStyle(.secondary).textSelection(.enabled)
            }
            ResearchSection(title:"Projects") {
                if memberships.isEmpty { Text("No project relationships yet.").foregroundStyle(.secondary) }
                ForEach(memberships) { row in
                    VStack(alignment:.leading,spacing:6) {
                        Text(store.projects.first{$0.id==row.string("project_id")}?.title ?? "Project").font(EighthClimeType.label())
                        if !isPerson { Text(row.string("role")) }
                        detail("Project code",row.string("project_person_code"));detail("Cohort",row.string("cohort"))
                        dates(row,isPerson ? "enrolled_on":"starts_on",isPerson ? "withdrawn_on":"ends_on")
                        detail("Notes",row.string("notes"))
                        Button("Edit relationship…") { store.sheet=AppSheet(kind:.record(isPerson ? "project_people":"project_organizations",row)) }
                    }.padding(.bottom,10)
                }
                Button("Add project relationship…") { store.sheet=AppSheet(kind:.record(isPerson ? "project_people":"project_organizations",Record([isPerson ? "person_id":"organization_id":record.id]))) }
            }
            ResearchSection(title:isPerson ? "Organization affiliations":"Affiliated people") {
                if affiliations.isEmpty { Text("No affiliations yet.").foregroundStyle(.secondary) }
                ForEach(affiliations) { row in
                    VStack(alignment:.leading,spacing:6) {
                        Text(row.string(isPerson ? "organization_name":"display_name")).font(EighthClimeType.label())
                        Text(row.string("role"))
                        detail("Job title",row.string("job_title"));detail("Department",row.string("department"))
                        dates(row,"starts_on","ends_on");detail("Notes",row.string("notes"))
                        Button("Edit affiliation…") { store.sheet=AppSheet(kind:.record("affiliations",row)) }
                    }.padding(.bottom,10)
                }
                Button(isPerson ? "Add organization affiliation…":"Add affiliated person…") { store.sheet=AppSheet(kind:.record("affiliations",Record([isPerson ? "person_id":"organization_id":record.id]))) }
            }
            if isPerson { sessions }
            ResearchSection(title:"Research information") {
                ResearchValueDetails(slots:slots)
                Text("Edit the record or its relationship to change these values. Field definitions are managed in the project’s Research fields tab.").font(EighthClimeType.caption).foregroundStyle(.secondary)
            }
        }.padding(24).frame(maxWidth:.infinity,alignment:.leading) }.background(EighthClimeTheme.panel)
    }
    @ViewBuilder private func detail(_ title:String,_ value:String)->some View {
        if !value.isEmpty { VStack(alignment:.leading,spacing:3) { Text(title).font(EighthClimeType.caption).foregroundStyle(.secondary);Text(value).textSelection(.enabled) } }
    }
    @ViewBuilder private func dates(_ row:Record,_ start:String,_ end:String)->some View {
        if !row.string(start).isEmpty || !row.string(end).isEmpty { Text((row.string(start).isEmpty ? "Start unknown":row.string(start))+" – "+(row.string(end).isEmpty ? "Ongoing":row.string(end))).foregroundStyle(.secondary) }
    }
    private var sessions:some View {
        ResearchSection(title:"Sessions") {
            let links=store.snapshot.records("session_people").filter{$0.string("person_id")==record.id}
            if links.isEmpty { Text("No linked sessions yet.").foregroundStyle(.secondary) }
            ForEach(links.indices,id:\.self) { i in
                let link=links[i]
                if let session=store.snapshot.records("sessions").first(where:{$0.id==link.string("session_id")}) {
                    VStack(alignment:.leading,spacing:4) {
                        Button(session.title) { store.sheet=AppSheet(kind:.record("sessions",session)) }.buttonStyle(.plain)
                        Text([session.string("occurred_on"),link.string("role"),link.int("participant_session_number")>0 ? "Session \(link.int("participant_session_number"))":""].filter{!$0.isEmpty}.joined(separator:" · ")).foregroundStyle(.secondary)
                    }
                }
            }
        }
    }
}

struct ResearchValueDetails:View {
    @EnvironmentObject var store:AppStore
    let slots:[ResearchSlot]
    private var supplied:[(ResearchSlot,Record)] {
        slots.compactMap { slot in
            guard let row=store.snapshot.records("research_values").first(where:{$0.string("field_id")==slot.definition.id && $0.string("record_id")==slot.recordID}) else { return nil }
            return (slot,row)
        }
    }
    var body:some View {
        if supplied.isEmpty { Text("No research information supplied.").foregroundStyle(.secondary) }
        ForEach(supplied.indices,id:\.self) { index in
            let (slot,row)=supplied[index]
            VStack(alignment:.leading,spacing:5) {
                Text(slot.definition.string("label")).font(EighthClimeType.label(13))
                Text(slot.context+" · "+(store.projects.first{$0.id==slot.definition.string("project_id")}?.title ?? "Project")).font(EighthClimeType.caption).foregroundStyle(.secondary)
                Text(display(row.string("value_json"))).textSelection(.enabled)
            }.padding(.bottom,8)
        }
    }
    private func display(_ json:String)->String {
        guard let value=try? JSONSerialization.jsonObject(with:Data(json.utf8),options:.fragmentsAllowed) else { return json }
        if let choices=value as? [String] { return choices.joined(separator:", ") }
        if let value=value as? String { return value }
        return String(describing:value)
    }
}
