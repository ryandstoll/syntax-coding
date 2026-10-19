import SwiftUI
import EighthClimeDesign

struct ResearchProfileEditor:View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) private var dismiss
    let kind:String
    var record:Record?
    @State private var ownerID=UUID().uuidString
    @State private var name=""
    @State private var reference=""
    @State private var role="participant"
    @State private var code=""
    @State private var notes=""
    @State private var organizationType=""
    @State private var industry=""
    @State private var location=""
    @State private var affiliations:[AffiliationDraft]=[]
    @State private var memberships:[MembershipDraft]=[]
    @State private var related:[RelatedResearchDraft]=[]
    @State private var inputs:[String:ResearchValueInput]=[:]
    @State private var creatingCounterpart=false
    @State private var counterpartAffiliationID=""
    @State private var localError:String?
    @State private var saving=false
    @State private var loaded=false
    private var isPerson:Bool { kind=="people" }
    private var noun:String { isPerson ? "person":"organization" }
    private var counterparts:[Record] {
        (isPerson ? store.snapshot.records("organizations"):store.people)+related.map(\.record)
    }
    private var slots:[ResearchSlot] {
        let definitions=store.snapshot.records("research_fields")
        var result=researchSlots(definitions,kind:kind,recordID:ownerID,projects:Set(memberships.map(\.projectID)),context:isPerson ? "Person":"Organization")
        for membership in memberships {
            result+=researchSlots(definitions,kind:isPerson ? "project_people":"project_organizations",recordID:membership.id,projects:[membership.projectID],context:"Project relationship")
        }
        for affiliation in affiliations {
            let person=isPerson ? ownerID:affiliation.personID
            var projects=Set(store.snapshot.records("project_people").filter{$0.string("person_id")==person}.map{$0.string("project_id")})
            if isPerson { projects.formUnion(memberships.map(\.projectID)) }
            let counterpart=counterparts.first{$0.id==(isPerson ? affiliation.organizationID:affiliation.personID)}?.title ?? "New affiliation"
            result+=researchSlots(definitions,kind:"affiliations",recordID:affiliation.id,projects:projects,context:"Affiliation · "+counterpart)
        }
        return result
    }
    var body:some View {
        EighthClimeSheet((record==nil ? "New ":"Edit ")+noun,subtitle:"Details, relationships, and research information. Everything saves together.") {
            ScrollView {
                VStack(alignment:.leading,spacing:24) {
                    ResearchSection(title:isPerson ? "Identity":"Organization details") {
                        Field(title:isPerson ? "Display name or pseudonym":"Organization name",text:$name)
                        if isPerson { PersonRoleField(role:$role) }
                        if !isPerson { Field(title:"Reference code (automatic if blank)",text:$code) }
                        Field(title:"External reference (optional)",text:$reference)
                        if !isPerson {
                            HStack { Field(title:"Organization type (optional)",text:$organizationType);Field(title:"Industry or sector (optional)",text:$industry) }
                            Field(title:"Location (optional)",text:$location)
                        }
                        ResearchNotes(text:$notes)
                    }
                    ResearchSection(title:isPerson ? "Organization affiliations":"Affiliated people") {
                        if affiliations.isEmpty { Text(isPerson ? "Add an organization now, or leave this for later.":"Link people and their roles in this organization.").foregroundStyle(.secondary) }
                        ForEach($affiliations) { $affiliation in
                            AffiliationFields(draft:$affiliation,ownerIsPerson:isPerson,counterparts:counterparts) {
                                counterpartAffiliationID=affiliation.id;creatingCounterpart=true
                            }
                            if !affiliation.saved { Button("Remove unsaved affiliation") { affiliations.removeAll{$0.id==affiliation.id} }.buttonStyle(.plain) }
                            EighthClimeRule()
                        }
                        Button(isPerson ? "Add organization affiliation":"Add affiliated person") { affiliations.append(AffiliationDraft()) }
                    }
                    ResearchSection(title:"Project relationships") {
                        if memberships.isEmpty { Text("Add the projects this \(noun) belongs to. Project membership and codes are separate from organization affiliations.").foregroundStyle(.secondary) }
                        ForEach($memberships) { $membership in
                            MembershipFields(draft:$membership,ownerIsPerson:isPerson)
                            if !membership.saved { Button("Remove unsaved project relationship") { memberships.removeAll{$0.id==membership.id} }.buttonStyle(.plain) }
                            EighthClimeRule()
                        }
                        Button("Add project relationship") { memberships.append(MembershipDraft(organization:!isPerson)) }.disabled(store.projects.isEmpty)
                        if store.projects.isEmpty { Text("Create a project using New project in the sidebar when you’re ready to link this record.").foregroundStyle(.secondary) }
                    }
                    ResearchSection(title:"Research information") {
                        if slots.isEmpty { Text("Optional fields come from each project’s Research fields tab. Add a project relationship to use its fields.").foregroundStyle(.secondary) }
                        ResearchValuesInputs(slots:slots,inputs:$inputs)
                    }
                }.padding(24)
            }
        } footer: {
            if let localError { Label(localError,systemImage:"exclamationmark.circle").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.danger).frame(maxWidth:440,alignment:.leading) }
            else { Text("Relationships are optional.").foregroundStyle(.secondary) }
            Spacer()
            Button("Cancel") { dismiss() }.disabled(saving)
            Button(saving ? "Saving…":"Save "+noun) { save() }
                .buttonStyle(EighthClimeButtonStyle(.primary)).disabled(saving || name.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty || (isPerson && !PersonRole.values.contains(role)))
        }
        .frame(width:860,height:760).onAppear{fill()}
        .sheet(isPresented:$creatingCounterpart) {
            RelatedResearchEditor(kind:isPerson ? "organizations":"people") { draft in
                related.append(draft)
                if let index=affiliations.firstIndex(where:{$0.id==counterpartAffiliationID}) {
                    if isPerson { affiliations[index].organizationID=draft.id } else { affiliations[index].personID=draft.id }
                }
            }
        }
    }
    private func fill() {
        guard !loaded else { return };loaded=true
        inputs=ResearchValueInput.load(store.snapshot.records("research_values"))
        guard let record else { return }
        role=record.string("role");ownerID=record.id;name=record.title;reference=record.string("external_reference");notes=record.string("notes")
        code=record.string("organization_code");organizationType=record.string("organization_type");industry=record.string("industry");location=record.string("location")
        affiliations=store.snapshot.records("affiliations").filter{$0.string(isPerson ? "person_id":"organization_id")==ownerID}.map(AffiliationDraft.init)
        memberships=store.snapshot.records(isPerson ? "project_people":"project_organizations").filter{$0.string(isPerson ? "person_id":"organization_id")==ownerID}.map{MembershipDraft($0,organization:!isPerson)}
    }
    private func save() {
        var fields:[String:Any]=["external_reference":reference,"notes":notes]
        if let record { fields["id"]=record.id }
        if isPerson { fields["display_name"]=name;fields["role"]=role }
        else { fields.merge(["name":name,"organization_code":code,"organization_type":organizationType,"industry":industry,"location":location]){_,new in new} }
        do {
            let values=try slots.map{try $0.payload(inputs)}
            let used=Set(affiliations.map{isPerson ? $0.organizationID:$0.personID})
            let request:[String:Any]=["kind":kind,"new_id":ownerID,"fields":fields,"affiliations":affiliations.map(\.payload),"memberships":memberships.map(\.payload),"related_records":related.filter{used.contains($0.id)}.map(\.payload),"research_values":values]
            saving=true;localError=nil
            Task {
                defer { saving=false }
                do {
                    let saved=try await store.call("save_profile",request)
                    await store.refresh();store.researchSelection=saved.id;dismiss()
                } catch { localError=error.localizedDescription }
            }
        } catch { localError=error.localizedDescription }
    }
}

struct RelatedResearchEditor:View {
    @Environment(\.dismiss) private var dismiss
    let kind:String
    let add:(RelatedResearchDraft)->Void
    @State private var draft=RelatedResearchDraft(kind:"people")
    var body:some View {
        EighthClimeSheet(kind=="people" ? "New linked person":"New linked organization",subtitle:"This draft saves together with the main record.") {
            ScrollView { VStack(alignment:.leading,spacing:16) {
                Field(title:kind=="people" ? "Display name or pseudonym":"Organization name",text:$draft.name)
                if kind=="people" { PersonRoleField(role:$draft.role) }
                Field(title:"External reference (optional)",text:$draft.reference)
                if kind=="organizations" {
                    Field(title:"Organization type (optional)",text:$draft.organizationType)
                    Field(title:"Industry or sector (optional)",text:$draft.industry)
                    Field(title:"Location (optional)",text:$draft.location)
                }
                ResearchNotes(text:$draft.notes)
            }.padding(24) }
        } footer: {
            Spacer();Button("Cancel") { dismiss() }
            Button("Add to draft") { add(draft);dismiss() }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(draft.name.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
        }.frame(width:620,height:600).onAppear{draft.kind=kind}
    }
}
