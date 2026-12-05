import Foundation

/// One bearing sighting collected before the alignment filter has a heading.
public struct BearingObservation: Equatable, Sendable {
    public let id: String
    public let target: EN
    public let azimuthAR: Double
    public let pointSigma: Double
    public let aimSigmaRad: Double
    public let userAR: ARPlanar

    public init(id: String, target: EN, azimuthAR: Double, pointSigma: Double,
                userAR: ARPlanar = ARPlanar(x: 0, y: 0), aimSigmaRad: Double = BearingSighting.aimSigmaRad) {
        self.id = id
        self.target = target
        self.azimuthAR = azimuthAR
        self.pointSigma = pointSigma
        self.aimSigmaRad = aimSigmaRad
        self.userAR = userAR
    }
}

/// Weak prior on the user's map position (typically from consumer GNSS) at a reference AR position.
public struct BearingPositionPrior: Equatable, Sendable {
    public let position: EN
    public let sigma: Double

    public init(position: EN, sigma: Double) {
        self.position = position
        self.sigma = sigma
    }
}

/// Estimated alignment and correlated 3x3 covariance of [theta, east, north] at the reference AR position.
public struct BearingInitializationSolution: Equatable, Sendable {
    public let alignment: Alignment
    public let userPosition: EN
    public let referenceAR: ARPlanar
    /// Row-major 3x3 symmetric covariance of [theta (rad), east (m), north (m)] at `referenceAR`.
    public let covariance: [Double]
    public let sigmaThetaRad: Double
    public let sigmaPosM: Double
    public let angularSpanDeg: Double
    public let chiSquare: Double
    public let chiSquareLimit: Double
    public let maxResidualDeg: Double
    public let inlierIDs: [String]
    public let outlierIDs: [String]
    public let usedPrior: Bool

    public init(alignment: Alignment, userPosition: EN, referenceAR: ARPlanar, covariance: [Double],
                sigmaThetaRad: Double, sigmaPosM: Double, angularSpanDeg: Double,
                chiSquare: Double, chiSquareLimit: Double, maxResidualDeg: Double,
                inlierIDs: [String], outlierIDs: [String], usedPrior: Bool) {
        self.alignment = alignment
        self.userPosition = userPosition
        self.referenceAR = referenceAR
        self.covariance = covariance
        self.sigmaThetaRad = sigmaThetaRad
        self.sigmaPosM = sigmaPosM
        self.angularSpanDeg = angularSpanDeg
        self.chiSquare = chiSquare
        self.chiSquareLimit = chiSquareLimit
        self.maxResidualDeg = maxResidualDeg
        self.inlierIDs = inlierIDs
        self.outlierIDs = outlierIDs
        self.usedPrior = usedPrior
    }

    public static func == (lhs: BearingInitializationSolution, rhs: BearingInitializationSolution) -> Bool {
        lhs.alignment.theta == rhs.alignment.theta
            && lhs.alignment.t == rhs.alignment.t
            && lhs.userPosition == rhs.userPosition
            && lhs.referenceAR == rhs.referenceAR
            && lhs.covariance == rhs.covariance
            && lhs.sigmaThetaRad == rhs.sigmaThetaRad
            && lhs.sigmaPosM == rhs.sigmaPosM
            && lhs.angularSpanDeg == rhs.angularSpanDeg
            && lhs.chiSquare == rhs.chiSquare
            && lhs.chiSquareLimit == rhs.chiSquareLimit
            && lhs.maxResidualDeg == rhs.maxResidualDeg
            && lhs.inlierIDs == rhs.inlierIDs
            && lhs.outlierIDs == rhs.outlierIDs
            && lhs.usedPrior == rhs.usedPrior
    }
}

public enum BearingInitializationStatus: String, Equatable, Sendable {
    case insufficientBearings = "insufficient_bearings"
    case poorGeometry = "poor_geometry"
    case inconsistent = "inconsistent"
    case initialized = "initialized"
}

