import Foundation
import HotspotCore
import HotspotSupport
import Testing

private let testSite = SitePackage(origin: Projection.utm33(lat: 49, lon: 15), controlPoints: [
    ControlPoint(id: "ground", utm: Projection.utm33(lat: 49, lon: 15), sigma: 0.2, kind: .ground),
    ControlPoint(id: "target", utm: Projection.utm33(lat: 49.001, lon: 15), sigma: 1, kind: .distantTarget)
])

private func normalPose(_ time: Double, east: Double = 0) -> FieldRecord {
    .sensor(.arPose(t: time, x: east, y: 1.5, z: 0, yaw: 0, tracking: "normal"))
}

@Test func relocalizationKeepsPreciseShortCalibrationAndRejectsPassiveCorrections() throws {
    let origin = UTM33(easting: 500000, northing: 5540000)
    let site = SitePackage(origin: origin, controlPoints: [
        ControlPoint(id: "a", utm: origin, sigma: 0.03, kind: .ground),
        ControlPoint(id: "b", utm: UTM33(easting: origin.easting + 2, northing: origin.northing), sigma: 0.03, kind: .ground)
    ])
    var session = FieldAlignmentSession(site: site)
    session.apply(normalPose(1))
    session.apply(.sensor(.controlTap(t: 1, pointId: "a", x: 0, y: 0, z: 0)))
    session.apply(.sensor(.controlTap(t: 1, pointId: "b", x: 2, y: 0, z: 0)))
    #expect(session.filter.isControlPointCalibrated)
    #expect(session.calibrationCheck?.decision == .accepted)
    let world = session.worldID
    let alignment = session.filter.alignment
    session.apply(normalPose(2, east: 2))
    let walkedBefore = session.driftGuidance.cumulativeDistance
    session.invalidatePose()
    #expect(session.pose == nil)
    #expect(session.apply(.sensor(.gps(t: 3, lat: 49, lon: 15, hAcc: 3))) == .ignored)
    session.apply(.sensor(.arPose(t: 4, x: 25, y: 1.5, z: 0, yaw: 0, tracking: "limited")))
    #expect(session.apply(.sensor(.controlTap(t: 4, pointId: "a", x: 25, y: 0, z: 0))) == .ignored)
    // ARKit restores its world near the original marks, with 10 cm of residual VIO error.
    session.apply(normalPose(5, east: 2.1))
    #expect(session.worldID == world)
    #expect(session.acceptedPointIDs == ["a", "b"])
    #expect(session.filter.isControlPointCalibrated)
    #expect(session.driftGuidance.cumulativeDistance == walkedBefore)
    #expect(session.driftGuidance.recoveredTracking)
    #expect(session.apply(.sensor(.gps(t: 5, lat: 49, lon: 15, hAcc: 3))) == .ignored)
    #expect(session.apply(.sensor(.heading(t: 5, trueDeg: 90, accDeg: 1))) == .ignored)
    #expect(abs(session.filter.alignment.theta - alignment.theta) < 1e-10)
    #expect(abs(session.filter.alignment.t.e - alignment.t.e) < 1e-10)
    #expect(abs(session.filter.alignment.t.n - alignment.t.n) < 1e-10)
    // Preserving calibration cannot remove VIO error. Recovery still requires an independent check.
    let pose = try #require(session.pose)
    let mapped = session.filter.alignment.toMap(pose.planar)
    #expect(abs(mapped.e - 2.1) < 1e-10)
    #expect(session.driftGuidance.shouldRecommendCapture(positionSigma: session.filter.sigmaPos, calibrated: true))
    session.apply(.reset(t: 6, clearCalibration: true))
    #expect(session.worldID != world)
    #expect(session.acceptedPointIDs.isEmpty)
    #expect(!session.filter.isControlPointCalibrated)
}

