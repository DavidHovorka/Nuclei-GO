import Foundation
import XCTest
@testable import HotspotCore

final class FilterTests: XCTestCase {
    func testCompassConvertsClockwiseTrueAzimuthAndGridConvergence() {
        var filter = GeoAlignFilter(config: FilterConfig(gridConvergenceDeg: -0.445))
        XCTAssertTrue(filter.updateCompass(trueHeadingDeg: 90, accuracyDeg: 5, deviceYawAR: 0))
        XCTAssertEqual(filter.alignment.theta, -90.445 * .pi / 180, accuracy: 1e-12)
        let cameraRay = ARPlanar(arX: 0, arZ: -1)
        let projected = filter.alignment.toMap(cameraRay)
        XCTAssertGreaterThan(projected.e, 0.99)
        XCTAssertLessThan(projected.n, 0)
        var rotatedFilter = GeoAlignFilter(config: FilterConfig(gridConvergenceDeg: -0.445))
        _ = rotatedFilter.updateCompass(trueHeadingDeg: 0, accuracyDeg: 5, deviceYawAR: .pi / 2)
        XCTAssertEqual(rotatedFilter.alignment.theta, -90.445 * .pi / 180, accuracy: 1e-12)
    }

    func testSyntheticTrajectoryConvergesAndControlsCalibrate() {
        var filter = GeoAlignFilter()
        let truth = Alignment(theta: -0.3, t: EN(e: 20, n: -10))
        var user = ARPlanar(x: 0, y: 0)
        for step in 0...180 {
            let time = Double(step)
            user = ARPlanar(x: 25 * sin(time / 40), y: time / 4)
            let position = truth.toMap(user)
            filter.predict(userAR: user, timestamp: time)
            _ = filter.updateGPS(EN(e: position.e + 1.5 + 2 * sin(time * 1.7), n: position.n - 1 + 2 * cos(time * 1.3)), horizontalAccuracy: 3, timestamp: time)
            _ = filter.updateCompass(trueHeadingDeg: 0.3 * 180 / .pi + 2 * sin(time * 0.7), accuracyDeg: 8, deviceYawAR: 0)
        }
        XCTAssertTrue(filter.isInitialized)
        let expected = truth.toMap(user)
        let coarse = filter.alignment.toMap(user)
        XCTAssertLessThan(hypot(coarse.e - expected.e, coarse.n - expected.n), 4)
        XCTAssertLessThan(abs(wrapped(filter.alignment.theta - truth.theta)), 0.08)
        let first = ARPlanar(x: user.x - 25, y: user.y)
        let second = ARPlanar(x: user.x + 25, y: user.y)
        filter.updateControlPoint(pointAR: first, userAR: user, map: truth.toMap(first), sigma: 0.2)
        filter.updateControlPoint(pointAR: second, userAR: user, map: truth.toMap(second), sigma: 0.2)
        XCTAssertLessThan(filter.sigmaPos, 0.5)
        let calibrated = filter.alignment.toMap(user)
        XCTAssertLessThan(hypot(calibrated.e - expected.e, calibrated.n - expected.n), 0.5)
        XCTAssertLessThan(filter.sigmaTheta, 0.01)
        let newUser = ARPlanar(x: 0, y: 0)
        filter.onSessionReset(userAR: newUser, timestamp: 180)
        XCTAssertEqual(filter.alignment.toMap(newUser).e, calibrated.e, accuracy: 1e-10)
        XCTAssertEqual(filter.alignment.toMap(newUser).n, calibrated.n, accuracy: 1e-10)
        XCTAssertFalse(filter.isInitialized)
        XCTAssertEqual(filter.sigmaTheta, .pi, accuracy: 1e-12)
        filter.predict(userAR: newUser, timestamp: 181)
        filter.updateYaw(theta: -0.8, sigma: 0.002)
        XCTAssertTrue(filter.isInitialized)
        XCTAssertEqual(filter.alignment.toMap(newUser), calibrated)
    }

