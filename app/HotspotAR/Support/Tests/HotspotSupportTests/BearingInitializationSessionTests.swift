import Foundation
import HotspotCore
import HotspotSupport
import Testing

private func makeBearingSite() -> (origin: UTM33, site: SitePackage) {
    let origin = Projection.utm33(lat: 49, lon: 15)
    let specs: [(String, Double, Double, Double, ControlPoint.Kind)] = [
        ("east", 60, 0, 0.144, .ground),
        ("north", 0, 60, 0.144, .ground),
        ("northwest", -30, 60, 0.144, .ground),
        ("southwest", -40, -50, 0.144, .ground),
        ("narrow", 60, 8, 0.144, .ground),
        ("northeast", 50, 50, 0.144, .distantTarget)
    ]
    let points = specs.map { spec in
        ControlPoint(
            id: spec.0,
            utm: UTM33(easting: origin.easting + spec.1, northing: origin.northing + spec.2),
            sigma: spec.3,
            kind: spec.4)
    }
    return (origin, SitePackage(origin: origin, controlPoints: points))
}

private func wrappedAngle(_ angle: Double) -> Double {
    let value = angle.remainder(dividingBy: 2.0 * Double.pi)
    return value <= -Double.pi ? value + 2.0 * Double.pi : value
}

private func azimuthAR(east: Double, north: Double, theta: Double, errorDeg: Double = 0) -> Double {
    wrappedAngle(atan2(north, east) - theta + errorDeg * Double.pi / 180.0)
}

@Test func unusableCompassInitializesFromBearingsWithGPSAndReplaysIdentically() throws {
    let (_, site) = makeBearingSite()
    let trueTheta = 0.35
    let records: [FieldRecord] = [
        .context(version: 1, site: site, geoJSON: Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)),
        .sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")),
        .sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 8)),
        // Compass accuracy above 25 deg is rejected by the filter.
        .sensor(.heading(t: 1, trueDeg: 180, accDeg: 30)),
        .bearing(t: 1.1, pointId: "east", azimuthAR: azimuthAR(east: 60, north: 0, theta: trueTheta)),
        .bearing(t: 1.2, pointId: "northwest", azimuthAR: azimuthAR(east: -30, north: 60, theta: trueTheta)),
        .bearing(t: 1.3, pointId: "southwest", azimuthAR: azimuthAR(east: -40, north: -50, theta: trueTheta))
    ]

    let data = try records.reduce(into: Data()) { $0.append(try FieldRecording.line($1)) }
    let decoded = try FieldRecording.decode(data)

    var live = FieldAlignmentSession(site: site)
    var replay = FieldAlignmentSession(site: site)

    for (index, pair) in zip(records, decoded).enumerated() {
        let liveOutcome = live.apply(pair.0)
        let replayOutcome = replay.apply(pair.1)
        #expect(liveOutcome == replayOutcome)
        #expect(live.filter.isInitialized == replay.filter.isInitialized)
        #expect(live.filter.alignment.theta == replay.filter.alignment.theta)
        #expect(live.filter.alignment.t == replay.filter.alignment.t)
        #expect(live.sightedPointIDs == replay.sightedPointIDs)
        #expect(live.pendingBearingPointIDs == replay.pendingBearingPointIDs)

        if index == 3 {
            #expect(liveOutcome == .ignored)
            #expect(!live.filter.isInitialized)
            #expect(live.compassAccuracyDegrees == 30)
        } else if index == 4 {
            #expect(liveOutcome == .bearing)
            #expect(!live.filter.isInitialized)
            #expect(live.pendingBearingPointIDs == ["east"])
            #expect(live.bearingInitialization?.status == .insufficientBearings)
        } else if index == 5 {
            #expect(liveOutcome == .bearing)
            #expect(live.filter.isInitialized)
            #expect(!live.filter.isControlPointCalibrated)
            #expect(live.pendingBearingPointIDs.isEmpty)
            #expect(live.sightedPointIDs == ["east", "northwest"])
        } else if index == 6 {
            #expect(liveOutcome == .bearing)
            #expect(live.sightedPointIDs == ["east", "northwest", "southwest"])
        }
    }

    let finalPos = live.filter.alignment.toMap(ARPlanar(x: 0, y: 0))
    #expect(hypot(finalPos.e, finalPos.n) < 1.0)
    #expect(abs(wrappedAngle(live.filter.alignment.theta - trueTheta)) < 0.02)
}

@Test func badBearingGeometryStaysUninitializedUntilWideBearingArrives() {
    let (_, site) = makeBearingSite()
    let trueTheta = -0.5
    var session = FieldAlignmentSession(site: site)
    session.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    session.apply(.sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 8)))
    session.apply(.sensor(.heading(t: 1, trueDeg: 90, accDeg: 28)))

    #expect(session.apply(.bearing(t: 1.1, pointId: "east", azimuthAR: azimuthAR(east: 60, north: 0, theta: trueTheta))) == .bearing)
    #expect(session.apply(.bearing(t: 1.2, pointId: "narrow", azimuthAR: azimuthAR(east: 60, north: 8, theta: trueTheta))) == .bearing)
    #expect(!session.filter.isInitialized)
    #expect(session.bearingInitialization?.status == .poorGeometry)
    #expect(session.pendingBearingPointIDs == ["east", "narrow"])

    // Adding a well-separated third point widens the angular span and initializes cleanly.
    #expect(session.apply(.bearing(t: 1.3, pointId: "northwest", azimuthAR: azimuthAR(east: -30, north: 60, theta: trueTheta))) == .bearing)
    #expect(session.filter.isInitialized)
    #expect(session.bearingInitialization?.status == .initialized)
    #expect(session.pendingBearingPointIDs.isEmpty)
    #expect(abs(wrappedAngle(session.filter.alignment.theta - trueTheta)) < 0.03)
}

