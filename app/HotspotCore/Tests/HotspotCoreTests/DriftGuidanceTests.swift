import Foundation
import XCTest
@testable import HotspotCore

final class DriftGuidanceTests: XCTestCase {
    func testTravelAccumulatesPathRatherThanDisplacementAndResetsOnlySinceControl() {
        var guidance = DriftGuidance()
        guidance.observe(position: ARPlanar(x: 0, y: 0), timestamp: 1, trackingNormal: true)
        guidance.observe(position: ARPlanar(x: 15, y: 0), timestamp: 2, trackingNormal: true)
        XCTAssertFalse(guidance.shouldRecommendCapture(positionSigma: 0.1, calibrated: true))
        guidance.observe(position: ARPlanar(x: 0, y: 0), timestamp: 3, trackingNormal: true)
        XCTAssertEqual(guidance.cumulativeDistance, 30)
        XCTAssertEqual(guidance.distanceSinceControl, 30)
        XCTAssertTrue(guidance.shouldRecommendCapture(positionSigma: 0.1, calibrated: true))
        XCTAssertFalse(guidance.shouldRecommendCapture(positionSigma: 0.1, calibrated: false))
        guidance.acceptControlCapture()
        XCTAssertEqual(guidance.distanceSinceControl, 0)
        XCTAssertEqual(guidance.cumulativeDistance, 30)
        XCTAssertFalse(guidance.shouldRecommendCapture(positionSigma: 0.1, calibrated: true))
        guidance.observe(position: ARPlanar(x: 3, y: 4), timestamp: 4, trackingNormal: true)
        XCTAssertEqual(guidance.distanceSinceControl, 5)
    }

    func testUncertaintyThresholdUsesUserPositionSigma() {
        let guidance = DriftGuidance()
        XCTAssertFalse(guidance.shouldRecommendCapture(positionSigma: 0.499, calibrated: true))
        XCTAssertTrue(guidance.shouldRecommendCapture(positionSigma: 0.5, calibrated: true))
        XCTAssertFalse(guidance.shouldRecommendCapture(positionSigma: 0.5, calibrated: false))
        XCTAssertFalse(guidance.shouldRecommendCapture(positionSigma: .nan, calibrated: true))
    }

    func testRecoveryLatchesUntilAcceptedCaptureWithoutCountingTrackingJumps() {
        var guidance = DriftGuidance()
        guidance.observe(position: ARPlanar(x: 50, y: 0), timestamp: 1, trackingNormal: false)
        guidance.observe(position: ARPlanar(x: 0, y: 0), timestamp: 2, trackingNormal: true)
        XCTAssertFalse(guidance.recoveredTracking)
        guidance.observe(position: ARPlanar(x: 2, y: 0), timestamp: 3, trackingNormal: true)
        guidance.observe(position: ARPlanar(x: 90, y: 0), timestamp: 4, trackingNormal: false)
        guidance.observe(position: ARPlanar(x: 100, y: 0), timestamp: 5, trackingNormal: true)
        XCTAssertEqual(guidance.cumulativeDistance, 2)
        XCTAssertTrue(guidance.shouldRecommendCapture(positionSigma: 0.1, calibrated: true))
        guidance.observe(position: ARPlanar(x: 101, y: 0), timestamp: 6, trackingNormal: true)
        XCTAssertTrue(guidance.recoveredTracking)
        guidance.acceptControlCapture()
        XCTAssertFalse(guidance.recoveredTracking)
        guidance.trackingUnavailable()
        guidance.observe(position: ARPlanar(x: 200, y: 0), timestamp: 7, trackingNormal: true)
        XCTAssertEqual(guidance.cumulativeDistance, 3)
        XCTAssertTrue(guidance.recoveredTracking)
    }

    func testInvalidAndOutOfOrderPosesCannotAddTravelOrTriggerRecovery() {
        var guidance = DriftGuidance()
        guidance.observe(position: ARPlanar(x: 0, y: 0), timestamp: 2, trackingNormal: true)
        guidance.observe(position: ARPlanar(x: 99, y: 0), timestamp: 1, trackingNormal: false)
        guidance.observe(position: ARPlanar(x: 99, y: 0), timestamp: 2, trackingNormal: true)
        guidance.observe(position: ARPlanar(x: .nan, y: 0), timestamp: 3, trackingNormal: true)
        guidance.observe(position: ARPlanar(x: 99, y: 0), timestamp: .infinity, trackingNormal: true)
        guidance.observe(position: ARPlanar(x: 3, y: 4), timestamp: 4, trackingNormal: true)
        XCTAssertEqual(guidance.cumulativeDistance, 5)
        XCTAssertFalse(guidance.recoveredTracking)
    }

    func testSampleSummaryReportsActualSpreadIncludingOutlierAndPartialCapture() throws {
        XCTAssertEqual(GroundCaptureSummary(samples: []).count, 0)
        XCTAssertNil(GroundCaptureSummary(samples: []).maximumDeviation)
        let samples: [SIMD3<Double>] = [
            .zero, .zero, .zero, .zero, .zero, .zero, SIMD3(0.3, 0.4, 0)
        ]
        let summary = GroundCaptureSummary(samples: samples)
        XCTAssertEqual(summary.count, 7)
        let maximumDeviation = try XCTUnwrap(summary.maximumDeviation)
        XCTAssertEqual(maximumDeviation, 0.5, accuracy: 1e-12)
        let partial = GroundCaptureSummary(samples: [SIMD3(1, 2, 3)])
        XCTAssertEqual(partial.count, 1)
        XCTAssertEqual(partial.maximumDeviation, 0)
    }
}
