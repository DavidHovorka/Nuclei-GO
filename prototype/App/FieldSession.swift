import ARKit
import AVFoundation
import Combine
import RealityKit
import SwiftUI

struct CaptureRecord: Codable {
    let pointID: String
    let role: ControlPoint.Role
    let elapsedSeconds: Double
    let walkedMetres: Double
    let observed: Point2
    let height: Double
    let repeatScatterMetres: Double
    let signedError: Point2?
    let horizontalErrorMetres: Double?
    let calibrationRevision: Int
}

struct RunReport: Codable {
    let schemaVersion: Int
    let appVersion: String
    let site: TestSite
    let fit: RigidFit?
    let records: [CaptureRecord]
    let invalidated: Bool
}

@MainActor
final class FieldSession: NSObject, ObservableObject, ARSessionDelegate {
    let view = ARView(frame: .zero, cameraMode: .ar, automaticallyConfigureSession: false)
    @Published var site: TestSite?
    @Published var selectedID = ""
    @Published var status = "Import a measured test layout to begin."
    @Published var tracking = "Not started"
    @Published var fit: RigidFit?
    @Published var records: [CaptureRecord] = []
    @Published var capturedIDs: Set<String> = []
    @Published var sampleCount = 0
    @Published var walkedMetres = 0.0
    @Published var canCapture = false
    @Published var invalidated = true
    @Published var exporting = false
    var exportData = Data()

    private var running = false
    @Published private(set) var collecting = false
    private var capturePoint: ControlPoint?
    private var samples: [SIMD3<Double>] = []
    private var sampleTimes: [TimeInterval] = []
    private var observations: [String: SIMD3<Double>] = [:]
    private var startTime: TimeInterval?
    private var lastCamera: SIMD3<Float>?
    private var lastFrameTime: TimeInterval?
    private var lastSampleTime = -Double.infinity
    private var lastPublishedPath = 0.0
    private var pathLength = 0.0
    private var revision = 0
    private var root: AnchorEntity?

    var selectedPoint: ControlPoint? { site?.points.first { $0.id == selectedID } }
    var readyToFit: Bool {
        guard let points = site?.points.filter({ $0.role == .calibration }) else { return false }
        return points.allSatisfy { capturedIDs.contains($0.id) } && !invalidated
    }

    override init() {
        super.init()
        view.session.delegate = self
    }

    func start() {
        guard !running else { return }
        guard ARWorldTrackingConfiguration.isSupported,
              ARWorldTrackingConfiguration.supportsFrameSemantics(.sceneDepth) else {
            status = "A LiDAR-equipped iPad with world tracking is required."
            return
        }
        switch AVCaptureDevice.authorizationStatus(for: .video) {
        case .authorized: run()
        case .notDetermined:
            AVCaptureDevice.requestAccess(for: .video) { [weak self] allowed in
                Task { @MainActor in
                    if allowed { self?.run() }
                    else { self?.status = "Camera access is required. Enable it in Settings." }
                }
            }
        default: status = "Camera access is required. Enable it in Settings."
        }
    }

    private func run() {
        let configuration = ARWorldTrackingConfiguration()
        configuration.worldAlignment = .gravity
        configuration.frameSemantics = [.sceneDepth]
        configuration.environmentTexturing = .none
        view.session.run(configuration, options: [.resetTracking, .removeExistingAnchors])
        running = true
        invalidated = false
        status = "Move slowly over textured ground, then capture calibration markers."
    }

    func reset() {
        view.session.pause()
        running = false
        clearAlignment()
        records = []
        revision = 0
        walkedMetres = 0
        pathLength = 0
        lastPublishedPath = 0
        startTime = nil
        lastFrameTime = nil
        lastCamera = nil
        start()
    }

    private func clearAlignment() {
        collecting = false
        samples = []
        sampleTimes = []
        sampleCount = 0
        observations = [:]
        capturePoint = nil
        capturedIDs = []
        fit = nil
        root?.removeFromParent()
        root = nil
        canCapture = false
    }

    func suspend() {
        guard running else { return }
        invalidate("Session paused. Export this run, then start a new run and recalibrate.")
    }

    private func invalidate(_ message: String) {
        view.session.pause()
        running = false
        invalidated = true
        collecting = false
        canCapture = false
        root?.removeFromParent()
        root = nil
        status = message
    }

    func load(_ data: Data) {
        do {
            let imported = try TestSite.decode(data)
            site = imported
            selectedID = imported.points.first?.id ?? ""
            reset()
        } catch { status = "Invalid layout. Check the documented JSON schema and limits." }
    }

