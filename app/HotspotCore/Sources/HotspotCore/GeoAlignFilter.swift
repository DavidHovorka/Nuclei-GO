import Foundation

public struct FilterConfig: Codable, Sendable {
    public var sigB: Double
    public var tauB: Double
    public var vioDrift: Double
    public var gpsGate: Double
    public var compassGate: Double
    public var rejectionLimit: Int
    public var gridConvergenceDeg: Double
    public static let `default` = FilterConfig()
    public init(sigB: Double = 4, tauB: Double = 300, vioDrift: Double = 0.015,
                gpsGate: Double = 13.8, compassGate: Double = 10.8,
                rejectionLimit: Int = 8, gridConvergenceDeg: Double = 0) {
        self.sigB = sigB; self.tauB = tauB; self.vioDrift = vioDrift
        self.gpsGate = gpsGate; self.compassGate = compassGate
        self.rejectionLimit = rejectionLimit; self.gridConvergenceDeg = gridConvergenceDeg
    }
}

public struct GeoAlignFilter: Sendable {
    public static let maximumCompassAccuracyDegrees = 25.0
    /// Fastest plausible walking speed (m/s) while movement cannot be observed, e.g. between the last tracked
    /// pose and an AR session reset after the app returned from the background.
    public static let maximumUnobservedSpeed = 2.0
    private let config: FilterConfig
    private var state = [Double](repeating: 0, count: 6)
    private var covariance = [Double](repeating: 0, count: 36)
    private var userAR = ARPlanar(x: 0, y: 0)
    private var lastTimestamp: TimeInterval?
    private var lastGPSTimestamp: TimeInterval?
    private var hasPosition = false
    private var hasYaw = false
    private var gpsRejections = 0
    private var compassRejections = 0
    private var distanceSinceControl = 0.0
    /// AR displacement accumulated while the heading is unknown since the last position fix or correction, and
    /// the variance already added for it. Every accepted position update restarts it, since later unobserved
    /// movement is relative to the corrected position.
    private var unheadedDisplacement = EN(e: 0, n: 0)
    private var unheadedVariance = 0.0
    /// Control samples with the odometer reading (`walkedDistance`) at which each was captured.
    private var controlPairs: [(ar: ARPlanar, map: EN, sigma: Double, walkedAt: Double, driftRate: Double)] = []
    /// AR distance walked while tracking, used to age control samples (`ControlSampleAging`).
    private var walkedDistance = 0.0
    /// A successful, nondegenerate ground-point fit owns the live alignment until reset or explicit recalibration.
    public private(set) var isControlPointCalibrated = false

    public init(config: FilterConfig = .default) {
        var sanitized = config
        if !sanitized.sigB.isFinite || sanitized.sigB <= 0 || !(sanitized.sigB * sanitized.sigB).isFinite { sanitized.sigB = 4 }
        if !sanitized.tauB.isFinite || sanitized.tauB <= 0 { sanitized.tauB = 300 }
        if !sanitized.vioDrift.isFinite || sanitized.vioDrift < 0 || !(sanitized.vioDrift * sanitized.vioDrift).isFinite { sanitized.vioDrift = 0.015 }
        if !sanitized.gpsGate.isFinite || sanitized.gpsGate <= 0 { sanitized.gpsGate = 13.8 }
        if !sanitized.compassGate.isFinite || sanitized.compassGate <= 0 { sanitized.compassGate = 10.8 }
        if !sanitized.gridConvergenceDeg.isFinite || abs(sanitized.gridConvergenceDeg) > 180 { sanitized.gridConvergenceDeg = 0 }
        sanitized.rejectionLimit = max(1, sanitized.rejectionLimit)
        self.config = sanitized
        let diagonal: [Double] = [Double.pi * .pi, 10000, 10000, sanitized.sigB * sanitized.sigB,
                        sanitized.sigB * sanitized.sigB, pow(10 * .pi / 180, 2)]
        for index in 0..<6 { covariance[index * 6 + index] = diagonal[index] }
    }

