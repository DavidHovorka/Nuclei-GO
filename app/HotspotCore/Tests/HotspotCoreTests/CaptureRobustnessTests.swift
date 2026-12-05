import Foundation
import XCTest
@testable import HotspotCore

final class CaptureRobustnessTests: XCTestCase {
    func testSourcePreferenceAndOneSourcePerAttempt() {
        XCTAssertEqual(CaptureSource.allCases.sorted(), [.depth, .planeExisting, .planeInfinite, .planeEstimated])
        let mixed: [CaptureSource: Int] = [.planeExisting: 4, .planeInfinite: 7, .planeEstimated: 7]
        XCTAssertEqual(CaptureSourceSelection.choose(counts: mixed, minimumCount: 5), .planeInfinite)
        let withDepth: [CaptureSource: Int] = [.depth: 5, .planeExisting: 7]
        XCTAssertEqual(CaptureSourceSelection.choose(counts: withDepth, minimumCount: 5), .depth)
        let split: [CaptureSource: Int] = [.planeExisting: 4, .planeInfinite: 3]
        XCTAssertNil(CaptureSourceSelection.choose(counts: split, minimumCount: 5))
        XCTAssertNil(CaptureSourceSelection.choose(counts: [:], minimumCount: 5))
    }

    func testIncidenceAngleFromRangeAndHeight() throws {
        let straightDown = try XCTUnwrap(CaptureGeometry.incidenceDegrees(range: 1.4, verticalOffset: -1.4))
        XCTAssertEqual(straightDown, 90, accuracy: 1e-9)
        let thirty = try XCTUnwrap(CaptureGeometry.incidenceDegrees(range: 2.8, verticalOffset: -1.4))
        XCTAssertEqual(thirty, 30, accuracy: 1e-9)
        XCTAssertNil(CaptureGeometry.incidenceDegrees(range: 3, verticalOffset: 0.5))
        XCTAssertNil(CaptureGeometry.incidenceDegrees(range: .nan, verticalOffset: -1))
    }

    func testExtrapolatedPlanesNeedShortRangeAndSteepView() {
        // A phone 1.4 m above the ground: 4 m away is about 20.5 degrees, 8 m about 10 degrees.
        XCTAssertTrue(CaptureGeometry.accepts(source: .planeInfinite, range: 4, verticalOffset: -1.4))
        XCTAssertFalse(CaptureGeometry.accepts(source: .planeInfinite, range: 5, verticalOffset: -1.4))
        XCTAssertFalse(CaptureGeometry.accepts(source: .planeEstimated, range: 8, verticalOffset: -1.4))
        XCTAssertFalse(CaptureGeometry.accepts(source: .planeInfinite, range: 6.5, verticalOffset: -3))
        XCTAssertTrue(CaptureGeometry.accepts(source: .planeInfinite, range: 5.5, verticalOffset: -2.5))
        // Observed geometry and LiDAR depth keep the general ground check only.
        XCTAssertTrue(CaptureGeometry.accepts(source: .planeExisting, range: 8, verticalOffset: -1.4))
        XCTAssertTrue(CaptureGeometry.accepts(source: .depth, range: 8, verticalOffset: -1.4))
        XCTAssertFalse(CaptureGeometry.accepts(source: .planeExisting, range: 16, verticalOffset: -1.4))
        XCTAssertFalse(CaptureGeometry.accepts(source: .depth, range: 2, verticalOffset: -0.1))
        XCTAssertEqual(CaptureGeometry.grazingText, "Přibliž se a namiř víc dolů.")
    }

    func testSpreadIsNotDividedBySampleCount() {
        let one = CaptureSigma.spreadSigma(deviations: [0.1])
        let seven = CaptureSigma.spreadSigma(deviations: Array(repeating: 0.1, count: 7))
        XCTAssertEqual(one, 0.1, accuracy: 1e-12)
        XCTAssertEqual(seven, 0.1, accuracy: 1e-12)
        XCTAssertEqual(CaptureSigma.spreadSigma(deviations: [0, 0.3, 0.4]), (0.25 / 3).squareRoot(), accuracy: 1e-12)
        XCTAssertEqual(CaptureSigma.spreadSigma(deviations: []), 0)
    }

    func testCaptureSigmaGrowsWithSourceDistanceAndSpread() {
        let depth = CaptureSigma.capture(source: .depth, range: 3, deviations: [0, 0.01])
        let existing = CaptureSigma.capture(source: .planeExisting, range: 3, deviations: [0, 0.01])
        let infinite = CaptureSigma.capture(source: .planeInfinite, range: 3, deviations: [0, 0.01])
        let estimated = CaptureSigma.capture(source: .planeEstimated, range: 3, deviations: [0, 0.01])
        XCTAssertLessThan(depth, existing)
        XCTAssertLessThan(existing, infinite)
        XCTAssertLessThan(infinite, estimated)
        let near = CaptureSigma.capture(source: .planeInfinite, range: 2, deviations: [])
        let far = CaptureSigma.capture(source: .planeInfinite, range: 6, deviations: [])
        XCTAssertLessThan(near, far)
        let steady = CaptureSigma.capture(source: .planeExisting, range: 3, deviations: [0.01, 0.01])
        let shaky = CaptureSigma.capture(source: .planeExisting, range: 3, deviations: [0.2, 0.2])
        XCTAssertGreaterThan(shaky, 0.2)
        XCTAssertLessThan(steady, shaky)
        // Beyond the comfortable range the existing range term is still included.
        let beyond = CaptureSigma.capture(source: .planeExisting, range: 12, deviations: [])
        XCTAssertGreaterThanOrEqual(beyond, GroundSampling.rangeSigma(12))
    }

    func testMeasurementSigmaKeepsCatalogueSigmaAndOldRecordings() {
        // A 3 m OpenStreetMap lamp stays dominated by its catalogue sigma, but the capture part is no longer lost.
        let lamp = GroundSampling.sigma(pointSigma: 3, range: 5, captureSigma: 0.4)
        XCTAssertEqual(lamp, hypot(3, 0.4), accuracy: 1e-12)
        XCTAssertGreaterThan(lamp, 3)
        let mark = GroundSampling.sigma(pointSigma: 0.02, range: 5, captureSigma: 0.05)
        XCTAssertEqual(mark, hypot(0.1, 0.05), accuracy: 1e-12)
        // Without a capture part (older recordings) the range-only sigma is unchanged.
        XCTAssertEqual(GroundSampling.sigma(pointSigma: 3, range: 12, captureSigma: nil),
                       GroundSampling.sigma(pointSigma: 3, range: 12))
        XCTAssertEqual(GroundSampling.sigma(pointSigma: 3, range: 12, captureSigma: .nan),
                       GroundSampling.sigma(pointSigma: 3, range: 12))
    }
}
