import Foundation
import HotspotCore
import HotspotSupport

public struct ReplayOptions: Sendable {
    /// Points whose ground taps and bearings are withheld from the filter. Ground taps measure independent error.
    public var checkPointIDs: Set<String>
    /// Minimum time between two time-series rows produced by AR poses; other events always produce a row.
    public var sampleInterval: Double

    public init(checkPointIDs: Set<String> = [], sampleInterval: Double = 0) {
        self.checkPointIDs = checkPointIDs
        self.sampleInterval = sampleInterval.isFinite ? max(0, sampleInterval) : 0
    }
}

/// Filter and display state after one applied record. Map coordinates are metres east and north of the
/// site frame origin (the relocated origin when the site was placed elsewhere).
public struct ReplaySample: Codable, Equatable, Sendable {
    public var t: Double
    /// Number of AR session resets so far; AR coordinates are only comparable within one segment.
    public var segment: Int
    public var event: String
    public var tracking: String?
    public var initialized: Bool
    public var thetaDeg: Double?
    public var east: Double?
    public var north: Double?
    public var sigmaPos: Double?
    public var sigmaThetaDeg: Double?
    /// Alignment the overlay showed after `RenderSmoother`, as in the app.
    public var shownThetaDeg: Double?
    public var shownEast: Double?
    public var shownNorth: Double?
    /// Distance between the user's position under the filter and under the smoothed overlay.
    public var smootherLag: Double?
    /// Set when the overlay snapped to the filter on this row instead of easing (`RenderSmoother.Snap`).
    public var snap: String?
    /// Position change in metres the snap skipped; a jump snap is reported here instead of as lag.
    public var snapDistance: Double?
}

/// Accuracy metrics for one control tap. All distances are in metres.
public struct ControlPointResult: Codable, Equatable, Sendable {
    public enum Role: String, Codable, Sendable {
        /// The tap was applied to the filter, as in the app.
        case calibration
        /// The tap was withheld from the filter (`CHECK-` prefix or `ReplayOptions.checkPointIDs`).
        case check
    }

    public var pointId: String
    public var segment: Int
    public var t: Double
    public var role: Role
    /// Error of the alignment just before this tap: how far from the surveyed coordinates the tapped spot was
    /// mapped. For a check point this is the independent error; for a calibration tap it is the correction.
    public var errorBefore: Double?
    /// One-sigma position uncertainty the filter claimed at the point just before this tap.
    public var sigmaBefore: Double?
    /// Residual reported by the fit right after a calibration tap (not an independent accuracy).
    public var fitResidual: Double?
    /// Distance between the tapped spot and the marker drawn by the final filter alignment of the segment.
    public var markerError: Double?
    /// The same for the smoothed overlay alignment at the end of the segment.
    public var shownError: Double?
    /// Error at this point of a rigid fit of the other calibration points in the segment (leave-one-out),
    /// available with at least two other points.
    public var leaveOneOut: Double?
}

public struct ReplaySummary: Codable, Equatable, Sendable {
    public var contextVersion: Int
    public var records: Int
    public var ignoredRecords: Int
    public var skippedLines: Int
    public var segments: Int
    public var duration: Double?
    public var initialized: Bool
    public var thetaDeg: Double?
    public var sigmaPos: Double?
    public var sigmaThetaDeg: Double?
    public var maxSmootherLag: Double?
    /// Number of overlay snaps, by `RenderSmoother.Snap` reason ("initial", "jump").
    public var smootherSnaps: [String: Int]
    /// Largest position change skipped by a jump snap, for example a site origin far from the GPS position.
    public var maxSnapDistance: Double?
    /// Root mean square of the independent errors: check points before the tap and leave-one-out errors.
    public var independentRMS: Double?
    public var independentCount: Int
}

public struct ReplayReport: Codable, Sendable {
    public var summary: ReplaySummary
    public var controlPoints: [ControlPointResult]
    public var samples: [ReplaySample]
}

/// Replays a recording through `FieldAlignmentSession` and `RenderSmoother`, the code the app runs live.
public enum CalibrationReplay {
    public static func run(_ recording: ReplayRecording, options: ReplayOptions = ReplayOptions()) -> ReplayReport {
        var replay = Replayer(site: recording.site, options: options)
        for record in recording.records { replay.apply(record) }
        return replay.finish(recording: recording)
    }
}

private struct SegmentTap {
    let row: Int
    let id: String
    let tap: ARPlanar
    let map: EN
    let sigma: Double
    let role: ControlPointResult.Role
}