    public var isInitialized: Bool { hasPosition && hasYaw }
    public var hasPositionEstimate: Bool { hasPosition }
    public var hasHeadingEstimate: Bool { hasYaw }
    public var positionEstimate: EN? { hasPosition ? EN(e: state[1], n: state[2]) : nil }
    public var sigmaPos: Double {
        let east = covariance[7]
        let north = covariance[14]
        let cross = covariance[8]
        return sqrt(max(0, (east + north + hypot(east - north, 2 * cross)) / 2))
    }
    public var sigmaTheta: Double { sqrt(max(0, covariance[0])) }
    public var alignment: Alignment {
        let offset = rotated(EN(e: userAR.x, n: userAR.y), state[0])
        return Alignment(theta: state[0], t: EN(e: state[1] - offset.e, n: state[2] - offset.n))
    }

    public func positionSigma(atMap point: EN) -> Double {
        guard isInitialized, point.e.isFinite, point.n.isFinite else { return .infinity }
        let dx = point.e - state[1]
        let dy = point.n - state[2]
        let c00 = covariance[0], c01 = covariance[1], c02 = covariance[2]
        let c11 = covariance[7], c12 = covariance[8], c22 = covariance[14]
        let eastVar = c11 - 2 * dy * c01 + dy * dy * c00
        let northVar = c22 + 2 * dx * c02 + dx * dx * c00
        let crossCov = c12 + dx * c01 - dy * c02 - dx * dy * c00
        return sqrt(max(0, (eastVar + northVar + hypot(eastVar - northVar, 2 * crossCov)) / 2))
    }

    /// AR distance this filter has predicted over (its odometer), so a rebuilt filter can replay the same path length.
    public var predictedDistance: Double { walkedDistance }

    public mutating func predict(userAR: ARPlanar, timestamp: TimeInterval) {
        predict(userAR: userAR, timestamp: timestamp, pathLength: nil)
    }

    /// `pathLength`, when longer than the straight displacement, is the AR path walked since the last prediction.
    /// A prediction that stands in for many pose steps (rebuilding after a withdrawn bearing) then adds the same
    /// distance-driven uncertainty and odometer as the walk itself, even when the user came back to the same spot.
    public mutating func predict(userAR: ARPlanar, timestamp: TimeInterval, pathLength: Double?) {
        guard [userAR.x, userAR.y, timestamp].allSatisfy(\.isFinite), (pathLength ?? 0).isFinite else { return }
        guard let lastTimestamp else {
            self.userAR = userAR; self.lastTimestamp = timestamp
            return
        }
        guard timestamp > lastTimestamp else { return }
        let elapsed = timestamp - lastTimestamp
        let displacement = EN(e: userAR.x - self.userAR.x, n: userAR.y - self.userAR.y)
        let distance = max(hypot(displacement.e, displacement.n), pathLength ?? 0)
        let delta = hasYaw ? rotated(displacement, state[0]) : EN(e: 0, n: 0)
        guard elapsed.isFinite, distance.isFinite, delta.e.isFinite, delta.n.isFinite else { return }
        let decay = exp(-elapsed / config.tauB)
        var transition = Self.identity(6)
        if hasYaw {
            transition[6] = -delta.n
            transition[12] = delta.e
        }
        transition[21] = decay
        transition[28] = decay
        var candidate = state
        candidate[1] += delta.e; candidate[2] += delta.n
        candidate[3] *= decay; candidate[4] *= decay
        var propagated = [Double](repeating: 0, count: 36)
        for row in 0..<6 {
            for column in 0..<6 {
                for left in 0..<6 {
                    for right in 0..<6 {
                        propagated[row * 6 + column] += transition[row * 6 + left] * covariance[left * 6 + right] * transition[column * 6 + right]
                    }
                }
            }
        }
        // Without a heading the displacement is discarded, so the position is off by the whole displacement since
        // the heading was lost (in an unknown direction). Add variance up to its largest squared length so far;
        // summing per-frame squares would depend on the frame rate and badly understate a long walk.
        let unheaded = hasYaw ? unheadedDisplacement
            : EN(e: unheadedDisplacement.e + displacement.e, n: unheadedDisplacement.n + displacement.n)
        let unheadedSquared = unheaded.e * unheaded.e + unheaded.n * unheaded.n
        let unknownHeadingVariance = hasYaw ? 0 : max(0, unheadedSquared - unheadedVariance)
        let positionNoise = pow(config.vioDrift, 2) * distance * (2 * distanceSinceControl + distance) + unknownHeadingVariance
        propagated[7] += positionNoise; propagated[14] += positionNoise
        propagated[0] += pow(0.1 * .pi / 180, 2) * distance + pow(0.02 * .pi / 180, 2) * elapsed
        let biasNoise = config.sigB * config.sigB * (1 - decay * decay)
        propagated[21] += biasNoise; propagated[28] += biasNoise
        propagated[35] += pow(0.02 * .pi / 180, 2) * elapsed
        guard propagated.allSatisfy(\.isFinite), candidate.allSatisfy(\.isFinite), unheadedSquared.isFinite else { return }
        state = candidate; covariance = propagated
        if !hasYaw {
            unheadedDisplacement = unheaded
            unheadedVariance = max(unheadedVariance, unheadedSquared)
        }
        distanceSinceControl += distance
        walkedDistance += distance
        self.userAR = userAR; self.lastTimestamp = timestamp
    }

