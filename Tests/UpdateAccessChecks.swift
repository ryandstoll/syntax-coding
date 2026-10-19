import Foundation
@main struct UpdateAccessChecks {
    static func main() throws {
        let token="snt_"+String(repeating:"a",count:32)+"_"+String(repeating:"b",count:43)
        let normalized=try UpdateAccess.normalized(" \n"+token+"\n");precondition(normalized==token)
        for bad in ["vbt_"+String(token.dropFirst(4)),"",token+"x",String(token.dropLast())] {
            do { _=try UpdateAccess.normalized(bad);fatalError("Invalid token accepted") } catch {}
        }
        precondition(UpdateAccess.permitted(URL(string:"https://updates.eighthclimelabs.com/syntax/releases/Syntax-0.6.0-15.zip")))
        for url in ["http://updates.eighthclimelabs.com/syntax/appcast.xml","https://evil.example/syntax/appcast.xml","https://updates.eighthclimelabs.com/verbatim/appcast.xml","https://updates.eighthclimelabs.com/syntax/appcast.xml?token=secret","https://user@updates.eighthclimelabs.com/syntax/appcast.xml","https://updates.eighthclimelabs.com:444/syntax/appcast.xml"] {
            precondition(!UpdateAccess.permitted(URL(string:url)))
        }
        print("PASS: Syntax token namespace, exact HTTPS origin, path isolation and credential URL rejection.")
    }
}
