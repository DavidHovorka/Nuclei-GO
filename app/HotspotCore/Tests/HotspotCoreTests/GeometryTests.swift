import Foundation
import XCTest
@testable import HotspotCore

final class GeometryTests: XCTestCase {
    private let reference: [(lat: Double, lon: Double, east: Double, north: Double, convergence: Double)] = [
        (50.0966, 14.4153, 458180.41139487986, 5549534.91693988, -0.4485456681796743),
        (49.2, 16.6, 616556.553030858, 5450921.329621863, 1.211327680066306),
        (49.75, 13.38, 383300.95745564764, 5512094.49286424, -1.236575321804569),
        (50.77, 15.06, 504230.9565674443, 5624250.241851005, 0.046476814016604875),
        (48.98, 14.47, 461219.0187852851, 5425367.810422494, -0.3998796349019292),
        (49.83, 18.28, 735874.3173224583, 5524891.26704489, 2.507508180931732)
    ]

    func testProjectionAgainstPyprojGRS80() {
        for point in reference {
            let projected = Projection.utm33(lat: point.lat, lon: point.lon)
            XCTAssertEqual(projected.easting, point.east, accuracy: 0.001)
            XCTAssertEqual(projected.northing, point.north, accuracy: 0.001)
            XCTAssertEqual(Projection.gridConvergenceDeg(lat: point.lat, lon: point.lon), point.convergence, accuracy: 0.000001)
        }
    }

    func testProjectionRoundTrip() {
        for point in reference {
            let result = Projection.latLon(Projection.utm33(lat: point.lat, lon: point.lon))
            XCTAssertEqual(result.lat, point.lat, accuracy: 1e-10)
            XCTAssertEqual(result.lon, point.lon, accuracy: 1e-10)
        }
    }

    func testProjectionRejectsInvalidInputs() {
        XCTAssertTrue(Projection.utm33(lat: .nan, lon: 15).easting.isNaN)
        XCTAssertTrue(Projection.utm33(lat: 90, lon: 15).easting.isNaN)
        XCTAssertTrue(Projection.latLon(UTM33(easting: .infinity, northing: 0)).lat.isNaN)
        XCTAssertTrue(Projection.gridConvergenceDeg(lat: .nan, lon: 15).isNaN)
    }

    func testSiteAndARFramesRoundTrip() {
        let frame = SiteFrame(origin: UTM33(easting: 500000, northing: 5500000))
        let point = EN(e: 12.25, n: -32.75)
        XCTAssertEqual(frame.local(frame.utm(point)), point)
        let ar = ARPlanar(arX: 3, arZ: -5)
        XCTAssertEqual(ar, ARPlanar(x: 3, y: 5))
        let alignment = Alignment(theta: 0.7, t: point)
        let result = alignment.toAR(alignment.toMap(ar))
        XCTAssertEqual(result.x, ar.x, accuracy: 1e-12)
        XCTAssertEqual(result.y, ar.y, accuracy: 1e-12)
        XCTAssertEqual(Alignment(theta: -.pi, t: point).theta, .pi)
    }

    func testRigidFitKnownTransformWithNoise() throws {
        let truth = Alignment(theta: 0.4, t: EN(e: 12, n: -3))
        let points = [ARPlanar(x: 0, y: 0), ARPlanar(x: 50, y: 0), ARPlanar(x: 10, y: 40), ARPlanar(x: -20, y: 25)]
        let pairs = points.enumerated().map { index, point in
            let position = truth.toMap(point)
            return (ar: point, map: EN(e: position.e + (index.isMultiple(of: 2) ? 0.03 : -0.03), n: position.n + 0.02), sigma: 0.1)
        }
        let result = try RigidFit.solve(pairs: pairs)
        XCTAssertEqual(result.alignment.theta, truth.theta, accuracy: 0.002)
        XCTAssertEqual(result.alignment.t.e, truth.t.e, accuracy: 0.05)
        XCTAssertEqual(result.alignment.t.n, truth.t.n, accuracy: 0.05)
        XCTAssertLessThan(result.rmsResidual, 0.05)
        XCTAssertEqual(result.residuals.count, 4)
        XCTAssertGreaterThan(result.sigmaThetaRad, 0)
        XCTAssertEqual(result.sigmaPosM, 0.05, accuracy: 1e-12)
    }

