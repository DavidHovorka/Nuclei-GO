import ARKit
import Combine
import CoreLocation
import Foundation
import HotspotCore
import HotspotSupport
import UIKit

/// Filter values that change with every AR frame. They live outside `FieldModel` so a 10 Hz pose stream redraws only
/// the small telemetry view, not the whole scrollable control panel. Values are rounded up to the displayed 0.1
/// step and published only when that displayed value changes.
@MainActor
final class FieldTelemetry: ObservableObject {
    @Published private(set) var uncertainty = Double.infinity
    @Published private(set) var sigmaPosition = Double.infinity
    @Published private(set) var sigmaDegrees = Double.infinity

    func update(uncertainty: Double, sigmaPosition: Double, sigmaDegrees: Double) {
        let margin = DisplayValue.roundedUp(uncertainty)
        let position = DisplayValue.roundedUp(sigmaPosition)
        let degrees = DisplayValue.roundedUp(sigmaDegrees)
        if self.uncertainty != margin { self.uncertainty = margin }
        if self.sigmaPosition != position { self.sigmaPosition = position }
        if self.sigmaDegrees != degrees { self.sigmaDegrees = degrees }
    }
}

@MainActor
final class FieldModel: ObservableObject {
    let telemetry = FieldTelemetry()
    /// Bounding-box corners of all layer boundaries, computed once per import. The safety margin is convex in the
    /// map position, so its maximum over the corners bounds the maximum over every boundary vertex.
    private var boundaryEnvelope: [EN] = []
    /// Last time the calibration point list was rebuilt; while AR runs it is refreshed at most once per second.
    private var lastSelectionTime = -Double.infinity
    private var lastDiagnosticsTime = -Double.infinity
    private var lastDiagnosticQuality = ""
    private var memoryTask: Task<Void, Never>?
    private var memorySchedule = MemorySamplingSchedule()
    private var lifecycleObservers: Set<AnyCancellable> = []
    let camera = ARSessionController()
    /// Public control points near the device, looked up while live location runs (map or AR screen).
    let nearby = NearbyControlPointService()
    let location = LocationController()
    private var renderer: OverlayRenderer?
    private var alignmentSession = FieldAlignmentSession(site: SitePackage(origin: UTM33(easting: 500000, northing: 5540000)))
    private var filter: GeoAlignFilter { alignmentSession.filter }
    private var smoother = RenderSmoother(timeConstant: 0.35, maximumAngularSpeedDegrees: 30)
    private var pose: PoseSample? {
        alignmentSession.pose.map {
            PoseSample(timestamp: $0.timestamp, position: SIMD3(Float($0.position.x), Float($0.position.y), Float($0.position.z)),
                       headingYaw: $0.headingYaw, tracking: $0.tracking)
        }
    }
    private var frame: SiteFrame { alignmentSession.frame }
    private var rawGeoJSON = Data()
    private var file: FileHandle?
    private var recordingBytes = 0
    private var lastRecordTime = 0.0
    private var replayTask: Task<Void, Never>?
    private var calibrationTask: Task<Void, Never>?
    private var groundHeight: Float?
    private var groundTime = -Double.infinity
    private var lastPoseTime = -Double.infinity
    private var needsReset = true
    private var isActive = false
    private var preserveSiteOnImport = false
    /// Imported layers before relocation, in the frame of `site.origin`, so the site can be placed elsewhere later.
    private var sourceLayers: [DoseLayer] = []
    private var lastFix: (utm: UTM33, accuracy: Double, time: Double)?
    /// Results folders behind the current analysis layers, remembered for the next launch and for replay rasters.
    private var resultsFolders: [FieldSession.ResultsFolder] = []
    private static var sessionURL: URL? {
        try? FileManager.default.url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
            .appendingPathComponent("field-session.json")
    }

    @Published private(set) var site: SitePackage?
    @Published private(set) var layers: [DoseLayer] = []
    @Published private(set) var tracking = "unavailable"
    /// Why live tracking is limited (`TrackingGuidance.Reason`), nil when normal or unknown.
    @Published private(set) var trackingReason: String?
    @Published private(set) var locationStatus = "Location not started" {
        didSet { FieldDiagnostics.log.record("location_status", ["text": locationStatus]) }
    }
    @Published private(set) var status = "Load site.json and a GeoJSON layer, then calibrate." {
        didSet { FieldDiagnostics.log.record("status", ["text": status]) }
    }
    var uncertainty: Double { telemetry.uncertainty }
    /// Ground points grouped for the calibration panel; republished only when the rounded snapshot changes.
    @Published private(set) var pointSelection = CalibrationSelection(site: SitePackage(origin: UTM33(easting: 500000, northing: 5540000)), position: nil, accuracy: nil, age: nil, retainedIDs: [])
    @Published private(set) var recording = false
    @Published private(set) var replaying = false
    @Published private(set) var replayLoaded = false
    @Published private(set) var busy = false
    @Published private(set) var demo = true
    @Published private(set) var exportURL: URL?
    @Published private(set) var controlPointDetails: [String: ControlPointDetail] = [:] {
        didSet {
            for (id, detail) in controlPointDetails {
                FieldDiagnostics.log.record("point_metadata", ["point_id": id, "source": detail.source ?? "",
                    "note": detail.note ?? "", "description_url": detail.descriptionURL?.absoluteString ?? ""])
            }
        }
    }
    @Published private(set) var pointResiduals: [String: ControlPointResidual] = [:]
    @Published private(set) var checkPointVerifications: [CheckPointVerification] = []
    @Published private(set) var sampledPoints: [String: Double] = [:]
    @Published private(set) var recaptureFeedback: [String: PointRecaptureFeedback] = [:]
    @Published private(set) var bearingInitialization: BearingInitializationResult?
    @Published private(set) var pendingBearingPointIDs: Set<String> = []
    /// Human labels ("Survey mark A") shown instead of raw point ids such as registry codes.
    @Published private(set) var pointNames = ControlPointNames()
    /// LiDAR scene depth during capture; on by default where supported, a stored user choice wins.
    static let captureDepthSupported: Bool = ARWorldTrackingConfiguration.supportsFrameSemantics(.sceneDepth)
    @Published var captureDepthEnabled = CaptureDepthPreference.load(from: .standard,
                                                                     supported: FieldModel.captureDepthSupported) {
        didSet { UserDefaults.standard.set(captureDepthEnabled, forKey: CaptureDepthPreference.key) }
    }
    private var captureDepthDiagnostics: [String: String] {
        CaptureDepthPreference.diagnosticFields(enabled: captureDepthEnabled, supported: Self.captureDepthSupported)
    }
    /// Field media capture (screenshots and short screen clips). Off by default: the camera may show passers-by.
    @Published var mediaCaptureEnabled = FieldMediaCapture.isEnabled {
        didSet {
            guard mediaCaptureEnabled != oldValue else { return }
            UserDefaults.standard.set(mediaCaptureEnabled, forKey: FieldMediaCapture.enabledKey)
            FieldDiagnostics.log.record("media_capture_setting", ["enabled": String(mediaCaptureEnabled)])
            // The camera view shows a recording indicator while this is on (see `FieldView.status`).
            if mediaCaptureEnabled {
                if isActive && !replayLoaded { FieldMediaCapture.shared.start() }
            } else {
                FieldMediaCapture.shared.stop()
            }
        }
    }
    @Published var opacity = 0.65
    @Published var selectedPoint = "" {
        didSet {
            guard selectedPoint != oldValue else { return }
            FieldDiagnostics.log.record("point_target", [
                "point_index": site?.controlPoints.firstIndex(where: { $0.id == selectedPoint }).map { String($0) } ?? "none",
                "recommended": String(selectedPoint == pointSelection.recommendedID),
                "visible_count": String(pointSelection.visible.count)])
        }
    }
    @Published var error: String? {
        didSet { if let error { FieldDiagnostics.log.record("user_error", ["text": error, "shown_text": visibleError]) } }
    }
    @Published private var compassIssue: String?
    @Published private(set) var siteFarFromGPS = false
    /// Short warning while the user stands inside a visible boundary wall ("Jsi uvnitř oblasti Cs-137."), or nil.
    @Published private(set) var wallWarning: String?
    /// Wall keys the user was inside at the last check, for the exit margin and change logging.
    private var insideWalls: Set<String> = []
    private var lastWallCheckTime = -Double.infinity
    @Published private(set) var needsDriftCapture = false

    func name(_ identifier: String) -> String { pointNames.name(identifier) }

    /// Distance to a ground point as shown in the calibration panel (filter estimate when calibrated, else GPS).
    func distance(to identifier: String) -> Double? {
        let selection = pointSelection
        return (selection.nearby + selection.retained + selection.other).first { $0.id == identifier }?.distance
    }

    /// A ground fit owns the alignment, so the GPS preparation banner has nothing left to say.
    var isControlPointCalibrated: Bool { filter.isControlPointCalibrated }
    var groundPoints: [ControlPoint] { site?.controlPoints.filter { $0.kind == .ground } ?? [] }
    var targets: [ControlPoint] { site?.controlPoints.filter { $0.kind == .distantTarget } ?? [] }
    var calibrationGeometryQuality: CalibrationGeometryQuality? {
        guard alignmentSession.sampledPointCount >= 2, let check = alignmentSession.calibrationCheck else { return nil }
        return CalibrationGeometryQuality.evaluate(check)
    }
    var quality: String {
        if let trackingText { return trackingText }
        if let compassIssue { return compassIssue }
        if !uncertainty.isFinite { return "Waiting for GPS and heading or two control points" }
        if uncertainty > 3 { return "Calibrate ground points; sight a distant target" }
        if uncertainty > 1 { return "Check another known point" }
        return "Estimated alignment only — check independent points"
    }

    /// Only actionable guidance belongs in the camera view; full status and estimates go to Diagnostics.
    var scanGuidance: String? {
        if replayLoaded { return "Přehrávání bez kamery" }
        if let trackingText { return trackingText }
        if groundPoints.isEmpty { return "Přidej body na mapě" }
        if busy { return "Drž iPad klidně" }
        if let calibrationRejectionGuidance { return calibrationRejectionGuidance }
        if alignmentSession.isAlignmentFrozen { return "Zarovnání je zmrazené, překalibruj body." }
        if let bearingInitializationGuidance { return bearingInitializationGuidance }
        if !filter.isControlPointCalibrated { return "AR body jsou orientační. Zaměř dvě skutečné značky." }
        if let id = alignmentSession.initialDriftPointID { return "Vrať se a zaměř znovu \(name(id))." }
        if needsDriftCapture {
            if let id = alignmentSession.nearestCapturedPointID { return "Zaměř znovu \(name(id))." }
            return "Zaměř znovu blízký bod."
        }
        return "Ověř nezávislý bod"
    }

    /// Short reason and action while tracking is not normal (capture stays blocked meanwhile).
    var trackingText: String? {
        TrackingGuidance.text(tracking: tracking, reason: replayLoaded ? nil : trackingReason)
    }

