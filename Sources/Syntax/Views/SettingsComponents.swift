import SwiftUI
import EighthClimeDesign

/// The same section rhythm as Verbatim's inspector/settings panels.
struct SettingsSection<Content:View>:View {
    let title:String
    @ViewBuilder var content:()->Content
    var body:some View {
        VStack(alignment:.leading,spacing:12) {
            Text(title).font(EighthClimeType.label(13))
            VStack(alignment:.leading,spacing:12,content:content).frame(maxWidth:.infinity,alignment:.leading)
            EighthClimeRule()
        }
    }
}
struct SettingsRow<Content:View>:View {
    let title:String
    @ViewBuilder var content:()->Content
    var body:some View {
        HStack(alignment:.top,spacing:24) {
            Text(title).font(EighthClimeType.label(13)).frame(width:160,alignment:.leading).padding(.top,6)
            content().frame(maxWidth:.infinity,alignment:.leading)
        }
    }
}

/// Read-only metadata keeps labels and values in the same columns.
struct SettingsValueRow:View {
    let title:String
    let value:String
    init(_ title:String,value:String) { self.title=title;self.value=value }
    var body:some View {
        HStack(alignment:.firstTextBaseline,spacing:24) {
            Text(title).foregroundStyle(EighthClimeTheme.secondary).frame(width:160,alignment:.leading)
            Text(value).textSelection(.enabled).frame(maxWidth:.infinity,alignment:.leading)
        }
    }
}
