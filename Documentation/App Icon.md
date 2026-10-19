# Syntax app icon

The icon uses black rounded-square artwork, lime braces (#d6f457) and six horizontal cuts, based on the supplied visual reference. The exterior is transparent with a subtle shadow. It uses vector paths, with no font dependency.

`script/make_app_icon.swift` is the reproducible source of the artwork. It writes the editable SVG, transparent 1024px PNG and all ten macOS icon representations into `Resources/App Icon/`.

Regenerate from the project root:

```sh
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer swift -module-cache-path .build/ModuleCache script/make_app_icon.swift "$PWD"
iconutil --convert icns 'Resources/App Icon/Syntax.iconset' --output Resources/Syntax.icns
```

Packaging copies `Resources/Syntax.icns` into the app and declares `CFBundleIconFile` in Info.plist before signing. Never replace an icon inside an already signed or published app; package a new version. The icon-only release is 0.8.1 (build 18). Existing code, research libraries, CloudKit configuration and update access are unchanged.
