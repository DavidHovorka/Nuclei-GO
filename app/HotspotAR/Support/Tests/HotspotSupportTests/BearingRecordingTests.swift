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
    #expect(session.sightedPointPrecisions["lamp"] == .coarse)
    #expect(session.sightedPointPrecisions["survey"] == .precise)
    let sigma = session.filter.sigmaTheta
    #expect(session.apply(decoded[5]) == .bearing)
    #expect(session.filter.sigmaTheta == sigma)
    #expect(session.sampledPointCount == 0)
    session.apply(.reset(t: 2, clearCalibration: true))
    #expect(session.sightedPointIDs.isEmpty)
    #expect(session.sightedPointPrecisions.isEmpty)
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
    #expect(session.sightedPointPrecisions.isEmpty)
}

@Test func bearingsCannotReuseGroundSamplesOrBypassRejectedCalibration() throws {
    let origin = UTM33(easting: 500000, northing: 5500000)
    let points = [("a", 20.0, 0.0), ("b", 40.0, 0.0), ("c", 20.0, 20.0), ("target", 0.0, 60.0)].map { id, east, north in
        ControlPoint(id: id, utm: UTM33(easting: origin.easting + east, northing: origin.northing + north),
                     sigma: 0.2, kind: .ground)
    }
    var session = FieldAlignmentSession(site: SitePackage(origin: origin, controlPoints: points))
    session.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    session.apply(.sensor(.controlTap(t: 1, pointId: "a", x: 20, y: 0, z: 0)))
    session.apply(.sensor(.controlTap(t: 1, pointId: "b", x: 40, y: 0, z: 0)))
    #expect(session.filter.isControlPointCalibrated)
    let before = session.filter.alignment
    let sigma = session.filter.sigmaTheta
    // The same coordinate uncertainty cannot count as independent ground and bearing evidence.
    #expect(session.apply(.bearing(t: 1, pointId: "a", azimuthAR: 0.01)) == .ignored)
    session.apply(.sensor(.controlTap(t: 1, pointId: "c", x: 28, y: 0, z: -12)))
    #expect(session.calibrationRejected)
    #expect(session.apply(.bearing(t: 1, pointId: "c", azimuthAR: .pi / 4)) == .ignored)
    #expect(session.apply(.bearing(t: 1, pointId: "target", azimuthAR: .pi / 2 + 0.01)) == .ignored)
    #expect(session.filter.alignment.theta == before.theta)
    #expect(session.filter.alignment.t == before.t)
    #expect(session.filter.sigmaTheta == sigma)
    #expect(session.sightedPointIDs.isEmpty)
    #expect(session.sightedPointPrecisions.isEmpty)
    try session.excludeControlPoint("c")
    #expect(!session.calibrationRejected)
    #expect(session.apply(.bearing(t: 1, pointId: "c", azimuthAR: .pi / 4)) == .ignored)
    // Explicit sightings of new points still refine a valid locked fit.
    #expect(session.apply(.bearing(t: 1, pointId: "target", azimuthAR: .pi / 2 + 0.01)) == .bearing)
    #expect(session.filter.isControlPointCalibrated)
    #expect(session.apply(.sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 1))) == .ignored)
    #expect(session.apply(.sensor(.heading(t: 1, trueDeg: 180, accDeg: 1))) == .ignored)
}

@Test func groundRefitsClearOnlyDiscardedSightingsAndReplayIdentically() throws {
    let origin = UTM33(easting: 500000, northing: 5500000)
    let points = [("a", 20.0, 0.0), ("b", 40.0, 0.0), ("c", 20.0, 20.0), ("target", 0.0, 60.0)].map { id, east, north in
        ControlPoint(id: id, utm: UTM33(easting: origin.easting + east, northing: origin.northing + north),
                     sigma: 0.2, kind: .ground)
    }
    let site = SitePackage(origin: origin, controlPoints: points)
    let sight = FieldRecord.bearing(t: 1, pointId: "target", azimuthAR: .pi / 2 + 0.01)
    let records: [FieldRecord] = [
        .context(version: 1, site: site, geoJSON: Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)),
        .sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")),
        .sensor(.controlTap(t: 1, pointId: "a", x: 20, y: 0, z: 0)),
        .sensor(.controlTap(t: 1, pointId: "b", x: 40, y: 0, z: 0)), sight,
        .sensor(.controlTap(t: 1, pointId: "c", x: 28, y: 0, z: -12)),
        .sensor(.controlTap(t: 1, pointId: "c", x: 20, y: 0, z: -20)), sight
    ]
    let data = try records.reduce(into: Data()) { $0.append(try FieldRecording.line($1)) }
    let decoded = try FieldRecording.decode(data)
    var live = FieldAlignmentSession(site: site)
    var replay = FieldAlignmentSession(site: site)
    for (index, pair) in zip(records, decoded).enumerated() {
        let outcome = live.apply(pair.0)
        #expect(outcome == replay.apply(pair.1))
        #expect(live.filter.alignment.theta == replay.filter.alignment.theta)
        #expect(live.filter.alignment.t == replay.filter.alignment.t)
        #expect(live.filter.sigmaPos == replay.filter.sigmaPos)
        #expect(live.filter.sigmaTheta == replay.filter.sigmaTheta)
        #expect(live.sightedPointIDs == replay.sightedPointIDs)
        #expect(live.sightedPointPrecisions == replay.sightedPointPrecisions)
        if index == 4 || index == 7 {
            #expect(outcome == .bearing)
            #expect(live.sightedPointIDs == ["target"])
        } else if index == 5 {
            #expect(live.calibrationRejected)
            #expect(live.sightedPointIDs == ["target"])
        } else if index == 6 {
            #expect(!live.calibrationRejected)
            #expect(live.sightedPointIDs.isEmpty)
        }
    }
    // Exclude and undo also rebuild solely from the remaining ground samples.
    try live.excludeControlPoint("c")
    #expect(live.sightedPointIDs.isEmpty)
    #expect(live.apply(sight) == .bearing)
    try live.removeControlPoint("c")
    #expect(live.sightedPointIDs.isEmpty)
    #expect(live.apply(sight) == .bearing)
    // A normal accepted refit also replaces, rather than retains, the bearing correction.
    live.apply(.sensor(.controlTap(t: 1, pointId: "b", x: 40, y: 0, z: 0)))
    #expect(live.sightedPointIDs.isEmpty)
    #expect(live.apply(sight) == .bearing)
}

@Test func legacyBearingJSONWithoutPixelSigmaOrStationKeepsOneDegreeDefault() throws {
    let origin = Projection.utm33(lat: 49, lon: 15)
    let site = SitePackage(origin: origin, controlPoints: [
        ControlPoint(id: "legacy", utm: UTM33(easting: origin.easting + 30, northing: origin.northing),
                     sigma: 0.05, kind: .distantTarget)
    ])
    var data = try FieldRecording.line(.context(
        version: 1, site: site, geoJSON: Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)))
    data.append(Data("{\"bearing\":{\"t\":1,\"pointId\":\"legacy\",\"azimuthAR\":0}}\n".utf8))
    let decoded = try FieldRecording.decode(data)
    guard case let .bearing(_, _, _, aimSigma, station) = decoded[1] else {
        Issue.record("expected a legacy bearing")
        return
    }
    #expect(aimSigma == nil)
    #expect(station == nil)
    #expect(BearingSighting.aimSigmaRad == Double.pi / 180)
}
