import SwiftUI
import EighthClimeDesign

enum DesktopLayout {
    // Match the native window toolbar's trailing action margin.
    static let actionTrailingInset: CGFloat = 8
}

struct ScreenActions<Actions: View>: View {
    @ViewBuilder var actions: () -> Actions
    var body: some View {
        Color.clear.frame(height: 0).accessibilityHidden(true)
            .toolbar { ToolbarItemGroup(placement: .automatic) { actions() }.eighthClimeToolbar }
    }
}
struct EmptyPage: View {
    let title: String
    let message: String
    var action: String?
    var perform: (() -> Void)?
    var icon = "doc.text"
    var body: some View {
        VStack(spacing: 12) {
            ClimeIcon(icon, size: 28).frame(width: 64, height: 64).background(EighthClimeTheme.quiet, in: Circle())
            Text(title).font(EighthClimeType.heading(20))
            Text(message).foregroundStyle(EighthClimeTheme.secondary).multilineTextAlignment(.center).frame(maxWidth: 460)
            if let action, let perform { Button(action, action: perform) }
        }.frame(maxWidth: .infinity, maxHeight: .infinity).padding(32)
    }
}
struct DesktopSearchField: View {
    let title: String
    @Binding var query: String
    var submit: () -> Void = {}
    var body: some View {
        HStack(spacing: 8) {
            ClimeIcon("magnifyingglass", size: 16).foregroundStyle(EighthClimeTheme.secondary)
            TextField(title, text: $query).textFieldStyle(.plain).font(EighthClimeType.body(13)).accessibilityLabel(title).onSubmit(submit)
            if !query.isEmpty {
                Button("Clear search", ecIcon: "xmark") { query = ""; submit() }.labelStyle(.iconOnly).buttonStyle(.plain).help("Clear search")
            }
        }.padding(.horizontal, 12).frame(height: 30).background(EighthClimeTheme.quiet, in: Capsule())
    }
}
struct DesktopNavigationRow<Content: View>: View {
    let selected: Bool
    let action: () -> Void
    @ViewBuilder var content: () -> Content
    @State private var hovered = false
    var body: some View {
        Button(action: action) {
            content().padding(.horizontal, 12).frame(minHeight: 30).frame(maxWidth: .infinity, alignment: .leading).contentShape(Rectangle())
        }.buttonStyle(.plain).foregroundStyle(selected ? EighthClimeTheme.onSelection : EighthClimeTheme.ink)
            .background(selected ? EighthClimeTheme.ink : hovered ? EighthClimeTheme.quiet : .clear, in: Capsule())
            .onHover { hovered = $0 }.accessibilityAddTraits(selected ? .isSelected : [])
    }
}
struct DesktopRecordRow<Content: View>: View {
    let selected: Bool
    let action: () -> Void
    @ViewBuilder var content: () -> Content
    @State private var hovered = false
    var body: some View {
        Button(action: action) {
            content().frame(maxWidth: .infinity, alignment: .leading)
                .padding(.horizontal, 24).frame(minHeight: 44).contentShape(Rectangle())
        }.buttonStyle(.plain)
            .foregroundStyle(selected ? EighthClimeTheme.onSelection : EighthClimeTheme.ink)
            .background(selected ? EighthClimeTheme.ink : hovered ? EighthClimeTheme.quiet : .clear)
            .overlay(alignment: .bottom) { EighthClimeRule() }
            .onHover { hovered = $0 }.accessibilityAddTraits(selected ? .isSelected : [])
    }
}

struct DesktopRecordList<Row: Identifiable, Content: View>: View where Row.ID: Hashable {
    let rows: [Row]
    @Binding var selection: Row.ID?
    @ViewBuilder var content: (Row, Bool) -> Content
    @FocusState private var focused: Bool
    var body: some View {
        ScrollViewReader { proxy in
            GeometryReader { viewport in
                ScrollView {
                    LazyVStack(spacing: 0) {
                        ForEach(rows) { row in
                            DesktopRecordRow(selected: selection == row.id) { selection = row.id; focused = true } content: { content(row, selection == row.id) }.id(row.id)
                        }
                    }.frame(maxWidth: .infinity, minHeight: viewport.size.height, alignment: .topLeading)
                        .background {
                            Color.clear.contentShape(Rectangle()).onTapGesture { selection = nil; focused = true }
                        }
                }
            }.background(EighthClimeTheme.canvas).focusable().focused($focused).focusEffectDisabled()
                .onKeyPress(.upArrow) { move(-1); return .handled }
                .onKeyPress(.downArrow) { move(1); return .handled }
                .onChange(of: selection) { _, id in if let id { proxy.scrollTo(id) } }
        }
    }
    private func move(_ delta: Int) {
        let index = rows.firstIndex { $0.id == selection } ?? (delta > 0 ? -1 : rows.count)
        if rows.indices.contains(index + delta) { selection = rows[index + delta].id }
    }
}
struct DesktopControlBand<Content: View>: View {
    var trailingInset: CGFloat = 24
    @ViewBuilder var content: () -> Content
    var body: some View {
        VStack(spacing: 0) { HStack(spacing: 12, content: content).padding(.leading, 24).padding(.trailing, trailingInset).padding(.vertical, 10); EighthClimeRule() }.background(EighthClimeTheme.panel)
    }
}
struct SmallValue:View { let title:String;let value:String;var body:some View { VStack(alignment:.leading,spacing:7) { Text(value).font(EighthClimeType.heading(23)).monospacedDigit();Text(title).foregroundStyle(EighthClimeTheme.secondary) }.frame(maxWidth:.infinity,alignment:.leading) } }
struct Field:View { let title:String;@Binding var text:String;var body:some View { VStack(alignment:.leading,spacing:6) { Text(title).font(EighthClimeType.label(13));TextField(title,text:$text).textFieldStyle(EighthClimeFieldStyle()) } } }
struct SelectRecord:View {
    let label:String;let rows:[Record];@Binding var selection:String;var empty:String="All"
    var body:some View { Picker(label,selection:$selection) { Text(empty).tag("");ForEach(rows) { Text($0.title).tag($0.id) } }.labelsHidden().accessibilityLabel(label).frame(minWidth:120) }
}
extension String { var nilIfEmpty:String? { isEmpty ? nil:self } }
