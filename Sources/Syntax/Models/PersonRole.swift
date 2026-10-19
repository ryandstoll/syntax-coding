import Foundation

/// Current directory role. Session/speaker roles remain attached to their source revision.
enum PersonRole {
    static let values = ["participant", "guide"]
    static func title(_ role: String) -> String { values.contains(role) ? role.capitalized : "Choose role" }
    static func choices(_ people: [Record], role: String, selected: String = "") -> [Record] {
        people.filter { !values.contains(role) || $0.string("role") == role || $0.id == selected }
    }
}