    private var calibrationRejectionGuidance: String? {
        guard alignmentSession.calibrationRejected else { return nil }
        if let suspect = alignmentSession.calibrationCheck?.suspectID {
            return "Body nesedí. Vrať bod \(name(suspect)) nebo resetuj."
        }
        if let pair = alignmentSession.calibrationCheck?.suspectPairIDs, pair.count == 2 {
            return "Body \(name(pair[0])) a \(name(pair[1])) nesedí, zaměř je znovu."
        }
        if let id = alignmentSession.nearestCapturedPointID {
            return "Zaměř znovu \(name(id)), pomalu. Potom ověř první bod."
        }
        return "Vrať poslední bod nebo resetuj."
    }

    private var bearingInitializationGuidance: String? {
        guard !filter.isInitialized else { return nil }
        if let result = bearingInitialization {
            switch result.status {
            case .insufficientBearings:
                let remaining = max(1, result.minimumRequired - result.observationCount)
                return remaining == 1
                    ? "Zamiř ještě 1 bod z jiného směru."
                    : "Zamiř ještě \(remaining) body z různých směrů."
            case .poorGeometry:
                return "Malý úhel směrů. Zamiř bod bokem."
            case .inconsistent:
                return "Směry nesedí. Zamiř další bod nebo resetuj."
            case .initialized:
                return nil
            }
        }
        if compassIssue != nil {
            return "Kompas je nepřesný. Zamiř 2–3 vzdálené body."
        }
        return nil
    }

    var visibleError: String {
        guard let error else { return "" }
        if error == GroundSampling.noGroundText(distance: nil, farHit: nil) { return error }
        if error == CaptureGeometry.grazingText || error == Self.sightingNeedsCaptureText { return error }
        if error == Self.sitePlacementNeedsGPSText { return "Přesun lokality potřebuje GPS a kompas. Dva body zaměříš i bez nich." }
        if error.hasPrefix("Ground unavailable. Walk closer to the check point") { return "Přibliž se ke kontrolnímu bodu a namiř na skutečnou značku." }
        if error.hasPrefix("Ground unavailable") { return "Zem nenalezena. Přibliž se a namiř níž, nebo zamiř směr." }
        if error.hasPrefix("Bearing already") { return "Směr už je uložen. Vrať ho a zamiř znovu." }
        if error.hasPrefix("Cannot undo this bearing") { return "Směr teď nejde vrátit. Počkej na normální sledování." }
        if error.hasPrefix("Sighting point") { return "Bod je pro směrové zaměření příliš blízko. Ustup nebo vyber přesnější bod." }
        if error.hasPrefix("Sighting requires normal") { return "Počkej na normální sledování. Miř na osvětlenou texturovanou zem." }
        if error.hasPrefix("Sighting requires a less") { return "Miř na skutečný bod pod menším sklonem." }
        if error.hasPrefix("Sighting disagrees") { return "Směr nesedí. Ověř skutečný bod a zkus znovu." }
        if error.hasPrefix("Ground samples moved") { return "Drž iPad klidně a zkus bod znovu." }
        if error.contains("storage") || error.contains("recording size") { return "Zkontroluj volné místo a zopakuj akci." }
        if error.contains("Import") || error.contains("import") || error.contains("file") {
            return "Zkontroluj přístup a formát dat, pak je načti znovu."
        }
        if error.contains("Aim the camera") { return "Namiř podél země na druhý bod." }
        if error.contains("Camera") || error.contains("camera") || error.contains("World tracking") {
            return "Povol kameru a restartuj živý režim."
        }
        if error.contains("GPS") || error.contains("heading") { return "Počkej na polohu a směr. Pak zkus znovu." }
        if error.contains("target over 30") { return "Zvol cíl vzdálený přes 30 m." }
        if error.contains("exclude") { return "Ponech alespoň dva různé zaměřené body." }
        if error.contains("recording") || error.contains("record") { return "Zastav záznam a zkus znovu." }
        if error.contains("tracking") || error.contains("sample") { return "Namiř na zem a zkus znovu." }
        return "Akci zopakuj. Pokud selže, restartuj živý režim."
    }

    init() {
        FieldDiagnostics.startRun("app_launch", extra: captureDepthDiagnostics)
        FieldMediaCapture.shared.attach(camera.view)
        FieldDiagnostics.log.record("status", ["text": status])
        NotificationCenter.default.publisher(for: ProcessInfo.thermalStateDidChangeNotification)
            .receive(on: DispatchQueue.main)
            .sink { _ in
                MainActor.assumeIsolated {
                    FieldDiagnostics.log.record("thermal_state", ["state": String(ProcessInfo.processInfo.thermalState.rawValue)])
                }
            }.store(in: &lifecycleObservers)
        NotificationCenter.default.publisher(for: UIApplication.didReceiveMemoryWarningNotification)
            .receive(on: DispatchQueue.main)
            .sink { [weak self] _ in
                MainActor.assumeIsolated {
                    FieldDiagnostics.log.record("memory_warning")
                    self?.recordMemoryFootprint(trigger: .memoryWarning)
                }
            }.store(in: &lifecycleObservers)
        renderer = OverlayRenderer(view: camera.view)
        camera.onPose = { [weak self] sample in self?.receive(sample) }
        camera.onFailure = { [weak self] message in
            guard let self else { return }
            self.status = message
            self.error = message
            self.needsReset = true
            self.alignmentSession.invalidatePose()
            self.tracking = "unavailable"
            self.hideOverlay()
        }
        camera.onInterruption = { [weak self] in
            guard let self else { return }
            self.calibrationTask?.cancel()
            self.alignmentSession.invalidatePose()
            self.tracking = "unavailable"
            self.hideOverlay()
        }
        camera.onReset = { [weak self] clearCalibration in
            self?.needsReset = false
            self?.sessionReset(at: ProcessInfo.processInfo.systemUptime, clearCalibration: clearCalibration ? true : nil)
        }
        camera.shouldResumeAfterInterruption = { [weak self] in
            guard let self else { return false }
            return self.isActive && !self.replayLoaded
        }
        location.onGPS = { [weak self] value, time in
            guard let self, self.isActive, !self.replayLoaded else { return }
            if value.horizontalAccuracy > 0 {
                self.lastFix = (Projection.utm33(lat: value.coordinate.latitude, lon: value.coordinate.longitude), value.horizontalAccuracy, time)
            }
            FieldDiagnostics.log.record("gnss", ["latitude": String(value.coordinate.latitude),
                "longitude": String(value.coordinate.longitude), "horizontal_accuracy_m": String(value.horizontalAccuracy)])
            self.refreshSiteProximity()
            self.accept(.gps(t: time, lat: value.coordinate.latitude, lon: value.coordinate.longitude, hAcc: value.horizontalAccuracy))
            self.nearby.update(value)
        }
        location.onHeading = { [weak self] value, time in
            guard let self, self.isActive, !self.replayLoaded else { return }
            FieldDiagnostics.log.record("heading", ["true_heading_deg": String(value.trueHeading),
                "accuracy_deg": String(value.headingAccuracy)])
            self.accept(.heading(t: time, trueDeg: value.trueHeading, accDeg: value.headingAccuracy))
        }
        location.onStatus = { [weak self] value in
            guard let self, self.locationStatus != value else { return }
            self.locationStatus = value
        }
        if loadFromDocuments() { return }
        do {
            guard let siteURL = Bundle.main.url(forResource: "site", withExtension: "json"),
                  let layerURL = Bundle.main.url(forResource: "isolines", withExtension: "geojson") else {
                throw RecordingError.invalidContext
            }
            try configure(site: SitePackage.load(Data(contentsOf: siteURL)), geoJSON: Data(contentsOf: layerURL))
            status = "SYNTHETIC DEMO — not a measured radiation map. Import your own site."
        } catch { self.error = "Cannot load the bundled demo. Reinstall the app or import valid site data." }
    }

    deinit { memoryTask?.cancel() }

    private func loadFromDocuments() -> Bool {
        if restoreSession() { return true }
        guard let directory = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first else { return false }
        let siteURL = directory.appendingPathComponent("site.json")
        guard FileManager.default.fileExists(atPath: siteURL.path) else { return false }
        do {
            guard try siteURL.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0 <= FieldRecording.maximumBytes else {
                throw RecordingError.oversizedRecording
            }
            try configure(site: SitePackage.load(Data(contentsOf: siteURL)), geoJSON: LayerImport.empty)
            status = "Site loaded. Import layers for this run and calibrate."
            return true
        } catch {
            self.error = "Cannot load saved site data. Using the bundled synthetic demo."
            return false
        }
    }

    /// Restores reference points only. Previous scan imports stay on disk for explicit import or replay.
    private func restoreSession() -> Bool {
        guard let url = Self.sessionURL, FileManager.default.fileExists(atPath: url.path) else { return false }
        do {
            let session = try FieldSession.decode(Data(contentsOf: url)).newRun
            try configure(site: session.site, geoJSON: session.geoJSON)
            controlPointDetails = [:]
            preserveSiteOnImport = session.keepSite
            resultsFolders = session.resultsFolders
            status = "Site restored. Import layers for this run and calibrate."
            return true
        } catch {
            self.error = "Cannot reload the remembered site. Import the site again."
            return false
        }
    }

    /// Remembers the current site, GeoJSON layers and results folders for the next launch.
    private func saveSession() {
        guard let site, let url = Self.sessionURL else { return }
        let session = FieldSession(site: site, keepSite: preserveSiteOnImport, geoJSON: rawGeoJSON, resultsFolders: resultsFolders)
        do { try session.encoded().write(to: url, options: .atomic) } catch {
            self.error = "Cannot remember the imported data for the next launch. Check available storage."
        }
    }

    func activate() {
        guard !isActive else { return }
        isActive = true
        renderer?.resume()
        nearby.resume()
        startMemorySampling()
        guard !replayLoaded else { return }
        camera.start(reset: needsReset)
        needsReset = false
        location.start()
        FieldMediaCapture.shared.start()
    }

    func deactivate() {
        frozenBearingFrame = nil
        isActive = false
        siteFarFromGPS = false
        renderer?.suspend()
        nearby.suspend()
        stopMemorySampling()
        replayTask?.cancel()
        replaying = false
        calibrationTask?.cancel()
        camera.pause()
        location.stop()
        FieldMediaCapture.shared.stop()
        stopRecording()
        FieldDiagnostics.log.record("app_inactive")
        FieldDiagnostics.log.flush()
        alignmentSession.invalidatePose()
        tracking = "unavailable"
        // A pause keeps the AR world. Resume by relocalizing rather than discarding a valid calibration.
        hideOverlay()
    }

