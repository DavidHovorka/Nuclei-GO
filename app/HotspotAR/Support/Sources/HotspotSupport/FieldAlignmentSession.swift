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
    public let needsRedo: Bool
}

/// A new tap of an already sampled point that replaced its previous sample instead of adding another one.
public struct ControlPointReplacement: Equatable, Sendable {
    public let pointID: String
    /// Horizontal AR distance between the replaced tap and the new one: the drift corrected locally.
    public let shiftMetres: Double
    /// Tracked distance walked between capturing the replaced sample and the new one.
    public let walkedSinceReplacedMetres: Double
}

/// Names the cause of an alignment change for the `alignment_update` diagnostics event.
public enum AlignmentChangeTrigger {
    /// The first GPS fix or compass heading of a filter moves the alignment away from the zero frame (often by
    /// kilometres). It gets its own trigger so that it does not dominate statistics of real corrections.
    public static func name(for outcome: FieldAlignmentSession.Outcome, hadPosition: Bool, hadHeading: Bool) -> String? {
        switch outcome {
        case .gps: return hadPosition ? "gps" : "gps_initialization"
        case .heading: return hadHeading ? "heading" : "heading_initialization"
        case .controlPoint: return "control_point"
        case .ignored, .pose, .reset, .yaw, .bearing, .bearingRemoved, .checkPoint: return nil
        }
    }
}

public struct FieldAlignmentSession: Sendable {
    public enum Outcome: Equatable, Sendable {
        case ignored, pose, gps, heading, reset, yaw, bearing
        case controlPoint(id: String, residual: Double)
        /// A stored bearing was withdrawn and the filter rebuilt without it.
        case bearingRemoved(id: String)
        case checkPoint(CheckPointVerification)
    }

    public struct CaptureResult: Equatable, Sendable {
        public let outcome: String
        public let reason: String
    }

    /// The live capture logger must distinguish a retained tap from one applied to the alignment.
    public func captureResult(for outcome: Outcome) -> CaptureResult {
        if case .checkPoint = outcome { return CaptureResult(outcome: "accepted", reason: "verification_only") }
        guard case .controlPoint = outcome else {
            return CaptureResult(outcome: "rejected", reason: "alignment_rejected")
        }
        guard !calibrationRejected else {
            return CaptureResult(outcome: "rejected", reason: "calibration_" + (calibrationCheck?.decision.rawValue ?? "rejected"))
        }
        return CaptureResult(outcome: "accepted", reason: "")
    }

