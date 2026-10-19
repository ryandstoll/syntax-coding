import SwiftUI

extension ToolbarContent {
    @ToolbarContentBuilder var eighthClimeToolbar: some ToolbarContent {
        if #available(macOS 26, *) { sharedBackgroundVisibility(.hidden) } else { self }
    }
}
