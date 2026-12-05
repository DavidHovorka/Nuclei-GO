import Foundation

/// A horizontal sight line needs no ground intersection. Point uncertainty sets its useful minimum range.
public enum BearingSighting {
    public enum Precision: String, Sendable {
        case precise, coarse
    }

    /// Classifies the combined point and aiming sigma without changing measurement weighting.
    public static func precision(angularSigma: Double) -> Precision? {
        guard angularSigma.isFinite, angularSigma > 0 else { return nil }
        return angularSigma <= 2.0 * .pi / 180 ? .precise : .coarse
    }

    public static let maximumPointSigmaRad = 15.0 * .pi / 180
    public static let aimSigmaRad = 1.0 * .pi / 180

    public static func minimumDistance(pointSigma: Double) -> Double {
        guard pointSigma.isFinite, pointSigma > 0 else { return .infinity }
        return max(1, pointSigma / tan(maximumPointSigmaRad))
    }

    /// Measurement noise only. User position uncertainty belongs in the filter's bearing Jacobian, not here.
    public static func angularSigma(pointSigma: Double, distance: Double, aimSigma: Double = aimSigmaRad) -> Double? {
        guard aimSigma.isFinite, aimSigma > 0, distance.isFinite, distance >= minimumDistance(pointSigma: pointSigma) else { return nil }
        return hypot(aimSigma, atan(pointSigma / distance))
    }
}
