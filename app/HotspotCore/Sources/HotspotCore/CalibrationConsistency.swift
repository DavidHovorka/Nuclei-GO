import Foundation

/// One retained control point sample used by the consistency check.
public struct CalibrationSample: Sendable {
    public let id: String
    public let ar: ARPlanar
    public let map: EN
    /// Measurement sigma at capture time.
    public let sigma: Double
    /// Aging distance since capture; may include a conservative separation floor after initial tracking loss.
    public let walkedSinceCapture: Double
    /// Drift sigma per metre, with a larger model for an initial walk that crossed tracking loss.
    public let vioDriftPerMetre: Double
    public init(id: String, ar: ARPlanar, map: EN, sigma: Double, walkedSinceCapture: Double = 0,
                vioDriftPerMetre: Double = ControlSampleAging.driftPerMetre) {
        self.id = id; self.ar = ar; self.map = map; self.sigma = sigma
        self.walkedSinceCapture = walkedSinceCapture
        self.vioDriftPerMetre = vioDriftPerMetre
    }
    /// Sigma including the drift since capture (`ControlSampleAging`), used for fits and residual tests.
    public var agedSigma: Double {
        ControlSampleAging.sigma(sigma, walkedSinceCapture: walkedSinceCapture, driftPerMetre: vioDriftPerMetre)
    }
}

/// Decides whether a set of control point samples agrees with one rigid transform well enough to be applied.
/// A small fit residual alone never proves accuracy; this check only rejects sets that are clearly inconsistent
/// or too poorly spread to fix the rotation.
public struct CalibrationCheck: Equatable, Sendable {
    public enum Decision: String, Equatable, Sendable {
        /// Fewer than two samples: nothing to check.
        case insufficient
        case accepted
        /// The samples disagree with each other beyond their sigmas and the metre floor.
        case inconsistent
        /// The layout or the fit has no usable rotation information.
        case poorGeometry
    }

    public let decision: Decision
    /// The sample whose removal leaves a consistent set, when exactly one such sample exists.
    public let suspectID: String?
    /// An ambiguous pair to remeasure when three samples cannot identify one bad tap.
    public let suspectPairIDs: [String]
    public let residuals: [String: Double]
    /// Error of each sample predicted from a fit of the others (only with three or more samples).
    public let leaveOneOut: [String: Double]
    public let chiSquare: Double
    public let chiSquareLimit: Double
    /// Heading sigma from geometry and sample sigmas only, before any residual inflation.
    public let geometryHeadingSigmaDeg: Double
    /// Heading sigma of the fit, inflated by the residuals. When some samples are aged by walking, this is the
    /// capture-time layout inflated by the residuals. Bounded to 180 degrees and never used as a rejection gate.
    public let fitHeadingSigmaDeg: Double
    /// Longest distance between two sampled map points.
    public let baselineM: Double
    /// Largest measurement sigma among the checked samples, including any range inflation.
    public let maximumPointSigmaM: Double
    /// True when three or more points lie almost on one line, so a bad point may not be identifiable.
    public let nearCollinear: Bool
    /// Advisory only: the geometry exceeds the former 5 degree acceptance limit.
    public let geometryWeak: Bool

    public var isUsable: Bool { decision == .accepted || decision == .insufficient }

    /// Below this baseline, require the stronger `weakHeadingSigmaDeg` geometry threshold.
    /// Precisely measured short layouts can constrain rotation better than widely spaced OSM points.
    public static let minimumBaselineM = 4.0
    /// Geometry-only sanity limit. Consistent sets up to 20 degrees are applied and locked, even with weak
    /// geometry (issue #99). The former 5 degree gate is advisory through `geometryWeak`; fit sigma cannot reject.
    /// Collinear map points still constrain a planar rotation when their AR taps retain rotation information.
    public static let maximumHeadingSigmaDeg = 20.0
    public static let weakHeadingSigmaDeg = 5.0
    /// Beyond half a turn, a local linear heading sigma no longer conveys useful precision.
    public static let maximumFitHeadingSigmaDeg = 180.0
    /// Residual floor: real taps carry aim and tracking errors that the nominal sigmas understate.
    public static let minimumInconsistencyM = 1.0
    /// Smallest residual that may reject precise points: below the 1 m floor, three times the worst point sigma.
    public static let minimumPreciseInconsistencyM = 0.2

    /// Residual needed to call a set inconsistent. OSM-grade points keep the 1 m floor; precise points on short
    /// baselines (tape-measured or survey marks) are judged against their own sigma, so two taps made almost at
    /// the same spot cannot pass for points metres apart.
    static func inconsistencyThreshold(_ samples: [CalibrationSample]) -> Double {
        let worstSigma: Double = samples.map(\.sigma).max() ?? minimumInconsistencyM
        let scaled: Double = max(3 * worstSigma, minimumPreciseInconsistencyM)
        return min(minimumInconsistencyM, scaled)
    }
    /// Minor to major axis ratio of the point spread below which three or more points count as nearly collinear.
    public static let collinearRatio = 0.1

