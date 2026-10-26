import Foundation
struct ImportDraft:Identifiable {
    var id=UUID();var path:String;var preview:Record;var title:String;var sessionType="";var date="";var existingTranscript="";var sessionID=""
    var roles:[String:String]=[:];var people:[String:String]=[:]
    var projectID="";var sessionNumber="";var externalReference="";var updateDetails=false
    var issue:String?;var textFormat="auto";var speakerLabels="";var appliedFormat="auto";var appliedLabels=""
    var confirmed=false;var imported=false
    var isText:Bool { ["txt","md"].contains(URL(fileURLWithPath:path).pathExtension.lowercased()) }
    var needsRecheck:Bool { isText && (textFormat != appliedFormat || speakerLabels != appliedLabels) }
    var ready:Bool { !imported && issue == nil && !preview.values.isEmpty && !needsRecheck }
    var textOptions:[String:Any] { ["format":textFormat,"speaker_labels":speakerLabels.components(separatedBy:.newlines).map { $0.trimmingCharacters(in:.whitespaces) }.filter { !$0.isEmpty }] }
    var status:String { imported ? "Imported" : issue != nil ? "Needs attention" : needsRecheck ? "Recheck needed" : "\(preview.int("passage_count")) turns · \(confirmed ? "Ready":"Review speakers and turns")" }
}
