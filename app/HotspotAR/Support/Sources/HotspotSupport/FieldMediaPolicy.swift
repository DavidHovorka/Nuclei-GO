import Foundation

/// Decides when the field app saves an AR screenshot or a short screen clip next to the diagnostics log.
///
/// The policy is pure and clock-injected so its thresholds are unit tested without a device. Event names
/// and field keys match the `Documents/Diagnostics` JSONL events written by the app.
public struct FieldMediaPolicy: Sendable {
    public enum Action: Equatable, Sendable {
        case snapshot(reason: String)
        case clip(reason: String)
    }

    /// Events that may trigger media. Everything else is ignored before it reaches the main actor.
    public static let relevantEvents: Set<String> = [
        "capture_result", "bearing_sighting", "calibration_check", "alignment_update",
        "user_error", "overlay_snap", "ar_tracking",
    ]

    public var periodicSnapshotInterval: Double = 20
    public var periodicClipInterval: Double = 300
    public var minimumSnapshotSpacing: Double = 3
    public var minimumClipSpacing: Double = 45
    /// Alignment changes from this size up are the first GPS fix moving the zero frame, not visible drift.
    public var initializationJump: Double = 1000
    public var visibleJump: Double = 0.5
    public var clipJump: Double = 1.0

    private var lastSnapshot = -Double.infinity
    private var lastClip = -Double.infinity

    public init() {}

    public static func isRelevant(_ event: String) -> Bool { relevantEvents.contains(event) }

    /// Media for one diagnostics event, after spacing limits. `now` is a monotonic time in seconds.
    public mutating func decide(event: String, fields: [String: String], now: Double) -> [Action] {
        let wanted = Self.classify(event: event, fields: fields, policy: self)
        var actions: [Action] = []
        if let reason = wanted.snapshot, now - lastSnapshot >= minimumSnapshotSpacing {
            lastSnapshot = now
            actions.append(.snapshot(reason: reason))
        }
        if let reason = wanted.clip, now - lastClip >= minimumClipSpacing {
            lastClip = now
            actions.append(.clip(reason: reason))
        }
        return actions
    }

    /// Periodic media while the live AR session runs, so quiet stretches are covered too.
    public mutating func tick(now: Double) -> [Action] {
        var actions: [Action] = []
        if now - lastSnapshot >= periodicSnapshotInterval {
            lastSnapshot = now
            actions.append(.snapshot(reason: "periodic"))
        }
        if now - lastClip >= periodicClipInterval {
            lastClip = now
            actions.append(.clip(reason: "periodic"))
        }
        return actions
    }

    /// Starts the periodic clock at session start: the first snapshot follows one interval later and
    /// the first clip after `firstClipDelay`, so every session has an early clip of its start.
    public mutating func reset(now: Double, firstClipDelay: Double = 60) {
        lastSnapshot = now
        lastClip = now - periodicClipInterval + firstClipDelay
    }

    static func classify(event: String, fields: [String: String],
                         policy: FieldMediaPolicy) -> (snapshot: String?, clip: String?) {
        switch event {
        case "capture_result":
            let outcome = fields["outcome"] ?? "unknown"
            return ("capture_\(outcome)", outcome == "accepted" ? nil : "capture_\(outcome)")
        case "bearing_sighting":
            let accepted = fields["accepted"] == "true"
            return (accepted ? "sighting_accepted" : "sighting_rejected", accepted ? nil : "sighting_rejected")
        case "calibration_check":
            let decision = fields["decision"] ?? "unknown"
            let usable = decision == "accepted" || decision == "insufficient"
            return ("calibration_\(decision)", usable ? nil : "calibration_\(decision)")
        case "alignment_update":
            guard let shift = fields["delta_position_at_user_m"].flatMap(Double.init), shift.isFinite,
                  shift >= policy.visibleJump, shift < policy.initializationJump else { return (nil, nil) }
            let trigger = fields["trigger"] ?? "unknown"
            // Before a control-point lock the overlay follows GPS by design and moves every few seconds,
            // so GPS steps are covered by the periodic media instead of one snapshot each.
            if trigger.hasPrefix("gps"), fields["control_point_locked"] != "true" { return (nil, nil) }
            return ("jump_\(trigger)", shift >= policy.clipJump ? "jump_\(trigger)" : nil)
        case "user_error":
            return ("user_error", "user_error")
        case "overlay_snap":
            return ("overlay_snap", nil)
        case "ar_tracking":
            return fields["state"] == "normal" ? (nil, nil) : ("tracking_\(fields["state"] ?? "unknown")", nil)
        default:
            return (nil, nil)
        }
    }
}