    func testRigidFitRejectsInsufficientAndDegeneratePoints() {
        let pair = (ar: ARPlanar(x: 1, y: 2), map: EN(e: 3, n: 4), sigma: 0.2)
        XCTAssertThrowsError(try RigidFit.solve(pairs: []))
        XCTAssertThrowsError(try RigidFit.solve(pairs: [pair]))
        XCTAssertThrowsError(try RigidFit.solve(pairs: [pair, pair]))
        XCTAssertThrowsError(try RigidFit.solve(pairs: [pair, (ARPlanar(x: 5, y: 6), EN(e: 7, n: 8), 0)]))
        XCTAssertThrowsError(try RigidFit.solve(pairs: [pair, (ARPlanar(x: .nan, y: 6), EN(e: 7, n: 8), 1)]))
    }

    func testRigidFitNeverMirrorsOrChangesScale() throws {
        let points = [ARPlanar(x: 0, y: 0), ARPlanar(x: 10, y: 0), ARPlanar(x: 0, y: 4)]
        let result = try RigidFit.solve(pairs: points.map { (ar: $0, map: EN(e: -$0.x, n: $0.y), sigma: 0.1) })
        let origin = result.alignment.toMap(ARPlanar(x: 0, y: 0))
        let east = result.alignment.toMap(ARPlanar(x: 1, y: 0))
        let north = result.alignment.toMap(ARPlanar(x: 0, y: 1))
        XCTAssertEqual((east.e - origin.e) * (north.n - origin.n) - (east.n - origin.n) * (north.e - origin.e), 1, accuracy: 1e-12)
        XCTAssertGreaterThan(result.rmsResidual, 1)
    }

    func testYawSightingSignsAndUncertainty() {
        XCTAssertEqual(YawSighting.theta(userMap: EN(e: 0, n: 0), targetMap: EN(e: 0, n: 1000), rayAR: ARPlanar(x: 1, y: 0)), .pi / 2, accuracy: 1e-12)
        XCTAssertEqual(YawSighting.theta(userMap: EN(e: 0, n: 0), targetMap: EN(e: 1000, n: 0), rayAR: ARPlanar(x: 0, y: 1)), -.pi / 2, accuracy: 1e-12)
        XCTAssertEqual(YawSighting.sigma(distance: 1000, userPosSigma: 3, aimSigmaRad: 0.004), 0.005, accuracy: 1e-12)
        XCTAssertTrue(YawSighting.sigma(distance: 0, userPosSigma: 3, aimSigmaRad: 0.004).isInfinite)
        XCTAssertTrue(YawSighting.theta(userMap: EN(e: 0, n: 0), targetMap: EN(e: 0, n: 0), rayAR: ARPlanar(x: 1, y: 0)).isNaN)
    }

    func testSafetyMarginConservativeInvalidInputs() {
        XCTAssertEqual(SafetyMargin.radius(distance: 100, sigmaPos: 3, sigmaTheta: 0.04), 14, accuracy: 1e-12)
        XCTAssertTrue(SafetyMargin.radius(distance: 100, sigmaPos: .nan, sigmaTheta: 0).isInfinite)
        XCTAssertTrue(SafetyMargin.radius(distance: -1, sigmaPos: 1, sigmaTheta: 0).isInfinite)
    }

    func testBoundaryCovariancePropagationMatchesCorrelatedFit() {
        var filter = GeoAlignFilter()
        let user = ARPlanar(x: 0, y: 50)
        filter.predict(userAR: user, timestamp: 0)
        filter.updateControlPoint(pointAR: ARPlanar(x: -5, y: 0), userAR: user, map: EN(e: -5, n: 0), sigma: 1)
        filter.updateControlPoint(pointAR: ARPlanar(x: 5, y: 0), userAR: user, map: EN(e: 5, n: 0), sigma: 1)
        let exact = 2 * filter.positionSigma(atMap: EN(e: 0, n: 100))
        let conservative = SafetyMargin.radius(distance: 50, sigmaPos: filter.sigmaPos, sigmaTheta: filter.sigmaTheta, k: 2)
        XCTAssertEqual(exact, 2 * sqrt(200.5), accuracy: 1e-9)
        XCTAssertGreaterThanOrEqual(conservative, exact - 1e-9)
    }

