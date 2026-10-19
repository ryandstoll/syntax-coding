import SwiftUI
import EighthClimeDesign

struct RunProcessingView: View {
    let detail: Record
    var body: some View {
        let run = detail.object("run")
        VStack(alignment:.leading,spacing:20) {
            Text("Processing").font(EighthClimeType.heading(17))
            if run.string("execution_mode")=="manual" {
                Text("Manual coding").foregroundStyle(EighthClimeTheme.secondary)
            } else {
                HStack(spacing:28) {
                    HStack(spacing:8) { Text("Shared concurrency").foregroundStyle(EighthClimeTheme.secondary); Text(String(run.int("concurrency"))) }
                    HStack(spacing:8) { Text("Observed maximum").foregroundStyle(EighthClimeTheme.secondary); Text(RunMeasurements.tokens(RunPresentation.observedMaximum(detail.records("attempts")) as Any? ?? detail.object("manifest").values["observed_maximum_concurrency"])) }
                }.font(EighthClimeType.caption).monospacedDigit()
                TimelineView(.periodic(from:.now,by:1)) { context in
                    let timing = RunPresentation.timing(attempts:detail.records("attempts"),runState:run.string("state"),now:run.bool("is_local") ? context.date : (RunPresentation.date(detail.string("last_received_at")) ?? context.date))
                    HStack(alignment:.top,spacing:36) {
                        VStack(alignment:.leading,spacing:0) {
                            Text("Coding elapsed time").font(EighthClimeType.label(13)).foregroundStyle(EighthClimeTheme.secondary).frame(height:28)
                            Text(RunMeasurements.duration(timing.values["participant_wall_seconds"])).font(EighthClimeType.heading(28)).monospacedDigit().padding(.top,8).padding(.bottom,15)
                            timeRow("Combined request time"+(timing.bool("combined_partial") ? " (partial)":""),timing.values["sum_participant_attempt_seconds"])
                                .help("Sum of request durations. Concurrent requests overlap, so this can exceed coding elapsed time.")
                            timeRow("Connection checks",timing.values["smoke_wall_seconds"])
                        }.frame(maxWidth:.infinity,alignment:.leading)
                        RunCostView(detail:detail).id(run.id).frame(maxWidth:.infinity,alignment:.leading)
                    }
                }
                RunUsageView(manifest:detail.object("manifest"))
            }
        }.font(EighthClimeType.body(13))
    }
    private func timeRow(_ title:String,_ value:Any?) -> some View {
        HStack(alignment:.firstTextBaseline,spacing:12) { Text(title).foregroundStyle(EighthClimeTheme.secondary);Spacer(minLength:4);Text(RunMeasurements.duration(value)).monospacedDigit() }.padding(.vertical,5)
    }
}