private struct Replayer {
    let site: SitePackage
    let options: ReplayOptions
    var session: FieldAlignmentSession
    var smoother = RenderSmoother(timeConstant: 0.35, maximumAngularSpeedDegrees: 30)
    var lastShown: Alignment?
    var lastPoseTime = -Double.infinity
    var lastPoseSample = -Double.infinity
    var segment = 0
    var ignored = 0
    var maxLag: Double?
    var snaps: [String: Int] = [:]
    var maxSnap: Double?
    var pendingSnap: (reason: String, distance: Double)?
    var firstTime: Double?
    var lastTime: Double?
    var samples: [ReplaySample] = []
    var points: [ControlPointResult] = []
    var segmentTaps: [SegmentTap] = []

    init(site: SitePackage, options: ReplayOptions) {
        self.site = site
        var resolved = options
        resolved.checkPointIDs.formUnion(site.controlPoints.filter(\.isCheckPoint).map(\.id))
        self.options = resolved
        session = FieldAlignmentSession(site: site)
    }

    func groundPoint(_ id: String) -> (map: EN, sigma: Double)? {
        guard let point = site.controlPoints.first(where: { $0.id == id && $0.kind == .ground }) else { return nil }
        return (session.frame.local(site.relocation?.apply(point.utm) ?? point.utm), max(0.1, point.sigma))
    }

    mutating func apply(_ record: FieldRecord) {
        guard let time = record.timestamp else { return }
        if time.isFinite {
            firstTime = min(firstTime ?? time, time)
            lastTime = max(lastTime ?? time, time)
        }
        // A check point must remain independent even when it was sighted before its ground check tap.
        if case let .bearing(_, id, _, _, _) = record, options.checkPointIDs.contains(id) {
            ignored += 1
            return
        }
        if case let .removeBearing(_, id) = record, options.checkPointIDs.contains(id) {
            ignored += 1
            return
        }
        if case let .sensor(.controlTap(_, id, x, _, z, range, captureSigma)) = record {
            let tap = ARPlanar(arX: x, arZ: z)
            if options.checkPointIDs.contains(id) {
                applyCheck(id: id, tap: tap, time: time)
                return
            }
            let wasCalibrated = session.filter.isControlPointCalibrated
            let before = errorAt(id: id, tap: tap)
            let outcome = session.apply(record)
            guard case let .controlPoint(_, residual) = outcome, let point = groundPoint(id) else {
                ignored += 1
                return
            }
            // Match the live first-fit snap and subsequent shared marker/layer smoothing. A tap without an
            // accepted fit keeps the smoother, as in the app.
            if !wasCalibrated, session.filter.isControlPointCalibrated {
                smoother = RenderSmoother(timeConstant: 0.35, maximumAngularSpeedDegrees: 30)
                lastShown = nil
            }
            let sigma = GroundSampling.sigma(pointSigma: point.sigma, range: range ?? 0, captureSigma: captureSigma)
            segmentTaps.append(SegmentTap(row: points.count, id: id, tap: tap, map: point.map, sigma: sigma, role: .calibration))
            points.append(ControlPointResult(pointId: id, segment: segment, t: time, role: .calibration,
                                             errorBefore: before.error, sigmaBefore: before.sigma,
                                             fitResidual: finite(residual)))
            sample(time: time, event: "controlPoint")
            return
        }
        var preReset: GeoAlignFilter?
        if case .reset = record { preReset = session.filter }
        let outcome = session.apply(record)
        switch outcome {
        case .ignored:
            ignored += 1
        case .pose:
            guard let pose = session.pose else { return }
            let dt = time - lastPoseTime
            lastPoseTime = time
            // As in the app, the overlay is only smoothed once the filter has a real alignment; before that
            // the target is a placeholder and easing from it would show the site origin offset as lag.
            smoother.setResponse(session.renderResponse)
            lastShown = smoother.stepIfInitialized(target: session.filter.alignment, userAR: pose.planar, dt: dt,
                                                   isInitialized: session.filter.isInitialized)?.shown
            var snapped = false
            if let snap = smoother.lastSnap {
                snapped = true
                snaps[snap.rawValue, default: 0] += 1
                if snap == .jump { maxSnap = max(maxSnap ?? 0, smoother.lastSnapDistance) }
                pendingSnap = (snap.rawValue, smoother.lastSnapDistance)
            }
            if snapped || time - lastPoseSample >= options.sampleInterval {
                lastPoseSample = time
                sample(time: time, event: "pose")
            }
        case .reset:
            if let preReset { closeSegment(filter: preReset) }
            segment += 1
            smoother = RenderSmoother(timeConstant: 0.35, maximumAngularSpeedDegrees: 30)
            lastShown = nil
            lastPoseTime = -.infinity
            lastPoseSample = -.infinity
            sample(time: time, event: "reset")
        case .gps: sample(time: time, event: "gps")
        case .heading: sample(time: time, event: "heading")
        case .bearing: sample(time: time, event: "bearing")
        case .bearingRemoved: sample(time: time, event: "bearingRemoved")
        case .yaw: sample(time: time, event: "yaw")
        case .controlPoint: sample(time: time, event: "controlPoint")
        case .checkPoint: sample(time: time, event: "checkPoint")
        }
    }

