import XCTest
@testable import HotspotSupport

final class CaptureDepthPreferenceTests: XCTestCase {
    private var suites: [String] = []

    private func defaults() throws -> UserDefaults {
        let name = "CaptureDepthPreferenceTests.\(UUID().uuidString)"
        suites.append(name)
        return try XCTUnwrap(UserDefaults(suiteName: name))
    }

    override func tearDown() {
        for name in suites { UserDefaults(suiteName: name)?.removePersistentDomain(forName: name) }
        suites = []
        super.tearDown()
    }

    func testOnByDefaultOnlyWithSceneDepthSupport() throws {
        let fresh = try defaults()
        XCTAssertTrue(CaptureDepthPreference.load(from: fresh, supported: true))
        XCTAssertNil(fresh.persistentDomain(forName: suites[0])?[CaptureDepthPreference.key],
                     "the default is registered, not stored")
        let unsupported = try defaults()
        XCTAssertFalse(CaptureDepthPreference.load(from: unsupported, supported: false))
    }

    func testStoredUserChoiceWins() throws {
        let turnedOff = try defaults()
        turnedOff.set(false, forKey: CaptureDepthPreference.key)
        XCTAssertFalse(CaptureDepthPreference.load(from: turnedOff, supported: true))
        let turnedOn = try defaults()
        turnedOn.set(true, forKey: CaptureDepthPreference.key)
        XCTAssertTrue(CaptureDepthPreference.load(from: turnedOn, supported: true))
        // A device without scene depth never samples depth, whatever was stored.
        XCTAssertFalse(CaptureDepthPreference.load(from: turnedOn, supported: false))
    }

    func testDiagnosticFields() {
        XCTAssertEqual(CaptureDepthPreference.diagnosticFields(enabled: true, supported: true),
                       ["capture_depth_enabled": "true", "capture_depth_supported": "true"])
    }
}
