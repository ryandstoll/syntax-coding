import Foundation

/// Discovery populates menus; unknown saved values remain explicit custom choices.
enum ModelChoices {
    static let custom="__syntax_custom__"
    static func identifiers(_ rows:[Record])->[String] {
        var seen=Set<String>()
        return rows.map(\.id).filter { !$0.isEmpty && seen.insert($0).inserted }
    }
    static func reasoning(_ model:String,rows:[Record])->[String] {
        var seen=Set<String>()
        return (rows.first{$0.id==model}?.values["reasoning"] as? [String] ?? []).filter { !$0.isEmpty && seen.insert($0).inserted }
    }
    static func choice(_ value:String,available:[String],custom:Bool)->String { !custom && available.contains(value) ? value:Self.custom }
}
