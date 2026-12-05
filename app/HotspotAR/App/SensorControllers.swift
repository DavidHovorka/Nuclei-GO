import ARKit
import Combine
import CoreLocation
import CoreVideo
import HotspotCore
import HotspotSupport
import RealityKit
import UIKit

struct PoseSample {
    let timestamp: Double
    let position: SIMD3<Float>
    let headingYaw: Double?
    let tracking: String
    /// `TrackingGuidance.Reason` raw value while tracking is limited, otherwise nil.
    var trackingReason: String? = nil
}

@MainActor
final class ARSessionController: NSObject, @preconcurrency ARSessionDelegate {
    let view = ARView(frame: .zero, cameraMode: .ar, automaticallyConfigureSession: false)
    var onPose: ((PoseSample) -> Void)?
    var onFailure: ((String) -> Void)?
    var onInterruption: (() -> Void)?
    var onReset: ((Bool) -> Void)?
    var shouldResumeAfterInterruption: (() -> Bool)?
    private var lastTimestamp = -Double.infinity
    private var minimumTimestamp = -Double.infinity
    private var interrupted = false
    private var running = false
    private var lastTrackingDetail = ""
    private var lastMapping = ""
    private(set) var lastRaycastSource = "none"

    private var depthCaptureID: UUID?
    private var depthStartedAt: Double?
    private var lastDepthTimestamp = -Double.infinity
    private var depthUnavailableReason = "unsupported"
    private var depthSampleCount = 0
    private var depthHitCount = 0
    private var depthFractionSum = 0.0
    private var depthConfidenceSum = 0.0
    private var depthDistanceSum = 0.0
    private var depthDistanceCount = 0
    private var depthFallbackReasons = Set<String>()

    private struct DepthSample {
        var hit: SIMD3<Float>?
        var fraction = 0.0
        var confidence = 0.0
        var distance: Double?
        let reason: String
    }

    override init() {
        super.init()
        view.session.delegateQueue = .main
        view.session.delegate = self
        view.environment.background = .cameraFeed()
    }

    func start(reset: Bool = false, clearCalibration: Bool = false) {
        cancelGroundCapture(reason: "session_start")
        guard ARWorldTrackingConfiguration.isSupported else {
            running = false
            onFailure?("World tracking is unavailable on this device. Use replay instead.")
            return
        }
        let configuration = ARWorldTrackingConfiguration()
        configuration.worldAlignment = .gravity
        configuration.planeDetection = [.horizontal]
        // Mesh reconstruction stays off. Scene depth is enabled only inside an opted-in ground capture.
        running = true
        interrupted = false
        if reset {
            minimumTimestamp = ProcessInfo.processInfo.systemUptime
            lastTimestamp = -.infinity
            lastTrackingDetail = ""
            lastMapping = ""
            onReset?(clearCalibration)
        }
        FieldDiagnostics.log.record("ar_session_lifecycle", ["action": "run", "reset_tracking": String(reset),
            "preserved_world": String(!reset)])
        view.session.run(configuration, options: reset ? [.resetTracking, .removeExistingAnchors] : [])
    }

    func pause() {
        cancelGroundCapture(reason: "session_pause")
        running = false
        interrupted = false
        FieldDiagnostics.log.record("ar_session_lifecycle", ["action": "pause", "preserved_world": "true"])
        view.session.pause()
    }

