import SwiftUI
import EighthClimeDesign
struct TranscriptsView:View {
    @EnvironmentObject var store:AppStore
    var project:String?;var showHeader=true
    @State private var selection:String?
    @State private var detail=Record()
    var rows:[Record] {
        guard let project else { return store.transcripts }
        let sessions=Set(store.snapshot.records("project_sessions").filter{$0.string("project_id")==project}.map{$0.string("session_id")})
        return store.transcripts.filter{sessions.contains($0.string("session_id"))}
    }
    var body:some View {
        VStack(spacing:0) {
            if rows.isEmpty { EmptyPage(title:"No transcripts yet",message:"Import one or many Verbatim transcripts. Syntax prepares them internally and keeps the original source.",action:"Import transcripts…",perform:{store.importFiles()},icon:"folder") }
            else {
                HSplitView {
                    DesktopTable(rows:rows,selection:$selection,columns:[
                        DesktopTableColumn(id:"title",title:"Transcript / session",width:300,minimum:200,value:{$0.title},detail:{$0.string("session_title")}),
                        DesktopTableColumn(id:"date",title:"Date",width:105,value:{$0.string("occurred_on")}),
                        DesktopTableColumn(id:"responses",title:"Responses",width:90,value:{String($0.int("focal_count"))}),
                        DesktopTableColumn(id:"revision",title:"Revision",width:80,value:{String($0.int("revision_number"))})
                    ],rowHeight:54).frame(minWidth:500)
                    VStack(spacing:0) {
                    if selection != nil && detail.object("transcript").id == selection {
                        ScrollView { VStack(alignment:.leading,spacing:18) {
                            Text(detail.object("transcript").title).font(EighthClimeType.heading(20))
                            HStack { Button("Code this transcript…") { if let r=rows.first(where:{$0.id==selection}) { store.newRun([r.string("preparation_id")]) } };Button("Edit session…") { if let row=rows.first(where:{$0.id==selection}),let session=store.snapshot.records("sessions").first(where:{$0.id==row.string("session_id")}) { store.sheet=AppSheet(kind:.record("sessions",session)) } } }
                            Text("\(detail.records("revisions").count) source revision(s)").foregroundStyle(.secondary)
                            ForEach(detail.records("blocks")) { block in VStack(alignment:.leading,spacing:7) { HStack { Text(block.string("block_label")+" · "+block.string("speaker_label")).font(EighthClimeType.label(12));Spacer();Text("Source \(block.int("source_revision"))").foregroundStyle(.secondary) };Text(block.string("full_text")).font(EighthClimeType.body(16)).textSelection(.enabled);EighthClimeRule() } }
                        }.frame(maxWidth:.infinity,alignment:.leading).padding(24) }
                    } else {
                        EmptyPage(title:"Select a transcript",message:"View its source text, revisions, and session details.")
                    }
                    }.frame(minWidth:300,idealWidth:430)
                }
            }
        }.task(id:selection) {
            detail=Record()
            guard let id=selection else { return }
            do {
                let loaded=try await store.call("transcript_detail",["id":id])
                guard !Task.isCancelled,selection==id else { return }
                detail=loaded
            } catch { if !Task.isCancelled,selection==id { store.error=error.localizedDescription } }
        }
    }
}
