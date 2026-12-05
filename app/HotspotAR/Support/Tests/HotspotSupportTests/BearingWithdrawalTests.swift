import Foundation
import HotspotCore
import HotspotSupport
import Testing

// Issue #100: a stored bearing can be withdrawn without resetting the calibration, and a ground sample of the same
// point replaces it. Synthetic positions only.

private let withdrawalOrigin = Projection.utm33(lat: 49, lon: 15)

private func withdrawalSite() -> SitePackage {
    SitePackage(origin: withdrawalOrigin, controlPoints: [
        ControlPoint(id: "lamp", utm: UTM33(easting: withdrawalOrigin.easting + 30, northing: withdrawalOrigin.northing),
                     sigma: 3, kind: .ground),
        ControlPoint(id: "mark", utm: UTM33(easting: withdrawalOrigin.easting, northing: withdrawalOrigin.northing + 20),
                     sigma: 0.05, kind: .ground),
        ControlPoint(id: "corner", utm: UTM33(easting: withdrawalOrigin.easting - 25, northing: withdrawalOrigin.northing + 5),
                     sigma: 0.05, kind: .ground)
    ])
}

/// A session with GPS and compass, so bearings are applied to an initialized filter.
private func initializedSession() -> FieldAlignmentSession {
    var session = FieldAlignmentSession(site: withdrawalSite())
    session.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    session.apply(.sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)))
    session.apply(.sensor(.heading(t: 1, trueDeg: 360, accDeg: 10)))
    return session
}

private func expectSameFilter(_ left: FieldAlignmentSession, _ right: FieldAlignmentSession) {
    #expect(left.filter.alignment.theta == right.filter.alignment.theta)
    #expect(left.filter.alignment.t == right.filter.alignment.t)
    #expect(left.filter.sigmaPos == right.filter.sigmaPos)
    #expect(left.filter.sigmaTheta == right.filter.sigmaTheta)
}

@Test func withdrawingABearingRebuildsTheFilterFromTheRemainingBearings() {
    var session = initializedSession()
    #expect(session.apply(.bearing(t: 1, pointId: "lamp", azimuthAR: 0)) == .bearing)
    #expect(session.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2)) == .bearing)
    #expect(session.bearingPointIDs == ["lamp", "mark"])
    #expect(session.apply(.removeBearing(t: 1, pointId: "mark")) == .bearingRemoved(id: "mark"))
    #expect(session.bearingPointIDs == ["lamp"])
    #expect(session.sightedPointIDs == ["lamp"])
    // Same filter as if only the kept bearing had been sighted.
    var reference = initializedSession()
    reference.apply(.bearing(t: 1, pointId: "lamp", azimuthAR: 0))
    expectSameFilter(session, reference)
}

@Test func withdrawalReplaysKeptBearingsWhereTheyWereTakenAfterWalking() {
    // Lamp (due east) sighted at the start, the mark after walking 5 m north, then the user walks on to 10 m north.
    // Replaying the lamp from the final position would change its expected angle and so the heading.
    var session = initializedSession()
    #expect(session.apply(.bearing(t: 1, pointId: "lamp", azimuthAR: 0.02)) == .bearing)
    session.apply(.sensor(.arPose(t: 2, x: 0, y: 1.5, z: -5, yaw: 0, tracking: "normal")))
    let markAzimuth: Double = .pi / 2
    #expect(session.apply(.bearing(t: 2, pointId: "mark", azimuthAR: markAzimuth)) == .bearing)
    session.apply(.sensor(.arPose(t: 3, x: 0, y: 1.5, z: -10, yaw: 0, tracking: "normal")))
    #expect(session.apply(.removeBearing(t: 3, pointId: "mark")) == .bearingRemoved(id: "mark"))
    #expect(session.bearingPointIDs == ["lamp"])
    #expect(session.lastWithdrawalDroppedIDs.isEmpty)
    // Reference: the lamp alone, sighted at the start, then the same walk.
    var reference = initializedSession()
    reference.apply(.bearing(t: 1, pointId: "lamp", azimuthAR: 0.02))
    reference.apply(.sensor(.arPose(t: 2, x: 0, y: 1.5, z: -5, yaw: 0, tracking: "normal")))
    reference.apply(.sensor(.arPose(t: 3, x: 0, y: 1.5, z: -10, yaw: 0, tracking: "normal")))
    #expect(abs(session.filter.alignment.theta - reference.filter.alignment.theta) < 1e-9)
    #expect(abs(session.filter.alignment.t.e - reference.filter.alignment.t.e) < 1e-9)
    #expect(abs(session.filter.alignment.t.n - reference.filter.alignment.t.n) < 1e-9)
}

