import Foundation
import HotspotCore

public struct FieldPose: Sendable {
    public let timestamp: Double
    public let position: SIMD3<Double>
    public let headingYaw: Double?
    public let tracking: String
    public var planar: ARPlanar { ARPlanar(arX: position.x, arZ: position.z) }
}

public struct ControlPointResidual: Equatable, Sendable {
    public let metres: Double
    public let excluded: Bool
    public let suspicious: Bool
}

public struct FieldAlignmentSession: Sendable {
    public enum Outcome: Equatable, Sendable {
        case ignored, pose, gps, heading, reset, yaw
        case controlPoint(id: String, residual: Double)
    }

    public let frame: SiteFrame
    public private(set) var filter: GeoAlignFilter
    public private(set) var pose: FieldPose?
    public private(set) var compassAccuracyDegrees: Double?
    private var observations: [String: ARPlanar] = [:]
    public private(set) var excludedPointIDs: Set<String> = []
    public var sampledPointCount: Int { observations.count - excludedPointIDs.count }
    public var controlPointResiduals: [String: ControlPointResidual] {
        var results: [String: ControlPointResidual] = [:]
        for point in site.controlPoints {
            guard let tap = observations[point.id] else { continue }
            let fitted = filter.alignment.toMap(tap)
            let map = frame.local(site.relocation?.apply(point.utm) ?? point.utm)
            let residual = hypot(fitted.e - map.e, fitted.n - map.n)
            let excluded = excludedPointIDs.contains(point.id)
            results[point.id] = ControlPointResidual(metres: residual, excluded: excluded,
                suspicious: !excluded && sampledPointCount >= 3 && residual > 3 * point.sigma)
        }
        return results
    }
    private let site: SitePackage
    private var minimumTimestamp = 0.0
    private var lastPoseTimestamp = -Double.infinity
    private var lastGPSTimestamp = -Double.infinity
    private var lastHeadingTimestamp = -Double.infinity

    public init(site: SitePackage) {
        self.site = site
        frame = SiteFrame(origin: site.relocation?.apply(site.origin) ?? site.origin)
        let geographic = Projection.latLon(frame.origin)
        filter = GeoAlignFilter(config: FilterConfig(gridConvergenceDeg:
            Projection.gridConvergenceDeg(lat: geographic.lat, lon: geographic.lon)))
    }

    /// Rebuilds calibration from retained observations only. Two nondegenerate points must remain.
    /// Failure leaves both the filter and the exclusion set unchanged.
    public mutating func excludeControlPoint(_ id: String) throws {
        guard observations[id] != nil, !excludedPointIDs.contains(id),
              let pose, pose.tracking == "normal" else { throw CoreError.invalidValue }
        let excluded = excludedPointIDs.union([id])
        let pairs = site.controlPoints.compactMap { point -> (ar: ARPlanar, map: EN, sigma: Double)? in
            guard !excluded.contains(point.id), let tap = observations[point.id] else { return nil }
            return (tap, frame.local(site.relocation?.apply(point.utm) ?? point.utm), max(0.1, point.sigma))
        }
        _ = try RigidFit.solve(pairs: pairs)
        // A fresh filter prevents any influence from the excluded observation through EKF state or covariance.
        var replacement = FieldAlignmentSession(site: site).filter
        replacement.predict(userAR: pose.planar, timestamp: pose.timestamp)
        for pair in pairs {
            replacement.updateControlPoint(pointAR: pair.ar, userAR: pose.planar, map: pair.map, sigma: pair.sigma)
        }
        guard replacement.isInitialized else { throw CoreError.degenerateGeometry }
        filter = replacement
        excludedPointIDs = excluded
    }

    public mutating func invalidatePose() { pose = nil }

    @discardableResult
    public mutating func apply(_ record: FieldRecord) -> Outcome {
        guard let time = record.timestamp, time.isFinite, time >= minimumTimestamp else { return .ignored }
        switch record {
        case .context: return .ignored
        case .reset:
            guard time >= lastPoseTimestamp else { return .ignored }
            minimumTimestamp = time
            lastPoseTimestamp = -.infinity
            lastGPSTimestamp = -.infinity
            lastHeadingTimestamp = -.infinity
            filter.onSessionReset(userAR: ARPlanar(x: 0, y: 0), timestamp: time)
            pose = nil
            compassAccuracyDegrees = nil
            observations = [:]
            excludedPointIDs = []
            return .reset
        case let .yaw(_, theta, sigma):
            guard let pose, pose.tracking == "normal", abs(time - pose.timestamp) < 1,
                  filter.isInitialized, theta.isFinite, sigma.isFinite, sigma > 0,
                  (sigma * sigma).isFinite else { return .ignored }
            filter.updateYaw(theta: theta, sigma: sigma)
            return .yaw
        case let .sensor(event):
            switch event {
            case let .arPose(time, east, height, south, yaw, state):
                guard time > lastPoseTimestamp,
                      [east, height, south].allSatisfy({ $0.isFinite && abs($0) <= Double(Float.greatestFiniteMagnitude) }),
                      yaw?.isFinite ?? true, ["normal", "limited", "unavailable"].contains(state) else { return .ignored }
                lastPoseTimestamp = time
                let current = FieldPose(timestamp: time, position: SIMD3(east, height, south), headingYaw: yaw, tracking: state)
                pose = current
                if state == "normal" { filter.predict(userAR: current.planar, timestamp: time) }
                return .pose
            case let .gps(time, latitude, longitude, accuracy):
                guard time > lastGPSTimestamp, (-90...90).contains(latitude), (-180...180).contains(longitude),
                      accuracy.isFinite, accuracy > 0 else { return .ignored }
                lastGPSTimestamp = time
                guard let pose, pose.tracking == "normal", abs(time - pose.timestamp) < 1 else { return .ignored }
                return filter.updateGPS(frame.local(lat: latitude, lon: longitude), horizontalAccuracy: accuracy,
                                        timestamp: time) ? .gps : .ignored
            case let .heading(time, heading, accuracy):
                guard time > lastHeadingTimestamp, (0...360).contains(heading),
                      accuracy.isFinite, accuracy >= 0 else { return .ignored }
                lastHeadingTimestamp = time
                compassAccuracyDegrees = accuracy
                guard let pose, pose.tracking == "normal", let yaw = pose.headingYaw,
                      abs(time - pose.timestamp) < 0.5 else { return .ignored }
                return filter.updateCompass(trueHeadingDeg: heading, accuracyDeg: accuracy, deviceYawAR: yaw) ? .heading : .ignored
            case let .controlTap(_, identifier, east, height, south):
                guard let point = site.controlPoints.first(where: { $0.id == identifier && $0.kind == .ground }),
                      let pose, pose.tracking == "normal", abs(time - pose.timestamp) < 1,
                      [east, height, south].allSatisfy(\.isFinite) else { return .ignored }
                let map = frame.local(site.relocation?.apply(point.utm) ?? point.utm)
                let tap = ARPlanar(arX: east, arZ: south)
                filter.updateControlPoint(pointAR: tap, userAR: pose.planar, map: map, sigma: max(0.1, point.sigma))
                observations[identifier] = tap
                excludedPointIDs.remove(identifier)
                let fitted = filter.alignment.toMap(tap)
                return .controlPoint(id: identifier, residual: hypot(fitted.e - map.e, fitted.n - map.n))
            }
        }
    }
}
