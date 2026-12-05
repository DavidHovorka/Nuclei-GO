import Combine
import CoreLocation
import HotspotCore
import SwiftUI
import UIKit

/// Map screen: orthophoto, survey outline, isolines, control points and the user position. A long press adds a
/// control point picked on the orthophoto; the edited site is saved to Documents and can be shared.
struct MapView: View {
    @ObservedObject var model: FieldModel
    @ObservedObject var nearby: NearbyControlPointService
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
    @State private var pendingCandidate: NearbyCandidate?
    @State private var centerToken = 0

    private var editingBlocked: Bool { model.recording || model.busy || model.replayLoaded }

    /// Fresh device position for centering the map, from the map's own location manager.
    private var userPosition: GeoPoint? {
        guard let location = screen.location,
              MapInitialFocus.acceptsLocation(age: Date().timeIntervalSince(location.timestamp),
                                              accuracy: location.horizontalAccuracy) else { return nil }
        return GeoPoint(latitude: location.coordinate.latitude, longitude: location.coordinate.longitude)
    }

    /// The point chosen for sampling in AR; the map falls back to it when the user position is unknown.
    private var focusPoint: GeoPoint? {
        screen.content.points.first { $0.id == model.selectedPoint }?.position
    }

    var body: some View {
        ZStack(alignment: .bottom) {
            OrthophotoMapView(content: screen.content, sampled: Set(model.sampledPoints.keys),
                              recommendedID: model.pointSelection.recommendedID, orthophoto: orthophoto,
                              showIsolines: showIsolines, nearby: nearby.matches, nearbyCenter: nearby.enabled || !nearby.matches.isEmpty ? nearby.position : nil,
                              user: userPosition, focusPoint: focusPoint,
                              centerToken: centerToken, selectedID: $selectedID, followHeading: $followHeading,
                              onLongPress: pick, onMovePoint: movePoint)
                .ignoresSafeArea()
            VStack(alignment: .leading, spacing: 8) {
                if let id = selectedID, let point = screen.content.points.first(where: { $0.id == id }) {
                    card(point)
                } else if let id = selectedID, let match = nearby.matches.first(where: { OrthophotoMapView.nearbyKey($0.id) == id }) {
                    candidateCard(match)
                } else {
                    nearbyList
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
        .onChange(of: problem) { _, value in
            if let value { FieldDiagnostics.log.record("user_error", ["screen": "map", "text": value]) }
        }
        .onReceive(model.$site.combineLatest(model.$layers)) { value in screen.rebuild(site: value.0, layers: value.1) }
        .onReceive(screen.$location) { location in if let location { nearby.update(location) } }
        .confirmationDialog("Use this registry point for calibration?",
                            isPresented: Binding(get: { pendingCandidate != nil }, set: { if !$0 { pendingCandidate = nil } }),
                            titleVisibility: .visible, presenting: pendingCandidate) { candidate in
            Button("Add \(candidate.displayName) and restart calibration") { addCandidate(candidate) }
            Button("Cancel", role: .cancel) {}
        } message: { _ in
            Text("Editing control points clears the \(model.sampledPoints.count) recorded samples. The radiation layers do not move.")
        }
        .confirmationDialog("Add a control point here?", isPresented: Binding(get: { pendingPick != nil }, set: { if !$0 { pendingPick = nil } }),
                            titleVisibility: .visible, presenting: pendingPick) { position in
            Button("Add point and restart calibration") { addPoint(at: position) }
            Button("Cancel", role: .cancel) {}
        } message: { _ in
            Text("Editing control points clears the \(model.sampledPoints.count) recorded samples.")
        }
        .confirmationDialog("Delete this control point?", isPresented: Binding(get: { pendingDelete != nil }, set: { if !$0 { pendingDelete = nil } }),
                            titleVisibility: .visible, presenting: pendingDelete) { identifier in
            Button("Delete \(model.name(identifier))", role: .destructive) { deletePoint(identifier) }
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
                    centerToken += 1
                } label: {
                    Label("Center on me", systemImage: "location.circle")
                }
                .disabled(userPosition == nil)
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
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Toggle(isOn: $nearby.enabled) {
                    Label("Look up public points within 50 m", systemImage: "antenna.radiowaves.left.and.right")
                }
                .fixedSize()
                Button("Refresh") { nearby.refresh() }
                    .disabled(!nearby.enabled || nearby.state == .loading || nearby.position == nil)
                if nearby.state == .loading { ProgressView().controlSize(.small) }
            }
            .font(.caption)
            Text(nearby.statusText).font(.caption)
            Text(NearbyControlPointService.disclosure).font(.caption2).foregroundStyle(.secondary)
        }
        .padding()
        .background(.regularMaterial)
    }

    /// Nearby candidates when nothing is selected: tap one to see it on the map.
    @ViewBuilder private var nearbyList: some View {
        let siteIDs = Set(screen.content.points.map(\.id))
        let rows = nearby.matches.prefix(8)
        if !rows.isEmpty {
            VStack(alignment: .leading, spacing: 4) {
                Text("Public points within 50 m").font(.subheadline.bold())
                ForEach(Array(rows)) { match in
                    Button {
                        selectedID = siteIDs.contains(match.id) ? match.id : OrthophotoMapView.nearbyKey(match.id)
                    } label: {
                        HStack {
                            Image(systemName: match.candidate.source.isGeodetic ? "triangle.fill" : "questionmark.circle.fill")
                                .foregroundStyle(match.candidate.source.isGeodetic ? Color.blue : Color.purple)
                            Text(siteIDs.contains(match.id) ? model.name(match.id) : match.candidate.displayName).lineLimit(1)
                            Spacer()
                            Text(siteIDs.contains(match.id) ? "in site" : String(format: "σ %.1f m", match.candidate.sigma))
                                .foregroundStyle(.secondary)
                            Text(MapNavigation.distanceText(match.distance)).monospacedDigit()
                        }
                        .font(.caption)
                    }
                    .buttonStyle(.plain)
                }
            }
            .padding()
            .frame(maxWidth: 420, alignment: .leading)
            .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16))
        }
    }

    private func candidateCard(_ match: NearbyMatch) -> some View {
        let candidate = match.candidate
        return VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(candidate.displayName).font(.headline)
                Text(String(format: "σ %.2f m", candidate.sigma)).font(.caption).monospacedDigit()
                Spacer()
                Button { selectedID = nil } label: { Image(systemName: "xmark.circle.fill") }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Close point details")
            }
            Text(candidate.source.label).font(.caption).foregroundStyle(.secondary)
            Text(guidance(to: candidate.position)).font(.title3).monospacedDigit()
            DisclosureGroup("Details") {
                VStack(alignment: .leading, spacing: 2) {
                    Text("ID: \(candidate.id)").textSelection(.enabled)
                    Text(candidate.note)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .font(.caption)
            if !candidate.source.isGeodetic {
                Label("Volunteer-mapped feature: much less accurate than a ČÚZK mark. Prefer geodetic points.",
                      systemImage: "exclamationmark.triangle").font(.caption).foregroundStyle(.orange)
            }
            if let site = model.site, site.relocation != nil {
                Label("The site is relocated (Place site here): layers show at the placed position, not where they were measured.",
                      systemImage: "arrow.triangle.swap").font(.caption).foregroundStyle(.orange)
            }
            HStack {
                Button("Use for calibration") { useCandidate(candidate) }
                    .buttonStyle(.borderedProminent)
                    .disabled(editingBlocked)
                if let url = candidate.descriptionURL {
                    Link(candidate.source.isGeodetic ? "Description sheet" : "OSM node", destination: url).buttonStyle(.bordered)
                }
            }
        }
        .padding()
        .frame(maxWidth: 420, alignment: .leading)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16))
    }

    private func useCandidate(_ candidate: NearbyCandidate) {
        guard let site = model.site else { problem = "Load a site before adding control points."; return }
        guard !editingBlocked else { problem = "Stop recording, calibration or replay before editing control points."; return }
        let distance = site.distanceFromShownOrigin(lat: candidate.position.latitude, lon: candidate.position.longitude)
        guard distance <= SitePackage.maximumPickDistance else {
            problem = String(format: "This point is %.1f km from the loaded dataset. Its radiation layers stay where they were measured, "
                + "so calibrating here would not bring them to you. Go to the dataset, or use Place site here for a field test first.",
                distance / 1000)
            return
        }
        if model.sampledPoints.isEmpty { addCandidate(candidate) } else { pendingCandidate = candidate }
    }

    private func addCandidate(_ candidate: NearbyCandidate) {
        guard let site = model.site else { return }
        let point: ControlPoint
        let edited: SitePackage
        do {
            point = try site.registryPoint(candidate)
            edited = try site.adding(point)
        } catch {
            problem = "Cannot add this \(candidate.displayName.lowercased()). It may already be in the site or lie over 10 km from it."
            return
        }
        if commit(edited) {
            model.rememberDetail(ControlPointDetail(note: nil, source: candidate.source.label, descriptionURL: candidate.descriptionURL, png: nil),
                                 for: point.id)
            selectedID = point.id
            notice = "\(model.name(point.id)) added (σ \(String(format: "%.2f", point.sigma)) m). Walk to it, then Sample it in AR."
        }
    }

    private var locationLine: String {
        guard let heading = screen.heading else { return screen.status }
        return screen.status + String(format: " · Heading %.0f°", heading)
    }

    private func card(_ point: MapPoint) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(point.name).font(.headline)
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
            Text(guidance(to: point.position)).font(.title3).monospacedDigit()
            DisclosureGroup("Details") {
                VStack(alignment: .leading, spacing: 2) {
                    Text("ID: \(point.id)").textSelection(.enabled)
                    if let note = point.note { Text(note) }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .font(.caption)
            HStack {
                if !point.isTarget {
                    Button("Sample \(point.name) in AR") {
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

    private func guidance(to position: GeoPoint) -> String {
        guard let location = screen.location, Date().timeIntervalSince(location.timestamp) < 15 else {
            return "Waiting for your location"
        }
        let from = location.coordinate
        let distance = MapNavigation.distance(fromLat: from.latitude, fromLon: from.longitude,
                                              toLat: position.latitude, toLon: position.longitude)
        let azimuth = MapNavigation.azimuth(fromLat: from.latitude, fromLon: from.longitude,
                                            toLat: position.latitude, toLon: position.longitude)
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
            notice = "\(model.name(point.id)) added and saved as \(EditedSiteStore.fileName) in Documents. Sample it in AR to use it."
        }
    }

    private func movePoint(_ identifier: String, to position: GeoPoint) {
        guard let site = model.site, !editingBlocked, let edited = try? site.moving(id: identifier, toLat: position.latitude, lon: position.longitude) else {
            problem = "Cannot move this control point."
            screen.rebuild(site: model.site, layers: model.layers)
            return
        }
        if commit(edited) { notice = "\(model.name(identifier)) moved and saved as \(EditedSiteStore.fileName) in Documents." }
    }

    private func deletePoint(_ identifier: String) {
        guard let site = model.site, let edited = try? site.removing(pointID: identifier) else { return }
        let label = model.name(identifier)
        if commit(edited) {
            if selectedID == identifier { selectedID = nil }
            notice = "\(label) deleted. \(EditedSiteStore.fileName) in Documents was updated."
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
    private var running = false
    private var rebuildTask: Task<Void, Never>?

    override init() {
        super.init()
        manager.delegate = self
        manager.desiredAccuracy = kCLLocationAccuracyBest
        manager.headingFilter = 2
    }

    deinit {
        rebuildTask?.cancel()
    }

    func start() {
        guard !running else { return }
        running = true
        UIDevice.current.beginGeneratingDeviceOrientationNotifications()
        updateHeadingOrientation()
        manager.requestWhenInUseAuthorization()
        locationManagerDidChangeAuthorization(manager)
    }

    func stop() {
        rebuildTask?.cancel()
        rebuildTask = nil
        guard running else { return }
        running = false
        manager.stopUpdatingLocation()
        manager.stopUpdatingHeading()
        UIDevice.current.endGeneratingDeviceOrientationNotifications()
    }

    /// Projects the site off the main thread; only the newest request is shown.
    func rebuild(site: SitePackage?, layers: [DoseLayer]) {
        generation += 1
        let current = generation
        rebuildTask?.cancel()
        rebuildTask = Task { [weak self] in
            let built = await Task.detached(priority: .userInitiated) { SurveyMapContent(site: site, layers: layers) }.value
            guard let self, !Task.isCancelled, self.generation == current else { return }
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
        guard let latest = locations.last,
              MapInitialFocus.acceptsLocation(age: Date().timeIntervalSince(latest.timestamp),
                                              accuracy: latest.horizontalAccuracy) else { return }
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