@Test func withdrawingTheOnlyBearingRestoresThePreviousAlignmentAndAllowsANewSight() {
    var session = initializedSession()
    let before = initializedSession()
    #expect(session.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2)) == .bearing)
    #expect(session.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2)) == .bearing)
    #expect(session.apply(.removeBearing(t: 1, pointId: "mark")) == .bearingRemoved(id: "mark"))
    #expect(session.bearingPointIDs.isEmpty)
    expectSameFilter(session, before)
    // Withdrawing again, or a point without a bearing, changes nothing.
    #expect(session.apply(.removeBearing(t: 1, pointId: "mark")) == .ignored)
    #expect(session.apply(.removeBearing(t: 1, pointId: "lamp")) == .ignored)
    #expect(session.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2 + 0.01)) == .bearing)
    #expect(session.sightedPointIDs == ["mark"])
}

@Test func bufferedBearingCanBeWithdrawnBeforeInitialization() {
    var session = FieldAlignmentSession(site: withdrawalSite())
    session.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    #expect(session.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2)) == .bearing)
    #expect(!session.filter.isInitialized)
    #expect(session.pendingBearingPointIDs == ["mark"])
    #expect(session.apply(.removeBearing(t: 1, pointId: "mark")) == .bearingRemoved(id: "mark"))
    #expect(session.pendingBearingPointIDs.isEmpty)
    #expect(session.bearingPointIDs.isEmpty)
    #expect(!session.filter.isInitialized)
}

@Test func groundSampleReplacesTheBearingOfTheSamePoint() {
    var session = initializedSession()
    #expect(session.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2)) == .bearing)
    #expect(session.apply(.bearing(t: 1, pointId: "corner", azimuthAR: 2.9)) == .bearing)
    let outcome = session.apply(.sensor(.controlTap(t: 1, pointId: "mark", x: 0, y: 0, z: -20)))
    guard case .controlPoint(id: "mark", residual: _) = outcome else {
        Issue.record("expected a control point outcome, got \(outcome)")
        return
    }
    #expect(session.lastReplacedBearingID == "mark")
    #expect(!session.bearingPointIDs.contains("mark"))
    #expect(session.bearingPointIDs == ["corner"])
    #expect(session.controlPointResiduals["mark"] != nil)
    // The card never shows a ground sample and a bearing of one point at once.
    #expect(session.bearingPointIDs.intersection(session.acceptedPointIDs).isEmpty)
    // A ground sample of another point does not report a replaced bearing.
    session.apply(.sensor(.controlTap(t: 1, pointId: "lamp", x: 30, y: 0, z: 0)))
    #expect(session.lastReplacedBearingID == nil)
}

@Test func withdrawalAndReplacementReplayIdentically() throws {
    let site = withdrawalSite()
    let records: [FieldRecord] = [
        .context(version: 1, site: site, geoJSON: Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)),
        .sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")),
        .sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)),
        .sensor(.heading(t: 1, trueDeg: 360, accDeg: 10)),
        .bearing(t: 1, pointId: "lamp", azimuthAR: 0),
        .bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2),
        .removeBearing(t: 1, pointId: "lamp"),
        .bearing(t: 1, pointId: "lamp", azimuthAR: 0.01),
        .sensor(.controlTap(t: 1, pointId: "mark", x: 0, y: 0, z: -20)),
        .sensor(.controlTap(t: 1, pointId: "corner", x: -25, y: 0, z: -5))
    ]
    let data = try records.reduce(into: Data()) { $0.append(try FieldRecording.line($1)) }
    let decoded = try FieldRecording.decode(data)
    #expect(decoded.count == records.count)
    var live = FieldAlignmentSession(site: site)
    var replay = FieldAlignmentSession(site: site)
    for (original, restored) in zip(records.dropFirst(), decoded.dropFirst()) {
        #expect(live.apply(original) == replay.apply(restored))
        expectSameFilter(live, replay)
        #expect(live.bearingPointIDs == replay.bearingPointIDs)
        #expect(live.lastReplacedBearingID == replay.lastReplacedBearingID)
    }
    #expect(live.filter.isControlPointCalibrated)
    #expect(live.bearingPointIDs.isEmpty)
}

