import SwiftUI

public struct EighthClimeSheet<Content: View, Footer: View>: View {
    let title: String
    let subtitle: String?
    let content: Content
    let footer: Footer
    public init(_ title: String, subtitle: String? = nil, @ViewBuilder content: () -> Content, @ViewBuilder footer: () -> Footer) {
        self.title = title; self.subtitle = subtitle; self.content = content(); self.footer = footer()
    }
    public var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 6) {
                Text(title).font(EighthClimeType.heading(18))
                if let subtitle { Text(subtitle).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary) }
            }.padding(24)
            EighthClimeRule()
            content.frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            EighthClimeRule()
            HStack(spacing: 10) { footer }.padding(.horizontal, 24).padding(.vertical, 16)
        }.background(EighthClimeTheme.canvas).modifier(EighthClimeInterface())
    }
}

public struct EighthClimeNotice: View {
    let text: String
    public init(_ text: String) { self.text = text }
    public var body: some View {
        Text(text).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.body)
            .frame(maxWidth: .infinity, alignment: .leading).padding(12).background(EighthClimeTheme.quiet)
    }
}
