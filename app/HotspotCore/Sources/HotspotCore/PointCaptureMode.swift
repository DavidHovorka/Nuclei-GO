import Foundation

/// How the card of a ground control point captures it: a ground sample at the mark with the camera crosshair
/// ("Zaměřit"), or a bearing sight toward the mark ("Zamiř").
///
/// Only a usable position may turn a ground capture into a bearing. A missing, stale or weak GPS fix can put the
/// user tens or hundreds of metres away from where they stand, so trusting it used to turn every "Zaměřit" into a
/// bearing sight. Without a compass, bearings only buffer until two or three of them from different directions
/// initialize the heading, and a second tap on the same point reports that the bearing is already recorded: the
/// user could not start the calibration at all with weak GPS (issue #80). Calibration from two ground samples needs
/// no GPS, so ground capture is the default; a ground capture that misses still falls back to a bearing
/// (`groundFailed`).
public enum PointCaptureMode: String, Equatable, Sendable {
    case ground, bearing

    /// - Parameters:
    ///   - distance: horizontal distance from the user to the point in metres, nil when unknown.
    ///   - quality: quality of the position behind `distance` (`CalibrationSelection.quality`).
    ///   - accuracy: reported horizontal uncertainty of that position in metres, nil when unknown.
    ///   - pointSigma: one-sigma position error of the control point in metres.
    ///   - groundFailed: the last ground capture of this point missed or was unstable.
    public static func decide(distance: Double?, quality: CalibrationSelection.GPSQuality, accuracy: Double?,
                              pointSigma: Double, groundFailed: Bool) -> PointCaptureMode {
        if groundFailed { return .bearing }
        guard quality == .usable, let distance, distance.isFinite, distance >= 0 else { return .ground }
        // The point must be out of ground range even if the position errs toward it by its reported accuracy.
        let margin: Double = accuracy.flatMap { $0.isFinite && $0 > 0 ? $0 : nil } ?? 0
        let nearest: Double = max(0, distance - margin)
        if nearest > GroundSampling.maximumRange { return .bearing }
        let sightable: Bool = BearingSighting.angularSigma(pointSigma: pointSigma, distance: distance) != nil
        return nearest > GroundSampling.comfortableRange && sightable ? .bearing : .ground
    }
}
