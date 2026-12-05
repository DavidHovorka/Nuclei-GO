import Foundation
import XCTest
import HotspotCore
import HotspotSupport

final class CheckPointVerificationTests: XCTestCase {
    private let origin = UTM33(easting: 500000, northing: 5500000)

    private var site: SitePackage {
        let locations: [(String, Double, Double)] = [("A", 0, 0), ("B", 20, 0), ("C", 0, 20), ("CHECK-D", 10, 10)]
        let points: [ControlPoint] = locations.map { id, east, north in
            ControlPoint(id: id, utm: UTM33(easting: origin.easting + east, northing: origin.northing + north),
                         sigma: 0.1, kind: .ground)
        }
        return SitePackage(origin: origin, controlPoints: points)
    }

    private func pose(_ session: inout FieldAlignmentSession, time: Double = 1, x: Double = 0) {
        session.apply(.sensor(.arPose(t: time, x: x, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    }

    private func calibrate(_ session: inout FieldAlignmentSession) {
        pose(&session)
        session.apply(.sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0)))
        session.apply(.sensor(.controlTap(t: 1, pointId: "B", x: 20, y: 0, z: 0)))
    }

    private func check(_ time: Double = 1, captureSigma: Double? = nil) -> FieldRecord {
        .sensor(.controlTap(t: time, pointId: "CHECK-D", x: 10.3, y: 7, z: -10.4, range: 5, captureSigma: captureSigma))
    }

    func testUncalibratedTapsAndBearingsNeverEnterAnyCalibrationPath() {
        var session = FieldAlignmentSession(site: site)
        pose(&session)
        XCTAssertFalse(session.canVerifyCheckPoint)
        XCTAssertEqual(session.apply(check()), .ignored)
        XCTAssertEqual(session.apply(.bearing(t: 1, pointId: "CHECK-D", azimuthAR: 0)), .ignored)
        XCTAssertTrue(session.pendingBearingPointIDs.isEmpty)
        XCTAssertTrue(session.sightedPointIDs.isEmpty)
        XCTAssertNil(session.bearingInitialization)
        XCTAssertTrue(session.controlPointResiduals.isEmpty)
        session.apply(.sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0)))
        XCTAssertFalse(session.filter.isControlPointCalibrated)
        XCTAssertEqual(session.calibrationCheck?.decision, .insufficient)
        XCTAssertEqual(session.apply(check()), .ignored)
        XCTAssertTrue(session.checkPointVerifications.isEmpty)
    }

    func testVerificationMeasuresHorizontalErrorAndWalkWithoutChangingFit() throws {
        var session = FieldAlignmentSession(site: site)
        calibrate(&session)
        pose(&session, time: 2, x: 3)
        let before = session.filter.alignment
        let checkBefore = session.calibrationCheck
        let sigmaBefore = session.filter.sigmaPos
        let guidanceBefore = session.driftGuidance.distanceSinceControl
        let outcome = session.apply(check(2))
        guard case let .checkPoint(result) = outcome else { return XCTFail("Expected independent verification") }
        XCTAssertEqual(result.errorMetres, 0.5, accuracy: 1e-8)
        XCTAssertEqual(result.walkedSinceCalibrationMetres, 3, accuracy: 1e-8)
        XCTAssertEqual(result.calibrationPointCount, 2)
        XCTAssertEqual(result.baselineMetres, 20)
        XCTAssertNotNil(result.geometryHeadingSigmaDegrees)
        XCTAssertEqual(result.measurementSigma, GroundSampling.sigma(pointSigma: 0.1, range: 5))
        XCTAssertEqual(session.filter.alignment.theta, before.theta)
        XCTAssertEqual(session.filter.alignment.t, before.t)
        XCTAssertEqual(session.filter.sigmaPos, sigmaBefore)
        XCTAssertEqual(session.calibrationCheck, checkBefore)
        XCTAssertEqual(session.driftGuidance.distanceSinceControl, guidanceBefore)
        XCTAssertEqual(session.sampledPointCount, 2)
        XCTAssertNil(session.controlPointResiduals["CHECK-D"])
        XCTAssertEqual(session.captureResult(for: outcome).reason, "verification_only")
        XCTAssertNil(AlignmentChangeTrigger.name(for: outcome, hadPosition: true, hadHeading: true))
        XCTAssertEqual(session.apply(.bearing(t: 2, pointId: "CHECK-D", azimuthAR: 0)), .ignored)
        XCTAssertThrowsError(try session.excludeControlPoint("CHECK-D"))
        XCTAssertThrowsError(try session.removeControlPoint("CHECK-D"))
        for _ in 0..<25 { session.apply(check(2)) }
        XCTAssertEqual(session.checkPointVerifications.count, 20)
        XCTAssertEqual(session.checkPointVerifications.last?.walkedSinceCalibrationMetres, 3)
        pose(&session, time: 3, x: 4)
        session.apply(.sensor(.controlTap(t: 3, pointId: "B", x: 20, y: 0, z: 0)))
        session.apply(check(3))
        XCTAssertEqual(session.checkPointVerifications.last?.walkedSinceCalibrationMetres, 0)
    }

    func testVerificationStartsAfterRemovingOrExcludingAnInitiallyBadSample() throws {
        for exclude in [false, true] {
            var session = FieldAlignmentSession(site: site)
            pose(&session)
            session.apply(.sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0)))
            session.apply(.sensor(.controlTap(t: 1, pointId: "B", x: 0, y: 0, z: 0)))
            session.apply(.sensor(.controlTap(t: 1, pointId: "C", x: 0, y: 0, z: -20)))
            XCTAssertTrue(session.calibrationRejected)
            XCTAssertFalse(session.filter.isControlPointCalibrated)
            pose(&session, time: 2, x: 2)
            if exclude { try session.excludeControlPoint("B") }
            else { try session.removeControlPoint("B") }
            XCTAssertTrue(session.canVerifyCheckPoint)
            pose(&session, time: 3, x: 3)
            guard case let .checkPoint(result) = session.apply(check(3)) else {
                return XCTFail("Expected verification after correcting the first fit")
            }
            XCTAssertEqual(result.walkedSinceCalibrationMetres, 1, accuracy: 1e-8)
        }
    }

    func testVerificationSeparatesCaptureAndCombinedUncertainty() throws {
        var session = FieldAlignmentSession(site: site)
        calibrate(&session)
        guard case let .checkPoint(result) = session.apply(check(captureSigma: 0.03)) else {
            return XCTFail("Expected independent verification")
        }
        XCTAssertEqual(result.captureSigma, 0.03)
        let combined = GroundSampling.sigma(pointSigma: 0.1, range: 5, captureSigma: 0.03)
        XCTAssertEqual(result.measurementSigma, combined)
        let fields = result.diagnosticFields(source: "depth", appVersion: "0.1.99")
        XCTAssertEqual(fields["capture_sigma_m"], "0.03")
        XCTAssertEqual(fields["sigma_m"], String(combined))
        guard case let .checkPoint(legacy) = session.apply(check()) else {
            return XCTFail("Expected verification from a legacy record")
        }
        XCTAssertNil(legacy.captureSigma)
        XCTAssertNil(legacy.diagnosticFields(source: "recording", appVersion: "0.1.99")["capture_sigma_m"])
    }

    func testRecordedChecksStayIndependentThroughRefitsUndoAndReset() throws {
        let geoJSON = Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)
        let records: [FieldRecord] = [
            .context(version: 1, site: site, geoJSON: geoJSON),
            .sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")),
            check(),
            .bearing(t: 1, pointId: "CHECK-D", azimuthAR: 0),
            .sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0)),
            .sensor(.controlTap(t: 1, pointId: "B", x: 20, y: 0, z: 0)),
            check(),
            .sensor(.controlTap(t: 1, pointId: "C", x: 0, y: 0, z: -20))
        ]
        var data = Data()
        for record in records { data.append(try FieldRecording.line(record)) }
        var session = FieldAlignmentSession(site: site)
        for record in try FieldRecording.decode(data) { session.apply(record) }
        XCTAssertEqual(session.sampledPointCount, 3)
        XCTAssertEqual(session.checkPointVerifications.count, 1)
        XCTAssertTrue(session.sightedPointIDs.isEmpty)
        try session.excludeControlPoint("C")
        XCTAssertEqual(session.sampledPointCount, 2)
        XCTAssertNil(session.calibrationCheck?.residuals["CHECK-D"])
        try session.removeControlPoint("C")
        XCTAssertEqual(session.filter.alignment.t.e, 0, accuracy: 1e-8)
        XCTAssertEqual(session.filter.alignment.t.n, 0, accuracy: 1e-8)
        try session.removeControlPoint("B")
        XCTAssertTrue(session.isAlignmentFrozen)
        XCTAssertFalse(session.canVerifyCheckPoint)
        XCTAssertEqual(session.apply(check()), .ignored)
        let oldWorld = session.worldID
        session.apply(.reset(t: 2))
        pose(&session, time: 2)
        XCTAssertFalse(session.canVerifyCheckPoint)
        XCTAssertTrue(session.checkPointVerifications.isEmpty)
        XCTAssertEqual(session.apply(check(2), worldID: oldWorld), .ignored)
        session.startNewRun(at: 3)
        XCTAssertTrue(session.checkPointVerifications.isEmpty)
    }

    func testPureMeasurementGatesCalibrationAndDoesNotLogCoordinates() throws {
        let alignment = Alignment(theta: .pi / 2, t: EN(e: 4, n: -3))
        let tap = ARPlanar(x: 2, y: 1)
        let catalogue = EN(e: 3.3, n: -0.6)
        func measure(_ calibrated: Bool) -> CheckPointVerification? {
            CheckPointVerification.measure(pointID: "CHECK-D", timestamp: 1, tap: tap, catalogue: catalogue,
                                           alignment: alignment, calibrated: calibrated, walkedSinceCalibration: 42,
                                           measurementSigma: 0.2, captureSigma: 0.03, calibrationPointCount: 2, geometry: nil)
        }
        XCTAssertNil(measure(false))
        let result = try XCTUnwrap(measure(true))
        XCTAssertEqual(result.errorMetres, 0.5, accuracy: 1e-10)
        let fields = result.diagnosticFields(source: "depth", appVersion: "0.1.99")
        XCTAssertEqual(Set(fields.keys), ["point_id", "error_m", "walked_since_calibration_m", "capture_source",
                                          "sigma_m", "capture_sigma_m", "calibration_point_count", "app_version"])
        XCTAssertEqual(fields["app_version"], "0.1.99")
        XCTAssertEqual(fields["capture_source"], "depth")
        XCTAssertEqual(fields["sigma_m"], "0.2")
        XCTAssertEqual(fields["capture_sigma_m"], "0.03")
    }
}
