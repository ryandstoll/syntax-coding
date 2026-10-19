import Foundation
struct Record: Identifiable {
    var values: [String: Any]
    var id: String { string("id").isEmpty ? string("code_key") : string("id") }
    init(_ values: [String: Any] = [:]) { self.values = values }
    func string(_ key: String) -> String { values[key] as? String ?? "" }
    func int(_ key: String) -> Int { (values[key] as? NSNumber)?.intValue ?? 0 }
    func bool(_ key: String) -> Bool { values[key] as? Bool ?? false }
    func records(_ key: String) -> [Record] { (values[key] as? [[String: Any]] ?? []).map(Record.init) }
    func object(_ key: String) -> Record { Record(values[key] as? [String: Any] ?? [:]) }
    var title: String { [string("name"),string("display_name"),string("title")].first(where: { !$0.isEmpty }) ?? id }
}
enum Destination: Hashable {
    case results, transcripts, runs, queue, studio, people, experiments, projects, project(String)
    var title: String {
        switch self { case .results: return "Coding Results"; case .transcripts: return "Transcripts"; case .runs: return "Runs"; case .queue: return "Queue"; case .studio: return "Codebook Studio"; case .people: return "People & organizations"; case .experiments: return "Experiment Bench"; case .projects: return "Projects"; case .project: return "Project" }
    }
}
struct AppSheet: Identifiable {
    enum Kind { case record(String,Record?), importing, run, codebook(Record?), manual(Record), researchField(String,Record?), export }
    var id = UUID(); var kind: Kind
}
struct CodeDraft: Identifiable {
    var id=UUID(); var key=""; var label=""; var definition="";var inclusionRules="";var exclusionRules="";var examples=""
    var payload: [String:Any] { ["key":key,"label":label.isEmpty ? key : label,"definition":definition,"inclusion_rules":inclusionRules,"exclusion_rules":exclusionRules,"examples":examples] }
}
