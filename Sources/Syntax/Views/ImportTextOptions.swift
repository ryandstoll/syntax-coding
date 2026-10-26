import SwiftUI
import EighthClimeDesign

struct ImportTextOptions: View {
    @Binding var format: String
    @Binding var labels: String
    let needsRecheck: Bool
    let working: Bool
    let recheck: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Text format").font(EighthClimeType.label(16))
            Picker("Speaker headings", selection: $format) {
                Text("Automatic").tag("auto")
                Text("Speaker with timestamp").tag("timestamped")
                Text("Speaker: speech").tag("inline")
                Text("Speaker on a separate line").tag("standalone")
            }
            Text("Speaker labels (optional, one per line)").font(EighthClimeType.caption).foregroundStyle(.secondary)
            TextEditor(text: $labels).font(EighthClimeType.body(13)).frame(height: 64).border(EighthClimeTheme.line)
                .accessibilityLabel("Speaker labels, one per line")
            Text("For example: Alex and Interviewer on separate lines. Use the labels as written, without timestamps or colons, to limit speaker detection.")
                .font(EighthClimeType.caption).foregroundStyle(.secondary)
            HStack {
                if needsRecheck { Text("Recheck to update the preview.").foregroundStyle(.secondary) }
                Spacer()
                Button("Recheck transcript", action: recheck).disabled(working)
            }
        }
    }
}

struct ImportSourcePreview: View {
    let preview: Record
    @State private var page=0
    private let pageSize=20
    var passages: [Record] {
        let full = preview.records("passages")
        return full.isEmpty ? preview.records("sample") : full
    }
    var body: some View {
        LazyVStack(alignment: .leading, spacing: 12) {
            Text("Source preview · \(preview.int("passage_count")) turns").font(EighthClimeType.label(16))
            if !preview.string("text_format").isEmpty { Text(preview.string("text_format")).foregroundStyle(.secondary) }
            ForEach(Array(passages.enumerated()).dropFirst(page*pageSize).prefix(pageSize), id: \.offset) { index, passage in
                VStack(alignment: .leading, spacing: 4) {
                    HStack {
                        Text(preview.records("speakers").first { $0.id == passage.string("speaker") }?.string("label") ?? passage.string("speaker"))
                        if !passage.string("timestamp").isEmpty { Text(passage.string("timestamp")) }
                        Spacer()
                        Text(passage.int("source_line") > 0 ? "Turn \(index+1) · Line \(passage.int("source_line"))" : "Turn \(index+1)")
                    }.font(EighthClimeType.caption).foregroundStyle(.secondary)
                    Text(passage.string("text")).textSelection(.enabled)
                    EighthClimeRule()
                }
            }
            if passages.count > pageSize {
                HStack {
                    Text("\(page*pageSize+1)–\(min((page+1)*pageSize,passages.count)) of \(passages.count) turns").foregroundStyle(.secondary)
                    Spacer()
                    Button("Previous turns") { page -= 1 }.disabled(page==0)
                    Button("Next turns") { page += 1 }.disabled((page+1)*pageSize >= passages.count)
                }
            }
        }.onChange(of:preview.string("preview_sha256")) { _,_ in page=0 }
    }
}
