import Foundation
import HotspotCore
import HotspotSupport
import Testing

/// Issue #58: re-sighting a point after VIO drift replaces its sample and corrects the alignment near the user.
private let driftOrigin = UTM33(easting: 500000, northing: 5500000)
private let driftMap: [String: EN] = ["A": EN(e: 0, n: 0), "B": EN(e: 8, n: 0), "C": EN(e: 0, n: 8)]
/// The AR frame after 50 m of walking: 1.4 m and 0.6 degrees away from the frame of the first taps.
private let drifted = Alignment(theta: 0.01, t: EN(e: 1.2, n: -0.8))

private func driftSite() -> SitePackage {
    let points: [ControlPoint] = ["A", "B", "C"].map { id in
        let map = driftMap[id] ?? EN(e: 0, n: 0)
        let utm = UTM33(easting: driftOrigin.easting + map.e, northing: driftOrigin.northing + map.n)
        return ControlPoint(id: id, utm: utm, sigma: 0.1, kind: .ground)
    }
    return SitePackage(origin: driftOrigin, controlPoints: points)
}

private func walkPose(_ time: Double, east: Double) -> FieldRecord {
    .sensor(.arPose(t: time, x: east, y: 1.5, z: 0, yaw: 0, tracking: "normal"))
}

private func driftTap(_ time: Double, _ id: String, _ ar: ARPlanar) -> FieldRecord {
    .sensor(.controlTap(t: time, pointId: id, x: ar.x, y: 0, z: -ar.y))
}

/// Samples A, B and C before drift (AR frame equal to the map), then walks 25 m out and back.
private func sampledAndWalked() -> FieldAlignmentSession {
    var session = FieldAlignmentSession(site: driftSite())
    session.apply(walkPose(1, east: 0))
    for id in ["A", "B", "C"] {
        let map = driftMap[id] ?? EN(e: 0, n: 0)
        session.apply(driftTap(1, id, ARPlanar(x: map.e, y: map.n)))
    }
    let path: [Int] = Array(1...25) + Array((0..<25).reversed())
    for (index, east) in path.enumerated() {
        session.apply(walkPose(2 + Double(index), east: Double(east)))
    }
    return session
}

private func errorAtUser(_ alignment: Alignment) -> Double {
    let user = ARPlanar(x: 0, y: 0)
    let fitted = alignment.toMap(user)
    let truth = drifted.toMap(user)
    return hypot(fitted.e - truth.e, fitted.n - truth.n)
}

@Test func resightingTwoNearbyPointsAfterDriftCorrectsAlignmentAtUser() throws {
    var session = sampledAndWalked()
    #expect(abs(session.walkedDistance - 50) < 1e-9)
    #expect(session.calibrationCheck?.decision == .accepted)
    let time = 100.0
    session.apply(walkPose(time, east: 0))
    let newA = drifted.toAR(driftMap["A"] ?? EN(e: 0, n: 0))
    let newB = drifted.toAR(driftMap["B"] ?? EN(e: 0, n: 0))

    let outcomeA = session.apply(driftTap(time, "A", newA))
    #expect(session.captureResult(for: outcomeA).outcome == "accepted")
    let replacement = try #require(session.lastReplacement)
    #expect(replacement.pointID == "A")
    #expect(abs(replacement.walkedSinceReplacedMetres - 50) < 1e-9)
    #expect(replacement.shiftMetres > 1)

    let outcomeB = session.apply(driftTap(time, "B", newB))
    #expect(session.captureResult(for: outcomeB).outcome == "accepted")
    #expect(session.lastReplacement?.pointID == "B")
    // Replaced, not appended: still three samples, and only C is from before the walk.
    #expect(session.sampledPointCount == 3)
    #expect(session.acceptedPointIDs == ["A", "B", "C"])
    #expect(abs((session.oldestSampleWalkedMetres ?? 0) - 50) < 1e-9)
    #expect(session.controlPointResiduals["C"]?.suspicious == false)

    // Previous behaviour: stale C kept its full weight in the fit.
    let mapC = driftMap["C"] ?? EN(e: 0, n: 0)
    let equalWeights: [(ar: ARPlanar, map: EN, sigma: Double)] = [
        (ar: newA, map: driftMap["A"] ?? EN(e: 0, n: 0), sigma: 0.1),
        (ar: newB, map: driftMap["B"] ?? EN(e: 0, n: 0), sigma: 0.1),
        (ar: ARPlanar(x: mapC.e, y: mapC.n), map: mapC, sigma: 0.1)
    ]
    let previous = try RigidFit.solve(pairs: equalWeights)
    let previousError = errorAtUser(previous.alignment)
    let currentError = errorAtUser(session.filter.alignment)
    #expect(previousError > 0.2)
    #expect(currentError < 0.1)
    #expect(currentError < previousError / 3)
}

