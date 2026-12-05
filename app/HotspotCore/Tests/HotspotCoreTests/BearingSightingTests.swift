import Foundation
import XCTest
@testable import HotspotCore

final class BearingSightingTests: XCTestCase {
    func testPrecisionUsesCombinedSigmaWithInclusiveTwoDegreeBoundary() throws {
        let threshold = 2.0 * Double.pi / 180
        XCTAssertEqual(BearingSighting.precision(angularSigma: threshold), .precise)
        XCTAssertEqual(BearingSighting.precision(angularSigma: threshold + 1e-9), .coarse)
        for invalid in [0, -1, Double.nan, Double.infinity] {
            XCTAssertNil(BearingSighting.precision(angularSigma: invalid))
        }
        // Point-only sigma is below 2 degrees, but combined with aiming it is coarse.
        let combined = try XCTUnwrap(BearingSighting.angularSigma(pointSigma: tan(1.9 * .pi / 180) * 30, distance: 30))
        XCTAssertEqual(BearingSighting.precision(angularSigma: combined), .coarse)
        let survey = try XCTUnwrap(BearingSighting.angularSigma(pointSigma: 0.144, distance: 20))
        XCTAssertEqual(BearingSighting.precision(angularSigma: survey), .precise)
    }

    func testMinimumRangeFollowsPointAccuracyAndRejectsInvalidGeometry() throws {
        XCTAssertEqual(BearingSighting.minimumDistance(pointSigma: 3), 11.196, accuracy: 0.001)
        XCTAssertNil(BearingSighting.angularSigma(pointSigma: 3, distance: 5))
        XCTAssertNotNil(BearingSighting.angularSigma(pointSigma: 3, distance: 12))
        XCTAssertNotNil(BearingSighting.angularSigma(pointSigma: 0.144, distance: 2))
        for sigma in [0, -1, Double.nan, Double.infinity] {
            XCTAssertNil(BearingSighting.angularSigma(pointSigma: sigma, distance: 30))
        }
        for distance in [0, -1, Double.nan, Double.infinity] {
            XCTAssertNil(BearingSighting.angularSigma(pointSigma: 0.144, distance: distance))
        }
        let lamp = try XCTUnwrap(BearingSighting.angularSigma(pointSigma: 3, distance: 20))
        XCTAssertEqual(lamp, hypot(.pi / 180, atan(3.0 / 20)), accuracy: 1e-12)
        let survey = try XCTUnwrap(BearingSighting.angularSigma(pointSigma: 0.144, distance: 20))
        XCTAssertLessThan(survey, lamp)
        XCTAssertLessThan(try XCTUnwrap(BearingSighting.angularSigma(pointSigma: 3, distance: 40)), lamp)
    }

    private func initializedFilter() -> GeoAlignFilter {
        var filter = GeoAlignFilter()
        filter.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 0)
        filter.updateGPS(EN(e: 4, n: -3), horizontalAccuracy: 10, timestamp: 0)
        filter.updateCompass(trueHeadingDeg: 360 - 0.1 * 180 / .pi, accuracyDeg: 20, deviceYawAR: 0)
        return filter
    }

    func testThreeIndependentBearingsRefinePositionAndHeadingFromOneStandpoint() throws {
        var filter = initializedFilter()
        let before = filter.sigmaPos
        // Known targets surround the same camera position (0, 0), with true map rotation 0.3 rad.
        for target in [EN(e: 60, n: 0), EN(e: -30, n: 60), EN(e: -40, n: -50)] {
            let user = filter.alignment.toMap(ARPlanar(x: 0, y: 0))
            let distance = hypot(target.e - user.e, target.n - user.n)
            let sigma = try XCTUnwrap(BearingSighting.angularSigma(pointSigma: 0.144, distance: distance))
            XCTAssertTrue(filter.updateBearing(target: target, azimuthAR: atan2(target.n, target.e) - 0.3, sigma: sigma))
        }
        let position = filter.alignment.toMap(ARPlanar(x: 0, y: 0))
        XCTAssertLessThan(hypot(position.e, position.n), 1)
        XCTAssertEqual(filter.alignment.theta, 0.3, accuracy: 0.01)
        XCTAssertLessThan(filter.sigmaPos, before / 3)
    }

    func testCoarsePointCountsLessAndBadBearingCannotMoveLockedGroundFit() throws {
        var survey = initializedFilter()
        var lamp = survey
        let target = EN(e: 60, n: 0)
        let accurateSigma = try XCTUnwrap(BearingSighting.angularSigma(pointSigma: 0.144, distance: 60))
        let coarseSigma = try XCTUnwrap(BearingSighting.angularSigma(pointSigma: 3, distance: 60))
        XCTAssertTrue(survey.updateBearing(target: target, azimuthAR: -0.3, sigma: accurateSigma))
        XCTAssertTrue(lamp.updateBearing(target: target, azimuthAR: -0.3, sigma: coarseSigma))
        XCTAssertLessThan(survey.sigmaTheta, lamp.sigmaTheta)

        var locked = GeoAlignFilter()
        let user = ARPlanar(x: 0, y: 0)
        locked.predict(userAR: user, timestamp: 0)
        locked.updateControlPoint(pointAR: user, userAR: user, map: EN(e: 0, n: 0), sigma: 0.144)
        locked.updateControlPoint(pointAR: ARPlanar(x: 80, y: 0), userAR: user, map: EN(e: 80, n: 0), sigma: 0.144)
        let before = locked.alignment
        XCTAssertFalse(locked.updateBearing(target: target, azimuthAR: .pi, sigma: accurateSigma))
        XCTAssertEqual(locked.alignment.theta, before.theta)
        XCTAssertTrue(locked.updateBearing(target: target, azimuthAR: 0.01, sigma: accurateSigma))
        XCTAssertTrue(locked.isControlPointCalibrated)
        XCTAssertFalse(locked.updateGPS(EN(e: 30, n: 30), horizontalAccuracy: 1, timestamp: 1))
        XCTAssertFalse(locked.updateCompass(trueHeadingDeg: 180, accuracyDeg: 5, deviceYawAR: 0))
        XCTAssertFalse(locked.updateBearing(target: target, azimuthAR: .nan, sigma: accurateSigma))
    }
}