    func session(_ session: ARSession, didUpdate frame: ARFrame) {
        guard running, !interrupted, frame.timestamp >= minimumTimestamp, frame.timestamp - lastTimestamp >= 0.1 else { return }
        lastTimestamp = frame.timestamp
        let transform = frame.camera.transform
        let top = transform.columns.1
        let horizontalLength = hypot(top.x, top.z)
        let yaw = horizontalLength > 0.25 ? atan2(-Double(top.x), -Double(top.z)) : nil
        let tracking: String
        var reason: TrackingGuidance.Reason?
        switch frame.camera.trackingState {
        case .normal: tracking = "normal"
        case .notAvailable: tracking = "unavailable"
        case let .limited(limit):
            tracking = "limited"
            reason = Self.reason(limit)
        }
        let detail = String(describing: frame.camera.trackingState)
        if detail != lastTrackingDetail {
            lastTrackingDetail = detail
            let shown: String = TrackingGuidance.text(tracking: tracking, reason: reason?.rawValue) ?? ""
            FieldDiagnostics.log.record("ar_tracking", ["state": tracking, "reason": detail,
                                                        "reason_code": reason?.rawValue ?? "", "shown_text": shown])
        }
        let mapping = String(describing: frame.worldMappingStatus)
        if mapping != lastMapping {
            lastMapping = mapping
            FieldDiagnostics.log.record("world_mapping", ["status": mapping])
        }
        onPose?(PoseSample(timestamp: frame.timestamp, position: SIMD3(transform.columns.3.x, transform.columns.3.y, transform.columns.3.z), headingYaw: yaw, tracking: tracking, trackingReason: reason?.rawValue))
    }

    private static func reason(_ limit: ARCamera.TrackingState.Reason) -> TrackingGuidance.Reason {
        switch limit {
        case .insufficientFeatures: return .insufficientFeatures
        case .excessiveMotion: return .excessiveMotion
        case .initializing: return .initializing
        case .relocalizing: return .relocalizing
        @unknown default: return .unknown
        }
    }

    /// Anchors ARKit currently tracks (all and horizontal planes), for memory diagnostics.
    func anchorCounts() -> (all: Int, planes: Int) {
        let anchors: [ARAnchor] = view.session.currentFrame?.anchors ?? []
        return (anchors.count, anchors.filter { $0 is ARPlaneAnchor }.count)
    }

    func session(_ session: ARSession, didFailWithError error: any Error) {
        running = false
        cancelGroundCapture(reason: "session_failed")
        FieldDiagnostics.log.record("ar_session_lifecycle", ["action": "failed"])
        onFailure?("Camera tracking failed. Check camera access and restart live mode.")
    }
    func sessionWasInterrupted(_ session: ARSession) {
        interrupted = true
        cancelGroundCapture(reason: "session_interrupted")
        FieldDiagnostics.log.record("ar_session_lifecycle", ["action": "interrupted", "preserved_world": "true"])
        onInterruption?()
    }
    func sessionShouldAttemptRelocalization(_ session: ARSession) -> Bool {
        let attempt = running && (shouldResumeAfterInterruption?() ?? true)
        FieldDiagnostics.log.record("ar_session_lifecycle", ["action": "relocalization", "attempt": String(attempt)])
        return attempt
    }
    func sessionInterruptionEnded(_ session: ARSession) {
        let canResume = running && interrupted && (shouldResumeAfterInterruption?() ?? true)
        interrupted = false
        // Relocalize in the existing world. Resetting here discards the ground fit and its observations.
        if canResume { start() }
    }

    /// A token prevents a cancelled task's defer from disabling a later capture's depth configuration.
    func beginGroundCapture() -> UUID {
        cancelGroundCapture(reason: "superseded")
        let id = UUID()
        depthCaptureID = id
        depthSampleCount = 0
        depthHitCount = 0
        depthFractionSum = 0
        depthConfidenceSum = 0
        depthDistanceSum = 0
        depthDistanceCount = 0
        depthFallbackReasons = []
        lastDepthTimestamp = -.infinity
        depthUnavailableReason = "unsupported"
        guard ARWorldTrackingConfiguration.supportsFrameSemantics(.sceneDepth) else { return id }
        depthUnavailableReason = "session_unavailable"
        guard running, !interrupted,
              let configuration = view.session.configuration?.copy() as? ARWorldTrackingConfiguration else { return id }
        configuration.frameSemantics.insert(.sceneDepth)
        depthStartedAt = ProcessInfo.processInfo.systemUptime
        // Empty options preserve the world origin, tracking and anchors.
        view.session.run(configuration, options: [])
        return id
    }