@Test func driftDistanceBelongsToOneWorldAndDoesNotBridgeTrackingLoss() {
    var session = FieldAlignmentSession(site: testSite)
    let oldWorld = session.worldID
    session.apply(normalPose(1))
    session.apply(normalPose(2, east: 3))
    session.invalidatePose()
    session.apply(normalPose(3, east: 100))
    #expect(session.driftGuidance.cumulativeDistance == 3)
    #expect(session.driftGuidance.recoveredTracking)
    session.apply(.reset(t: 4))
    #expect(session.apply(normalPose(5, east: 999), worldID: oldWorld) == .ignored)
    session.apply(normalPose(5, east: 200))
    #expect(session.driftGuidance.cumulativeDistance == 0)
    #expect(!session.driftGuidance.recoveredTracking)
    session.apply(normalPose(6, east: 203))
    let capture = session.apply(.sensor(.controlTap(t: 6, pointId: "ground", x: 200, y: 0, z: 0)))
    #expect(session.captureResult(for: capture).outcome == "accepted")
    #expect(session.driftGuidance.distanceSinceControl == 0)
    #expect(session.driftGuidance.cumulativeDistance == 3)
    session.startNewRun(at: 7)
    session.apply(normalPose(7, east: 500))
    #expect(session.driftGuidance.cumulativeDistance == 0)
    #expect(session.driftGuidance.distanceSinceControl == 0)
    #expect(!session.driftGuidance.recoveredTracking)
}

@Test func normalTrackingDiscontinuitiesDoNotInflateDriftDistance() {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(normalPose(1))
    session.apply(normalPose(1.5, east: 1))
    session.apply(normalPose(1.6, east: 100))
    #expect(session.driftGuidance.cumulativeDistance == 1)
    #expect(session.driftGuidance.recoveredTracking)
    session.apply(normalPose(1.7, east: 100.25))
    #expect(session.driftGuidance.cumulativeDistance == 1.25)
    session.apply(normalPose(4, east: 102))
    #expect(session.driftGuidance.cumulativeDistance == 1.25)
}

@Test func preResetMeasurementsCannotInitializeNewSession() {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(.reset(t: 10))
    session.apply(normalPose(10.1))
    #expect(session.apply(.sensor(.gps(t: 9.9, lat: 49, lon: 15, hAcc: 4))) == .ignored)
    #expect(session.apply(.sensor(.heading(t: 9.9, trueDeg: 0, accDeg: 5))) == .ignored)
    #expect(!session.filter.isInitialized)
    #expect(session.compassAccuracyDegrees == nil)
    #expect(session.apply(.sensor(.gps(t: 10.1, lat: 49, lon: 15, hAcc: 4))) == .gps)
    #expect(session.apply(.sensor(.heading(t: 10.1, trueDeg: 0, accDeg: 5))) == .heading)
    #expect(session.filter.isInitialized)
}

@Test func duplicateHeadingDoesNotArtificiallyReduceUncertainty() {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(normalPose(1))
    let heading = FieldRecord.sensor(.heading(t: 1, trueDeg: 0, accDeg: 5))
    #expect(session.apply(heading) == .heading)
    let sigma = session.filter.sigmaTheta
    #expect(session.apply(heading) == .ignored)
    #expect(session.filter.sigmaTheta == sigma)
}

@Test func oldOrDuplicatePoseCannotReplaceLatestPose() {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(.reset(t: 10))
    session.apply(normalPose(10.2, east: 2))
    for event in [normalPose(9.9, east: 99), normalPose(10.1, east: 99), normalPose(10.2, east: 99)] {
        #expect(session.apply(event) == .ignored)
        #expect(session.pose?.position.x == 2)
        #expect(session.pose?.timestamp == 10.2)
    }
}

