import XCTest
@testable import FieldAccuracyCore

final class CalibrationTests: XCTestCase {
    func testRecoversRotationTranslationAndIndependentPoint() throws {
        for angle in [-2.8, -0.4, 0, 1.2, 3.0] {
            func observed(_ p: Point2) -> Point2 {
                Point2(x: cos(angle) * p.x - sin(angle) * p.y + 7,
                       y: sin(angle) * p.x + cos(angle) * p.y - 13)
            }
            let points = [Point2(x: 0, y: 0), Point2(x: 40, y: 0), Point2(x: 0, y: 30)]
            let fit = try RigidFit.solve(points.map { Correspondence(expected: $0, observed: observed($0)) })
            let check = Point2(x: 70, y: 90)
            XCTAssertLessThan(fit.apply(check).distance(to: observed(check)), 1e-10)
            XCTAssertEqual(fit.scaleDiagnostic, 1, accuracy: 1e-10)
        }
    }

    func testDoesNotHideScaleError() throws {
        let points = [Point2(x: 0, y: 0), Point2(x: 20, y: 0), Point2(x: 0, y: 20)]
        let fit = try RigidFit.solve(points.map {
            Correspondence(expected: $0, observed: Point2(x: $0.x * 1.1, y: $0.y * 1.1))
        })
        XCTAssertEqual(fit.scaleDiagnostic, 1.1, accuracy: 1e-10)
        XCTAssertGreaterThan(fit.rms, 1)
        XCTAssertEqual(fit.apply(Point2(x: 0, y: 0)).distance(to: fit.apply(Point2(x: 20, y: 0))), 20, accuracy: 1e-10)
    }

    func testRejectsDegenerateAndNonFiniteObservations() {
        let zero = Point2(x: 0, y: 0)
        XCTAssertThrowsError(try RigidFit.solve(Array(repeating: Correspondence(expected: zero, observed: zero), count: 3)))
        XCTAssertThrowsError(try RigidFit.solve([
            Correspondence(expected: zero, observed: zero),
            Correspondence(expected: Point2(x: 10, y: 0), observed: Point2(x: .infinity, y: 0)),
            Correspondence(expected: Point2(x: 0, y: 10), observed: zero)
        ]))
    }

    func testSiteRequiresUniqueIDsAndHeldOutCheck() throws {
        let json = """
        {"schemaVersion":1,"points":[
          {"id":"A","role":"calibration","position":{"x":0,"y":0}},
          {"id":"B","role":"calibration","position":{"x":20,"y":0}},
          {"id":"C","role":"calibration","position":{"x":0,"y":20}},
          {"id":"D","role":"check","position":{"x":20,"y":20}}]}
        """
        XCTAssertEqual(try TestSite.decode(Data(json.utf8)).points.count, 4)
        XCTAssertThrowsError(try TestSite.decode(Data(json.replacingOccurrences(of: "\"check\"", with: "\"calibration\"").utf8)))
        XCTAssertThrowsError(try TestSite.decode(Data(json.replacingOccurrences(of: "\"D\"", with: "\"A\"").utf8)))
        XCTAssertThrowsError(try TestSite.decode(Data(json.replacingOccurrences(of: "\"x\":20", with: "\"x\":2000").utf8)))
    }
}
