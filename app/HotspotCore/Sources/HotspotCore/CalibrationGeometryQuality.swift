import Foundation

/// Advisory geometry quality, separate from fit consistency and measured field accuracy.
public struct CalibrationGeometryQuality: Equatable, Sendable {
    public enum Grade: String, Equatable, Sendable {
        case good
        case weak
        case insufficient
    }

    public let grade: Grade
    public let workingDistanceM: Double
    /// Small-angle heading contribution plus the largest sample sigma. Not a fit covariance or accuracy bound.
    public let predictedHorizontalErrorM: Double
    /// Collinearity also lowers the grade because it limits bad-point identification even with a long baseline.
    public let nearCollinear: Bool

    public static let defaultWorkingDistanceM = 50.0
    public static let goodHeadingSigmaDeg = 0.5
    public static let weakHeadingSigmaDeg = 2.0
    public static let goodHorizontalErrorM = 1.0
    public static let weakHorizontalErrorM = 3.0

    /// Reuses the check's geometry-only sigma without solving or changing the accepted calibration.
    /// Both angle and projected error must meet a grade's limits; a large point sigma cannot be hidden by a long baseline.
    public static func evaluate(_ check: CalibrationCheck,
                                workingDistanceM: Double = CalibrationGeometryQuality.defaultWorkingDistanceM) -> CalibrationGeometryQuality {
        let headingSigma: Double = check.geometryHeadingSigmaDeg
        let pointSigma: Double = check.maximumPointSigmaM
        let valid = workingDistanceM.isFinite && workingDistanceM >= 0
            && headingSigma.isFinite && headingSigma >= 0 && pointSigma.isFinite && pointSigma > 0
        let headingError: Double = workingDistanceM * (headingSigma * Double.pi / 180)
        let predictedError: Double = valid ? headingError + pointSigma : .infinity
        var grade: Grade
        if !valid || !predictedError.isFinite || check.baselineM < CalibrationCheck.minimumBaselineM {
            grade = .insufficient
        } else if headingSigma <= goodHeadingSigmaDeg && predictedError <= goodHorizontalErrorM {
            grade = .good
        } else if headingSigma <= weakHeadingSigmaDeg && predictedError <= weakHorizontalErrorM {
            grade = .weak
        } else {
            grade = .insufficient
        }
        if check.nearCollinear {
            switch grade {
            case .good: grade = .weak
            case .weak, .insufficient: grade = .insufficient
            }
        }
        return CalibrationGeometryQuality(grade: grade, workingDistanceM: workingDistanceM,
                                          predictedHorizontalErrorM: predictedError, nearCollinear: check.nearCollinear)
    }
}
