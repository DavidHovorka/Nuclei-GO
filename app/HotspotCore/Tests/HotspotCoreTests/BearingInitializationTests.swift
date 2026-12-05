import Foundation
import XCTest
@testable import HotspotCore

final class BearingInitializationTests: XCTestCase {
    private func observation(
        id: String, target: EN, user: EN, theta: Double,
        pointSigma: Double = 0.144, errorDeg: Double = 0, userAR: ARPlanar = ARPlanar(x: 0, y: 0)
    ) -> BearingObservation {
        let shift = rotated(EN(e: userAR.x, n: userAR.y), theta)
        let station = EN(e: user.e + shift.e, n: user.n + shift.n)
        let mapAngle = atan2(target.n - station.n, target.e - station.e)
        let azimuth = wrapped(mapAngle - theta + errorDeg * Double.pi / 180.0)
        return BearingObservation(id: id, target: target, azimuthAR: azimuth, pointSigma: pointSigma, userAR: userAR)
    }

    func testThreeBearingResectionInitializesHeadingAndPositionWithWeakGPSPrior() throws {
        let trueUser = EN(e: 0, n: 0)
        let trueTheta = 0.3
        let prior = BearingPositionPrior(position: EN(e: 4, n: -3), sigma: 10)
        let targets: [(String, EN)] = [
            ("a", EN(e: 60, n: 0)),
            ("b", EN(e: -30, n: 60)),
            ("c", EN(e: -40, n: -50))
        ]
        let observations = targets.map { pair in
            observation(id: pair.0, target: pair.1, user: trueUser, theta: trueTheta)
        }

        let result = BearingInitializer.solve(observations: observations, prior: prior)
        XCTAssertEqual(result.status, .initialized)
        XCTAssertTrue(result.usedPrior)
        XCTAssertEqual(result.inlierIDs, ["a", "b", "c"])
        XCTAssertTrue(result.outlierIDs.isEmpty)

        let solution = try XCTUnwrap(result.solution)
        XCTAssertEqual(solution.alignment.theta, trueTheta, accuracy: 0.01)
        XCTAssertLessThan(hypot(solution.userPosition.e - trueUser.e, solution.userPosition.n - trueUser.n), 0.5)
        XCTAssertLessThan(solution.sigmaPosM, prior.sigma / 3.0)
        XCTAssertLessThan(solution.sigmaThetaRad * 180.0 / Double.pi, 2.0)

        var filter = GeoAlignFilter()
        filter.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 0)
        XCTAssertTrue(filter.updateGPS(prior.position, horizontalAccuracy: 10, timestamp: 0))
        XCTAssertFalse(filter.isInitialized)
        XCTAssertTrue(filter.hasPositionEstimate)
        XCTAssertFalse(filter.hasHeadingEstimate)

