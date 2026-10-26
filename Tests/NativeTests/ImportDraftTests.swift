import XCTest
@testable import Syntax

final class ImportDraftTests: XCTestCase {
    func testFailedFileRemainsVisibleAndCannotBeImported() {
        var draft=ImportDraft(path:"/tmp/Bad.txt",preview:Record(),title:"Bad")
        draft.issue="Bad.txt — line 3: Unknown heading."
        XCTAssertFalse(draft.ready)
        XCTAssertEqual(draft.status,"Needs attention")
        XCTAssertTrue(draft.isText)
    }
    func testChangingParseSettingsRequiresRecheck() {
        var draft=ImportDraft(path:"/tmp/Fictional.txt",preview:Record(["passage_count":2]),title:"Fictional")
        draft.confirmed=true
        XCTAssertTrue(draft.ready)
        draft.speakerLabels="Alex\nMorgan"
        XCTAssertTrue(draft.needsRecheck)
        XCTAssertFalse(draft.ready)
        draft.appliedLabels=draft.speakerLabels
        XCTAssertTrue(draft.ready)
        draft.textFormat="standalone"
        XCTAssertFalse(draft.ready)
    }
    func testImportedFilesCannotBeSubmittedAgain() {
        var draft=ImportDraft(path:"/tmp/Fictional.txt",preview:Record(["passage_count":2]),title:"Fictional")
        draft.imported=true
        XCTAssertFalse(draft.ready)
        XCTAssertEqual(draft.status,"Imported")
    }
    func testSpeakerOptionsKeepExactNamesAndRemoveEmptyLines() {
        var draft=ImportDraft(path:"/tmp/Fictional.md",preview:Record(),title:"Fictional")
        draft.speakerLabels="  Alex  \n\nMorgan O’Neil\r\n"
        XCTAssertEqual(draft.textOptions["speaker_labels"] as? [String],["Alex","Morgan O’Neil"])
    }
}