@Test func calibrationRequiresCurrentNormalPoseAndGroundPoint() {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(normalPose(10))
    #expect(session.apply(.sensor(.controlTap(t: 9, pointId: "ground", x: 0, y: 0, z: 0))) == .ignored)
    #expect(session.apply(.sensor(.controlTap(t: 10, pointId: "target", x: 0, y: 0, z: 0))) == .ignored)
    session.apply(.sensor(.arPose(t: 10.1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "limited")))
    #expect(session.apply(.sensor(.controlTap(t: 10.1, pointId: "ground", x: 0, y: 0, z: 0))) == .ignored)
    #expect(session.apply(.yaw(t: 10.1, theta: 1, sigma: 0.1)) == .ignored)
    #expect(!session.filter.isInitialized)
}

@Test func resetPreservesMapPositionButRequiresNewPose() {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(normalPose(1, east: 7))
    session.apply(.sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)))
    session.apply(.sensor(.heading(t: 1, trueDeg: 0, accDeg: 5)))
    let previous = session.filter.alignment.toMap(session.pose!.planar)
    let sigmaBefore = session.filter.sigmaPos
    #expect(session.apply(.reset(t: 2)) == .reset)
    // One second since the last tracked pose: up to 2 m of unobserved walking.
    #expect(session.filter.sigmaPos * session.filter.sigmaPos >= sigmaBefore * sigmaBefore + 4 - 1e-9)
    #expect(session.pose == nil)
    #expect(session.apply(.sensor(.heading(t: 2, trueDeg: 0, accDeg: 5))) == .ignored)
    session.apply(normalPose(2.1))
    let current = session.filter.alignment.toMap(session.pose!.planar)
    #expect(abs(current.e - previous.e) < 1e-10)
    #expect(abs(current.n - previous.n) < 1e-10)
}

@Test func serializedReplayMatchesLiveDeliveryIncludingResetsAndCalibration() throws {
    let records: [FieldRecord] = [
        .context(version: 1, site: testSite, geoJSON: Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)),
        .reset(t: 1), normalPose(1.1, east: 5),
        .sensor(.gps(t: 1.05, lat: 49, lon: 15, hAcc: 4)),
        .sensor(.heading(t: 1.11, trueDeg: 0, accDeg: 5)),
        .sensor(.controlTap(t: 1.15, pointId: "ground", x: 4, y: 0, z: 0)),
        .yaw(t: 1.2, theta: 0.01, sigma: 0.03), normalPose(1.3, east: 6),
        .reset(t: 2), .sensor(.gps(t: 1.99, lat: 49.001, lon: 15, hAcc: 4)),
        normalPose(2.1), .sensor(.heading(t: 1.99, trueDeg: 180, accDeg: 5)),
        .sensor(.heading(t: 2.1, trueDeg: 0, accDeg: 5)),
        .sensor(.gps(t: 2.12, lat: 49, lon: 15, hAcc: 4))
    ]
    let data = try records.reduce(into: Data()) { $0.append(try FieldRecording.line($1)) }
    let decoded = try FieldRecording.decode(data)
    var live = FieldAlignmentSession(site: testSite)
    var replay = FieldAlignmentSession(site: testSite)
    for (original, restored) in zip(records, decoded) {
        #expect(live.apply(original) == replay.apply(restored))
        #expect(live.filter.alignment.theta == replay.filter.alignment.theta)
        #expect(live.filter.alignment.t == replay.filter.alignment.t)
        #expect(live.filter.sigmaPos == replay.filter.sigmaPos)
        #expect(live.filter.sigmaTheta == replay.filter.sigmaTheta)
        #expect(live.pose?.timestamp == replay.pose?.timestamp)
        #expect(live.filter.isInitialized == replay.filter.isInitialized)
    }
    #expect(live.filter.isInitialized)
}

@Test func duplicateGPSCannotCountAsIndependentEvidence() {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(normalPose(1))
    let gps = FieldRecord.sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4))
    #expect(session.apply(gps) == .gps)
    let sigma = session.filter.sigmaPos
    #expect(session.apply(gps) == .ignored)
    #expect(session.filter.sigmaPos == sigma)
}

