import Foundation

@main struct ResearchDirectoryTests {
    static func main() {
        let snapshot = Record([
            "projects": [["id":"p1","name":"Longitudinal study"],["id":"p2","name":"Pilot project"]],
            "people": [["id":"a","display_name":"Avery","role":"participant","external_reference":"REF-101"],["id":"b","display_name":"Blair","role":"guide"],["id":"c","display_name":"Casey","role":"participant"],["id":"d","display_name":"Devon"]],
            "organizations": [["id":"o1","name":"Institute","organization_type":"Nonprofit","industry":"Research","location":"Boston","organization_code":"ORG-1"],["id":"o2","name":"Harbor","organization_type":"Company","industry":"Consulting","location":"Chicago"]],
            "project_people": [["person_id":"a","project_id":"p1","role":"participant","cohort":"Autumn","project_person_code":"L-01"],["person_id":"a","project_id":"p2","role":"Guide"],["person_id":"b","project_id":"p1","role":"guide"],["person_id":"b","project_id":"p2","role":"researcher"]],
            "session_people": [["person_id":"c","session_id":"s1","role":"participant"],["person_id":"a","session_id":"s1","role":"participant"]],
            "project_sessions": [["project_id":"p1","session_id":"s1"]],
            "affiliations": [["person_id":"a","organization_id":"o1","organization_name":"Institute","role":"employee","job_title":"Director","department":"Learning"],["person_id":"a","organization_id":"o1","organization_name":"Institute","role":"advisor"],["person_id":"b","organization_id":"o2","organization_name":"Harbor"]],
            "project_organizations": [["project_id":"p1","organization_id":"o1","role":"sponsor"],["project_id":"p2","organization_id":"o1","role":"research partner"]]
        ])
        let all = ResearchDirectory(snapshot:snapshot)
        let a = all.people.first { $0.id == "a" }!
        precondition(a.string("directory_role_text") == "Participant")
        precondition(a.string("directory_organizations") == "Institute")
        precondition(!a.string("directory_role_text").contains("Employee"))
        print("Passed direct role and affiliation deduplication")
        let scoped = ResearchDirectory(snapshot:snapshot,projectID:"p1")
        precondition(scoped.people.first { $0.id == "a" }!.string("directory_role_text") == "Participant")
        precondition(ResearchDirectory.filtered(scoped.people,project:"p1",role:"guide").map(\.id) == ["b"])
        precondition(scoped.roles == ["participant","guide"])
        print("Passed stable role across projects and combined role filters")
        precondition(ResearchDirectory.filtered(scoped.people,project:"p1",role:"participant").map(\.id) == ["a","c"])
        precondition(ResearchDirectory.filtered(ResearchDirectory(snapshot:snapshot,projectID:"p2").people,project:"p2").map(\.id) == ["a","b"])
        print("Passed session-only participants and project boundaries")
        precondition(ResearchDirectory.filtered(all.people,role:ResearchDirectory.unspecified).map(\.id) == ["d"])
        precondition(ResearchDirectory.filtered(all.people,organization:"o1").map(\.id) == ["a"])
        precondition(ResearchDirectory.filtered(all.people,query:"Institute director").map(\.id) == ["a"])
        precondition(ResearchDirectory.filtered(all.people,query:"ref-101").map(\.id) == ["a"])
        precondition(ResearchDirectory.filtered(all.people,query:"autumn L-01").map(\.id) == ["a"])
        print("Passed unassigned role, organization and search filters")
        precondition(ResearchDirectory.filtered(all.organizations,query:"research Boston",project:"p1",type:"nonprofit").map(\.id) == ["o1"])
        precondition(ResearchDirectory.filtered(all.organizations,query:"missing").isEmpty)
        precondition(scoped.organizations.first { $0.id == "o1" }!.string("directory_project_roles") == "Sponsor")
        print("Passed organization type, sector/location, project roles and empty search")
        precondition(snapshot.records("people")[0].values["directory_role_text"] == nil)
        precondition(ResearchDirectory.filtered(all.people).map(\.id) == ["a","b","c","d"])
        precondition(PersonRole.choices(snapshot.records("people"),role:"participant").map(\.id) == ["a","c"])
        precondition(PersonRole.choices(snapshot.records("people"),role:"guide").map(\.id) == ["b"])
        precondition(PersonRole.choices(snapshot.records("people"),role:"guide",selected:"a").map(\.id) == ["a","b"])
        precondition(ResearchDirectory(snapshot:snapshot,projectID:"p2").people.first{$0.id=="a"}!.string("directory_role_text") == "Participant")
        print("Passed fixed selector roles, historical selections and stable record order")
    }
}