@Test func recordingRejectsWithdrawalOfAnUnknownPoint() throws {
    let site = withdrawalSite()
    let records: [FieldRecord] = [
        .context(version: 1, site: site, geoJSON: Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)),
        .removeBearing(t: 1, pointId: "missing")
    ]
    let data = try records.reduce(into: Data()) { $0.append(try FieldRecording.line($1)) }
    #expect(throws: RecordingError.self) { try FieldRecording.decode(data) }
}

@Test func checkPointNeverTakesABearingAndItsTapKeepsStoredBearings() {
    let origin = withdrawalOrigin
    let site = SitePackage(origin: origin, controlPoints: withdrawalSite().controlPoints + [
        ControlPoint(id: "CHECK-1", utm: UTM33(easting: origin.easting + 10, northing: origin.northing + 10),
                     sigma: 0.05, kind: .ground)
    ])
    var session = FieldAlignmentSession(site: site)
    session.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    session.apply(.sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)))
    session.apply(.sensor(.heading(t: 1, trueDeg: 360, accDeg: 10)))
    #expect(session.apply(.bearing(t: 1, pointId: "CHECK-1", azimuthAR: .pi / 4)) == .ignored)
    #expect(session.apply(.removeBearing(t: 1, pointId: "CHECK-1")) == .ignored)
    #expect(session.apply(.bearing(t: 1, pointId: "lamp", azimuthAR: 0)) == .bearing)
    // A check tap before any ground fit is not a calibration sample and does not withdraw the lamp bearing.
    session.apply(.sensor(.controlTap(t: 1, pointId: "CHECK-1", x: 10, y: 0, z: -10)))
    #expect(session.bearingPointIDs == ["lamp"])
    #expect(session.lastReplacedBearingID == nil)
    #expect(session.acceptedPointIDs.isEmpty)
}