@Test func undoAndResetStillWorkAfterReplacingStaleSamples() throws {
    var session = sampledAndWalked()
    session.apply(walkPose(100, east: 0))
    session.apply(driftTap(100, "A", drifted.toAR(driftMap["A"] ?? EN(e: 0, n: 0))))
    session.apply(driftTap(100, "B", drifted.toAR(driftMap["B"] ?? EN(e: 0, n: 0))))
    let before = errorAtUser(session.filter.alignment)

    // Undo of the stale point rebuilds from the two fresh samples with the same aging.
    try session.removeControlPoint("C")
    #expect(session.filter.isControlPointCalibrated)
    #expect(session.sampledPointCount == 2)
    #expect(errorAtUser(session.filter.alignment) < 0.01)
    #expect(errorAtUser(session.filter.alignment) <= before + 1e-9)
    #expect(session.oldestSampleWalkedMetres == 0)

    // Undo of a replaced point forgets its replacement info too.
    // A single remaining sample cannot be refitted, so the last fit stays frozen (issue #72).
    try session.removeControlPoint("B")
    #expect(session.lastReplacement == nil)
    #expect(session.filter.isControlPointCalibrated)
    #expect(session.isAlignmentFrozen)

    session.apply(.reset(t: 101))
    #expect(session.walkedDistance == 0)
    #expect(session.lastReplacement == nil)
    #expect(session.oldestSampleWalkedMetres == nil)
    #expect(session.sampledPointCount == 0)
}

@Test func rebuildAfterRejectedTapKeepsStaleSamplesDownWeighted() throws {
    var session = sampledAndWalked()
    session.apply(walkPose(100, east: 0))
    // A gross mistap on A is rejected and keeps the last consistent alignment.
    let alignment = session.filter.alignment
    session.apply(driftTap(100, "A", ARPlanar(x: 6, y: -6)))
    #expect(session.calibrationRejected)
    #expect(session.filter.alignment.theta == alignment.theta)
    // Re-sighting A correctly rebuilds the filter from every retained tap with their walked distances.
    session.apply(driftTap(100, "A", drifted.toAR(driftMap["A"] ?? EN(e: 0, n: 0))))
    session.apply(driftTap(100, "B", drifted.toAR(driftMap["B"] ?? EN(e: 0, n: 0))))
    #expect(!session.calibrationRejected)
    #expect(errorAtUser(session.filter.alignment) < 0.1)
}

/// Issue #87: the sample age in the diagnostics follows the samples the filter uses, not a rejected new tap.
@Test func rejectedResightingKeepsTheAgeOfTheStillUsedSample() throws {
    var session = sampledAndWalked()
    session.apply(walkPose(100, east: 0))
    session.apply(driftTap(100, "A", drifted.toAR(driftMap["A"] ?? EN(e: 0, n: 0))))
    session.apply(driftTap(100, "B", drifted.toAR(driftMap["B"] ?? EN(e: 0, n: 0))))
    // C is now the only sample from before the walk, and the fit still uses it.
    #expect(abs((session.oldestSampleWalkedMetres ?? 0) - 50) < 1e-9)
    let alignment = session.filter.alignment

    // A gross mistap replaces the stored sample of C but is rejected, so the filter keeps the old C.
    session.apply(driftTap(100, "C", ARPlanar(x: 6, y: -6)))
    #expect(session.calibrationRejected)
    #expect(session.filter.alignment.theta == alignment.theta)
    #expect(abs((session.oldestSampleWalkedMetres ?? 0) - 50) < 1e-9)

    // A correct re-sighting of C is accepted and only then the fit is free of samples from before the walk.
    session.apply(driftTap(100, "C", drifted.toAR(driftMap["C"] ?? EN(e: 0, n: 0))))
    #expect(session.calibrationRejected == false)
    #expect(session.oldestSampleWalkedMetres == 0)
}

@Test func sampleAgeIsUnavailableWithoutAControlFit() {
    var session = FieldAlignmentSession(site: driftSite())
    session.apply(walkPose(1, east: 0))
    session.apply(driftTap(1, "A", ARPlanar(x: 0, y: 0)))
    // One retained tap is not applied (issue #72), so no sample shapes the alignment yet.
    #expect(session.oldestSampleWalkedMetres == nil)
    session.apply(driftTap(1, "B", ARPlanar(x: 8, y: 0)))
    #expect(session.oldestSampleWalkedMetres == 0)
}

@Test func walkedDistanceIgnoresGapsAndJumps() {
    var session = FieldAlignmentSession(site: driftSite())
    session.apply(walkPose(1, east: 0))
    session.apply(walkPose(2, east: 1))
    // A pause in pose callbacks followed by a relocalized position adds nothing.
    session.apply(walkPose(10, east: 40))
    // A jump faster than walking speed within one interval adds nothing either.
    session.apply(walkPose(10.5, east: 80))
    session.apply(walkPose(11.5, east: 81))
    #expect(abs(session.walkedDistance - 2) < 1e-9)
}