    func beginCapture() {
        guard let point = selectedPoint, canCapture, !collecting else { return }
        if point.role == .calibration && fit != nil {
            status = "Start a new run before changing calibration."
            return
        }
        if point.role == .check && fit == nil {
            status = "Fit calibration before measuring independent check markers."
            return
        }
        samples = []
        sampleTimes = []
        sampleCount = 0
        capturePoint = point
        collecting = true
        status = "Keep the crosshair on the same ground marker for five samples."
    }

    func calibrate() {
        guard readyToFit, fit == nil, let site else { return }
        let pairs = site.points.filter { $0.role == .calibration }.compactMap { point -> Correspondence? in
            guard let observed = observations[point.id] else { return nil }
            return Correspondence(expected: point.position, observed: Point2(x: observed.x, y: -observed.z))
        }
        do {
            let result = try RigidFit.solve(pairs)
            fit = result
            revision += 1
            render(result)
            selectedID = site.points.first { $0.role == .check }?.id ?? selectedID
            status = "Fit frozen. Measure independent check markers before and after walking."
        } catch { status = "Calibration failed. Use distinct markers at least two metres apart." }
    }

    private func render(_ fit: RigidFit) {
        guard let site else { return }
        root?.removeFromParent()
        let heights = observations.values.map(\.y).sorted()
        let ground = heights[heights.count / 2]
        let anchor = AnchorEntity(world: SIMD3<Float>(Float(fit.translation.x), Float(ground), Float(-fit.translation.y)))
        anchor.orientation = simd_quatf(angle: Float(fit.angle), axis: [0, 1, 0])
        for point in site.points {
            let color: UIColor = point.role == .check ? .cyan : .orange
            let marker = ModelEntity(mesh: .generateBox(size: [0.16, 0.01, 0.16]),
                                     materials: [UnlitMaterial(color: color)])
            marker.position = [Float(point.position.x), 0.015, Float(-point.position.y)]
            anchor.addChild(marker)
            let stem = ModelEntity(mesh: .generateBox(size: [0.02, 0.5, 0.02]),
                                  materials: [UnlitMaterial(color: color)])
            stem.position = [Float(point.position.x), 0.25, Float(-point.position.y)]
            anchor.addChild(stem)
        }
        view.scene.addAnchor(anchor)
        root = anchor
    }

    nonisolated func session(_ session: ARSession, didUpdate frame: ARFrame) {
        Task { @MainActor [weak self] in self?.update(frame) }
    }

    nonisolated func sessionWasInterrupted(_ session: ARSession) {
        Task { @MainActor [weak self] in self?.invalidate("Session interrupted. Export, restart, and recalibrate.") }
    }

    nonisolated func session(_ session: ARSession, didFailWithError error: Error) {
        Task { @MainActor [weak self] in self?.invalidate("AR session failed. Export, restart, and recalibrate.") }
    }

    private func update(_ frame: ARFrame) {
        guard running, !invalidated else { return }
        let normal: Bool
        switch frame.camera.trackingState {
        case .normal: tracking = "Normal"; normal = true
        case .notAvailable: tracking = "Unavailable"; normal = false
        case .limited(let reason):
            normal = false
            switch reason {
            case .initializing: tracking = "Initializing"
            case .excessiveMotion: tracking = "Move more slowly"
            case .insufficientFeatures: tracking = "Aim at textured ground"
            case .relocalizing: tracking = "Relocalizing"
            @unknown default: tracking = "Limited"
            }
        }
        if !normal {
            canCapture = false
            collecting = false
            sampleCount = 0
            if fit != nil || !observations.isEmpty {
                invalidate("Tracking degraded after measurement. Export, restart, and recalibrate.")
            }
            return
        }
        let camera = frame.camera.transform.columns.3
        let position = SIMD3<Float>(camera.x, camera.y, camera.z)
        if startTime == nil { startTime = frame.timestamp }
        if let previous = lastCamera, let time = lastFrameTime {
            let step = simd_distance(previous, position)
            if step > 1 || frame.timestamp - time > 1 {
                invalidate("Tracking discontinuity. Export, restart, and recalibrate.")
                return
            }
            pathLength += Double(step)
            if frame.timestamp - lastPublishedPath >= 0.25 {
                walkedMetres = pathLength
                lastPublishedPath = frame.timestamp
            }
        }
        lastCamera = position
        lastFrameTime = frame.timestamp
        let hit = depthHit(frame)
        canCapture = hit != nil && selectedPoint != nil
        guard collecting, frame.timestamp - lastSampleTime >= 0.2 else { return }
        guard let hit else {
            collecting = false
            sampleCount = 0
            status = "No reliable depth within 0.2–3 m. Aim at a nearby ground marker and retry."
            return
        }
        lastSampleTime = frame.timestamp
        samples.append(hit)
        sampleTimes.append(frame.timestamp)
        sampleCount = samples.count
        if samples.count == 5 { finishCapture() }
    }