    mutating func applyCheck(id: String, tap: ARPlanar, time: Double) {
        guard session.canVerifyCheckPoint, let point = groundPoint(id), let pose = session.pose, pose.tracking == "normal",
              abs(time - pose.timestamp) < 1, tap.x.isFinite, tap.y.isFinite else {
            ignored += 1
            return
        }
        let before = errorAt(id: id, tap: tap)
        segmentTaps.append(SegmentTap(row: points.count, id: id, tap: tap, map: point.map, sigma: point.sigma, role: .check))
        points.append(ControlPointResult(pointId: id, segment: segment, t: time, role: .check,
                                         errorBefore: before.error, sigmaBefore: before.sigma))
        sample(time: time, event: "checkPoint")
    }

    func errorAt(id: String, tap: ARPlanar) -> (error: Double?, sigma: Double?) {
        guard session.filter.isInitialized, let point = groundPoint(id) else { return (nil, nil) }
        return (finite(distance(session.filter.alignment.toMap(tap), point.map)),
                finite(session.filter.positionSigma(atMap: point.map)))
    }

    mutating func sample(time: Double, event: String) {
        let filter = session.filter
        var row = ReplaySample(t: time, segment: segment, event: event, tracking: session.pose?.tracking,
                               initialized: filter.isInitialized, sigmaPos: finite(filter.sigmaPos),
                               sigmaThetaDeg: finite(filter.sigmaTheta * 180 / .pi))
        if filter.isInitialized {
            row.thetaDeg = finite(filter.alignment.theta * 180 / .pi)
            if let pose = session.pose {
                let position = filter.alignment.toMap(pose.planar)
                row.east = finite(position.e)
                row.north = finite(position.n)
                if let lastShown {
                    let shown = lastShown.toMap(pose.planar)
                    row.shownThetaDeg = finite(lastShown.theta * 180 / .pi)
                    row.shownEast = finite(shown.e)
                    row.shownNorth = finite(shown.n)
                    row.smootherLag = finite(distance(shown, position))
                    if let lag = row.smootherLag { maxLag = max(maxLag ?? lag, lag) }
                }
            }
        }
        if let pendingSnap {
            row.snap = pendingSnap.reason
            row.snapDistance = finite(pendingSnap.distance)
            self.pendingSnap = nil
        }
        samples.append(row)
    }

    /// Fills the end-of-segment metrics of every tap in the segment that `filter` ends.
    mutating func closeSegment(filter: GeoAlignFilter) {
        defer { segmentTaps.removeAll() }
        guard filter.isInitialized else { return }
        let final = filter.alignment
        // The app overlay jumps to the filter on the first pose after a control point.
        let shown = lastShown ?? final
        var latest: [String: SegmentTap] = [:]
        for tap in segmentTaps where tap.role == .calibration { latest[tap.id] = tap }
        for tap in segmentTaps {
            points[tap.row].markerError = finite(distance(final.toMap(tap.tap), tap.map))
            points[tap.row].shownError = finite(distance(shown.toMap(tap.tap), tap.map))
            guard tap.role == .calibration else { continue }
            let others = latest.values.filter { $0.id != tap.id }.sorted { $0.row < $1.row }
            guard others.count >= 2, let fit = try? RigidFit.solve(pairs: others.map { ($0.tap, $0.map, $0.sigma) }) else { continue }
            points[tap.row].leaveOneOut = finite(distance(fit.alignment.toMap(tap.tap), tap.map))
        }
    }

    mutating func finish(recording: ReplayRecording) -> ReplayReport {
        closeSegment(filter: session.filter)
        let independent = points.compactMap { $0.role == .check ? $0.errorBefore : $0.leaveOneOut }
        let filter = session.filter
        let summary = ReplaySummary(
            contextVersion: recording.contextVersion, records: recording.records.count, ignoredRecords: ignored,
            skippedLines: recording.skippedLines, segments: segment,
            duration: firstTime.flatMap { first in lastTime.map { $0 - first } },
            initialized: filter.isInitialized,
            thetaDeg: filter.isInitialized ? finite(filter.alignment.theta * 180 / .pi) : nil,
            sigmaPos: finite(filter.sigmaPos), sigmaThetaDeg: finite(filter.sigmaTheta * 180 / .pi),
            maxSmootherLag: maxLag, smootherSnaps: snaps, maxSnapDistance: maxSnap,
            independentRMS: independent.isEmpty ? nil
                : finite(sqrt(independent.reduce(0) { $0 + $1 * $1 } / Double(independent.count))),
            independentCount: independent.count)
        return ReplayReport(summary: summary, controlPoints: points, samples: samples)
    }
}

private func distance(_ a: EN, _ b: EN) -> Double { hypot(a.e - b.e, a.n - b.n) }

private func finite(_ value: Double) -> Double? { value.isFinite ? value : nil }
