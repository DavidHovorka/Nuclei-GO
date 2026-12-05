import Combine
import CoreLocation
import HotspotCore
import SwiftUI
import UIKit

/// Map screen: orthophoto, survey outline, isolines, control points and the user position. A long press adds a
/// control point picked on the orthophoto; the edited site is saved to Documents and can be shared.
struct MapView: View {
    @ObservedObject var model: FieldModel
    @Environment(\.dismiss) private var dismiss
    @StateObject private var screen = MapScreenModel()
    @State private var selectedID: String?
    @State private var orthophoto = true
    @State private var showIsolines = true
    @State private var followHeading = false
    @State private var pendingPick: GeoPoint?
    @State private var pendingDelete: String?
    @State private var notice: String?
    @State private var problem: String?

    private var editingBlocked: Bool { model.recording || model.busy || model.replayLoaded }

    var body: some View {
        ZStack(alignment: .bottom) {
            OrthophotoMapView(content: screen.content, sampled: Set(model.sampledPoints.keys), orthophoto: orthophoto,
                              showIsolines: showIsolines, selectedID: $selectedID, followHeading: $followHeading,
                              onLongPress: pick)
                .ignoresSafeArea()
            VStack(alignment: .leading, spacing: 8) {
                if let id = selectedID, let point = screen.content.points.first(where: { $0.id == id }) {
                    card(point)
                }
                Text(orthophoto ? "Orthophoto © ČÚZK, CC BY 4.0" : "Apple Maps")
                    .font(.caption2)
                    .padding(.horizontal, 8).padding(.vertical, 4)
                    .background(.thinMaterial, in: Capsule())
            }
            .padding()
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .safeAreaInset(edge: .top) { toolbar }
        .onAppear { screen.start() }
        .onDisappear { screen.stop() }
        .onReceive(model.$site.combineLatest(model.$layers)) { value in screen.rebuild(site: value.0, layers: value.1) }
        .confirmationDialog("Add a control point here?", isPresented: Binding(get: { pendingPick != nil }, set: { if !$0 { pendingPick = nil } }),
                            titleVisibility: .visible, presenting: pendingPick) { position in
            Button("Add point and restart calibration") { addPoint(at: position) }
            Button("Cancel", role: .cancel) {}
        } message: { _ in
            Text("Editing control points clears the \(model.sampledPoints.count) recorded samples.")
        }
        .confirmationDialog("Delete this control point?", isPresented: Binding(get: { pendingDelete != nil }, set: { if !$0 { pendingDelete = nil } }),
                            titleVisibility: .visible, presenting: pendingDelete) { identifier in
            Button("Delete \(identifier)", role: .destructive) { deletePoint(identifier) }
            Button("Cancel", role: .cancel) {}
        } message: { _ in
            Text(model.sampledPoints.isEmpty ? "The point is removed from the edited site." : "Editing control points restarts calibration.")
        }
        .alert("Cannot complete action", isPresented: Binding(get: { problem != nil }, set: { if !$0 { problem = nil } })) {
            Button("OK", role: .cancel) { problem = nil }
        } message: { Text(problem ?? "") }
    }

    private var toolbar: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 12) {
                Label("Map", systemImage: "map").font(.headline)
                Picker("Base map", selection: $orthophoto) {
                    Text("Orthophoto").tag(true)
                    Text("Apple Maps").tag(false)
                }
                .pickerStyle(.segmented)
                .frame(maxWidth: 260)
                Toggle("Isolines", isOn: $showIsolines).fixedSize()
                Button {
                    followHeading.toggle()
                } label: {
                    Label("Follow heading", systemImage: followHeading ? "location.north.line.fill" : "location.north.line")
                }
                Spacer()
                if let site = model.site {
                    ShareLink(item: SiteJSONExport(site: site), preview: SharePreview("site.json")) {
                        Label("Export site.json", systemImage: "square.and.arrow.up")
                    }
                }
                Button("Close") { dismiss() }.buttonStyle(.borderedProminent)
            }
            .buttonStyle(.bordered)
            Text(notice ?? "Long-press the orthophoto on a sharp ground feature to add a control point (σ 0.3 m).")
                .font(.caption)
            Text(locationLine).font(.caption).foregroundStyle(.secondary)
        }
        .padding()
        .background(.regularMaterial)
    }

    private var locationLine: String {
        guard let heading = screen.heading else { return screen.status }
        return screen.status + String(format: " · Heading %.0f°", heading)
    }

    private func card(_ point: MapPoint) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(point.id).font(.headline)
                Text(String(format: "σ %.2f m", point.sigma)).font(.caption).monospacedDigit()
                Text(point.isTarget ? "distant target" : "ground point").font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button { selectedID = nil } label: { Image(systemName: "xmark.circle.fill") }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Close point details")
            }
            if let residual = model.sampledPoints[point.id] {
                Label(String(format: "Recorded (fit residual %.1f cm)", residual * 100), systemImage: "checkmark.circle.fill")
                    .foregroundStyle(.green).font(.subheadline)
            }
            Text(guidance(to: point)).font(.title3).monospacedDigit()
            if let note = point.note { Text(note).font(.callout).foregroundStyle(.secondary) }
            HStack {
                if !point.isTarget {
                    Button("Sample \(point.id) in AR") {
                        model.selectedPoint = point.id
                        dismiss()
                    }
                    .buttonStyle(.borderedProminent)
                }
                if point.picked {
                    Button("Delete", role: .destructive) { pendingDelete = point.id }
                        .buttonStyle(.bordered)
                        .disabled(editingBlocked)
                }
            }
        }
        .padding()
        .frame(maxWidth: 420, alignment: .leading)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16))
    }

    private func guidance(to point: MapPoint) -> String {
        guard let location = screen.location, Date().timeIntervalSince(location.timestamp) < 15 else {
            return "Waiting for your location"
        }
        let from = location.coordinate
        let distance = MapNavigation.distance(fromLat: from.latitude, fromLon: from.longitude,
                                              toLat: point.position.latitude, toLon: point.position.longitude)
        let azimuth = MapNavigation.azimuth(fromLat: from.latitude, fromLon: from.longitude,
                                            toLat: point.position.latitude, toLon: point.position.longitude)
        let text = MapNavigation.guidance(distance: distance, azimuth: azimuth, heading: screen.heading)
        return text + String(format: " (GPS ±%.0f m)", location.horizontalAccuracy)
    }

    private func pick(_ position: GeoPoint) {
        guard model.site != nil else { problem = "Load a site before adding control points."; return }
        guard !editingBlocked else { problem = "Stop recording, calibration or replay before editing control points."; return }
        if model.sampledPoints.isEmpty { addPoint(at: position) } else { pendingPick = position }
    }

    private func addPoint(at position: GeoPoint) {
        guard let site = model.site else { return }
        let point: ControlPoint
        let edited: SitePackage
        do {
            point = try site.pickedPoint(lat: position.latitude, lon: position.longitude)
            edited = try site.adding(point)
        } catch {
            problem = "Cannot add a control point here. Pick a spot within 10 km of the site."
            return
        }
        if commit(edited) {
            selectedID = point.id
            notice = "\(point.id) added and saved as \(EditedSiteStore.fileName) in Documents. Sample it in AR to use it."
        }
    }

    private func deletePoint(_ identifier: String) {
        guard let site = model.site, let edited = try? site.removing(pointID: identifier) else { return }
        if commit(edited) {
            if selectedID == identifier { selectedID = nil }
            notice = "\(identifier) deleted. \(EditedSiteStore.fileName) in Documents was updated."
        }
    }

    private func commit(_ edited: SitePackage) -> Bool {
        do {
            try model.replaceSite(edited)
        } catch {
            problem = "Cannot edit control points now. Stop recording, calibration or replay and try again."
            return false
        }
        do {
            try EditedSiteStore.save(edited)
        } catch {
            problem = "The edited site is active but could not be saved. Check available storage, then export it."
        }
        return true
    }
}