@Test func outlierBearingDuringInitializationIsRejectedAndCanBeResighted() {
    let (_, site) = makeBearingSite()
    let trueTheta = 0.4
    var session = FieldAlignmentSession(site: site)
    session.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    session.apply(.sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)))

    // Sight one good point and one gross outlier -> stays uninitialized (inconsistent).
    #expect(session.apply(.bearing(t: 1.1, pointId: "east", azimuthAR: azimuthAR(east: 60, north: 0, theta: trueTheta))) == .bearing)
    #expect(session.apply(.bearing(t: 1.2, pointId: "northeast", azimuthAR: azimuthAR(east: 50, north: 50, theta: trueTheta, errorDeg: 65))) == .bearing)
    #expect(!session.filter.isInitialized)
    #expect(session.bearingInitialization?.status == .inconsistent)

    // Sighting a second good point resolves the outlier and initializes from the clean pair.
    #expect(session.apply(.bearing(t: 1.3, pointId: "north", azimuthAR: azimuthAR(east: 0, north: 60, theta: trueTheta))) == .bearing)
    #expect(session.filter.isInitialized)
    #expect(session.bearingInitialization?.outlierIDs == ["northeast"])
    #expect(session.sightedPointIDs == ["east", "north"])
    #expect(!session.sightedPointIDs.contains("northeast"))

    // The previously rejected outlier point can now be sighted accurately.
    #expect(session.apply(.bearing(t: 1.4, pointId: "northeast", azimuthAR: azimuthAR(east: 50, north: 50, theta: trueTheta))) == .bearing)
    #expect(session.sightedPointIDs.contains("northeast"))
    #expect(abs(wrappedAngle(session.filter.alignment.theta - trueTheta)) < 0.03)
}

@Test func bearingsInitializeWithoutGPSAfterThreePointsOrWhenGPSArrives() {
    let (_, site) = makeBearingSite()
    let trueTheta = -1.2

    // Pure 3-bearing resection without any GPS fix.
    var noGPS = FieldAlignmentSession(site: site)
    noGPS.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    #expect(noGPS.apply(.bearing(t: 1.1, pointId: "east", azimuthAR: azimuthAR(east: 60, north: 0, theta: trueTheta))) == .bearing)
    #expect(noGPS.apply(.bearing(t: 1.2, pointId: "northwest", azimuthAR: azimuthAR(east: -30, north: 60, theta: trueTheta))) == .bearing)
    #expect(!noGPS.filter.isInitialized)
    #expect(noGPS.bearingInitialization?.status == .insufficientBearings)
    #expect(noGPS.bearingInitialization?.minimumRequired == 3)
    #expect(noGPS.apply(.bearing(t: 1.3, pointId: "southwest", azimuthAR: azimuthAR(east: -40, north: -50, theta: trueTheta))) == .bearing)
    #expect(noGPS.filter.isInitialized)
    #expect(abs(wrappedAngle(noGPS.filter.alignment.theta - trueTheta)) < 0.01)

    // Two bearings buffered before GPS arrives trigger initialization as soon as GPS arrives.
    var lateGPS = FieldAlignmentSession(site: site)
    lateGPS.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    #expect(lateGPS.apply(.bearing(t: 1.1, pointId: "east", azimuthAR: azimuthAR(east: 60, north: 0, theta: trueTheta))) == .bearing)
    #expect(lateGPS.apply(.bearing(t: 1.2, pointId: "north", azimuthAR: azimuthAR(east: 0, north: 60, theta: trueTheta))) == .bearing)
    #expect(!lateGPS.filter.isInitialized)
    #expect(lateGPS.apply(.sensor(.gps(t: 1.3, lat: 49, lon: 15, hAcc: 6))) == .gps)
    #expect(lateGPS.filter.isInitialized)
    #expect(lateGPS.pendingBearingPointIDs.isEmpty)
    #expect(lateGPS.sightedPointIDs == ["east", "north"])

    // Reset clears pending bearings and initialization diagnostics.
    var resettable = FieldAlignmentSession(site: site)
    resettable.apply(.sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")))
    #expect(resettable.apply(.bearing(t: 1.1, pointId: "east", azimuthAR: 0)) == .bearing)
    #expect(resettable.pendingBearingPointIDs == ["east"])
    #expect(resettable.apply(.reset(t: 2, clearCalibration: true)) == .reset)
    #expect(resettable.pendingBearingPointIDs.isEmpty)
    #expect(resettable.bearingInitialization == nil)
}
