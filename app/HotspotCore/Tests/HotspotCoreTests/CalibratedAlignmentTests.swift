import Foundation
import XCTest
@testable import HotspotCore

final class CalibratedAlignmentTests: XCTestCase {
    func testBiasedGNSSCannotMoveOrRotateSurveyedFitDuringLongWalk() {
        // NTK-sized geometry and uncertainty, including many more outliers than the GPS recovery limit.
        var filter = GeoAlignFilter()
        let truth = Alignment(theta: 0.4, t: EN(e: 20, n: -10))
        let a = ARPlanar(x: 0, y: 0)
        let b = ARPlanar(x: 80, y: 0)
        filter.predict(userAR: a, timestamp: 0)
        filter.updateControlPoint(pointAR: a, userAR: a, map: truth.toMap(a), sigma: 0.144)
        filter.updateControlPoint(pointAR: b, userAR: a, map: truth.toMap(b), sigma: 0.144)
        XCTAssertTrue(filter.isControlPointCalibrated)
        let initialSigma = filter.sigmaPos
        for step in 1...120 {
            let user = ARPlanar(x: Double(step), y: 10 * sin(Double(step) / 20))
            filter.predict(userAR: user, timestamp: Double(step))
            let mapped = truth.toMap(user)
            XCTAssertFalse(filter.updateGPS(EN(e: mapped.e + 25, n: mapped.n - 15),
                                            horizontalAccuracy: 1, timestamp: Double(step)))
            XCTAssertFalse(filter.updateCompass(trueHeadingDeg: 180, accuracyDeg: 5, deviceYawAR: 0))
            XCTAssertEqual(filter.alignment.theta, truth.theta, accuracy: 1e-10)
            XCTAssertEqual(filter.alignment.t.e, truth.t.e, accuracy: 1e-9)
            XCTAssertEqual(filter.alignment.t.n, truth.t.n, accuracy: 1e-9)
        }
        // Freezing external corrections must not falsely freeze uncertainty about accumulated VIO drift.
        XCTAssertGreaterThan(filter.sigmaPos, initialSigma)
        filter.onSessionReset(userAR: a, timestamp: 121)
        XCTAssertFalse(filter.isControlPointCalibrated)
        XCTAssertTrue(filter.updateGPS(filter.alignment.toMap(a), horizontalAccuracy: 3, timestamp: 122))
        XCTAssertTrue(filter.updateCompass(trueHeadingDeg: 0, accuracyDeg: 5, deviceYawAR: 0))
    }

    func testDegeneratePointsDoNotDisableCoarseSensors() {
        var filter = GeoAlignFilter()
        let point = ARPlanar(x: 0, y: 0)
        filter.predict(userAR: point, timestamp: 0)
        filter.updateControlPoint(pointAR: point, userAR: point, map: EN(e: 0, n: 0), sigma: 0.1)
        filter.updateControlPoint(pointAR: point, userAR: point, map: EN(e: 10, n: 0), sigma: 0.1)
        XCTAssertFalse(filter.isControlPointCalibrated)
        XCTAssertTrue(filter.updateGPS(EN(e: 0, n: 0), horizontalAccuracy: 3, timestamp: 1))
        XCTAssertTrue(filter.updateCompass(trueHeadingDeg: 0, accuracyDeg: 5, deviceYawAR: 0))
    }

    func testExplicitResampleStillCorrectsLockedFit() {
        var filter = GeoAlignFilter()
        let a = ARPlanar(x: 0, y: 0)
        let b = ARPlanar(x: 80, y: 0)
        filter.predict(userAR: a, timestamp: 0)
        filter.updateControlPoint(pointAR: a, userAR: a, map: EN(e: 0, n: 0), sigma: 0.144)
        filter.updateControlPoint(pointAR: b, userAR: a, map: EN(e: 80, n: 0), sigma: 0.144)
        filter.updateControlPoint(pointAR: ARPlanar(x: 80, y: 2), userAR: a,
                                  map: EN(e: 80, n: 0), sigma: 0.144)
        XCTAssertTrue(filter.isControlPointCalibrated)
        XCTAssertGreaterThan(abs(filter.alignment.theta), 0.01)
    }

    func testDeliberateRefitSmoothsQuicklyWithoutSingleFrameJump() {
        var smoother = RenderSmoother(timeConstant: 0.35, maximumAngularSpeedDegrees: 30)
        let user = ARPlanar(x: 40, y: 0)
        let initial = Alignment(theta: 0, t: EN(e: 0, n: 0))
        let target = Alignment(theta: 5 * .pi / 180, t: EN(e: 1, n: -1))
        _ = smoother.step(target: initial, userAR: user, dt: 0.1)
        let first = smoother.step(target: target, userAR: user, dt: 0.1).shown
        XCTAssertGreaterThan(first.theta, 0)
        XCTAssertLessThan(first.theta, target.theta)
        XCTAssertLessThanOrEqual(first.theta, 3 * .pi / 180)
        var shown = first
        for _ in 0..<40 { shown = smoother.step(target: target, userAR: user, dt: 0.1).shown }
        XCTAssertEqual(shown.theta, target.theta, accuracy: 1e-5)
        XCTAssertEqual(shown.t.e, target.t.e, accuracy: 0.001)
        XCTAssertEqual(shown.t.n, target.t.n, accuracy: 0.001)
    }
}
