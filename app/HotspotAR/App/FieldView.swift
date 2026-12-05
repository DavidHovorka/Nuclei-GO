import HotspotCore
import HotspotSupport
import SwiftUI
import UniformTypeIdentifiers

struct FieldView: View {
    @StateObject private var model = FieldModel()
    @Environment(\.scenePhase) private var scenePhase
    @State private var importKind = ImportKind.site
    @State private var importing = false
    @State private var showingControls = true
    @State private var showingMap = false
    // Expansion state lives here, not in FieldModel, so 10 Hz sensor updates and opening the map never reset it.
    @State private var showingLayers = false
    @State private var showingSettings = false
    @State private var showingOtherPoints = false
    @State private var showingTargets = false
    @State private var otherPointLimit = FieldView.otherPointPage
    @State private var confirmingReset = false

    /// Far points are shown in pages so a site with hundreds of points does not build hundreds of cards at once.
    private static let otherPointPage = 20

    var body: some View {
        ZStack {
            CameraView(controller: model.camera).ignoresSafeArea()
            Image(systemName: "plus")
                .font(.system(size: 32, weight: .light))
                .foregroundStyle(.white)
                .shadow(color: .black, radius: 2)
                .accessibilityLabel("Calibration crosshair")
                .allowsHitTesting(false)
            VStack {
                HStack {
                    Label(model.replayLoaded ? "OFFLINE REPLAY" : "Hotspot AR", systemImage: model.replayLoaded ? "play.rectangle" : "viewfinder")
                        .font(.headline)
                    Spacer()
                    Button { showingMap = true } label: { Label("Map", systemImage: "map") }
                        .buttonStyle(.bordered)
                    Button(showingControls ? "Hide controls" : "Show controls") { showingControls.toggle() }
                        .buttonStyle(.bordered)
                }
                .padding().background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 16))
                if !model.replayLoaded {
                    GPSPreparationBanner(controller: model.location)
                        .frame(maxWidth: 480)
                        .frame(maxWidth: .infinity, alignment: .trailing)
                }
                Spacer()
                if showingControls {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 16) {
                            status
                            calibration
                            layers
                            recording
                            setup
                            Text("Research prototype. Never use this overlay or its estimated margin to decide where it is safe to walk.")
                                .font(.footnote).foregroundStyle(.secondary)
                        }.padding()
                    }
                    .frame(maxWidth: 480, maxHeight: 470)
                    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16))
                    .frame(maxWidth: .infinity, alignment: .trailing)
                }
            }.padding()
        }
        .task { if scenePhase == .active { model.activate() } }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active { model.activate() } else { model.deactivate() }
        }
        .fileImporter(isPresented: $importing, allowedContentTypes: importKind == .results ? [.folder, .json] : [.json, .data, .plainText], allowsMultipleSelection: importKind == .layer) { result in
            switch result {
            case let .success(urls):
                for url in urls { model.importFile(url, kind: importKind) }
            case .failure: model.error = "Cannot open the selected file. Check file access and try again."
            }
        }
        .alert("Cannot complete action", isPresented: Binding(get: { model.error != nil }, set: { if !$0 { model.error = nil } })) {
            Button("OK", role: .cancel) { model.error = nil }
        } message: { Text(model.error ?? "") }
        .fullScreenCover(isPresented: $showingMap) { MapView(model: model, nearby: model.nearby) }
    }

    private var status: some View {
        VStack(alignment: .leading, spacing: 6) {
            if model.demo && !model.replayLoaded {
                Label("SYNTHETIC DEMO — not measured data", systemImage: "exclamationmark.triangle.fill")
                    .foregroundStyle(.orange).font(.headline)
            }
            Text(model.status).font(.subheadline)
            Text("Tracking: \(model.tracking) · \(model.locationStatus)").font(.caption)
            FieldTelemetryView(model: model, telemetry: model.telemetry)
        }
    }

    private var imports: some View {
        HStack {
            Menu("Import") {
                Button("Site / calibration JSON") { open(.site) }
                Button("GeoJSON layer") { open(.layer) }
                Button("Analysis results folder / manifest") { open(.results) }
                Button("Sensor recording JSONL") { open(.replay) }
            }.disabled(model.recording || model.busy)
            Spacer()
            Button("Live / restart") { model.resetLive() }.disabled(model.recording || model.busy)
        }.buttonStyle(.bordered)
    }

    private var calibration: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Calibration").font(.headline)
                Spacer()
                // Always visible, so a bad sample or a confused state can be cleared without hunting for it.
                Button(role: .destructive) { confirmingReset = true } label: {
                    Label("Reset calibration", systemImage: "arrow.counterclockwise")
                }
                .buttonStyle(.bordered)
                .disabled(model.busy || model.replayLoaded)
                .confirmationDialog("Reset calibration?", isPresented: $confirmingReset, titleVisibility: .visible) {
                    Button("Clear \(model.pointResiduals.count) sample(s) and restart", role: .destructive) { model.resetCalibration() }
                    Button("Cancel", role: .cancel) {}
                } message: {
                    Text("All sampled and excluded points are cleared and alignment starts again from GPS and compass. The site and layers stay loaded.")
                }
            }
            if let site = model.site, !site.controlPoints.isEmpty {
                // One button per point: a menu Picker closes on every 10 Hz model update, so points could not be switched.
                let blocked = model.busy || model.replayLoaded || model.tracking != "normal"
                let selection = model.pointSelection
                Text("Ground points within \(Int(NearbySelection.displayRadius)) m")
                    .font(.subheadline.weight(.semibold))
                Label(gpsGuidance(selection), systemImage: selection.quality == .usable ? "location" : "location.slash")
                    .font(.caption)
                    .foregroundStyle(selection.quality == .usable ? Color.secondary : Color.orange)
                if selection.nearby.isEmpty {
                    Text(selection.quality == .usable
                         ? "No unsampled ground point is within \(Int(NearbySelection.displayRadius)) m. Walk to one shown on the map, or choose a point you can identify below."
                         : "Choose a point you can identify on the ground from the list below.")
                        .font(.caption)
                }
                pointCards(selection.nearby, selection: selection, blocked: blocked)
                if !selection.retained.isEmpty {
                    Text("Sampled and excluded points").font(.subheadline.weight(.semibold))
                    Text("Shown at any distance so their residuals stay visible.").font(.caption).foregroundStyle(.secondary)
                    pointCards(selection.retained, selection: selection, blocked: blocked)
                }
                if !selection.other.isEmpty {
                    DisclosureGroup(isExpanded: $showingOtherPoints) {
                        Text(selection.quality == .usable
                             ? "Farther than \(Int(NearbySelection.displayRadius)) m, so they are not offered first. Walk to a point and sample it from within ~\(Int(GroundSampling.recommendedRange)) m (at most \(Int(GroundSampling.maximumRange)) m)."
                             : "GPS cannot confirm which points are near. You can still sample a point when you have found its physical mark.")
                            .font(.caption).foregroundStyle(.secondary)
                        pointCards(Array(selection.other.prefix(otherPointLimit)), selection: selection, blocked: blocked)
                        if selection.other.count > otherPointLimit {
                            Button("Show \(min(Self.otherPointPage, selection.other.count - otherPointLimit)) more of \(selection.other.count - otherPointLimit)") {
                                otherPointLimit += Self.otherPointPage
                            }
                            .buttonStyle(.bordered)
                        }
                    } label: {
                        sectionLabel(selection.quality == .usable ? "Farther points" : "All unsampled points",
                                     summary: "\(selection.other.count) for manual selection")
                    }
                }
                if !model.targets.isEmpty {
                    DisclosureGroup(isExpanded: $showingTargets) {
                        Text("Fixes the heading from a landmark over 30 m away. Not a ground sample.").font(.caption)
                        ForEach(model.targets, id: \.id) { point in
                            Button("Sight \(model.name(point.id))") {
                                model.selectedPoint = point.id
                                model.sightTarget()
                            }
                            .buttonStyle(.bordered)
                            .disabled(blocked)
                        }
                    } label: {
                        sectionLabel("Distant sight targets", summary: "\(model.targets.count) available")
                    }
                }
            }
            Text("Keep the crosshair on a known ground point. Use two well-separated points, then verify on a third.")
                .font(.caption).foregroundStyle(.secondary)
        }
    }

    private var layers: some View {
        let groups = LayerListView.groups(model.layers)
        let visible = groups.filter { $0.contains { model.layerVisible($0) } }.count
        return DisclosureGroup(isExpanded: $showingLayers) {
            LayerListView(model: model)
            Slider(value: $model.opacity, in: 0.1...1) { Text("Layer opacity") }
            Text("Cyan bands show estimated alignment uncertainty, not a verified exclusion zone.").font(.caption)
        } label: {
            sectionLabel("Layers", summary: groups.isEmpty ? "none loaded" : "\(visible) of \(groups.count) shown")
        }
    }

    private var setup: some View {
        DisclosureGroup(isExpanded: $showingSettings) {
            imports
            if model.groundPoints.count >= 2 {
                // Field test away from the surveyed site: move the whole site so the first ground point is here.
                Button("Place site here (stand on \(model.name(model.groundPoints[0].id)), aim at \(model.name(model.groundPoints[1].id)))") {
                    model.placeSiteHere()
                }
                .buttonStyle(.bordered)
                .disabled(model.replayLoaded || model.busy || model.recording || model.tracking != "normal")
            }
        } label: {
            sectionLabel("Data and setup", summary: "Import, restart live mode, place site")
        }
    }

    /// Header of a collapsible section: the title plus a one-line summary that stays readable while collapsed.
    private func sectionLabel(_ title: String, summary: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title).font(.headline)
            Text(summary).font(.caption).foregroundStyle(.secondary)
        }
        .accessibilityElement(children: .combine)
    }

    private func gpsGuidance(_ selection: CalibrationSelection) -> String {
        let accuracy = selection.accuracy.map { " GPS reports ±\(Int($0)) m." } ?? ""
        switch selection.quality {
        case .usable: return "Nearest first by GPS. Confirm the physical mark before sampling." + accuracy
        case .missing: return "No GPS position yet, so distances are unknown."
        case .stale: return "Last GPS position is over \(Int(CalibrationSelection.maximumFixAge)) s old, so distances may be wrong." + accuracy
        case .inaccurate: return "GPS is too imprecise to tell which points are near." + accuracy
        }
    }

    private func pointCards(_ entries: [CalibrationSelection.Entry], selection: CalibrationSelection, blocked: Bool) -> some View {
        let points = Dictionary(model.groundPoints.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        return LazyVStack(alignment: .leading, spacing: 8) {
            ForEach(entries, id: \.id) { entry in
                if let point = points[entry.id] {
                    ControlPointCard(point: point, name: model.name(point.id), detail: model.controlPointDetails[point.id],
                        residual: model.pointResiduals[point.id], distance: entry.distance,
                        distanceReliable: selection.quality == .usable,
                        origin: model.pointOrigin(point),
                        sampling: model.busy && model.selectedPoint == point.id,
                        sampleDisabled: blocked,
                        excludeDisabled: blocked || model.recording || model.sampledPoints.count < 3,
                        undoDisabled: blocked || model.recording,
                        sample: {
                            model.selectedPoint = point.id
                            model.calibrateGround()
                        }, exclude: { model.excludePoint(point.id) }, undo: { model.undoSample(point.id) })
                    Divider()
                }
            }
        }
    }

    private var recording: some View {
        HStack {
            Button(model.recording ? "Stop recording" : "Record sensors") {
                if model.recording { model.stopRecording() } else { model.startRecording() }
            }.disabled(model.replayLoaded || model.busy)
            if model.recording { Image(systemName: "record.circle.fill").foregroundStyle(.red).accessibilityLabel("Recording") }
            if let url = model.exportURL, !model.recording { ShareLink("Export recording", item: url) }
        }.buttonStyle(.bordered)
    }

    private func open(_ kind: ImportKind) { importKind = kind; importing = true }
}