    private func configure(site: SitePackage, geoJSON: Data, append: Bool = false, imported: [DoseLayer]? = nil) throws {
        let sourceFrame = SiteFrame(origin: site.origin)
        let loaded = try imported ?? GeoJSONLoader.loadIsolines(geoJSON, frame: sourceFrame)
        let count = loaded.reduce(0) { $0 + $1.polygons.flatMap { $0 }.reduce(0) { $0 + $1.count } }
        guard count <= GeoJSONLoader.maximumVertices else { throw RecordingError.oversizedRecording }
        let transformed = try LayerCollection.adding(loaded.map { site.placed($0) }, to: append ? layers : [])
        let allPoints = transformed.flatMap { $0.polygons.flatMap { $0.flatMap { $0 } } }
        guard allPoints.allSatisfy({ hypot($0.e, $0.n) < 10000 }) else { throw RecordingError.invalidContext }
        let combinedGeoJSON = append ? try LayerImport.merged(rawGeoJSON, geoJSON) : geoJSON
        let previousVisible = Set(layers.indices.filter { layerVisible($0) })
        let previousCount = layers.count
        self.site = site
        pointNames = ControlPointNames(points: site.controlPoints)
        for point in site.controlPoints {
            FieldDiagnostics.log.record("point_details", ["id": point.id, "name": pointNames.name(point.id),
                "sigma_m": String(point.sigma), "note": point.note ?? "", "kind": String(describing: point.kind),
                "origin": pointOrigin(point).label])
        }
        sourceLayers = append ? sourceLayers + loaded : loaded
        rawGeoJSON = combinedGeoJSON
        layers = transformed
        boundaryEnvelope = BoundaryEnvelope.corners(allPoints)
        demo = site.synthetic == true || transformed.contains { $0.properties["synthetic"] == "true" }
        resetFilter()
        selectedPoint = site.controlPoints.first?.id ?? ""
        renderer?.load(transformed)
        resetWallWarning()
        if append, let renderer {
            // Earlier layers keep their visibility; added layers start in the default state (nuclides off).
            let added = Set(ARLayerVisibility.defaultVisible(transformed).filter { $0 >= previousCount })
            renderer.visibleLayers = previousVisible.union(added)
        }
        logNuclideLayers(transformed)
        let markerFrame = SiteFrame(origin: site.relocation?.apply(site.origin) ?? site.origin)
        renderer?.loadMarkers(markerPoints(for: site, frame: markerFrame, relocation: site.relocation))
    }

    private func markerPoints(for site: SitePackage, frame: SiteFrame, relocation: SitePackage.Relocation?) -> [OverlayRenderer.Marker] {
        let points = site.controlPoints.filter { $0.kind == .ground }.map { point in
            OverlayRenderer.Marker(id: point.id, label: pointNames.name(point.id),
                                   map: frame.local(relocation?.apply(point.utm) ?? point.utm))
        }
        // Shown-only markers (TEST) share the frame but are never control points.
        let shown = site.shownMarkers.map { marker in
            OverlayRenderer.Marker(id: marker.id, label: marker.name, map: frame.local(site.shownPosition(of: marker)),
                                   isSiteMarker: true)
        }
        return points + shown
    }

    private func resetFilter() {
        alignmentSession = FieldAlignmentSession(site: site ?? SitePackage(origin: frame.origin))
        lastFix = nil
        siteFarFromGPS = false
        lastSelectionTime = -.infinity
        smoother = RenderSmoother(timeConstant: 0.35, maximumAngularSpeedDegrees: 30)
        tracking = "unavailable"
        needsDriftCapture = false
        groundHeight = nil
        groundTime = -.infinity
        lastPoseTime = -.infinity
        telemetry.update(uncertainty: .infinity, sigmaPosition: .infinity, sigmaDegrees: .infinity)
        compassIssue = nil
        sampledPoints = [:]
        recaptureFeedback = [:]
        checkPointVerifications = []
        pointResiduals = [:]
        bearingInitialization = nil
        pendingBearingPointIDs = []
        refreshPointSelection()
    }