    @discardableResult
    public mutating func updateGPS(_ p: EN, horizontalAccuracy: Double, timestamp: TimeInterval) -> Bool {
        // Consumer GNSS must not move a surveyed fit, even after the GPS outlier gate opens. Keep predicting
        // VIO uncertainty while walking; the user can explicitly resample control points to correct drift.
        guard !isControlPointCalibrated else { return false }
        guard [p.e, p.n, horizontalAccuracy, timestamp].allSatisfy(\.isFinite), horizontalAccuracy > 0,
              lastGPSTimestamp.map({ timestamp > $0 }) ?? true else { return false }
        let sigma = max(0.05, horizontalAccuracy)
        let variance = sigma * sigma
        guard variance.isFinite else { return false }
        if !hasPosition {
            guard (covariance[21] + variance).isFinite, (covariance[28] + variance).isFinite else { return false }
            lastGPSTimestamp = timestamp
            state[1] = p.e - state[3]; state[2] = p.n - state[4]
            for other in [0, 3, 4, 5] {
                covariance[6 + other] = -covariance[18 + other]
                covariance[other * 6 + 1] = -covariance[other * 6 + 3]
                covariance[12 + other] = -covariance[24 + other]
                covariance[other * 6 + 2] = -covariance[other * 6 + 4]
            }
            covariance[7] = covariance[21] + variance
            covariance[14] = covariance[28] + variance
            covariance[8] = covariance[22]
            covariance[13] = covariance[27]
            hasPosition = true
            gpsRejections = 0
            clearUnheadedMotion()
            return true
        }
        lastGPSTimestamp = timestamp
        let innovation = [p.e - state[1] - state[3], p.n - state[2] - state[4]]
        let accepted = correct(innovation: innovation, rows: [[0, 1, 0, 1, 0, 0], [0, 0, 1, 0, 1, 0]],
                               variance: variance, gate: gpsRejections >= config.rejectionLimit ? .infinity : config.gpsGate)
        gpsRejections = accepted ? 0 : min(config.rejectionLimit, gpsRejections + 1)
        if accepted { clearUnheadedMotion() }
        return accepted
    }

