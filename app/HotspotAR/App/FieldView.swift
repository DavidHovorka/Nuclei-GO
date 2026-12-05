import HotspotCore
import HotspotSupport
import SwiftUI
import UniformTypeIdentifiers

struct FieldView: View {
    @StateObject private var model = FieldModel()
    @Environment(\.scenePhase) private var scenePhase
    @State private var importKind = ImportKind.site
    @State private var importing = false
    @State private var showingControls = false
    @State private var showingMap = false
    // Expansion state lives here, not in FieldModel, so 10 Hz sensor updates and opening the map never reset it.
    @State private var showingLayers = false
    @State private var showingSettings = false
    @State private var showingTargets = false
    @State private var confirmingReset = false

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
                    Label(model.replayLoaded ? "Přehrávání" : "Hotspot AR", systemImage: model.replayLoaded ? "play.rectangle" : "viewfinder")
                        .font(.headline)
                    Spacer()
                    if model.recording {
                        Image(systemName: "record.circle.fill").foregroundStyle(.red).accessibilityLabel("Probíhá záznam")
                    }
                    Button { showingMap = true } label: { Label("Mapa", systemImage: "map") }
                        .buttonStyle(.bordered)
                    Button { showingControls.toggle() } label: {
                        Label("Ovládání", systemImage: showingControls ? "slider.horizontal.3" : "slider.horizontal.below.rectangle")
                    }
                    .buttonStyle(.bordered)
                }
                .padding().background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 16))
                status
                // Informs only: capture never waits for GPS (issue #80). Compact, so it never pushes the controls away.
                if !model.replayLoaded && !model.isControlPointCalibrated {
                    GPSPreparationBanner(controller: model.location)
                        .frame(maxWidth: 480)
                        .frame(maxWidth: .infinity, alignment: .trailing)
                }
                Spacer()
                if showingControls {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 16) {
                            calibration
                            layers
                            recording
                            setup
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
        .alert("Akci nelze dokončit", isPresented: Binding(get: { model.error != nil }, set: { if !$0 { model.error = nil } })) {
            Button("OK", role: .cancel) { model.error = nil }
        } message: { Text(model.visibleError) }
        .fullScreenCover(item: $model.frozenBearingFrame) { captured in
            PreciseBearingView(frame: captured, name: model.name(captured.pointID),
                               cancel: { model.frozenBearingFrame = nil },
                               retake: { model.sightBearing(captured.pointID) },
                               save: { measurement, zoom in
                                   model.saveFrozenBearing(captured, measurement: measurement, zoom: zoom)
                               })
            .id(captured.id)
        }
        .fullScreenCover(isPresented: $showingMap) { MapView(model: model, nearby: model.nearby) }
    }

    private var status: some View {
        VStack(alignment: .leading, spacing: 4) {
            if let warning = model.wallWarning {
                Label(warning, systemImage: "exclamationmark.octagon.fill")
                    .foregroundStyle(.red).font(.subheadline.weight(.bold))
                    .accessibilityAddTraits(.updatesFrequently)
            }
            if model.demo && !model.replayLoaded {
                Label("Syntetická ukázka", systemImage: "exclamationmark.triangle.fill")
                    .foregroundStyle(.orange).font(.subheadline.weight(.semibold))
            }
            if model.siteFarFromGPS {
                Text("Načtená lokalita je daleko od vaší polohy.")
                    .foregroundStyle(.orange).font(.subheadline.weight(.semibold))
            }
            if let guidance = model.scanGuidance {
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    // Marks the guidance that explains why capture is blocked, so it reads as the reason.
                    if model.trackingText != nil {
                        Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                    }
                    Text(guidance).font(.subheadline.weight(.semibold))
                        .lineLimit(2).minimumScaleFactor(0.75)
                }
            }
            if model.mediaCaptureEnabled && !model.replayLoaded {
                Label("Ukládám snímky a klipy do iPadu", systemImage: "record.circle")
                    .font(.caption.weight(.semibold)).foregroundStyle(.red)
            }
            Text("Prototyp. Bezpečnost ověř dozimetrem.")
                .font(.caption)
        }
        .padding(8)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 10))
        .frame(maxWidth: .infinity, alignment: .trailing)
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
            Button("Nový běh") { model.resetLive() }
        }.buttonStyle(.bordered)
    }

    private var calibration: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Body").font(.headline)
                Spacer()
                // Always visible, so a bad sample or a confused state can be cleared without hunting for it.
                Button(role: .destructive) { confirmingReset = true } label: {
                    Label("Reset", systemImage: "arrow.counterclockwise")
                }
                .buttonStyle(.bordered)
                .disabled(model.busy || model.replayLoaded)
                .confirmationDialog("Smazat zaměření?", isPresented: $confirmingReset, titleVisibility: .visible) {
                    Button("Smazat a začít znovu", role: .destructive) { model.resetCalibration() }
                    Button("Zrušit", role: .cancel) {}
                } message: {
                    Text("Zaměření se smažou. Lokalita a vrstvy zůstanou.")
                }
            }
            if let site = model.site, !site.controlPoints.isEmpty {
                // One button per point: a menu Picker closes on every 10 Hz model update, so points could not be switched.
                let blocked = model.busy || model.replayLoaded || model.tracking != "normal"
                let selection = model.pointSelection
                if let trackingText = model.trackingText, !model.replayLoaded {
                    // The disabled buttons below need a visible reason: capture waits for normal tracking.
                    Label(trackingText, systemImage: "exclamationmark.triangle.fill")
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(.orange)
                } else {
                    Text("Zaměřit: poloha bodu na zemi, přesné. Zamiř směr: jen směr k bodu. Obojí jde vrátit.").font(.caption)
                }
                if selection.hasRegistryPoints {
                    Text("Pro kalibraci použij body ČÚZK a najdi jejich skutečnou značku. Body OSM jsou hrubé.")
                        .font(.caption).foregroundStyle(.secondary)
                }
                if let geometry = model.calibrationGeometryQuality {
                    geometryStatus(geometry)
                }
                Toggle("LiDAR při zaměření (do 5 m)", isOn: $model.captureDepthEnabled)
                    .font(.subheadline)
                    .disabled(model.busy || !FieldModel.captureDepthSupported)
                if !FieldModel.captureDepthSupported {
                    Text("Toto zařízení nemá LiDAR.").font(.caption).foregroundStyle(.secondary)
                }
                pointCards(selection.visible, selection: selection, blocked: blocked)
                if !model.targets.isEmpty {
                    DisclosureGroup(isExpanded: $showingTargets) {
                        Text("Zastav snímek, zvětši ho a klepni na skutečný cíl. Přesnější a vzdálenější body dávají lepší směr.").font(.caption)
                        ForEach(model.targets, id: \.id) { point in
                            HStack {
                                Button(model.hasSighted(point.id) ? "Zamiř znovu: \(model.name(point.id))" : "Zamiř: \(model.name(point.id))") { model.sightBearing(point.id) }
                                    .buttonStyle(.bordered)
                                    .disabled(blocked)
                                if model.hasSighted(point.id) {
                                    Button("Vrátit směr") { model.undoBearing(point.id) }
                                        .buttonStyle(.bordered)
                                        .disabled(blocked)
                                }
                            }
                        }
                    } label: {
                        Text("Vzdálené cíle").font(.headline)
                    }
                }
            }
        }
    }

    private func geometryStatus(_ geometry: CalibrationGeometryQuality) -> some View {
        let title: String
        switch geometry.grade {
        case .good: title = "Geometrie dobrá"
        case .weak: title = "Geometrie slabá"
        case .insufficient: title = "Geometrie nedostatečná"
        }
        let warning = geometry.grade != .good || geometry.nearCollinear
        return VStack(alignment: .leading, spacing: 2) {
            Label(title, systemImage: warning ? "exclamationmark.triangle" : "checkmark.circle")
                .font(.caption.weight(.semibold))
                .foregroundStyle(warning ? Color.orange : Color.primary)
            if geometry.nearCollinear {
                Text("Body jsou v řadě. Zaměř bod dál a mimo řadu.").font(.caption)
            } else if geometry.grade != .good {
                Text("Zaměř bod dál od ostatních.").font(.caption)
            }
        }
    }

    private var layers: some View {
        DisclosureGroup(isExpanded: $showingLayers) {
            LayerListView(model: model)
            Slider(value: $model.opacity, in: 0.1...1) { Text("Layer opacity") }
            Text("Pás je odhad nejistoty").font(.caption)
        } label: {
            Text("Vrstvy").font(.headline)
        }
    }

    private var setup: some View {
        DisclosureGroup(isExpanded: $showingSettings) {
            imports
            Toggle("Záznam snímků a klipů", isOn: $model.mediaCaptureEnabled)
            Text("Pro terénní test. Ukládá obraz kamery a krátké klipy obrazovky jen do iPadu; může zachytit kolemjdoucí.")
                .font(.caption)
                .foregroundStyle(.secondary)
            if model.groundPoints.count >= 2 {
                // Field test away from the surveyed site: move the whole site so the first ground point is here.
                Button("Přesunout lokalitu sem") {
                    model.placeSiteHere()
                }
                .buttonStyle(.bordered)
                .disabled(model.replayLoaded || model.busy || model.recording || model.tracking != "normal")
                Text("Stůj na \(model.name(model.groundPoints[0].id)), namiř na \(model.name(model.groundPoints[1].id))")
                    .font(.caption)
            }
        } label: {
            Text("Data a nastavení").font(.headline)
        }
    }

    private func pointCards(_ entries: [CalibrationSelection.Entry], selection: CalibrationSelection, blocked: Bool) -> some View {
        let points = Dictionary(model.groundPoints.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        return LazyVStack(alignment: .leading, spacing: 8) {
            ForEach(entries, id: \.id) { entry in
                if let point = points[entry.id] {
                    let history: [CheckPointVerification] = model.checkPointVerifications.filter { $0.pointID == point.id }
                    let recent: [CheckPointVerification] = Array(history.suffix(3))
                    let verificationBlocked: Bool = point.isCheckPoint && !model.canVerifyCheckPoint
                    ControlPointCard(name: model.name(point.id), detail: model.controlPointDetails[point.id],
                        residual: model.pointResiduals[point.id],
                        recapture: model.recaptureFeedback[point.id],
                        checkPoint: point.isCheckPoint, verificationAllowed: model.canVerifyCheckPoint,
                        verifications: recent,
                        distance: model.displayDistance(entry),
                        recommended: selection.recommendedID == point.id, selected: model.selectedPoint == point.id,
                        origin: model.pointOrigin(point),
                        suggestBearing: model.suggestsBearing(point), sighted: model.hasSighted(point.id),
                        coarseBearing: model.hasCoarseBearing(point.id),
                        sampling: model.busy && model.selectedPoint == point.id,
                        sampleDisabled: blocked || verificationBlocked,
                        excludeDisabled: blocked || model.recording || model.pointResiduals.values.filter { !$0.excluded }.count < 3,
                        undoDisabled: blocked || model.recording,
                        bearingDisabled: blocked,
                        sample: {
                            model.selectedPoint = point.id
                            model.calibrateGround()
                        }, exclude: { model.excludePoint(point.id) }, undo: { model.undoSample(point.id) },
                        sightBearing: { model.sightBearing(point.id) }, undoBearing: { model.undoBearing(point.id) })
                    Divider()
                }
            }
        }
    }

    private var recording: some View {
        HStack {
            Button(model.recording ? "Zastavit záznam" : "Záznam senzorů") {
                if model.recording { model.stopRecording() } else { model.startRecording() }
            }.disabled(model.replayLoaded || model.busy)
            if model.recording { Image(systemName: "record.circle.fill").foregroundStyle(.red).accessibilityLabel("Recording") }
            if let url = model.exportURL, !model.recording { ShareLink("Sdílet záznam", item: url) }
        }.buttonStyle(.bordered)
    }

    private func open(_ kind: ImportKind) { importKind = kind; importing = true }
}

