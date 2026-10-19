import Foundation
@main struct RunPresentationTests {
    static func main() {
        let now=RunPresentation.date("2026-10-17T05:02:00.000Z")!
        let active=Record(["id":"a","kind":"participant","state":"running","started_at":"2026-10-17T05:01:00.000Z"])
        let done=Record(["id":"b","kind":"participant","state":"valid","started_at":"2026-10-17T05:00:00.000Z","finished_at":"2026-10-17T05:00:30.000Z","duration_seconds":30])
        let smoke=Record(["id":"s","kind":"smoke","state":"valid","started_at":"2026-10-17T04:59:00.000Z","finished_at":"2026-10-17T04:59:10.000Z","duration_seconds":10])
        precondition(RunPresentation.observedMaximum([done,active,smoke])==1)
        precondition(RunPresentation.observedMaximum([active,active])==2)
        let live=RunPresentation.timing(attempts:[done,active,smoke],runState:"running",now:now)
        precondition(live.int("participant_wall_seconds")==120);precondition(live.int("sum_participant_attempt_seconds")==90);precondition(live.int("smoke_wall_seconds")==10);precondition(!live.bool("combined_partial"))
        let later=RunPresentation.timing(attempts:[done,active,smoke],runState:"running",now:now.addingTimeInterval(15))
        precondition(later.int("participant_wall_seconds")==135);precondition(later.int("sum_participant_attempt_seconds")==105)
        for state in ["paused","blocked","cancelled","completed"] {
            let stopped=RunPresentation.timing(attempts:[done,smoke],runState:state,now:now.addingTimeInterval(500))
            precondition(stopped.int("participant_wall_seconds")==30);precondition(stopped.int("sum_participant_attempt_seconds")==30)
        }
        let unreported=Record(["id":"m","kind":"participant","state":"request_failed","started_at":"2026-10-17T05:00:00.000Z","finished_at":"2026-10-17T05:00:30.000Z"])
        let missing=RunPresentation.timing(attempts:[unreported],runState:"completed",now:now)
        precondition(missing.values["sum_participant_attempt_seconds"] is NSNull);precondition(missing.bool("combined_partial"))
        precondition(RunPresentation.timing(attempts:[],runState:"queued",now:now).values["participant_wall_seconds"] is NSNull)
        let tasks=[Record(["id":"1","status":"Valid","participant":"P1","session_title":"Session 03","block_label":"B002","dimension_key":"LOC"]),Record(["id":"2","status":"Request Failed","participant":"P2","session_title":"Session 04","block_label":"B002","dimension_key":"OTHER"]),Record(["id":"3","status":"Validation Failed","participant":"P2","block_label":"B004"]) ]
        precondition(RunPresentation.filtered(tasks,status:"Completed",query:"").map(\.id)==["1"])
        precondition(RunPresentation.filtered(tasks,status:"Failed or invalid",query:"").map(\.id)==["2","3"])
        precondition(RunPresentation.filtered(tasks,status:"All statuses",query:"loc").map(\.id)==["1"])
        precondition(RunPresentation.filtered(tasks,status:"All statuses",query:"B002").map(\.id)==["1","2"])
        precondition(RunPresentation.status("Valid")=="Completed");precondition(RunPresentation.status("Validation Failed")=="Invalid response")
        print("Passed live clocks, frozen completion/paused clocks, missing timing, and multi-dimension status/search checks")
    }
}