    @discardableResult
    public mutating func updateCompass(trueHeadingDeg: Double, accuracyDeg: Double, deviceYawAR: Double) -> Bool {
        guard [trueHeadingDeg, accuracyDeg, deviceYawAR].allSatisfy(\.isFinite),
              (0...360).contains(trueHeadingDeg), (0...Self.maximumCompassAccuracyDegrees).contains(accuracyDeg) else { return false }
        // Once two or more known ground points fix the rotation, the compass is ignored: its indoor and
        // near-metal errors are systematic rather than random and would slowly rotate the calibrated map.
        if isControlPointCalibrated { return false }
        let thetaMeasurement = wrapped((config.gridConvergenceDeg - trueHeadingDeg) * .pi / 180 - deviceYawAR)
        let variance = pow(max(1, accuracyDeg) * .pi / 180, 2)
        if !hasYaw {
            guard (variance + covariance[35]).isFinite else { return false }
            state[0] = wrapped(thetaMeasurement - state[5])
            for other in 1..<6 {
                covariance[other] = -covariance[30 + other]
                covariance[other * 6] = -covariance[other * 6 + 5]
            }
            covariance[0] = variance + covariance[35]
            hasYaw = true
            clearUnheadedMotion()
            compassRejections = 0
            return true
        }
        let accepted = correct(innovation: [wrapped(thetaMeasurement - state[0] - state[5])],
                               rows: [[1, 0, 0, 0, 0, 1]], variance: variance,
                               gate: compassRejections >= config.rejectionLimit ? .infinity : config.compassGate)
        compassRejections = accepted ? 0 : min(config.rejectionLimit, compassRejections + 1)
        return accepted
    }

    /// Fits the alignment to the retained ground samples. A new sample of an already sampled point replaces the
    /// previous one. Older samples count less the farther the user has walked since capturing them
    /// (`ControlSampleAging`), so re-sighting nearby points after VIO drift corrects the alignment locally.
    /// `walkedSinceCapture` is the tracked distance walked since this sample was captured, for rebuilding a filter
    /// from retained samples; live taps leave it at zero.
    /// Only a rigid fit of at least two distinct points sets `isControlPointCalibrated`. A single sample is applied
    /// as a one-point correction that leaves GPS and the compass active, so `FieldAlignmentSession` passes ground
    /// samples only as an accepted `CalibrationCheck` set of two or more (issue #72).
    public mutating func updateControlPoint(pointAR: ARPlanar, userAR: ARPlanar, map: EN, sigma: Double,
                                            walkedSinceCapture: Double = 0,
                                            vioDriftPerMetre: Double = ControlSampleAging.driftPerMetre) {
        guard [pointAR.x, pointAR.y, userAR.x, userAR.y, map.e, map.n, sigma, walkedSinceCapture].allSatisfy(\.isFinite),
              sigma > 0, (sigma * sigma).isFinite else { return }
        let walkedAt = walkedDistance - max(0, walkedSinceCapture)
        let existingIndex = controlPairs.firstIndex { hypot($0.map.e - map.e, $0.map.n - map.n) < 1e-6 }
        var candidatePairs = controlPairs
        if let existingIndex {
            candidatePairs[existingIndex] = (pointAR, map, sigma, walkedAt, vioDriftPerMetre)
        } else {
            candidatePairs.append((pointAR, map, sigma, walkedAt, vioDriftPerMetre))
        }
        let odometer = walkedDistance
        let agedPairs: [(ar: ARPlanar, map: EN, sigma: Double)] = candidatePairs.map { pair in
            let aged: Double = ControlSampleAging.sigma(pair.sigma, walkedSinceCapture: odometer - pair.walkedAt,
                                                       driftPerMetre: pair.driftRate)
            return (ar: pair.ar, map: pair.map, sigma: aged)
        }
        if let fit = try? RigidFit.solve(pairs: agedPairs) {
            let position = fit.alignment.toMap(userAR)
            var center = EN(e: 0, n: 0)
            let weights = agedPairs.map { 1 / ($0.sigma * $0.sigma) }
            let total = weights.reduce(0, +)
            for (pair, weight) in zip(agedPairs, weights) {
                center.e += pair.ar.x * weight / total; center.n += pair.ar.y * weight / total
            }
            let lever = rotated(EN(e: userAR.x - center.e, n: userAR.y - center.n), fit.alignment.theta)
            let thetaVariance = fit.sigmaThetaRad * fit.sigmaThetaRad
            let positionVariance = fit.sigmaPosM * fit.sigmaPosM
            let c11 = positionVariance + lever.n * lever.n * thetaVariance
            let c22 = positionVariance + lever.e * lever.e * thetaVariance
            let c01 = -lever.n * thetaVariance
            let c02 = lever.e * thetaVariance
            let c12 = -lever.n * lever.e * thetaVariance
            guard [position.e, position.n, thetaVariance, c11, c22, c01, c02, c12].allSatisfy(\.isFinite) else { return }
            self.userAR = userAR
            controlPairs = candidatePairs
            state[0] = fit.alignment.theta; state[1] = position.e; state[2] = position.n
            for index in 0..<3 {
                for other in 0..<6 { covariance[index * 6 + other] = 0; covariance[other * 6 + index] = 0 }
            }
            covariance[0] = thetaVariance
            covariance[7] = c11
            covariance[14] = c22
            covariance[1] = c01; covariance[6] = c01
            covariance[2] = c02; covariance[12] = c02
            covariance[8] = c12; covariance[13] = c12
            hasPosition = true; hasYaw = true
            isControlPointCalibrated = true
            clearUnheadedMotion()
            distanceSinceControl = 0
            return
        }
        if existingIndex != nil { return }
        let previousState = state
        let previousUserAR = self.userAR
        let oldPosition = alignment.toMap(userAR)
        self.userAR = userAR
        state[1] = oldPosition.e; state[2] = oldPosition.n
        let offset = rotated(EN(e: pointAR.x - userAR.x, n: pointAR.y - userAR.y), state[0])
        let agedSigma = ControlSampleAging.sigma(sigma, walkedSinceCapture: walkedSinceCapture,
                                               driftPerMetre: vioDriftPerMetre)
        let accepted = correct(innovation: [map.e - state[1] - offset.e, map.n - state[2] - offset.n],
                               rows: [[-offset.n, 1, 0, 0, 0, 0], [offset.e, 0, 1, 0, 0, 0]],
                               variance: max(0.000001, agedSigma * agedSigma), gate: .infinity)
        guard accepted else {
            state = previousState
            self.userAR = previousUserAR
            return
        }
        controlPairs = candidatePairs
        hasPosition = true
        distanceSinceControl = 0
        clearUnheadedMotion()
    }

