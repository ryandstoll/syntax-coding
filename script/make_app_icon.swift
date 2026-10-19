// Reproducible vector app-icon artwork. No downloaded artwork or font dependency.
import AppKit
import Foundation

let root = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let fm = FileManager.default
let assets = root.appendingPathComponent("Resources/App Icon", isDirectory: true)
let iconset = assets.appendingPathComponent("Syntax.iconset", isDirectory: true)
try fm.createDirectory(at: iconset, withIntermediateDirectories: true)
let braceSVG = "M228 128 C179 124 148 144 148 194 L148 230 C148 234 135 236 122 236 C112 239 108 247 108 258 C108 269 112 277 122 280 L148 285 L148 322 C148 369 171 389 228 388 L228 337 C203 337 200 333 200 320 L200 281 C200 270 196 265 192 258 C196 251 200 245 200 236 L200 193 C200 182 205 180 228 180 Z"
func brace() -> CGPath {
    let p = CGMutablePath()
    p.move(to: CGPoint(x:228,y:128));p.addCurve(to:CGPoint(x:148,y:194),control1:CGPoint(x:179,y:124),control2:CGPoint(x:148,y:144))
    p.addLine(to:CGPoint(x:148,y:230));p.addCurve(to:CGPoint(x:122,y:236),control1:CGPoint(x:148,y:234),control2:CGPoint(x:135,y:236))
    p.addCurve(to:CGPoint(x:108,y:258),control1:CGPoint(x:112,y:239),control2:CGPoint(x:108,y:247));p.addCurve(to:CGPoint(x:122,y:280),control1:CGPoint(x:108,y:269),control2:CGPoint(x:112,y:277))
    p.addLine(to:CGPoint(x:148,y:285));p.addLine(to:CGPoint(x:148,y:322));p.addCurve(to:CGPoint(x:228,y:388),control1:CGPoint(x:148,y:369),control2:CGPoint(x:171,y:389))
    p.addLine(to:CGPoint(x:228,y:337));p.addCurve(to:CGPoint(x:200,y:320),control1:CGPoint(x:203,y:337),control2:CGPoint(x:200,y:333))
    p.addLine(to:CGPoint(x:200,y:281));p.addCurve(to:CGPoint(x:192,y:258),control1:CGPoint(x:200,y:270),control2:CGPoint(x:196,y:265))
    p.addCurve(to:CGPoint(x:200,y:236),control1:CGPoint(x:196,y:251),control2:CGPoint(x:200,y:245));p.addLine(to:CGPoint(x:200,y:193))
    p.addCurve(to:CGPoint(x:228,y:180),control1:CGPoint(x:200,y:182),control2:CGPoint(x:205,y:180));p.closeSubpath();return p
}
let cuts: [(CGFloat,CGFloat)] = [(158,8),(196,9),(235,9),(273,9),(311,10),(350,9)]
let tile = CGPath(roundedRect: CGRect(x:50,y:46,width:412,height:412),cornerWidth:90,cornerHeight:90,transform:nil)
func render(_ size: Int) throws -> Data {
    let context = CGContext(data:nil,width:size,height:size,bitsPerComponent:8,bytesPerRow:size*4,space:CGColorSpace(name:CGColorSpace.sRGB)!,bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
    context.translateBy(x:0,y:CGFloat(size)); context.scaleBy(x:CGFloat(size)/512,y:-CGFloat(size)/512)
    context.saveGState();context.setShadow(offset:CGSize(width:0,height:5),blur:12,color:CGColor(gray:0,alpha:0.23));context.addPath(tile);context.setFillColor(CGColor(gray:0,alpha:1));context.fillPath();context.restoreGState()
    context.setFillColor(CGColor(srgbRed:214/255,green:244/255,blue:87/255,alpha:1));context.addPath(brace());context.fillPath()
    context.saveGState();context.translateBy(x:512,y:0);context.scaleBy(x:-1,y:1);context.addPath(brace());context.fillPath();context.restoreGState()
    context.saveGState();context.addPath(tile);context.clip();context.setFillColor(CGColor(gray:0,alpha:1))
    for (y,h) in cuts {context.fill(CGRect(x:104,y:y,width:304,height:h))};context.restoreGState()
    let rep=NSBitmapImageRep(cgImage:context.makeImage()!);return rep.representation(using:.png,properties:[:])!
}
let sizes:[(String,Int)] = [("16x16",16),("16x16@2x",32),("32x32",32),("32x32@2x",64),("128x128",128),("128x128@2x",256),("256x256",256),("256x256@2x",512),("512x512",512),("512x512@2x",1024)]
for (name,size) in sizes {try render(size).write(to:iconset.appendingPathComponent("icon_\(name).png"))}
try render(1024).write(to:assets.appendingPathComponent("Syntax-1024.png"))
let bars=cuts.map{"<rect x=\"104\" y=\"\($0.0)\" width=\"304\" height=\"\($0.1)\"/>"}.joined()
let svg="""
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><title>Syntax</title><defs><filter id="shadow" x="-30%" y="-30%" width="160%" height="160%"><feDropShadow dx="0" dy="5" stdDeviation="6" flood-opacity=".23"/></filter></defs><rect x="50" y="46" width="412" height="412" rx="90" fill="#000" filter="url(#shadow)"/><g fill="#d6f457"><path d="\(braceSVG)"/><path d="\(braceSVG)" transform="translate(512 0) scale(-1 1)"/></g><g fill="#000">\(bars)</g></svg>
"""
try svg.write(to:assets.appendingPathComponent("Syntax.svg"),atomically:true,encoding:.utf8)
print("Rendered 10 icon representations and transparent 1024px artwork.")