    func endGroundCapture(_ id: UUID, reason: String = "finished") {
        guard depthCaptureID == id else { return }
        if depthStartedAt != nil, running, !interrupted,
           let configuration = view.session.configuration?.copy() as? ARWorldTrackingConfiguration {
            configuration.frameSemantics.remove(.sceneDepth)
            view.session.run(configuration, options: [])
        }
        let count = Double(max(1, depthSampleCount))
        var sources: [String] = []
        if depthHitCount > 0 { sources.append("depth") }
        if depthSampleCount > depthHitCount { sources.append("plane") }
        let distance = depthDistanceCount > 0 ? String(depthDistanceSum / Double(depthDistanceCount)) : "unavailable"
        FieldDiagnostics.log.record("capture_depth_result", ["capture_id": id.uuidString,
            "source": sources.isEmpty ? "none" : sources.joined(separator: ","),
            "sample_count": String(depthSampleCount), "depth_hit_count": String(depthHitCount),
            "valid_pixel_fraction": String(depthFractionSum / count), "mean_confidence": String(depthConfidenceSum / count),
            "depth_distance_m": distance, "fallback_reason": depthFallbackReasons.sorted().joined(separator: ","),
            "end_reason": reason])
        depthCaptureID = nil
        depthStartedAt = nil
    }

    private func cancelGroundCapture(reason: String) {
        if let id = depthCaptureID { endGroundCapture(id, reason: reason) }
    }

    private func depthSample() -> DepthSample {
        guard let startedAt = depthStartedAt else { return DepthSample(reason: depthUnavailableReason) }
        guard let frame = view.session.currentFrame else { return DepthSample(reason: "no_frame") }
        guard case .normal = frame.camera.trackingState else { return DepthSample(reason: "tracking_not_normal") }
        guard frame.timestamp >= startedAt, frame.timestamp > lastDepthTimestamp,
              ProcessInfo.processInfo.systemUptime - frame.timestamp <= 0.5 else {
            return DepthSample(reason: "stale_or_repeated_frame")
        }
        lastDepthTimestamp = frame.timestamp
        guard let depth = frame.sceneDepth, let confidence = depth.confidenceMap else {
            return DepthSample(reason: "depth_not_ready")
        }
        let map = depth.depthMap
        let width = CVPixelBufferGetWidth(map)
        let height = CVPixelBufferGetHeight(map)
        guard CVPixelBufferGetPixelFormatType(map) == kCVPixelFormatType_DepthFloat32,
              CVPixelBufferGetPixelFormatType(confidence) == kCVPixelFormatType_OneComponent8,
              CVPixelBufferGetWidth(confidence) == width, CVPixelBufferGetHeight(confidence) == height else {
            return DepthSample(reason: "invalid_depth_format")
        }
        guard let orientation = view.window?.windowScene?.interfaceOrientation,
              orientation != .unknown, view.bounds.width > 0, view.bounds.height > 0 else {
            return DepthSample(reason: "viewport_unavailable")
        }
        let transform = frame.displayTransform(for: orientation, viewportSize: view.bounds.size)
        let display = CaptureDepthSampling.DisplayTransform(a: Double(transform.a), b: Double(transform.b),
            c: Double(transform.c), d: Double(transform.d), tx: Double(transform.tx), ty: Double(transform.ty))
        guard let pixel = CaptureDepthSampling.depthPixel(viewX: Double(view.bounds.width / 2), viewY: Double(view.bounds.height / 2),
            viewportWidth: Double(view.bounds.width), viewportHeight: Double(view.bounds.height),
            display: display, depthWidth: width, depthHeight: height) else { return DepthSample(reason: "invalid_depth_pixel") }
        guard CVPixelBufferLockBaseAddress(map, .readOnly) == kCVReturnSuccess else {
            return DepthSample(reason: "depth_buffer_unavailable")
        }
        defer { CVPixelBufferUnlockBaseAddress(map, .readOnly) }
        guard CVPixelBufferLockBaseAddress(confidence, .readOnly) == kCVReturnSuccess else {
            return DepthSample(reason: "confidence_buffer_unavailable")
        }
        defer { CVPixelBufferUnlockBaseAddress(confidence, .readOnly) }
        guard let depthBase = CVPixelBufferGetBaseAddress(map), let confidenceBase = CVPixelBufferGetBaseAddress(confidence) else {
            return DepthSample(reason: "empty_depth_buffer")
        }
        let depthStride = CVPixelBufferGetBytesPerRow(map)
        let confidenceStride = CVPixelBufferGetBytesPerRow(confidence)
        let patch = CaptureDepthSampling.patch(at: pixel, width: width, height: height) { x, y in
            let row = depthBase.advanced(by: y * depthStride).assumingMemoryBound(to: Float.self)
            let confidenceRow = confidenceBase.advanced(by: y * confidenceStride).assumingMemoryBound(to: UInt8.self)
            return (row[x], confidenceRow[x])
        }
        let rejected = DepthSample(fraction: patch.validPixelFraction, confidence: patch.meanConfidence,
                                   distance: patch.depth, reason: patch.fallbackReason ?? "unprojection_rejected")
        guard let distance = patch.depth else { return rejected }
        let matrix = frame.camera.intrinsics
        let intrinsics = CaptureDepthSampling.Intrinsics(fx: Double(matrix.columns.0.x), fy: Double(matrix.columns.1.y),
            cx: Double(matrix.columns.2.x), cy: Double(matrix.columns.2.y))
        let resolution = frame.camera.imageResolution
        guard let cameraPoint = CaptureDepthSampling.unproject(pixel, depth: distance, intrinsics: intrinsics,
            imageWidth: Double(resolution.width), imageHeight: Double(resolution.height), depthWidth: width, depthHeight: height) else { return rejected }
        let local = SIMD4<Float>(Float(cameraPoint.x), Float(cameraPoint.y), Float(cameraPoint.z), 1)
        let world = frame.camera.transform * local
        let position = SIMD3(world.x, world.y, world.z)
        let origin = frame.camera.transform.columns.3
        let range = sqrt(cameraPoint.x * cameraPoint.x + cameraPoint.y * cameraPoint.y + cameraPoint.z * cameraPoint.z)
        guard GroundSampling.acceptsHit(range: range, verticalOffset: Double(position.y - origin.y)) else {
            return DepthSample(fraction: patch.validPixelFraction, confidence: patch.meanConfidence,
                               distance: distance, reason: "not_ground")
        }
        return DepthSample(hit: position, fraction: patch.validPixelFraction, confidence: patch.meanConfidence,
                           distance: distance, reason: "none")
    }

