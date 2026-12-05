import Foundation

/// Observed horizontal travel in one AR world. Recreate this state whenever that world resets.
/// Tracking gaps break the distance chain: a recovered pose may have jumped rather than been walked to.
public struct DriftGuidance: Sendable {
    public private(set) var cumulativeDistance = 0.0
    public private(set) var distanceSinceControl = 0.0
    public private(set) var recoveredTracking = false
    private var previousPosition: ARPlanar?
    private var lastTimestamp = -Double.infinity
    private var hadNormalTracking = false
    private var trackingWasLost = false
    // Live poses arrive at about 10 Hz. Allow brief stalls and handheld motion, but do not bridge
    // missing callbacks or count an implausibly fast relocalization as walked distance.
    private static let maximumPoseInterval = 1.0
    private static let maximumObservedSpeed = 5.0

    public init() {}

    public mutating func observe(position: ARPlanar, timestamp: Double, trackingNormal: Bool) {
        guard timestamp.isFinite, timestamp > lastTimestamp,
              position.x.isFinite, position.y.isFinite else { return }
        let elapsed = timestamp - lastTimestamp
        lastTimestamp = timestamp
        guard trackingNormal else {
            trackingUnavailable()
            return
        }
        if trackingWasLost { recoveredTracking = true }
        if let previousPosition {
            let distance = hypot(position.x - previousPosition.x, position.y - previousPosition.y)
            if elapsed <= Self.maximumPoseInterval, distance.isFinite,
               distance <= Self.maximumObservedSpeed * elapsed {
                cumulativeDistance += distance
                distanceSinceControl += distance
            } else {
                recoveredTracking = true
            }
        }
        previousPosition = position
        hadNormalTracking = true
        trackingWasLost = false
    }

    public mutating func trackingUnavailable() {
        previousPosition = nil
        if hadNormalTracking { trackingWasLost = true }
    }

    /// Call only for an accepted ground capture, never for bearings or rejected fits.
    public mutating func acceptControlCapture() {
        distanceSinceControl = 0
        recoveredTracking = false
    }

    public func shouldRecommendCapture(positionSigma: Double, calibrated: Bool) -> Bool {
        guard calibrated else { return false }
        return recoveredTracking || distanceSinceControl >= 30
            || (positionSigma.isFinite && positionSigma >= 0.5)
    }
}

/// Actual 3D spread around the same component-wise median used by ground capture.
public struct GroundCaptureSummary: Sendable {
    public let count: Int
    public let maximumDeviation: Double?

    public init(samples: [SIMD3<Double>]) {
        count = samples.count
        guard !samples.isEmpty, samples.allSatisfy({ $0.x.isFinite && $0.y.isFinite && $0.z.isFinite }) else {
            maximumDeviation = nil
            return
        }
        let middle = samples.count / 2
        let medianX: Double = samples.map(\.x).sorted()[middle]
        let medianY: Double = samples.map(\.y).sorted()[middle]
        let medianZ: Double = samples.map(\.z).sorted()[middle]
        let median = SIMD3<Double>(medianX, medianY, medianZ)
        maximumDeviation = samples.map { sample in
            let delta = sample - median
            return hypot(hypot(delta.x, delta.y), delta.z)
        }.max()
    }
}
