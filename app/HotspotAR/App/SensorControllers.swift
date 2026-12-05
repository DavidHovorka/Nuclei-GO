import ARKit
import Combine
import CoreLocation
import HotspotCore
import HotspotSupport
import RealityKit
import UIKit

struct PoseSample {
    let timestamp: Double
    let position: SIMD3<Float>
    let headingYaw: Double?
    let tracking: String
}

@MainActor
final class ARSessionController: NSObject, @preconcurrency ARSessionDelegate {
    let view = ARView(frame: .zero, cameraMode: .ar, automaticallyConfigureSession: false)
    var onPose: ((PoseSample) -> Void)?
    var onFailure: ((String) -> Void)?
    var onReset: ((Bool) -> Void)?
    var shouldResumeAfterInterruption: (() -> Bool)?
    private var lastTimestamp = -Double.infinity
    private var minimumTimestamp = -Double.infinity
    private var interrupted = false
    private var running = false
    private var lastTrackingDetail = ""
    private var lastMapping = ""
    private(set) var lastRaycastSource = "none"

    override init() {
        super.init()
        view.session.delegateQueue = .main
        view.session.delegate = self
        view.environment.background = .cameraFeed()
    }

    func start(reset: Bool = false, clearCalibration: Bool = false) {
        guard ARWorldTrackingConfiguration.isSupported else {
            running = false
            onFailure?("World tracking is unavailable on this device. Use replay instead.")
            return
        }
        let configuration = ARWorldTrackingConfiguration()
        configuration.worldAlignment = .gravity
        configuration.planeDetection = [.horizontal]
        // No sceneReconstruction (.mesh) or sceneDepth: nothing reads the mesh anchors or depth maps, and both keep
        // extra per-frame buffers alive. Ground hits use plane raycasts (`groundHit`).
        running = true
        interrupted = false
        if reset {
            minimumTimestamp = ProcessInfo.processInfo.systemUptime
            lastTimestamp = -.infinity
            lastTrackingDetail = ""
            lastMapping = ""
            onReset?(clearCalibration)
        }
        view.session.run(configuration, options: reset ? [.resetTracking, .removeExistingAnchors] : [])
    }

    func pause() {
        running = false
        interrupted = false
        view.session.pause()
    }

    func session(_ session: ARSession, didUpdate frame: ARFrame) {
        guard running, frame.timestamp >= minimumTimestamp, frame.timestamp - lastTimestamp >= 0.1 else { return }
        lastTimestamp = frame.timestamp
        let transform = frame.camera.transform
        let top = transform.columns.1
        let horizontalLength = hypot(top.x, top.z)
        let yaw = horizontalLength > 0.25 ? atan2(-Double(top.x), -Double(top.z)) : nil
        let tracking: String
        switch frame.camera.trackingState {
        case .normal: tracking = "normal"
        case .notAvailable: tracking = "unavailable"
        case .limited: tracking = "limited"
        }
        let detail = String(describing: frame.camera.trackingState)
        if detail != lastTrackingDetail {
            lastTrackingDetail = detail
            FieldDiagnostics.log.record("ar_tracking", ["state": tracking, "reason": detail])
        }
        let mapping = String(describing: frame.worldMappingStatus)
        if mapping != lastMapping {
            lastMapping = mapping
            FieldDiagnostics.log.record("world_mapping", ["status": mapping])
        }
        onPose?(PoseSample(timestamp: frame.timestamp, position: SIMD3(transform.columns.3.x, transform.columns.3.y, transform.columns.3.z), headingYaw: yaw, tracking: tracking))
    }

    func session(_ session: ARSession, didFailWithError error: any Error) {
        onFailure?("Camera tracking failed. Check camera access and restart live mode.")
    }
    func sessionWasInterrupted(_ session: ARSession) {
        interrupted = true
        onFailure?("Camera interrupted. Resume live mode to recalibrate.")
    }
    func sessionInterruptionEnded(_ session: ARSession) {
        let canResume = running && interrupted && (shouldResumeAfterInterruption?() ?? true)
        interrupted = false
        if canResume { start(reset: true) }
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
    static let log = DiagnosticsLog(directory: documents?.appendingPathComponent("Diagnostics", isDirectory: true))

    static func startRun(_ event: String) {
        var fields = ["app_version": Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "unknown",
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
        log.startRun(event: event, fields: fields)
    }
}
