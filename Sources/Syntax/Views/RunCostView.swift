import SwiftUI
import EighthClimeDesign

struct RunCostView: View {
    @EnvironmentObject var store: AppStore
    let detail: Record
    @State private var calculated: Record?
    @State private var estimating = false
    @State private var showingDetails = false
    @State private var error = ""
    private var estimate: Record { calculated ?? detail.object("cost_estimate") }
    var body: some View {
        VStack(alignment:.leading,spacing:0) {
            HStack(spacing:10) {
                Text("Estimated API cost").font(EighthClimeType.label(13)).foregroundStyle(EighthClimeTheme.secondary)
                if !estimate.id.isEmpty { Button("Details…") { showingDetails = true }.controlSize(.small) }
            }.frame(height:28)
            if estimate.id.isEmpty {
                Button(estimating ? "Estimating…" : "Estimate using current prices") { calculate() }.disabled(estimating).padding(.top,12)
                Text("Uses the saved current price table for this earlier run.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary).padding(.top,8)
            } else {
                Text(CostFormatting.amount(estimate.object("overall"))).font(EighthClimeType.heading(28)).monospacedDigit().padding(.top,8).padding(.bottom,15)
                    .help("Overall estimate, calculated from unrounded request estimates")
                costRow("Coding", "coding")
                costRow("Connection checks", "connection_checks")
                if estimate.object("overall").bool("partial") {
                    Text("Some requests have no usable usage or published price.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary).padding(.top,10)
                }
            }
            if !error.isEmpty { Text(error).foregroundStyle(EighthClimeTheme.danger).padding(.top,10) }
        }.font(EighthClimeType.body(13))
        .onChange(of:detail.object("cost_estimate").id) { _,id in if !id.isEmpty { calculated=nil } }
        .sheet(isPresented:$showingDetails) { CostDetailsView(estimate:estimate,folder:detail.string("folder")) }
    }
    private func costRow(_ title:String,_ key:String) -> some View {
        HStack(alignment:.firstTextBaseline,spacing:12) { Text(title).foregroundStyle(EighthClimeTheme.secondary);Spacer(minLength:4);Text(CostFormatting.amount(estimate.object(key))).monospacedDigit() }.padding(.vertical,5)
    }
    private func calculate() {
        estimating = true; error = ""
        Task {
            defer { estimating = false }
            do { calculated = try await store.call("estimate_run", ["id": detail.object("run").id]); await store.refresh() }
            catch { self.error = error.localizedDescription }
        }
    }
}

private struct CostDetailsView: View {
    @EnvironmentObject var store: AppStore
    @Environment(\.dismiss) private var dismiss
    let estimate: Record
    let folder: String
    var body: some View {
        EighthClimeSheet("API-equivalent cost", subtitle: "An estimate for comparison. This is not a ChatGPT charge.") {
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    HStack { Text("Coding"); Spacer(); Text(CostFormatting.amount(estimate.object("coding"), precise: true)).monospacedDigit() }
                    HStack { Text("Connection checks"); Spacer(); Text(CostFormatting.amount(estimate.object("connection_checks"), precise: true)).monospacedDigit() }
                    HStack { Text("Overall"); Spacer(); Text(CostFormatting.amount(estimate.object("overall"), precise: true)).monospacedDigit() }
                    EighthClimeRule()
                    Text("Pricing checked " + CostFormatting.date(estimate.object("pricing").string("checked_at")))
                    Text((estimate.bool("provisional") ? "Calculated " : "Estimate saved ") + CostFormatting.date(estimate.string("created_at"))).foregroundStyle(EighthClimeTheme.secondary)
                    if estimate.object("basis").bool("retrospective") {
                        Text("This earlier run was estimated using prices checked on the date above, rather than prices from its coding date.").foregroundStyle(EighthClimeTheme.secondary)
                    }
                    Link("OpenAI pricing source", destination: URL(string: "https://developers.openai.com/api/docs/pricing")!)
                    Text("Pricing version: " + estimate.object("pricing").id).font(EighthClimeType.caption).textSelection(.enabled)
                    EighthClimeRule()
                    Text("Basis & assumptions").font(EighthClimeType.label(13))
                    ForEach(estimate.object("basis").values["assumptions"] as? [String] ?? [], id: \.self) { Text($0).foregroundStyle(EighthClimeTheme.secondary) }
                    let issues = Array(Set(estimate.records("attempts").map { $0.object("quote").string("issue") }.filter { !$0.isEmpty })).sorted()
                    if !issues.isEmpty {
                        EighthClimeRule()
                        Text("Measurement limits").font(EighthClimeType.label(13))
                        ForEach(issues, id: \.self) { Text($0).foregroundStyle(EighthClimeTheme.secondary) }
                    }
                    Text("Saved details contain the rate snapshot, each request’s usage and estimate, and source hashes. They are also included with coding exports.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
                }.padding(24)
            }
        } footer: {
            Button("Show saved estimate") { store.browseFolder(estimate.bool("provisional") ? folder : folder + "/Cost Estimates") }
            Spacer()
            Button("Done") { dismiss() }.keyboardShortcut(.defaultAction)
        }.frame(width: 660, height: 640)
    }
}
