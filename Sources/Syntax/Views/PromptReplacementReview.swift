import SwiftUI
import EighthClimeDesign

struct PromptReplacementReview: View {
    @Environment(\.dismiss) private var dismiss
    let current: String
    let replacement: String
    let replace: () -> Void

    var body: some View {
        EighthClimeSheet("Replace the draft prompt?", subtitle: "This replaces the complete draft. Custom instructions outside the code definitions are not carried over.") {
            HStack(spacing: 0) {
                promptPane("Current draft", text: current)
                Divider()
                promptPane("Replacement preview", text: replacement)
            }
        } footer: {
            Text("The saved version stays unchanged.").foregroundStyle(.secondary)
            Spacer()
            Button("Keep current prompt") { dismiss() }.keyboardShortcut(.cancelAction)
            Button("Replace draft prompt") { replace(); dismiss() }
                .buttonStyle(EighthClimeButtonStyle(.primary))
        }
        .frame(width: 930, height: 650)
    }

    private func promptPane(_ title: String, text: String) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(title).font(EighthClimeType.label())
            ScrollView {
                Text(text.isEmpty ? "No prompt yet." : text)
                    .font(.system(size: 12, design: .monospaced))
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .topLeading)
            }
        }.padding(20).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }
}
