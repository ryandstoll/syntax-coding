import AppKit
import UniformTypeIdentifiers
import SwiftUI
import EighthClimeDesign

struct PricingSettingsView: View {
    @EnvironmentObject var store: AppStore
    @State private var catalog = Record()
    @State private var refreshing = false
    @State private var feedback = ""
    @State private var failed = false
    @State private var query = ""
    private var rates: [Record] { catalog.records("rates").filter { query.isEmpty || $0.id.localizedCaseInsensitiveContains(query) } }
    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Text("Published model rates").font(EighthClimeType.label(13))
                Spacer()
                if refreshing { ProgressView().controlSize(.small) }
                Button("Refresh prices") { refresh() }.disabled(refreshing)
            }
            Text("Standard API · Global processing · USD per 1M tokens").foregroundStyle(EighthClimeTheme.secondary)
            Text("Checked " + CostFormatting.date(catalog.string("checked_at"))).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
            TextField("Find model price", text: $query).textFieldStyle(.roundedBorder).frame(width: 240)
            ScrollView {
                LazyVStack(spacing: 0, pinnedViews: [.sectionHeaders]) {
                    Section {
                        ForEach(rates) { rate in
                            priceRow(model: rate.id, context: "≤272,000", numbers: numbers(rate.object("short"))).padding(.vertical, 9)
                            if !rate.object("long").values.isEmpty {
                                priceRow(model: "", context: ">272,000", numbers: numbers(rate.object("long"))).padding(.bottom, 9).foregroundStyle(EighthClimeTheme.secondary)
                            }
                            EighthClimeRule()
                        }
                        if rates.isEmpty { Text(catalog.id.isEmpty ? "Loading saved prices…" : "No published price matches this model.").padding(16).foregroundStyle(EighthClimeTheme.secondary) }
                    } header: {
                        VStack(spacing: 0) {
                            priceRow(model: "Model", context: "Input length", numbers: ["Input", "Cached", "Cache write", "Output"]).font(EighthClimeType.label(12)).padding(.vertical, 8)
                            EighthClimeRule()
                        }.background(EighthClimeTheme.canvas)
                    }
                }
            }.frame(minHeight:220,maxHeight:.infinity)
            if !feedback.isEmpty { Text(feedback).font(EighthClimeType.caption).foregroundStyle(failed ? EighthClimeTheme.danger : EighthClimeTheme.secondary) }
            Text("Long-context rates apply to the whole request. A dash means no separate rate is published. New runs retain this pricing version; refreshing affects future runs. Model access is checked separately through ChatGPT.").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
            HStack { Link("OpenAI pricing source", destination: URL(string: "https://developers.openai.com/api/docs/pricing")!); Spacer(); Button("Export price table…") { export() }.disabled(catalog.id.isEmpty) }
            Text("Pricing version: " + catalog.id).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary).textSelection(.enabled)
        }.font(EighthClimeType.body(13))
        .task { do { catalog = try await store.call("pricing_catalog") } catch { feedback = error.localizedDescription; failed = true } }
    }
    private func numbers(_ rate: Record) -> [String] { ["input", "cached", "write", "output"].map { rate.string($0).isEmpty ? "—" : CostFormatting.money(rate.string($0), precise: true) } }
    private func priceRow(model: String, context: String, numbers: [String]) -> some View {
        HStack(spacing: 12) {
            Text(model).frame(maxWidth: .infinity, alignment: .leading).lineLimit(1).help(model)
            Text(context).frame(width: 90, alignment: .trailing).monospacedDigit()
            ForEach(Array(numbers.enumerated()), id: \.offset) { _, value in Text(value).frame(width: 78, alignment: .trailing).monospacedDigit() }
        }.padding(.horizontal, 4)
    }
    private func refresh() {
        refreshing = true; feedback = ""
        Task {
            defer { refreshing = false }
            do { catalog = try await store.call("pricing_refresh"); failed = false; feedback = "Prices refreshed. Existing run estimates retain their saved pricing." }
            catch { failed = true; feedback = "Could not refresh prices. Your saved table is unchanged. " + error.localizedDescription }
        }
    }
    private func export() {
        let panel = NSSavePanel(); panel.nameFieldStringValue = "Syntax API Pricing.json"; panel.allowedContentTypes = [.json]
        if panel.runModal() == .OK, let url = panel.url {
            do { try JSONSerialization.data(withJSONObject: catalog.values, options: [.prettyPrinted, .sortedKeys]).write(to: url, options: .atomic) }
            catch { feedback = error.localizedDescription; failed = true }
        }
    }
}