@Test func invalidPoseAndResetCannotCorruptSession() {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(normalPose(10))
    for record in [normalPose(.nan), normalPose(11, east: .infinity), normalPose(11, east: 1e100),
                   .sensor(.arPose(t: 11, x: 0, y: 1.5, z: 0, yaw: .nan, tracking: "normal")),
                   .sensor(.arPose(t: 11, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "unknown")),
                   .reset(t: 9), .reset(t: -.infinity)] {
        #expect(session.apply(record) == .ignored)
        #expect(session.pose?.timestamp == 10)
        #expect(session.filter.sigmaPos.isFinite)
    }
}

@Test func unreliableCompassDoesNotInitializeButRemainsDiagnosable() {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(normalPose(1))
    session.apply(.sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)))
    #expect(session.apply(.sensor(.heading(t: 1, trueDeg: 0, accDeg: 35.8))) == .ignored)
    #expect(session.compassAccuracyDegrees == 35.8)
    #expect(!session.filter.isInitialized)
}

@Test func invalidatedPoseCannotReceiveFurtherCorrections() {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(normalPose(1))
    session.invalidatePose()
    #expect(session.pose == nil)
    #expect(session.apply(.sensor(.gps(t: 1.1, lat: 49, lon: 15, hAcc: 4))) == .ignored)
    #expect(session.apply(.sensor(.heading(t: 1.1, trueDeg: 0, accDeg: 5))) == .ignored)
    #expect(session.apply(.sensor(.controlTap(t: 1.1, pointId: "ground", x: 0, y: 0, z: 0))) == .ignored)
    #expect(session.apply(normalPose(0.9)) == .ignored)
    #expect(session.apply(normalPose(1.2)) == .pose)
}

@Test func relocatedControlPointsUseTheSameFrameAsMap() throws {
    let origin = testSite.origin
    let relocation = SitePackage.Relocation(dE: 20, dN: 30, rotationDeg: 90, pivot: origin)
    let site = SitePackage(origin: origin, controlPoints: [
        ControlPoint(id: "first", utm: origin, sigma: 0.2, kind: .ground),
        ControlPoint(id: "second", utm: UTM33(easting: origin.easting + 10, northing: origin.northing), sigma: 0.2, kind: .ground)
    ], relocation: relocation)
    var session = FieldAlignmentSession(site: site)
    session.apply(normalPose(1))
    for (identifier, east) in [("first", 0.0), ("second", 10.0)] {
        let result = session.apply(.sensor(.controlTap(t: 1, pointId: identifier, x: east, y: 0, z: 0)))
        guard case let .controlPoint(_, residual) = result else { Issue.record("Control point was not accepted"); return }
        #expect(residual < 1e-6)
    }
    #expect(session.filter.isInitialized)
    let aligned = session.filter.alignment.toMap(ARPlanar(x: 10, y: 0))
    #expect(abs(aligned.e) < 1e-6)
    #expect(abs(aligned.n - 10) < 1e-6)
    let restarted = FieldAlignmentSession(site: site)
    #expect(!restarted.filter.isInitialized)
    #expect(restarted.pose == nil)
}

@Test func newRunDropsCalibrationAndRejectsOldWorldCaptures() {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(normalPose(1))
    session.apply(.sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)))
    session.apply(.sensor(.heading(t: 1, trueDeg: 0, accDeg: 5)))
    session.apply(.sensor(.controlTap(t: 1, pointId: "ground", x: 0, y: 0, z: 0)))
    #expect(session.filter.isInitialized)
    #expect(session.sampledPointCount == 1)
    let previousWorld = session.worldID
    session.startNewRun(at: 10)
    #expect(session.worldID != previousWorld)
    #expect(session.pose == nil)
    #expect(!session.filter.isInitialized)
    #expect(session.sampledPointCount == 0)
    #expect(session.controlPointResiduals.isEmpty)
    #expect(session.excludedPointIDs.isEmpty)
    #expect(session.compassAccuracyDegrees == nil)
    #expect(session.apply(normalPose(9.9)) == .ignored)
    session.apply(normalPose(10.1))
    let delayedTap = FieldRecord.sensor(.controlTap(t: 10.1, pointId: "ground", x: 90, y: 0, z: 0))
    #expect(session.apply(delayedTap, worldID: previousWorld) == .ignored)
    #expect(session.controlPointResiduals.isEmpty)
    #expect(session.apply(delayedTap, worldID: session.worldID) != .ignored)
    #expect(session.sampledPointCount == 1)
}