/// Observes `FieldTelemetry`, the only part of the panel that changes with every AR frame.
private struct FieldTelemetryView: View {
    @ObservedObject var model: FieldModel
    @ObservedObject var telemetry: FieldTelemetry

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Label(model.quality, systemImage: telemetry.uncertainty < 1 ? "scope" : "exclamationmark.triangle")
                .foregroundStyle(telemetry.uncertainty < 1 ? Color.green : Color.orange)
            Text("Position σ \(metric(telemetry.sigmaPosition)) m, heading σ \(metric(telemetry.sigmaDegrees))°")
                .font(.caption).monospacedDigit()
            Text("2σ margin at the layer extent: \(metric(telemetry.uncertainty)) m")
                .font(.caption).monospacedDigit()
        }
    }

    private func metric(_ value: Double) -> String { value.isFinite ? String(format: "%.1f", value) : "—" }
}

/// Observes only location preparation, keeping the one-second countdown outside the scrollable controls.
private struct GPSPreparationBanner: View {
    @ObservedObject var controller: LocationController
    @Environment(\.openURL) private var openURL

    private var snapshot: GPSPreparation.Snapshot { controller.gpsPreparation }

    var body: some View {
        if snapshot.phase != .inactive {
            VStack(alignment: .leading, spacing: 8) {
                Label(title, systemImage: symbol).font(.headline).monospacedDigit()
                if case let .warmingUp(remaining) = snapshot.phase {
                    ProgressView(value: GPSPreparation.duration - Double(remaining), total: GPSPreparation.duration)
                        .tint(.orange)
                        .accessibilityLabel("GPS warm-up progress")
                        .accessibilityValue("\(remaining) seconds remaining")
                }
                Text(instruction).font(.subheadline)
                if let accuracy = snapshot.accuracy {
                    Text(String(format: "GPS reported uncertainty: about %.0f m", accuracy))
                        .font(.caption).foregroundStyle(.secondary)
                }
                if snapshot.phase == .denied || snapshot.phase == .reducedAccuracy {
                    Button("Open Settings") {
                        if let url = URL(string: UIApplication.openSettingsURLString) { openURL(url) }
                    }.buttonStyle(.bordered)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding()
            .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 12))
            .accessibilityElement(children: .contain)
        }
    }

