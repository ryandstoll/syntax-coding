import Foundation

@main struct RunMeasurementsTests {
    static func main() {
        precondition(RunMeasurements.duration(402.777) == "6m 43s")
        precondition(RunMeasurements.duration(3103.534993) == "51m 44s")
        precondition(RunMeasurements.duration(38.386) == "38s")
        precondition(RunMeasurements.duration(3661) == "1h 1m 1s")
        precondition(RunMeasurements.duration(59.9) == "1m 0s")
        precondition(RunMeasurements.duration(0) == "0s")
        precondition(RunMeasurements.duration(0.25) == "<1s")
        for value: Any? in [nil,NSNull(),-1,Double.nan,Double.infinity] { precondition(RunMeasurements.duration(value) == "Unavailable") }
        print("Passed readable durations, unit boundaries and unavailable values")
        precondition(RunMeasurements.tokens(1102847) == "1,102,847")
        precondition(RunMeasurements.tokens(364416) == "364,416")
        precondition(RunMeasurements.tokens(25466) == "25,466")
        precondition(RunMeasurements.tokens(19416) == "19,416")
        precondition(RunMeasurements.tokens(0) == "0")
        precondition(RunMeasurements.tokens(NSNull()) == "Unavailable")
        print("Passed comma formatting, reported zero and unavailable token values")
        let full = Record(["attempt_count":72,"input_tokens":["value":1102847,"measured_attempts":72],"cached_input_tokens":["value":0,"measured_attempts":72],"output_tokens":["value":25466,"measured_attempts":72],"reasoning_tokens":["value":19416,"measured_attempts":72]])
        precondition(!RunMeasurements.hasMissingMeasurements(full))
        precondition(!RunMeasurements.isPartial("cached_input_tokens",in:full))
        var values=full.values;values["cached_input_tokens"]=["value":300,"measured_attempts":70]
        let partial=Record(values)
        precondition(RunMeasurements.hasMissingMeasurements(partial))
        precondition(RunMeasurements.isPartial("cached_input_tokens",in:partial))
        precondition(!RunMeasurements.isPartial("input_tokens",in:partial))
        values["reasoning_tokens"]=["value":NSNull(),"measured_attempts":0]
        let missing=Record(values)
        precondition(RunMeasurements.hasMissingMeasurements(missing))
        precondition(!RunMeasurements.isPartial("reasoning_tokens",in:missing))
        precondition(RunMeasurements.tokens(missing.object("reasoning_tokens").values["value"]) == "Unavailable")
        precondition(!RunMeasurements.hasMissingMeasurements(Record(["attempt_count":0])))
        print("Passed complete, partial, missing and not-yet-started measurement coverage")
        precondition(full.object("input_tokens").int("value") == 1102847)
        precondition(full.object("output_tokens").int("value") == 25466)
        print("Passed preservation of raw token totals and subset values")
    }
}
