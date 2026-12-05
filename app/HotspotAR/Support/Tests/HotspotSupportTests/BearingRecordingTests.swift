import Foundation
import HotspotCore
import HotspotSupport
import Testing

@Test func groundAndDistantPointsSupportRecordedBearingsWithoutRaycasts() throws {
    let origin = Projection.utm33(lat: 49, lon: 15)
    let site = SitePackage(origin: origin, controlPoints: [
        ControlPoint(id: "lamp", utm: UTM33(easting: origin.easting + 30, northing: origin.northing), sigma: 3, kind: .ground),
        ControlPoint(id: "survey", utm: UTM33(easting: origin.easting, northing: origin.northing + 20), sigma: 0.144, kind: .distantTarget)
    ])
    let records: [FieldRecord] = [
        .context(version: 1, site: site, geoJSON: Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)),
        .sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")),
        .sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)),
        .sensor(.heading(t: 1, trueDeg: 360, accDeg: 10)),
        .bearing(t: 1, pointId: "lamp", azimuthAR: 0),
        .bearing(t: 1, pointId: "survey", azimuthAR: .pi / 2)
    ]
    var data = Data()
    for record in records { data.append(try FieldRecording.line(record)) }
    let decoded = try FieldRecording.decode(data)
    var session = FieldAlignmentSession(site: site)
    for record in decoded.dropFirst().dropLast(2) { session.apply(record) }
    #expect(session.apply(decoded[4]) == .bearing)
    #expect(session.apply(decoded[5]) == .bearing)
    #expect(session.sightedPointIDs == ["lamp", "survey"])
    let sigma = session.filter.sigmaTheta
    #expect(session.apply(decoded[4]) == .ignored)
    #expect(session.filter.sigmaTheta == sigma)
    #expect(session.sampledPointCount == 0)
    session.apply(.reset(t: 2, clearCalibration: true))
    #expect(session.sightedPointIDs.isEmpty)
    #expect(session.apply(decoded[4]) == .ignored)
}

@Test func bearingRejectsCloseCoarsePointStalePoseAndLimitedTracking() {
    let origin = Projection.utm33(lat: 49, lon: 15)
    let site = SitePackage(origin: origin, controlPoints: [
        ControlPoint(id: "close", utm: UTM33(easting: origin.easting + 3, northing: origin.northing), sigma: 3, kind: .ground)
    ])
    var session = FieldAlignmentSession(site: site)
    session.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    session.apply(.sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)))
    session.apply(.sensor(.heading(t: 1, trueDeg: 360, accDeg: 10)))
    #expect(session.apply(.bearing(t: 1, pointId: "close", azimuthAR: 0)) == .ignored)
    #expect(session.apply(.bearing(t: 2, pointId: "close", azimuthAR: 0)) == .ignored)
    session.apply(.sensor(.arPose(t: 3, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "limited")))
    #expect(session.apply(.bearing(t: 3, pointId: "close", azimuthAR: 0)) == .ignored)
    #expect(session.sightedPointIDs.isEmpty)
}
