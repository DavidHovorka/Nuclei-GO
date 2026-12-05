import Foundation
import Testing
@testable import HotspotSupport

@Test func rejectedCaptureSavesSnapshotAndClip() {
    var policy = FieldMediaPolicy()
    let actions = policy.decide(event: "capture_result", fields: ["outcome": "rejected"], now: 100)
    #expect(actions == [.snapshot(reason: "capture_rejected"), .clip(reason: "capture_rejected")])
}

@Test func acceptedCaptureSavesOnlySnapshot() {
    var policy = FieldMediaPolicy()
    #expect(policy.decide(event: "capture_result", fields: ["outcome": "accepted"], now: 100)
        == [.snapshot(reason: "capture_accepted")])
}

@Test func alignmentJumpThresholdsIgnoreInitializationAndSmallSteps() {
    var policy = FieldMediaPolicy()
    #expect(policy.decide(event: "alignment_update",
                          fields: ["delta_position_at_user_m": "1950.6", "trigger": "gps", "control_point_locked": "true"], now: 0).isEmpty)
    #expect(policy.decide(event: "alignment_update",
                          fields: ["delta_position_at_user_m": "0.2", "trigger": "gps", "control_point_locked": "true"], now: 10).isEmpty)
    #expect(policy.decide(event: "alignment_update",
                          fields: ["delta_position_at_user_m": "0.7", "trigger": "gps", "control_point_locked": "true"], now: 20)
        == [.snapshot(reason: "jump_gps")])
    #expect(policy.decide(event: "alignment_update",
                          fields: ["delta_position_at_user_m": "3.8", "trigger": "gps", "control_point_locked": "true"], now: 30)
        == [.snapshot(reason: "jump_gps"), .clip(reason: "jump_gps")])
    #expect(policy.decide(event: "alignment_update",
                          fields: ["delta_position_at_user_m": "unavailable"], now: 40).isEmpty)
}

@Test func spacingLimitsBurstsOfEvents() {
    var policy = FieldMediaPolicy()
    #expect(policy.decide(event: "user_error", fields: [:], now: 0).count == 2)
    #expect(policy.decide(event: "user_error", fields: [:], now: 1).isEmpty)
    #expect(policy.decide(event: "user_error", fields: [:], now: 4) == [.snapshot(reason: "user_error")])
    #expect(policy.decide(event: "user_error", fields: [:], now: 50).count == 2)
}

@Test func sightingAndCalibrationDecisions() {
    var policy = FieldMediaPolicy()
    #expect(policy.decide(event: "bearing_sighting", fields: ["accepted": "false"], now: 0)
        == [.snapshot(reason: "sighting_rejected"), .clip(reason: "sighting_rejected")])
    #expect(policy.decide(event: "calibration_check", fields: ["decision": "accepted"], now: 100)
        == [.snapshot(reason: "calibration_accepted")])
    #expect(policy.decide(event: "calibration_check", fields: ["decision": "poorGeometry"], now: 200)
        == [.snapshot(reason: "calibration_poorGeometry"), .clip(reason: "calibration_poorGeometry")])
    #expect(policy.decide(event: "ar_tracking", fields: ["state": "normal"], now: 300).isEmpty)
    #expect(!FieldMediaPolicy.isRelevant("heading"))
}

@Test func periodicMediaStartsAfterResetAndRespectsEventMedia() {
    var policy = FieldMediaPolicy()
    policy.reset(now: 1000)
    #expect(policy.tick(now: 1010).isEmpty)
    #expect(policy.tick(now: 1020) == [.snapshot(reason: "periodic")])
    #expect(policy.tick(now: 1030).isEmpty)
    _ = policy.decide(event: "overlay_snap", fields: [:], now: 1035)
    #expect(policy.tick(now: 1050).isEmpty)
    #expect(policy.tick(now: 1056) == [.snapshot(reason: "periodic")])
    #expect(policy.tick(now: 1060) == [.clip(reason: "periodic")])
}

@Test func diagnosticsObserverSeesBoundedEvents() {
    final class Box: @unchecked Sendable {
        let lock = NSLock()
        var events: [(String, [String: String])] = []
    }
    let box = Box()
    let log = DiagnosticsLog(directory: nil) { event, fields in
        box.lock.withLock { box.events.append((event, fields)) }
    }
    log.record("capture_result", ["outcome": String(repeating: "x", count: 2000)])
    log.flush()
    let events = box.lock.withLock { box.events }
    #expect(events.count == 1)
    #expect(events.first?.0 == "capture_result")
    #expect(events.first?.1["outcome"]?.count == 1024)
}

@Test func gpsStepsBeforeControlPointLockSaveNoMedia() {
    var policy = FieldMediaPolicy()
    #expect(policy.decide(event: "alignment_update",
                          fields: ["delta_position_at_user_m": "3.8", "trigger": "gps", "control_point_locked": "false"],
                          now: 0).isEmpty)
    #expect(policy.decide(event: "alignment_update",
                          fields: ["delta_position_at_user_m": "3.8", "trigger": "gps_initialization"], now: 10).isEmpty)
    #expect(policy.decide(event: "alignment_update",
                          fields: ["delta_position_at_user_m": "1.2", "trigger": "control_point", "control_point_locked": "true"],
                          now: 20) == [.snapshot(reason: "jump_control_point"), .clip(reason: "jump_control_point")])
}
