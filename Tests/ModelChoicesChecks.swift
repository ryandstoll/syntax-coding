import Foundation
@main struct ModelChoicesChecks {
    static func main() {
        let rows=[Record(["id":"known","reasoning":["low","high","high"]]),Record(["id":"known"]),Record(["id":"second","reasoning":[]])]
        precondition(ModelChoices.identifiers(rows)==["known","second"])
        precondition(ModelChoices.reasoning("known",rows:rows)==["low","high"])
        // Discovery must never coerce an existing/custom model or reasoning value.
        precondition(ModelChoices.choice("new-unlisted-model",available:ModelChoices.identifiers(rows),custom:false)==ModelChoices.custom)
        precondition(ModelChoices.choice("known",available:ModelChoices.identifiers(rows),custom:true)==ModelChoices.custom)
        precondition(ModelChoices.choice("known",available:ModelChoices.identifiers(rows),custom:false)=="known")
        precondition(ModelChoices.choice("ultra",available:ModelChoices.reasoning("known",rows:rows),custom:false)==ModelChoices.custom)
        precondition(ModelChoices.choice("high",available:[],custom:false)==ModelChoices.custom)
        precondition(ModelChoices.reasoning("second",rows:rows).isEmpty)
        print("Model choice checks passed: discovery deduplication and preservation of unknown/custom values and reasoning.")
    }
}
