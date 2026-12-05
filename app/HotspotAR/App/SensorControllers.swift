import ARKit
import Combine
import CoreLocation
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
    var onReset: (() -> Void)?
    var shouldResumeAfterInterruption: (() -> Bool)?
    private var lastTimestamp = -Double.infinity
    private var minimumTimestamp = -Double.infinity
    private var interrupted = false
    private var running = false

    override init() {
        super.init()
        view.session.delegateQueue = .main
        view.session.delegate = self
        view.environment.background = .cameraFeed()
    }

    func start(reset: Bool = false) {
        guard ARWorldTrackingConfiguration.isSupported else {
            running = false
            onFailure?("World tracking is unavailable on this device. Use replay instead.")
            return
        }
        let configuration = ARWorldTrackingConfiguration()
        configuration.worldAlignment = .gravity
        configuration.planeDetection = [.horizontal]
        if ARWorldTrackingConfiguration.supportsSceneReconstruction(.mesh) { configuration.sceneReconstruction = .mesh }
        if ARWorldTrackingConfiguration.supportsFrameSemantics(.sceneDepth) { configuration.frameSemantics.insert(.sceneDepth) }
        running = true
        interrupted = false
        if reset {
            minimumTimestamp = ProcessInfo.processInfo.systemUptime
            lastTimestamp = -.infinity
            onReset?()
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
        let center = point ?? CGPoint(x: view.bounds.midX, y: view.bounds.midY)
        for target in [ARRaycastQuery.Target.existingPlaneGeometry, .estimatedPlane] {
            guard let query = view.makeRaycastQuery(from: center, allowing: target, alignment: .horizontal),
                  let result = view.session.raycast(query).first else { continue }
            let position = result.worldTransform.columns.3
            return SIMD3(position.x, position.y, position.z)
        }
        return nil
    }

    func sightRay() -> SIMD3<Float>? {
        let center = CGPoint(x: view.bounds.midX, y: view.bounds.midY)
        return view.makeRaycastQuery(from: center, allowing: .estimatedPlane, alignment: .any)?.direction
    }
}

@MainActor
final class LocationController: NSObject, @preconcurrency CLLocationManagerDelegate {
    private let manager = CLLocationManager()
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
        manager.requestWhenInUseAuthorization()
        locationManagerDidChangeAuthorization(manager)
    }

    func stop() { manager.stopUpdatingLocation(); manager.stopUpdatingHeading() }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        switch manager.authorizationStatus {
        case .authorizedAlways, .authorizedWhenInUse:
            onStatus?(manager.accuracyAuthorization == .fullAccuracy ? "Precise location enabled" : "Enable Precise Location in Settings")
            manager.startUpdatingLocation()
            if CLLocationManager.headingAvailable() { manager.startUpdatingHeading() }
        case .denied, .restricted: onStatus?("Location access denied. Enable it in Settings.")
        case .notDetermined: onStatus?("Waiting for location permission")
        @unknown default: onStatus?("Unknown location authorization")
        }
    }

    private func timestamp(_ date: Date) -> Double { ProcessInfo.processInfo.systemUptime + date.timeIntervalSinceNow }

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard let location = locations.last, location.horizontalAccuracy > 0,
              abs(location.timestamp.timeIntervalSinceNow) < 3 else { return }
        onGPS?(location, timestamp(location.timestamp))
    }

    func locationManager(_ manager: CLLocationManager, didUpdateHeading heading: CLHeading) {
        guard heading.trueHeading >= 0, heading.headingAccuracy >= 0 else { return }
        onHeading?(heading, timestamp(heading.timestamp))
    }

    func locationManager(_ manager: CLLocationManager, didFailWithError error: any Error) {
        onStatus?("Location updates failed. Check location access and try again.")
    }
}