@Test func arWorldResetInvalidatesPendingCaptureEvenWithCurrentTimestamp() {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(normalPose(1))
    session.apply(.sensor(.controlTap(t: 1, pointId: "ground", x: 0, y: 0, z: 0)))
    let previousWorld = session.worldID
    session.apply(.reset(t: 2))
    session.apply(normalPose(2.1))
    #expect(session.apply(.sensor(.controlTap(t: 2.1, pointId: "ground", x: 99, y: 0, z: 0)),
                          worldID: previousWorld) == .ignored)
    #expect(session.sampledPointCount == 0)
}

/// Issue #35: a tap that disagrees with the earlier ones must not move the alignment, and undo recovers.
@Test func inconsistentTapKeepsPreviousAlignmentUntilUndone() throws {
    let origin = Projection.utm33(lat: 49, lon: 15)
    func point(_ id: String, _ e: Double, _ n: Double) -> ControlPoint {
        ControlPoint(id: id, utm: UTM33(easting: origin.easting + e, northing: origin.northing + n), sigma: 0.2, kind: .ground)
    }
    let site = SitePackage(origin: origin, controlPoints: [point("a", 0, 0), point("b", 25, 0), point("c", 10, 20)])
    var session = FieldAlignmentSession(site: site)
    func tap(_ time: Double, _ id: String, _ e: Double, _ n: Double) -> FieldAlignmentSession.Outcome {
        session.apply(normalPose(time))
        return session.apply(.sensor(.controlTap(t: time, pointId: id, x: e, y: 0, z: -n, range: nil)))
    }
    _ = tap(1, "a", 0, 0)
    let acceptedOutcome = tap(2, "b", 25, 0)
    let accepted = session.captureResult(for: acceptedOutcome)
    #expect(accepted.outcome == "accepted")
    #expect(accepted.reason.isEmpty)
    #expect(session.calibrationCheck?.decision == .accepted)
    let before = session.filter.alignment
    session.apply(normalPose(2.5, east: 1))
    #expect(session.driftGuidance.distanceSinceControl == 1)
    let rejectedOutcome = tap(3, "c", 16, 12)
    #expect(session.driftGuidance.distanceSinceControl == 2)
    let rejected = session.captureResult(for: rejectedOutcome)
    #expect(rejected.outcome == "rejected")
    #expect(rejected.reason == "calibration_inconsistent")
    #expect(session.calibrationRejected)
    #expect(session.calibrationCheck?.decision == .inconsistent)
    #expect(session.acceptedPointIDs == ["a", "b"])
    #expect(session.rejectedPointIDs.contains("c"))
    #expect(session.controlPointResiduals["c"]?.needsRedo == true)
    #expect(session.controlPointResiduals["c"]?.suspicious == true)
    #expect(abs(session.filter.alignment.theta - before.theta) < 1e-9)
    #expect(abs(session.filter.alignment.t.e - before.t.e) < 1e-9)
    try session.removeControlPoint("c")
    #expect(!session.calibrationRejected)
    #expect(session.rejectedPointIDs.isEmpty)
    #expect(session.filter.isInitialized)
    let correctedOutcome = tap(4, "c", 10, 20)
    #expect(session.driftGuidance.distanceSinceControl == 0)
    #expect(session.driftGuidance.cumulativeDistance == 2)
    let corrected = session.captureResult(for: correctedOutcome)
    #expect(corrected.outcome == "accepted")
    #expect(session.calibrationCheck?.decision == .accepted)
    #expect(session.sampledPointCount == 3)
    #expect(session.acceptedPointIDs == ["a", "b", "c"])
    #expect(session.controlPointResiduals["c"]?.needsRedo == false)
    #expect(session.captureResult(for: .ignored).outcome == "rejected")
    _ = tap(5, "c", 16, 12)
    #expect(session.rejectedPointIDs.contains("c"))
    _ = tap(6, "c", 10, 20)
    #expect(session.rejectedPointIDs.isEmpty)
    #expect(session.acceptedPointIDs.count == 3)
    #expect(session.controlPointResiduals["c"]?.needsRedo == false)
}

