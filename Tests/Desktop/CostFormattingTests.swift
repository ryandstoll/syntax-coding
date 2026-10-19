import Foundation
@main struct CostFormattingTests {
    static func main() {
        check(CostFormatting.money("1102.84") == "$1,102.84", "USD grouping")
        check(CostFormatting.money("0.0025", precise:true) == "$0.0025", "small published rates")
        check(CostFormatting.money("0.001") == "<$0.01", "small estimates")
        check(CostFormatting.money("0") == "$0.00", "reported zero")
        check(CostFormatting.money("-1") == "Unavailable", "invalid amount")
        check(CostFormatting.amount(Record()) == "Unavailable", "missing amount")
        check(CostFormatting.amount(Record(["low":"1.001","high":"1.009"])) == "$1.001–$1.009", "ranges preserve uncertainty")
        check(CostFormatting.amount(Record(["low":"1.7679636","high":"1.7679636","partial":true])) == "$1.77 (partial)", "partial estimate")
        check(CostFormatting.date("2026-10-17T04:00:00.000Z").contains("2026"), "checked date")
        print("9 cost-formatting checks passed")
    }
    static func check(_ condition: @autoclosure () -> Bool, _ title: String) { precondition(condition(),title) }
}
