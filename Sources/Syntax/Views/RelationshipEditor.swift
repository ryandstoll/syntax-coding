import SwiftUI
import EighthClimeDesign

struct RelationshipEditor:View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) private var dismiss
    let kind:String
    var record:Record?
    @State private var affiliation=AffiliationDraft()
    @State private var membership=MembershipDraft()
    @State private var inputs:[String:ResearchValueInput]=[:]
    @State private var related:[RelatedResearchDraft]=[]
    @State private var creating=false
    @State private var localError:String?
    @State private var saving=false
    @State private var loaded=false
    private var isAffiliation:Bool { kind=="affiliations" }
    private var isPerson:Bool { kind != "project_organizations" }
    private var relatedKind:String { kind=="project_people" ? "people":"organizations" }
    private var relatedChoices:[Record] { (relatedKind=="people" ? store.people:store.snapshot.records("organizations"))+related.map(\.record) }
    private var slots:[ResearchSlot] {
        let projects:Set<String>
        if isAffiliation { projects=Set(store.snapshot.records("project_people").filter{$0.string("person_id")==affiliation.personID}.map{$0.string("project_id")}) }
        else { projects=[membership.projectID] }
        return researchSlots(store.snapshot.records("research_fields"),kind:kind,recordID:isAffiliation ? affiliation.id:membership.id,projects:projects,context:"Relationship")
    }
    var body:some View {
        EighthClimeSheet(isAffiliation ? "Organization affiliation":"Project relationship",subtitle:kind=="project_people" ? "Project membership, dates, and research information.":"Edit roles, dates, and research information for this relationship.") {
            ScrollView { VStack(alignment:.leading,spacing:24) {
                ResearchSection(title:"Relationship details") {
                    if isAffiliation {
                        SelectRecord(label:"Person",rows:store.people,selection:$affiliation.personID,empty:"Choose person").disabled(affiliation.saved)
                        AffiliationFields(draft:$affiliation,ownerIsPerson:true,counterparts:relatedChoices) { creating=true }
                    } else {
                        HStack {
                            SelectRecord(label:isPerson ? "Person":"Organization",rows:relatedChoices,selection:isPerson ? $membership.personID:$membership.organizationID,empty:isPerson ? "Choose person":"Choose organization").disabled(membership.saved)
                            Button(isPerson ? "New person…":"New organization…") { creating=true }.disabled(membership.saved)
                        }
                        MembershipFields(draft:$membership,ownerIsPerson:isPerson)
                    }
                }
                ResearchSection(title:"Research information") {
                    if slots.isEmpty { Text("No project research fields are defined for this relationship.").foregroundStyle(.secondary) }
                    ResearchValuesInputs(slots:slots,inputs:$inputs)
                }
            }.padding(24) }
        } footer: {
            if let localError { Label(localError,systemImage:"exclamationmark.circle").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.danger).frame(maxWidth:420,alignment:.leading) }
            Spacer();Button("Cancel") { dismiss() }.disabled(saving)
            Button(saving ? "Saving…":"Save relationship") { save() }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(saving)
        }.frame(width:760,height:730).onAppear{fill()}
        .sheet(isPresented:$creating) {
            RelatedResearchEditor(kind:relatedKind) { draft in
                related.append(draft)
                if isAffiliation { affiliation.organizationID=draft.id }
                else if isPerson { membership.personID=draft.id } else { membership.organizationID=draft.id }
            }
        }
    }
    private func fill() {
        guard !loaded else { return };loaded=true
        inputs=ResearchValueInput.load(store.snapshot.records("research_values"))
        if let record {
            if isAffiliation { affiliation=AffiliationDraft(record) }
            else { membership=MembershipDraft(record,organization:!isPerson) }
        }
    }
    private func save() {
        var fields=isAffiliation ? affiliation.payload:membership.payload
        let saved=isAffiliation ? affiliation.saved:membership.saved
        if !saved { fields.removeValue(forKey:"id") }
        do {
            let values=try slots.map{try $0.payload(inputs)}
            let used=isAffiliation ? affiliation.organizationID:isPerson ? membership.personID:membership.organizationID
            let request:[String:Any]=["kind":kind,"fields":fields,"new_id":isAffiliation ? affiliation.id:membership.id,"research_values":values,"related_records":related.filter{$0.id==used}.map(\.payload)]
            saving=true;localError=nil
            Task {
                defer { saving=false }
                do { _=try await store.call("save_relationship",request);await store.refresh();dismiss() }
                catch { localError=error.localizedDescription }
            }
        } catch { localError=error.localizedDescription }
    }
}