    /// Identity of this AR world. Live asynchronous captures must return the identity they started in.
    public private(set) var worldID = UUID()
    public let frame: SiteFrame
    public private(set) var filter: GeoAlignFilter
    public private(set) var pose: FieldPose?
    public private(set) var compassAccuracyDegrees: Double?
    /// One sight per point in the current filter prevents repeated taps from inventing independent map accuracy.
    /// Ground refits discard bearing corrections and clear this set, so those points can be sighted again.
    public var sightedPointIDs: Set<String> { Set(sightedPointPrecisions.keys) }
    public private(set) var sightedPointPrecisions: [String: BearingSighting.Precision] = [:]
    public private(set) var driftGuidance = DriftGuidance()
    private var observations: [String: ARPlanar] = [:]
    /// Measurement sigma of each observation: the point sigma inflated by the raycast range (`GroundSampling`).
    private var observationSigmas: [String: Double] = [:]
    /// Odometer reading (`walkedDistance`) when each observation was captured, for `ControlSampleAging`.
    private var observationWalked: [String: Double] = [:]
    /// Samples whose AR frame crossed a tracking gap before the first accepted ground fit.
    private var degradedObservationIDs: Set<String> = []
    private var degradedDistanceFloors: [String: Double] = [:]
    public var degradedSampleCount: Int { degradedObservationIDs.subtracting(excludedPointIDs).count }
    public var maximumDegradedAgingDistance: Double { degradedDistanceFloors.values.max() ?? 0 }
    public var initialDriftPointID: String? {
        degradedObservationIDs.subtracting(excludedPointIDs).sorted().first
    }
    /// Nearest retained ground observation in this AR world. Independent check points are never retained.
    public var nearestCapturedPointID: String? {
        guard let pose else { return nil }
        let candidates: [String] = observations.keys.filter { !excludedPointIDs.contains($0) }.sorted()
        return candidates.min { first, second in
            guard let a = observations[first], let b = observations[second] else { return first < second }
            let da: Double = hypot(a.x - pose.planar.x, a.y - pose.planar.y)
            let db: Double = hypot(b.x - pose.planar.x, b.y - pose.planar.y)
            return da == db ? first < second : da < db
        }
    }
    /// Odometer readings of the samples in the fit the filter currently uses. A rejected or unapplied tap updates
    /// `observationWalked` but not this, so the diagnostics report the samples that actually shape the alignment.
    private var appliedWalked: [String: Double] = [:]
    /// Tracked AR distance walked in this AR world, summed between consecutive normal poses.
    public private(set) var walkedDistance = 0.0
    private var lastWalkedPosition: ARPlanar?
    private var lastWalkedTime: Double?
    private static let maximumWalkInterval = 1.0
    private static let maximumWalkSpeed = 5.0
    private var lastAcceptedCalibrationWalked: Double?
    /// Bounded history in the current AR world. Independent checks never become retained samples.
    public private(set) var checkPointVerifications: [CheckPointVerification] = []
    public var canVerifyCheckPoint: Bool {
        filter.isControlPointCalibrated && !isAlignmentFrozen && !calibrationRejected
    }
    /// Set by the latest control tap when it replaced an earlier sample of the same point, otherwise nil.
    public private(set) var lastReplacement: ControlPointReplacement?
    /// Largest tracked distance walked since any sample of the filter's current control fit was captured; nil
    /// without a control fit. A rejected new tap of a point leaves its older, still used sample in this figure.
    public var oldestSampleWalkedMetres: Double? {
        var oldest: Double?
        for (_, walkedAt) in appliedWalked {
            let age: Double = max(0, walkedDistance - walkedAt)
            oldest = max(oldest ?? 0, age)
        }
        return oldest
    }
    public private(set) var excludedPointIDs: Set<String> = []
    /// Retained observations that failed a check, kept for undo or resampling but never shown as good points.
    public private(set) var rejectedPointIDs: Set<String> = []
    public var acceptedPointIDs: Set<String> {
        Set(observations.keys).subtracting(excludedPointIDs).subtracting(rejectedPointIDs)
    }
    /// Latest consistency check of the retained taps. When it is not usable the filter keeps the last
    /// consistent calibration (or none) until the user undoes a sample or resets.
    public private(set) var calibrationCheck: CalibrationCheck?
    public var calibrationRejected: Bool { !(calibrationCheck?.isUsable ?? true) }
    /// How fast the overlay follows the filter: deliberate control fits settle quickly, while GPS and compass
    /// corrections without a control fit glide over several seconds instead of stepping.
    public var renderResponse: RenderSmoother.Response {
        filter.isControlPointCalibrated ? .calibrated : .approximate
    }
    /// Set when undoing or excluding a sample left no accepted set of at least two samples while a control fit
    /// was displayed. The last locked fit then stays in place (GPS and the compass remain locked out) instead of
    /// falling back to a fresh filter, until a new accepted fit or a reset. The app asks the user to recalibrate.
    public private(set) var isAlignmentFrozen = false
    /// Bearing sightings buffered before the filter has a heading, used to initialize without a compass.
    private var pendingBearings: [BearingObservation] = []
    public var pendingBearingPointIDs: Set<String> { Set(pendingBearings.map(\.id)) }
    /// Every bearing in the current filter, applied or still buffered for initialization, in capture order. With
    /// `preBearingFilter` it lets one bearing be withdrawn: the filter is rebuilt from the state before the first
    /// bearing and the remaining bearings are applied again in order.
    private var bearingLog: [BearingObservation] = []
    /// Filter state just before the first bearing of `bearingLog`.
    private var preBearingFilter: GeoAlignFilter?
    /// Filter station when each bearing was applied, distinct from the frozen camera station after walking.
    private var bearingReplayStations: [String: ARPlanar] = [:]
    /// AR pose time when each bearing was applied.
    private var bearingTimes: [String: Double] = [:]
    /// Filter odometer (`predictedDistance`) at each logged bearing, so the rebuilt filter keeps the uncertainty of
    /// the path walked between bearings and since the last one, even after walking back to the same spot.
    private var bearingOdometers: [String: Double] = [:]
    /// Bearings the last withdrawal could not apply again (rejected by the filter gate), otherwise empty.
    public private(set) var lastWithdrawalDroppedIDs: Set<String> = []
    /// Points with a stored bearing (applied or buffered).
    public var bearingPointIDs: Set<String> { Set(bearingLog.map(\.id)) }
    /// Set by the latest control tap when it replaced a stored bearing of the same point, otherwise nil.
    public private(set) var lastReplacedBearingID: String?
    /// Latest bearing initialization attempt while waiting for heading/position, or the solution that succeeded.
    public private(set) var bearingInitialization: BearingInitializationResult?
    public var sampledPointCount: Int { observations.count - excludedPointIDs.count }
    /// Every stored ground observation, including excluded and rejected ones kept for undo. Used for memory logs.
    public var retainedObservationCount: Int { observations.count }
    public var controlPointResiduals: [String: ControlPointResidual] {
        var results: [String: ControlPointResidual] = [:]
        for point in site.controlPoints {
            guard let tap = observations[point.id] else { continue }
            let fitted = filter.alignment.toMap(tap)
            let map = frame.local(site.relocation?.apply(point.utm) ?? point.utm)
            // A rejected fit must still refresh every retained tap's diagnostics without moving the filter.
            // Excluded taps and unsolvable fits fall back to the alignment currently in use.
            let candidateResidual = calibrationRejected ? calibrationCheck?.residuals[point.id] : nil
            let residual = samplesUnfitted ? 0 : candidateResidual ?? hypot(fitted.e - map.e, fitted.n - map.n)
            let excluded = excludedPointIDs.contains(point.id)
            let sigma = agedSigma(point)
            let needsRedo = !excluded && rejectedPointIDs.contains(point.id)
            results[point.id] = ControlPointResidual(metres: residual, excluded: excluded,
                suspicious: needsRedo || (!excluded && sampledPointCount >= 3 && residual > 3 * sigma),
                needsRedo: needsRedo)
        }
        return results
    }
    /// No fit uses the retained samples yet (a single sample, or none): the distance of a sample from the GPS and
    /// compass alignment is not a fit residual, and a sample fits itself exactly.
    private var samplesUnfitted: Bool { !filter.isControlPointCalibrated && !calibrationRejected }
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
        let pairs = retainedPairs(excluding: excluded)
        let agedPairs: [(ar: ARPlanar, map: EN, sigma: Double)] = pairs.map { sample in
            (ar: sample.ar, map: sample.map, sigma: sample.agedSigma)
        }
        _ = try RigidFit.solve(pairs: agedPairs)
        let check = consistency(excluding: excluded)
        if check.decision == .accepted {
            let replacement = rebuiltFilter(pairs: pairs, pose: pose)
            guard replacement.isControlPointCalibrated else { throw CoreError.degenerateGeometry }
            filter = replacement
            markApplied(excluding: excluded)
            if lastAcceptedCalibrationWalked == nil { lastAcceptedCalibrationWalked = walkedDistance }
            forgetBearings()
            isAlignmentFrozen = false
        } else {
            freezeOrKeepAlignment()
        }
        excludedPointIDs = excluded
        calibrationCheck = check
        rejectedPointIDs.remove(id)
        if check.isUsable { rejectedPointIDs.removeAll() }
        dropPendingBearings()
        bearingInitialization = nil
    }

    /// Forgets one sampled (or excluded) point as if it had never been sampled, for an accidental or bad sample.
    /// When at least two remaining samples pass `CalibrationCheck`, the filter is refitted from them only.
    /// Otherwise a displayed control fit is kept and frozen (`isAlignmentFrozen`); without one the GPS and compass
    /// alignment continues unchanged. The filter never restarts from the zero frame here, which used to drop the
    /// overlay back to GPS and compass and move it by hundreds of metres (issue #72).
    /// Not recorded in sensor recordings, so the app offers it only while not recording.
    public mutating func removeControlPoint(_ id: String) throws {
        guard observations[id] != nil, let pose, pose.tracking == "normal" else { throw CoreError.invalidValue }
        var remaining = excludedPointIDs
        remaining.insert(id)
        let pairs = retainedPairs(excluding: remaining)
        let check = consistency(excluding: remaining)
        if check.decision == .accepted {
            let replacement = rebuiltFilter(pairs: pairs, pose: pose)
            guard replacement.isControlPointCalibrated else { throw CoreError.degenerateGeometry }
            filter = replacement
            markApplied(excluding: remaining)
            if lastAcceptedCalibrationWalked == nil { lastAcceptedCalibrationWalked = walkedDistance }
            forgetBearings()
            isAlignmentFrozen = false
        } else {
            freezeOrKeepAlignment()
        }
        calibrationCheck = check
        observations[id] = nil
        observationSigmas[id] = nil
        observationWalked[id] = nil
        degradedObservationIDs.remove(id)
        degradedDistanceFloors[id] = nil
        if lastReplacement?.pointID == id { lastReplacement = nil }
        excludedPointIDs.remove(id)
        rejectedPointIDs.remove(id)
        if check.isUsable { rejectedPointIDs.removeAll() }
        dropPendingBearings()
        bearingInitialization = nil
    }

    /// Ground fits discard bearing corrections, so their bookkeeping goes too.
    private mutating func forgetBearings() {
        sightedPointPrecisions = [:]
        pendingBearings = []
        bearingLog = []
        preBearingFilter = nil
        bearingReplayStations = [:]
        bearingTimes = [:]
        bearingOdometers = [:]
    }

    /// Buffered bearings were dropped without touching the filter; only applied ones stay in the log.
    private mutating func dropPendingBearings() {
        pendingBearings.removeAll()
        bearingLog.removeAll { sightedPointPrecisions[$0.id] == nil }
        if bearingLog.isEmpty { preBearingFilter = nil }
    }

    /// Withdraws the bearing of `id`: restores the filter from before the first logged bearing and applies the
    /// remaining bearings again in their original order, each at the AR position and time it was captured, then
    /// advances the filter to the current pose. Each replayed prediction carries the path length walked in between
    /// (from the filter odometer), so walking away and back still adds its uncertainty. GPS and compass updates
    /// since the first bearing are not replayed; the next fixes correct the filter again (a ground fit locks them
    /// out anyway). Ground samples are unaffected, because an accepted ground fit clears the bearing log. Bearings
    /// the gate rejects on replay are reported in `lastWithdrawalDroppedIDs`.
    private mutating func withdrawBearing(_ id: String, pose: FieldPose) {
        guard let base = preBearingFilter, bearingLog.contains(where: { $0.id == id }) else { return }
        let remaining: [BearingObservation] = bearingLog.filter { $0.id != id }
        let replayStations = bearingReplayStations
        let times: [String: Double] = bearingTimes
        let odometers: [String: Double] = bearingOdometers
        let walkedNow: Double = filter.predictedDistance
        var walkedBefore: Double = base.predictedDistance
        filter = base
        sightedPointPrecisions = [:]
        pendingBearings = []
        bearingLog = []
        preBearingFilter = nil
        bearingReplayStations = [:]
        bearingTimes = [:]
        bearingOdometers = [:]
        bearingInitialization = nil
        var dropped: Set<String> = []
        for observation in remaining {
            let time: Double = times[observation.id] ?? pose.timestamp
            let walkedAt: Double = odometers[observation.id] ?? walkedBefore
            let replayStation = replayStations[observation.id] ?? observation.userAR
            filter.predict(userAR: replayStation, timestamp: time, pathLength: max(0, walkedAt - walkedBefore))
            walkedBefore = max(walkedBefore, walkedAt)
            if !addBearing(observation, at: replayStation, time: time) { dropped.insert(observation.id) }
        }
        filter.predict(userAR: pose.planar, timestamp: pose.timestamp, pathLength: max(0, walkedNow - walkedBefore))
        lastWithdrawalDroppedIDs = dropped
    }

    /// Applies one bearing (or buffers it until the filter can be initialized) and logs it. False when rejected.
    private mutating func addBearing(_ observation: BearingObservation, at userAR: ARPlanar, time: Double) -> Bool {
        let before: GeoAlignFilter = filter
        if filter.isInitialized {
            let station: EN = filter.alignment.toMap(observation.userAR)
            let distance: Double = hypot(observation.target.e - station.e, observation.target.n - station.n)
            guard let sigma = BearingSighting.angularSigma(pointSigma: observation.pointSigma, distance: distance,
                                                       aimSigma: observation.aimSigmaRad),
                  filter.updateBearing(target: observation.target, azimuthAR: observation.azimuthAR, sigma: sigma, at: observation.userAR) else {
                return false
            }
            sightedPointPrecisions[observation.id] = BearingSighting.precision(angularSigma: sigma)
            if bearingLog.isEmpty { preBearingFilter = before }
            bearingLog.append(observation)
            bearingReplayStations[observation.id] = userAR
            bearingTimes[observation.id] = time
            bearingOdometers[observation.id] = before.predictedDistance
        } else {
            // Logged before the initialization attempt, which prunes bearings it does not use.
            if bearingLog.isEmpty { preBearingFilter = before }
            bearingLog.append(observation)
            bearingReplayStations[observation.id] = userAR
            bearingTimes[observation.id] = time
            bearingOdometers[observation.id] = before.predictedDistance
            pendingBearings.append(observation)
            attemptBearingInitialization(at: userAR)
        }
        return true
    }

    /// A displayed control fit stays locked and is marked frozen; an alignment from GPS and compass alone (which no
    /// unaccepted sample ever touched) simply continues.
    private mutating func freezeOrKeepAlignment() {
        if filter.isControlPointCalibrated { isAlignmentFrozen = true }
    }

    /// Records the samples of a fit that was just applied to the filter.
    private mutating func markApplied(excluding excluded: Set<String>) {
        appliedWalked = observationWalked.filter { !excluded.contains($0.key) }
        if !filter.isControlPointCalibrated { appliedWalked = [:] }
    }

    private func walkedSinceCapture(_ id: String) -> Double {
        max(0, walkedDistance - (observationWalked[id] ?? walkedDistance))
    }

    /// Measurement sigma of a retained observation, inflated by the distance walked since it was captured.
    private func agedSigma(_ point: ControlPoint) -> Double {
        guard let tap = observations[point.id] else { return max(0.1, point.sigma) }
        return calibrationSample(point, tap: tap).agedSigma
    }

    private func calibrationSample(_ point: ControlPoint, tap: ARPlanar) -> CalibrationSample {
        let degraded: Bool = degradedObservationIDs.contains(point.id)
        let walked: Double = walkedSinceCapture(point.id)
        // The displayed walking odometer deliberately skips gaps. For uncertainty only, separation from an old
        // mark is a lower bound on travel; subtract the normal capture standoff rather than counting it as drift.
        let user: ARPlanar = pose?.planar ?? tap
        let separation: Double = max(0, hypot(user.x - tap.x, user.y - tap.y) - GroundSampling.recommendedRange)
        let floor: Double = max(separation, degradedDistanceFloors[point.id] ?? 0)
        let agingDistance: Double = degraded ? max(walked, floor) : walked
        let rate: Double = degraded ? ControlSampleAging.degradedDriftPerMetre : ControlSampleAging.driftPerMetre
        let sigma: Double = observationSigmas[point.id] ?? max(0.1, point.sigma)
        let map: EN = frame.local(site.relocation?.apply(point.utm) ?? point.utm)
        return CalibrationSample(id: point.id, ar: tap, map: map, sigma: sigma,
                                 walkedSinceCapture: agingDistance, vioDriftPerMetre: rate)
    }

    /// Older samples carry their walked distance, so drift since their capture is not mistaken for an inconsistent tap.
    private func consistency(excluding excluded: Set<String>) -> CalibrationCheck {
        CalibrationCheck.evaluate(retainedPairs(excluding: excluded))
    }

    private func retainedPairs(excluding excluded: Set<String>) -> [CalibrationSample] {
        site.controlPoints.compactMap { point -> CalibrationSample? in
            guard !point.isCheckPoint, !excluded.contains(point.id), let tap = observations[point.id] else { return nil }
            return calibrationSample(point, tap: tap)
        }
    }

    /// A fresh filter prevents any influence from a dropped observation through EKF state or covariance.
    private func rebuiltFilter(pairs: [CalibrationSample], pose: FieldPose) -> GeoAlignFilter {
        var replacement = FieldAlignmentSession(site: site).filter
        replacement.predict(userAR: pose.planar, timestamp: pose.timestamp)
        for pair in pairs {
            replacement.updateControlPoint(pointAR: pair.ar, userAR: pose.planar, map: pair.map, sigma: pair.sigma,
                                           walkedSinceCapture: pair.walkedSinceCapture, vioDriftPerMetre: pair.vioDriftPerMetre)
        }
        return replacement
    }

    /// A new run discards all calibration and rejects callbacks from the previous AR world.
    public mutating func startNewRun(at time: Double) {
        guard time.isFinite, time >= 0 else { return }
        self = FieldAlignmentSession(site: site)
        minimumTimestamp = time
    }

    @discardableResult
    public mutating func apply(_ record: FieldRecord, worldID: UUID) -> Outcome {
        guard worldID == self.worldID else { return .ignored }
        return apply(record)
    }

    public mutating func invalidatePose() {
        markInitialTrackingGap()
        pose = nil
        driftGuidance.trackingUnavailable()
    }

    @discardableResult
    public mutating func apply(_ record: FieldRecord) -> Outcome {
        guard let time = record.timestamp, time.isFinite, time >= minimumTimestamp else { return .ignored }
        switch record {
        case .context: return .ignored
        case let .reset(_, clearCalibration):
            guard time >= lastPoseTimestamp else { return .ignored }
            worldID = UUID()
            driftGuidance = DriftGuidance()
            minimumTimestamp = time
            lastPoseTimestamp = -.infinity
            lastGPSTimestamp = -.infinity
            lastHeadingTimestamp = -.infinity
            if clearCalibration == true {
                filter = FieldAlignmentSession(site: site).filter
            } else {
                filter.onSessionReset(userAR: ARPlanar(x: 0, y: 0), timestamp: time)
            }
            pose = nil
            compassAccuracyDegrees = nil
            forgetBearings()
            lastReplacedBearingID = nil
            observations = [:]
            degradedObservationIDs = []
            degradedDistanceFloors = [:]
            observationSigmas = [:]
            observationWalked = [:]
            appliedWalked = [:]
            walkedDistance = 0
            lastAcceptedCalibrationWalked = nil
            checkPointVerifications = []
            lastWalkedPosition = nil
            lastWalkedTime = nil
            lastReplacement = nil
            excludedPointIDs = []
            rejectedPointIDs = []
            calibrationCheck = nil
            isAlignmentFrozen = false
            bearingInitialization = nil
            return .reset
        case let .bearing(_, identifier, azimuth, aimSigma, station):
            guard let pose, pose.tracking == "normal", abs(time - pose.timestamp) < 1,
                  azimuth.isFinite, (aimSigma ?? BearingSighting.aimSigmaRad).isFinite,
                  (aimSigma ?? BearingSighting.aimSigmaRad) > 0,
                  (station?.x ?? 0).isFinite, (station?.y ?? 0).isFinite, !calibrationRejected, observations[identifier] == nil,
                  let point = site.controlPoints.first(where: { $0.id == identifier && !$0.isCheckPoint }) else { return .ignored }
            let target = frame.local(site.relocation?.apply(point.utm) ?? point.utm)
            if !filter.isInitialized, let priorPosition = filter.positionEstimate, filter.sigmaPos.isFinite {
                let distance = hypot(target.e - priorPosition.e, target.n - priorPosition.n)
                let minimum = BearingSighting.minimumDistance(pointSigma: point.sigma)
                guard distance.isFinite, distance + 2 * filter.sigmaPos >= minimum else { return .ignored }
            }
            let observation = BearingObservation(id: identifier, target: target, azimuthAR: azimuth,
                                                 pointSigma: point.sigma, userAR: station ?? pose.planar,
                                                 aimSigmaRad: aimSigma ?? BearingSighting.aimSigmaRad)
            // Rebuild transactionally so a rejected replacement preserves the previous sighting.
            // One observation per target avoids treating correlated repeats as independent evidence.
            var candidate = self
            if candidate.bearingPointIDs.contains(identifier) { candidate.withdrawBearing(identifier, pose: pose) }
            guard candidate.addBearing(observation, at: pose.planar, time: pose.timestamp) else { return .ignored }
            self = candidate
            return .bearing
        case let .removeBearing(_, identifier):
            guard let pose, pose.tracking == "normal", abs(time - pose.timestamp) < 1,
                  bearingLog.contains(where: { $0.id == identifier }) else { return .ignored }
            withdrawBearing(identifier, pose: pose)
            return .bearingRemoved(id: identifier)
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
                driftGuidance.observe(position: current.planar, timestamp: time, trackingNormal: state == "normal")
                if state == "normal" { filter.predict(userAR: current.planar, timestamp: time) }
                recordWalk(to: current.planar, at: time, trackingNormal: state == "normal")
                return .pose
            case let .gps(time, latitude, longitude, accuracy):
                guard time > lastGPSTimestamp, (-90...90).contains(latitude), (-180...180).contains(longitude),
                      accuracy.isFinite, accuracy > 0 else { return .ignored }
                lastGPSTimestamp = time
                guard let pose, pose.tracking == "normal", abs(time - pose.timestamp) < 1 else { return .ignored }
                let accepted = filter.updateGPS(frame.local(lat: latitude, lon: longitude), horizontalAccuracy: accuracy,
                                                timestamp: time)
                if accepted, !filter.isInitialized, !pendingBearings.isEmpty {
                    attemptBearingInitialization(at: pose.planar)
                }
                return accepted ? .gps : .ignored
            case let .heading(time, heading, accuracy):
                guard time > lastHeadingTimestamp, (0...360).contains(heading),
                      accuracy.isFinite, accuracy >= 0 else { return .ignored }
                lastHeadingTimestamp = time
                compassAccuracyDegrees = accuracy
                guard let pose, pose.tracking == "normal", let yaw = pose.headingYaw,
                      abs(time - pose.timestamp) < 0.5 else { return .ignored }
                let accepted = filter.updateCompass(trueHeadingDeg: heading, accuracyDeg: accuracy, deviceYawAR: yaw)
                if accepted, filter.isInitialized, !pendingBearings.isEmpty {
                    dropPendingBearings()
                    bearingInitialization = nil
                }
                return accepted ? .heading : .ignored
            case let .controlTap(_, identifier, east, height, south, range, captureSigma):
                guard let point = site.controlPoints.first(where: { $0.id == identifier && $0.kind == .ground }),
                      let pose, pose.tracking == "normal", abs(time - pose.timestamp) < 1,
                      [east, height, south].allSatisfy(\.isFinite), (range ?? 0).isFinite else { return .ignored }
                // A ground sample is more precise than a bearing: it replaces a stored bearing of the same point.
                lastReplacedBearingID = nil
                if bearingLog.contains(where: { $0.id == identifier }) {
                    withdrawBearing(identifier, pose: pose)
                    lastReplacedBearingID = identifier
                }
                let map = frame.local(site.relocation?.apply(point.utm) ?? point.utm)
                let tap = ARPlanar(arX: east, arZ: south)
                // A far raycast hit is less precise, so the sample counts less. The range is recorded with the tap;
                // older recordings without it keep the original point sigma.
                let sigma = GroundSampling.sigma(pointSigma: point.sigma, range: range ?? 0, captureSigma: captureSigma)
                if point.isCheckPoint {
                    guard canVerifyCheckPoint, let lastAcceptedCalibrationWalked,
                          let verification = CheckPointVerification.measure(
                            pointID: identifier, timestamp: time, tap: tap, catalogue: map,
                            alignment: filter.alignment, calibrated: canVerifyCheckPoint,
                            walkedSinceCalibration: max(0, walkedDistance - lastAcceptedCalibrationWalked),
                            measurementSigma: sigma, captureSigma: captureSigma, calibrationPointCount: sampledPointCount,
                            geometry: calibrationCheck) else { return .ignored }
                    checkPointVerifications.append(verification)
                    if checkPointVerifications.count > 20 { checkPointVerifications.removeFirst() }
                    return .checkPoint(verification)
                }
                lastReplacement = replacementInfo(of: identifier, by: tap)
                observations[identifier] = tap
                observationSigmas[identifier] = sigma
                observationWalked[identifier] = walkedDistance
                degradedObservationIDs.remove(identifier)
                degradedDistanceFloors[identifier] = nil
                excludedPointIDs.remove(identifier)
                let check = consistency(excluding: excludedPointIDs)
                calibrationCheck = check
                // Ground samples reach the filter only as an accepted fit, which always locks out GPS and the
                // compass. A single sample cannot fix the rotation, so it is retained but not applied: applying it
                // as a one-point correction used to leave the filter unlocked, and GPS kept moving an alignment
                // that already looked calibrated (issue #72).
                switch check.decision {
                case .inconsistent, .poorGeometry:
                    // The tap is kept so it can be undone, but the alignment stays at the last consistent fit.
                    rejectedPointIDs.insert(identifier)
                    if let suspect = check.suspectID { rejectedPointIDs.insert(suspect) }
                    rejectedPointIDs.formUnion(check.suspectPairIDs)
                case .insufficient:
                    if !filter.isInitialized, !pendingBearings.isEmpty {
                        attemptBearingInitialization(at: pose.planar)
                    }
                case .accepted:
                    lastAcceptedCalibrationWalked = walkedDistance
                    // Use exactly the retained samples and session ages that passed consistency. The filter's
                    // internal odometer can include a tracking-recovery jump that the session correctly ignored.
                    filter = rebuiltFilter(pairs: retainedPairs(excluding: excludedPointIDs), pose: pose)
                    markApplied(excluding: excludedPointIDs)
                    isAlignmentFrozen = false
                    forgetBearings()
                    bearingInitialization = nil
                }
                if check.isUsable {
                    rejectedPointIDs.removeAll()
                    driftGuidance.acceptControlCapture()
                }
                let fitted = filter.alignment.toMap(tap)
                let candidateResidual = check.isUsable ? nil : check.residuals[identifier]
                let residual: Double = samplesUnfitted ? 0 : candidateResidual ?? hypot(fitted.e - map.e, fitted.n - map.n)
                return .controlPoint(id: identifier, residual: residual)
            }
        }
    }

    /// Sums tracked movement like `GeoAlignFilter.predict`: between consecutive normal poses of one AR world.
    /// Like `DriftGuidance`, a tracking gap, a pause in pose callbacks or an implausible speed breaks the chain:
    /// a recovered or relocalized pose may have jumped rather than been walked to, so that step adds nothing.
    private mutating func recordWalk(to position: ARPlanar, at time: Double, trackingNormal: Bool) {
        guard trackingNormal else {
            markInitialTrackingGap()
            lastWalkedPosition = nil
            lastWalkedTime = nil
            return
        }
        if let last = lastWalkedPosition, let lastTime = lastWalkedTime {
            let step: Double = hypot(position.x - last.x, position.y - last.y)
            let elapsed: Double = time - lastTime
            let continuous: Bool = elapsed > 0 && elapsed <= Self.maximumWalkInterval
                && step <= Self.maximumWalkSpeed * elapsed
            if step.isFinite, continuous { walkedDistance += step }
            else { markInitialTrackingGap() }
        }
        lastWalkedPosition = position
        lastWalkedTime = time
        for id in degradedObservationIDs {
            guard let tap = observations[id] else { continue }
            let separation: Double = max(0, hypot(position.x - tap.x, position.y - tap.y) - GroundSampling.recommendedRange)
            degradedDistanceFloors[id] = max(degradedDistanceFloors[id] ?? 0, separation)
        }
    }

    private mutating func markInitialTrackingGap() {
        // Gamma repeatedly rejected the second point after walking 80 m before any fit existed. Keep the
        // established post-calibration consistency policy; only that initial traversal needs a wider VIO model.
        guard !filter.isControlPointCalibrated else { return }
        degradedObservationIDs.formUnion(observations.keys)
    }

    private func replacementInfo(of identifier: String, by tap: ARPlanar) -> ControlPointReplacement? {
        guard let previous = observations[identifier] else { return nil }
        let shift: Double = hypot(tap.x - previous.x, tap.y - previous.y)
        return ControlPointReplacement(pointID: identifier, shiftMetres: shift,
                                       walkedSinceReplacedMetres: walkedSinceCapture(identifier))
    }

    private mutating func attemptBearingInitialization(at userAR: ARPlanar) {
        guard !filter.isInitialized, !pendingBearings.isEmpty else { return }
        let prior: BearingPositionPrior?
        if let position = filter.positionEstimate, filter.sigmaPos.isFinite, filter.sigmaPos > 0 {
            prior = BearingPositionPrior(position: position, sigma: filter.sigmaPos)
        } else {
            prior = nil
        }
        let result = BearingInitializer.solve(observations: pendingBearings, referenceAR: userAR, prior: prior)
        bearingInitialization = result
        if let solution = result.solution, filter.applyBearingInitialization(solution, userAR: userAR) {
            let inlierSet = Set(solution.inlierIDs)
            for observation in pendingBearings where inlierSet.contains(observation.id) {
                let station = solution.alignment.toMap(observation.userAR)
                let distance = hypot(observation.target.e - station.e, observation.target.n - station.n)
                let sigma = BearingSighting.angularSigma(pointSigma: observation.pointSigma, distance: distance,
                                                       aimSigma: observation.aimSigmaRad)
                    ?? BearingSighting.aimSigmaRad
                sightedPointPrecisions[observation.id] = BearingSighting.precision(angularSigma: sigma) ?? .coarse
            }
            // Outliers of the initialization are dropped, so they no longer count as stored bearings.
            dropPendingBearings()
        }
    }
}
