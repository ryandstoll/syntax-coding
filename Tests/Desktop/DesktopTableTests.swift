import AppKit
import SwiftUI

@main @MainActor struct DesktopTableTests {
    static func main() {
        let tests=DesktopTableTests()
        tests.testUnsortedTablePreservesCanonicalOrder()
        tests.testNaturalSortAndStableTiesDoNotMutateSourceOrder()
        tests.testSelectionFollowsRecordIdentityAfterSort()
        tests.testChangedRowsUseCurrentValuesAndMissingSortKeyFallsBack()
        tests.testSelectionClearsWhenNativeTableDeselects()
        tests.testColumnsFitWithoutViolatingMinimumWidths()
        print("Passed 6 desktop table regression checks")
    }
    private func checkEqual<T:Equatable>(_ actual:T,_ expected:T) { precondition(actual == expected,"Expected \(expected); received \(actual)") }
    private let rows = [Record(["id":"a","name":"Session 10"]),Record(["id":"b","name":"Session 2"]),Record(["id":"c","name":"Session 2"])]
    private var columns:[DesktopTableColumn] { [DesktopTableColumn(id:"name",title:"Name",value:{$0.title})] }

    func testUnsortedTablePreservesCanonicalOrder() {
        let coordinator=DesktopTable.Coordinator(DesktopTable(rows:rows,selection:.constant(nil),columns:columns))
        coordinator.sortRows()
        checkEqual(coordinator.orderedRows.map(\.id),["a","b","c"])
    }
    func testNaturalSortAndStableTiesDoNotMutateSourceOrder() {
        let table=NSTableView()
        table.sortDescriptors=[NSSortDescriptor(key:"name",ascending:true)]
        let coordinator=DesktopTable.Coordinator(DesktopTable(rows:rows,selection:.constant(nil),columns:columns))
        coordinator.table=table;coordinator.sortRows()
        checkEqual(coordinator.orderedRows.map(\.id),["b","c","a"])
        checkEqual(coordinator.parent.rows.map(\.id),["a","b","c"])
        table.sortDescriptors=[NSSortDescriptor(key:"name",ascending:false)];coordinator.sortRows()
        checkEqual(coordinator.orderedRows.map(\.id),["a","b","c"])
    }
    func testSelectionFollowsRecordIdentityAfterSort() {
        var selection:String?="a"
        let parent=DesktopTable(rows:rows,selection:Binding(get:{selection},set:{selection=$0}),columns:columns)
        let coordinator=DesktopTable.Coordinator(parent)
        let table=NSTableView();coordinator.table=table;table.dataSource=coordinator
        coordinator.sortRows();table.reloadData();table.selectRowIndexes(IndexSet(integer:0),byExtendingSelection:false)
        table.sortDescriptors=[NSSortDescriptor(key:"name",ascending:true)]
        coordinator.tableView(table,sortDescriptorsDidChange:[])
        checkEqual(selection,"a")
        checkEqual(table.selectedRow,2)
    }
    func testChangedRowsUseCurrentValuesAndMissingSortKeyFallsBack() {
        let coordinator=DesktopTable.Coordinator(DesktopTable(rows:rows,selection:.constant(nil),columns:columns))
        let table=NSTableView();coordinator.table=table
        table.sortDescriptors=[NSSortDescriptor(key:"name",ascending:true)]
        coordinator.sortRows()
        coordinator.parent=DesktopTable(rows:[Record(["id":"d","name":"Session 1"])],selection:.constant(nil),columns:columns)
        coordinator.sortRows();checkEqual(coordinator.orderedRows.map(\.id),["d"])
        table.sortDescriptors=[NSSortDescriptor(key:"removed",ascending:true)]
        coordinator.sortRows();checkEqual(coordinator.orderedRows.map(\.id),["d"])
    }
    func testSelectionClearsWhenNativeTableDeselects() {
        var selection:String?="a"
        let coordinator=DesktopTable.Coordinator(DesktopTable(rows:rows,selection:Binding(get:{selection},set:{selection=$0}),columns:columns))
        let table=NSTableView();coordinator.table=table;table.dataSource=coordinator
        coordinator.sortRows();table.reloadData();table.deselectAll(nil)
        coordinator.tableViewSelectionDidChange(Notification(name:NSTableView.selectionDidChangeNotification))
        precondition(selection == nil,"Selection must clear when the native table deselects")
    }
    func testColumnsFitWithoutViolatingMinimumWidths() {
        let minimums:[CGFloat]=[180,70,220,180]
        let preferred:[CGFloat]=[220,145,400,220]
        let fitted=DesktopColumnLayout.widths(available:794,minimums:minimums,preferred:preferred)
        precondition(abs(fitted.reduce(0,+)-794)<0.01)
        precondition(zip(fitted,minimums).allSatisfy { $0.0 >= $0.1 })
        let narrow=DesktopColumnLayout.widths(available:480,minimums:minimums,preferred:preferred)
        checkEqual(narrow,minimums)
    }

}