    func groundHit(at point: CGPoint? = nil) -> SIMD3<Float>? {
        lastRaycastSource = "none"
        let center = point ?? CGPoint(x: view.bounds.midX, y: view.bounds.midY)
        guard let frame = view.session.currentFrame else { return nil }
        let camera = frame.camera.transform.columns.3
        let origin = SIMD3(camera.x, camera.y, camera.z)
        // Prefer observed floor geometry. Continue past invalid hits before extrapolating a detected plane,
        // then let ARKit estimate a horizontal plane. Neither mesh nor raw LiDAR depth is required.
        for target in [ARRaycastQuery.Target.existingPlaneGeometry, .existingPlaneInfinite, .estimatedPlane] {
            guard let query = view.makeRaycastQuery(from: center, allowing: target, alignment: .horizontal) else { continue }
            for result in view.session.raycast(query) {
                let transform = result.worldTransform.columns.3
                let position = SIMD3(transform.x, transform.y, transform.z)
                guard GroundSampling.acceptsHit(range: Double(simd_distance(position, origin)),
                                                verticalOffset: Double(position.y - origin.y)) else { continue }
                switch target {
                case .existingPlaneGeometry: lastRaycastSource = "plane_existing"
                case .existingPlaneInfinite: lastRaycastSource = "plane_infinite"
                case .estimatedPlane: lastRaycastSource = "plane_estimated"
                @unknown default: lastRaycastSource = "plane_unknown"
                }
                return position
            }
        }
        return nil
    }