    public mutating func updateYaw(theta: Double, sigma: Double) {
        guard theta.isFinite, sigma.isFinite, sigma > 0, (sigma * sigma).isFinite else { return }
        if !hasYaw {
            state[0] = wrapped(theta)
            for other in 1..<6 {
                covariance[other] = 0
                covariance[other * 6] = 0
            }
            covariance[0] = sigma * sigma
            hasYaw = true
            clearUnheadedMotion()
            return
        }
        _ = correct(innovation: [wrapped(theta - state[0])], rows: [[1, 0, 0, 0, 0, 0]],
                    variance: max(1e-12, sigma * sigma), gate: .infinity)
    }

    /// Observes atan2(target - user) - alignment yaw. Unlike a yaw pseudo-measurement, this keeps
    /// position/heading correlations: independent bearings can refine position from a single AR standpoint.
    /// Explicit sightings remain allowed after a ground fit locks out passive GPS and compass corrections.
    @discardableResult
    public mutating func updateBearing(target: EN, azimuthAR: Double, sigma: Double,
                                       at observationAR: ARPlanar? = nil) -> Bool {
        guard isInitialized, [target.e, target.n, azimuthAR, sigma].allSatisfy(\.isFinite),
              sigma > 0, (sigma * sigma).isFinite else { return false }
        // A frozen frame may be tapped after walking. Evaluate the ray at its captured AR station.
        let station = observationAR ?? userAR
        guard station.x.isFinite, station.y.isFinite else { return false }
        let offset = rotated(EN(e: station.x - userAR.x, n: station.y - userAR.y), state[0])
        let east = target.e - state[1] - offset.e
        let north = target.n - state[2] - offset.n
        let squaredRange = east * east + north * north
        guard squaredRange.isFinite, squaredRange >= 1 else { return false }
        let expected = wrapped(atan2(north, east) - state[0])
        return correct(innovation: [wrapped(azimuthAR - expected)],
                       rows: [[-1 - (east * offset.e + north * offset.n) / squaredRange,
                               north / squaredRange, -east / squaredRange, 0, 0, 0]],
                       variance: max(1e-12, sigma * sigma), gate: config.compassGate)
    }

