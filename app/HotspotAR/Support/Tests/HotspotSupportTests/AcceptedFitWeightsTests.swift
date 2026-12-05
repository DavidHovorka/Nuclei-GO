import Foundation
import HotspotCore
import HotspotSupport
import Testing

@Test func acceptedRefitUsesCheckedWeightsAfterTrackingDiscontinuities() throws {
    let origin = UTM33(easting: 500000, northing: 5500000)
    let maps: [(String, EN)] = [("A", EN(e: 0, n: 0)), ("B", EN(e: 20, n: 0)), ("C", EN(e: 0, n: 20))]
    let points = maps.map { id, map in
        ControlPoint(id: id, utm: UTM33(easting: origin.easting + map.e, northing: origin.northing + map.n),
                     sigma: 0.1, kind: .ground)
    }
    for discontinuity in ["tracking", "pause", "jump"] {
        var session = FieldAlignmentSession(site: SitePackage(origin: origin, controlPoints: points))
        session.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
        for (id, map) in maps {
            session.apply(.sensor(.controlTap(t: 1, pointId: id, x: map.e, y: 0, z: -map.n)))
        }
        #expect(session.filter.isControlPointCalibrated)
        if discontinuity == "tracking" {
            session.apply(.sensor(.arPose(t: 2, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "limited")))
        }
        let time: Double = discontinuity == "jump" ? 1.5 : 10
        session.apply(.sensor(.arPose(t: time, x: 100, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
        #expect(session.walkedDistance == 0)
        let outcome = session.apply(.sensor(.controlTap(t: time, pointId: "B", x: 20.5, y: 0, z: 0)))
        #expect(session.captureResult(for: outcome).outcome == "accepted")
        let pairs: [(ar: ARPlanar, map: EN, sigma: Double)] = maps.map { id, map in
            (ARPlanar(x: map.e + (id == "B" ? 0.5 : 0), y: map.n), map, 0.1)
        }
        let checkedFit = try RigidFit.solve(pairs: pairs)
        let shown = session.filter.alignment
        #expect(abs(shown.theta - checkedFit.alignment.theta) < 1e-9)
        #expect(abs(shown.t.e - checkedFit.alignment.t.e) < 1e-9)
        #expect(abs(shown.t.n - checkedFit.alignment.t.n) < 1e-9)
    }
}
