// swift-tools-version: 6.0
import PackageDescription
let package = Package(name: "Syntax", platforms: [.macOS(.v14)], products: [.executable(name: "Syntax", targets: ["Syntax"])], dependencies: [.package(url:"https://github.com/sparkle-project/Sparkle",exact:"2.10.0")], targets: [
    .target(name: "EighthClimeDesign", resources: [.copy("Fonts")]),
    .executableTarget(name: "Syntax", dependencies: ["EighthClimeDesign",.product(name:"Sparkle",package:"Sparkle")]),
    .testTarget(name:"SyntaxTests",dependencies:["Syntax"],path:"Tests/NativeTests")
], swiftLanguageModes: [.v5])
