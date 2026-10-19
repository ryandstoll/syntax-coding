import SwiftUI
import EighthClimeDesign

struct RunSummaryView: View {
    let summary: Record
    let runState: String
    let showFailures: () -> Void
    private var total: Int { summary.int("total_assessments") }
    private var finished: Bool { ["completed","completed_with_failures"].contains(runState) }
    var body: some View {
        VStack(alignment:.leading,spacing:22) {
            HStack(alignment:.top,spacing:20) {
                metric("Total assessments",total)
                metric("Assessments with codes",summary.int("assessments_with_codes"))
                metric("Total assignments",summary.int("total_assignments"))
            }
            if !finished {
                VStack(alignment:.leading,spacing:10) {
                    HStack(alignment:.firstTextBaseline,spacing:14) {
                        Text("\(summary.int("completed")) of \(total) completed").monospacedDigit()
                        Spacer(minLength:0)
                        Text("\(summary.int("active")) active · \(summary.int("pending")) pending").foregroundStyle(EighthClimeTheme.secondary).monospacedDigit()
                        if summary.int("failed") > 0 { failureButton }
                        else { Text("0 failed").foregroundStyle(EighthClimeTheme.secondary) }
                    }.font(EighthClimeType.caption)
                    ProgressView(value:Double(summary.int("completed")),total:Double(max(1,total)))
                }
            } else if summary.int("failed") > 0 { failureButton }
        }
    }
    private func metric(_ title:String,_ number:Int) -> some View {
        VStack(alignment:.leading,spacing:7) {
            Text(RunMeasurements.tokens(number)).font(EighthClimeType.heading(28)).monospacedDigit()
            Text(title).font(EighthClimeType.body(13)).foregroundStyle(EighthClimeTheme.secondary)
        }.frame(maxWidth:.infinity,alignment:.leading)
    }
    private var failureButton: some View {
        Button("\(summary.int("failed")) failed or invalid",action:showFailures).buttonStyle(.plain).foregroundStyle(EighthClimeTheme.danger).underline().help("Show assessments with request or output-validation failures")
    }
}
