import AppKit
import Foundation
@MainActor final class EngineClient {
    private var process: Process?
    private var generation=UUID()
    var running:Bool { process?.isRunning == true }
    private var input: FileHandle?
    private var buffer=Data()
    private var counter=0
    private var pending:[Int:CheckedContinuation<[String:Any],Error>]=[:]
    var onEvent: (([String:Any])->Void)?
    var deviceOverride:String?
    var blankLibrary=false
    var library: URL
    init(library:URL) { self.library=library }
    func start() throws {
        guard process == nil else { return }
        let environment=AppEnvironment.current
        try environment.requireSafePath(library)
        guard let resources=Bundle.main.resourceURL else { throw CocoaError(.fileNoSuchFile) }
        let runtime=resources.appendingPathComponent("Runtime")
        let task=Process();task.executableURL=runtime.appendingPathComponent("bin/python3.12")
        task.arguments=["-s","-B",resources.appendingPathComponent("Engine/server.py").path,"--library",library.path,"--resources",resources.path]
        if blankLibrary { task.arguments?.append("--blank-library") }
        var env=ProcessInfo.processInfo.environment
        env["PYTHONHOME"]=runtime.path;env["PYTHONNOUSERSITE"]="1";env["PYTHONDONTWRITEBYTECODE"]="1";env.removeValue(forKey:"PYTHONPATH")
        if !environment.isProduction {
            let marker=environment.root.appendingPathComponent("Development Root.json")
            if !FileManager.default.fileExists(atPath:marker.path) {
                try FileManager.default.createDirectory(at:environment.root,withIntermediateDirectories:true)
                try JSONSerialization.data(withJSONObject:["format":1,"purpose":"syntax-development-root"],options:.sortedKeys).write(to:marker,options:.atomic)
            }
            env["SYNTAX_WORKSPACE_ROOT"]=environment.root.path
            env["SYNTAX_APP_ENVIRONMENT"]=environment.kind.rawValue
            env["SYNTAX_PROTECTED_LIBRARIES"]=String(data:try JSONEncoder().encode(AppEnvironment.productionLibraries.map(\.path)),encoding:.utf8)
            env["SYNTAX_SIMULATED_CODING"]=environment.simulated ? "1":"0"
            let codex=environment.root.appendingPathComponent("Codex")
            guard AppEnvironment.canonical(codex).hasPrefix(AppEnvironment.canonical(environment.root)+"/") else { throw AppEnvironment.failure("Development credentials cannot use an external linked folder.") }
            try FileManager.default.createDirectory(at:codex,withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])
            env["CODEX_HOME"]=codex.path
        } else {
            for key in ["SYNTAX_WORKSPACE_ROOT","SYNTAX_APP_ENVIRONMENT","SYNTAX_SIMULATED_CODING","SYNTAX_PROTECTED_LIBRARIES"] { env.removeValue(forKey:key) }
        }
        let defaults=environment.defaults
        let device=defaults.string(forKey:"syntax.deviceIdentity.v1") ?? UUID().uuidString.lowercased()
        defaults.set(device,forKey:"syntax.deviceIdentity.v1")
        env["SYNTAX_DEVICE_ID"]=deviceOverride ?? device;env["SYNTAX_DEVICE_NAME"]=Host.current().localizedName ?? "Mac"
        env["SYNTAX_CODER_CONTEXT_ROOT"]=environment.root.appendingPathComponent("Coding Context").path
        task.environment=env
        generation=UUID();let invocation=generation
        let stdin=Pipe(),stdout=Pipe();task.standardInput=stdin;task.standardOutput=stdout
        try FileManager.default.createDirectory(at:library,withIntermediateDirectories:true)
        let diagnostic=library.appendingPathComponent("Engine Diagnostics.log")
        if !FileManager.default.fileExists(atPath:diagnostic.path) { FileManager.default.createFile(atPath:diagnostic.path,contents:nil) }
        let errors=try FileHandle(forWritingTo:diagnostic);try errors.seekToEnd();task.standardError=errors
        stdout.fileHandleForReading.readabilityHandler={ [weak self] handle in
            let bytes=handle.availableData
            Task { @MainActor in if self?.generation==invocation { self?.receive(bytes) } }
        }
        task.terminationHandler={ [weak self] proc in Task { @MainActor in
            guard let self,self.generation==invocation else { return }
            self.process=nil;self.input=nil;self.buffer=Data()
            let error=NSError(domain:"Syntax",code:Int(proc.terminationStatus),userInfo:[NSLocalizedDescriptionKey:"The local Syntax service stopped. See Engine Diagnostics.log in the library."])
            for c in self.pending.values { c.resume(throwing:error) };self.pending.removeAll();self.onEvent?(["event":"service_error","error":error.localizedDescription])
        } }
        try task.run();process=task;input=stdin.fileHandleForWriting
    }
    private func receive(_ data:Data) {
        buffer.append(data)
        while let end=buffer.firstIndex(of:10) {
            let line=buffer.prefix(upTo:end);buffer.removeSubrange(...end)
            guard let value=(try? JSONSerialization.jsonObject(with:line)) as? [String:Any] else { continue }
            if let id=value["id"] as? Int,let continuation=pending.removeValue(forKey:id) {
                if let error=value["error"] as? String { continuation.resume(throwing:NSError(domain:"Syntax",code:1,userInfo:[NSLocalizedDescriptionKey:error])) }
                else { continuation.resume(returning:value["result"] as? [String:Any] ?? [:]) }
            } else { onEvent?(value) }
        }
    }
    func call(_ method:String,_ params:[String:Any]=[:]) async throws -> [String:Any] {
        if process == nil { try start() }
        counter+=1;let id=counter
        return try await withCheckedThrowingContinuation { continuation in
            pending[id]=continuation
            do { var bytes=try JSONSerialization.data(withJSONObject:["id":id,"method":method,"params":params],options:[.sortedKeys]);bytes.append(10);try input?.write(contentsOf:bytes) }
            catch { pending.removeValue(forKey:id);continuation.resume(throwing:error) }
        }
    }
    func stop() { generation=UUID();input?.closeFile();input=nil;process=nil;buffer=Data() }
}
