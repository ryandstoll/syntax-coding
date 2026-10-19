import Foundation

/// Presentation only: raw seconds and token measurements remain unchanged.
enum RunMeasurements {
    static let tokenKeys = ["input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens"]
    static func duration(_ value: Any?) -> String {
        guard let number = value as? NSNumber else { return "Unavailable" }
        let seconds = number.doubleValue
        guard seconds.isFinite, seconds >= 0, seconds < Double(Int.max) else { return "Unavailable" }
        if seconds > 0 && seconds < 1 { return "<1s" }
        let rounded = Int(seconds.rounded())
        let hours = rounded / 3600, minutes = (rounded % 3600) / 60, remainder = rounded % 60
        if hours > 0 { return "\(hours)h \(minutes)m \(remainder)s" }
        if minutes > 0 { return "\(minutes)m \(remainder)s" }
        return "\(remainder)s"
    }
    static func tokens(_ value: Any?) -> String {
        guard let number = value as? NSNumber, number.doubleValue.isFinite, number.doubleValue >= 0 else { return "Unavailable" }
        let formatter = NumberFormatter()
        formatter.locale = Locale(identifier: "en_US")
        formatter.numberStyle = .decimal
        formatter.maximumFractionDigits = 0
        return formatter.string(from: number) ?? "Unavailable"
    }
    static func isPartial(_ key: String, in usage: Record) -> Bool {
        tokens(usage.object(key).values["value"]) != "Unavailable"
            && usage.int("attempt_count") > usage.object(key).int("measured_attempts")
    }
    static func hasMissingMeasurements(_ usage: Record) -> Bool {
        usage.int("attempt_count") > 0 && tokenKeys.contains {
            tokens(usage.object($0).values["value"]) == "Unavailable" || isPartial($0, in: usage)
        }
    }
}
