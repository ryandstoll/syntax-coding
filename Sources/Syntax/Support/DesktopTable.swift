import AppKit
import SwiftUI
import EighthClimeDesign

struct DesktopTableColumn {
    let id: String
    let title: String
    var width: CGFloat = 180
    var minimum: CGFloat = 70
    var monospaced = false
    var lines = 1
    let value: (Record) -> String
    var detail: ((Record) -> String)? = nil
}

/// Native sorting, resizable columns, accessibility and keyboard selection with
/// the same quiet header, hairline rows and ink selection as Verbatim's library.
struct DesktopTable: NSViewRepresentable {
    let rows: [Record]
    @Binding var selection: String?
    let columns: [DesktopTableColumn]
    var rowHeight: CGFloat = 44
    var activate: ((Record) -> Void)? = nil

    func makeCoordinator() -> Coordinator { Coordinator(self) }
    func makeNSView(context: Context) -> NSScrollView {
        let scroll = DesktopTableScrollView()
        scroll.hasVerticalScroller = true; scroll.hasHorizontalScroller = true; scroll.autohidesScrollers = true
        scroll.borderType = .noBorder; scroll.drawsBackground = true
        let table = DesktopNativeTable()
        table.style = .plain
        table.headerView = NSTableHeaderView(frame: NSRect(x: 0, y: 0, width: 0, height: 34))
        table.rowHeight = rowHeight; table.intercellSpacing = NSSize(width: 0, height: 1)
        table.usesAlternatingRowBackgroundColors = false
        table.gridStyleMask = []
        table.gridColor = NSColor(EighthClimeTheme.line)
        table.backgroundColor = NSColor(EighthClimeTheme.canvas)
        table.columnAutoresizingStyle = .noColumnAutoresizing
        table.allowsColumnReordering = true; table.allowsColumnResizing = true
        table.allowsMultipleSelection = false; table.allowsEmptySelection = true
        table.dataSource = context.coordinator; table.delegate = context.coordinator
        table.target = context.coordinator; table.doubleAction = #selector(Coordinator.openRow(_:))
        table.activate = { [weak coordinator = context.coordinator] in coordinator?.openSelected() }
        for definition in columns {
            let column = NSTableColumn(identifier: NSUserInterfaceItemIdentifier(definition.id))
            column.title = definition.title; column.headerToolTip = definition.title; column.width = definition.width; column.minWidth = definition.minimum
            column.headerCell = DesktopTableHeader(textCell: definition.title)
            column.headerCell.wraps = false; column.headerCell.usesSingleLineMode = true; column.headerCell.lineBreakMode = .byTruncatingTail
            column.sortDescriptorPrototype = NSSortDescriptor(key: definition.id, ascending: true)
            table.addTableColumn(column)
        }
        scroll.documentView = table
        context.coordinator.table = table
        return scroll
    }
    func updateNSView(_ view: NSScrollView, context: Context) {
        guard let table = view.documentView as? NSTableView else { return }
        let coordinator = context.coordinator
        coordinator.parent = self
        let fingerprint = try? JSONSerialization.data(withJSONObject: rows.map(\.values), options: [.sortedKeys])
        coordinator.updating = true
        if fingerprint != coordinator.fingerprint {
            coordinator.fingerprint = fingerprint
            coordinator.sortRows(); table.reloadData()
        }
        let index = coordinator.orderedRows.firstIndex { $0.id == selection }
        let indexes = index.map { IndexSet(integer: $0) } ?? IndexSet()
        if table.selectedRowIndexes != indexes { table.selectRowIndexes(indexes, byExtendingSelection: false) }
        coordinator.updateSelectionColors()
        coordinator.updating = false
        view.backgroundColor = NSColor(EighthClimeTheme.canvas)
    }
    final class Coordinator: NSObject, NSTableViewDataSource, NSTableViewDelegate {
        var parent: DesktopTable
        weak var table: NSTableView?
        var orderedRows: [Record] = []
        var fingerprint: Data?
        var updating = false
        init(_ parent: DesktopTable) { self.parent = parent }
        func sortRows() {
            guard let descriptor = table?.sortDescriptors.first,
                  let definition = parent.columns.first(where: { $0.id == descriptor.key }) else { orderedRows = parent.rows; return }
            // Sorting affects the view only; exported canonical order is unchanged.
            orderedRows = parent.rows.enumerated().sorted { lhs, rhs in
                let result = definition.value(lhs.element).localizedStandardCompare(definition.value(rhs.element))
                if result == .orderedSame { return lhs.offset < rhs.offset }
                return descriptor.ascending ? result == .orderedAscending : result == .orderedDescending
            }.map(\.element)
        }
        func numberOfRows(in tableView: NSTableView) -> Int { orderedRows.count }
        func tableView(_ tableView: NSTableView, viewFor tableColumn: NSTableColumn?, row: Int) -> NSView? {
            guard orderedRows.indices.contains(row), let tableColumn,
                  let definition = parent.columns.first(where: { $0.id == tableColumn.identifier.rawValue }) else { return nil }
            let cell = (tableView.makeView(withIdentifier: tableColumn.identifier, owner: nil) as? DesktopTableCell) ?? DesktopTableCell()
            cell.identifier = tableColumn.identifier
            cell.configure(primary: definition.value(orderedRows[row]), secondary: definition.detail?(orderedRows[row]), monospaced: definition.monospaced, lines: definition.lines, selected: tableView.selectedRowIndexes.contains(row))
            return cell
        }
        func tableView(_ tableView: NSTableView, rowViewForRow row: Int) -> NSTableRowView? { DesktopTableRow() }
        func tableViewSelectionDidChange(_ notification: Notification) {
            guard !updating, let table else { return }
            updateSelectionColors()
            let id = orderedRows.indices.contains(table.selectedRow) ? orderedRows[table.selectedRow].id : nil
            if parent.selection != id { parent.selection = id }
        }
        func tableView(_ tableView: NSTableView, sortDescriptorsDidChange oldDescriptors: [NSSortDescriptor]) {
            let selected = parent.selection
            updating = true; sortRows(); tableView.reloadData()
            if let index = orderedRows.firstIndex(where: { $0.id == selected }) { tableView.selectRowIndexes(IndexSet(integer: index), byExtendingSelection: false) }
            else { tableView.deselectAll(nil) }
            updateSelectionColors(); updating = false
        }
        func updateSelectionColors() {
            guard let table else { return }
            let visible = table.rows(in: table.visibleRect)
            guard visible.location != NSNotFound else { return }
            for row in visible.location..<min(NSMaxRange(visible), orderedRows.count) {
                for column in 0..<table.numberOfColumns {
                    (table.view(atColumn: column, row: row, makeIfNecessary: false) as? DesktopTableCell)?.selected = table.selectedRowIndexes.contains(row)
                }
            }
        }
        @objc func openRow(_ sender: NSTableView) { openSelected() }
        func openSelected() {
            guard let table, orderedRows.indices.contains(table.selectedRow) else { return }
            parent.activate?(orderedRows[table.selectedRow])
        }
    }
}
enum DesktopColumnLayout {
    static func widths(available: CGFloat, minimums: [CGFloat], preferred: [CGFloat]) -> [CGFloat] {
        let slack = max(0, available - minimums.reduce(0,+))
        let weights = zip(minimums,preferred).map { max(1,$0.1 - $0.0) }
        let total = max(1,weights.reduce(0,+))
        return zip(minimums,weights).map { $0.0 + slack * $0.1 / total }
    }
}
private final class DesktopTableScrollView: NSScrollView {
    private var fittedWidth: CGFloat = -1
    override func layout() {
        super.layout()
        guard let table = documentView as? NSTableView else { return }
        let available = contentView.bounds.width
        guard available > 0, abs(available - fittedWidth) > 0.5 else { return }
        fittedWidth = available
        let widths = DesktopColumnLayout.widths(available: available, minimums: table.tableColumns.map(\.minWidth), preferred: table.tableColumns.map(\.width))
        for (column,width) in zip(table.tableColumns,widths) { column.width = width }
        table.setFrameSize(NSSize(width: max(available,widths.reduce(0,+)),height:table.frame.height))
    }
}
private final class DesktopNativeTable: NSTableView {
    var activate: (() -> Void)?
    override func keyDown(with event: NSEvent) {
        if event.keyCode == 36 || event.keyCode == 76 { activate?() } else { super.keyDown(with: event) }
    }
}
private final class DesktopTableRow: NSTableRowView {
    override func drawBackground(in dirtyRect: NSRect) {
        NSColor(EighthClimeTheme.canvas).setFill(); bounds.fill(); separator()
    }
    override func drawSelection(in dirtyRect: NSRect) {
        NSColor(EighthClimeTheme.ink).setFill(); bounds.fill(); separator()
    }
    private func separator() {
        NSColor(EighthClimeTheme.line).setFill()
        NSRect(x:bounds.minX,y:bounds.maxY-1,width:bounds.width,height:1).fill()
    }
    override func viewDidChangeEffectiveAppearance() { super.viewDidChangeEffectiveAppearance(); needsDisplay = true }
}
private final class DesktopTableHeader: NSTableHeaderCell {
    override func draw(withFrame cellFrame: NSRect, in controlView: NSView) {
        NSColor(EighthClimeTheme.panel).setFill(); cellFrame.fill()
        font = NSFont(name: "Aspekta-400", size: 12) ?? .systemFont(ofSize: 12)
        textColor = NSColor(EighthClimeTheme.secondary)
        super.drawInterior(withFrame: cellFrame.insetBy(dx: 24, dy: 3), in: controlView)
        NSColor(EighthClimeTheme.line).setFill()
        NSRect(x: cellFrame.minX, y: cellFrame.maxY - 1, width: cellFrame.width, height: 1).fill()
    }
}
private final class DesktopTableCell: NSTableCellView {
    private let primary = NSTextField(wrappingLabelWithString: "")
    private let secondary = NSTextField(labelWithString: "")
    var selected = false { didSet { updateColors() } }
    override init(frame frameRect: NSRect) {
        super.init(frame: frameRect)
        let stack = NSStackView(views: [primary, secondary]); stack.orientation = .vertical; stack.alignment = .leading; stack.spacing = 3
        stack.translatesAutoresizingMaskIntoConstraints = false; addSubview(stack)
        NSLayoutConstraint.activate([stack.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 24), stack.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -24), stack.centerYAnchor.constraint(equalTo: centerYAnchor), stack.topAnchor.constraint(greaterThanOrEqualTo: topAnchor, constant: 4), stack.bottomAnchor.constraint(lessThanOrEqualTo: bottomAnchor, constant: -4)])
        primary.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        secondary.lineBreakMode = .byTruncatingTail
        secondary.font = NSFont(name: "Aspekta-400", size: 12) ?? .systemFont(ofSize: 12)
        textField = primary
    }
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }
    func configure(primary text: String, secondary detail: String?, monospaced: Bool, lines: Int, selected: Bool) {
        primary.stringValue = text; primary.maximumNumberOfLines = lines; primary.lineBreakMode = .byTruncatingTail
        primary.font = monospaced ? .monospacedSystemFont(ofSize: 12, weight: .regular) : NSFont(name: "Aspekta-400", size: 13) ?? .systemFont(ofSize: 13)
        secondary.stringValue = detail ?? ""; secondary.isHidden = detail?.isEmpty != false
        toolTip = [text, detail].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: "\n")
        self.selected = selected
    }
    private func updateColors() {
        primary.textColor = NSColor(selected ? EighthClimeTheme.onSelection : EighthClimeTheme.ink)
        secondary.textColor = NSColor(selected ? EighthClimeTheme.onSelection.opacity(0.75) : EighthClimeTheme.secondary)
    }
    override func viewDidChangeEffectiveAppearance() { super.viewDidChangeEffectiveAppearance(); updateColors() }
}
