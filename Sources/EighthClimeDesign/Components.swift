import SwiftUI

public struct EighthClimeRule: View {
    @Environment(\.colorSchemeContrast) private var contrast
    public init() {}
    public var body: some View {
        Rectangle().fill(EighthClimeTheme.ink.opacity(contrast == .increased ? 0.3 : 0.06))
            .frame(height: 1).accessibilityHidden(true)
    }
}

public struct EighthClimeWordmark: View {
    public init() {}
    public var body: some View {
        HStack(spacing: 12) {
            Text(EighthClimeTheme.labName).font(EighthClimeType.label(14))
            Text("Research tools").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary)
        }
    }
}