public struct BearingInitializationResult: Equatable, Sendable {
    public let status: BearingInitializationStatus
    public let observationCount: Int
    public let minimumRequired: Int
    public let angularSpanDeg: Double?
    public let sigmaThetaDeg: Double?
    public let sigmaPosM: Double?
    public let chiSquare: Double?
    public let chiSquareLimit: Double?
    public let maxResidualDeg: Double?
    public let inlierIDs: [String]
    public let outlierIDs: [String]
    public let usedPrior: Bool
    public let solution: BearingInitializationSolution?

    public init(status: BearingInitializationStatus, observationCount: Int, minimumRequired: Int,
                angularSpanDeg: Double?, sigmaThetaDeg: Double?, sigmaPosM: Double?,
                chiSquare: Double?, chiSquareLimit: Double?, maxResidualDeg: Double?,
                inlierIDs: [String], outlierIDs: [String], usedPrior: Bool,
                solution: BearingInitializationSolution?) {
        self.status = status
        self.observationCount = observationCount
        self.minimumRequired = minimumRequired
        self.angularSpanDeg = angularSpanDeg
        self.sigmaThetaDeg = sigmaThetaDeg
        self.sigmaPosM = sigmaPosM
        self.chiSquare = chiSquare
        self.chiSquareLimit = chiSquareLimit
        self.maxResidualDeg = maxResidualDeg
        self.inlierIDs = inlierIDs
        self.outlierIDs = outlierIDs
        self.usedPrior = usedPrior
        self.solution = solution
    }

    /// Coordinate-free diagnostic fields for local JSONL logging.
    public var diagnosticFields: [String: String] {
        func format(_ value: Double?) -> String {
            guard let value, value.isFinite else { return "unavailable" }
            return String(value)
        }
        var fields: [String: String] = [:]
        fields["status"] = status.rawValue
        fields["observation_count"] = String(observationCount)
        fields["minimum_required"] = String(minimumRequired)
        fields["used_prior"] = String(usedPrior)
        fields["inlier_count"] = String(inlierIDs.count)
        fields["outlier_count"] = String(outlierIDs.count)
        fields["inlier_ids"] = inlierIDs.joined(separator: ",")
        fields["outlier_ids"] = outlierIDs.joined(separator: ",")
        fields["angular_span_deg"] = format(angularSpanDeg)
        fields["sigma_heading_deg"] = format(sigmaThetaDeg)
        fields["sigma_position_m"] = format(sigmaPosM)
        fields["chi_square"] = format(chiSquare)
        fields["chi_square_limit"] = format(chiSquareLimit)
        fields["max_residual_deg"] = format(maxResidualDeg)
        return fields
    }
}

/// Robust heading and position initialization from bearing sightings without a compass.
/// Uses a weak GPS position prior when available (minimum 2 well-spread bearings), or solves full
/// bearing-only resection from at least 3 well-spread bearings when no position prior is available.
public enum BearingInitializer {
    /// Minimum circular angular span (degrees) across inlier bearing rays.
    public static let minimumAngularSpanDeg = 25.0
    /// Largest acceptable posterior heading uncertainty (1 sigma, degrees).
    public static let maximumHeadingSigmaDeg = 15.0
    /// Largest acceptable posterior position uncertainty (1 sigma, metres).
    public static let maximumPositionSigmaM = 50.0
    /// Per-bearing normalized angular residual gate (matches FilterConfig.compassGate = 10.8 -> sqrt ≈ 3.29).
    public static let maximumNormalizedResidual = 3.3
    /// Weakest position prior considered usable for 2-bearing initialization.
    public static let maximumPriorSigmaM = 50.0
    /// Minimum chi-square separation over the runner-up subset to unambiguously identify an outlier.
    public static let minimumOutlierDeltaChiSquare = 6.0

    private static let coarseGridSteps = 72
    private static let maximumSubsetSearchCount = 12
    private static let maximumLMIterations = 30

    private struct Evaluation {
        let cost: Double
        let information: [Double]
        let gradient: [Double]
        let maxNormalizedResidual: Double
        let maxResidualRad: Double
        let rayAngles: [Double]
        let allRangesValid: Bool
    }

    private struct Seed {
        let cost: Double
        let theta: Double
        let east: Double
        let north: Double
    }