    /// One capture sample with a hit for every source that has one, so the attempt can use a single source for all
    /// its samples (`CaptureSourceSelection`). Extrapolated plane hits that are too flat or too far are dropped and
    /// counted in `grazingRejected`.
    struct CaptureHits {
        var hits: [CaptureSource: SIMD3<Float>] = [:]
        var incidence: [CaptureSource: Double] = [:]
        var grazingRejected = false
    }

    func captureGroundHits() -> CaptureHits {
        var result = CaptureHits()
        guard let frame = view.session.currentFrame else { return result }
        let camera = frame.camera.transform.columns.3
        let origin = SIMD3(camera.x, camera.y, camera.z)
        let center = CGPoint(x: view.bounds.midX, y: view.bounds.midY)
        let targets: [(ARRaycastQuery.Target, CaptureSource)] = [
            (.existingPlaneGeometry, .planeExisting), (.existingPlaneInfinite, .planeInfinite), (.estimatedPlane, .planeEstimated)
        ]
        for (target, source) in targets {
            guard let query = view.makeRaycastQuery(from: center, allowing: target, alignment: .horizontal) else { continue }
            for hit in view.session.raycast(query) {
                let column = hit.worldTransform.columns.3
                let position = SIMD3(column.x, column.y, column.z)
                let range = Double(simd_distance(position, origin))
                let offset = Double(position.y - origin.y)
                guard CaptureGeometry.accepts(source: source, range: range, verticalOffset: offset) else {
                    if source.isExtrapolated, GroundSampling.acceptsHit(range: range, verticalOffset: offset) {
                        result.grazingRejected = true
                    }
                    continue
                }
                result.hits[source] = position
                result.incidence[source] = CaptureGeometry.incidenceDegrees(range: range, verticalOffset: offset)
                break
            }
        }
        if let id = depthCaptureID {
            // ARFrame and CVPixelBuffer references stay inside this synchronous scope, never across Task.sleep.
            let sample = autoreleasepool { depthSample() }
            if let depthHit = sample.hit {
                depthHitCount += 1
                result.hits[.depth] = depthHit
                let range = Double(simd_distance(depthHit, origin))
                result.incidence[.depth] = CaptureGeometry.incidenceDegrees(range: range, verticalOffset: Double(depthHit.y - origin.y))
            } else {
                depthFallbackReasons.insert(sample.reason)
            }
            depthSampleCount += 1
            depthFractionSum += sample.fraction
            depthConfidenceSum += sample.confidence
            if let distance = sample.distance {
                depthDistanceSum += distance
                depthDistanceCount += 1
            }
            FieldDiagnostics.log.record("capture_depth_sample", ["capture_id": id.uuidString,
                "source": sample.hit == nil ? "plane" : "depth", "hit": String(!result.hits.isEmpty),
                "valid_pixel_fraction": String(sample.fraction), "mean_confidence": String(sample.confidence),
                "depth_distance_m": sample.distance.map { String($0) } ?? "unavailable", "fallback_reason": sample.reason])
        }
        return result
    }

    func sightRay() -> SIMD3<Float>? {
        let center = CGPoint(x: view.bounds.midX, y: view.bounds.midY)
        return view.makeRaycastQuery(from: center, allowing: .estimatedPlane, alignment: .any)?.direction
    }
}

@MainActor
final class LocationController: NSObject, ObservableObject, @preconcurrency CLLocationManagerDelegate {
    private let manager = CLLocationManager()
    private var running = false
    private var preparation = GPSPreparation()
    private var preparationTask: Task<Void, Never>?
    @Published private(set) var gpsPreparation = GPSPreparation.Snapshot(phase: .inactive)
    var onGPS: ((CLLocation, Double) -> Void)?
    var onHeading: ((CLHeading, Double) -> Void)?
    var onStatus: ((String) -> Void)?

    override init() {
        super.init()
        manager.delegate = self
        manager.desiredAccuracy = kCLLocationAccuracyBestForNavigation
        manager.distanceFilter = kCLDistanceFilterNone
        manager.headingFilter = 1
        manager.headingOrientation = .portrait
    }