    public static func evaluate(_ samples: [CalibrationSample]) -> CalibrationCheck {
        let samples: [CalibrationSample] = samples.filter { !ControlPoint.isCheckPointID($0.id) }
        let maximumPointSigma = samples.map(\.sigma).max() ?? .infinity
        guard samples.count >= 2,
              let fit = try? RigidFit.solve(pairs: samples.map { ($0.ar, $0.map, $0.agedSigma) }) else {
            return CalibrationCheck(decision: samples.count >= 2 ? .poorGeometry : .insufficient, suspectID: nil,
                                    suspectPairIDs: [],
                                    residuals: [:], leaveOneOut: [:], chiSquare: 0, chiSquareLimit: 0,
                                    geometryHeadingSigmaDeg: .infinity, fitHeadingSigmaDeg: .infinity,
                                    baselineM: baseline(samples), maximumPointSigmaM: maximumPointSigma,
                                    nearCollinear: collinear(samples), geometryWeak: true)
        }
        var residuals: [String: Double] = [:]
        for (sample, residual) in zip(samples, fit.residuals) { residuals[sample.id] = residual }
        let chi = chiSquare(samples, residuals: fit.residuals)
        let limit = chiSquareLimit(degrees: 2 * samples.count - 3)
        var leaveOneOut: [String: Double] = [:]
        if samples.count >= 3 {
            for index in samples.indices {
                var others = samples
                let left = others.remove(at: index)
                guard let partial = try? RigidFit.solve(pairs: others.map { ($0.ar, $0.map, $0.agedSigma) }) else { continue }
                let predicted = partial.alignment.toMap(left.ar)
                leaveOneOut[left.id] = hypot(predicted.e - left.map.e, predicted.n - left.map.n)
            }
        }
        // Geometry and heading checks judge the point layout at capture sigmas. Aged sigmas only relax the
        // residual test: drift since an old tap is not evidence that a fresh tap is wrong.
        let geometrySigma = geometryHeadingSigma(samples) * 180 / .pi
        let isAged = samples.contains { $0.agedSigma > $0.sigma }
        let fitSigmaRad: Double = isAged ? layoutHeadingSigma(samples, chiSquare: chi) : fit.sigmaThetaRad
        // Nearly coincident AR taps can make the linearized sigma thousands of degrees. Preserve a bounded
        // diagnostic while the chi-square and metre floor, rather than this numerical artefact, decide consistency.
        let rawFitSigma: Double = fitSigmaRad * 180 / .pi
        let fitSigma: Double = rawFitSigma.isFinite ? min(maximumFitHeadingSigmaDeg, rawFitSigma) : maximumFitHeadingSigmaDeg
        let span = baseline(samples)
        let worst = max(fit.residuals.max() ?? 0, leaveOneOut.values.max() ?? 0)
        let inconsistent = chi > limit && worst > inconsistencyThreshold(samples)
        let decision: Decision
        let shortBaselineIsWeak = span < minimumBaselineM && !(geometrySigma <= weakHeadingSigmaDeg)
        if shortBaselineIsWeak || !(geometrySigma <= maximumHeadingSigmaDeg) {
            decision = .poorGeometry
        } else if inconsistent {
            decision = .inconsistent
        } else {
            decision = .accepted
        }
        let suspectID: String? = decision == .inconsistent ? suspect(samples) : nil
        let pairIDs: [String] = decision == .inconsistent && suspectID == nil ? suspectPair(samples) : []
        return CalibrationCheck(decision: decision, suspectID: suspectID, suspectPairIDs: pairIDs,
                                residuals: residuals, leaveOneOut: leaveOneOut, chiSquare: chi, chiSquareLimit: limit,
                                geometryHeadingSigmaDeg: geometrySigma, fitHeadingSigmaDeg: fitSigma,
                                baselineM: span, maximumPointSigmaM: maximumPointSigma,
                                nearCollinear: collinear(samples), geometryWeak: geometrySigma > weakHeadingSigmaDeg)
    }

    /// The unique sample whose removal leaves at least two samples that pass the residual test.
    private static func suspect(_ samples: [CalibrationSample]) -> String? {
        guard samples.count >= 3 else { return nil }
        let candidates = samples.indices.filter { index in
            var others = samples
            others.remove(at: index)
            guard let fit = try? RigidFit.solve(pairs: others.map { ($0.ar, $0.map, $0.agedSigma) }) else { return false }
            let consistent = chiSquare(others, residuals: fit.residuals) <= chiSquareLimit(degrees: 2 * others.count - 3)
                || (fit.residuals.max() ?? 0) <= inconsistencyThreshold(samples)
            return consistent
        }
        return candidates.count == 1 ? samples[candidates[0]].id : nil
    }

