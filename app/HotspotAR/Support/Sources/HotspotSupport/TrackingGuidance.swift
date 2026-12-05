import Foundation

/// Short Czech instruction for AR tracking that is not normal, chosen by the reason ARKit reports.
/// Capture stays blocked while tracking is not normal; this only explains why and what to do.
public enum TrackingGuidance {
    /// ARKit's `ARCamera.TrackingState.Reason`, as a stable string for diagnostics and tests.
    public enum Reason: String, Sendable, CaseIterable {
        case insufficientFeatures = "insufficient_features"
        case excessiveMotion = "excessive_motion"
        case initializing
        case relocalizing
        case unknown
    }

    public static let insufficientFeaturesText = "Málo detailů. Posviť na zem a pomalu pohni iPadem."
    public static let excessiveMotionText = "Moc rychlý pohyb. Pohybuj iPadem pomaleji."
    public static let initializingText = "AR se spouští. Pomalu pohni iPadem nad zemí."
    public static let relocalizingText = "AR hledá polohu. Namiř na místo před přerušením."
    public static let unavailableText = "AR zatím nesleduje. Namiř na zem a chvíli počkej."
    public static let limitedText = "Sledování je omezené. Pomalu pohni iPadem nad zemí."

    /// Nil for normal tracking. `tracking` is "normal", "limited" or "unavailable"; `reason` is a `Reason` raw value
    /// or nil (for example in a replayed recording, which stores only the state).
    public static func text(tracking: String, reason: String?) -> String? {
        switch tracking {
        case "normal": return nil
        case "limited": break
        default: return unavailableText
        }
        switch reason.flatMap(Reason.init(rawValue:)) {
        case .insufficientFeatures: return insufficientFeaturesText
        case .excessiveMotion: return excessiveMotionText
        case .initializing: return initializingText
        case .relocalizing: return relocalizingText
        case .unknown, nil: return limitedText
        }
    }
}