    /// Initializes position and heading from a multi-bearing resection/initialization solution.
    /// Keeps `isControlPointCalibrated` unchanged so ground taps and further sightings work as usual.
    @discardableResult
    public mutating func applyBearingInitialization(_ solution: BearingInitializationSolution, userAR: ARPlanar) -> Bool {
        guard !isControlPointCalibrated,
              [solution.alignment.theta, solution.alignment.t.e, solution.alignment.t.n,
               solution.userPosition.e, solution.userPosition.n,
               solution.referenceAR.x, solution.referenceAR.y,
               userAR.x, userAR.y].allSatisfy(\.isFinite),
              solution.covariance.count == 9,
              solution.covariance.allSatisfy(\.isFinite) else { return false }
        let position = solution.alignment.toMap(userAR)
        guard position.e.isFinite, position.n.isFinite else { return false }
        let deltaAR = EN(e: userAR.x - solution.referenceAR.x, n: userAR.y - solution.referenceAR.y)
        let lever = rotated(deltaAR, solution.alignment.theta)
        let cov = solution.covariance
        let c00 = cov[0]
        let c01 = cov[1] - lever.n * cov[0]
        let c02 = cov[2] + lever.e * cov[0]
        let c11 = cov[4] - 2 * lever.n * cov[1] + lever.n * lever.n * cov[0]
        let c12 = cov[5] + lever.e * cov[1] - lever.n * cov[2] - lever.e * lever.n * cov[0]
        let c22 = cov[8] + 2 * lever.e * cov[2] + lever.e * lever.e * cov[0]
        let minor01 = c00 * c11 - c01 * c01
        let det = c00 * (c11 * c22 - c12 * c12) - c01 * (c01 * c22 - c12 * c02) + c02 * (c01 * c12 - c11 * c02)
        guard [c00, c01, c02, c11, c12, c22, minor01, det].allSatisfy(\.isFinite),
              c00 > 0, c11 > 0, c22 > 0, minor01 > 0, det > 0 else { return false }
        self.userAR = userAR
        state[0] = wrapped(solution.alignment.theta)
        state[1] = position.e
        state[2] = position.n
        for index in 0..<3 {
            for other in 0..<6 {
                covariance[index * 6 + other] = 0
                covariance[other * 6 + index] = 0
            }
        }
        covariance[0] = c00
        covariance[1] = c01; covariance[6] = c01
        covariance[2] = c02; covariance[12] = c02
        covariance[7] = c11
        covariance[8] = c12; covariance[13] = c12
        covariance[14] = c22
        hasPosition = true
        hasYaw = true
        clearUnheadedMotion()
        distanceSinceControl = 0
        gpsRejections = 0
        compassRejections = 0
        return true
    }