    func testRenderSmootherCapsStepsAndSignalsCrossfade() {
        var smoother = RenderSmoother()
        let user = ARPlanar(x: 100, y: -50)
        let initial = Alignment(theta: 0, t: EN(e: 0, n: 0))
        _ = smoother.step(target: initial, userAR: user, dt: 0.1)
        let target = Alignment(theta: 1, t: EN(e: 80, n: 20))
        var previous = initial
        var lastDistance = Double.infinity
        for _ in 0..<1000 {
            let result = smoother.step(target: target, userAR: user, dt: 0.1)
            let before = previous.toMap(user)
            let after = result.shown.toMap(user)
            XCTAssertLessThanOrEqual(hypot(after.e - before.e, after.n - before.n), 0.25000001)
            XCTAssertLessThanOrEqual(abs(wrapped(result.shown.theta - previous.theta)), 0.05000001)
            let desired = target.toMap(user)
            let distance = hypot(after.e - desired.e, after.n - desired.n)
            XCTAssertLessThanOrEqual(distance, lastDistance)
            lastDistance = distance
            previous = result.shown
        }
        XCTAssertLessThan(lastDistance, 0.001)
        let large = smoother.step(target: Alignment(theta: 1, t: EN(e: 200, n: 20)), userAR: user, dt: 10)
        XCTAssertTrue(large.needsCrossfade)
        let frozen = smoother.step(target: initial, userAR: user, dt: .nan)
        XCTAssertEqual(frozen.shown.t, large.shown.t)
    }

    func testRenderSmootherShortestAngleAcrossWrap() {
        var smoother = RenderSmoother(timeConstant: 0.1)
        let user = ARPlanar(x: 0, y: 0)
        _ = smoother.step(target: Alignment(theta: .pi - 0.01, t: EN(e: 0, n: 0)), userAR: user, dt: 0.1)
        let result = smoother.step(target: Alignment(theta: -.pi + 0.01, t: EN(e: 0, n: 0)), userAR: user, dt: 0.1)
        XCTAssertLessThan(abs(wrapped(result.shown.theta - .pi)), 0.01)
    }

    func testUninitializedFramesDoNotSeedSmootherBeforeHundredMetreFirstFix() throws {
        var smoother = RenderSmoother()
        let user = ARPlanar(x: 5, y: 2)
        let placeholder = Alignment(theta: 0, t: EN(e: 0, n: 0))
        let target = Alignment(theta: 0, t: EN(e: 100, n: 0))
        // Cover startup and a loss of initialization after an alignment was already displayed.
        for _ in 0..<2 {
            for _ in 0..<20 {
                XCTAssertNil(smoother.stepIfInitialized(target: placeholder, userAR: user, dt: 0.1, isInitialized: false))
                XCTAssertNil(smoother.lastSnap)
            }
            let shown = try XCTUnwrap(smoother.stepIfInitialized(target: target, userAR: user, dt: 0.1, isInitialized: true))
            XCTAssertEqual(shown.shown.t, target.t)
            XCTAssertEqual(shown.shown.theta, target.theta)
            XCTAssertEqual(smoother.lastSnap, .initial)
            XCTAssertFalse(shown.needsCrossfade)
        }
    }

    func testRenderSmootherSnapsOnFirstStepResetAndLargeJump() {
        var smoother = RenderSmoother()
        let user = ARPlanar(x: 5, y: 2)
        let near = Alignment(theta: 0.3, t: EN(e: 4, n: -3))
        XCTAssertEqual(smoother.step(target: near, userAR: user, dt: 0.1).shown.t.e, 4, accuracy: 1e-9)
        XCTAssertEqual(smoother.lastSnap, .initial)
        _ = smoother.step(target: Alignment(theta: 0.3, t: EN(e: 6, n: -3)), userAR: user, dt: 0.1)
        XCTAssertNil(smoother.lastSnap)
        let far = Alignment(theta: 0.3, t: EN(e: 44_000, n: 500))
        let jumped = smoother.step(target: far, userAR: user, dt: 0.1)
        XCTAssertEqual(smoother.lastSnap, .jump)
        XCTAssertGreaterThan(smoother.lastSnapDistance, 40_000)
        XCTAssertEqual(jumped.shown.t.e, 44_000, accuracy: 1e-9)
        XCTAssertFalse(jumped.needsCrossfade)
        smoother.reset()
        _ = smoother.step(target: near, userAR: user, dt: 0.1)
        XCTAssertEqual(smoother.lastSnap, .initial)
    }
}