    private struct SubsetFit {
        let consistent: Bool
        let goodGeometry: Bool
        let theta: Double
        let position: EN
        let covariance: [Double]?
        let sigmaThetaRad: Double
        let sigmaPosM: Double
        let angularSpanDeg: Double
        let chiSquare: Double
        let chiSquareLimit: Double
        let maxResidualDeg: Double
    }

    public static func solve(
        observations: [BearingObservation],
        referenceAR: ARPlanar = ARPlanar(x: 0, y: 0),
        prior: BearingPositionPrior? = nil
    ) -> BearingInitializationResult {
        let usablePrior: BearingPositionPrior?
        if let prior,
           [prior.position.e, prior.position.n, prior.sigma].allSatisfy(\.isFinite),
           prior.sigma > 0, prior.sigma <= maximumPriorSigmaM {
            usablePrior = prior
        } else {
            usablePrior = nil
        }
        let minimumRequired = usablePrior != nil ? 2 : 3
        guard referenceAR.x.isFinite, referenceAR.y.isFinite else {
            return BearingInitializationResult(
                status: .insufficientBearings, observationCount: 0, minimumRequired: minimumRequired,
                angularSpanDeg: nil, sigmaThetaDeg: nil, sigmaPosM: nil,
                chiSquare: nil, chiSquareLimit: nil, maxResidualDeg: nil,
                inlierIDs: [], outlierIDs: [], usedPrior: usablePrior != nil, solution: nil)
        }

        let calibrationObservations = observations.filter { !ControlPoint.isCheckPointID($0.id) }
        let valid = sanitizedObservations(calibrationObservations)
        guard valid.count >= minimumRequired else {
            let span: Double? = valid.count >= 2 ? angularSpanDegrees(valid.map(\.azimuthAR)) : nil
            return BearingInitializationResult(
                status: .insufficientBearings, observationCount: valid.count, minimumRequired: minimumRequired,
                angularSpanDeg: span, sigmaThetaDeg: nil, sigmaPosM: nil,
                chiSquare: nil, chiSquareLimit: nil, maxResidualDeg: nil,
                inlierIDs: [], outlierIDs: [], usedPrior: usablePrior != nil, solution: nil)
        }

        let full = fitSubset(valid, referenceAR: referenceAR, prior: usablePrior)
        if let full, full.consistent, full.goodGeometry, let cov = full.covariance {
            return initializedResult(
                fit: full, covariance: cov, referenceAR: referenceAR,
                observationCount: valid.count, minimumRequired: minimumRequired,
                inlierIDs: valid.map(\.id), outlierIDs: [], usedPrior: usablePrior != nil)
        }

        if valid.count > minimumRequired, valid.count <= maximumSubsetSearchCount {
            let maxDrops = min(2, valid.count - minimumRequired)
            for dropCount in 1...maxDrops {
                let subsets = subsetsRemoving(dropCount, from: valid)
                var candidates: [(fit: SubsetFit, covariance: [Double], inliers: [String], outliers: [String])] = []
                for entry in subsets {
                    guard let fit = fitSubset(entry.kept, referenceAR: referenceAR, prior: usablePrior),
                          fit.consistent, fit.goodGeometry, let cov = fit.covariance else { continue }
                    candidates.append((fit, cov, entry.kept.map(\.id), entry.dropped.map(\.id)))
                }
                if !candidates.isEmpty {
                    candidates.sort { $0.fit.chiSquare < $1.fit.chiSquare }
                    let best = candidates[0]
                    let decisive: Bool
                    if candidates.count == 1 {
                        decisive = true
                    } else {
                        let runnerUp = candidates[1]
                        decisive = runnerUp.fit.chiSquare - best.fit.chiSquare >= minimumOutlierDeltaChiSquare
                    }
                    if decisive {
                        return initializedResult(
                            fit: best.fit, covariance: best.covariance, referenceAR: referenceAR,
                            observationCount: valid.count, minimumRequired: minimumRequired,
                            inlierIDs: best.inliers, outlierIDs: best.outliers, usedPrior: usablePrior != nil)
                    }
                    return failedResult(
                        status: .inconsistent, fit: full, observationCount: valid.count,
                        minimumRequired: minimumRequired, rawSpan: angularSpanDegrees(valid.map(\.azimuthAR)),
                        usedPrior: usablePrior != nil)
                }
            }
        }

        let rawSpan = angularSpanDegrees(valid.map(\.azimuthAR))
        let failureStatus: BearingInitializationStatus
        if let full, full.consistent, !full.goodGeometry {
            failureStatus = .poorGeometry
        } else if rawSpan < minimumAngularSpanDeg, full == nil {
            failureStatus = .poorGeometry
        } else {
            failureStatus = .inconsistent
        }
        return failedResult(
            status: failureStatus, fit: full, observationCount: valid.count,
            minimumRequired: minimumRequired, rawSpan: rawSpan, usedPrior: usablePrior != nil)
    }