/// Location and heading for the map card, independent of the AR alignment session.
@MainActor
final class MapScreenModel: NSObject, ObservableObject, @preconcurrency CLLocationManagerDelegate {
    @Published private(set) var content = SurveyMapContent()
    @Published private(set) var location: CLLocation?
    @Published private(set) var heading: Double?
    @Published private(set) var status = "Waiting for location permission"
    private let manager = CLLocationManager()
    private var generation = 0

    override init() {
        super.init()
        manager.delegate = self
        manager.desiredAccuracy = kCLLocationAccuracyBest
        manager.headingFilter = 2
    }

    func start() {
        UIDevice.current.beginGeneratingDeviceOrientationNotifications()
        updateHeadingOrientation()
        manager.requestWhenInUseAuthorization()
        locationManagerDidChangeAuthorization(manager)
    }

    func stop() {
        manager.stopUpdatingLocation()
        manager.stopUpdatingHeading()
        UIDevice.current.endGeneratingDeviceOrientationNotifications()
    }

    /// Projects the site off the main thread; only the newest request is shown.
    func rebuild(site: SitePackage?, layers: [DoseLayer]) {
        generation += 1
        let current = generation
        Task { [weak self] in
            let built = await Task.detached(priority: .userInitiated) { SurveyMapContent(site: site, layers: layers) }.value
            guard let self, self.generation == current else { return }
            self.content = built
        }
    }

    /// Heading refers to the top edge of the device in the given orientation, so it follows how the iPad is held.
    private func updateHeadingOrientation() {
        switch UIDevice.current.orientation {
        case .portrait: manager.headingOrientation = .portrait
        case .portraitUpsideDown: manager.headingOrientation = .portraitUpsideDown
        case .landscapeLeft: manager.headingOrientation = .landscapeLeft
        case .landscapeRight: manager.headingOrientation = .landscapeRight
        default: break
        }
    }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        switch manager.authorizationStatus {
        case .authorizedAlways, .authorizedWhenInUse:
            status = manager.accuracyAuthorization == .fullAccuracy ? "Location on" : "Enable Precise Location in Settings"
            manager.startUpdatingLocation()
            if CLLocationManager.headingAvailable() { manager.startUpdatingHeading() }
        case .denied, .restricted:
            location = nil
            heading = nil
            manager.stopUpdatingLocation()
            manager.stopUpdatingHeading()
            status = "Location access denied. Points are shown without distances."
        case .notDetermined: status = "Waiting for location permission"
        @unknown default: status = "Unknown location authorization"
        }
    }

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard let latest = locations.last, latest.horizontalAccuracy > 0,
              (0..<15).contains(Date().timeIntervalSince(latest.timestamp)) else { return }
        location = latest
    }

    func locationManager(_ manager: CLLocationManager, didUpdateHeading newHeading: CLHeading) {
        updateHeadingOrientation()
        heading = newHeading.headingAccuracy >= 0 && newHeading.trueHeading >= 0 ? newHeading.trueHeading : nil
    }

    func locationManager(_ manager: CLLocationManager, didFailWithError error: any Error) {
        location = nil
        heading = nil
        status = "Location unavailable. Points are shown without distances."
    }
}