@Test func shortBaselineCaptureNeedsRedoDespiteZeroResidual() {
    let origin = UTM33(easting: 500000, northing: 5540000)
    let site = SitePackage(origin: origin, controlPoints: [
        ControlPoint(id: "a", utm: origin, sigma: 0.2, kind: .ground),
        ControlPoint(id: "b", utm: UTM33(easting: origin.easting + 1, northing: origin.northing), sigma: 0.2, kind: .ground)
    ])
    var session = FieldAlignmentSession(site: site)
    session.apply(normalPose(1))
    session.apply(.sensor(.controlTap(t: 1, pointId: "a", x: 0, y: 0, z: 0)))
    let outcome = session.apply(.sensor(.controlTap(t: 1, pointId: "b", x: 1, y: 0, z: 0)))
    let capture = session.captureResult(for: outcome)
    #expect(capture.outcome == "rejected")
    #expect(capture.reason == "calibration_poorGeometry")
    #expect(session.acceptedPointIDs == ["a"])
    #expect(session.sampledPointCount == 2)
    #expect(session.controlPointResiduals["b"]?.needsRedo == true)
    #expect(session.controlPointResiduals["b"]?.suspicious == true)
    session.apply(.reset(t: 2))
    #expect(session.acceptedPointIDs.isEmpty)
    #expect(session.rejectedPointIDs.isEmpty)
    #expect(!session.calibrationRejected)
}

@Test func explicitCalibrationResetDropsFittedPositionAndReplaysIdentically() throws {
    var live = FieldAlignmentSession(site: testSite)
    live.apply(normalPose(1))
    live.apply(.sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)))
    live.apply(.sensor(.heading(t: 1, trueDeg: 0, accDeg: 5)))
    live.apply(.sensor(.controlTap(t: 1, pointId: "ground", x: 20, y: 0, z: 0)))
    #expect(live.filter.isInitialized)
    #expect(live.sampledPointCount == 1)
    var replay = live
    let previousWorld = live.worldID
    let reset = FieldRecord.reset(t: 2, clearCalibration: true)
    let decoded = try JSONDecoder().decode(FieldRecord.self, from: FieldRecording.line(reset))
    #expect(live.apply(reset) == .reset)
    #expect(replay.apply(decoded) == .reset)
    #expect(live.worldID != previousWorld)
    #expect(live.sampledPointCount == 0)
    #expect(live.filter.sigmaPos == FieldAlignmentSession(site: testSite).filter.sigmaPos)
    for record in [normalPose(2.1), .sensor(.heading(t: 2.1, trueDeg: 0, accDeg: 5))] {
        live.apply(record)
        replay.apply(record)
    }
    // Compass alone must not revive a position from the discarded control-point fit.
    #expect(!live.filter.isInitialized)
    let gps = FieldRecord.sensor(.gps(t: 2.1, lat: 49.001, lon: 15, hAcc: 4))
    #expect(live.apply(gps) == .gps)
    #expect(replay.apply(gps) == .gps)
    #expect(live.filter.isInitialized)
    #expect(live.filter.alignment.t == replay.filter.alignment.t)
    #expect(live.filter.alignment.theta == replay.filter.alignment.theta)
    #expect(live.filter.sigmaPos == replay.filter.sigmaPos)
}