    private static func initializedResult(
        fit: SubsetFit, covariance: [Double], referenceAR: ARPlanar,
        observationCount: Int, minimumRequired: Int,
        inlierIDs: [String], outlierIDs: [String], usedPrior: Bool
    ) -> BearingInitializationResult {
        let offset = rotated(EN(e: referenceAR.x, n: referenceAR.y), fit.theta)
        let translation = EN(e: fit.position.e - offset.e, n: fit.position.n - offset.n)
        let alignment = Alignment(theta: fit.theta, t: translation)
        let sigmaThetaDeg = fit.sigmaThetaRad * 180.0 / Double.pi
        let solution = BearingInitializationSolution(
            alignment: alignment, userPosition: fit.position, referenceAR: referenceAR,
            covariance: covariance, sigmaThetaRad: fit.sigmaThetaRad, sigmaPosM: fit.sigmaPosM,
            angularSpanDeg: fit.angularSpanDeg, chiSquare: fit.chiSquare,
            chiSquareLimit: fit.chiSquareLimit, maxResidualDeg: fit.maxResidualDeg,
            inlierIDs: inlierIDs, outlierIDs: outlierIDs, usedPrior: usedPrior)
        return BearingInitializationResult(
            status: .initialized, observationCount: observationCount, minimumRequired: minimumRequired,
            angularSpanDeg: fit.angularSpanDeg, sigmaThetaDeg: sigmaThetaDeg, sigmaPosM: fit.sigmaPosM,
            chiSquare: fit.chiSquare, chiSquareLimit: fit.chiSquareLimit, maxResidualDeg: fit.maxResidualDeg,
            inlierIDs: inlierIDs, outlierIDs: outlierIDs, usedPrior: usedPrior, solution: solution)
    }

    private static func failedResult(
        status: BearingInitializationStatus, fit: SubsetFit?, observationCount: Int,
        minimumRequired: Int, rawSpan: Double, usedPrior: Bool
    ) -> BearingInitializationResult {
        let sigmaThetaDeg: Double? = fit.flatMap { value in
            value.sigmaThetaRad.isFinite ? value.sigmaThetaRad * 180.0 / Double.pi : nil
        }
        let sigmaPos: Double? = fit.flatMap { $0.sigmaPosM.isFinite ? $0.sigmaPosM : nil }
        return BearingInitializationResult(
            status: status, observationCount: observationCount, minimumRequired: minimumRequired,
            angularSpanDeg: fit?.angularSpanDeg ?? rawSpan,
            sigmaThetaDeg: sigmaThetaDeg, sigmaPosM: sigmaPos,
            chiSquare: fit?.chiSquare, chiSquareLimit: fit?.chiSquareLimit,
            maxResidualDeg: fit?.maxResidualDeg,
            inlierIDs: [], outlierIDs: [], usedPrior: usedPrior, solution: nil)
    }

    private static func sanitizedObservations(_ observations: [BearingObservation]) -> [BearingObservation] {
        var result: [BearingObservation] = []
        var indexByID: [String: Int] = [:]
        for observation in observations {
            let finite = [observation.target.e, observation.target.n, observation.azimuthAR,
                          observation.pointSigma, observation.aimSigmaRad, observation.userAR.x, observation.userAR.y].allSatisfy(\.isFinite)
            guard !observation.id.isEmpty, finite, observation.pointSigma > 0, observation.aimSigmaRad > 0 else { continue }
            if let existing = indexByID[observation.id] {
                result[existing] = observation
            } else {
                indexByID[observation.id] = result.count
                result.append(observation)
            }
        }
        return result
    }

