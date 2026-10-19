import AppKit
import CoreText
import SwiftUI

/// Shared desktop adaptation of the Eighth Clime Labs design tokens.
public enum EighthClimeTheme {
    public static let labName = "Eighth Clime Labs"
    public static let accent = Color(red: 210 / 255, green: 240 / 255, blue: 90 / 255)
    public static let inkColor = adaptive(0x000000, 0xffffff)
    public static let ink = Color(nsColor: inkColor)
    public static let body = Color(nsColor: adaptive(0x000000, 0xffffff, lightAlpha: 0.7, darkAlpha: 0.78))
    public static let secondary = Color(nsColor: adaptive(0x000000, 0xffffff, lightAlpha: 0.6, darkAlpha: 0.65))
    public static let canvas = Color(nsColor: adaptive(0xffffff, 0x161616))
    public static let sidebar = Color(nsColor: adaptive(0xf4f4f2, 0x1f1f1e))
    public static let panel = Color(nsColor: adaptive(0xfafaf8, 0x1b1b1a))
    public static let onSelection = Color(nsColor: adaptive(0xffffff, 0x000000))
    public static let quiet = Color(nsColor: adaptive(0x000000, 0xffffff, lightAlpha: 0.06, darkAlpha: 0.08))
    public static let active = Color(nsColor: adaptive(0x000000, 0xffffff, lightAlpha: 0.08, darkAlpha: 0.12))
    public static let danger = Color(nsColor: adaptive(0xb42318, 0xff6b5e))
    public static let hud = Color(nsColor: adaptive(0x000000, 0x2c2c2a))
    public static let gutter: CGFloat = 24
    public static let sectionGap: CGFloat = 24
    public static let contentWidth: CGFloat = 780
    public static let workspaceWidth: CGFloat = 1440
    public static let compactGap: CGFloat = 8
    public static let rowGap: CGFloat = 12
    public static let panelGap: CGFloat = 24
    public static let inspectorInset: CGFloat = 20
    public static let line = Color(nsColor: adaptive(0x000000, 0xffffff, lightAlpha: 0.08, darkAlpha: 0.1))
    public static let controlLine = ink
    public static let speakerColors: [Color] = [0x21ace8, 0xe147ae, 0x8755ec, 0x34b743, 0xe99a31, 0x2ea79b].map { Color(nsColor: rgb($0)) }
    public static let speakerNSColors: [NSColor] = [0x21ace8, 0xe147ae, 0x8755ec, 0x34b743, 0xe99a31, 0x2ea79b].map { rgb($0) }
    private static func rgb(_ hex: Int, alpha: Double = 1) -> NSColor {
        NSColor(srgbRed: Double((hex >> 16) & 255) / 255, green: Double((hex >> 8) & 255) / 255, blue: Double(hex & 255) / 255, alpha: alpha)
    }
    private static func adaptive(_ light: Int, _ dark: Int, lightAlpha: Double = 1, darkAlpha: Double = 1) -> NSColor {
        NSColor(name: nil) { appearance in
            appearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua ? rgb(dark, alpha: darkAlpha) : rgb(light, alpha: lightAlpha)
        }
    }

}

public enum EighthClimeType {
    public static func heading(_ size: CGFloat = 24) -> Font { .custom("Aspekta-500", size: size) }
    public static func body(_ size: CGFloat = 14) -> Font { .custom("Aspekta-400", size: size) }
    public static func label(_ size: CGFloat = 14) -> Font { .custom("Aspekta-500", size: size) }
    public static var caption: Font { body(12) }
}

public enum EighthClimeFonts {
    @MainActor private static var registered = false

    /// Use the packaged resource bundle in .app builds and Bundle.module in SwiftPM.
    @MainActor public static func register() {
        guard !registered else { return }
        let resourceURL = Bundle.main.resourceURL
        let candidates = resourceURL.flatMap {
            try? FileManager.default.contentsOfDirectory(at: $0, includingPropertiesForKeys: nil)
        } ?? []
        let packaged = candidates.first { $0.lastPathComponent.hasSuffix("_EighthClimeDesign.bundle") }
            .flatMap { Bundle(url: $0) }
        let resources = packaged ?? Bundle.module
        for name in ["Aspekta-400", "Aspekta-500"] {
            guard let url = resources.url(forResource: name, withExtension: "otf", subdirectory: "Fonts") else {
                assertionFailure("Missing bundled font: \(name)")
                continue
            }
            CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
        }
        registered = true
    }
}
