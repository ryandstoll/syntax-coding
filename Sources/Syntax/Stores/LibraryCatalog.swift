import Foundation

struct LibraryEntry: Codable, Identifiable {
    var id: String { path }
    var path: String
    var name: String
    var kind: String? = nil
    var icon:String { Self.icon(for:kind) }
    var kindLabel:String { Self.label(for:kind) }
    static func icon(for kind:String?)->String { kind=="shared" ? "person.2" : kind=="personal" ? "person.crop.circle" : "externaldrive" }
    static func label(for kind:String?)->String { kind=="shared" ? "Shared library" : kind=="personal" ? "Only you" : kind=="local" ? "On this Mac" : "Saved library" }
}

/// Device preferences only. The library itself remains the research authority.
@MainActor final class LibraryCatalog {
    private let defaults: UserDefaults
    private let isolated: Bool
    init(arguments: [String] = ProcessInfo.processInfo.arguments, defaults: UserDefaults = .standard) {
        isolated = arguments.contains("--library")
        self.defaults = defaults
    }
    var entries: [LibraryEntry] {
        guard !isolated, let data = defaults.data(forKey: "syntax.libraries.v1") else { return [] }
        return (try? JSONDecoder().decode([LibraryEntry].self, from: data)) ?? []
    }
    var selected: URL? {
        guard !isolated, let path = defaults.string(forKey: "syntax.selectedLibrary.v1") else { return nil }
        return URL(fileURLWithPath: path)
    }
    func remember(_ status: Record,kind:String?=nil) {
        guard !isolated else { return }
        let path = status.string("library_path")
        guard !path.isEmpty else { return }
        let original = status.string("original_path")
        let savedKind=kind ?? entries.first { $0.path==path || $0.path==original }?.kind
        var items = entries.filter { $0.path != path && $0.path != original }
        items.append(LibraryEntry(path: path, name: status.string("name"),kind:savedKind))
        if let data = try? JSONEncoder().encode(items),data != defaults.data(forKey:"syntax.libraries.v1") { defaults.set(data, forKey: "syntax.libraries.v1") }
        defaults.set(path, forKey: "syntax.selectedLibrary.v1")
    }
    static var defaultLibrary: URL {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Syntax/Libraries/Research.syntaxlibrary")
    }
}