    /// Starts a new AR session at `timestamp` (same clock as `predict`). Movement since the last tracked pose was
    /// not observed, so the kept position becomes as uncertain as the distance the user could have walked
    /// meanwhile; when that time is unknown the position is dropped and the next GPS fix sets it again.
    public mutating func onSessionReset(userAR: ARPlanar, timestamp: TimeInterval) {
        guard userAR.x.isFinite, userAR.y.isFinite, timestamp.isFinite else { return }
        if hasPosition {
            let travel = (lastTimestamp ?? lastGPSTimestamp).map { Self.maximumUnobservedSpeed * max(0, timestamp - $0) }
            if let travel, (covariance[7] + travel * travel).isFinite, (covariance[14] + travel * travel).isFinite {
                covariance[7] += travel * travel
                covariance[14] += travel * travel
            } else {
                hasPosition = false
            }
        }
        self.userAR = userAR
        lastTimestamp = nil
        controlPairs.removeAll()
        isControlPointCalibrated = false
        distanceSinceControl = 0
        hasYaw = false
        clearUnheadedMotion()
        for index in 0..<6 { covariance[index] = 0; covariance[index * 6] = 0 }
        covariance[0] = .pi * .pi
        gpsRejections = 0; compassRejections = 0
    }

    private mutating func clearUnheadedMotion() {
        unheadedDisplacement = EN(e: 0, n: 0)
        unheadedVariance = 0
    }

    private static func identity(_ size: Int) -> [Double] {
        var result = [Double](repeating: 0, count: size * size)
        for index in 0..<size { result[index * size + index] = 1 }
        return result
    }

    private mutating func correct(innovation: [Double], rows: [[Double]], variance: Double, gate: Double) -> Bool {
        let count = rows.count
        guard innovation.allSatisfy(\.isFinite), variance.isFinite else { return false }
        var projected = [Double](repeating: 0, count: 6 * count)
        for row in 0..<6 {
            for measurement in 0..<count {
                for column in 0..<6 { projected[row * count + measurement] += covariance[row * 6 + column] * rows[measurement][column] }
            }
        }
        var innovationCovariance = [Double](repeating: 0, count: count * count)
        for row in 0..<count {
            for column in 0..<count {
                for index in 0..<6 { innovationCovariance[row * count + column] += rows[row][index] * projected[index * count + column] }
                if row == column { innovationCovariance[row * count + column] += variance }
            }
        }
        let inverse: [Double]
        if count == 1 {
            guard innovationCovariance[0] > 0 else { return false }
            inverse = [1 / innovationCovariance[0]]
        } else {
            let determinant = innovationCovariance[0] * innovationCovariance[3] - innovationCovariance[1] * innovationCovariance[2]
            guard determinant.isFinite, determinant > 0 else { return false }
            inverse = [innovationCovariance[3] / determinant, -innovationCovariance[1] / determinant,
                       -innovationCovariance[2] / determinant, innovationCovariance[0] / determinant]
        }
        var chiSquared = 0.0
        for row in 0..<count {
            for column in 0..<count { chiSquared += innovation[row] * inverse[row * count + column] * innovation[column] }
        }
        guard chiSquared.isFinite, chiSquared <= gate else { return false }
        var gain = [Double](repeating: 0, count: 6 * count)
        for row in 0..<6 {
            for column in 0..<count {
                for index in 0..<count { gain[row * count + column] += projected[row * count + index] * inverse[index * count + column] }
            }
        }
        var candidate = state
        for row in 0..<6 {
            for column in 0..<count { candidate[row] += gain[row * count + column] * innovation[column] }
        }
        candidate[0] = wrapped(candidate[0]); candidate[5] = wrapped(candidate[5])
        var remaining = Self.identity(6)
        for row in 0..<6 {
            for column in 0..<6 {
                for index in 0..<count { remaining[row * 6 + column] -= gain[row * count + index] * rows[index][column] }
            }
        }
        var posterior = [Double](repeating: 0, count: 36)
        for row in 0..<6 {
            for column in 0..<6 {
                for left in 0..<6 {
                    for right in 0..<6 { posterior[row * 6 + column] += remaining[row * 6 + left] * covariance[left * 6 + right] * remaining[column * 6 + right] }
                }
                for index in 0..<count { posterior[row * 6 + column] += variance * gain[row * count + index] * gain[column * count + index] }
            }
        }
        guard candidate.allSatisfy(\.isFinite), posterior.allSatisfy(\.isFinite) else { return false }
        state = candidate; covariance = posterior
        return true
    }
}
