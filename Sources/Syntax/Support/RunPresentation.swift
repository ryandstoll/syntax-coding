import Foundation

enum RunPresentation {
    static let liveStates: Set<String> = ["queued", "preflight", "running", "pausing", "cancelling"]
    static func status(_ value: String) -> String {
        ["Valid":"Completed", "Request Failed":"Request failed", "Validation Failed":"Invalid response", "valid":"Completed", "request_failed":"Request failed", "validation_failed":"Invalid response", "running":"Running", "dispatched":"Starting", "interrupted":"Interrupted"][value] ?? value
    }
    static func state(_ value: String) -> String {
        ["completed_with_failures":"Completed with issues", "preflight":"Checking connection", "pausing":"Pausing", "cancelling":"Cancelling", "draft":"Awaiting manual coding"][value] ?? value.replacingOccurrences(of:"_",with:" ").capitalized
    }
    static func filtered(_ tasks: [Record], status: String, query: String) -> [Record] {
        tasks.filter { task in
            let matches = status == "All statuses" || (status == "Failed or invalid" ? ["Request Failed","Validation Failed"].contains(task.string("status")) : self.status(task.string("status")) == status)
            let text = ["participant","session_title","transcript_title","dimension_key","dimension_name","block_label"].map { task.string($0) }.joined(separator:" ")
            return matches && (query.isEmpty || text.localizedCaseInsensitiveContains(query))
        }
    }
    static func date(_ text: String) -> Date? {
        let formatter = ISO8601DateFormatter(); formatter.formatOptions = [.withInternetDateTime,.withFractionalSeconds]
        if let value = formatter.date(from:text) { return value }
        formatter.formatOptions = [.withInternetDateTime]; return formatter.date(from:text)
    }
    static func requestTime(_ attempt: Record, now: Date, runState: String) -> Double? {
        if liveStates.contains(runState), ["running","dispatched"].contains(attempt.string("state")), attempt.string("finished_at").isEmpty, let start = date(attempt.string("started_at")) {
            return max(0,now.timeIntervalSince(start))
        }
        return (attempt.values["duration_seconds"] as? NSNumber)?.doubleValue
    }
    static func observedMaximum(_ attempts:[Record]) -> Int? {
        let participants=attempts.filter{$0.string("kind")=="participant"}
        guard !participants.isEmpty else { return nil }
        var points:[(Date,Int)]=[]
        for attempt in participants {
            if let start=date(attempt.string("started_at")) { points.append((start,1)) }
            if let finish=date(attempt.string("finished_at")) { points.append((finish,-1)) }
        }
        points.sort { $0.0 == $1.0 ? $0.1 < $1.1 : $0.0 < $1.0 }
        var active=0,maximum=0
        for point in points { active+=point.1;maximum=max(maximum,active) }
        return maximum
    }
    static func timing(attempts: [Record], runState: String, now: Date) -> Record {
        func wall(_ kind: String) -> Double? {
            let values = attempts.filter { $0.string("kind")==kind }
            guard let start = values.compactMap({date($0.string("started_at"))}).min() else { return nil }
            let live = kind == "participant" ? ["running","pausing","cancelling"].contains(runState) : liveStates.contains(runState) && values.contains { $0.string("finished_at").isEmpty && ["running","dispatched"].contains($0.string("state")) }
            let end = live ? now : values.compactMap { date($0.string("finished_at")) }.max()
            return end.map { max(0,$0.timeIntervalSince(start)) }
        }
        let participants = attempts.filter { $0.string("kind")=="participant" }
        let durations = participants.compactMap { requestTime($0,now:now,runState:runState) }
        return Record(["participant_wall_seconds":wall("participant") as Any? ?? NSNull(), "smoke_wall_seconds":wall("smoke") as Any? ?? NSNull(), "sum_participant_attempt_seconds":durations.isEmpty ? NSNull() : NSNumber(value:durations.reduce(0,+)), "combined_partial":durations.count < participants.count])
    }
}
