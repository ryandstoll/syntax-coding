import SwiftUI
import AppKit

/// EighthClime Desktop outline icons, drawn on the shared 24-point grid.
public struct ClimeIcon: View {
    let name: String
    let size: CGFloat
    public init(_ name: String, size: CGFloat = 18) { self.name = name; self.size = size }
    public var body: some View {
        Image(nsImage: Self.image(name)).resizable().renderingMode(.template).scaledToFit()
            .frame(width: size, height: size).accessibilityHidden(true)
    }
    private static var images: [String: NSImage] = [:]
    private static func image(_ name: String) -> NSImage {
        if let image = images[name] { return image }
        let key = aliases[name] ?? name
        let markup = drawings[key] ?? drawings["doc.text"]!
        let image = NSImage(data: Data(markup.utf8)) ?? NSImage()
        image.isTemplate = true; images[name] = image; return image
    }
    private static var menuImages: [String: NSImage] = [:]
    fileprivate static func menuImage(_ name: String, dark: Bool) -> NSImage {
        let key = name + (dark ? ".dark" : ".light")
        if let cached = menuImages[key] { return cached }
        let source = image(name)
        let result = NSImage(size: NSSize(width: 24, height: 24))
        result.lockFocus()
        let rect = NSRect(x: 0, y: 0, width: 24, height: 24)
        source.draw(in: rect)
        (dark ? NSColor.white : NSColor.black).setFill()
        rect.fill(using: .sourceIn)
        result.unlockFocus()
        result.isTemplate = false; menuImages[key] = result; return result
    }
    private static let aliases = ["ellipsis.circle": "ellipsis", "circle.fill": "circle", "house": "waveform", "star.fill": "star", "checkmark.circle": "checkmark", "pencil.circle": "pencil", "person.crop.circle.badge.clock": "person.2", "xmark.circle.fill": "xmark", "minus.circle": "minus", "rectangle.split.2x1": "rectangle.split.1x2", "square.and.arrow.down": "arrow.down", "arrow.up.arrow.down": "line.3.horizontal.decrease", "textformat.size": "text.alignleft"]
    private static let drawings: [String: String] = [
        "tablecells": #"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 4h18v16H3z M3 9h18 M3 14h18 M9 4v16 M15 4v16"/></svg>"#,
        "books.vertical": #"<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 4h5v17H3z M10 3h4v18h-4z M16 5l4-1 3 16-4 1z M3 8h5 M10 7h4"/></svg>"#,
        "sidebar.left": #"<svg xmlns="http://www.w3.org/2000/svg" width="18px" height="18px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z M9 5v14"></path></svg>"#,
        "sidebar.right": #"<svg xmlns="http://www.w3.org/2000/svg" width="18px" height="18px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5h16a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z M15 5v14"></path></svg>"#,
        "chevron.left": #"<svg xmlns="http://www.w3.org/2000/svg" width="18px" height="18px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 6l-6 6 6 6"></path></svg>"#,
        "chevron.right": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg>"#,
        "magnifyingglass": #"<svg xmlns="http://www.w3.org/2000/svg" width="18px" height="18px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 10.5a6.5 6.5 0 1 0 13 0a6.5 6.5 0 1 0 -13 0 M15.5 15.5L20 20"></path></svg>"#,
        "square.and.arrow.up": #"<svg xmlns="http://www.w3.org/2000/svg" width="18px" height="18px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12 M8 7l4-4 4 4 M5 12v7a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-7"></path></svg>"#,
        "ellipsis": #"<svg xmlns="http://www.w3.org/2000/svg" width="18px" height="18px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0 M11 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0 M17 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0"></path></svg>"#,
        "doc.on.doc": #"<svg xmlns="http://www.w3.org/2000/svg" width="17px" height="17px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 8h11v12H8z M5 16V4h11"></path></svg>"#,
        "gobackward.5": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12a8 8 0 1 0 2.3-5.6 M4 4v4h4 M14 8h-4v4h3v4h-4"/></svg>"#,
        "goforward.5": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M20 12a8 8 0 1 1-2.3-5.6 M20 4v4h-4 M14 8h-4v4h3v4h-4"/></svg>"#,
        "play.fill": #"<svg xmlns="http://www.w3.org/2000/svg" width="16px" height="16px" viewBox="0 0 24 24" fill="black" stroke="black" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 5v14l11-7z"></path></svg>"#,
        "pause.fill": #"<svg xmlns="http://www.w3.org/2000/svg" width="16px" height="16px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 5v14 M16 5v14"></path></svg>"#,
        "gearshape": #"<svg xmlns="http://www.w3.org/2000/svg" width="20px" height="20px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9.5 3h5l.5 3 1.6.9 2.8-1 2.5 4.3-2.3 2v1.8l2.3 2-2.5 4.3-2.8-1-1.6.9-.5 3h-5l-.5-3-1.6-.9-2.8 1-2.5-4.3 2.3-2v-1.8l-2.3-2L4.6 5.9l2.8 1L9 6l.5-3z" transform="translate(0 -1.5) scale(1 .96)"></path><circle cx="12" cy="12" r="3.1"></circle></svg>"#,
        "plus": #"<svg xmlns="http://www.w3.org/2000/svg" width="14px" height="14px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 5v14 M5 12h14"></path></svg>"#,
        "arrow.clockwise": #"<svg xmlns="http://www.w3.org/2000/svg" width="15px" height="15px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.3-5.6 M20 4v4h-4"></path></svg>"#,
        "text.alignleft": #"<svg xmlns="http://www.w3.org/2000/svg" width="16px" height="16px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 6h16 M4 10h16 M4 14h16 M4 18h10"></path></svg>"#,
        "rectangle.split.1x2": #"<svg xmlns="http://www.w3.org/2000/svg" width="16px" height="16px" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 4h16v7H4z M4 14h16v6H4z"></path></svg>"#,
        "waveform": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10v4 M7 6v12 M12 3v18 M17 7v10 M21 10v4"/></svg>"#,
        "record.circle": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18 M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8"/></svg>"#,
        "mic": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0z M6 10v2a6 6 0 0 0 12 0v-2 M12 18v4 M8 22h8"/></svg>"#,
        "mic.fill": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0z M6 10v2a6 6 0 0 0 12 0v-2 M12 18v4 M8 22h8"/></svg>"#,
        "list.bullet.rectangle": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16v14H4z M7 8h1 M11 8h6 M7 12h1 M11 12h6 M7 16h1 M11 16h6"/></svg>"#,
        "trash": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6h16 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7"/></svg>"#,
        "folder": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7V5h7l2 2h9v13H3z"/></svg>"#,
        "folder.badge.plus": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7V5h7l2 2h9v13H3z M12 10v7 M8.5 13.5h7"/></svg>"#,
        "doc.text": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6 M9 16h6"/></svg>"#,
        "film": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 4h18v16H3z M7 4v16 M17 4v16 M3 8h4 M3 12h4 M3 16h4 M17 8h4 M17 12h4 M17 16h4"/></svg>"#,
        "person.2": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 21v-3c0-4 8-4 8 0v3 M8 3a3 3 0 1 0 0 6a3 3 0 1 0 0-6 M16 4a3 3 0 1 1 0 6 M15 14c4-1 6 1 6 4v3"/></svg>"#,
        "person.crop.circle": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18 M12 7a3 3 0 1 0 0 6a3 3 0 1 0 0-6 M6 18c0-5 12-5 12 0"/></svg>"#,
        "lock": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M6 11h12v10H6z M8 11V7a4 4 0 0 1 8 0v4"/></svg>"#,
        "pencil": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 17L16 5l3 3L7 20l-4 1z M14 7l3 3"/></svg>"#,
        "info.circle": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18 M12 11v6 M12 7v.3"/></svg>"#,
        "exclamationmark.triangle": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3L2 21h20z M12 9v5 M12 17v.3"/></svg>"#,
        "cpu": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M6 6h12v12H6z M9 9h6v6H9z M9 2v4 M15 2v4 M9 18v4 M15 18v4 M2 9h4 M2 15h4 M18 9h4 M18 15h4"/></svg>"#,
        "externaldrive": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M5 4h14l3 13v4H2v-4z M2 17h20 M16 19h2"/></svg>"#,
        "network": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18 M3 12h18 M12 3c-6 5-6 13 0 18 M12 3c6 5 6 13 0 18"/></svg>"#,
        "text.bubble": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 4h18v13H9l-5 4v-4H3z M7 8h10 M7 12h7"/></svg>"#,
        "line.3.horizontal.decrease": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18 M6 12h12 M9 18h6"/></svg>"#,
        "clock.arrow.circlepath": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11a9 9 0 1 1 3 8 M3 4v7h7 M12 7v6l4 2"/></svg>"#,
        "checkmark": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l4 4L20 5"/></svg>"#,
        "xmark": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M6 6l12 12 M18 6L6 18"/></svg>"#,
        "star": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2l3 7h7l-6 5 2 8-6-5-6 5 2-8-6-5h7z"/></svg>"#,
        "stop.fill": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="black" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M6 6h12v12H6z"/></svg>"#,
        "chevron.down": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>"#,
        "arrow.up": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20V4 M5 11l7-7 7 7"/></svg>"#,
        "arrow.down": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v16 M5 13l7 7 7-7"/></svg>"#,
        "minus": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14"/></svg>"#,
        "record.circle.fill": #"<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="black" stroke="black" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16"/></svg>"#,
    ]
}
public struct ClimeLabel: View {
    let title: String
    let icon: String
    public init(_ title: String, icon: String) { self.title = title; self.icon = icon }
    public var body: some View { SwiftUI.Label { Text(title) } icon: { ClimeIcon(icon, size: 16) } }
}
extension Button where Label == ClimeLabel {
    public init(_ title: String, ecIcon: String, action: @escaping () -> Void) { self.init(action: action) { ClimeLabel(title, icon: ecIcon) } }
}

/// Native Menu labels extract their NSImage before SwiftUI applies foreground styles.
/// Bake the current ink into that image so SVG menu icons remain legible in dark mode.
public struct ClimeMenuIcon: View {
    let name: String
    let size: CGFloat
    @Environment(\.colorScheme) private var scheme
    private let inverted: Bool
    public init(_ name: String, size: CGFloat = 18, inverted: Bool = false) { self.name = name; self.size = size; self.inverted = inverted }
    public var body: some View { Image(nsImage: ClimeIcon.menuImage(name, dark: (scheme == .dark) != inverted)).resizable().renderingMode(.original).scaledToFit().frame(width: size, height: size).accessibilityHidden(true) }
}
