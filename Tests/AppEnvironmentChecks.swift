import Foundation
@main struct EnvironmentChecks {
 static func main() throws {
    let temp=FileManager.default.temporaryDirectory.appendingPathComponent("syntax-environment-"+UUID().uuidString)
    defer { try? FileManager.default.removeItem(at:temp) }
    let prod=try AppEnvironment.resolve(bundleID:"io.pathways.syntax",arguments:[],support:temp)
    let dev=try AppEnvironment.resolve(bundleID:"io.pathways.syntax.development",arguments:[],support:temp)
    precondition(prod.isProduction && prod.root != dev.root && prod.namespace != dev.namespace)
    let qa=try AppEnvironment.resolve(bundleID:"io.pathways.syntax",arguments:["--verification-library",temp.appendingPathComponent("QA").path],support:temp)
    precondition(qa.kind == .test && qa.namespace != dev.namespace)
    do { _=try AppEnvironment.resolve(bundleID:"io.pathways.syntax",arguments:["--library",prod.root.path],support:temp);fatalError("Production accepted") } catch {}
    try FileManager.default.createDirectory(at:prod.root,withIntermediateDirectories:true)
    let alias=temp.appendingPathComponent("Alias")
    try FileManager.default.createSymbolicLink(at:alias,withDestinationURL:prod.root)
    do { _=try AppEnvironment.resolve(bundleID:"io.pathways.syntax",arguments:["--library",alias.path],support:temp);fatalError("Alias accepted") } catch {}
    do { _=try AppEnvironment.resolve(bundleID:"io.pathways.syntax",arguments:["--development-root",temp.path],support:temp);fatalError("Production flag accepted") } catch {}
    print("Environment identity, QA namespace, production/alias/flag guards: PASS")
 }
}
