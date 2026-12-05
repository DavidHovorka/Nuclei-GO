import Foundation
import XCTest
import HotspotCore

/// Issue #58: after VIO drift, re-sighting nearby points must correct the alignment around the user instead of
/// being averaged with samples captured before the walk.
final class StaleControlSampleTests: XCTestCase {
    /// Where AR coordinates really lie on the map before the walk.
    private let beforeWalk = Alignment(theta: 0.3, t: EN(e: 5, n: -3))
    /// After 50 m of walking the AR frame has drifted by 1.4 m and 0.6 degrees.
    private let afterWalk = Alignment(theta: 0.31, t: EN(e: 6.2, n: -3.8))
    private let mapA = EN(e: 0, n: 0)
    private let mapB = EN(e: 8, n: 0)
    private let mapC = EN(e: 0, n: 8)
    private let sigma = 0.1

    /// Samples A, B and C at the start, walks 25 m out and back (50 m tracked) and returns to the same AR
    /// coordinates, which now lie elsewhere on the map because of the drift.
    private func calibratedThenWalked() -> (filter: GeoAlignFilter, user: ARPlanar) {
        var filter = GeoAlignFilter()
        let start = beforeWalk.toAR(EN(e: 2, n: 2))
        filter.predict(userAR: start, timestamp: 0)
        for map in [mapA, mapB, mapC] {
            filter.updateControlPoint(pointAR: beforeWalk.toAR(map), userAR: start, map: map, sigma: sigma)
        }
        var time = 0.0
        for step in Array(1...25) + Array((0..<25).reversed()) {
            time += 1
            let position = ARPlanar(x: start.x + Double(step), y: start.y)
            filter.predict(userAR: position, timestamp: time)
        }
        return (filter, start)
    }

    private func errorAtUser(_ alignment: Alignment, user: ARPlanar) -> Double {
        let fitted = alignment.toMap(user)
        let truth = afterWalk.toMap(user)
        return hypot(fitted.e - truth.e, fitted.n - truth.n)
    }

    func testResightingTwoNearbyPointsAfterDriftFitsBetterThanEqualWeights() throws {
        let walked = calibratedThenWalked()
        var filter = walked.filter
        let user = walked.user
        let newA = afterWalk.toAR(mapA)
        let newB = afterWalk.toAR(mapB)
        filter.updateControlPoint(pointAR: newA, userAR: user, map: mapA, sigma: sigma)
        filter.updateControlPoint(pointAR: newB, userAR: user, map: mapB, sigma: sigma)
        XCTAssertTrue(filter.isControlPointCalibrated)

        // Previous behaviour: the re-sighted samples replace A and B but stale C keeps its full weight.
        let oldC = beforeWalk.toAR(mapC)
        let equalWeights: [(ar: ARPlanar, map: EN, sigma: Double)] = [
            (ar: newA, map: mapA, sigma: sigma), (ar: newB, map: mapB, sigma: sigma), (ar: oldC, map: mapC, sigma: sigma)
        ]
        let previous = try RigidFit.solve(pairs: equalWeights)
        let previousError = errorAtUser(previous.alignment, user: user)
        let currentError = errorAtUser(filter.alignment, user: user)
        XCTAssertGreaterThan(previousError, 0.3)
        XCTAssertLessThan(currentError, 0.1)
        XCTAssertLessThan(currentError, previousError / 3)
        XCTAssertTrue(filter.sigmaPos.isFinite)
    }

    func testRebuildWithRecordedWalkMatchesLiveAging() {
        let walked = calibratedThenWalked()
        var live = walked.filter
        let user = walked.user
        let newA = afterWalk.toAR(mapA)
        live.updateControlPoint(pointAR: newA, userAR: user, map: mapA, sigma: sigma)

        // A rebuilt filter learns the same ages from `walkedSinceCapture` instead of from its own odometer.
        var rebuilt = GeoAlignFilter()
        rebuilt.predict(userAR: user, timestamp: 0)
        rebuilt.updateControlPoint(pointAR: beforeWalk.toAR(mapB), userAR: user, map: mapB, sigma: sigma,
                                   walkedSinceCapture: 50)
        rebuilt.updateControlPoint(pointAR: beforeWalk.toAR(mapC), userAR: user, map: mapC, sigma: sigma,
                                   walkedSinceCapture: 50)
        rebuilt.updateControlPoint(pointAR: newA, userAR: user, map: mapA, sigma: sigma)
        XCTAssertEqual(rebuilt.alignment.theta, live.alignment.theta, accuracy: 1e-9)
        XCTAssertEqual(rebuilt.alignment.t.e, live.alignment.t.e, accuracy: 1e-9)
        XCTAssertEqual(rebuilt.alignment.t.n, live.alignment.t.n, accuracy: 1e-9)
    }

