import SwiftUI
import EighthClimeDesign

struct ResearchSection<Content:View>:View {
    let title:String
    @ViewBuilder var content:()->Content
    var body:some View {
        VStack(alignment:.leading,spacing:14) {
            Text(title).font(EighthClimeType.heading(18))
            content()
        }.frame(maxWidth:.infinity,alignment:.leading)
        EighthClimeRule()
    }
}

struct ResearchNotes:View {
    @Binding var text:String
    var body:some View {
        VStack(alignment:.leading,spacing:6) {
            Text("Notes (optional)").font(EighthClimeType.label(12))
            TextEditor(text:$text).frame(height:70).border(EighthClimeTheme.line).accessibilityLabel("Notes")
        }
    }
}

struct ResearchValuesInputs:View {
    @EnvironmentObject var store:AppStore
    let slots:[ResearchSlot]
    @Binding var inputs:[String:ResearchValueInput]
    var body:some View {
        ForEach(slots) { slot in
            VStack(alignment:.leading,spacing:7) {
                Text(slot.definition.string("label")).font(EighthClimeType.label(13))
                Text(slot.context+" · "+(store.projects.first{$0.id==slot.definition.string("project_id")}?.title ?? "Project"))
                    .font(EighthClimeType.caption).foregroundStyle(.secondary)
                switch slot.definition.string("data_type") {
                case "choice":
                    Picker(slot.definition.string("label"),selection:text(slot)) {
                        Text("Not provided").tag("")
                        ForEach(slot.options,id:\.self) { Text($0).tag($0) }
                    }.labelsHidden()
                case "multiple_choice":
                    ForEach(slot.options,id:\.self) { option in
                        Toggle(option,isOn:Binding(get:{inputs[slot.id]?.choices.contains(option) ?? false},set:{value in
                            var input=inputs[slot.id] ?? ResearchValueInput()
                            if value { input.choices.insert(option) } else { input.choices.remove(option) };inputs[slot.id]=input
                        })).toggleStyle(.checkbox)
                    }
                default:
                    TextField(slot.definition.string("data_type")=="date" ? "YYYY-MM-DD (optional)":"Optional",text:text(slot))
                        .textFieldStyle(EighthClimeFieldStyle()).accessibilityLabel(slot.definition.string("label"))
                }
            }.padding(.bottom,8)
        }
    }
    private func text(_ slot:ResearchSlot)->Binding<String> {
        Binding(get:{inputs[slot.id]?.text ?? ""},set:{value in var input=inputs[slot.id] ?? ResearchValueInput();input.text=value;inputs[slot.id]=input})
    }
}

struct AffiliationFields:View {
    @Binding var draft:AffiliationDraft
    var ownerIsPerson:Bool
    var counterparts:[Record]
    var newCounterpart:()->Void
    var body:some View {
        VStack(alignment:.leading,spacing:12) {
            HStack {
                SelectRecord(label:ownerIsPerson ? "Organization":"Person",rows:counterparts,selection:ownerIsPerson ? $draft.organizationID:$draft.personID,empty:ownerIsPerson ? "Choose organization":"Choose person")
                    .disabled(draft.saved)
                Button(ownerIsPerson ? "New organization…":"New person…",action:newCounterpart).disabled(draft.saved)
            }
            Field(title:"Affiliation role (employee, contractor, or another role)",text:$draft.role)
            HStack { Field(title:"Job title (optional)",text:$draft.jobTitle);Field(title:"Department (optional)",text:$draft.department) }
            HStack { Field(title:"Starts on (YYYY-MM-DD, optional)",text:$draft.start);Field(title:"Ends on (YYYY-MM-DD, optional)",text:$draft.end) }
            ResearchNotes(text:$draft.notes)
        }
    }
}

struct MembershipFields:View {
    @EnvironmentObject var store:AppStore
    @Binding var draft:MembershipDraft
    var ownerIsPerson:Bool
    var body:some View {
        VStack(alignment:.leading,spacing:12) {
            SelectRecord(label:"Project",rows:store.projects,selection:$draft.projectID,empty:"Choose project").disabled(draft.saved)
            if !ownerIsPerson { Field(title:"Project role (sponsor, employer, research partner, or another role)",text:$draft.role) }
            if ownerIsPerson {
                HStack { Field(title:"Project person code (automatic if blank)",text:$draft.code);Field(title:"Cohort (optional)",text:$draft.cohort) }
            }
            HStack { Field(title:ownerIsPerson ? "Enrolled on (YYYY-MM-DD, optional)":"Starts on (YYYY-MM-DD, optional)",text:$draft.start);Field(title:ownerIsPerson ? "Withdrawn on (YYYY-MM-DD, optional)":"Ends on (YYYY-MM-DD, optional)",text:$draft.end) }
            if ownerIsPerson { ResearchNotes(text:$draft.notes) }
        }
    }
}

struct PersonRoleField: View {
    @Binding var role: String
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("Role").font(EighthClimeType.label(12))
            EighthClimeSegmentedControl("Person role", values: ["Participant", "Guide"], selection: Binding(get:{PersonRole.title(role)}, set:{role=$0.lowercased()}))
                .frame(width: 260)
        }
    }
}
