// Receives the new S3 credential on stdin, never in command arguments or logs.
import Foundation
import Security

struct Credential:Decodable { let access_key_id:String; let secret_access_key:String }
func fail(_ message:String)->Never { FileHandle.standardError.write(Data((message+"\n").utf8));exit(1) }
guard CommandLine.arguments.count==1 else { fail("This helper accepts credentials only on stdin.") }
let data=FileHandle.standardInput.readDataToEndOfFile()
guard let value=try? JSONDecoder().decode(Credential.self,from:data),
      value.access_key_id.range(of:"^[a-fA-F0-9]{32}$",options:.regularExpression) != nil,
      value.secret_access_key.range(of:"^[a-fA-F0-9]{64}$",options:.regularExpression) != nil else { fail("Invalid S3 credential format. No value was saved.") }
var keychain:SecKeychain?
let path=FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Keychains/login.keychain-db").path
let status=SecKeychainOpen(path,&keychain)
guard status==errSecSuccess,let keychain else { fail("Cannot open the login Keychain (status \(status)).") }
let service="Syntax R2 Release Uploader"
let search:[String:Any]=[kSecClass as String:kSecClassGenericPassword,kSecAttrService as String:service,kSecMatchSearchList as String:[keychain],kSecMatchLimit as String:kSecMatchLimitOne]
let existing=SecItemCopyMatching(search as CFDictionary,nil)
guard existing==errSecItemNotFound else { fail(existing==errSecSuccess ? "A Syntax uploader credential already exists. It was preserved; verify it before rotating." : "Cannot check existing credential (status \(existing)).") }
let item:[String:Any]=[kSecClass as String:kSecClassGenericPassword,kSecAttrService as String:service,kSecAttrLabel as String:service,kSecAttrAccount as String:value.access_key_id,kSecValueData as String:Data(value.secret_access_key.utf8),kSecUseKeychain as String:keychain]
let added=SecItemAdd(item as CFDictionary,nil)
guard added==errSecSuccess else { fail("Keychain save failed (status \(added)).") }
print("Saved Syntax R2 Release Uploader in the login Keychain. Credential values were not logged.")