        XCTAssertTrue(filter.applyBearingInitialization(solution, userAR: ARPlanar(x: 0, y: 0)))
        XCTAssertTrue(filter.isInitialized)
        XCTAssertFalse(filter.isControlPointCalibrated)
        let position = filter.alignment.toMap(ARPlanar(x: 0, y: 0))
        XCTAssertLessThan(hypot(position.e, position.n), 0.5)
        XCTAssertEqual(filter.alignment.theta, trueTheta, accuracy: 0.01)
    }

    func testThreeBearingResectionWorksWithoutGPSAcrossPiWrapAndMinorStationShift() throws {
        let trueUser = EN(e: 12, n: -8)
        let trueTheta = 3.10
        let observations: [BearingObservation] = [
            observation(id: "a", target: EN(e: 72, n: -8), user: trueUser, theta: trueTheta, userAR: ARPlanar(x: 0, y: 0)),
            observation(id: "b", target: EN(e: -18, n: 52), user: trueUser, theta: trueTheta, userAR: ARPlanar(x: 1.0, y: 0.5)),
            observation(id: "c", target: EN(e: -28, n: -58), user: trueUser, theta: trueTheta, userAR: ARPlanar(x: -0.5, y: 1.0))
        ]

        let result = BearingInitializer.solve(observations: observations, prior: nil)
        XCTAssertEqual(result.status, .initialized)
        XCTAssertFalse(result.usedPrior)
        XCTAssertEqual(result.minimumRequired, 3)

        let solution = try XCTUnwrap(result.solution)
        let thetaError = abs(wrapped(solution.alignment.theta - trueTheta))
        XCTAssertLessThan(thetaError, 1e-4)
        XCTAssertLessThan(hypot(solution.userPosition.e - trueUser.e, solution.userPosition.n - trueUser.n), 0.05)
    }

    func testTwoWellSpreadBearingsWithGPSInitializeAndThirdBearingRefinesPosition() throws {
        let trueUser = EN(e: 0, n: 0)
        let trueTheta = 0.3
        let prior = BearingPositionPrior(position: EN(e: 4, n: -3), sigma: 10)
        let firstTwo: [BearingObservation] = [
            observation(id: "a", target: EN(e: 60, n: 0), user: trueUser, theta: trueTheta),
            observation(id: "b", target: EN(e: 0, n: 60), user: trueUser, theta: trueTheta)
        ]

        let result = BearingInitializer.solve(observations: firstTwo, prior: prior)
        XCTAssertEqual(result.status, .initialized)
        let solution = try XCTUnwrap(result.solution)
        XCTAssertLessThan(abs(wrapped(solution.alignment.theta - trueTheta)), 0.1)

        var filter = GeoAlignFilter()
        filter.predict(userAR: ARPlanar(x: 0, y: 0), timestamp: 0)
        XCTAssertTrue(filter.applyBearingInitialization(solution, userAR: ARPlanar(x: 0, y: 0)))
        let posSigmaAfterTwo = filter.sigmaPos

        let thirdTarget = EN(e: -40, n: -50)
        let thirdAzimuth = wrapped(atan2(thirdTarget.n, thirdTarget.e) - trueTheta)
        let thirdSigma = try XCTUnwrap(BearingSighting.angularSigma(pointSigma: 0.144, distance: hypot(-40, -50)))
        XCTAssertTrue(filter.updateBearing(target: thirdTarget, azimuthAR: thirdAzimuth, sigma: thirdSigma))

        let refined = filter.alignment.toMap(ARPlanar(x: 0, y: 0))
        XCTAssertLessThan(hypot(refined.e, refined.n), 1.0)
        XCTAssertEqual(filter.alignment.theta, trueTheta, accuracy: 0.015)
        XCTAssertLessThan(filter.sigmaPos, posSigmaAfterTwo / 3.0)
    }

    func testRejectsInsufficientBearingsAndWeakPrior() {
        let trueUser = EN(e: 0, n: 0)
        let trueTheta = 0.3
        let obsA = observation(id: "a", target: EN(e: 60, n: 0), user: trueUser, theta: trueTheta)
        let obsB = observation(id: "b", target: EN(e: 0, n: 60), user: trueUser, theta: trueTheta)

        let oneWithGPS = BearingInitializer.solve(
            observations: [obsA], prior: BearingPositionPrior(position: EN(e: 1, n: 1), sigma: 8))
        XCTAssertEqual(oneWithGPS.status, .insufficientBearings)
        XCTAssertEqual(oneWithGPS.minimumRequired, 2)
        XCTAssertNil(oneWithGPS.solution)

        let twoNoGPS = BearingInitializer.solve(observations: [obsA, obsB], prior: nil)
        XCTAssertEqual(twoNoGPS.status, .insufficientBearings)
        XCTAssertEqual(twoNoGPS.minimumRequired, 3)
        XCTAssertNil(twoNoGPS.solution)

        let twoUselessGPS = BearingInitializer.solve(
            observations: [obsA, obsB], prior: BearingPositionPrior(position: EN(e: 1, n: 1), sigma: 80))
        XCTAssertEqual(twoUselessGPS.status, .insufficientBearings)
        XCTAssertFalse(twoUselessGPS.usedPrior)
        XCTAssertEqual(twoUselessGPS.minimumRequired, 3)
    }

    func testRejectsBadGeometrySmallAngleDangerCircleAndTooCloseCoarsePoint() {
        let trueUser = EN(e: 0, n: 0)
        let trueTheta = 0.3
        let prior = BearingPositionPrior(position: EN(e: 2, n: -2), sigma: 10)

        let smallAngleTwo: [BearingObservation] = [
            observation(id: "a", target: EN(e: 60, n: 0), user: trueUser, theta: trueTheta),
            observation(id: "b", target: EN(e: 60, n: 10), user: trueUser, theta: trueTheta)
        ]
        let smallResult = BearingInitializer.solve(observations: smallAngleTwo, prior: prior)
        XCTAssertEqual(smallResult.status, .poorGeometry)
        XCTAssertNil(smallResult.solution)

        let narrowConeThree: [BearingObservation] = [
            observation(id: "a", target: EN(e: 60, n: 0), user: trueUser, theta: trueTheta),
            observation(id: "b", target: EN(e: 70, n: 8), user: trueUser, theta: trueTheta),
            observation(id: "c", target: EN(e: 80, n: 16), user: trueUser, theta: trueTheta)
        ]
        let narrowResult = BearingInitializer.solve(observations: narrowConeThree, prior: prior)
        XCTAssertEqual(narrowResult.status, .poorGeometry)
        XCTAssertNil(narrowResult.solution)

        // All three targets and observer lie on the circle centered at (30, 0) with radius 30 m.
        let dangerCircle: [BearingObservation] = [
            observation(id: "a", target: EN(e: 30, n: 30), user: trueUser, theta: trueTheta),
            observation(id: "b", target: EN(e: 60, n: 0), user: trueUser, theta: trueTheta),
            observation(id: "c", target: EN(e: 30, n: -30), user: trueUser, theta: trueTheta)
        ]
        let dangerResult = BearingInitializer.solve(observations: dangerCircle, prior: nil)
        XCTAssertEqual(dangerResult.status, .poorGeometry)
        XCTAssertNil(dangerResult.solution)

        // Coarse point (sigma 3 m) at 5 m distance violates BearingSighting minimum range (11.2 m).
        let tooClose: [BearingObservation] = [
            observation(id: "close", target: EN(e: 5, n: 0), user: trueUser, theta: trueTheta, pointSigma: 3.0),
            observation(id: "far", target: EN(e: 0, n: 60), user: trueUser, theta: trueTheta, pointSigma: 0.144)
        ]
        let closeResult = BearingInitializer.solve(observations: tooClose, prior: prior)
        XCTAssertEqual(closeResult.status, .poorGeometry)
        XCTAssertNil(closeResult.solution)
    }

    func testRejectsOutlierBearingAndRecoversSolutionWhenConsensusExists() throws {
        let trueUser = EN(e: 0, n: 0)
        let trueTheta = 0.3
        let prior10 = BearingPositionPrior(position: EN(e: 4, n: -3), sigma: 10)

        let fourWithOutlier: [BearingObservation] = [
            observation(id: "a", target: EN(e: 60, n: 0), user: trueUser, theta: trueTheta),
            observation(id: "b", target: EN(e: -30, n: 60), user: trueUser, theta: trueTheta),
            observation(id: "c", target: EN(e: -40, n: -50), user: trueUser, theta: trueTheta),
            observation(id: "bad", target: EN(e: 50, n: 50), user: trueUser, theta: trueTheta, errorDeg: 35)
        ]
        let fourResult = BearingInitializer.solve(observations: fourWithOutlier, prior: prior10)
        XCTAssertEqual(fourResult.status, .initialized)
        XCTAssertEqual(fourResult.inlierIDs, ["a", "b", "c"])
        XCTAssertEqual(fourResult.outlierIDs, ["bad"])
        let fourSolution = try XCTUnwrap(fourResult.solution)
        XCTAssertEqual(fourSolution.alignment.theta, trueTheta, accuracy: 0.01)
        XCTAssertLessThan(hypot(fourSolution.userPosition.e, fourSolution.userPosition.n), 0.5)

        let fiveNoGPSOutlier: [BearingObservation] = [
            observation(id: "a", target: EN(e: 60, n: 0), user: trueUser, theta: trueTheta),
            observation(id: "b", target: EN(e: -30, n: 60), user: trueUser, theta: trueTheta),
            observation(id: "c", target: EN(e: -40, n: -50), user: trueUser, theta: trueTheta),
            observation(id: "d", target: EN(e: 30, n: -50), user: trueUser, theta: trueTheta),
            observation(id: "bad", target: EN(e: 50, n: 50), user: trueUser, theta: trueTheta, errorDeg: 25)
        ]
        let fiveResult = BearingInitializer.solve(observations: fiveNoGPSOutlier, prior: nil)
        XCTAssertEqual(fiveResult.status, .initialized)
        XCTAssertEqual(fiveResult.outlierIDs, ["bad"])
        let fiveSolution = try XCTUnwrap(fiveResult.solution)
        XCTAssertEqual(fiveSolution.alignment.theta, trueTheta, accuracy: 0.01)

        let twoWithOutlier: [BearingObservation] = [
            observation(id: "a", target: EN(e: 60, n: 0), user: trueUser, theta: trueTheta),
            observation(id: "bad", target: EN(e: 0, n: 60), user: trueUser, theta: trueTheta, errorDeg: 70)
        ]
        let twoResult = BearingInitializer.solve(observations: twoWithOutlier, prior: prior10)
        XCTAssertEqual(twoResult.status, .inconsistent)
        XCTAssertNil(twoResult.solution)

        // Three bearings with a tighter GPS prior and one outlier recover the clean pair.
        let threeWithOutlier: [BearingObservation] = [
            observation(id: "a", target: EN(e: 60, n: 0), user: trueUser, theta: trueTheta),
            observation(id: "b", target: EN(e: 0, n: 60), user: trueUser, theta: trueTheta),
            observation(id: "bad", target: EN(e: -50, n: 0), user: trueUser, theta: trueTheta, errorDeg: 35)
        ]
        let threeResult = BearingInitializer.solve(
            observations: threeWithOutlier,
            prior: BearingPositionPrior(position: EN(e: 2, n: -1.5), sigma: 5))
        XCTAssertEqual(threeResult.status, .initialized)
        XCTAssertEqual(threeResult.inlierIDs, ["a", "b"])
        XCTAssertEqual(threeResult.outlierIDs, ["bad"])
    }

    func testDiagnosticsStayCoordinateFreeAndFilterRejectsInvalidOrLockedInitialization() throws {
        let trueUser = EN(e: 0, n: 0)
        let trueTheta = 0.25
        let observations: [BearingObservation] = [
            observation(id: "a", target: EN(e: 60, n: 0), user: trueUser, theta: trueTheta),
            observation(id: "b", target: EN(e: -30, n: 60), user: trueUser, theta: trueTheta),
            observation(id: "c", target: EN(e: -40, n: -50), user: trueUser, theta: trueTheta)
        ]
        let result = BearingInitializer.solve(observations: observations, prior: nil)
        let fields = result.diagnosticFields
        XCTAssertEqual(fields["status"], "initialized")
        XCTAssertEqual(fields["inlier_count"], "3")
        XCTAssertEqual(fields["outlier_count"], "0")
        XCTAssertNil(fields["east"])
        XCTAssertNil(fields["north"])
        XCTAssertNil(fields["latitude"])
        XCTAssertNil(fields["longitude"])

        let solution = try XCTUnwrap(result.solution)
        // Non-SPD covariance must be rejected.
        let badCovariance = BearingInitializationSolution(
            alignment: solution.alignment, userPosition: solution.userPosition, referenceAR: solution.referenceAR,
            covariance: [1, 10, 0, 10, 1, 0, 0, 0, 1],
            sigmaThetaRad: solution.sigmaThetaRad, sigmaPosM: solution.sigmaPosM,
            angularSpanDeg: solution.angularSpanDeg, chiSquare: solution.chiSquare,
            chiSquareLimit: solution.chiSquareLimit, maxResidualDeg: solution.maxResidualDeg,
            inlierIDs: solution.inlierIDs, outlierIDs: solution.outlierIDs, usedPrior: false)
        var filter = GeoAlignFilter()
        XCTAssertFalse(filter.applyBearingInitialization(badCovariance, userAR: ARPlanar(x: 0, y: 0)))
        XCTAssertFalse(filter.isInitialized)

        // Locked ground-control calibration must not be overwritten by bearing initialization.
        let user = ARPlanar(x: 0, y: 0)
        filter.predict(userAR: user, timestamp: 0)
        filter.updateControlPoint(pointAR: user, userAR: user, map: EN(e: 0, n: 0), sigma: 0.144)
        filter.updateControlPoint(pointAR: ARPlanar(x: 40, y: 0), userAR: user, map: EN(e: 40, n: 0), sigma: 0.144)
        XCTAssertTrue(filter.isControlPointCalibrated)
        XCTAssertFalse(filter.applyBearingInitialization(solution, userAR: user))
    }
}
