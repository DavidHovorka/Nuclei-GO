import Foundation

/// Which capture suits a ground control point better from where the user stands: a ground sample at the mark with
/// the camera crosshair ("Zaměřit"), or a bearing sight toward the mark ("Zamiř směr").
///
/// It is only a recommendation shown as a short text on the card. Both buttons stay available: an automatic switch
/// used to hide "Zaměřit" whenever GPS put the point beyond the ground range or after one missed ground capture,
/// and the point then stayed in bearing mode for the rest of the calibration (issue #100). Only a usable position
/// may recommend a bearing: a missing, stale or weak GPS fix can put the user tens of metres away from where they
/// stand (issue #80).
public enum PointCaptureMode: String, Equatable, Sendable {
    case ground, bearing

    /// Short hint on a card whose point is better sighted than sampled from here.
    public static let bearingHint = "Bod je daleko. Přibliž se, nebo zamiř směr."

    /// - Parameters:
    ///   - distance: horizontal distance from the user to the point in metres, nil when unknown.
    ///   - quality: quality of the position behind `distance` (`CalibrationSelection.quality`).
    ///   - accuracy: reported horizontal uncertainty of that position in metres, nil when unknown.
    ///   - pointSigma: one-sigma position error of the control point in metres.
    public static func recommended(distance: Double?, quality: CalibrationSelection.GPSQuality, accuracy: Double?,
                                   pointSigma: Double) -> PointCaptureMode {
        guard quality == .usable, let distance, distance.isFinite, distance >= 0 else { return .ground }
        // The point must be out of ground range even if the position errs toward it by its reported accuracy.
        let margin: Double = accuracy.flatMap { $0.isFinite && $0 > 0 ? $0 : nil } ?? 0
        let nearest: Double = max(0, distance - margin)
        if nearest > GroundSampling.maximumRange { return .bearing }
        let sightable: Bool = BearingSighting.angularSigma(pointSigma: pointSigma, distance: distance) != nil
        return nearest > GroundSampling.comfortableRange && sightable ? .bearing : .ground
    }
}