@Test func legacyResetRetainsInterruptionRecoverySemantics() throws {
    var session = FieldAlignmentSession(site: testSite)
    session.apply(normalPose(1))
    session.apply(.sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)))
    session.apply(.sensor(.heading(t: 1, trueDeg: 0, accDeg: 5)))
    let legacy = try JSONDecoder().decode(FieldRecord.self, from: Data(#"{"reset":{"t":2}}"#.utf8))
    #expect(session.apply(legacy) == .reset)
    session.apply(normalPose(2.1))
    session.apply(.sensor(.heading(t: 2.1, trueDeg: 0, accDeg: 5)))
    #expect(session.filter.isInitialized)
}

/// Gamma: 8.4 m of range mismatch after 80 m should be modeled as initial VIO uncertainty after tracking loss.
@Test func initialLongWalkWithTrackingGapsAgesFirstPointWithoutInventingWalkedDistance() throws {
    let origin = UTM33(easting: 500000, northing: 5540000)
    let site = SitePackage(origin: origin, controlPoints: [
        ControlPoint(id: "a", utm: origin, sigma: 0.14, kind: .ground),
        ControlPoint(id: "b", utm: UTM33(easting: origin.easting + 80, northing: origin.northing), sigma: 0.14, kind: .ground)
    ])
    for gap in [true, false] {
        var session = FieldAlignmentSession(site: site)
        session.apply(normalPose(1))
        session.apply(.sensor(.controlTap(t: 1, pointId: "a", x: 0, y: 0, z: 0)))
        if gap {
            session.apply(.sensor(.arPose(t: 2, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "limited")))
            session.apply(normalPose(81, east: 88.4))
            #expect(session.walkedDistance == 0)
        } else {
            for step in 1...80 { session.apply(normalPose(1 + Double(step), east: Double(step) * 1.105)) }
        }
        let second = session.apply(.sensor(.controlTap(t: 81, pointId: "b", x: 88.4, y: 0, z: 0)))
        if !gap {
            #expect(session.captureResult(for: second).outcome == "rejected")
            continue
        }
        #expect(session.captureResult(for: second).outcome == "accepted")
        #expect(session.filter.isControlPointCalibrated)
        #expect(session.degradedSampleCount == 1)
        #expect(session.nearestCapturedPointID == "b")
        let local = session.filter.alignment.toMap(ARPlanar(x: 88.4, y: 0))
        #expect(abs(local.e - 80) < 0.1)
        let check = try #require(session.calibrationCheck)
        let checkedResidual = try #require(check.residuals["b"])
        #expect(abs(abs(local.e - 80) - checkedResidual) < 1e-9)
        // A much larger mistaken capture remains inconsistent, and cannot move the accepted fit.
        let before = session.filter.alignment
        let bad = session.apply(.sensor(.controlTap(t: 81, pointId: "b", x: 130, y: 0, z: 0)))
        #expect(session.captureResult(for: bad).outcome == "rejected")
        #expect(session.filter.alignment.t == before.t)
        session.apply(.sensor(.controlTap(t: 81, pointId: "b", x: 88.4, y: 0, z: 0)))
        // Return and recapture the first point in the drifted frame, making both observations current.
        session.apply(normalPose(161, east: 8.4))
        #expect(session.nearestCapturedPointID == "a")
        let replacement = session.apply(.sensor(.controlTap(t: 161, pointId: "a", x: 8.4, y: 0, z: 0)))
        #expect(session.captureResult(for: replacement).outcome == "accepted")
        #expect(session.sampledPointCount == 2)
        #expect(session.degradedSampleCount == 0)
        let info = try #require(session.lastReplacement)
        #expect(abs(info.shiftMetres - 8.4) < 1e-9)
        #expect(abs(session.filter.alignment.t.e + 8.4) < 1e-9)
    }
}
