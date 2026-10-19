import Foundation

/// Read-only directory summaries. Roles belong to project/session relationships,
/// so a person may have several; a project filter scopes their displayed roles.
struct ResearchDirectory {
    static let unspecified = "__unspecified__"
    let people: [Record]
    let organizations: [Record]
    let roles: [String]
    let types: [String]

    init(snapshot: Record, projectID: String = "") {
        let projects = Dictionary(uniqueKeysWithValues: snapshot.records("projects").map { ($0.id, $0.title) })
        let memberships = Dictionary(grouping: snapshot.records("project_people"), by: { $0.string("person_id") })
        let organizationMemberships = Dictionary(grouping: snapshot.records("project_organizations"), by: { $0.string("organization_id") })
        let personAffiliations = Dictionary(grouping: snapshot.records("affiliations"), by: { $0.string("person_id") })
        let sessionPeople = Dictionary(grouping: snapshot.records("session_people"), by: { $0.string("person_id") })
        let sessionProjects = Dictionary(grouping: snapshot.records("project_sessions"), by: { $0.string("session_id") })
        func projectNames(_ ids: [String]) -> String { Self.join(ids.compactMap { projects[$0] }) }
        people = snapshot.records("people").map { person in
            let links = memberships[person.id] ?? []
            let sessions = sessionPeople[person.id] ?? []
            let affiliations = personAffiliations[person.id] ?? []
            let projectIDs = Set(links.map { $0.string("project_id") } + sessions.flatMap { (sessionProjects[$0.string("session_id")] ?? []).map { $0.string("project_id") } })
            let scopedLinks = links.filter { projectID.isEmpty || $0.string("project_id") == projectID }
            let scopedSessions = sessions.filter { projectID.isEmpty || (sessionProjects[$0.string("session_id")] ?? []).contains { $0.string("project_id") == projectID } }
            let roles = Self.unique((scopedLinks + scopedSessions).map { Self.normalized($0.string("role")) })
            var values = person.values
            values["directory_roles"] = roles
            values["directory_role_text"] = roles.isEmpty ? "Not specified" : roles.map { $0.capitalized }.joined(separator: ", ")
            values["directory_role_lines"] = roles.isEmpty ? "Not specified" : roles.map { $0.capitalized }.joined(separator: "\n")
            values["directory_project_ids"] = projectIDs.sorted()
            values["directory_projects"] = projectNames(projectIDs.sorted())
            values["directory_organization_ids"] = Set(affiliations.map { $0.string("organization_id") }).sorted()
            values["directory_organizations"] = Self.join(affiliations.map { $0.string("organization_name") })
            values["directory_reference"] = person.string("external_reference")
            values["directory_search"] = ([person.title, person.string("external_reference"), person.string("notes"), roles.joined(separator: " "), projectNames(projectIDs.sorted())] + affiliations.flatMap { [$0.string("organization_name"), $0.string("job_title"), $0.string("department")] } + links.flatMap { [$0.string("project_person_code"), $0.string("cohort")] }).joined(separator: " ")
            return Record(values)
        }
        organizations = snapshot.records("organizations").map { organization in
            let links = organizationMemberships[organization.id] ?? []
            let projectIDs = Set(links.map { $0.string("project_id") })
            var values = organization.values
            values["directory_project_ids"] = projectIDs.sorted()
            values["directory_projects"] = projectNames(projectIDs.sorted())
            values["directory_project_roles"] = Self.join(links.filter { projectID.isEmpty || $0.string("project_id") == projectID }.map { $0.string("role").capitalized })
            values["directory_type"] = Self.normalized(organization.string("organization_type"))
            values["directory_reference"] = Self.unique([organization.string("organization_code"), organization.string("external_reference")]).joined(separator: " · ")
            values["directory_search"] = ([organization.title, organization.string("organization_code"), organization.string("external_reference"), organization.string("organization_type"), organization.string("industry"), organization.string("location"), organization.string("notes"), projectNames(projectIDs.sorted())] + links.map { $0.string("role") }).joined(separator: " ")
            return Record(values)
        }
        roles = Self.unique(["participant", "guide"] + (snapshot.records("project_people") + snapshot.records("session_people")).map { Self.normalized($0.string("role")) })
        types = Self.unique(organizations.map { $0.string("directory_type") })
    }

    static func filtered(_ rows: [Record], query: String = "", project: String = "", role: String = "", organization: String = "", type: String = "") -> [Record] {
        let terms = query.split(whereSeparator: { $0.isWhitespace }).map(String.init)
        return rows.filter { row in
            let projects = row.values["directory_project_ids"] as? [String] ?? []
            let roles = row.values["directory_roles"] as? [String] ?? []
            let organizations = row.values["directory_organization_ids"] as? [String] ?? []
            return (project.isEmpty || projects.contains(project))
                && (role.isEmpty || (role == unspecified ? roles.isEmpty : roles.contains(role)))
                && (organization.isEmpty || organizations.contains(organization))
                && (type.isEmpty || (type == unspecified ? row.string("directory_type").isEmpty : row.string("directory_type") == type))
                && terms.allSatisfy { row.string("directory_search").localizedStandardContains($0) }
        }
    }
    private static func normalized(_ value: String) -> String { value.trimmingCharacters(in: .whitespacesAndNewlines).lowercased() }
    private static func unique(_ values: [String]) -> [String] { Array(Set(values.filter { !$0.isEmpty })).sorted { $0.localizedStandardCompare($1) == .orderedAscending } }
    private static func join(_ values: [String]) -> String { unique(values).joined(separator: ", ") }
}