    func importFile(_ url: URL, kind: ImportKind) {
        guard !recording, !busy else { error = "Stop recording or calibration before importing."; return }
        let access = url.startAccessingSecurityScopedResource()
        defer { if access { url.stopAccessingSecurityScopedResource() } }
        do {
            if kind == .results {
                guard !replayLoaded else { throw RecordingError.invalidContext }
                let packageSite = try AnalysisResultsFolder.packageSite(url)
                let decision = ResultsImportDecision.decide(packageSite: packageSite, currentSite: site,
                                                            hasLayers: !layers.isEmpty, siteIsPinned: preserveSiteOnImport)
                let appending: Bool
                let loadSite: SitePackage?
                switch decision {
                case .replaceSite: appending = false; loadSite = packageSite
                case let .keepCurrentSite(append): appending = append; loadSite = site
                case .manifestGrid: appending = false; loadSite = nil
                }
                let package = try LayerImport.results(url, site: loadSite)
                try configure(site: package.site, geoJSON: LayerImport.empty, append: appending, imported: package.layers)
                controlPointDetails = appending ? controlPointDetails.merging(package.controlPointDetails) { _, new in new } : package.controlPointDetails
                if !appending { resultsFolders = [] }
                let points = package.site.controlPoints.filter { $0.kind == .ground }.count
                switch decision {
                case .replaceSite:
                    // The package's own site.json wins over any remembered or edited site, so its points load.
                    preserveSiteOnImport = true
                    status = "Loaded the folder's site.json with \(points) ground point(s) and \(layers.count) layers. "
                        + "The previous site and its layers were replaced."
                case .keepCurrentSite(append: true):
                    status = "Analysis layers added to the current site (\(points) ground point(s))."
                case .keepCurrentSite(append: false):
                    status = "Analysis layers loaded on the current site (\(points) ground point(s))."
                case .manifestGrid:
                    preserveSiteOnImport = false
                    status = "Analysis layers loaded. The folder has no site.json, so there are no control points: "
                        + "add points on the map or import a site.json."
                }
                if let folder = LayerImport.bookmark(url) {
                    resultsFolders = Array((resultsFolders + [folder]).suffix(FieldSession.maximumResultsFolders))
                } else {
                    status += " This folder cannot be reopened at the next launch."
                }
                saveSession()
                camera.start(reset: true)
                return
            }
            let size = try url.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0
            guard size <= FieldRecording.maximumBytes else { throw RecordingError.oversizedRecording }
            let data = try Data(contentsOf: url)
            if kind == .replay { try startReplay(data); return }
            guard !replayLoaded else { throw RecordingError.invalidContext }
            if kind == .site {
                let newSite = try SitePackage.load(data)
                try configure(site: newSite, geoJSON: Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8))
                controlPointDetails = [:]
                preserveSiteOnImport = true
                resultsFolders = []
                saveSession()
                let points = newSite.controlPoints.filter { $0.kind == .ground }.count
                status = "Site loaded with \(points) ground point(s); the previous site and layers were replaced. Import layers next."
            } else {
                guard let site else { throw RecordingError.invalidContext }
                try configure(site: site, geoJSON: LayerImport.tagged(data, title: url.deletingPathExtension().lastPathComponent), append: true)
                saveSession()
                status = "Loaded \(layers.count) layers. Calibrate using known control points."
            }
            camera.start(reset: true)
        } catch { self.error = "Import failed. Check the file format, size, and site coordinates." }
    }

    private func receive(_ sample: PoseSample) {
        guard isActive, !replayLoaded else { return }
        if trackingReason != sample.trackingReason { trackingReason = sample.trackingReason }
        let event = SensorEvent.arPose(t: sample.timestamp, x: Double(sample.position.x), y: Double(sample.position.y), z: Double(sample.position.z), yaw: sample.headingYaw, tracking: sample.tracking)
        guard accept(event) == .pose else { return }
        if !filter.isControlPointCalibrated, sample.tracking == "normal", let ground = camera.groundHit(at: CGPoint(x: camera.view.bounds.midX, y: camera.view.bounds.height * 0.85)),
           simd_distance(ground, sample.position) < 8, ground.y < sample.position.y - 0.3 {
            groundHeight = ground.y
            groundTime = sample.timestamp
        }
        refresh(time: sample.timestamp)
    }

    @discardableResult
    private func accept(_ event: SensorEvent, record: Bool = true, worldID: UUID? = nil, captureSource: String = "recording") -> FieldAlignmentSession.Outcome {
        guard worldID == nil || worldID == alignmentSession.worldID else { return .ignored }
        if record { append(.sensor(event)) }
        let previous = filter.alignment
        let wasInitialized = filter.isInitialized
        let wasCalibrated = filter.isControlPointCalibrated
        let hadPosition = filter.hasPositionEstimate
        let hadHeading = filter.hasHeadingEstimate
        let previousRMS: Double?
        if case .arPose = event { previousRMS = nil } else { previousRMS = calibrationRMS }
        if case let .controlTap(_, identifier, x, _, z, _, _) = event, !ControlPoint.isCheckPointID(identifier) {
            var checkpointError: Double?
            if wasCalibrated, let site, let point = site.controlPoints.first(where: { $0.id == identifier && !$0.isCheckPoint }) {
                let measured = previous.toMap(ARPlanar(arX: x, arZ: z))
                let known = frame.local(site.relocation?.apply(point.utm) ?? point.utm)
                checkpointError = hypot(measured.e - known.e, measured.n - known.n)
            }
            FieldDiagnostics.log.record("control_checkpoint", [
                "cumulative_distance_m": String(alignmentSession.driftGuidance.cumulativeDistance),
                "distance_since_control_m": String(alignmentSession.driftGuidance.distanceSinceControl),
                "checkpoint_error_before_refit_m": checkpointError.map { String($0) } ?? "unavailable",
                "world_id": alignmentSession.worldID.uuidString])
        }
        let result = alignmentSession.apply(.sensor(event), worldID: worldID ?? alignmentSession.worldID)
        let recommendCapture = alignmentSession.driftGuidance.shouldRecommendCapture(
            positionSigma: filter.sigmaPos, calibrated: filter.isControlPointCalibrated)
        if needsDriftCapture != recommendCapture { needsDriftCapture = recommendCapture }
        syncBearingInitializationState()
        if !wasInitialized, filter.isInitialized,
           let initResult = alignmentSession.bearingInitialization, initResult.status == .initialized {
            logBearingInitialization(initResult)
            smoother = RenderSmoother(timeConstant: 0.35, maximumAngularSpeedDegrees: 30)
            logAlignmentChange(from: previous, previousRMS: previousRMS, trigger: "bearing_initialization")
        }
        if result == .pose {
            let nextTracking = alignmentSession.pose?.tracking ?? "unavailable"
            if tracking != nextTracking { tracking = nextTracking }
        }
        let issue = alignmentSession.compassAccuracyDegrees.flatMap { accuracy in
            accuracy > GeoAlignFilter.maximumCompassAccuracyDegrees
                ? String(format: "Compass uncertainty %.0f° exceeds %.0f°. Move away from magnetic interference or use known control points.", accuracy, GeoAlignFilter.maximumCompassAccuracyDegrees)
                : nil
        }
        if compassIssue != issue { compassIssue = issue }
        if case let .checkPoint(verification) = result {
            checkPointVerifications = alignmentSession.checkPointVerifications
            let version: String = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "unknown"
            let fields: [String: String] = verification.diagnosticFields(source: captureSource, appVersion: version)
            FieldDiagnostics.log.record("check_point_verification", fields)
        }
        if case let .controlPoint(identifier, residual) = result {
            if alignmentSession.lastReplacedBearingID == identifier {
                // The ground sample is more precise, so it replaced the stored bearing of this point.
                syncBearingInitializationState()
                FieldDiagnostics.log.record("bearing_replaced_by_ground", ["point_id": identifier,
                    "point_name": name(identifier), "remaining_bearings": String(alignmentSession.bearingPointIDs.count)])
            }
            updatePointResiduals()
            // The first accepted fit replaces a coarse GPS estimate immediately. Later deliberate refits settle
            // quickly through the same smoother for both markers and layers instead of making the markers jump.
            // A tap that does not produce a fit yet (one point, or a rejected one) keeps the smoother, so the
            // overlay does not jump to the newest GPS alignment.
            if !wasCalibrated, filter.isControlPointCalibrated {
                smoother = RenderSmoother(timeConstant: 0.35, maximumAngularSpeedDegrees: 30)
                if case let .controlTap(time, _, _, height, _, _, _) = event {
                    groundHeight = Float(height)
                    groundTime = time
                }
            }
            let remaining = groundPoints.filter { !$0.isCheckPoint }.map(\.id).filter { sampledPoints[$0] == nil }
            status = calibrationRejectionGuidance ?? (String(format: "%@ recorded (fit residual %.1f cm, not independent accuracy). ", name(identifier), residual * 100)
                + (sampledPoints.count < 2
                    ? "Sample a second point to fix the rotation."
                    : "Orange markers show where the remaining points should lie\(remaining.isEmpty ? "." : ": " + remaining.map(name).joined(separator: ", ") + ".")"))
        }
        if let trigger = AlignmentChangeTrigger.name(for: result, hadPosition: hadPosition, hadHeading: hadHeading) {
            logAlignmentChange(from: previous, previousRMS: previousRMS, trigger: trigger)
        }
        return result
    }

    private var calibrationRMS: Double? {
        let residuals = alignmentSession.controlPointResiduals.values.filter { !$0.excluded }
        guard !residuals.isEmpty else { return nil }
        return sqrt(residuals.reduce(0) { $0 + $1.metres * $1.metres } / Double(residuals.count))
    }

    private func logAlignmentChange(from previous: Alignment, previousRMS: Double?, trigger: String) {
        let user = alignmentSession.pose?.planar ?? ARPlanar(x: 0, y: 0)
        let oldPosition = previous.toMap(user)
        let newPosition = filter.alignment.toMap(user)
        let deltaPosition: Double = hypot(newPosition.e - oldPosition.e, newPosition.n - oldPosition.n)
        let deltaTheta: Double = filter.alignment.theta - previous.theta
        let deltaHeadingDeg: Double = atan2(sin(deltaTheta), cos(deltaTheta)) * 180 / Double.pi
        var fields: [String: String] = ["trigger": trigger,
            "delta_position_at_user_m": String(deltaPosition),
            "delta_heading_deg": String(deltaHeadingDeg),
            "old_residual_rms_m": previousRMS.map { String($0) } ?? "unavailable",
            "new_residual_rms_m": calibrationRMS.map { String($0) } ?? "unavailable",
            "control_point_locked": String(filter.isControlPointCalibrated),
            "initialized": String(filter.isInitialized),
            "alignment_frozen": String(alignmentSession.isAlignmentFrozen)]
        // A re-sighted point replaces its earlier sample; older samples count less the farther the user walked.
        let replacement: ControlPointReplacement? = trigger == "control_point" ? alignmentSession.lastReplacement : nil
        fields["replaced_sample"] = String(replacement != nil)
        fields["replaced_point_id"] = replacement?.pointID ?? "none"
        fields["replaced_shift_m"] = replacement.map { String($0.shiftMetres) } ?? "unavailable"
        fields["replaced_walked_m"] = replacement.map { String($0.walkedSinceReplacedMetres) } ?? "unavailable"
        fields["oldest_sample_walked_m"] = alignmentSession.oldestSampleWalkedMetres.map { String($0) } ?? "unavailable"
        fields["tracking_degraded_sample_count"] = String(alignmentSession.degradedSampleCount)
        fields["degraded_aging_distance_m"] = String(alignmentSession.maximumDegradedAgingDistance)
        FieldDiagnostics.log.record("alignment_update", fields)
    }

    private func updatePointResiduals() {
        if alignmentSession.calibrationRejected { hideOverlay() }
        if let check = alignmentSession.calibrationCheck {
            let geometry = CalibrationGeometryQuality.evaluate(check)
            let errorM: Double = geometry.predictedHorizontalErrorM
            var fields: [String: String] = check.diagnosticFields
            fields["geometry_quality"] = geometry.grade.rawValue
            fields["geometry_working_distance_m"] = String(geometry.workingDistanceM)
            fields["geometry_predicted_horizontal_error_m"] = errorM.isFinite ? String(errorM) : "unavailable"
            let pointSigma: Double = check.maximumPointSigmaM
            fields["maximum_point_sigma_m"] = pointSigma.isFinite ? String(pointSigma) : "unavailable"
            FieldDiagnostics.log.record("calibration_check", fields)
        }
        pointResiduals = alignmentSession.controlPointResiduals
        for (id, residual) in pointResiduals {
            FieldDiagnostics.log.record("calibration_residual", ["point_id": id, "point_name": name(id),
                "residual_m": String(residual.metres), "excluded": String(residual.excluded),
                "suspicious": String(residual.suspicious), "needs_redo": String(residual.needsRedo)])
        }
        logAlignment("calibration_result")
        let acceptedIDs = alignmentSession.acceptedPointIDs
        sampledPoints = pointResiduals.filter { acceptedIDs.contains($0.key) }.mapValues(\.metres)
        syncBearingInitializationState()
        refreshPointSelection()
    }

    private func syncBearingInitializationState() {
        let latest = alignmentSession.bearingInitialization
        if bearingInitialization != latest { bearingInitialization = latest }
        let pending = alignmentSession.pendingBearingPointIDs
        if pendingBearingPointIDs != pending { pendingBearingPointIDs = pending }
    }

    private func logBearingInitialization(_ result: BearingInitializationResult) {
        var fields = result.diagnosticFields
        fields["world_id"] = alignmentSession.worldID.uuidString
        FieldDiagnostics.log.record("bearing_initialization", fields)
    }

    private func refreshSiteProximity() {
        let distance = site.flatMap {
            SiteGPSProximity.farDistance(site: $0, fix: lastFix?.utm, accuracy: lastFix?.accuracy,
                                       age: lastFix.map { ProcessInfo.processInfo.systemUptime - $0.time })
        }
        // A fix that cannot decide (stale between GPS updates, inaccurate) keeps the last verdict, so the warning
        // does not flicker off between updates.
        let verdict: Bool? = site.flatMap {
            SiteGPSProximity.isFar(site: $0, fix: lastFix?.utm, accuracy: lastFix?.accuracy,
                                   age: lastFix.map { ProcessInfo.processInfo.systemUptime - $0.time })
        }
        let isFar: Bool = !replayLoaded && site != nil && (verdict ?? siteFarFromGPS)
        if isFar, !siteFarFromGPS {
            FieldDiagnostics.log.record("site_far_from_gps", ["distance_m": distance.map { String(format: "%.0f", $0) } ?? "unavailable"])
        }
        if siteFarFromGPS != isFar { siteFarFromGPS = isFar }
    }

    private func refreshPointSelection() {
        refreshSiteProximity()
        guard let site else { return }
        let now = ProcessInfo.processInfo.systemUptime
        var fix = replayLoaded ? nil : lastFix
        // Once calibrated by ground points, the filter knows the user position better than raw GPS, so distances
        // to the points (and the "walk to the point" guidance) use it instead. An uncalibrated filter only echoes
        // GPS: repeated weak fixes shrink its sigma without making it right, so it must not upgrade the quality
        // that decides between ground capture and bearings.
        if !replayLoaded, filter.isControlPointCalibrated, let pose, tracking == "normal", filter.sigmaPos.isFinite,
           filter.sigmaPos < (fix?.accuracy ?? .infinity) {
            let user = filter.alignment.toMap(ARPlanar(arX: Double(pose.position.x), arZ: Double(pose.position.z)))
            fix = (frame.utm(user), max(1, filter.sigmaPos), now)
        }
        let selection = CalibrationSelection(site: site, position: fix?.utm, accuracy: fix?.accuracy,
                                             age: fix.map { now - $0.time }, retainedIDs: Set(pointResiduals.keys))
        if pointSelection != selection {
            pointSelection = selection
            FieldDiagnostics.log.record("point_selection", ["gps_quality": String(describing: selection.quality),
                "accuracy_m": selection.accuracy.map { String($0) } ?? "unknown",
                "visibility": "all_ground_points", "visible_count": String(selection.visible.count),
                "ordering": "cuzk_then_other_then_osm", "has_registry_points": String(selection.hasRegistryPoints),
                "nearby_count": String(selection.nearby.count), "far_or_uncertain_count": String(selection.other.count),
                "retained_count": String(selection.retained.count),
                "recommended_index": site.controlPoints.firstIndex(where: { $0.id == selection.recommendedID }).map { String($0) } ?? "none"])
            for entry in (selection.nearby + selection.retained + selection.other.filter { $0.id == selectedPoint }).prefix(40) {
                FieldDiagnostics.log.record("point_distance", ["point_id": entry.id,
                    "distance_m": entry.distance.map { String($0) } ?? "unknown"])
            }
        }
        lastSelectionTime = now
    }

    func pointOrigin(_ point: ControlPoint) -> ControlPointOrigin {
        ControlPointOrigin(point: point, siteIsSynthetic: site?.synthetic == true, source: controlPointDetails[point.id]?.source)
    }

    func excludePoint(_ identifier: String) {
        guard !recording, !busy, !replayLoaded, tracking == "normal" else { return }
        do {
            let previous = filter.alignment
            let previousRMS = calibrationRMS
            try alignmentSession.excludeControlPoint(identifier)
            updatePointResiduals()
            logAlignmentChange(from: previous, previousRMS: previousRMS, trigger: "exclude_point")
            status = calibrationRejectionGuidance ?? (alignmentSession.isAlignmentFrozen
                ? "\(name(identifier)) excluded. Too few consistent points remain: the last alignment is kept frozen. Sample points again."
                : "\(name(identifier)) excluded. Alignment refitted using the remaining sampled points.")
            if let pose { refresh(time: pose.timestamp) }
        } catch { self.error = "Cannot exclude this point. Keep at least two distinct sampled points and normal tracking." }
    }

    /// Clears every sampled and excluded point and restarts the alignment filter, keeping the site and layers.
    /// The AR session restarts too, so a recording logs the reset and replays it the same way.
    func resetCalibration() {
        frozenBearingFrame = nil
        guard !busy, !replayLoaded else { return }
        calibrationTask?.cancel()
        camera.start(reset: true, clearCalibration: true)
        status = "Calibration reset: all samples cleared. Wait for GPS and compass, then sample two well-separated points."
    }

    /// Forgets one sampled or excluded point, for example after sampling the wrong mark.
    func undoSample(_ identifier: String) {
        guard !recording, !busy, !replayLoaded, tracking == "normal" else { return }
        do {
            let previous = filter.alignment
            let previousRMS = calibrationRMS
            try alignmentSession.removeControlPoint(identifier)
            recaptureFeedback[identifier] = nil
            updatePointResiduals()
            logAlignmentChange(from: previous, previousRMS: previousRMS, trigger: "remove_point")
            if !filter.isControlPointCalibrated { groundTime = -.infinity }
            let next: String
            if alignmentSession.isAlignmentFrozen {
                next = "Too few consistent points remain: the last alignment is kept frozen. Sample points again."
            } else {
                next = sampledPoints.count < 2 ? "Sample two points to fix the rotation." : "Alignment refitted from the remaining points."
            }
            status = calibrationRejectionGuidance ?? ("\(name(identifier)) sample removed. " + next)
            if let pose { refresh(time: pose.timestamp) }
        } catch { self.error = "Cannot undo this sample now. Wait for normal tracking and try again." }
    }

    private func refresh(time: Double) {
        guard let pose else { return }
        if ProcessInfo.processInfo.systemUptime - lastSelectionTime >= 1 { refreshPointSelection() }
        let user = ARPlanar(arX: Double(pose.position.x), arZ: Double(pose.position.z))
        // Before initialization the filter alignment is a placeholder; easing from it would crawl across the
        // whole site origin offset after the first GPS fix, so the overlay snaps once the filter is ready.
        smoother.setResponse(alignmentSession.renderResponse)
        let shown = smoother.stepIfInitialized(target: filter.alignment, userAR: user, dt: time - lastPoseTime,
                                              isInitialized: filter.isInitialized)
            ?? (shown: filter.alignment, needsCrossfade: false)
        if filter.isInitialized, let snap = smoother.lastSnap {
            FieldDiagnostics.log.record("overlay_snap", ["reason": snap.rawValue,
                                                         "distance_m": String(smoother.lastSnapDistance)])
        }
        let radius = filter.isInitialized ? OverlayGeometry.uncertaintyRadius(boundaries: boundaryEnvelope, filter: filter, shown: shown.shown) : .infinity
        telemetry.update(uncertainty: radius, sigmaPosition: filter.sigmaPos, sigmaDegrees: filter.sigmaTheta * 180 / .pi)
        if time - lastDiagnosticsTime >= 1 {
            lastDiagnosticsTime = time
            logAlignment("alignment")
            FieldDiagnostics.log.record("overlay", ["margin_2sigma_m": String(radius), "crossfade": String(shown.needsCrossfade)])
        }
        if quality != lastDiagnosticQuality {
            lastDiagnosticQuality = quality
            FieldDiagnostics.log.record("quality", ["text": quality])
        }
        lastPoseTime = time
        let crossfadeStatus = "Large alignment correction: overlay hidden until it settles."
        if shown.needsCrossfade && status != crossfadeStatus { status = crossfadeStatus }
        let ground = filter.isControlPointCalibrated || time - groundTime < 3 ? groundHeight : nil
        let overlayEnabled: Bool = !replayLoaded && tracking == "normal" && filter.isInitialized
            && !alignmentSession.calibrationRejected && !shown.needsCrossfade
        renderer?.update(alignment: shown.shown, groundHeight: ground, radius: radius, opacity: opacity,
                         enabled: overlayEnabled)
        // Warn only while the walls themselves are drawn (the renderer hides them above a 20 m margin).
        let wallsDrawn: Bool = overlayEnabled && ground != nil && radius <= 20
        updateWallWarning(user: shown.shown.toMap(user), active: wallsDrawn, time: time)
        // Markers and layers share one displayed transform during explicit recalibration.
        renderer?.updateMarkers(alignment: shown.shown, groundHeight: ground, sampled: Set(sampledPoints.keys),
                                enabled: !replayLoaded && tracking == "normal" && filter.isInitialized
                                    && !alignmentSession.calibrationRejected,
                                recommendedID: pointSelection.recommendedID, calibrated: filter.isControlPointCalibrated)
    }

    private func logAlignment(_ event: String) {
        FieldDiagnostics.log.record(event, ["sigma_position_m": String(filter.sigmaPos),
            "cumulative_distance_m": String(alignmentSession.driftGuidance.cumulativeDistance),
            "distance_since_control_m": String(alignmentSession.driftGuidance.distanceSinceControl),
            "tracking_recovered": String(alignmentSession.driftGuidance.recoveredTracking),
            "drift_guidance": String(needsDriftCapture),
            "sigma_heading_deg": String(filter.sigmaTheta * 180 / .pi),
            "initialized": String(filter.isInitialized), "theta_rad": String(filter.alignment.theta),
            "translation_e_m": String(filter.alignment.t.e), "translation_n_m": String(filter.alignment.t.n),
            "world_id": alignmentSession.worldID.uuidString,
            "control_point_locked": String(filter.isControlPointCalibrated),
            "ground_height_m": groundHeight.map { String($0) } ?? "unavailable"])
    }

    private func hideOverlay() {
        renderer?.update(alignment: filter.alignment, groundHeight: nil, radius: .infinity, opacity: opacity, enabled: false)
        updateWallWarning(user: EN(e: 0, n: 0), active: false, time: lastPoseTime)
        renderer?.updateMarkers(alignment: filter.alignment, groundHeight: nil, sampled: [], enabled: false)
    }

    func resetLive() {
        frozenBearingFrame = nil
        replayTask?.cancel()
        calibrationTask?.cancel()
        replayTask = nil
        calibrationTask = nil
        stopRecording()
        recordingBytes = 0
        lastRecordTime = 0
        exportURL = nil
        busy = false
        replaying = false
        let leavingReplay = replayLoaded
        replayLoaded = false
        error = nil
        if leavingReplay { _ = restoreSession() }
        // Reference points are reusable. Imported scans, fitted samples and AR anchors belong to one run.
        if let site {
            do { try configure(site: site, geoJSON: LayerImport.empty) }
            catch { self.error = "Cannot start a clean run. Import the site again."; return }
        }
        resultsFolders = []
        controlPointDetails = [:]
        resetFilter()
        alignmentSession.startNewRun(at: ProcessInfo.processInfo.systemUptime)
        saveSession()
        hideOverlay()
        camera.start(reset: true)
        needsReset = false
        location.stop()
        location.start()
        // Leaving a replay resumes live media capture if it was enabled meanwhile; `start()` ignores repeats.
        if isActive { FieldMediaCapture.shared.start() }
        status = "New run started. Import this run's layers and calibrate again. Previous recordings are saved."
    }

    private func sessionReset(at time: Double, clearCalibration: Bool? = nil) {
        FieldDiagnostics.startRun("ar_reset", extra: captureDepthDiagnostics)
        lastDiagnosticsTime = -.infinity
        memorySchedule.reset()
        if isActive, memorySchedule.shouldRecord(at: ProcessInfo.processInfo.systemUptime) {
            recordMemoryFootprint(trigger: .periodic)
        }
        let record = FieldRecord.reset(t: time, clearCalibration: clearCalibration)
        let previous = filter.alignment
        let previousRMS = calibrationRMS
        guard alignmentSession.apply(record) == .reset else { return }
        logAlignmentChange(from: previous, previousRMS: previousRMS,
                           trigger: clearCalibration == true ? "calibration_reset" : "ar_reset")
        if clearCalibration == true { lastFix = nil }
        calibrationTask?.cancel()
        busy = false
        append(record)
        smoother = RenderSmoother(timeConstant: 0.35, maximumAngularSpeedDegrees: 30)
        compassIssue = nil
        sampledPoints = [:]
        recaptureFeedback = [:]
        checkPointVerifications = []
        pointResiduals = [:]
        bearingInitialization = nil
        pendingBearingPointIDs = []
        groundHeight = nil
        groundTime = -.infinity
        tracking = "unavailable"
        needsDriftCapture = false
        telemetry.update(uncertainty: .infinity, sigmaPosition: filter.sigmaPos, sigmaDegrees: filter.sigmaTheta * 180 / .pi)
        refreshPointSelection()
        lastPoseTime = -.infinity
        hideOverlay()
    }

    /// Outcome of the last bearing sighting, so the "Zamiř směr" attempt can log its result.
    @Published var frozenBearingFrame: FrozenBearingFrame?

    private var lastSighting: (accepted: Bool, reason: String)?
    /// Shown when a bearing cannot start the alignment on its own.
    static let sightingNeedsCaptureText = "Nejdřív zaměř jeden bod kamerou."

    /// The card shows a short hint toward a bearing; both "Zaměřit" and "Zamiř směr" stay available (issue #100).
    func suggestsBearing(_ point: ControlPoint) -> Bool {
        recommendedCapture(for: point) == .bearing
    }

    /// Only a usable position may recommend a bearing (issue #80, `PointCaptureMode`). A missed ground capture does
    /// not change it: the next ground attempt is always allowed. Check points are only ever measured on the ground.
    func recommendedCapture(for point: ControlPoint) -> PointCaptureMode {
        if point.isCheckPoint { return .ground }
        let selection = pointSelection
        return PointCaptureMode.recommended(distance: distance(to: point.id), quality: selection.quality,
                                            accuracy: selection.accuracy, pointSigma: point.sigma)
    }

    /// Distance shown on a point card: only a usable position may tell the user to walk to a point.
    func displayDistance(_ entry: CalibrationSelection.Entry) -> Double? {
        pointSelection.quality == .usable ? entry.distance : nil
    }

    var canVerifyCheckPoint: Bool { alignmentSession.canVerifyCheckPoint }

    /// Why a capture cannot start now, or nil. GPS is never a reason: two ground samples calibrate without it.
    private var captureBlockedReason: String? {
        if busy { return "busy" }
        if replayLoaded { return "replaying" }
        if tracking != "normal" { return "tracking_not_normal" }
        return nil
    }

    /// GPS preparation and filter state, logged with every capture and sighting attempt (issue #80).
    private var gpsAttemptFields: [String: String] {
        let preparation = location.gpsPreparation
        let selection = pointSelection
        return ["gps_phase": String(describing: preparation.phase),
                "gps_accuracy_m": preparation.accuracy.map { String($0) } ?? "unknown",
                "gps_selection_quality": selection.quality.rawValue,
                "filter_initialized": String(filter.isInitialized),
                "control_point_locked": String(filter.isControlPointCalibrated),
                "tracking": tracking]
    }

    func hasSighted(_ id: String) -> Bool {
        alignmentSession.bearingPointIDs.contains(id)
    }

    /// "Zamiř směr" on a ground point card. Logged as a capture attempt with source "bearing", so every card action
    /// has a `capture_attempt` and a `capture_result`.
    func sightBearing(_ id: String) {
        selectedPoint = id
        var attempt: [String: String] = gpsAttemptFields
        attempt["point_id"] = id
        attempt["point_name"] = name(id)
        attempt["capture_mode"] = "bearing"
        attempt["suggested_mode"] = groundPoints.first { $0.id == id }.map { recommendedCapture(for: $0).rawValue } ?? "none"
        attempt["had_bearing"] = String(hasSighted(id))
        attempt["blocked_reason"] = captureBlockedReason ?? "none"
        FieldDiagnostics.log.record("capture_attempt", attempt)
        guard !busy, !replayLoaded, tracking == "normal",
              let captured = FrozenBearingFrame.capture(controller: camera, pointID: id, worldID: alignmentSession.worldID) else {
            error = "Sighting requires normal tracking."
            FieldDiagnostics.log.record("capture_result", ["outcome": "rejected", "reason": "frame_unavailable", "source": "bearing"])
            return
        }
        frozenBearingFrame = captured
    }

    func saveFrozenBearing(_ captured: FrozenBearingFrame, measurement: FrozenBearingGeometry.Measurement, zoom: Double) {
        guard captured.worldID == alignmentSession.worldID else {
            frozenBearingFrame = nil
            error = "Sighting requires normal tracking."
            return
        }
        let id = captured.pointID
        selectedPoint = id
        lastSighting = nil
        sightTarget(frozen: captured, measurement: measurement, zoom: zoom)
        frozenBearingFrame = nil
        let sighting: (accepted: Bool, reason: String) = lastSighting ?? (accepted: false, reason: "unavailable")
        FieldDiagnostics.log.record("capture_result", ["point_id": id, "point_name": name(id),
            "outcome": sighting.accepted ? "accepted" : "rejected", "reason": sighting.reason, "source": "bearing",
            "sample_count": "0", "sample_spread_max_from_median_m": "unavailable"])
    }

    /// "Vrátit směr": withdraws the stored bearing of a point and rebuilds the filter from the remaining bearings,
    /// without resetting the calibration. Recorded, so a replay withdraws it at the same moment.
    func undoBearing(_ identifier: String) {
        guard !busy, !replayLoaded, tracking == "normal", hasSighted(identifier) else {
            error = "Cannot undo this bearing now. Wait for normal tracking and try again."
            return
        }
        let record = FieldRecord.removeBearing(t: ProcessInfo.processInfo.systemUptime, pointId: identifier)
        let previous = filter.alignment
        let previousRMS = calibrationRMS
        guard alignmentSession.apply(record) == .bearingRemoved(id: identifier) else {
            error = "Cannot undo this bearing now. Wait for normal tracking and try again."
            return
        }
        append(record)
        syncBearingInitializationState()
        updatePointResiduals()
        logAlignmentChange(from: previous, previousRMS: previousRMS, trigger: "remove_bearing")
        FieldDiagnostics.log.record("bearing_removed", ["point_id": identifier, "point_name": name(identifier),
            "remaining_bearings": String(alignmentSession.bearingPointIDs.count),
            "dropped_bearings": alignmentSession.lastWithdrawalDroppedIDs.sorted().joined(separator: ","),
            "filter_initialized": String(filter.isInitialized),
            "control_point_locked": String(filter.isControlPointCalibrated)])
        status = "Směr \(name(identifier)) vrácen."
        error = nil
        if let pose { refresh(time: pose.timestamp) }
    }
    func hasCoarseBearing(_ id: String) -> Bool { alignmentSession.sightedPointPrecisions[id] == .coarse }

    func calibrateGround() {
        let identifier = selectedPoint
        let selected: ControlPoint? = groundPoints.first { $0.id == identifier }
        let verificationBlocked: Bool = selected?.isCheckPoint == true && !canVerifyCheckPoint
        let pointBlockedReason: String? = verificationBlocked ? "verification_requires_calibration" : nil
        let blockedReason: String? = captureBlockedReason ?? pointBlockedReason ?? (selected == nil ? "point_not_selected" : nil)
        var attempt: [String: String] = gpsAttemptFields
        attempt["point_id"] = identifier
        attempt["point_name"] = name(identifier)
        attempt["capture_mode"] = selected == nil ? "none" : "ground"
        attempt["suggested_mode"] = selected.map { recommendedCapture(for: $0).rawValue } ?? "none"
        attempt["had_bearing"] = String(hasSighted(identifier))
        attempt["blocked_reason"] = blockedReason ?? "none"
        FieldDiagnostics.log.record("capture_attempt", attempt)
        guard blockedReason == nil else {
            FieldDiagnostics.log.record("capture_result", ["point_id": identifier, "point_name": name(identifier),
                "outcome": "blocked", "reason": blockedReason ?? "unknown", "source": "none",
                "replaced": "false",
                "sample_count": "0", "sample_spread_max_from_median_m": "unavailable"])
            return
        }
        let worldID = alignmentSession.worldID
        busy = true
        calibrationTask = Task { [weak self] in
            guard let self else { return }
            var outcome = "cancelled"
            var reason = "cancelled_or_tracking_lost"
            var captureRange: Double?
            var captureSigma: Double?
            var measurementSigma: Double?
            var replacement: ControlPointReplacement?
            var chosen: CaptureSource?
            var incidence: Double?
            var seen = Set<String>()
            var depthCaptureID: UUID?
            var samples: [SIMD3<Float>] = []
            defer {
                if let depthCaptureID { self.camera.endGroundCapture(depthCaptureID) }
                let diagnosticSamples = samples.map { SIMD3<Double>(Double($0.x), Double($0.y), Double($0.z)) }
                let summary = GroundCaptureSummary(samples: diagnosticSamples)
                if self.alignmentSession.worldID == worldID { self.busy = false }
                var fields: [String: String] = ["point_id": identifier, "point_name": self.name(identifier),
                    "outcome": outcome, "reason": reason, "source": chosen?.rawValue ?? "none",
                    "sources_seen": seen.sorted().joined(separator: ","),
                    "world_id": worldID.uuidString, "sample_count": String(summary.count)]
                fields["distance_m"] = captureRange.map { String($0) } ?? "unknown"
                fields["incidence_deg"] = incidence.map { String(format: "%.1f", $0) } ?? "unknown"
                fields["capture_sigma_m"] = captureSigma.map { String($0) } ?? "unknown"
                fields["catalog_sigma_m"] = self.groundPoints.first { $0.id == identifier }.map { String($0.sigma) } ?? "unknown"
                fields["sigma_m"] = measurementSigma.map { String($0) } ?? "unknown"
                fields["replaced"] = String(replacement != nil)
                fields["shift_m"] = replacement.map { String($0.shiftMetres) } ?? "unavailable"
                fields["walked_since_replaced_m"] = replacement.map { String($0.walkedSinceReplacedMetres) } ?? "unavailable"
                fields["sample_spread_max_from_median_m"] = summary.maximumDeviation.map { String($0) } ?? "unavailable"
                FieldDiagnostics.log.record("capture_result", fields)
            }
            guard !Task.isCancelled, self.alignmentSession.worldID == worldID else { return }
            if self.captureDepthEnabled { depthCaptureID = self.camera.beginGroundCapture() }
            // Every sample asks all sources; the attempt then uses one source for all its samples, so a switch
            // between an observed and an extrapolated plane can no longer make the samples disagree.
            var hitsBySource: [CaptureSource: [SIMD3<Float>]] = [:]
            var incidenceBySource: [CaptureSource: [Double]] = [:]
            var grazingRejected = false
            for _ in 0..<7 {
                guard !Task.isCancelled, self.tracking == "normal", self.alignmentSession.worldID == worldID else { return }
                let sample = self.camera.captureGroundHits()
                grazingRejected = grazingRejected || sample.grazingRejected
                if let pose = self.pose, !sample.hits.isEmpty {
                    for (source, hit) in sample.hits {
                        seen.insert(source.rawValue)
                        hitsBySource[source, default: []].append(hit)
                        if let angle = sample.incidence[source] { incidenceBySource[source, default: []].append(angle) }
                    }
                    let best: CaptureSource = sample.hits.keys.sorted().first ?? .planeEstimated
                    let range: Float = simd_distance(sample.hits[best] ?? pose.position, pose.position)
                    FieldDiagnostics.log.record("capture_raycast", ["point_id": identifier, "hit": "true",
                        "source": sample.hits.keys.sorted().map(\.rawValue).joined(separator: ","),
                        "distance_m": String(range), "grazing_rejected": String(sample.grazingRejected)])
                } else {
                    FieldDiagnostics.log.record("capture_raycast", ["point_id": identifier, "hit": "false",
                        "source": "none", "grazing_rejected": String(sample.grazingRejected)])
                }
                do { try await Task.sleep(for: .milliseconds(100)) } catch { return }
            }
            guard !Task.isCancelled, self.alignmentSession.worldID == worldID, let pose = self.pose else { return }
            let counts: [CaptureSource: Int] = hitsBySource.mapValues(\.count)
            guard let source = CaptureSourceSelection.choose(counts: counts, minimumCount: 5) else {
                outcome = "miss"
                if grazingRejected {
                    reason = "grazing_or_far_extrapolated_plane"
                    self.error = CaptureGeometry.grazingText
                } else {
                    reason = "insufficient_ground_hits"
                    self.error = selected?.isCheckPoint == true
                        ? "Ground unavailable. Walk closer to the check point and aim at the physical mark."
                        : "Ground unavailable. Walk closer and aim lower, or sight a bearing instead."
                }
                return
            }
            chosen = source
            samples = hitsBySource[source] ?? []
            let angles: [Double] = (incidenceBySource[source] ?? []).sorted()
            incidence = angles.isEmpty ? nil : angles[angles.count / 2]
            let ranges: [Float] = samples.map { simd_distance($0, pose.position) }.sorted()
            let middle = samples.count / 2
            let xs: [Float] = samples.map(\.x).sorted()
            let ys: [Float] = samples.map(\.y).sorted()
            let zs: [Float] = samples.map(\.z).sorted()
            let hit = SIMD3<Float>(xs[middle], ys[middle], zs[middle])
            let range = Double(ranges[ranges.count / 2])
            captureRange = range
            // Far hits jitter more, so the stability bound grows with range (25 cm up to 8 m).
            let spread = Float(max(0.25, 0.25 + 0.03 * (range - GroundSampling.comfortableRange)))
            guard samples.allSatisfy({ simd_distance($0, hit) < spread }) else {
                outcome = "rejected"
                reason = "unstable_ground_hits"
                self.error = String(format: "Ground samples moved by more than %.0f cm. Hold the crosshair still on the mark, "
                    + "or walk closer (now %.0f m away).", spread * 100, range)
                return
            }
            let deviations: [Double] = samples.map { Double(hypot($0.x - hit.x, $0.z - hit.z)) }
            let capture = CaptureSigma.capture(source: source, range: range, deviations: deviations)
            captureSigma = capture
            measurementSigma = self.groundPoints.first { $0.id == identifier }
                .map { GroundSampling.sigma(pointSigma: $0.sigma, range: range, captureSigma: capture) }
            let record = SensorEvent.controlTap(t: ProcessInfo.processInfo.systemUptime, pointId: identifier,
                x: Double(hit.x), y: Double(hit.y), z: Double(hit.z), range: range, captureSigma: capture)
            let result = self.accept(record, worldID: worldID, captureSource: source.rawValue)
            let captureResult = self.alignmentSession.captureResult(for: result)
            outcome = captureResult.outcome
            reason = captureResult.reason
            if outcome == "accepted", let info = self.alignmentSession.lastReplacement, info.pointID == identifier {
                replacement = info
                self.recaptureFeedback[identifier] = PointRecaptureFeedback(shiftMetres: info.shiftMetres)
            }
            if outcome == "accepted", let warning = GroundSampling.rangeWarning(range: range), self.sampledPoints[identifier] != nil {
                self.status += " " + warning
            }
        }
    }

    func sightTarget(frozen: FrozenBearingFrame? = nil,
                     measurement: FrozenBearingGeometry.Measurement? = nil, zoom: Double = 1) {
        let identifier = selectedPoint
        let aimSigma = measurement?.aimSigmaRad ?? BearingSighting.aimSigmaRad
        let replaced = hasSighted(identifier)
        var range: Double?
        var angularSigma: Double?
        var precision: BearingSighting.Precision?
        var reason = "unavailable_pose_or_point"
        var accepted = false
        defer {
            lastSighting = (accepted: accepted, reason: reason)
            var fields: [String: String] = ["point_id": identifier, "accepted": String(accepted), "reason": reason]
            fields["distance_m"] = range.map { String($0) } ?? "unknown"
            fields["angular_sigma_rad"] = angularSigma.map { String($0) } ?? "unknown"
            fields["precision"] = precision?.rawValue ?? "unavailable"
            fields["aim_mode"] = frozen == nil ? "live_crosshair" : "frozen_frame"
            fields["zoom"] = String(zoom)
            fields["pixel_sigma"] = measurement.map { String($0.pixelSigma) } ?? "unavailable"
            fields["aim_sigma_rad"] = String(aimSigma)
            fields["operation"] = replaced ? "replaced" : "new"
            fields.merge(gpsAttemptFields) { current, _ in current }
            FieldDiagnostics.log.record("bearing_sighting", fields)
        }
        let blockedReason: String?
        if busy { blockedReason = "busy" }
        else if replayLoaded { blockedReason = "replaying" }
        else if tracking != "normal" { blockedReason = "tracking_not_normal" }
        else { blockedReason = nil }
        if let blockedReason {
            reason = blockedReason
            error = "Sighting requires normal tracking."
            return
        }
        guard let site, let pose, let point = site.controlPoints.first(where: { $0.id == identifier }) else {
            error = "Sighting requires normal tracking."
            return
        }
        guard !point.isCheckPoint else { reason = "independent_check_point"; return }
        let time = ProcessInfo.processInfo.systemUptime
        guard abs(time - pose.timestamp) < 1 else {
            reason = "stale_pose"
            error = "Sighting requires normal tracking."
            return
        }
        let wasInitialized = filter.isInitialized
        let target = frame.local(site.relocation?.apply(point.utm) ?? point.utm)
        let userEstimate: EN? = wasInitialized
            ? filter.alignment.toMap(frozen?.station ?? ARPlanar(arX: Double(pose.position.x), arZ: Double(pose.position.z)))
            : filter.positionEstimate
        let distance: Double? = userEstimate.map { hypot(target.e - $0.e, target.n - $0.n) }
        if let distance, distance.isFinite {
            range = distance
            if distance > 0 {
                angularSigma = hypot(aimSigma, atan(point.sigma / distance))
                precision = angularSigma.flatMap { BearingSighting.precision(angularSigma: $0) }
            }
        }
        guard !alignmentSession.calibrationRejected, alignmentSession.controlPointResiduals[identifier] == nil else {
            reason = alignmentSession.calibrationRejected ? "calibration_rejected" : "ground_already_sampled"
            error = "Sighting disagrees with the alignment. Check the physical point and try again."
            return
        }
        if wasInitialized {
            guard let distance, BearingSighting.angularSigma(pointSigma: point.sigma, distance: distance, aimSigma: aimSigma) != nil else {
                reason = "point_angular_uncertainty"
                error = "Sighting point is too close for its coordinate accuracy. Use a more accurate point or stand farther away."
                return
            }
        } else if let distance, distance.isFinite, filter.sigmaPos.isFinite {
            let minimum = BearingSighting.minimumDistance(pointSigma: point.sigma)
            guard distance + 2 * filter.sigmaPos >= minimum else {
                reason = "point_angular_uncertainty"
                error = "Sighting point is too close for its coordinate accuracy. Use a more accurate point or stand farther away."
                return
            }
        }
        let azimuth: Double
        if let measurement {
            azimuth = measurement.azimuthAR
        } else {
            guard let ray = camera.sightRay(), hypot(ray.x, ray.z) > 0.2 else {
                reason = "missing_or_steep_ray"
                error = "Sighting requires a less steep view of the physical point."
                return
            }
            let planar = ARPlanar(arX: Double(ray.x), arZ: Double(ray.z))
            azimuth = atan2(planar.y, planar.x)
        }
        let record = FieldRecord.bearing(t: time, pointId: identifier, azimuthAR: azimuth,
                                         aimSigmaRad: measurement?.aimSigmaRad, userAR: frozen?.station)
        let previous = filter.alignment
        let previousRMS = calibrationRMS
        guard alignmentSession.apply(record) == .bearing else {
            reason = wasInitialized ? "filter_gate" : "filter_gate_uninitialized"
            error = wasInitialized
                ? "Sighting disagrees with the alignment. Check the physical point and try again."
                : Self.sightingNeedsCaptureText
            return
        }
        accepted = true
        syncBearingInitializationState()
        append(record)
        if !wasInitialized {
            if let initResult = alignmentSession.bearingInitialization {
                logBearingInitialization(initResult)
                reason = initResult.status.rawValue
            } else {
                reason = "accepted"
            }
            syncBearingInitializationState()
            if filter.isInitialized {
                smoother = RenderSmoother(timeConstant: 0.35, maximumAngularSpeedDegrees: 30)
                updatePointResiduals()
                logAlignmentChange(from: previous, previousRMS: previousRMS, trigger: "bearing_initialization")
                refresh(time: time)
                status = "Heading initialized from bearings. Verify on an independent point or sample two ground points."
            } else {
                status = bearingInitializationGuidance ?? "Bearing stored for heading initialization."
            }
        } else {
            reason = "accepted"
            updatePointResiduals()
            logAlignmentChange(from: previous, previousRMS: previousRMS, trigger: "bearing_sighting")
            status = precision == .coarse
                ? "Uložen hrubý směr. Ověř nezávislý bod."
                : "Bearing recorded. Sight another well-separated point, then verify independently."
        }
        error = nil
    }

    /// Moves the site (control points and all layers) for a test away from the surveyed location: the first ground point
    /// goes to the current GPS fix and the second lies in the camera direction. GPS and compass only set this rough
    /// placement; sampling the taped ground points afterwards fixes the overlay to them.
    func placeSiteHere() {
        guard !recording, !busy, !replayLoaded, let site, groundPoints.count >= 2 else {
            logSitePlacement(blockedReason: "busy_recording_replay_or_points"); return
        }
        guard tracking == "normal", filter.isInitialized, filter.sigmaTheta * 180 / .pi < 30, let pose else {
            logSitePlacement(blockedReason: tracking != "normal" ? "tracking_not_normal" : "filter_not_initialized")
            error = Self.sitePlacementNeedsGPSText; return
        }
        guard let fix = lastFix, fix.accuracy <= 25, pose.timestamp - fix.time < 15 else {
            logSitePlacement(blockedReason: "no_recent_gps_fix")
            error = Self.sitePlacementNeedsGPSText; return
        }
        logSitePlacement(blockedReason: nil)
        guard let ray = camera.sightRay(), hypot(ray.x, ray.z) > 0.2 else {
            error = "Aim the camera along the ground toward the second point."; return
        }
        let alignment = filter.alignment
        let start = alignment.toMap(ARPlanar(x: 0, y: 0))
        let end = alignment.toMap(ARPlanar(arX: Double(ray.x), arZ: Double(ray.z)))
        let bearing = atan2(end.e - start.e, end.n - start.n) * 180 / .pi
        let anchor = groundPoints[0].id, toward = groundPoints[1].id
        do {
            let placed = try site.placed(anchor: anchor, toward: toward, at: fix.utm, bearingDeg: bearing)
            try configure(site: placed, geoJSON: rawGeoJSON, imported: sourceLayers)
            preserveSiteOnImport = true
            saveSession()
            camera.start(reset: true)
            status = String(format: "Site placed: %@ at your GPS position (±%.0f m), %@ toward bearing %.0f°. Now sample %@ and %@ on the tape.",
                            name(anchor), fix.accuracy, name(toward), (bearing + 360).truncatingRemainder(dividingBy: 360), name(anchor), name(toward))
        } catch { self.error = "Cannot place the site here. Check that the site has two distinct ground points." }
    }

    /// Moving the site for a test away from it needs GPS and the compass; calibrating at the real site does not.
    static let sitePlacementNeedsGPSText = "Site placement needs GPS and compass. Calibrating with two points works without them."

    private func logSitePlacement(blockedReason: String?) {
        var fields: [String: String] = gpsAttemptFields
        fields["outcome"] = blockedReason == nil ? "started" : "blocked"
        fields["blocked_reason"] = blockedReason ?? "none"
        FieldDiagnostics.log.record("site_placement_attempt", fields)
    }

    /// Single entry point for swapping in an edited copy of the current site (control points added or removed),
    /// keeping all imported layers. The alignment session is built for one site, so calibration restarts.
    func replaceSite(_ edited: SitePackage) throws {
        guard !recording, !busy, !replayLoaded, let site, edited.hasSamePlacement(as: site) else {
            throw RecordingError.invalidContext
        }
        let selected = selectedPoint
        try configure(site: edited, geoJSON: rawGeoJSON, imported: sourceLayers)
        if edited.controlPoints.contains(where: { $0.id == selected }) { selectedPoint = selected }
        preserveSiteOnImport = true
        saveSession()
        camera.start(reset: true)
        status = "Control points edited. Calibration restarted: sample the ground points again."
    }

    /// Card details (source, description sheet) for a point added from a nearby registry; kept in memory only.
    func rememberDetail(_ detail: ControlPointDetail, for identifier: String) {
        controlPointDetails[identifier] = detail
    }

    /// Which nuclide layers were loaded and drawn, without coordinates.
    private func logNuclideLayers(_ layers: [DoseLayer]) {
        logWalls()
        let legend: [NuclideLayers.LegendEntry] = NuclideLayers.legend(layers)
        guard !legend.isEmpty else { return }
        for entry in legend {
            let members: [DoseLayer] = entry.layerIndices.map { layers[$0] }
            let rasters: Int = members.filter { $0.raster != nil }.count
            let recolored: Int = members.filter { NuclideLayers.rasterRecolor($0) != nil }.count
            let polygons: Int = members.filter { $0.raster == nil }.reduce(0) { $0 + $1.polygons.count }
            FieldDiagnostics.log.record("nuclide_layer", [
                "nuclide": entry.nuclide, "found": String(entry.found), "contour_polygons": String(polygons),
                "levels": String(entry.levels.count), "rasters": String(rasters), "rasters_recolored": String(recolored),
                "visible": String(entry.layerIndices.contains { layerVisible($0) })])
        }
        let labels: Int = NuclideLayers.labels(layers).count
        FieldDiagnostics.log.record("nuclide_layers", ["nuclides": String(legend.count), "labels": String(labels)])
    }

    /// Wall count, segments and vertices after a load or level change, without coordinates.
    private func logWalls() {
        guard let renderer, !renderer.wallPlans.isEmpty else { return }
        let segments: Int = renderer.wallPlans.reduce(0) { $0 + $1.segmentCount }
        FieldDiagnostics.log.record("nuclide_walls", [
            "walls": String(renderer.wallPlans.count), "visible": String(renderer.visibleWalls.count),
            "segments": String(segments), "vertices": String(renderer.wallVertexCount)])
    }

    /// Wall plan of the toggle group a layer belongs to, or nil when the group has no contour geometry.
    func wallPlan(forLayer index: Int) -> WallPlan? {
        guard let renderer, layers.indices.contains(index) else { return nil }
        let key: String = BoundaryWalls.key(layers, index: index)
        return renderer.wallPlans.first { $0.key == key }
    }

    func wallVisible(_ key: String) -> Bool { renderer?.visibleWalls.contains(key) ?? false }

    func setWallVisible(_ plan: WallPlan, _ visible: Bool) {
        guard let renderer, renderer.visibleWalls.contains(plan.key) != visible else { return }
        if visible { renderer.visibleWalls.insert(plan.key) } else { renderer.visibleWalls.remove(plan.key) }
        objectWillChange.send()
        FieldDiagnostics.log.record("nuclide_wall_visibility", ["wall": plan.title, "visible": String(visible)])
    }

    func setWallLevel(_ plan: WallPlan, _ level: Double) {
        guard let renderer else { return }
        renderer.setWallLevel(plan.key, level: level)
        objectWillChange.send()
        FieldDiagnostics.log.record("nuclide_wall_level", ["wall": plan.title,
                                                           "level": BoundaryWalls.levelText(level, unit: plan.unit)])
        logWalls()
    }

    /// Checks twice a second whether the user stands inside a visible wall. Logs only changes, with wall titles
    /// and no position.
    private func updateWallWarning(user: EN, active: Bool, time: Double) {
        guard time - lastWallCheckTime >= 0.5 || !active else { return }
        lastWallCheckTime = time
        let plans: [WallPlan] = renderer?.wallPlans ?? []
        let visible: Set<String> = renderer?.visibleWalls ?? []
        let inside: Set<String> = active
            ? BoundaryWalls.containing(user, plans: plans, visible: visible, previous: insideWalls)
            : []
        let nextWarning = BoundaryWalls.insideText(inside, plans: plans)
        if wallWarning != nextWarning { wallWarning = nextWarning }
        guard inside != insideWalls else { return }
        let entered: [String] = plans.filter { inside.contains($0.key) && !insideWalls.contains($0.key) }.map(\.title)
        let left: [String] = plans.filter { !inside.contains($0.key) && insideWalls.contains($0.key) }.map(\.title)
        insideWalls = inside
        FieldDiagnostics.log.record("nuclide_wall_inside", [
            "entered": entered.joined(separator: ","), "left": left.joined(separator: ","),
            "inside_count": String(inside.count), "reason": active ? "position" : "overlay_hidden"])
    }

    private func resetWallWarning() {
        insideWalls = []
        wallWarning = nil
        lastWallCheckTime = -Double.infinity
    }

    /// Switches the contours of one nuclide. Rasters have their own optional toggles.
    func setNuclideVisible(_ entry: NuclideLayers.LegendEntry, _ visible: Bool) {
        guard let renderer else { return }
        let contours: [Int] = entry.layerIndices.filter { layers[$0].raster == nil }
        for index in contours where renderer.visibleLayers.contains(index) != visible { renderer.toggle(index) }
        objectWillChange.send()
        FieldDiagnostics.log.record("nuclide_layer_visibility", ["nuclide": entry.nuclide, "visible": String(visible)])
    }

    func layerVisible(_ index: Int) -> Bool { renderer?.visibleLayers.contains(index) ?? false }
    func toggleLayer(_ index: Int) { renderer?.toggle(index); objectWillChange.send() }

    func clearLayers() {
        guard !recording, !busy, !replayLoaded else { return }
        layers = []
        boundaryEnvelope = []
        sourceLayers = []
        rawGeoJSON = LayerImport.empty
        preserveSiteOnImport = false
        resultsFolders = []
        renderer?.load([])
        resetWallWarning()
        saveSession()
        status = "Layers cleared. Import another dataset without rebuilding."
    }

    func startRecording() {
        guard !recording, !replayLoaded, !busy, let site, pose != nil, tracking == "normal" else {
            error = "Start live tracking before recording."; return
        }
        do {
            let directory = try FileManager.default.url(for: .documentDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
            let url = directory.appendingPathComponent("sensors-\(UUID().uuidString).jsonl")
            let manifest = RecordedLayers.make(from: sourceLayers.filter { $0.properties["analysis_manifest"] == "true" })
            let context = try FieldRecording.line(.context(version: 1, site: site, geoJSON: rawGeoJSON,
                                                           layers: manifest.layers.isEmpty ? nil : manifest.layers))
            guard context.count <= FieldRecording.maximumBytes else { throw RecordingError.oversizedRecording }
            try context.write(to: url, options: .atomic)
            file = try FileHandle(forWritingTo: url)
            try file?.seekToEnd()
            recordingBytes = context.count
            lastRecordTime = 0
            recording = true
            exportURL = nil
            resetFilter()
            camera.start(reset: true)
            status = "Recording from a fresh calibration. Logs contain location; share only deliberately."
            if manifest.layers.contains(where: { $0.raster != nil }) {
                status += " Rasters are stored by reference: replay needs the same results folder imported."
            }
            if !manifest.omittedRasters.isEmpty {
                status += " Rasters without a file reference are not recorded: \(manifest.omittedRasters.joined(separator: ", "))."
            }
            exportURL = url
        } catch { self.error = "Cannot start recording. Check available storage and try again."; stopRecording() }
    }

    func stopRecording() {
        do { try file?.synchronize(); try file?.close() } catch { self.error = "Recording could not be finalized. Check available storage." }
        file = nil
        recording = false
    }

    private func append(_ record: FieldRecord) {
        guard recording else { return }
        if let time = record.timestamp {
            if time < lastRecordTime {
                guard case .sensor = record, lastRecordTime - time <= FieldRecording.maximumSensorDelay else { return }
            }
            lastRecordTime = max(lastRecordTime, time)
        }
        do {
            let data = try FieldRecording.line(record)
            guard recordingBytes + data.count <= FieldRecording.maximumBytes else { throw RecordingError.oversizedRecording }
            try file?.write(contentsOf: data)
            recordingBytes += data.count
        } catch { self.error = "Recording stopped. Check available storage and the recording size limit."; stopRecording() }
    }

    private func startReplay(_ data: Data) throws {
        let records = try FieldRecording.decode(data)
        guard let first = records.first, case let .context(_, site, geoJSON, recorded) = first else { throw RecordingError.invalidContext }
        let restored = try RecordedLayers.contextLayers(site: site, geoJSON: geoJSON, layers: recorded, png: rasterResolver())
        try configure(site: site, geoJSON: geoJSON, imported: restored.layers)
        controlPointDetails = [:]
        replayTask?.cancel()
        camera.pause()
        location.stop()
        FieldMediaCapture.shared.stop()
        replayLoaded = true
        replaying = true
        hideOverlay()
        status = "REPLAY — camera and location input stopped"
        if !restored.missingRasters.isEmpty {
            error = "Replay without rasters that are not in a remembered results folder or changed since recording: "
                + restored.missingRasters.joined(separator: ", ") + ". Import the same results folder before replaying to see them."
        }
        replayTask = Task { [weak self] in
            guard let self else { return }
            var previous: Double?
            for record in records.dropFirst() {
                guard !Task.isCancelled, let time = record.timestamp else { return }
                if let previous {
                    do { try await Task.sleep(for: .seconds(max(0, time - previous))) } catch { return }
                }
                guard !Task.isCancelled else { return }
                var shouldRefresh = false
                switch record {
                case let .sensor(event):
                    shouldRefresh = self.accept(event, record: false) == .pose
                case let .reset(time, clearCalibration): self.sessionReset(at: time, clearCalibration: clearCalibration)
                case .bearing:
                    if self.alignmentSession.apply(record) == .bearing {
                        self.updatePointResiduals()
                        shouldRefresh = true
                    }
                case .yaw: self.alignmentSession.apply(record)
                case .removeBearing:
                    if case .bearingRemoved = self.alignmentSession.apply(record) {
                        self.syncBearingInitializationState()
                        self.updatePointResiduals()
                        shouldRefresh = true
                    }
                case .context: break
                }
                let deliveryTime = max(previous ?? time, time)
                if shouldRefresh { self.refresh(time: deliveryTime) }
                previous = deliveryTime
            }
            self.replaying = false
            self.status = "Replay complete — still offline. Tap Live / restart to resume sensors."
        }
    }
}