    private var title: String {
        switch snapshot.phase {
        case .inactive: return ""
        case .waitingForPermission: return "Prepare GPS: allow location access"
        case .denied: return "Prepare GPS: location access is off"
        case .reducedAccuracy: return "Prepare GPS: enable Precise Location"
        case .waitingForFix: return "GPS warm-up: waiting for a signal"
        case let .warmingUp(remaining): return "GPS warm-up: \(remaining) s remaining"
        case .settled: return "GPS warm-up complete"
        case .poorAccuracy: return "GPS warm-up complete; signal is still weak"
        }
    }

    private var instruction: String {
        switch snapshot.phase {
        case .inactive: return ""
        case .waitingForPermission:
            return "Allow location access to begin the 20-second GPS warm-up before point calibration."
        case .denied:
            return "Allow location access in Settings, then stand still under open sky for a 20-second GPS warm-up."
        case .reducedAccuracy:
            return "Turn on Precise Location in Settings to begin the 20-second GPS warm-up."
        case .waitingForFix:
            return "Stand still under open sky, away from buildings. The 20-second warm-up starts with a fresh GPS signal."
        case .warmingUp:
            return "Before point calibration, stand still under open sky for 20 seconds. Waiting can reduce GPS jitter; it does not remove GPS offset."
        case .settled:
            return "Now calibrate two well-separated known points and verify on a third. Waiting alone does not make GPS accurate."
        case .poorAccuracy:
            return "GPS still reports more than 10 m of uncertainty. Try a clearer view of the sky, or calibrate known points. Waiting does not guarantee accuracy."
        }
    }

    private var symbol: String {
        switch snapshot.phase {
        case .settled: return "location"
        case .denied, .reducedAccuracy, .poorAccuracy: return "location.slash"
        default: return "clock"
        }
    }
}

private struct CameraView: UIViewRepresentable {
    let controller: ARSessionController
    func makeUIView(context: Context) -> UIView { controller.view }
    func updateUIView(_ uiView: UIView, context: Context) {}
}
