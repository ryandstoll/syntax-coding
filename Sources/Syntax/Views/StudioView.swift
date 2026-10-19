import AppKit
import SwiftUI
import EighthClimeDesign

struct StudioView: View {
    @EnvironmentObject var store: AppStore
    @State private var selection: String?
    @State private var dimension = Record()
    @State private var versionID = ""
    @State private var tab = "Codes"
    @State private var showDrafts = false
    @State private var showDeleted = false
    @State private var deletionTarget = Record()
    @State private var confirmDeletion = false
    var rows: [Record] { showDrafts ? store.snapshot.records("codebook_drafts") : showDeleted ? store.snapshot.records("deleted_dimensions") : store.dimensions }
    var deleted: Bool { !dimension.string("archived_at").isEmpty }
    var version: Record { dimension.records("versions").first { $0.id == versionID } ?? dimension.records("versions").first ?? Record() }

    var body: some View {
        VStack(spacing: 0) {
            ScreenActions {
                Button("Import master prompt…") { importPrompt() }
                Button("New dimension…") { store.sheet = AppSheet(kind: .codebook(nil)) }.buttonStyle(EighthClimeButtonStyle(.primary))
            }
            HSplitView {
                VStack(spacing: 0) {
                    DesktopRecordList(rows: rows, selection: $selection) { row, isSelected in
                        VStack(alignment: .leading, spacing: 4) {
                            Text(row.title).lineLimit(2)
                            Text(showDrafts ? "Draft · "+formattedDate(row.string("updated_at")) : row.string("dimension_key") + " · \(row.int("version_count")) version(s)")
                                .foregroundStyle(isSelected ? EighthClimeTheme.onSelection.opacity(0.75) : EighthClimeTheme.secondary).font(EighthClimeType.caption)
                        }.padding(.vertical, 8)
                        .contextMenu {
                            if showDrafts { Button("Resume draft…") { resume(row) } }
                            else if showDeleted { Button("Restore dimension") { restore(row.id) } }
                            else { Button("Delete dimension…", role: .destructive) { requestDeletion(row) } }
                        }
                    }
                    EighthClimeRule()
                    Button(showDrafts ? "Show dimensions" : "Drafts (\(store.snapshot.records("codebook_drafts").count))") { showDrafts.toggle();showDeleted=false;selection=nil;dimension=Record() }.buttonStyle(.plain).padding(12)
                    Button(showDeleted ? "Show active dimensions" : "Show deleted dimensions") { showDeleted.toggle();showDrafts=false; selection = nil; dimension = Record() }
                        .buttonStyle(.plain).foregroundStyle(EighthClimeTheme.secondary).padding(12).frame(maxWidth: .infinity)
                }.frame(minWidth: 200, idealWidth: 250, maxWidth: 500)
                VStack(spacing: 0) {
                    if dimension.id.isEmpty {
                        EmptyPage(title: showDeleted ? "Deleted dimensions" : "Choose a dimension", message: showDeleted ? "Select a deleted dimension to restore it. Existing runs and results retain their codebook references." : "View its codes, complete prompts and version history, or create a new dimension.", icon: "books.vertical")
                    } else if showDrafts { draftDetail } else { detail }
                }.frame(minWidth: 500, maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .onChange(of: selection) { _, id in
            if let id { load(id) }
            else { dimension = Record(); versionID = "" }
        }
        .onReceive(store.$snapshot) { snapshot in
            guard let id = selection else { return }
            let available = snapshot.records(showDrafts ? "codebook_drafts" : showDeleted ? "deleted_dimensions" : "dimensions")
            if available.contains(where: { $0.id == id }) { load(id) }
            else { selection = nil; dimension = Record() }
        }
        .onReceive(store.$savedCodebook) { saved in
            guard let saved else { return }
            store.savedCodebook = nil
            showDeleted = false;showDrafts=false; selection = saved.string("dimension_id")
            load(saved.string("dimension_id"), preferredVersion: saved.string("prompt_version_id"))
        }
        .alert("Delete “" + deletionTarget.title + "”?", isPresented: $confirmDeletion) {
            Button("Cancel", role: .cancel) {}
            Button("Delete dimension", role: .destructive) { remove(deletionTarget.id) }
        } message: { Text("It will move to Deleted dimensions and be unavailable for new runs. You can restore it later. Existing runs and coding results are retained.") }
    }

    private var detail: some View {
        VStack(alignment: .leading, spacing: 18) {
            HStack(spacing: 8) {
                Text(dimension.title).font(EighthClimeType.heading(22)); Spacer()
                if deleted { Button("Restore dimension") { restore(dimension.id) } }
                else {
                    Menu("More") { Button("Delete dimension…", role: .destructive) { requestDeletion(dimension) } }.fixedSize()
                    Button("Duplicate dimension…") { edit(duplicate: true) }
                    Button("New version…") { edit(duplicate: false) }
                }
            }.padding(.leading, 24).padding(.trailing, DesktopLayout.actionTrailingInset)
            if deleted { Text("Deleted dimension · Restore it to create versions or use it in new runs.").foregroundStyle(EighthClimeTheme.secondary).padding(.horizontal, 24) }
            if !deleted,let draft=store.snapshot.records("codebook_drafts").first(where:{$0.string("dimension_id")==dimension.id}) {
                HStack { Text("An unpublished draft is available.").foregroundStyle(EighthClimeTheme.secondary);Button("Resume draft…") { resume(draft) };Spacer() }.padding(.horizontal,24)
            }
            if version.string("coding_contract") != "syntax-assessment-v2" {
                HStack {
                    Text("Previous request format · Create a new prompt version before starting new model coding.").foregroundStyle(EighthClimeTheme.secondary)
                    if !deleted,dimension.string("dimension_key")=="LOC" { Button("Review updated LOC prompt…") { reviewBundledPrompt() } }
                }.padding(.horizontal,24)
            }
            Picker("Version", selection: $versionID) {
                ForEach(dimension.records("versions")) { v in Text(v.string("version") + " · " + v.string("prompt_version")).tag(v.id) }
            }.frame(maxWidth: 420, alignment: .leading).padding(.horizontal, 24)
            EighthClimeSegmentedControl("Codebook content", values: ["Codes", "Master prompt", "Versions"], selection: $tab).frame(width: 340).padding(.horizontal, 24)
            Group {
                if tab == "Codes" {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 24) {
                            ForEach(version.records("codes")) { code in
                                VStack(alignment: .leading, spacing: 9) {
                                    Text(code.string("code_key")).font(.system(size: 13, weight: .medium, design: .monospaced))
                                    Text(code.string("definition")).textSelection(.enabled); EighthClimeRule()
                                }
                            }
                        }.frame(maxWidth: .infinity, alignment: .leading)
                    }
                } else if tab == "Master prompt" {
                    ScrollView { Text(version.string("master_prompt")).font(.system(size: 12, design: .monospaced)).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading) }
                } else { versionHistory }
            }.padding(.horizontal, 24)
        }.padding(.vertical, 24).frame(minWidth: 500, maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    private var versionHistory: some View {
        ScrollView {
            LazyVStack(spacing: 0) {
                ForEach(dimension.records("versions")) { v in
                    HStack(spacing: 12) {
                        VStack(alignment: .leading, spacing: 6) {
                            Text(v.string("version") + " · " + v.string("prompt_version")).font(EighthClimeType.label(13))
                            Text(formattedDate(v.string("created_at"))).foregroundStyle(EighthClimeTheme.secondary)
                        }
                        Spacer()
                        Button(v.id == versionID ? "Viewing" : "View version") { versionID = v.id }.disabled(v.id == versionID)
                        if !deleted { Button("Restore as new version…") { edit(duplicate: false, from: v) } }
                    }.padding(.vertical, 16)
                    EighthClimeRule()
                }
            }.frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private var draftDetail:some View {
        VStack(alignment:.leading,spacing:18) {
            Text(dimension.title).font(EighthClimeType.heading(22))
            Text("Unpublished draft · "+formattedDate(dimension.string("updated_at"))).foregroundStyle(EighthClimeTheme.secondary)
            Text("Drafts are retained between editing sessions. They become available for coding after you create a valid version.").foregroundStyle(EighthClimeTheme.secondary)
            Button("Resume draft…") { resume(dimension) }.buttonStyle(EighthClimeButtonStyle(.primary))
            Spacer()
        }.padding(24).frame(maxWidth:.infinity,alignment:.leading)
    }
    private func resume(_ record:Record) {
        guard let bytes=record.string("request_json").data(using:.utf8),var values=(try? JSONSerialization.jsonObject(with:bytes)) as? [String:Any] else { return }
        values["draft_id"]=record.id;values["draft_revision"]=record.int("revision")
        store.sheet=AppSheet(kind:.codebook(Record(values)))
    }
    private func formattedDate(_ value: String) -> String {
        let formatter = ISO8601DateFormatter(); formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return formatter.date(from: value)?.formatted(date: .abbreviated, time: .shortened) ?? value
    }
    private func load(_ id: String, preferredVersion: String? = nil) {
        if showDrafts { dimension=rows.first{$0.id==id} ?? Record();return }
        store.perform {
            let loaded = try await store.call("codebook_detail", ["id": id])
            guard selection == id else { return }
            let desired = preferredVersion ?? (dimension.id == id ? versionID : "")
            dimension = loaded
            versionID = loaded.records("versions").contains(where: { $0.id == desired }) ? desired : loaded.records("versions").first?.id ?? ""
        }
    }
    private func edit(duplicate: Bool, from source: Record? = nil) {
        let base = source ?? version
        var values = base.values
        values["editor_mode"] = duplicate ? "duplicate" : "version"
        values["dimension_id"] = duplicate ? "" : dimension.id
        values["dimension_key"] = dimension.string("dimension_key") + (duplicate ? "-copy" : "")
        values["name"] = dimension.title + (duplicate ? " copy" : "")
        var candidate = base.string("version") + ".1"
        while dimension.records("versions").contains(where: { $0.string("version") == candidate }) { candidate += ".1" }
        values["codebook_version"] = duplicate ? "1.0" : candidate
        values["prompt_version"] = duplicate ? "1.0-P1" : base.string("prompt_version") + ".1"
        store.sheet = AppSheet(kind: .codebook(Record(values)))
    }
    private func requestDeletion(_ record: Record) { deletionTarget = record; confirmDeletion = true }
    private func remove(_ id: String) { store.perform { _ = try await store.call("codebook_delete", ["id": id]); await store.refresh() } }
    private func restore(_ id: String) {
        store.perform {
            _ = try await store.call("codebook_restore", ["id": id]); await store.refresh()
            showDeleted = false; selection = id; load(id)
        }
    }
    private func reviewBundledPrompt() {
        store.perform {
            let value=try await store.call("codebook_bundled",["id":dimension.id])
            store.sheet=AppSheet(kind:.codebook(value))
        }
    }
    private func importPrompt() {
        let panel = NSOpenPanel(); panel.title = "Import complete master prompt"; panel.allowsMultipleSelection = false
        if panel.runModal() == .OK, let url = panel.url {
            store.perform { let value = try await store.call("codebook_inspect", ["path": url.path]); store.sheet = AppSheet(kind: .codebook(value)) }
        }
    }
}

struct CodebookEditor:View {
    @EnvironmentObject var store:AppStore
    @Environment(\.dismiss) var dismiss
    var source:Record?
    @State private var key="";@State private var name="";@State private var version="1.0";@State private var promptVersion="1.0-P1"
    @State private var master="";@State private var codes:[CodeDraft]=[];@State private var selected:UUID?
    @State private var tab="Codes";@State private var before="1";@State private var after="0";@State private var ordering="source-code-remainder"
    @State private var localError:String?;@State private var working=false
    @StateObject private var draftStore=CodebookDraftStore()
    @State private var loaded=false
    @State private var confirmDiscard=false
    @State private var generatedPrompt=""
    @State private var showPromptReview=false
    @State private var previousPrompt:String?
    var isVersion:Bool { source?.string("editor_mode")=="version" }
    var editorTitle:String { !(source?.string("draft_id") ?? "").isEmpty ? "Edit codebook draft" : isVersion ? "New version of \(source?.string("name") ?? "dimension")" : source?.string("editor_mode")=="duplicate" ? "Duplicate dimension" : source==nil ? "New dimension":"Import codebook / prompt version" }
    var body:some View {
        EighthClimeSheet(editorTitle,subtitle:isVersion ? "This version belongs to the existing dimension. Earlier versions stay unchanged." : "Saved versions stay unchanged. Execution settings are configured when coding.") {
            VStack(alignment:.leading,spacing:16) {
                HStack {
                    if isVersion {
                        VStack(alignment:.leading,spacing:6) { Text("Dimension key").font(EighthClimeType.label(13));Text(key).textSelection(.enabled) }.frame(maxWidth:.infinity,alignment:.leading)
                        VStack(alignment:.leading,spacing:6) { Text("Dimension name").font(EighthClimeType.label(13));Text(name).textSelection(.enabled) }.frame(maxWidth:.infinity,alignment:.leading)
                    } else { Field(title:"Dimension key",text:$key);Field(title:"Dimension name",text:$name) }
                }
                HStack { Field(title:"Codebook version",text:$version);Field(title:"Master prompt version",text:$promptVersion);Field(title:"Preceding blocks",text:$before);Field(title:"Following blocks",text:$after) }
                HStack { EighthClimeSegmentedControl("Editor",values:["Codes","Master prompt"],selection:$tab).frame(width:260);Spacer();Button("Update prompt headers") { updateHeaders() } }
                if tab=="Codes" {
                    HSplitView {
                        VStack(spacing:0) { DesktopRecordList(rows:codes,selection:$selected) { code,isSelected in VStack(alignment:.leading,spacing:5) {
                            Text(code.label.isEmpty ? "New code":code.label).font(EighthClimeType.label(13)).lineLimit(2)
                            Text(code.key.isEmpty ? "No identifier":code.key).font(.system(size:11,design:.monospaced)).foregroundStyle(isSelected ? EighthClimeTheme.onSelection.opacity(0.75):EighthClimeTheme.secondary).lineLimit(1).truncationMode(.middle)
                        }.padding(.vertical,8).help(code.key) };EighthClimeRule();HStack { Button("Add code") { let c=CodeDraft();codes.append(c);selected=c.id };Button("Remove") { codes.removeAll{$0.id==selected};selected=codes.first?.id }.disabled(selected==nil) }.padding(8) }.frame(minWidth:240,idealWidth:300,maxWidth:440)
                        if let index=codes.firstIndex(where:{$0.id==selected}) {
                            VStack(alignment:.leading,spacing:12) { Field(title:"Code identifier",text:$codes[index].key);Field(title:"Label",text:$codes[index].label);Text("Definition, rules, and examples").font(EighthClimeType.label(12));TextEditor(text:$codes[index].definition).font(.system(size:13)).border(EighthClimeTheme.line) }.padding(12)
                        } else { EmptyPage(title:"Create the dimension’s codes",message:"Add a code identifier, label, definition, rules, and examples.") }
                    }
                } else {
                    HStack {
                        Text("Complete master prompt, including the full codebook").font(EighthClimeType.label(12))
                        Spacer()
                        if previousPrompt != nil { Button("Undo prompt replacement") { master=previousPrompt ?? master;previousPrompt=nil } }
                    };TextEditor(text:$master).font(.system(size:12,design:.monospaced)).border(EighthClimeTheme.line)
                    HStack { Button("Build replacement prompt…") { generate() };Picker("Assignment ordering",selection:$ordering) { Text("Source, codebook order, remaining sentences").tag("source-code-remainder");Text("Preserve returned order").tag("returned") } }
                }
                if let localError { Text(localError).foregroundStyle(EighthClimeTheme.danger) }
                if let error=draftStore.failure { Text(error).foregroundStyle(EighthClimeTheme.danger) }
            }.padding(24)
        } footer:{
            Text(draftStore.message).foregroundStyle(.secondary);Spacer()
            Button("Discard draft…",role:.destructive) { confirmDiscard=true }.disabled(working)
            Button("Save draft & close") { closeDraft() }.disabled(working)
            Button(working ? "Saving…":"Create version") { save() }.buttonStyle(EighthClimeButtonStyle(.primary)).disabled(working)
        }
        .frame(width:1000,height:790).onAppear { fill();draftStore.restore(source);loaded=true }
        .onChange(of:fingerprint) { _,_ in if loaded && hasContent { draftStore.enqueue(payload,store:store) } }
        .onDisappear { if loaded && hasContent { draftStore.enqueue(payload,store:store);Task { await store.refresh() } } }
        .interactiveDismissDisabled(working)
        .alert("Discard this unpublished draft?",isPresented:$confirmDiscard) {
            Button("Keep draft",role:.cancel) {}
            Button("Discard draft",role:.destructive) { discard() }
        } message:{Text("Published versions and existing runs are retained.") }
        .sheet(isPresented:$showPromptReview) {
            PromptReplacementReview(current:master,replacement:generatedPrompt) {
                previousPrompt=master
                master=generatedPrompt
            }
        }
    }
    func fill() {
        guard let r=source else { return };key=r.string("dimension_key");name=r.string("name").isEmpty ? key:r.string("name");version=r.string("codebook_version");promptVersion=r.string("prompt_version");master=r.string("master_prompt");before=String(r.values["preceding"] as? Int ?? 1);after=String(r.values["following"] as? Int ?? 0);ordering=r.string("ordering").isEmpty ? "source-code-remainder":r.string("ordering");if let values=(try? JSONSerialization.jsonObject(with:Data(r.string("assignment_order_json").utf8))) as? [String:String] { ordering=values["rule"] ?? ordering }
        if let method=(try? JSONSerialization.jsonObject(with:Data(r.string("compatible_method_json").utf8))) as? [String:Int] { before=String(method["preceding"] ?? 1);after=String(method["following"] ?? 0) }
        codes=r.records("codes").map { c in CodeDraft(key:c.string("key").isEmpty ? c.string("code_key"):c.string("key"),label:c.string("label"),definition:c.string("definition"),inclusionRules:c.string("inclusion_rules"),exclusionRules:c.string("exclusion_rules"),examples:c.string("examples")) };selected=codes.first?.id
    }
    func updateHeaders() {
        for (label,value) in [("Dimension ID",key),("Codebook version",version),("Master prompt version",promptVersion)] {
            if let regex=try? NSRegularExpression(pattern:"(?m)^"+NSRegularExpression.escapedPattern(for:label)+":[^\\r\\n]*") { let range=NSRange(master.startIndex..<master.endIndex,in:master);master=regex.stringByReplacingMatches(in:master,range:range,withTemplate:NSRegularExpression.escapedTemplate(for:label+": "+value)) }
        }
    }
    func generate() {
        let definitions=codes.map { "Code: "+$0.key+"\nLabel: "+$0.label+"\n"+$0.definition }.joined(separator:"\n\n")
        let allowed=codes.map{"- "+$0.key}.joined(separator:"\n")
        generatedPrompt="Master prompt version: \(promptVersion)\nDimension ID: \(key)\nCodebook version: \(version)\nContext policy: preceding=\(before); following=\(after)\nCoding contract: syntax-assessment-v2\n\nEvaluate the complete focal participant response using this codebook. Context clarifies the focal response; assign codes only to evidence in the supplied focal sentences. Each request is independent.\n\nCODEBOOK\n\n\(definitions)\n\nOUTPUT\nReturn exactly one JSON object with exactly dimension_id, codebook_version, outcome, assignments. Use the declared dimension/codebook version. Syntax associates the response with its originating task; return no research or request identifiers. Outcome is Codes Assigned, No Applicable Code, or Insufficient Evidence. Assignments is an array; each entry contains exactly code and source_sentence_ids.\n\ncode must be one of:\n\(allowed)\n\nUse nonempty unique focal sentence IDs in source order for each assignment. Repeated codes may refer to distinct evidence sets; do not duplicate identical code-evidence sets. Codes Assigned requires at least one assignment. Other outcomes require an empty array.\n\nSort assignments by:\n1. Their earliest supporting sentence.\n2. The code order listed above.\n3. Their remaining supporting sentence IDs in source order.\n\nReturn no Markdown, rationale, quotations, or extra fields.\n"
        showPromptReview=true
    }
    private var hasContent:Bool { !key.isEmpty || !name.isEmpty || !master.isEmpty || !codes.isEmpty }
    private var payload:[String:Any] {
        var value:[String:Any] = ["dimension_key":key,"name":name,"codebook_version":version,"prompt_version":promptVersion,"master_prompt":master,"codes":codes.map(\.payload),"preceding":Int(before).map{$0 as Any} ?? before,"following":Int(after).map{$0 as Any} ?? after,"ordering":ordering]
        if isVersion { value["dimension_id"]=source?.string("dimension_id");value["editor_mode"]="version" }
        else if source==nil || source?.string("editor_mode")=="new" { value["editor_mode"]="new" }
        else if source?.string("editor_mode")=="duplicate" { value["editor_mode"]="duplicate" }
        return value
    }
    private var fingerprint:String { (try? JSONSerialization.data(withJSONObject:payload,options:[.sortedKeys])).flatMap{String(data:$0,encoding:.utf8)} ?? "" }
    func closeDraft() {
        guard hasContent else { draftStore.finish();dismiss();return }
        working=true;Task { defer { working=false };do { try await draftStore.flush(payload,store:store);draftStore.finish();await store.refresh();dismiss() } catch { localError=error.localizedDescription } }
    }
    func discard() {
        working=true;Task { defer { working=false };do {
            if hasContent { try await draftStore.flush(payload,store:store) }
            if !draftStore.id.isEmpty { _=try await store.call("codebook_draft_discard",["id":draftStore.id,"revision":draftStore.revision]) }
            draftStore.finish();await store.refresh();dismiss()
        } catch { localError=error.localizedDescription } }
    }
    func save() {
        guard let p=Int(before),let f=Int(after),p>=0,f>=0 else { localError="Context counts must be nonnegative integers.";return }
        working=true;Task { defer { working=false };do {
            try await draftStore.flush(payload,store:store)
            let saved=try await store.call("codebook_draft_publish",["id":draftStore.id,"revision":draftStore.revision])
            draftStore.finish();await store.refresh();store.savedCodebook=saved;dismiss()
        } catch { localError=error.localizedDescription } }
    }
}