    func start() {
        running = true
        preparation.setAccess(.inactive)
        preparationTask?.cancel()
        preparationTask = Task { @MainActor [weak self] in
            while !Task.isCancelled {
                do { try await Task.sleep(for: .seconds(1)) } catch { return }
                guard self != nil else { return }
                self?.refreshPreparation()
            }
        }
        manager.requestWhenInUseAuthorization()
        locationManagerDidChangeAuthorization(manager)
    }

    func stop() {
        running = false
        preparationTask?.cancel()
        preparationTask = nil
        preparation.setAccess(.inactive)
        refreshPreparation()
        manager.stopUpdatingLocation()
        manager.stopUpdatingHeading()
    }

    private func refreshPreparation() {
        let next = preparation.snapshot(at: ProcessInfo.processInfo.systemUptime)
        if gpsPreparation != next {
            gpsPreparation = next
            FieldDiagnostics.log.record("gps_preparation", ["phase": String(describing: next.phase),
                "horizontal_accuracy_m": next.accuracy.map { String($0) } ?? "unknown"])
        }
    }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        guard running else { return }
        switch manager.authorizationStatus {
        case .authorizedAlways, .authorizedWhenInUse:
            preparation.setAccess(manager.accuracyAuthorization == .fullAccuracy ? .precise : .reducedAccuracy)
            onStatus?(manager.accuracyAuthorization == .fullAccuracy ? "Precise location enabled" : "Enable Precise Location in Settings")
            manager.startUpdatingLocation()
            if CLLocationManager.headingAvailable() { manager.startUpdatingHeading() }
        case .denied, .restricted:
            preparation.setAccess(.denied)
            onStatus?("Location access denied. Enable it in Settings.")
        case .notDetermined:
            preparation.setAccess(.waitingForPermission)
            onStatus?("Waiting for location permission")
        @unknown default:
            preparation.setAccess(.waitingForPermission)
            onStatus?("Unknown location authorization")
        }
        refreshPreparation()
    }

    private func timestamp(_ date: Date) -> Double { ProcessInfo.processInfo.systemUptime + date.timeIntervalSinceNow }

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard running, let location = locations.last, location.horizontalAccuracy > 0,
              abs(location.timestamp.timeIntervalSinceNow) < 3 else { return }
        let time = timestamp(location.timestamp)
        preparation.receiveFix(accuracy: location.horizontalAccuracy, timestamp: time, now: ProcessInfo.processInfo.systemUptime)
        refreshPreparation()
        onGPS?(location, time)
    }

    func locationManager(_ manager: CLLocationManager, didUpdateHeading heading: CLHeading) {
        guard running, heading.trueHeading >= 0, heading.headingAccuracy >= 0 else { return }
        onHeading?(heading, timestamp(heading.timestamp))
    }

    func locationManager(_ manager: CLLocationManager, didFailWithError error: any Error) {
        onStatus?("Location updates failed. Check location access and try again.")
    }
}


/// This channel never uses network APIs or public system logging. Sensitive values stay in app Documents.
@MainActor
enum FieldDiagnostics {
    static let documents = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first
    static let log = DiagnosticsLog(directory: documents?.appendingPathComponent("Diagnostics", isDirectory: true),
                                    rotateAtLimit: true, observer: FieldMediaCapture.observe)

    static func startRun(_ event: String, extra: [String: String] = [:]) {
        var fields: [String: String] = ["app_version": Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "unknown",
                      "build": Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "unknown",
                      "thermal_state": String(ProcessInfo.processInfo.thermalState.rawValue)]
        // BUILD.txt is written by the deployment tooling. Bound reads and never echo it into UI or os.Logger.
        if let url = documents?.appendingPathComponent("BUILD.txt"),
           let size = try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize, size <= 16384,
           let text = try? String(contentsOf: url, encoding: .utf8) {
            fields["build_info"] = String(text.prefix(2048))
            let tokens = text.components(separatedBy: CharacterSet.alphanumerics.inverted)
            fields["commit"] = tokens.first { (7...40).contains($0.count) && $0.allSatisfy { $0.isHexDigit } } ?? "unknown"
        }
        fields.merge(extra) { current, _ in current }
        log.startRun(event: event, fields: fields)
    }
}
