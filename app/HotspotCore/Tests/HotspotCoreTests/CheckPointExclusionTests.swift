import XCTest
import HotspotCore

final class CheckPointExclusionTests: XCTestCase {
    func testConsistencyCannotUseReservedCheckPoints() {
        let a = CalibrationSample(id: "A", ar: ARPlanar(x: 0, y: 0), map: EN(e: 0, n: 0), sigma: 0.1)
        let b = CalibrationSample(id: "B", ar: ARPlanar(x: 20, y: 0), map: EN(e: 20, n: 0), sigma: 0.1)
        let check = CalibrationSample(id: "CHECK-C", ar: ARPlanar(x: 90, y: 90), map: EN(e: 0, n: 20), sigma: 0.1)
        XCTAssertEqual(CalibrationCheck.evaluate([a, b, check]), CalibrationCheck.evaluate([a, b]))
        XCTAssertEqual(CalibrationCheck.evaluate([a, check]).decision, .insufficient)
    }

    func testCheckPointsCannotInitializeBearingOrBecomeCalibrationRecommendation() {
        let observation = BearingObservation(id: "CHECK-C", target: EN(e: 0, n: 100), azimuthAR: 0,
                                             pointSigma: 0.1, userAR: ARPlanar(x: 0, y: 0))
        let result = BearingInitializer.solve(observations: [observation])
        XCTAssertEqual(result.observationCount, 0)
        XCTAssertNil(result.solution)
        let origin = UTM33(easting: 500000, northing: 5500000)
        let check = ControlPoint(id: "CHECK-C", utm: origin, sigma: 0.1, kind: .ground)
        let control = ControlPoint(id: "A", utm: UTM33(easting: 500020, northing: 5500000), sigma: 0.1, kind: .ground)
        XCTAssertTrue(check.isCheckPoint)
        XCTAssertFalse(control.isCheckPoint)
        let selection = CalibrationSelection(site: SitePackage(origin: origin, controlPoints: [check, control]),
                                             position: origin, accuracy: 1, age: 0, retainedIDs: [])
        XCTAssertEqual(selection.recommendedID, "A")
        XCTAssertEqual(selection.visible.map(\.id), ["CHECK-C", "A"])
    }
}
