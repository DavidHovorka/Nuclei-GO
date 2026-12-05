import Foundation

/// Ages control point samples by the AR distance walked since they were captured.
///
/// Visual-inertial odometry drifts with distance travelled, so a tap captured before a long walk no longer agrees
/// with the AR frame around the user. Its measurement sigma grows with that distance, which lets fresh re-sightings
/// of nearby points dominate the local fit instead of being averaged with drifted, older samples.
public enum ControlSampleAging {
    /// Assumed relative VIO drift: 2 cm of horizontal error per metre walked (2 %). ARKit typically drifts by
    /// 1 to 2 % of the distance travelled, and field tests saw 1 to 2 m after walking around the site.
    public static let driftPerMetre = 0.02
    /// Conservative uncertainty after tracking gaps: gamma saw metre-scale errors over an 80 m walk in the dark.
    /// This is a sigma model, not a measured correction or a claim of accuracy.
    public static let degradedDriftPerMetre = 0.05

    /// Measurement sigma of a sample captured `walkedSinceCapture` metres of tracked walking ago.
    /// Fresh samples (zero, negative or non-finite distance) keep their sigma exactly.
    public static func sigma(_ sigma: Double, walkedSinceCapture walked: Double,
                             driftPerMetre rate: Double = ControlSampleAging.driftPerMetre) -> Double {
        guard walked.isFinite, walked > 0 else { return sigma }
        let validRate: Double = rate.isFinite && rate >= 0 ? rate : driftPerMetre
        let drift = validRate * walked
        let aged = hypot(sigma, drift)
        return aged.isFinite ? aged : sigma
    }
}
