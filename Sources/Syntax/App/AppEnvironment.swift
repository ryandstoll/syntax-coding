import Foundation
import CryptoKit

struct AppEnvironment: Sendable {
    enum Kind: String, Sendable { case production, development, test }
    static let current: AppEnvironment = {
        do { return try resolve(bundleID: Bundle.main.bundleIdentifier, arguments: CommandLine.arguments) }
        catch { fatalError("Syntax could not open this environment safely: \(error.localizedDescription)") }
    }()
    let kind: Kind
    let root: URL
    var isProduction: Bool { kind == .production }
    var simulated: Bool { !isProduction && (kind == .test || !CommandLine.arguments.contains("--real-coding")) }
    var label: String { isProduction ? "Syntax" : kind == .development ? "Syntax Development" : "Syntax QA" }
    var namespace: String {
        if isProduction { return "io.pathways.syntax" }
        if kind == .development { return "io.pathways.syntax.development" }
        return "io.pathways.syntax.test." + SHA256.hash(data: Data(root.path.utf8)).prefix(12).map { String(format:"%02x",$0) }.joined()
    }
    var defaults: UserDefaults { isProduction ? .standard : UserDefaults(suiteName: namespace + ".preferences")! }
    var defaultLibrary: URL { root.appendingPathComponent("Libraries/" + (isProduction ? "Research" : "Fictional Research") + ".syntaxlibrary") }
    static var support: URL { FileManager.default.urls(for:.applicationSupportDirectory,in:.userDomainMask)[0] }
    static func resolve(bundleID: String?, arguments: [String], support: URL = support) throws -> Self {
        func argument(_ key:String) throws -> String? {
            guard let i=arguments.firstIndex(of:key) else { return nil }
            guard i+1<arguments.count,arguments[i+1].hasPrefix("/") else { throw failure("\(key) requires an absolute folder path.") }
            return arguments[i+1]
        }
        let qa=try argument("--verification-library") ?? argument("--library")
        let custom=try argument("--development-root")
        let value: Self
        if let qa { value=Self(kind:.test,root:URL(fileURLWithPath:qa).standardizedFileURL) }
        else if bundleID=="io.pathways.syntax" {
            guard custom==nil,!arguments.contains("--real-coding") else { throw failure("Development options require Syntax Development.") }
            value=Self(kind:.production,root:support.appendingPathComponent("Syntax"))
        } else if bundleID=="io.pathways.syntax.development" {
            value=Self(kind:.development,root:custom.map{URL(fileURLWithPath:$0)} ?? support.appendingPathComponent("Syntax Development"))
        } else {
            guard custom==nil else { throw failure("Use the development app identity.") }
            value=Self(kind:.test,root:FileManager.default.temporaryDirectory.appendingPathComponent("syntax-test-"+UUID().uuidString))
        }
        if !value.isProduction { try value.requireSafePath(value.root,allowAncestor:false,productionRoot:support.appendingPathComponent("Syntax")) }
        return value
    }
    static func failure(_ message:String)->NSError { NSError(domain:"SyntaxEnvironment",code:1,userInfo:[NSLocalizedDescriptionKey:message]) }
    static var productionLibraries:[URL] {
        let preferences=Bundle.main.bundleIdentifier=="io.pathways.syntax" ? UserDefaults.standard : UserDefaults(suiteName:"io.pathways.syntax")!
        var paths=[String]()
        if let selected=preferences.string(forKey:"syntax.selectedLibrary.v1") { paths.append(selected) }
        if let data=preferences.data(forKey:"syntax.libraries.v1"),let rows=(try? JSONSerialization.jsonObject(with:data)) as? [[String:Any]] { paths += rows.compactMap{$0["path"] as? String} }
        return paths.map{URL(fileURLWithPath:$0)}
    }
    static func canonical(_ url:URL)->String { url.standardizedFileURL.resolvingSymlinksInPath().path.lowercased() }
    func requireSafePath(_ url:URL,allowAncestor:Bool=true,productionRoot:URL=AppEnvironment.support.appendingPathComponent("Syntax")) throws {
        guard !isProduction else { return }
        let p=Self.canonical(url)
        for forbidden in [productionRoot,URL(fileURLWithPath:"/Applications/Syntax.app")] + Self.productionLibraries {
            let f=Self.canonical(forbidden)
            guard p != f,!p.hasPrefix(f+"/"),allowAncestor || !f.hasPrefix(p=="/" ? "/":p+"/") else { throw Self.failure("Development and QA cannot use installed Syntax or its production data.") }
        }
        let own=Self.canonical(root)
        if !p.hasPrefix(own+"/"),p != own {
            var ancestor=url.standardizedFileURL
            while ancestor.path != "/" {
                if ancestor.pathExtension=="syntaxlibrary" || FileManager.default.fileExists(atPath:ancestor.appendingPathComponent("Research.sqlite").path) { throw Self.failure("Use a disposable library inside this development or QA workspace.") }
                ancestor.deleteLastPathComponent()
            }
        }
    }
}
