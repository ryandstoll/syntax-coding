import SwiftUI
import EighthClimeDesign

struct UpdateSettingsView: View {
    @EnvironmentObject var updates: AppUpdateController
    @State private var activationCode = ""
    @State private var replacingCode = false
    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Toggle("Automatically check for updates", isOn: $updates.automaticChecks).toggleStyle(.checkbox).disabled(!updates.enabled)
            Text(updates.message).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary).textSelection(.enabled)
            if updates.enabled && (!updates.connected || replacingCode) {
                SecureField("Activation code for this Mac", text: $activationCode)
                HStack {
                    Button("Connect this Mac") { Task { if await updates.activate(activationCode) { activationCode = ""; replacingCode = false } } }.disabled(activationCode.isEmpty || updates.working)
                    if replacingCode { Button("Cancel") { activationCode = ""; replacingCode = false } }
                }
            } else if updates.enabled {
                HStack {
                    Button(updates.availableVersion == nil ? "Check for Updates…" : "Review Update…", action: updates.checkForUpdates).disabled(updates.working)
                    Button("Replace activation code…") { replacingCode = true }.disabled(updates.working)
                }
            }
            if updates.canFinishInstallation { Button("Finish Update", action: updates.prepareInstallation) }
            if let date = updates.lastChecked { Text("Last checked \(date.formatted(date: .abbreviated, time: .shortened))").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
        }
    }
}