    private static func subsetsRemoving(
        _ dropCount: Int, from items: [BearingObservation]
    ) -> [(kept: [BearingObservation], dropped: [BearingObservation])] {
        var subsets: [(kept: [BearingObservation], dropped: [BearingObservation])] = []
        let count = items.count
        if dropCount == 1 {
            for first in 0..<count {
                var kept: [BearingObservation] = []
                kept.reserveCapacity(count - 1)
                for index in 0..<count where index != first { kept.append(items[index]) }
                subsets.append((kept, [items[first]]))
            }
        } else if dropCount == 2 {
            for first in 0..<count {
                for second in (first + 1)..<count {
                    var kept: [BearingObservation] = []
                    kept.reserveCapacity(count - 2)
                    for index in 0..<count where index != first && index != second { kept.append(items[index]) }
                    subsets.append((kept, [items[first], items[second]]))
                }
            }
        }
        return subsets
    }

    private static func fitSubset(
        _ subset: [BearingObservation], referenceAR: ARPlanar, prior: BearingPositionPrior?
    ) -> SubsetFit? {
        let seeds = initialSeeds(subset, referenceAR: referenceAR, prior: prior)
        guard !seeds.isEmpty else { return nil }

        var bestEval: Evaluation?
        var bestTheta = 0.0
        var bestEast = 0.0
        var bestNorth = 0.0

        for seed in seeds {
            guard var current = evaluate(subset, referenceAR: referenceAR, prior: prior,
                                         theta: seed.theta, east: seed.east, north: seed.north) else { continue }
            var theta = seed.theta
            var east = seed.east
            var north = seed.north
            var damping = 1e-3

            for _ in 0..<maximumLMIterations {
                var damped = current.information
                damped[0] += damping * max(1.0, current.information[0])
                damped[4] += damping * max(1.0, current.information[4])
                damped[8] += damping * max(1.0, current.information[8])
                guard let step = solve3x3Cholesky(damped, rhs: current.gradient) else {
                    damping = min(1e9, damping * 5.0)
                    continue
                }
                let nextTheta = wrapped(theta + step[0])
                let nextEast = east + step[1]
                let nextNorth = north + step[2]
                if let candidate = evaluate(subset, referenceAR: referenceAR, prior: prior,
                                            theta: nextTheta, east: nextEast, north: nextNorth),
                   candidate.cost < current.cost {
                    theta = nextTheta
                    east = nextEast
                    north = nextNorth
                    current = candidate
                    damping = max(1e-9, damping * 0.3)
                    if abs(step[0]) < 1e-10 && hypot(step[1], step[2]) < 1e-8 { break }
                } else {
                    damping = min(1e9, damping * 5.0)
                }
            }

            let improved: Bool
            if let existing = bestEval {
                improved = current.cost < existing.cost
            } else {
                improved = true
            }
            if improved {
                bestEval = current
                bestTheta = theta
                bestEast = east
                bestNorth = north
            }
        }

        guard let finalEval = bestEval else { return nil }
        let degreesOfFreedom = subset.count + (prior != nil ? 2 : 0) - 3
        let chiLimit: Double = degreesOfFreedom >= 1 ? CalibrationCheck.chiSquareLimit(degrees: degreesOfFreedom) : 1.0
        let consistent = finalEval.maxNormalizedResidual <= maximumNormalizedResidual && finalEval.cost <= chiLimit
        let spanDeg = angularSpanDegrees(finalEval.rayAngles)
        let maxResidualDeg = finalEval.maxResidualRad * 180.0 / Double.pi

        guard let rawCovariance = invert3x3SPD(finalEval.information) else {
            return SubsetFit(
                consistent: consistent, goodGeometry: false, theta: bestTheta,
                position: EN(e: bestEast, n: bestNorth), covariance: nil,
                sigmaThetaRad: .infinity, sigmaPosM: .infinity, angularSpanDeg: spanDeg,
                chiSquare: finalEval.cost, chiSquareLimit: chiLimit, maxResidualDeg: maxResidualDeg)
        }

        let inflation: Double = degreesOfFreedom >= 1 ? max(1.0, finalEval.cost / Double(degreesOfFreedom)) : 1.0
        let inflated = rawCovariance.map { $0 * inflation }
        guard inflated.allSatisfy(\.isFinite), inflated[0] > 0, inflated[4] > 0, inflated[8] > 0 else {
            return SubsetFit(
                consistent: consistent, goodGeometry: false, theta: bestTheta,
                position: EN(e: bestEast, n: bestNorth), covariance: nil,
                sigmaThetaRad: .infinity, sigmaPosM: .infinity, angularSpanDeg: spanDeg,
                chiSquare: finalEval.cost, chiSquareLimit: chiLimit, maxResidualDeg: maxResidualDeg)
        }

        let sigmaThetaRad = sqrt(max(0.0, inflated[0]))
        let eastVar = inflated[4]
        let northVar = inflated[8]
        let crossCov = inflated[5]
        let sigmaPosM = sqrt(max(0.0, (eastVar + northVar + hypot(eastVar - northVar, 2.0 * crossCov)) / 2.0))
        let sigmaThetaDeg = sigmaThetaRad * 180.0 / Double.pi
        let goodGeometry = finalEval.allRangesValid
            && spanDeg >= minimumAngularSpanDeg
            && sigmaThetaDeg <= maximumHeadingSigmaDeg
            && sigmaPosM <= maximumPositionSigmaM

        return SubsetFit(
            consistent: consistent, goodGeometry: goodGeometry, theta: bestTheta,
            position: EN(e: bestEast, n: bestNorth), covariance: inflated,
            sigmaThetaRad: sigmaThetaRad, sigmaPosM: sigmaPosM, angularSpanDeg: spanDeg,
            chiSquare: finalEval.cost, chiSquareLimit: chiLimit, maxResidualDeg: maxResidualDeg)
    }

