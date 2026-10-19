import AppKit
import CoreText
let args = CommandLine.arguments
let output = args[1], version = args[2], build = args[3], fonts = args[4]
for name in ["Aspekta-400", "Aspekta-500"] { CTFontManagerRegisterFontsForURL(URL(fileURLWithPath: fonts).appendingPathComponent(name + ".otf") as CFURL, .process, nil) }
let minimumOS = args.count > 5 ? args[5].replacingOccurrences(of: ".0", with: "") : "14"
let width = 680, height = 440
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: width * 2, pixelsHigh: height * 2, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
rep.size = NSSize(width: width, height: height)
NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
let context = NSGraphicsContext.current!.cgContext
context.translateBy(x: 0, y: CGFloat(height)); context.scaleBy(x: 1, y: -1)
NSColor(srgbRed: 0.957, green: 0.957, blue: 0.949, alpha: 1).setFill(); NSBezierPath(rect: NSRect(x: 0, y: 0, width: width, height: height)).fill()
func text(_ value: String, y: CGFloat, size: CGFloat, weight: Bool = false, color: NSColor = .black, x: CGFloat = 24, width: CGFloat = 632, align: NSTextAlignment = .center) {
 let style = NSMutableParagraphStyle(); style.alignment = align
 let font = NSFont(name: weight ? "Aspekta-500" : "Aspekta-400", size: size) ?? NSFont.systemFont(ofSize: size, weight: weight ? .medium : .regular)
 let attrs: [NSAttributedString.Key: Any] = [.font:font,.foregroundColor:color,.paragraphStyle:style]
 NSGraphicsContext.saveGraphicsState()
 NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: true)
 (value as NSString).draw(in: NSRect(x: x, y: y, width: width, height: 45), withAttributes: attrs)
 NSGraphicsContext.restoreGraphicsState()
}
text("Drag Syntax into Applications", y: 42, size: 23, weight: true)
text("Then open it from Applications to finish setting up.", y: 80, size: 13, color: .darkGray)
let arrow = NSBezierPath(); arrow.move(to: NSPoint(x: 280, y: 220)); arrow.line(to: NSPoint(x: 400, y: 220)); arrow.lineWidth = 1.5; arrow.setLineDash([2,7], count: 2, phase: 0); NSColor.black.setStroke(); arrow.stroke()
let head = NSBezierPath(); head.move(to: NSPoint(x: 391, y: 211)); head.line(to: NSPoint(x: 401, y: 220)); head.line(to: NSPoint(x: 391, y: 229)); head.lineWidth = 1.5; head.stroke()
text("Eighth Clime Labs", y: 402, size: 11, color: .gray, align: .left)
text("Version \(version) (\(build)) · macOS \(minimumOS)+ · Apple Silicon", y: 402, size: 11, color: .gray, align: .right)
NSGraphicsContext.restoreGraphicsState()
try rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: output))