    private func depthHit(_ frame: ARFrame) -> SIMD3<Double>? {
        guard let depth = frame.sceneDepth, let confidence = depth.confidenceMap,
              let orientation = view.window?.windowScene?.interfaceOrientation,
              view.bounds.width > 0, view.bounds.height > 0 else { return nil }
        let imagePoint = CGPoint(x: 0.5, y: 0.5).applying(
            frame.displayTransform(for: orientation, viewportSize: view.bounds.size).inverted())
        let map = depth.depthMap
        CVPixelBufferLockBaseAddress(map, .readOnly)
        CVPixelBufferLockBaseAddress(confidence, .readOnly)
        defer {
            CVPixelBufferUnlockBaseAddress(map, .readOnly)
            CVPixelBufferUnlockBaseAddress(confidence, .readOnly)
        }
        let width = CVPixelBufferGetWidth(map), height = CVPixelBufferGetHeight(map)
        let px = Int(imagePoint.x * Double(width)), py = Int(imagePoint.y * Double(height))
        guard px >= 2, py >= 2, px < width - 2, py < height - 2,
              let base = CVPixelBufferGetBaseAddress(map),
              let confidenceBase = CVPixelBufferGetBaseAddress(confidence) else { return nil }
        let stride = CVPixelBufferGetBytesPerRow(map)
        let confidenceStride = CVPixelBufferGetBytesPerRow(confidence)
        var values: [Float] = []
        for y in (py - 2)...(py + 2) {
            for x in (px - 2)...(px + 2) {
                let value = base.advanced(by: y * stride).assumingMemoryBound(to: Float.self)[x]
                let quality = confidenceBase.advanced(by: y * confidenceStride).assumingMemoryBound(to: UInt8.self)[x]
                if quality >= 1, value.isFinite, value >= 0.2, value <= 3 { values.append(value) }
            }
        }
        guard values.count >= 13 else { return nil }
        values.sort()
        let distance = values[values.count / 2]
        guard values.last! - values.first! <= 0.08 else { return nil }
        let resolution = frame.camera.imageResolution
        let u = Float(imagePoint.x * resolution.width)
        let v = Float(imagePoint.y * resolution.height)
        let intrinsics = frame.camera.intrinsics
        let cameraPoint = SIMD4<Float>(
            (u - intrinsics.columns.2.x) * distance / intrinsics.columns.0.x,
            -(v - intrinsics.columns.2.y) * distance / intrinsics.columns.1.y,
            -distance, 1)
        let world = frame.camera.transform * cameraPoint
        return SIMD3<Double>(Double(world.x), Double(world.y), Double(world.z))
    }

    private func finishCapture() {
        collecting = false
        guard let point = capturePoint else { return }
        func median(_ axis: Int) -> Double { samples.map { $0[axis] }.sorted()[2] }
        let centre = SIMD3<Double>(median(0), median(1), median(2))
        let scatter = sqrt(samples.reduce(0) { $0 + simd_length_squared($1 - centre) } / 5)
        guard scatter <= 0.05 else {
            status = "Samples scattered by more than 5 cm. Hold on the same marker and retry."
            return
        }
        let observed = Point2(x: centre.x, y: -centre.z)
        let predicted = fit?.apply(point.position)
        let error = predicted.map { Point2(x: observed.x - $0.x, y: observed.y - $0.y) }
        records.append(CaptureRecord(
            pointID: point.id, role: point.role,
            elapsedSeconds: (sampleTimes.last ?? 0) - (startTime ?? 0),
            walkedMetres: pathLength, observed: observed, height: centre.y,
            repeatScatterMetres: scatter, signedError: error,
            horizontalErrorMetres: predicted.map { observed.distance(to: $0) },
            calibrationRevision: revision))
        if point.role == .calibration {
            observations[point.id] = centre
            capturedIDs.insert(point.id)
            selectedID = site?.points.first { $0.role == .calibration && !capturedIDs.contains($0.id) }?.id ?? point.id
        }
        status = "Measurement recorded. Repeat check markers after walking without refitting."
    }

    func prepareExport() {
        guard let site else { return }
        let report = RunReport(schemaVersion: 1,
                               appVersion: Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "unknown",
                               site: site, fit: fit, records: records, invalidated: invalidated)
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        do {
            exportData = try encoder.encode(report)
            exporting = true
        } catch { status = "Export could not be prepared." }
    }
}