    private static func initialSeeds(
        _ subset: [BearingObservation], referenceAR: ARPlanar, prior: BearingPositionPrior?
    ) -> [Seed] {
        var chosen: [Seed] = []
        if let prior {
            var sumSin = 0.0
            var sumCos = 0.0
            for obs in subset {
                let dx = obs.target.e - prior.position.e
                let dy = obs.target.n - prior.position.n
                let dist = max(1.0, hypot(dx, dy))
                let impliedTheta = wrapped(atan2(dy, dx) - obs.azimuthAR)
                let sigma = hypot(obs.aimSigmaRad, atan(obs.pointSigma / dist))
                let weight = 1.0 / (sigma * sigma)
                sumSin += weight * sin(impliedTheta)
                sumCos += weight * cos(impliedTheta)
            }
            if hypot(sumSin, sumCos) > 1e-12 {
                let theta0 = atan2(sumSin, sumCos)
                if let ev = evaluate(subset, referenceAR: referenceAR, prior: prior,
                                     theta: theta0, east: prior.position.e, north: prior.position.n) {
                    chosen.append(Seed(cost: ev.cost, theta: theta0, east: prior.position.e, north: prior.position.n))
                }
            }
        }

        var grid: [Seed] = []
        grid.reserveCapacity(coarseGridSteps)
        let stepRad = 2.0 * Double.pi / Double(coarseGridSteps)
        for index in 0..<coarseGridSteps {
            let theta = -Double.pi + (Double(index) + 0.5) * stepRad
            guard var position = linearPosition(subset, referenceAR: referenceAR, prior: prior, theta: theta, estimate: nil) else {
                continue
            }
            if prior == nil,
               let refined = linearPosition(subset, referenceAR: referenceAR, prior: nil, theta: theta, estimate: position) {
                position = refined
            }
            if let ev = evaluate(subset, referenceAR: referenceAR, prior: prior,
                                 theta: theta, east: position.e, north: position.n) {
                grid.append(Seed(cost: ev.cost, theta: theta, east: position.e, north: position.n))
            }
        }

        grid.sort { $0.cost < $1.cost }
        let separationRad = 15.0 * Double.pi / 180.0
        for candidate in grid {
            let isDistinct = chosen.allSatisfy { abs(wrapped(candidate.theta - $0.theta)) > separationRad }
            if isDistinct { chosen.append(candidate) }
            if chosen.count >= 4 { break }
        }
        return chosen
    }

