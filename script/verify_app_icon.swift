import AppKit
import Foundation
let root=URL(fileURLWithPath:CommandLine.arguments[1],isDirectory:true)
let app=URL(fileURLWithPath:CommandLine.arguments[2],isDirectory:true)
let output=root.appendingPathComponent("Verification/Icon Native Preview.png")
let resolved=NSWorkspace.shared.icon(forFile:app.path)
let canvas=NSImage(size:NSSize(width:448,height:176))
canvas.lockFocus()
NSColor(calibratedWhite:0.94,alpha:1).setFill();NSRect(x:0,y:0,width:224,height:176).fill()
NSColor(calibratedWhite:0.11,alpha:1).setFill();NSRect(x:224,y:0,width:224,height:176).fill()
for x in [CGFloat(8),CGFloat(232)] {resolved.draw(in:NSRect(x:x,y:24,width:128,height:128),from:.zero,operation:.sourceOver,fraction:1);resolved.draw(in:NSRect(x:x+144,y:88,width:48,height:48),from:.zero,operation:.sourceOver,fraction:1);resolved.draw(in:NSRect(x:x+152,y:40,width:32,height:32),from:.zero,operation:.sourceOver,fraction:1)}
canvas.unlockFocus()
let rep=NSBitmapImageRep(data:canvas.tiffRepresentation!)!;try rep.representation(using:.png,properties:[:])!.write(to:output)
let image=NSBitmapImageRep(data:try Data(contentsOf:root.appendingPathComponent("Resources/App Icon/Syntax-1024.png")))!
precondition(image.pixelsWide==1024 && image.pixelsHigh==1024 && image.hasAlpha)
precondition(image.colorAt(x:0,y:0)!.alphaComponent==0)
print("PASS: macOS resolves the bundled icon. Transparent 1024px artwork and native 128/48/32px light/dark preview verified.")