@Test func withdrawalAfterWalkingAwayAndBackKeepsTheWalkUncertainty() {
    // Ground fit, then a bearing, a 20 m walk out and back, and the bearing is withdrawn at the start again.
    func calibrated() -> FieldAlignmentSession {
        var session = initializedSession()
        session.apply(.sensor(.controlTap(t: 1, pointId: "mark", x: 0, y: 0, z: -20)))
        session.apply(.sensor(.controlTap(t: 1, pointId: "corner", x: -25, y: 0, z: -5)))
        return session
    }
    var session = calibrated()
    #expect(session.filter.isControlPointCalibrated)
    let fitted: Double = session.filter.sigmaPos
    #expect(session.apply(.bearing(t: 1, pointId: "lamp", azimuthAR: 0)) == .bearing)
    session.apply(.sensor(.arPose(t: 2, x: 20, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    session.apply(.sensor(.arPose(t: 3, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    #expect(session.apply(.removeBearing(t: 3, pointId: "lamp")) == .bearingRemoved(id: "lamp"))
    var reference = calibrated()
    reference.apply(.sensor(.arPose(t: 2, x: 20, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    reference.apply(.sensor(.arPose(t: 3, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    // The walk clearly grows the uncertainty, and the withdrawal keeps that growth. One replayed step instead of
    // two leaves out only the heading noise of the outward leg turned into position (a few per cent).
    #expect(reference.filter.sigmaPos > 2 * fitted)
    #expect(session.filter.sigmaPos > 2 * fitted)
    #expect(abs(session.filter.sigmaPos - reference.filter.sigmaPos) < 0.05 * reference.filter.sigmaPos)
    #expect(abs(session.filter.predictedDistance - reference.filter.predictedDistance) < 1e-9)
}

@Test func reaimingReplacesRatherThanAccumulatesCorrelatedEvidenceAndKeepsUndo() {
    var session = initializedSession()
    let sigma = 0.1 * Double.pi / 180
    #expect(session.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2, aimSigmaRad: sigma)) == .bearing)
    let reference = session
    for _ in 0..<20 {
        #expect(session.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2, aimSigmaRad: sigma)) == .bearing)
    }
    expectSameFilter(session, reference)
    #expect(session.bearingPointIDs == ["mark"])
    #expect(session.apply(.removeBearing(t: 1, pointId: "mark")) == .bearingRemoved(id: "mark"))
    expectSameFilter(session, initializedSession())
}

@Test func rejectedReplacementPreservesPreviousBearingAndFilter() {
    var session = initializedSession()
    #expect(session.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2)) == .bearing)
    let before = session
    #expect(session.apply(.bearing(t: 1, pointId: "mark", azimuthAR: -.pi / 2)) == .ignored)
    expectSameFilter(session, before)
    #expect(session.bearingPointIDs == before.bearingPointIDs)
}

@Test func bufferedRepeatReplacesTheTargetAndRetainsItsPixelSigma() {
    var session = FieldAlignmentSession(site: withdrawalSite())
    session.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    #expect(session.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2)) == .bearing)
    #expect(session.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2 + 0.01, aimSigmaRad: 0.002)) == .bearing)
    #expect(session.pendingBearingPointIDs == ["mark"])
    #expect(session.bearingInitialization?.observationCount == 1)
}

@Test func frozenBearingUsesCapturedStationAfterWalkingAndSurvivesRecordingAndUndoReplay() throws {
    let site = withdrawalSite()
    let station = ARPlanar(x: 0, y: 0)
    let sight = FieldRecord.bearing(t: 2, pointId: "lamp", azimuthAR: 0,
                                    aimSigmaRad: 0.002, userAR: station)
    let records: [FieldRecord] = [
        .context(version: 1, site: site, geoJSON: Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)),
        .sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")),
        .sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)),
        .sensor(.heading(t: 1, trueDeg: 360, accDeg: 10)),
        .sensor(.arPose(t: 2, x: 0, y: 1.5, z: -5, yaw: 0, tracking: "normal")),
        sight,
        .bearing(t: 2, pointId: "mark", azimuthAR: .pi / 2),
        .removeBearing(t: 2, pointId: "mark")
    ]
    let data = try records.reduce(into: Data()) { $0.append(try FieldRecording.line($1)) }
    let decoded = try FieldRecording.decode(data)
    var session = FieldAlignmentSession(site: site)
    var replay = FieldAlignmentSession(site: site)
    for (original, restored) in zip(records.dropFirst(), decoded.dropFirst()) {
        #expect(session.apply(original) == replay.apply(restored))
        expectSameFilter(session, replay)
    }
    var reference = initializedSession()
    reference.apply(records[4])
    #expect(reference.apply(sight) == .bearing)
    expectSameFilter(session, reference)
    // A ray captured due east must stay east even though the current position is 5 m north.
    #expect(abs(session.filter.alignment.theta) < 1e-8)
}

@Test func frozenSigmaCountsMoreThanTheLegacyOneDegreeCrosshairAndInvalidSigmaIsRejected() {
    var precise = initializedSession()
    var legacy = initializedSession()
    #expect(precise.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2, aimSigmaRad: 0.002)) == .bearing)
    #expect(legacy.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2)) == .bearing)
    #expect(precise.filter.sigmaTheta < legacy.filter.sigmaTheta)
    let before = precise
    for invalid in [0, -1, Double.nan, Double.infinity] {
        #expect(precise.apply(.bearing(t: 1, pointId: "mark", azimuthAR: .pi / 2, aimSigmaRad: invalid)) == .ignored)
        expectSameFilter(precise, before)
    }
}