    private static func linearPosition(
        _ subset: [BearingObservation], referenceAR: ARPlanar, prior: BearingPositionPrior?,
        theta: Double, estimate: EN?
    ) -> EN? {
        var a00 = 0.0
        var a01 = 0.0
        var a11 = 0.0
        var b0 = 0.0
        var b1 = 0.0

        if let prior {
            let priorWeight = 1.0 / (prior.sigma * prior.sigma)
            a00 += priorWeight
            a11 += priorWeight
            b0 += priorWeight * prior.position.e
            b1 += priorWeight * prior.position.n
        }

        for obs in subset {
            let dq = EN(e: obs.userAR.x - referenceAR.x, n: obs.userAR.y - referenceAR.y)
            let shift = rotated(dq, theta)
            let pe = obs.target.e - shift.e
            let pn = obs.target.n - shift.n
            let phi = obs.azimuthAR + theta
            let nx = -sin(phi)
            let ny = cos(phi)
            let distanceEstimate: Double
            if let estimate {
                distanceEstimate = max(1.0, hypot(pe - estimate.e, pn - estimate.n))
            } else if let prior {
                distanceEstimate = max(1.0, hypot(pe - prior.position.e, pn - prior.position.n))
            } else {
                distanceEstimate = 50.0
            }
            let sigma = hypot(obs.aimSigmaRad, atan(obs.pointSigma / distanceEstimate))
            let weight = 1.0 / (distanceEstimate * distanceEstimate * sigma * sigma)
            let rhs = nx * pe + ny * pn
            a00 += weight * nx * nx
            a01 += weight * nx * ny
            a11 += weight * ny * ny
            b0 += weight * nx * rhs
            b1 += weight * ny * rhs
        }

        let det = a00 * a11 - a01 * a01
        guard det.isFinite, det > 1e-18 else { return nil }
        let east = (a11 * b0 - a01 * b1) / det
        let north = (a00 * b1 - a01 * b0) / det
        guard east.isFinite, north.isFinite else { return nil }
        return EN(e: east, n: north)
    }

    private static func evaluate(
        _ subset: [BearingObservation], referenceAR: ARPlanar, prior: BearingPositionPrior?,
        theta: Double, east: Double, north: Double
    ) -> Evaluation? {
        guard theta.isFinite, east.isFinite, north.isFinite else { return nil }
        var information = [Double](repeating: 0.0, count: 9)
        var gradient = [Double](repeating: 0.0, count: 3)
        var cost = 0.0
        var maxNormalized = 0.0
        var maxResidual = 0.0
        var rayAngles: [Double] = []
        rayAngles.reserveCapacity(subset.count)
        var allRangesValid = true

        for obs in subset {
            let dq = EN(e: obs.userAR.x - referenceAR.x, n: obs.userAR.y - referenceAR.y)
            let shift = rotated(dq, theta)
            let dx = obs.target.e - (east + shift.e)
            let dy = obs.target.n - (north + shift.n)
            let squaredRange = dx * dx + dy * dy
            let dist = sqrt(squaredRange)
            guard dist.isFinite, dist >= 0.25 else { return nil }
            if BearingSighting.angularSigma(pointSigma: obs.pointSigma, distance: dist, aimSigma: obs.aimSigmaRad) == nil {
                allRangesValid = false
            }
            let sigma = hypot(obs.aimSigmaRad, atan(obs.pointSigma / max(1.0, dist)))
            let phi = atan2(dy, dx)
            rayAngles.append(phi)
            let residual = wrapped(obs.azimuthAR - (phi - theta))
            let weight = 1.0 / (sigma * sigma)
            cost += weight * residual * residual
            let normalized = abs(residual) / sigma
            if normalized > maxNormalized { maxNormalized = normalized }
            if abs(residual) > maxResidual { maxResidual = abs(residual) }

            let j0 = -1.0 + (-dy * shift.n - dx * shift.e) / squaredRange
            let j1 = dy / squaredRange
            let j2 = -dx / squaredRange
            let jacobian: [Double] = [j0, j1, j2]
            for row in 0..<3 {
                gradient[row] += weight * jacobian[row] * residual
                for col in 0..<3 {
                    information[row * 3 + col] += weight * jacobian[row] * jacobian[col]
                }
            }
        }

        if let prior {
            let priorWeight = 1.0 / (prior.sigma * prior.sigma)
            let errorEast = prior.position.e - east
            let errorNorth = prior.position.n - north
            cost += priorWeight * (errorEast * errorEast + errorNorth * errorNorth)
            information[4] += priorWeight
            information[8] += priorWeight
            gradient[1] += priorWeight * errorEast
            gradient[2] += priorWeight * errorNorth
        }

        guard cost.isFinite, information.allSatisfy(\.isFinite), gradient.allSatisfy(\.isFinite) else { return nil }
        return Evaluation(
            cost: cost, information: information, gradient: gradient,
            maxNormalizedResidual: maxNormalized, maxResidualRad: maxResidual,
            rayAngles: rayAngles, allRangesValid: allRangesValid)
    }