/// Observes only location preparation, keeping the one-second countdown outside the scrollable controls.
/// The banner only informs: point capture works without GPS, so it stays one compact line and never covers controls.
private struct GPSPreparationBanner: View {
    @ObservedObject var controller: LocationController
    @Environment(\.openURL) private var openURL

    private var snapshot: GPSPreparation.Snapshot { controller.gpsPreparation }

    var body: some View {
        if snapshot.phase != .inactive && snapshot.phase != .settled {
            HStack(spacing: 8) {
                Label(title, systemImage: symbol)
                    .font(.subheadline.weight(.semibold))
                    .monospacedDigit()
                    .lineLimit(2)
                    .minimumScaleFactor(0.8)
                    .frame(maxWidth: .infinity, alignment: .leading)
                if snapshot.phase == .denied || snapshot.phase == .reducedAccuracy {
                    Button("Nastavení") {
                        if let url = URL(string: UIApplication.openSettingsURLString) { openURL(url) }
                    }
                    .buttonStyle(.bordered)
                    .controlSize(.small)
                }
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 6)
            .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 10))
            .fixedSize(horizontal: false, vertical: true)
            .accessibilityElement(children: .contain)
        }
    }

    private var title: String {
        switch snapshot.phase {
        case .inactive, .settled: return ""
        case .waitingForPermission, .denied: return "Povol polohu. Body zaměříš i bez ní."
        case .reducedAccuracy: return "Zapni přesnou polohu. Body zaměříš i bez ní."
        case .waitingForFix: return "Čekám na GPS. Body zaměříš i bez ní."
        case let .warmingUp(remaining): return "GPS se ustaluje (\(remaining) s). Body zaměříš hned."
        case .poorAccuracy: return "GPS je slabá. Zaměř dva známé body kamerou."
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