extension FieldModel {
    fileprivate func startMemorySampling() {
        memoryTask?.cancel()
        memoryTask = Task { @MainActor [weak self] in
            while !Task.isCancelled {
                // Keep the owner weak across sleep so teardown can cancel this task in deinit.
                guard let delay = self?.sampleMemoryIfNeeded() else { return }
                do { try await Task.sleep(for: .seconds(delay)) } catch { return }
            }
        }
    }

    private func sampleMemoryIfNeeded() -> TimeInterval {
        let now = ProcessInfo.processInfo.systemUptime
        if memorySchedule.shouldRecord(at: now) {
            recordMemoryFootprint(trigger: .periodic)
        }
        return memorySchedule.nextDelay(at: now)
    }

    fileprivate func stopMemorySampling() {
        memoryTask?.cancel()
        memoryTask = nil
    }

    /// Sizes of the collections that could grow during a run, so `memory_footprint` growth can be attributed.
    private func memoryCollectionCounts() -> [String: Int] {
        let anchors = camera.anchorCounts()
        let nearbyCache = nearby.cacheCounts
        let pngBytes: Int = controlPointDetails.values.reduce(0) { $0 + ($1.png?.count ?? 0) }
        var counts: [String: Int] = [
            "ar_anchors": anchors.all,
            "ar_plane_anchors": anchors.planes,
            "rk_scene_anchors": camera.view.scene.anchors.count,
            "nearby_cache_entries": nearbyCache.entries,
            "nearby_cache_candidates": nearbyCache.candidates,
            "nearby_matches": nearby.matches.count,
            "control_point_details": controlPointDetails.count,
            "control_point_png_bytes": pngBytes,
            "site_points": site?.controlPoints.count ?? 0,
            "alignment_samples": alignmentSession.retainedObservationCount,
            "pending_bearings": alignmentSession.pendingBearingPointIDs.count,
            "diagnostics_pending": FieldDiagnostics.log.pendingCount,
            "recording_bytes": recordingBytes
        ]
        counts.merge(FieldMediaCapture.shared.memoryCounts) { current, _ in current }
        return counts
    }