    func testGPSRejectsEightOutliersThenRecovers() {
        var filter = GeoAlignFilter()
        XCTAssertTrue(filter.updateGPS(EN(e: 0, n: 0), horizontalAccuracy: 1, timestamp: 0))
        for step in 1...8 {
            XCTAssertFalse(filter.updateGPS(EN(e: 500, n: 500), horizontalAccuracy: 1, timestamp: Double(step)))
        }
        XCTAssertTrue(filter.updateGPS(EN(e: 500, n: 500), horizontalAccuracy: 1, timestamp: 9))
        XCTAssertFalse(filter.updateGPS(EN(e: 0, n: 0), horizontalAccuracy: 1, timestamp: 9))
    }

    func testCompassRejectsEightOutliersThenRecovers() {
        var filter = GeoAlignFilter()
        filter.updateYaw(theta: 0, sigma: 0.001)
        for _ in 0..<8 { XCTAssertFalse(filter.updateCompass(trueHeadingDeg: 180, accuracyDeg: 1, deviceYawAR: 0)) }
        XCTAssertTrue(filter.updateCompass(trueHeadingDeg: 180, accuracyDeg: 1, deviceYawAR: 0))
    }

    func testInvalidMeasurementsNeverPoisonState() {
        var filter = GeoAlignFilter()
        filter.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 0)
        _ = filter.updateGPS(EN(e: 2, n: 3), horizontalAccuracy: 3, timestamp: 0)
        _ = filter.updateCompass(trueHeadingDeg: 0, accuracyDeg: 5, deviceYawAR: 0)
        let initial = filter.alignment
        XCTAssertFalse(filter.updateGPS(EN(e: .nan, n: 0), horizontalAccuracy: 1, timestamp: 1))
        XCTAssertFalse(filter.updateGPS(EN(e: 0, n: 0), horizontalAccuracy: -1, timestamp: 1))
        XCTAssertFalse(filter.updateCompass(trueHeadingDeg: .nan, accuracyDeg: 1, deviceYawAR: 0))
        XCTAssertFalse(filter.updateCompass(trueHeadingDeg: 0, accuracyDeg: 26, deviceYawAR: 0))
        XCTAssertFalse(filter.updateCompass(trueHeadingDeg: -1, accuracyDeg: 1, deviceYawAR: 0))
        filter.predict(userAR: ARPlanar(x: .nan, y: 0), timestamp: 1)
        filter.updateControlPoint(pointAR: ARPlanar(x: 0, y: 0), userAR: ARPlanar(x: 0, y: 0), map: EN(e: .infinity, n: 0), sigma: 1)
        filter.updateYaw(theta: .nan, sigma: 1)
        filter.onSessionReset(userAR: ARPlanar(x: .nan, y: 0), timestamp: 1)
        filter.onSessionReset(userAR: ARPlanar(x: 0, y: 0), timestamp: .nan)
        XCTAssertEqual(filter.alignment.theta, initial.theta)
        XCTAssertEqual(filter.alignment.t, initial.t)
        XCTAssertTrue(filter.sigmaPos.isFinite)
    }

    func testPredictionNoiseGrowsWithDistanceAndTimeOrderIsPreserved() {
        var stationary = GeoAlignFilter()
        stationary.updateYaw(theta: 0, sigma: 0.001)
        _ = stationary.updateGPS(EN(e: 0, n: 0), horizontalAccuracy: 1, timestamp: 0)
        stationary.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 0)
        var moving = stationary
        stationary.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 10)
        moving.predict(userAR: ARPlanar(x: 100, y: 0), timestamp: 10)
        XCTAssertGreaterThan(moving.sigmaPos, stationary.sigmaPos)
        XCTAssertGreaterThan(moving.sigmaTheta, stationary.sigmaTheta)
        let before = moving.alignment.toMap(ARPlanar(x: 100, y: 0))
        moving.predict(userAR: ARPlanar(x: 500, y: 500), timestamp: 9)
        XCTAssertEqual(moving.alignment.toMap(ARPlanar(x: 100, y: 0)), before)
    }

    func testControlPointsWorkWithoutGPSAndAcrossUserMovement() {
        var filter = GeoAlignFilter()
        let truth = Alignment(theta: 1, t: EN(e: -40, n: 70))
        let first = ARPlanar(x: 0, y: 0)
        let second = ARPlanar(x: 30, y: 40)
        filter.predict(userAR: first, timestamp: 0)
        filter.updateControlPoint(pointAR: first, userAR: first, map: truth.toMap(first), sigma: 0.2)
        filter.predict(userAR: second, timestamp: 10)
        filter.updateControlPoint(pointAR: second, userAR: second, map: truth.toMap(second), sigma: 0.2)
        XCTAssertTrue(filter.isInitialized)
        XCTAssertEqual(filter.alignment.theta, truth.theta, accuracy: 1e-12)
        XCTAssertEqual(filter.alignment.t.e, truth.t.e, accuracy: 1e-10)
        XCTAssertEqual(filter.alignment.t.n, truth.t.n, accuracy: 1e-10)
        XCTAssertLessThan(filter.sigmaPos, 0.5)
    }

    func testCompassIsIgnoredAfterTwoControlPointsFixTheRotation() {
        var filter = GeoAlignFilter()
        let truth = Alignment(theta: 0.84, t: EN(e: 3, n: -2))
        let first = ARPlanar(x: 0, y: 0)
        let second = ARPlanar(x: 2, y: 1)
        filter.predict(userAR: first, timestamp: 0)
        filter.updateControlPoint(pointAR: first, userAR: first, map: truth.toMap(first), sigma: 0.03)
        filter.updateControlPoint(pointAR: second, userAR: second, map: truth.toMap(second), sigma: 0.03)
        let fitted = filter.alignment.theta
        XCTAssertEqual(fitted, truth.theta, accuracy: 1e-9)
        for step in 1...100 {
            filter.predict(userAR: second, timestamp: Double(step) * 0.1)
            // A compass that disagrees with the calibration by 180 degrees must not rotate the map.
            XCTAssertFalse(filter.updateCompass(trueHeadingDeg: 180, accuracyDeg: 20, deviceYawAR: 0))
        }
        XCTAssertEqual(filter.alignment.theta, fitted, accuracy: 1e-12)
    }

    func testYawInnovationWrapsAtPi() {
        var filter = GeoAlignFilter()
        filter.updateYaw(theta: .pi - 0.01, sigma: 0.1)
        filter.updateYaw(theta: -.pi + 0.01, sigma: 0.1)
        XCTAssertLessThan(abs(wrapped(filter.alignment.theta - .pi)), 1e-10)
    }

    func testVIOPositionDriftIsOnePointFivePercentOfWalkedDistance() {
        var filter = GeoAlignFilter()
        filter.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 0)
        filter.updateYaw(theta: 0, sigma: 0.000001)
        _ = filter.updateGPS(EN(e: 0, n: 0), horizontalAccuracy: 1, timestamp: 0)
        let initialVariance = filter.sigmaPos * filter.sigmaPos
        for step in 1...100 { filter.predict(userAR: ARPlanar(x: Double(step), y: 0), timestamp: Double(step)) }
        let finalVariance = filter.sigmaPos * filter.sigmaPos
        XCTAssertGreaterThanOrEqual(finalVariance - initialVariance, 2.25)
    }

    func testFiniteOverflowInputsDoNotCorruptFilter() {
        var filter = GeoAlignFilter(config: FilterConfig(sigB: .greatestFiniteMagnitude, vioDrift: .greatestFiniteMagnitude, gridConvergenceDeg: .greatestFiniteMagnitude))
        filter.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 0)
        _ = filter.updateGPS(EN(e: 1, n: 2), horizontalAccuracy: 1, timestamp: 0)
        XCTAssertTrue(filter.updateCompass(trueHeadingDeg: 0, accuracyDeg: 1, deviceYawAR: 0))
        let initial = filter.alignment
        filter.predict(userAR: ARPlanar(x: .greatestFiniteMagnitude, y: .greatestFiniteMagnitude), timestamp: 1)
        XCTAssertEqual(filter.alignment.t, initial.t)
        XCTAssertEqual(filter.alignment.theta, initial.theta)
    }

    func testFirstYawAfterMotionPreservesCovarianceAndAcceptsGPS() {
        for afterReset in [false, true] {
            var filter = GeoAlignFilter()
            if afterReset {
                filter.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 0)
                filter.updateYaw(theta: 0, sigma: 0.01)
                XCTAssertTrue(filter.updateGPS(EN(e: 0, n: 0), horizontalAccuracy: 1, timestamp: 0))
                filter.onSessionReset(userAR: ARPlanar(x: 0, y: 0), timestamp: 0)
            } else {
                XCTAssertTrue(filter.updateGPS(EN(e: 0, n: 0), horizontalAccuracy: 1, timestamp: 0))
            }
            filter.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 1)
            filter.predict(userAR: ARPlanar(x: 10, y: 0), timestamp: 2)
            filter.updateYaw(theta: .pi / 2, sigma: 0.01)
            filter.updateYaw(theta: .pi / 2 + 0.01, sigma: 0.01)
            let position = filter.alignment.toMap(ARPlanar(x: 10, y: 0))
            XCTAssertLessThan(abs(position.n), 15)
            XCTAssertGreaterThan(filter.sigmaPos, 9)
            XCTAssertTrue(filter.updateGPS(EN(e: 0, n: 10), horizontalAccuracy: 1, timestamp: 3))
        }
    }

    func testResetAfterUnobservedMovementWidensPositionAndAcceptsGPS() {
        var filter = GeoAlignFilter()
        let user = ARPlanar(x: 0, y: 0)
        filter.predict(userAR: user, timestamp: 0)
        filter.updateControlPoint(pointAR: ARPlanar(x: -10, y: 0), userAR: user, map: EN(e: -10, n: 0), sigma: 0.1)
        filter.updateControlPoint(pointAR: ARPlanar(x: 10, y: 0), userAR: user, map: EN(e: 10, n: 0), sigma: 0.1)
        XCTAssertLessThan(filter.sigmaPos, 0.1)
        filter.onSessionReset(userAR: user, timestamp: 25) // 25 s without tracking: up to 50 m of walking
        filter.predict(userAR: user, timestamp: 25)
        filter.updateYaw(theta: 0, sigma: 0.01)
        XCTAssertTrue(filter.isInitialized)
        XCTAssertGreaterThanOrEqual(filter.sigmaPos, 50)
        XCTAssertTrue(filter.updateGPS(EN(e: 47, n: 0), horizontalAccuracy: 3, timestamp: 26))
        XCTAssertGreaterThan(filter.alignment.toMap(user).e, 40)
    }

    func testResetWithoutTimeReferenceDropsPositionUntilGPS() {
        var filter = GeoAlignFilter()
        let user = ARPlanar(x: 0, y: 0)
        filter.updateControlPoint(pointAR: ARPlanar(x: -10, y: 0), userAR: user, map: EN(e: -10, n: 0), sigma: 0.1)
        filter.updateControlPoint(pointAR: ARPlanar(x: 10, y: 0), userAR: user, map: EN(e: 10, n: 0), sigma: 0.1)
        XCTAssertTrue(filter.isInitialized)
        filter.onSessionReset(userAR: user, timestamp: 5)
        filter.updateYaw(theta: 0, sigma: 0.01)
        XCTAssertFalse(filter.isInitialized)
        XCTAssertTrue(filter.updateGPS(EN(e: 100, n: 0), horizontalAccuracy: 3, timestamp: 6))
        XCTAssertTrue(filter.isInitialized)
        XCTAssertGreaterThan(filter.alignment.toMap(user).e, 90)
    }

    func testUnknownHeadingUncertaintyCoversWholeWalkAtAnyFrameRate() {
        for steps in [1, 10, 1000] {
            var filter = GeoAlignFilter(config: FilterConfig(vioDrift: 0))
            XCTAssertTrue(filter.updateGPS(EN(e: 0, n: 0), horizontalAccuracy: 1, timestamp: 0))
            filter.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 0)
            for step in 1...steps {
                let fraction = Double(step) / Double(steps)
                filter.predict(userAR: ARPlanar(x: 100 * fraction, y: 0), timestamp: fraction)
            }
            XCTAssertGreaterThanOrEqual(filter.sigmaPos, 100, "steps \(steps)")
            XCTAssertLessThan(filter.sigmaPos, 100.2, "steps \(steps)")
        }
    }

    func testUnknownHeadingWalkBackAfterGPSCorrectionStillAcceptsGPS() {
        var filter = GeoAlignFilter()
        XCTAssertTrue(filter.updateGPS(EN(e: 0, n: 0), horizontalAccuracy: 1, timestamp: 0))
        filter.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 0)
        filter.predict(userAR: ARPlanar(x: 100, y: 0), timestamp: 50)
        XCTAssertTrue(filter.updateGPS(EN(e: 100, n: 0), horizontalAccuracy: 1, timestamp: 50))
        filter.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 100)
        XCTAssertGreaterThanOrEqual(filter.sigmaPos, 100)
        XCTAssertTrue(filter.updateGPS(EN(e: 0, n: 0), horizontalAccuracy: 1, timestamp: 100))
    }

    func testRepeatedControlPointTapNeverCollapsesMapSigma() {
        var single = GeoAlignFilter()
        single.updateYaw(theta: 0, sigma: 0.001)
        for _ in 0..<100 {
            single.updateControlPoint(pointAR: ARPlanar(x: 0, y: 0), userAR: ARPlanar(x: 0, y: 0), map: EN(e: 0, n: 0), sigma: 1)
        }
        XCTAssertGreaterThanOrEqual(single.sigmaPos, 0.999)

        var pair = GeoAlignFilter()
        pair.updateControlPoint(pointAR: ARPlanar(x: -5, y: 0), userAR: ARPlanar(x: 0, y: 0), map: EN(e: -5, n: 0), sigma: 1)
        for _ in 0..<100 {
            pair.updateControlPoint(pointAR: ARPlanar(x: 5, y: 0), userAR: ARPlanar(x: 0, y: 0), map: EN(e: 5, n: 0), sigma: 1)
        }
        XCTAssertEqual(pair.sigmaPos, 1 / sqrt(2), accuracy: 1e-12)
    }

    func testRepeatedStationaryGPSAndCompassRespectBiasUncertainty() {
        var gpsFilter = GeoAlignFilter()
        for step in 0..<21 {
            XCTAssertTrue(gpsFilter.updateGPS(EN(e: 0, n: 0), horizontalAccuracy: 1, timestamp: Double(step)))
        }
        XCTAssertGreaterThanOrEqual(gpsFilter.sigmaPos, 4)

        var compassFilter = GeoAlignFilter()
        for _ in 0..<20 {
            XCTAssertTrue(compassFilter.updateCompass(trueHeadingDeg: 90, accuracyDeg: 5, deviceYawAR: 0))
        }
        XCTAssertGreaterThanOrEqual(compassFilter.sigmaTheta * 180 / .pi, 10)
    }

    func testRejectedControlPointDoesNotInitializeOrResetDrift() {
        var filter = GeoAlignFilter()
        filter.updateYaw(theta: 0, sigma: 0.01)
        filter.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 0)
        filter.predict(userAR: ARPlanar(x: 10, y: 0), timestamp: 1)
        filter.updateControlPoint(pointAR: ARPlanar(x: 0, y: 0), userAR: ARPlanar(x: 10, y: 0), map: EN(e: 0, n: 0), sigma: 1e100)
        XCTAssertFalse(filter.isInitialized)
    }
}
