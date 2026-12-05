import XCTest
import HotspotCore
@testable import HotspotSupport

final class ControlPointRefitTests: XCTestCase {
    private func sampledSession() -> FieldAlignmentSession {
        let origin = UTM33(easting: 500000, northing: 5500000)
        let points = [("A", 0.0, 0.0), ("B", 10.0, 0.0), ("C", 0.0, 10.0)].map { id, east, north in
            ControlPoint(id: id, utm: UTM33(easting: origin.easting + east, northing: origin.northing + north),
                         sigma: 0.1, kind: .ground)
        }
        var session = FieldAlignmentSession(site: SitePackage(origin: origin, controlPoints: points))
        session.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
        session.apply(.sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0)))
        session.apply(.sensor(.controlTap(t: 1, pointId: "B", x: 10, y: 0, z: 0)))
        return session
    }

    func testThirdPointRefreshesEarlierResidualsAndFlagsBeyondThreeSigma() throws {
        var session = sampledSession()
        XCTAssertFalse(session.controlPointResiduals.values.contains { $0.suspicious })
        let previous = try XCTUnwrap(session.controlPointResiduals["A"]).metres
        let alignment = session.filter.alignment
        let outcome = session.apply(.sensor(.controlTap(t: 1, pointId: "C", x: 0, y: 0, z: -14)))
        XCTAssertEqual(session.calibrationCheck?.decision, .inconsistent)
        XCTAssertEqual(session.filter.alignment.theta, alignment.theta)
        XCTAssertEqual(session.filter.alignment.t, alignment.t)
        XCTAssertGreaterThan(try XCTUnwrap(session.controlPointResiduals["A"]).metres, previous + 0.3)
        XCTAssertTrue(try XCTUnwrap(session.controlPointResiduals["C"]).suspicious)
        XCTAssertTrue(try XCTUnwrap(session.controlPointResiduals["C"]).needsRedo)
        for (id, result) in session.controlPointResiduals {
            XCTAssertEqual(result.metres, try XCTUnwrap(session.calibrationCheck?.residuals[id]), accuracy: 1e-12)
            XCTAssertEqual(result.suspicious, result.metres > 0.3)
        }
        XCTAssertEqual(outcome, .controlPoint(id: "C", residual: try XCTUnwrap(session.controlPointResiduals["C"]).metres))
    }

    func testExcludeRefitsWithoutRejectedPointAndResamplingIncludesItAgain() throws {
        var session = sampledSession()
        session.apply(.sensor(.controlTap(t: 1, pointId: "C", x: 0, y: 0, z: -14)))
        try session.excludeControlPoint("C")
        XCTAssertEqual(session.sampledPointCount, 2)
        // The excluded sample is still stored for undo, so the memory counter keeps it.
        XCTAssertEqual(session.retainedObservationCount, 3)
        XCTAssertEqual(session.excludedPointIDs, ["C"])
        XCTAssertEqual(session.filter.alignment.theta, 0, accuracy: 1e-10)
        XCTAssertEqual(session.filter.alignment.t.e, 0, accuracy: 1e-10)
        XCTAssertEqual(session.filter.alignment.t.n, 0, accuracy: 1e-10)
        XCTAssertEqual(try XCTUnwrap(session.controlPointResiduals["A"]).metres, 0, accuracy: 1e-10)
        XCTAssertTrue(try XCTUnwrap(session.controlPointResiduals["C"]).excluded)
        XCTAssertFalse(try XCTUnwrap(session.controlPointResiduals["C"]).suspicious)
        XCTAssertThrowsError(try session.excludeControlPoint("A"))
        XCTAssertEqual(session.excludedPointIDs, ["C"])
        session.apply(.sensor(.controlTap(t: 1, pointId: "C", x: 0, y: 0, z: -10)))
        XCTAssertEqual(session.sampledPointCount, 3)
        XCTAssertTrue(session.excludedPointIDs.isEmpty)
        XCTAssertFalse(session.controlPointResiduals.values.contains { $0.suspicious })
        session.apply(.reset(t: 2))
        XCTAssertTrue(session.controlPointResiduals.isEmpty)
        XCTAssertTrue(session.excludedPointIDs.isEmpty)
    }

    func testUnknownOrUntrackedExclusionCannotChangeFit() {
        var session = sampledSession()
        let before = session.filter.alignment
        XCTAssertThrowsError(try session.excludeControlPoint("unknown"))
        session.invalidatePose()
        XCTAssertThrowsError(try session.excludeControlPoint("A"))
        XCTAssertEqual(session.filter.alignment.t, before.t)
        XCTAssertEqual(session.filter.alignment.theta, before.theta)
    }
}

final class ControlPointUndoAndRangeTests: XCTestCase {
    private let origin = UTM33(easting: 500000, northing: 5500000)

    private func session() -> FieldAlignmentSession {
        let points = [("A", 0.0, 0.0), ("B", 10.0, 0.0), ("C", 0.0, 10.0)].map { id, east, north in
            ControlPoint(id: id, utm: UTM33(easting: origin.easting + east, northing: origin.northing + north),
                         sigma: 0.1, kind: .ground)
        }
        var session = FieldAlignmentSession(site: SitePackage(origin: origin, controlPoints: points))
        session.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
        return session
    }