    private static func angularSpanDegrees(_ angles: [Double]) -> Double {
        guard angles.count >= 2 else { return 0.0 }
        let twoPi = 2.0 * Double.pi
        var normalized: [Double] = []
        normalized.reserveCapacity(angles.count)
        for angle in angles {
            var value = angle.truncatingRemainder(dividingBy: twoPi)
            if value < 0 { value += twoPi }
            normalized.append(value)
        }
        normalized.sort()
        var maxGap = twoPi - (normalized[normalized.count - 1] - normalized[0])
        for index in 0..<(normalized.count - 1) {
            let gap = normalized[index + 1] - normalized[index]
            if gap > maxGap { maxGap = gap }
        }
        let spanRad = max(0.0, twoPi - maxGap)
        return spanRad * 180.0 / Double.pi
    }

    private static func solve3x3Cholesky(_ matrix: [Double], rhs: [Double]) -> [Double]? {
        let a00 = matrix[0]
        let a01 = matrix[1]
        let a02 = matrix[2]
        let a11 = matrix[4]
        let a12 = matrix[5]
        let a22 = matrix[8]
        guard a00.isFinite, a00 > 0 else { return nil }
        let l00 = sqrt(a00)
        let l10 = a01 / l00
        let l20 = a02 / l00
        let d11 = a11 - l10 * l10
        guard d11.isFinite, d11 > 0 else { return nil }
        let l11 = sqrt(d11)
        let l21 = (a12 - l20 * l10) / l11
        let d22 = a22 - l20 * l20 - l21 * l21
        guard d22.isFinite, d22 > 0 else { return nil }
        let l22 = sqrt(d22)

        let y0 = rhs[0] / l00
        let y1 = (rhs[1] - l10 * y0) / l11
        let y2 = (rhs[2] - l20 * y0 - l21 * y1) / l22
        let x2 = y2 / l22
        let x1 = (y1 - l21 * x2) / l11
        let x0 = (y0 - l10 * x1 - l20 * x2) / l00
        let solution = [x0, x1, x2]
        guard solution.allSatisfy(\.isFinite) else { return nil }
        return solution
    }

    private static func invert3x3SPD(_ matrix: [Double]) -> [Double]? {
        guard let c0 = solve3x3Cholesky(matrix, rhs: [1.0, 0.0, 0.0]),
              let c1 = solve3x3Cholesky(matrix, rhs: [0.0, 1.0, 0.0]),
              let c2 = solve3x3Cholesky(matrix, rhs: [0.0, 0.0, 1.0]) else { return nil }
        let m01 = 0.5 * (c0[1] + c1[0])
        let m02 = 0.5 * (c0[2] + c2[0])
        let m12 = 0.5 * (c1[2] + c2[1])
        let inverse = [
            c0[0], m01, m02,
            m01, c1[1], m12,
            m02, m12, c2[2]
        ]
        guard inverse.allSatisfy(\.isFinite), inverse[0] > 0, inverse[4] > 0, inverse[8] > 0 else { return nil }
        return inverse
    }
}
