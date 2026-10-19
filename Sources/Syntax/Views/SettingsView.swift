import SwiftUI
import EighthClimeDesign

struct SettingsView:View {
    @EnvironmentObject var store:AppStore
    @AppStorage("settingsTab",store:AppEnvironment.current.defaults) private var tab="general"
    @AppStorage("appearance",store:AppEnvironment.current.defaults) private var appearance="System"
    private var versionLabel:String {
        let version=Bundle.main.object(forInfoDictionaryKey:"CFBundleShortVersionString") as? String ?? ""
        let build=Bundle.main.object(forInfoDictionaryKey:"CFBundleVersion") as? String ?? ""
        return "Syntax \(version) (\(build))"
    }
    var body:some View {
        TabView(selection:$tab) {
            ScrollView {
                VStack(alignment:.leading,spacing:24) {
                    SettingsRow(title:"Appearance") {
                        Picker("Appearance",selection:$appearance) { ForEach(["System","Light","Dark"],id:\.self) { Text($0).tag($0) } }.labelsHidden().frame(width:180)
                    }
                    EighthClimeRule()
                    SettingsRow(title:"Updates") { UpdateSettingsView() }
                    EighthClimeRule()
                    SettingsRow(title:"Version") { Text(versionLabel).foregroundStyle(EighthClimeTheme.secondary) }
                }.padding(28)
            }.tabItem { Label("General",systemImage:"gearshape") }.tag("general")
            StorageSettingsView().tabItem { Label("Storage",systemImage:"externaldrive") }.tag("storage")
            ConnectionSettingsView().tabItem { Label("Connection & models",systemImage:"network") }.tag("connection")
            ConfigurationsView().tabItem { Label("Configurations",systemImage:"slider.horizontal.3") }.tag("configurations")
        }.background(EighthClimeTheme.canvas)
    }
}
