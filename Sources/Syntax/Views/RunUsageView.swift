import SwiftUI
import EighthClimeDesign

/// Compact aligned rows use the same rules and typography as library views.
struct RunUsageView: View {
    let manifest: Record
    private let metrics = [("Total input", "input_tokens"), ("Total cached", "cached_input_tokens"), ("Total output", "output_tokens"), ("Total reasoning", "reasoning_tokens")]
    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            Grid(alignment: .leading, horizontalSpacing: 24, verticalSpacing: 0) {
                GridRow {
                    Text("Tokens").frame(maxWidth: .infinity, alignment: .leading)
                    Text("Coding").frame(minWidth: 110, maxWidth: .infinity, alignment: .trailing)
                    Text("Connection checks").frame(minWidth: 140, maxWidth: .infinity, alignment: .trailing)
                }.font(EighthClimeType.label(13)).padding(.bottom, 10)
                ForEach(metrics, id: \.1) { title, key in
                    EighthClimeRule().gridCellUnsizedAxes(.horizontal)
                    GridRow {
                        Text(title).foregroundStyle(EighthClimeTheme.secondary)
                        token(key, manifest.object("participant_usage")).frame(maxWidth: .infinity, alignment: .trailing)
                        token(key, manifest.object("smoke_usage")).frame(maxWidth: .infinity, alignment: .trailing)
                    }.padding(.vertical, 9)
                }
            }.font(EighthClimeType.body(13))
            if RunMeasurements.hasMissingMeasurements(manifest.object("participant_usage")) || RunMeasurements.hasMissingMeasurements(manifest.object("smoke_usage")) {
                Text("Some token measurements were not reported. Partial values include only requests with reported usage.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
            }
        }
    }
    private func token(_ key: String, _ usage: Record) -> some View {
        Text(RunMeasurements.tokens(usage.object(key).values["value"]) + (RunMeasurements.isPartial(key, in: usage) ? " (partial)" : "")).monospacedDigit()
    }
}