    fileprivate func recordMemoryFootprint(trigger: MemoryFootprintEvent.Trigger) {
        var rasterCount = 0
        var rasterPNGBytes = 0
        for layer in layers {
            if let raster = layer.raster {
                rasterCount += 1
                rasterPNGBytes += raster.png.count
            }
        }
        let renderCounts = renderer?.diagnosticsCounts()
        let counts = MemoryFootprintCounts(
            layers: layers.count,
            rasters: rasterCount,
            rasterPNGBytes: rasterPNGBytes,
            rkEntities: renderCounts?.entities ?? 0,
            rkTextures: renderCounts?.textures ?? 0,
            rkWarningMeshes: renderCounts?.warningMeshes ?? 0,
            rkMarkers: renderCounts?.markers ?? 0,
            thermalState: ProcessInfo.processInfo.thermalState.rawValue,
            collections: memoryCollectionCounts()
        )
        let event = MemoryFootprintEvent(trigger: trigger, memory: ProcessMemoryUsage.current(), counts: counts)
        FieldDiagnostics.log.record(MemoryFootprintEvent.eventName, event.fields)
    }

    /// Looks up a recorded raster in the remembered results folders and accepts only the identical file.
    fileprivate func rasterResolver() -> (RecordedLayer.RasterReference) -> Data? {
        let folders = resultsFolders
        return { reference in
            for folder in folders {
                guard let png = try? LayerImport.open(folder, { try LayerImport.file(reference.path, inResults: $0) }).value else {
                    continue
                }
                if reference.matches(png) { return png }
            }
            return nil
        }
    }
}

enum ImportKind { case site, layer, replay, results }
