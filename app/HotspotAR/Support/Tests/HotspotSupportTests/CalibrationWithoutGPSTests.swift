import Foundation
import HotspotCore
import HotspotSupport
import Testing

// Issue #80: weak or missing GPS must never block calibration. Two ground samples calibrate and lock the alignment
// without any GPS or compass sample. Synthetic data only.

private let noGPSOrigin = UTM33(easting: 500000, northing: 5500000)
/// The unknown AR-to-map transform the two taps must recover: rotated and shifted, so a fit from the zero frame or
/// from a heading guess would fail the checks below.
private let truth = Alignment(theta: 0.6, t: EN(e: 35, n: -18))

private func noGPSSite() -> SitePackage {
    let points: [ControlPoint] = [("A", 0.0, 0.0), ("B", 22.0, 6.0), ("C", 4.0, 18.0)].map { point in
        let utm = UTM33(easting: noGPSOrigin.easting + point.1, northing: noGPSOrigin.northing + point.2)
        return ControlPoint(id: point.0, utm: utm, sigma: 0.1, kind: .ground)
    }
    return SitePackage(origin: noGPSOrigin, controlPoints: points)
}

private func pose(_ time: Double, at map: EN) -> FieldRecord {
    let ar: ARPlanar = truth.toAR(map)
    return .sensor(.arPose(t: time, x: ar.x, y: 1.5, z: -ar.y, yaw: 0.2, tracking: "normal"))
}

private func tap(_ time: Double, _ id: String, _ map: EN) -> FieldRecord {
    let ar: ARPlanar = truth.toAR(map)
    return .sensor(.controlTap(t: time, pointId: id, x: ar.x, y: 0, z: -ar.y, range: 2))
}

private func gap(_ first: EN, _ second: EN) -> Double {
    hypot(first.e - second.e, first.n - second.n)
}

@Test func twoGroundPointsCalibrateAndLockWithoutAnyGPSSample() {
    let site = noGPSSite()
    let mapA = EN(e: 0, n: 0)
    let mapB = EN(e: 22, n: 6)
    var session = FieldAlignmentSession(site: site)
    #expect(session.apply(pose(1, at: EN(e: 1, n: -2))) == .pose)
    #expect(!session.filter.hasPositionEstimate)
    #expect(!session.filter.hasHeadingEstimate)

    #expect(session.apply(tap(1.2, "A", mapA)) == .controlPoint(id: "A", residual: 0))
    #expect(session.calibrationCheck?.decision == .insufficient)
    #expect(!session.filter.isControlPointCalibrated)

    #expect(session.apply(pose(5, at: EN(e: 20, n: 4))) == .pose)
    let outcome = session.apply(tap(5.2, "B", mapB))
    guard case let .controlPoint(id, residual) = outcome else {
        Issue.record("The second tap must reach the alignment without GPS, got \(outcome)")
        return
    }
    #expect(id == "B")
    #expect(residual < 0.01)
    #expect(session.calibrationCheck?.decision == .accepted)
    #expect(session.filter.isControlPointCalibrated)
    #expect(session.filter.isInitialized)
    #expect(session.renderResponse == .calibrated)
    #expect(session.acceptedPointIDs == ["A", "B"])

    // The fit recovers the true transform: an independent point C lands on its map position.
    let mapC = EN(e: 4, n: 18)
    let predictedC: EN = session.filter.alignment.toMap(truth.toAR(mapC))
    #expect(gap(predictedC, mapC) < 0.05)
    let headingError: Double = abs(atan2(sin(session.filter.alignment.theta - truth.theta),
                                         cos(session.filter.alignment.theta - truth.theta)))
    #expect(headingError < 0.01)

    // Locked: a late weak GPS fix far away and a compass heading do not move the alignment.
    let locked = session.filter.alignment
    let far = Projection.latLon(UTM33(easting: noGPSOrigin.easting + 300, northing: noGPSOrigin.northing + 200))
    for step in 0..<5 {
        let time = 6 + Double(step)
        session.apply(pose(time, at: EN(e: 20, n: 4)))
        #expect(session.apply(.sensor(.gps(t: time, lat: far.lat, lon: far.lon, hAcc: 65))) == .ignored)
        #expect(session.apply(.sensor(.heading(t: time, trueDeg: 90, accDeg: 20))) == .ignored)
        #expect(session.filter.alignment.theta == locked.theta)
        #expect(session.filter.alignment.t == locked.t)
    }
}