    /// With no unique leave-one-out culprit, name the most contradictory pair, without blaming either tap alone.
    /// Pair distance disagreement works even when coincident AR taps make the partial rigid fit unsolvable.
    private static func suspectPair(_ samples: [CalibrationSample]) -> [String] {
        guard samples.count == 3 else { return [] }
        var pairs: [(ids: [String], chi: Double)] = []
        for first in samples.indices {
            for second in samples.indices where second > first {
                let a = samples[first], b = samples[second]
                let mapDistance: Double = hypot(a.map.e - b.map.e, a.map.n - b.map.n)
                let arDistance: Double = hypot(a.ar.x - b.ar.x, a.ar.y - b.ar.y)
                let mismatch: Double = abs(mapDistance - arDistance)
                let variance: Double = a.agedSigma * a.agedSigma + b.agedSigma * b.agedSigma
                let chi: Double = mismatch * mismatch / variance
                // The largest residual of a weighted two-point fit.
                let largestVariance: Double = max(a.agedSigma * a.agedSigma, b.agedSigma * b.agedSigma)
                let worst: Double = mismatch * largestVariance / variance
                if chi.isFinite, chi > chiSquareLimit(degrees: 1), worst > inconsistencyThreshold(samples) {
                    pairs.append((ids: [a.id, b.id].sorted(), chi: chi))
                }
            }
        }
        pairs.sort { $0.chi > $1.chi }
        guard let strongest = pairs.first else { return [] }
        if pairs.count > 1, strongest.chi - pairs[1].chi <= 1e-9 * max(1, strongest.chi) { return [] }
        return strongest.ids
    }

    private static func chiSquare(_ samples: [CalibrationSample], residuals: [Double]) -> Double {
        zip(samples, residuals).reduce(0) { $0 + $1.1 * $1.1 / ($1.0.agedSigma * $1.0.agedSigma) }
    }

    /// Heading sigma of the AR layout weighted by capture sigmas, inflated like `RigidFit` by the residuals.
    private static func layoutHeadingSigma(_ samples: [CalibrationSample], chiSquare: Double) -> Double {
        let weights: [Double] = samples.map { 1 / ($0.sigma * $0.sigma) }
        let total: Double = weights.reduce(0, +)
        var center = EN(e: 0, n: 0)
        for (sample, weight) in zip(samples, weights) {
            center.e += sample.ar.x * weight / total; center.n += sample.ar.y * weight / total
        }
        var spread = 0.0
        for (sample, weight) in zip(samples, weights) {
            let de: Double = sample.ar.x - center.e
            let dn: Double = sample.ar.y - center.n
            spread += weight * (de * de + dn * dn)
        }
        let inflation: Double = max(1, chiSquare / Double(max(1, 2 * samples.count - 3)))
        return spread > 0 ? sqrt(inflation / spread) : .infinity
    }

    /// Wilson-Hilferty approximation of the 99.9 % chi-square quantile.
    static func chiSquareLimit(degrees: Int) -> Double {
        let k = Double(max(1, degrees))
        let term = 2 / (9 * k)
        return k * pow(1 - term + 3.09 * sqrt(term), 3)
    }

    private static func geometryHeadingSigma(_ samples: [CalibrationSample]) -> Double {
        let weights = samples.map { 1 / ($0.sigma * $0.sigma) }
        let total = weights.reduce(0, +)
        var center = EN(e: 0, n: 0)
        for (sample, weight) in zip(samples, weights) {
            center.e += sample.map.e * weight / total; center.n += sample.map.n * weight / total
        }
        let spread = zip(samples, weights).reduce(0) { sum, pair in
            let de = pair.0.map.e - center.e, dn = pair.0.map.n - center.n
            return sum + pair.1 * (de * de + dn * dn)
        }
        return spread > 0 ? sqrt(1 / spread) : .infinity
    }

    private static func baseline(_ samples: [CalibrationSample]) -> Double {
        var longest = 0.0
        for first in samples.indices {
            for second in samples.indices where second > first {
                longest = max(longest, hypot(samples[first].map.e - samples[second].map.e,
                                             samples[first].map.n - samples[second].map.n))
            }
        }
        return longest
    }

    private static func collinear(_ samples: [CalibrationSample]) -> Bool {
        guard samples.count >= 3 else { return false }
        let count = Double(samples.count)
        let me = samples.reduce(0) { $0 + $1.map.e } / count
        let mn = samples.reduce(0) { $0 + $1.map.n } / count
        var see = 0.0, snn = 0.0, sen = 0.0
        for sample in samples {
            let de = sample.map.e - me, dn = sample.map.n - mn
            see += de * de; snn += dn * dn; sen += de * dn
        }
        let mean = (see + snn) / 2
        let radius = hypot((see - snn) / 2, sen)
        let major = mean + radius, minor = max(0, mean - radius)
        guard major > 0 else { return true }
        return sqrt(minor / major) < collinearRatio
    }
}
