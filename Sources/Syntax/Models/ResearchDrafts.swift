import Foundation

struct AffiliationDraft: Identifiable {
    var id = UUID().uuidString
    var saved = false
    var personID = ""
    var organizationID = ""
    var role = "employee"
    var jobTitle = ""
    var department = ""
    var start = ""
    var end = ""
    var notes = ""
    init() {}
    init(_ row: Record) {
        id=row.id.isEmpty ? UUID().uuidString:row.id;saved = !row.id.isEmpty;personID=row.string("person_id");organizationID=row.string("organization_id")
        role=row.string("role").isEmpty ? "employee":row.string("role");jobTitle=row.string("job_title");department=row.string("department")
        start=row.string("starts_on");end=row.string("ends_on");notes=row.string("notes")
    }
    var payload: [String:Any] { ["id":id,"person_id":personID,"organization_id":organizationID,"role":role,"job_title":jobTitle,"department":department,"starts_on":start,"ends_on":end,"notes":notes] }
}

struct MembershipDraft: Identifiable {
    var id = UUID().uuidString
    var saved = false
    var projectID = ""
    var personID = ""
    var organizationID = ""
    var role = "participant"
    var code = ""
    var cohort = ""
    var start = ""
    var end = ""
    var notes = ""
    init(organization: Bool = false) { if organization { role="research partner" } }
    init(_ row: Record, organization: Bool) {
        id=row.id.isEmpty ? UUID().uuidString:row.id;saved = !row.id.isEmpty;projectID=row.string("project_id");personID=row.string("person_id");organizationID=row.string("organization_id")
        role=row.string("role").isEmpty ? (organization ? "research partner":"participant"):row.string("role");code=row.string("project_person_code");cohort=row.string("cohort");notes=row.string("notes")
        start=row.string(organization ? "starts_on":"enrolled_on");end=row.string(organization ? "ends_on":"withdrawn_on")
    }
    var payload: [String:Any] { ["id":id,"project_id":projectID,"person_id":personID,"organization_id":organizationID,"role":role,"code":code,"cohort":cohort,"starts_on":start,"ends_on":end,"notes":notes] }
}

struct RelatedResearchDraft: Identifiable {
    var id=UUID().uuidString
    var kind: String
    var name=""
    var reference=""
    var role="participant"
    var notes=""
    var organizationType=""
    var industry=""
    var location=""
    var fields:[String:Any] {
        if kind=="people" { return ["display_name":name,"role":role,"external_reference":reference,"notes":notes] }
        return ["name":name,"external_reference":reference,"notes":notes,"organization_type":organizationType,"industry":industry,"location":location]
    }
    var record:Record { Record(fields.merging(["id":id]) { _,new in new }) }
    var payload:[String:Any] { ["id":id,"kind":kind,"fields":fields] }
}

struct ResearchValueInput {
    var text=""
    var choices=Set<String>()
    static func load(_ rows:[Record]) -> [String:Self] {
        var values:[String:Self]=[:]
        for row in rows {
            guard let raw=try? JSONSerialization.jsonObject(with:Data(row.string("value_json").utf8),options:.fragmentsAllowed) else { continue }
            var value=Self()
            if let array=raw as? [String] { value.choices=Set(array) }
            else if let string=raw as? String { value.text=string }
            else if let number=raw as? NSNumber { value.text=number.stringValue }
            values[row.string("field_id")+"|"+row.string("record_id")]=value
        }
        return values
    }
}

struct ResearchSlot: Identifiable {
    let definition:Record
    let recordID:String
    let context:String
    var id:String { definition.id+"|"+recordID }
    var options:[String] {
        (try? JSONSerialization.jsonObject(with:Data(definition.string("options_json").utf8))) as? [String] ?? []
    }
    func payload(_ inputs:[String:ResearchValueInput]) throws -> [String:Any] {
        let input=inputs[id] ?? ResearchValueInput()
        let value:Any
        switch definition.string("data_type") {
        case "multiple_choice": value=options.filter{input.choices.contains($0)}
        case "number":
            if input.text.isEmpty { value=NSNull() }
            else if let number=Double(input.text),number.isFinite { value=number }
            else { throw NSError(domain:"Research",code:1,userInfo:[NSLocalizedDescriptionKey:"Enter a number for "+definition.string("label")+"."]) }
        default:value=input.text.isEmpty ? NSNull():input.text as Any
        }
        return ["field_id":definition.id,"record_id":recordID,"value":value]
    }
}

func researchSlots(_ definitions:[Record],kind:String,recordID:String,projects:Set<String>,context:String) -> [ResearchSlot] {
    definitions.filter{$0.string("target_kind")==kind && projects.contains($0.string("project_id"))}.map{ResearchSlot(definition:$0,recordID:recordID,context:context)}
}
let researchLocations=[("people","Person"),("organizations","Organization"),("project_people","Person’s project membership"),("affiliations","Organization affiliation"),("project_organizations","Organization’s project relationship")]