    func testUndoForgetsOneSampleAndRefitsFromTheRest() throws {
        var session = session()
        session.apply(.sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0)))
        session.apply(.sensor(.controlTap(t: 1, pointId: "B", x: 10, y: 0, z: 0)))
        session.apply(.sensor(.controlTap(t: 1, pointId: "C", x: 0, y: 0, z: -14)))
        try session.removeControlPoint("C")
        XCTAssertTrue(session.filter.isControlPointCalibrated)
        XCTAssertNil(session.controlPointResiduals["C"])
        XCTAssertEqual(session.sampledPointCount, 2)
        XCTAssertEqual(session.filter.alignment.theta, 0, accuracy: 1e-10)
        XCTAssertEqual(try XCTUnwrap(session.controlPointResiduals["A"]).metres, 0, accuracy: 1e-10)
        // Undo of an excluded point clears the exclusion too.
        session.apply(.sensor(.controlTap(t: 1, pointId: "C", x: 0, y: 0, z: -14)))
        try session.excludeControlPoint("C")
        try session.removeControlPoint("C")
        XCTAssertTrue(session.excludedPointIDs.isEmpty)
        XCTAssertThrowsError(try session.removeControlPoint("C"))
        // One remaining point cannot be refitted: the last fit stays frozen instead of falling back to GPS.
        let lastFit = session.filter.alignment
        try session.removeControlPoint("B")
        XCTAssertTrue(session.filter.isControlPointCalibrated)
        XCTAssertTrue(session.isAlignmentFrozen)
        XCTAssertEqual(session.filter.alignment.theta, lastFit.theta)
        XCTAssertEqual(session.filter.alignment.t, lastFit.t)
        try session.removeControlPoint("A")
        XCTAssertTrue(session.controlPointResiduals.isEmpty)
        XCTAssertTrue(session.isAlignmentFrozen)
    }

    func testFarSampleCountsLessThanCloseSample() throws {
        func residualOfA(range: Double?) throws -> Double {
            var session = session()
            session.apply(.sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0)))
            session.apply(.sensor(.controlTap(t: 1, pointId: "B", x: 10, y: 0, z: 0)))
            // Keep the set consistent so this checks the applied fit, including range weighting.
            session.apply(.sensor(.controlTap(t: 1, pointId: "C", x: 0, y: 0, z: -10.5, range: range)))
            XCTAssertEqual(session.calibrationCheck?.decision, .accepted)
            return try XCTUnwrap(session.controlPointResiduals["A"]).metres
        }
        let unweighted = try residualOfA(range: nil)
        XCTAssertEqual(try residualOfA(range: 5), unweighted, accuracy: 1e-12)
        XCTAssertLessThan(try residualOfA(range: 15), unweighted)
    }

    func testCaptureSigmaWeightsTheSampleAndRoundTrips() throws {
        func residualOfA(captureSigma: Double?) throws -> Double {
            var session = session()
            session.apply(.sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0)))
            session.apply(.sensor(.controlTap(t: 1, pointId: "B", x: 10, y: 0, z: 0)))
            session.apply(.sensor(.controlTap(t: 1, pointId: "C", x: 0, y: 0, z: -10.5, range: 5,
                                              captureSigma: captureSigma)))
            XCTAssertEqual(session.calibrationCheck?.decision, .accepted)
            return try XCTUnwrap(session.controlPointResiduals["A"]).metres
        }
        // A shaky or extrapolated capture of C counts less, so the other points fit better.
        XCTAssertLessThan(try residualOfA(captureSigma: 0.3), try residualOfA(captureSigma: nil))
        XCTAssertEqual(try residualOfA(captureSigma: 0), try residualOfA(captureSigma: nil), accuracy: 1e-12)

        let line = try FieldRecording.line(.sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0, range: 3,
                                                                captureSigma: 0.12)))
        guard case let .sensor(.controlTap(_, _, _, _, _, range, capture)) = try JSONDecoder().decode(FieldRecord.self, from: line) else {
            return XCTFail("Unexpected record")
        }
        XCTAssertEqual(range, 3)
        XCTAssertEqual(capture, 0.12)
        let old = try FieldRecording.line(.sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0, range: 3)))
        XCTAssertFalse(String(decoding: old, as: UTF8.self).contains("captureSigma"))
    }

    func testRangeRoundTripsAndOldTapsStillDecode() throws {
        let line = try FieldRecording.line(.sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0, range: 12)))
        guard case let .sensor(.controlTap(_, _, _, _, _, range, _)) = try JSONDecoder().decode(FieldRecord.self, from: line) else {
            return XCTFail("Unexpected record")
        }
        XCTAssertEqual(range, 12)
        let old = try FieldRecording.line(.sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0)))
        XCTAssertFalse(String(decoding: old, as: UTF8.self).contains("range"))
        guard case let .sensor(.controlTap(_, _, _, _, _, missing, _)) = try JSONDecoder().decode(FieldRecord.self, from: old) else {
            return XCTFail("Unexpected record")
        }
        XCTAssertNil(missing)
    }

    func testFarSampleResidualUsesItsMeasurementUncertainty() throws {
        var session = session()
        session.apply(.sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0)))
        session.apply(.sensor(.controlTap(t: 1, pointId: "B", x: 10, y: 0, z: 0)))
        session.apply(.sensor(.controlTap(t: 1, pointId: "C", x: 0, y: 0, z: -10.5, range: 15)))
        let residual = try XCTUnwrap(session.controlPointResiduals["C"])
        XCTAssertGreaterThan(residual.metres, 0.3)
        XCTAssertLessThan(residual.metres, 3 * GroundSampling.sigma(pointSigma: 0.1, range: 15))
        XCTAssertFalse(residual.suspicious)
    }
}