    private func resightedSamples(walked: Double) -> [CalibrationSample] {
        [CalibrationSample(id: "A", ar: afterWalk.toAR(mapA), map: mapA, sigma: sigma),
         CalibrationSample(id: "B", ar: beforeWalk.toAR(mapB), map: mapB, sigma: sigma, walkedSinceCapture: walked),
         CalibrationSample(id: "C", ar: beforeWalk.toAR(mapC), map: mapC, sigma: sigma, walkedSinceCapture: walked)]
    }

    func testConsistencyCheckAcceptsFreshResightAgainstAgedSamples() {
        // Without aging the 1.4 m drift looks like a bad tap and the fresh sample would be rejected.
        XCTAssertEqual(CalibrationCheck.evaluate(resightedSamples(walked: 0)).decision, .inconsistent)
        XCTAssertEqual(CalibrationCheck.evaluate(resightedSamples(walked: 50)).decision, .accepted)
        // Long walks must not turn the layout into poor geometry: it is judged at capture sigmas.
        let longWalk = CalibrationCheck.evaluate(resightedSamples(walked: 200))
        XCTAssertEqual(longWalk.decision, .accepted)
        XCTAssertLessThan(longWalk.geometryHeadingSigmaDeg, CalibrationCheck.maximumHeadingSigmaDeg)
        XCTAssertLessThan(longWalk.fitHeadingSigmaDeg, CalibrationCheck.maximumHeadingSigmaDeg)
    }

    func testAgedSamplesStillRejectAGrossMistap() {
        var samples = resightedSamples(walked: 50)
        samples[0] = CalibrationSample(id: "A", ar: ARPlanar(x: 6, y: -6), map: mapA, sigma: sigma)
        XCTAssertEqual(CalibrationCheck.evaluate(samples).decision, .inconsistent)
    }

    func testFreshSamplesKeepTheirSigmaAndOldSamplesGrowWithDistance() {
        XCTAssertEqual(ControlSampleAging.sigma(0.2, walkedSinceCapture: 0), 0.2)
        XCTAssertEqual(ControlSampleAging.sigma(0.2, walkedSinceCapture: -5), 0.2)
        XCTAssertEqual(ControlSampleAging.sigma(0.2, walkedSinceCapture: .nan), 0.2)
        XCTAssertEqual(ControlSampleAging.sigma(0.2, walkedSinceCapture: 50), hypot(0.2, 1.0), accuracy: 1e-12)
        XCTAssertGreaterThan(ControlSampleAging.sigma(0.2, walkedSinceCapture: 100),
                             ControlSampleAging.sigma(0.2, walkedSinceCapture: 50))
    }

    func testResamplingWithoutWalkingStillMatchesUnweightedFit() throws {
        var filter = GeoAlignFilter()
        let user = ARPlanar(x: 0, y: 0)
        filter.predict(userAR: user, timestamp: 0)
        let taps: [(ar: ARPlanar, map: EN, sigma: Double)] = [
            (ar: ARPlanar(x: 0, y: 0), map: mapA, sigma: sigma),
            (ar: ARPlanar(x: 8.1, y: 0), map: mapB, sigma: sigma),
            (ar: ARPlanar(x: 0, y: 7.9), map: mapC, sigma: sigma)
        ]
        for tap in taps { filter.updateControlPoint(pointAR: tap.ar, userAR: user, map: tap.map, sigma: tap.sigma) }
        let expected = try RigidFit.solve(pairs: taps)
        XCTAssertEqual(filter.alignment.theta, expected.alignment.theta, accuracy: 1e-12)
        XCTAssertEqual(filter.alignment.t.e, expected.alignment.t.e, accuracy: 1e-12)
        XCTAssertEqual(filter.alignment.t.n, expected.alignment.t.n, accuracy: 1e-12)
    }
}
