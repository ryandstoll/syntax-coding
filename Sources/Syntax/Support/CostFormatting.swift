import Foundation

enum CostFormatting {
    static func money(_ value: String, precise: Bool = false) -> String {
        guard let number = Decimal(string: value, locale: Locale(identifier: "en_US_POSIX")), number >= 0 else { return "Unavailable" }
        let formatter = NumberFormatter()
        formatter.locale = Locale(identifier: "en_US")
        formatter.numberStyle = .currency
        formatter.currencyCode = "USD"
        formatter.minimumFractionDigits = 2
        formatter.maximumFractionDigits = precise ? 6 : 2
        if number > 0 && number < Decimal(string: "0.01")! && !precise { return "<$0.01" }
        return formatter.string(from: NSDecimalNumber(decimal: number)) ?? "Unavailable"
    }
    static func amount(_ record: Record, precise: Bool = false) -> String {
        let low = record.string("low"), high = record.string("high")
        guard !low.isEmpty, !high.isEmpty else { return "Unavailable" }
        let range = Decimal(string: low) != Decimal(string: high)
        let text = range ? money(low, precise: true) + "–" + money(high, precise: true) : money(low, precise: precise)
        return text + (record.bool("partial") ? " (partial)" : "")
    }
    static func date(_ value: String) -> String {
        let parser = ISO8601DateFormatter(); parser.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        guard let date = parser.date(from: value) else { return value.isEmpty ? "Unavailable" : value }
        let formatter = DateFormatter(); formatter.dateStyle = .medium; formatter.timeStyle = .short
        return formatter.string(from: date)
    }
}
