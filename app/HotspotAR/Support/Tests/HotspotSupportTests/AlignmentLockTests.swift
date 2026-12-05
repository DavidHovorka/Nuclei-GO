import Foundation
import HotspotCore
import HotspotSupport
import Testing

// Issue #72: after calibration taps GPS must not move the alignment, and undoing or excluding a point must not
// drop the overlay back to GPS and compass (a jump of about 200 m in the field). Synthetic data only.

private let lockOrigin = UTM33(easting: 500000, northing: 5500000)
/// Where GPS places the user: far from the AR frame that the taps define, like a GPS fix far from the site frame.
private let gpsOffset = EN(e: 150, n: 130)

private func lockSite(sigma: Double, _ points: [(id: String, e: Double, n: Double)]) -> SitePackage {
    let controlPoints: [ControlPoint] = points.map { point in
        let utm = UTM33(easting: lockOrigin.easting + point.e, northing: lockOrigin.northing + point.n)
        return ControlPoint(id: point.id, utm: utm, sigma: sigma, kind: .ground)
    }
    return SitePackage(origin: lockOrigin, controlPoints: controlPoints)
}

private func lockPose(_ time: Double) -> FieldRecord {
    .sensor(.arPose(t: time, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal"))
}

/// A tap where the AR frame equals the map frame, displaced by `error` metres.
private func lockTap(_ time: Double, _ id: String, _ map: EN, error: EN = EN(e: 0, n: 0)) -> FieldRecord {
    .sensor(.controlTap(t: time, pointId: id, x: map.e + error.e, y: 0, z: -(map.n + error.n)))
}

private func lockGPS(_ time: Double, jitter: Double = 0) -> FieldRecord {
    let utm = UTM33(easting: lockOrigin.easting + gpsOffset.e + jitter, northing: lockOrigin.northing + gpsOffset.n - jitter)
    let geographic = Projection.latLon(utm)
    return .sensor(.gps(t: time, lat: geographic.lat, lon: geographic.lon, hAcc: 4))
}

private func lockHeading(_ time: Double, degrees: Double = 12) -> FieldRecord {
    .sensor(.heading(t: time, trueDeg: degrees, accDeg: 5))
}

private func positionAtUser(_ session: FieldAlignmentSession) -> EN {
    session.filter.alignment.toMap(ARPlanar(x: 0, y: 0))
}

private func distance(_ first: EN, _ second: EN) -> Double {
    hypot(first.e - second.e, first.n - second.n)
}

private func sameAlignment(_ first: Alignment, _ second: Alignment) -> Bool {
    first.theta == second.theta && first.t == second.t
}

/// GPS and compass first, so the filter shows an approximate alignment far from the tapped frame.
private func gpsInitialized(_ site: SitePackage) -> FieldAlignmentSession {
    var session = FieldAlignmentSession(site: site)
    session.apply(lockPose(1))
    session.apply(lockGPS(1))
    session.apply(lockHeading(1))
    return session
}

/// Mapped lamps with sigma 3 m and truly degenerate baselines cannot pass the check. None of their taps may move
/// the alignment, because nothing locks GPS out while they are not applied.
@Test func degenerateLampTapsNeverMoveTheGPSAlignment() {
    let lamps: [(id: String, e: Double, n: Double)] = [("A", 0, 0), ("B", 1, 0), ("C", 2, 0)]
    let map: [String: EN] = Dictionary(uniqueKeysWithValues: lamps.map { ($0.id, EN(e: $0.e, n: $0.n)) })
    let site = lockSite(sigma: 3, lamps)
    var records: [FieldRecord] = []
    var time = 1.0
    for (index, id) in ["A", "B", "C"].enumerated() {
        for step in 0..<3 {
            time += 1
            records.append(lockPose(time))
            records.append(lockGPS(time, jitter: Double(step) * 0.7))
            records.append(lockHeading(time, degrees: 12 + Double(index)))
        }
        records.append(lockTap(time, id, map[id] ?? EN(e: 0, n: 0), error: EN(e: 0.4, n: -0.3)))
    }
    time += 1
    records.append(lockPose(time))
    records.append(lockGPS(time, jitter: 2))

    var full = gpsInitialized(site)
    var sensorsOnly = gpsInitialized(site)
    var gpsAfterTaps = 0
    for record in records {
        let outcome = full.apply(record)
        var isTap = false
        if case .sensor(.controlTap) = record { isTap = true }
        if !isTap { sensorsOnly.apply(record) }
        if outcome == .gps, full.sampledPointCount > 0 { gpsAfterTaps += 1 }
        // The lock engages exactly when an accepted fit is shown; otherwise the taps had no effect at all.
        #expect(!full.filter.isControlPointCalibrated)
        #expect(sameAlignment(full.filter.alignment, sensorsOnly.filter.alignment))
        #expect(full.renderResponse == .approximate)
    }
    #expect(gpsAfterTaps > 0)
    #expect(full.sampledPointCount == 3)
    let check = full.calibrationCheck
    #expect(check?.decision == .poorGeometry)
    #expect((check?.geometryHeadingSigmaDeg ?? 0) > CalibrationCheck.maximumHeadingSigmaDeg)
}

/// Issue #99: field-scale OSM baselines are weak but must replace the coarse sensors and lock them out.
@Test func weakFieldLampGeometryAppliesAndLocksOutGPSAndCompass() {
    let site = lockSite(sigma: 3, [("A", 0, 0), ("B", 14.7, 0), ("C", 29.7, 0)])
    var session = gpsInitialized(site)
    let approximate = session.filter.alignment
    session.apply(lockTap(1, "A", EN(e: 0, n: 0)))
    #expect(!session.filter.isControlPointCalibrated)
    #expect(sameAlignment(session.filter.alignment, approximate))
    for (index, entry) in [("B", 14.7), ("C", 29.7)].enumerated() {
        let (id, east) = entry
        let time = Double(index) + 2
        session.apply(lockPose(time))
        let outcome = session.apply(lockTap(time, id, EN(e: east, n: 0)))
        #expect(session.captureResult(for: outcome).outcome == "accepted")
        #expect(session.calibrationCheck?.decision == .accepted)
        #expect(session.calibrationCheck?.geometryWeak == true)
        #expect(!session.calibrationRejected)
        #expect(session.filter.isControlPointCalibrated)
        #expect(session.renderResponse == .calibrated)
        #expect(distance(positionAtUser(session), EN(e: 0, n: 0)) < 1e-6)
        let locked = session.filter.alignment
        #expect(session.apply(lockGPS(time + 0.1, jitter: 10)) == .ignored)
        #expect(session.apply(lockHeading(time + 0.2, degrees: 30)) == .ignored)
        #expect(sameAlignment(session.filter.alignment, locked))
    }
}

@Test func ambiguousDisagreeingPairIsMarkedForRemeasurement() {
    let site = lockSite(sigma: 3, [("A", 0, 0), ("B", 14.72, 0), ("C", 29.69, 0)])
    var session = gpsInitialized(site)
    session.apply(lockTap(1, "A", EN(e: 0, n: 0)))
    session.apply(lockTap(1, "B", EN(e: -0.29, n: 0)))
    let outcome = session.apply(lockTap(1, "C", EN(e: 0.13, n: 0)))
    #expect(session.captureResult(for: outcome).reason == "calibration_inconsistent")
    #expect(session.calibrationCheck?.suspectPairIDs == ["A", "C"])
    #expect(session.rejectedPointIDs.contains("A"))
    #expect(session.rejectedPointIDs.contains("C"))
    #expect(session.controlPointResiduals["A"]?.needsRedo == true)
    #expect(session.controlPointResiduals["C"]?.needsRedo == true)
}

@Test func lampsFarEnoughApartStillCalibrateAndLock() {
    let site = lockSite(sigma: 3, [("A", 0, 0), ("B", 60, 0)])
    var session = gpsInitialized(site)
    session.apply(lockTap(1, "A", EN(e: 0, n: 0)))
    #expect(!session.filter.isControlPointCalibrated)
    session.apply(lockTap(1, "B", EN(e: 60, n: 0)))
    #expect(session.calibrationCheck?.decision == .accepted)
    #expect(session.filter.isControlPointCalibrated)
}

/// Finding 1: the first tap alone is retained but not applied; the accepted second tap locks immediately and no
/// later GPS fix or compass heading moves the alignment.
@Test func acceptedFitLocksOutGPSAndCompassFromTheFirstFit() {
    let site = lockSite(sigma: 0.1, [("A", 0, 0), ("B", 20, 0), ("C", 0, 15)])
    var session = gpsInitialized(site)
    let approximate = session.filter.alignment
    #expect(session.apply(lockTap(1, "A", EN(e: 0, n: 0))) != .ignored)
    #expect(session.calibrationCheck?.decision == .insufficient)
    #expect(sameAlignment(session.filter.alignment, approximate))
    #expect(!session.filter.isControlPointCalibrated)
    session.apply(lockPose(2))
    #expect(session.apply(lockGPS(2, jitter: 1)) == .gps)

    session.apply(lockTap(2, "B", EN(e: 20, n: 0)))
    #expect(session.calibrationCheck?.decision == .accepted)
    #expect(session.filter.isControlPointCalibrated)
    #expect(session.renderResponse == .calibrated)
    #expect(distance(positionAtUser(session), EN(e: 0, n: 0)) < 1e-6)
    let locked = session.filter.alignment
    for step in 0..<20 {
        let time = 3 + Double(step)
        session.apply(lockPose(time))
        #expect(session.apply(lockGPS(time, jitter: Double(step % 5))) == .ignored)
        #expect(session.apply(lockHeading(time, degrees: Double(step))) == .ignored)
        #expect(sameAlignment(session.filter.alignment, locked))
    }
}

/// Finding 2: undo keeps a valid fit from the remaining points, then freezes the last fit; it never restarts from
/// the zero frame and never hands the alignment back to GPS and compass.
@Test func removingPointsRefitsOrFreezesButNeverFallsBackToGPS() throws {
    let points: [String: EN] = ["A": EN(e: 0, n: 0), "B": EN(e: 20, n: 0), "C": EN(e: 0, n: 15)]
    let site = lockSite(sigma: 0.1, [("A", 0, 0), ("B", 20, 0), ("C", 0, 15)])
    var session = gpsInitialized(site)
    for id in ["A", "B", "C"] {
        session.apply(lockTap(1, id, points[id] ?? EN(e: 0, n: 0), error: EN(e: 0.05, n: -0.04)))
    }
    #expect(session.filter.isControlPointCalibrated)
    let calibrated = positionAtUser(session)
    #expect(distance(calibrated, EN(e: 0, n: 0)) < 0.2)

    try session.removeControlPoint("C")
    #expect(session.calibrationCheck?.decision == .accepted)
    #expect(session.filter.isControlPointCalibrated)
    #expect(!session.isAlignmentFrozen)
    #expect(distance(positionAtUser(session), calibrated) < 0.2)

    let lastGood = session.filter.alignment
    try session.removeControlPoint("B")
    #expect(session.isAlignmentFrozen)
    #expect(session.filter.isControlPointCalibrated)
    #expect(!session.calibrationRejected)
    #expect(session.renderResponse == .calibrated)
    #expect(sameAlignment(session.filter.alignment, lastGood))
    session.apply(lockPose(2))
    #expect(session.apply(lockGPS(2)) == .ignored)
    #expect(session.apply(lockHeading(2)) == .ignored)
    #expect(sameAlignment(session.filter.alignment, lastGood))
    #expect(distance(positionAtUser(session), gpsOffset) > 100)

    // Removing the last sample keeps the frozen fit too.
    try session.removeControlPoint("A")
    #expect(session.sampledPointCount == 0)
    #expect(session.isAlignmentFrozen)
    #expect(sameAlignment(session.filter.alignment, lastGood))

    // A new accepted set refits from the retained samples only and unfreezes.
    session.apply(lockTap(2, "A", points["A"] ?? EN(e: 0, n: 0)))
    #expect(session.isAlignmentFrozen)
    session.apply(lockTap(2, "C", points["C"] ?? EN(e: 0, n: 0)))
    #expect(!session.isAlignmentFrozen)
    #expect(session.filter.isControlPointCalibrated)
    #expect(distance(positionAtUser(session), EN(e: 0, n: 0)) < 1e-6)

    session.apply(.reset(t: 3, clearCalibration: true))
    #expect(!session.isAlignmentFrozen)
    #expect(!session.filter.isControlPointCalibrated)
}

/// Finding 2: excluding a point so that the rest disagree keeps the last fit instead of a fresh filter.
@Test func excludingIntoAnInconsistentSetKeepsTheLastFit() throws {
    let points: [String: EN] = ["A": EN(e: 0, n: 0), "B": EN(e: 20, n: 0), "C": EN(e: 0, n: 15), "D": EN(e: 20, n: 15)]
    let site = lockSite(sigma: 0.1, [("A", 0, 0), ("B", 20, 0), ("C", 0, 15), ("D", 20, 15)])
    var session = gpsInitialized(site)
    for id in ["A", "B", "C"] { session.apply(lockTap(1, id, points[id] ?? EN(e: 0, n: 0))) }
    #expect(session.filter.isControlPointCalibrated)
    session.apply(lockTap(1, "D", points["D"] ?? EN(e: 0, n: 0), error: EN(e: 4, n: -3)))
    #expect(session.calibrationRejected)
    let lastGood = session.filter.alignment

    try session.excludeControlPoint("A")
    #expect(session.calibrationCheck?.decision == .inconsistent)
    #expect(session.isAlignmentFrozen)
    #expect(session.filter.isControlPointCalibrated)
    #expect(sameAlignment(session.filter.alignment, lastGood))
    session.apply(lockPose(2))
    #expect(session.apply(lockGPS(2)) == .ignored)
    #expect(sameAlignment(session.filter.alignment, lastGood))

    // Undoing the bad tap leaves B and C, which refit without the excluded A.
    try session.removeControlPoint("D")
    #expect(session.calibrationCheck?.decision == .accepted)
    #expect(!session.isAlignmentFrozen)
    #expect(!session.calibrationRejected)
    #expect(session.filter.isControlPointCalibrated)
    #expect(distance(positionAtUser(session), EN(e: 0, n: 0)) < 1e-6)
}

/// Finding 2: without a fit, removing an unapplied single tap leaves the GPS and compass alignment untouched.
@Test func removingAnUnappliedTapKeepsTheGPSAlignment() throws {
    let site = lockSite(sigma: 0.1, [("A", 0, 0), ("B", 20, 0)])
    var session = gpsInitialized(site)
    let approximate = session.filter.alignment
    session.apply(lockTap(1, "A", EN(e: 0, n: 0)))
    try session.removeControlPoint("A")
    #expect(session.filter.isInitialized)
    #expect(!session.isAlignmentFrozen)
    #expect(!session.filter.isControlPointCalibrated)
    #expect(sameAlignment(session.filter.alignment, approximate))
    #expect(distance(positionAtUser(session), gpsOffset) < 1)
}

/// Finding 4: the first GPS fix and heading are logged apart from later corrections.
@Test func firstGPSAndHeadingAreNamedAsInitialization() {
    let site = lockSite(sigma: 0.1, [("A", 0, 0), ("B", 20, 0)])
    var session = FieldAlignmentSession(site: site)
    session.apply(lockPose(1))
    var names: [String] = []
    for record in [lockGPS(1), lockHeading(1), lockGPS(1.2, jitter: 1), lockHeading(1.2)] {
        let hadPosition: Bool = session.filter.hasPositionEstimate
        let hadHeading: Bool = session.filter.hasHeadingEstimate
        let outcome = session.apply(record)
        if let name = AlignmentChangeTrigger.name(for: outcome, hadPosition: hadPosition, hadHeading: hadHeading) {
            names.append(name)
        }
    }
    #expect(names == ["gps_initialization", "heading_initialization", "gps", "heading"])
    let controlPoint = FieldAlignmentSession.Outcome.controlPoint(id: "A", residual: 0)
    #expect(AlignmentChangeTrigger.name(for: controlPoint, hadPosition: true, hadHeading: true) == "control_point")
    #expect(AlignmentChangeTrigger.name(for: .pose, hadPosition: true, hadHeading: true) == nil)
}
