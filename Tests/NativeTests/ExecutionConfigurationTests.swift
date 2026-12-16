import XCTest
@testable import Syntax

final class ExecutionConfigurationTests: XCTestCase {
    private let prompts = [Record(["id":"a"]), Record(["id":"b"])]

    func testDefaultsAndEditedPresetUseOneOrderedSelection() throws {
        var draft = ExecutionConfiguration(defaults:Record(["default_model":"custom","default_reasoning":"low","default_concurrency":64]))
        XCTAssertEqual(draft.model, "custom")
        XCTAssertEqual(draft.reasoning, "low")
        XCTAssertEqual(draft.concurrency, "64")
        let values = #"{"prompt_ids":["b"],"model":"saved","reasoning":"high","concurrency":32,"preceding":2,"following":1}"#
        draft.apply(Record(["id":"v1","settings_json":values]))
        draft.prompts.insert("a")
        let payload = try draft.payload(promptOrder:prompts)
        XCTAssertEqual(payload["prompt_ids"] as? [String], ["a","b"])
        XCTAssertEqual(payload["based_on_preset_version_id"] as? String, "v1")
        XCTAssertEqual(payload["concurrency"] as? Int, 32)
        XCTAssertEqual(payload["preceding"] as? Int, 2)
        XCTAssertEqual(payload["following"] as? Int, 1)
        let manual = try draft.payload(promptOrder:prompts, manual:true)
        XCTAssertNil(manual["based_on_preset_version_id"])
        XCTAssertEqual(manual["prompt_ids"] as? [String], ["a","b"])
    }

    func testInvalidInputCannotBeSilentlyDropped() {
        var draft = ExecutionConfiguration()
        draft.prompts = ["a","unavailable"]
        XCTAssertThrowsError(try draft.payload(promptOrder:prompts))
        draft.prompts = ["a"]
        draft.concurrency = "0"
        XCTAssertThrowsError(try draft.payload(promptOrder:prompts))
        draft.concurrency = "1"
        draft.preceding = String(Int(Int32.max) + 1)
        XCTAssertThrowsError(try draft.payload(promptOrder:prompts))
    }
}
