import Foundation
@main struct LibraryCatalogChecks {
    @MainActor static func main() {
        let domain="Syntax.LibraryCatalog.Tests."+UUID().uuidString
        let defaults=UserDefaults(suiteName:domain)!
        defer { defaults.removePersistentDomain(forName:domain) }
        let catalog=LibraryCatalog(arguments:[],defaults:defaults)
        precondition(catalog.selected==nil && catalog.entries.isEmpty)
        catalog.remember(Record(["library_path":"/first.syntaxlibrary","name":"First"]))
        catalog.remember(Record(["library_path":"/second.syntaxlibrary","name":"Second"]))
        precondition(catalog.entries.count==2 && catalog.selected?.path=="/second.syntaxlibrary")
        catalog.remember(Record(["library_path":"/moved.syntaxlibrary","original_path":"/second.syntaxlibrary","name":"Second moved"]))
        precondition(catalog.entries.count==2 && !catalog.entries.contains{$0.path=="/second.syntaxlibrary"})
        let reloaded=LibraryCatalog(arguments:[],defaults:defaults)
        precondition(reloaded.selected?.path=="/moved.syntaxlibrary")
        // Older saved catalogs have no kind field. Loading and renaming must
        // preserve selection; refreshing a name cannot erase a known kind.
        let legacyData=Data(#"[{"path":"/legacy.syntaxlibrary","name":"Legacy"}]"#.utf8)
        defaults.set(legacyData,forKey:"syntax.libraries.v1")
        precondition(catalog.entries.first?.kind==nil)
        catalog.remember(Record(["library_path":"/legacy.syntaxlibrary","name":"Legacy shared"]),kind:"shared")
        catalog.remember(Record(["library_path":"/legacy.syntaxlibrary","name":"Renamed"]));precondition(catalog.entries.first?.kind=="shared")
        catalog.remember(Record(["library_path":"/relocated.syntaxlibrary","original_path":"/legacy.syntaxlibrary","name":"Relocated"]));precondition(catalog.entries.first?.kind=="shared")
        catalog.remember(Record(["library_path":"/relocated.syntaxlibrary","name":"Personal"]),kind:"personal");precondition(catalog.entries.first?.kind=="personal")
        let preservedSelection=catalog.selected?.path
        let fixture=LibraryCatalog(arguments:["--library","/fixture.syntaxlibrary"],defaults:defaults)
        fixture.remember(Record(["library_path":"/fixture.syntaxlibrary","name":"Fixture"]))
        precondition(fixture.entries.isEmpty && fixture.selected==nil && reloaded.selected?.path==preservedSelection)
        print("Library catalog checks passed: persist, switch, relocate, reload, legacy metadata, type preservation, isolated QA.")
    }
}
