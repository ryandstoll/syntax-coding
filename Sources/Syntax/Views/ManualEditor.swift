import SwiftUI
import EighthClimeDesign
struct ManualAssignment:Identifiable { var id=UUID();var code="";var sentences=Set<String>() }
struct ManualEditor:View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) var dismiss
    let detail:Record
    @State private var outcome="Codes Assigned"
    @State private var assignments:[ManualAssignment]=[]
    @State private var author=NSUserName()
    @State private var reason=""
    @State private var localError:String?
    var task:Record { detail.object("task") }
    var body:some View {
        EighthClimeSheet(detail.object("assessment").id.isEmpty ? "Manual coding":"Revise coding",subtitle:"The original assessment remains saved. Your changes create a separate attributed record.") {
            HSplitView {
                ScrollView { VStack(alignment:.leading,spacing:16) { Text(task.string("block_label")).font(EighthClimeType.heading(18));ForEach(task.records("sentences")) { sentence in VStack(alignment:.leading,spacing:6) { Text(sentence.string("sentence_label")).font(EighthClimeType.caption).foregroundStyle(.secondary);Text(sentence.string("full_text")).font(EighthClimeType.body(16)).textSelection(.enabled);EighthClimeRule() } } }.padding(24) }.frame(minWidth:300,idealWidth:400)
                ScrollView { VStack(alignment:.leading,spacing:16) {
                    Picker("Outcome",selection:$outcome) { ForEach(["Codes Assigned","No Applicable Code","Insufficient Evidence"],id:\.self) { Text($0).tag($0) } }
                    if outcome=="Codes Assigned" {
                        ForEach($assignments) { $assignment in VStack(alignment:.leading,spacing:10) {
                            Picker("Code",selection:$assignment.code) { Text("Choose code").tag("");ForEach(task.records("codes")) { code in Text(code.string("code_key")).tag(code.string("code_key")) } }
                            Text("Supporting focal sentences").foregroundStyle(.secondary)
                            ForEach(task.records("sentences")) { sentence in Toggle(sentence.string("sentence_label"),isOn:Binding(get:{assignment.sentences.contains(sentence.string("sentence_label"))},set:{if $0 { assignment.sentences.insert(sentence.string("sentence_label")) } else { assignment.sentences.remove(sentence.string("sentence_label")) }})).toggleStyle(.checkbox) }
                            Button("Remove assignment") { assignments.removeAll{$0.id==assignment.id} };EighthClimeRule()
                        } }
                        Button("Add assignment") { assignments.append(ManualAssignment()) }
                    }
                    Field(title:"Author",text:$author);Field(title:"Reason / note",text:$reason)
                    if let localError { Text(localError).foregroundStyle(EighthClimeTheme.danger) }
                }.padding(24) }.frame(minWidth:380)
            }
        } footer:{Spacer();Button("Cancel") { dismiss() };Button("Save coding") { save() }.buttonStyle(EighthClimeButtonStyle(.primary))}
        .frame(width:920,height:720).onAppear {
            let assessment=detail.object("assessment");if !assessment.id.isEmpty { outcome=assessment.string("outcome") }
            assignments=detail.records("assignments").map { ManualAssignment(code:$0.string("code_key"),sentences:Set($0.records("sentences").map{$0.string("sentence_label")})) }
        }
    }
    func save() {
        let sentences=task.records("sentences");let codeOrder=task.records("codes").map{$0.string("code_key")}
        var values=outcome=="Codes Assigned" ? assignments.map { a in (a.code,sentences.enumerated().filter{a.sentences.contains($0.element.string("sentence_label"))}.map(\.offset)) }:[]
        values.sort { a,b in if a.1.first != b.1.first { return (a.1.first ?? -1)<(b.1.first ?? -1) };if a.0 != b.0 { return (codeOrder.firstIndex(of:a.0) ?? -1)<(codeOrder.firstIndex(of:b.0) ?? -1) };return a.1.dropFirst().lexicographicallyPrecedes(b.1.dropFirst()) }
        let payload:[[String:Any]]=values.map { ["code":$0.0,"source_sentence_ids":$0.1.map{sentences[$0].string("sentence_label")}] }
        Task { do { var params:[String:Any]=["task_id":task.id,"outcome":outcome,"assignments":payload,"author":author,"reason":reason];let parent=detail.object("assessment").id;if !parent.isEmpty { params["parent_id"]=parent };_=try await store.call("manual_save",params);await store.refresh();dismiss() } catch { localError=error.localizedDescription } }
    }
}
