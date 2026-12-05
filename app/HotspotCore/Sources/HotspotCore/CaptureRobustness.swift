import Foundation

/// Where a ground capture sample came from, in order of preference for one capture attempt.
public enum CaptureSource: String, CaseIterable, Sendable, Comparable {
    /// LiDAR scene depth at the crosshair (only while "LiDAR při zaměření" is on).
    case depth
    /// Raycast hit on the observed geometry of a detected plane.
    case planeExisting = "plane_existing"
    /// Raycast hit on a detected plane extended beyond its observed geometry.
    case planeInfinite = "plane_infinite"
    /// Raycast hit on a plane that ARKit only estimates.
    case planeEstimated = "plane_estimated"

    private var rank: Int { Self.allCases.firstIndex(of: self) ?? Self.allCases.count }

    public static func < (lhs: CaptureSource, rhs: CaptureSource) -> Bool { lhs.rank < rhs.rank }

    /// True for hits on an extrapolated or estimated plane, which are unreliable at grazing angles.
    public var isExtrapolated: Bool { self == .planeInfinite || self == .planeEstimated }
}

/// Geometry gates for one ground hit.
public enum CaptureGeometry {
    /// Extrapolated plane hits flatter than this (degrees between the ray and the ground) are rejected.
    public static let minimumIncidenceDegrees = 20.0
    /// Extrapolated plane hits farther than this (metres from the camera) are rejected.
    public static let maximumExtrapolatedRange = 6.0
    /// Short instruction when hits were rejected because the view was too flat or too far.
    public static let grazingText = "Přibliž se a namiř víc dolů."

    /// Angle in degrees between the camera ray and the horizontal ground, from the hit's range and its height
    /// below the camera (`verticalOffset` is negative below the camera). Nil for invalid geometry.
    public static func incidenceDegrees(range: Double, verticalOffset: Double) -> Double? {
        guard range.isFinite, verticalOffset.isFinite, range > 0, verticalOffset < 0 else { return nil }
        let ratio: Double = min(1, -verticalOffset / range)
        return asin(ratio) * 180 / .pi
    }

    /// Whether a hit is usable for a capture. Observed geometry and LiDAR depth only need the general ground check;
    /// extrapolated planes must also be close and steep enough, because a small tilt error moves a far, flat hit
    /// by metres.
    public static func accepts(source: CaptureSource, range: Double, verticalOffset: Double) -> Bool {
        guard GroundSampling.acceptsHit(range: range, verticalOffset: verticalOffset) else { return false }
        guard source.isExtrapolated else { return true }
        guard let incidence = incidenceDegrees(range: range, verticalOffset: verticalOffset) else { return false }
        return range <= maximumExtrapolatedRange && incidence >= minimumIncidenceDegrees
    }
}

/// Picks one source for all samples of a capture attempt, so the median never mixes surfaces.
public enum CaptureSourceSelection {
    /// The most preferred source with at least `minimumCount` samples, or nil when none has enough.
    public static func choose(counts: [CaptureSource: Int], minimumCount: Int) -> CaptureSource? {
        CaptureSource.allCases.first { (counts[$0] ?? 0) >= minimumCount }
    }
}

/// Measurement uncertainty of a ground capture, on top of the catalogue sigma of the point.
public enum CaptureSigma {
    /// Aiming and surface error of one source at `range` metres, before the observed spread.
    public static func sourceSigma(_ source: CaptureSource, range: Double) -> Double {
        let distance: Double = range.isFinite ? max(0, range) : GroundSampling.maximumRange
        switch source {
        case .depth: return 0.03
        case .planeExisting: return 0.05
        case .planeInfinite: return 0.05 + 0.03 * distance
        case .planeEstimated: return 0.10 + 0.03 * distance
        }
    }

    /// RMS horizontal deviation of the samples from their median. The samples of one attempt are taken within a
    /// second from one stance and are strongly correlated, so the spread is not divided by the square root of the
    /// sample count.
    public static func spreadSigma(deviations: [Double]) -> Double {
        let finite: [Double] = deviations.filter(\.isFinite)
        guard !finite.isEmpty else { return 0 }
        let sumOfSquares: Double = finite.reduce(0) { $0 + $1 * $1 }
        return (sumOfSquares / Double(finite.count)).squareRoot()
    }

    /// Capture component: source, distance (beyond `GroundSampling.comfortableRange`) and observed spread.
    public static func capture(source: CaptureSource, range: Double, deviations: [Double]) -> Double {
        let sourcePart: Double = sourceSigma(source, range: range)
        let rangePart: Double = GroundSampling.rangeSigma(range)
        let spreadPart: Double = spreadSigma(deviations: deviations)
        let sum: Double = sourcePart * sourcePart + rangePart * rangePart + spreadPart * spreadPart
        return sum.squareRoot()
    }
}

extension GroundSampling {
    /// Measurement sigma of a sample whose capture component is known: the catalogue sigma (never below 10 cm)
    /// combined with it. Without a capture component the range-only sigma of older recordings is used.
    public static func sigma(pointSigma: Double, range: Double, captureSigma: Double?) -> Double {
        guard let captureSigma, captureSigma.isFinite, captureSigma >= 0 else {
            return sigma(pointSigma: pointSigma, range: range)
        }
        return hypot(max(0.1, pointSigma), captureSigma)
    }
}
