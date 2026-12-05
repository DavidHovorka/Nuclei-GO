import Foundation

/// A timed GPS warm-up recommendation, independent of point calibration and the alignment filter.
/// Elapsed time never certifies absolute position accuracy.
public struct GPSPreparation: Sendable {
    public static let duration = 20.0
    public static let maximumFixAge = 3.0
    public static let usefulAccuracy = 10.0

    public enum Access: Equatable, Sendable {
        case inactive, waitingForPermission, denied, reducedAccuracy, precise
    }

    public enum Phase: Equatable, Sendable {
        case inactive, waitingForPermission, denied, reducedAccuracy, waitingForFix
        case warmingUp(remainingSeconds: Int)
        case settled, poorAccuracy
    }

    public struct Snapshot: Equatable, Sendable {
        public let phase: Phase
        /// Rounded up to whole metres to avoid publishing insignificant changes in the UI.
        public let accuracy: Double?

        public init(phase: Phase, accuracy: Double? = nil) {
            self.phase = phase
            self.accuracy = accuracy
        }
    }

    private var access = Access.inactive
    private var startedAt: TimeInterval?
    private var lastFix: (time: TimeInterval, accuracy: Double)?

    public init() {}

    public mutating func setAccess(_ access: Access) {
        guard self.access != access else { return }
        self.access = access
        startedAt = nil
        lastFix = nil
    }

    public mutating func receiveFix(accuracy: Double, timestamp: TimeInterval, now: TimeInterval) {
        guard access == .precise, accuracy.isFinite, accuracy > 0,
              timestamp.isFinite, now.isFinite, timestamp <= now,
              now - timestamp <= Self.maximumFixAge,
              lastFix.map({ timestamp > $0.time }) ?? true else { return }
        if lastFix.map({ now - $0.time > Self.maximumFixAge }) ?? true {
            startedAt = now
        }
        lastFix = (timestamp, accuracy)
    }

    /// Uses monotonic time. Losing fresh fixes or location access starts the recommendation over.
    public mutating func snapshot(at now: TimeInterval) -> Snapshot {
        switch access {
        case .inactive: return Snapshot(phase: .inactive, accuracy: nil)
        case .waitingForPermission: return Snapshot(phase: .waitingForPermission, accuracy: nil)
        case .denied: return Snapshot(phase: .denied, accuracy: nil)
        case .reducedAccuracy: return Snapshot(phase: .reducedAccuracy, accuracy: nil)
        case .precise: break
        }
        guard now.isFinite, let lastFix, let startedAt, now >= startedAt,
              now >= lastFix.time, now - lastFix.time <= Self.maximumFixAge else {
            self.startedAt = nil
            self.lastFix = nil
            return Snapshot(phase: .waitingForFix, accuracy: nil)
        }
        let accuracy = ceil(lastFix.accuracy)
        let elapsed = now - startedAt
        if elapsed < Self.duration {
            return Snapshot(phase: .warmingUp(remainingSeconds: Int(ceil(Self.duration - elapsed))), accuracy: accuracy)
        }
        return Snapshot(phase: lastFix.accuracy <= Self.usefulAccuracy ? .settled : .poorAccuracy, accuracy: accuracy)
    }
}
