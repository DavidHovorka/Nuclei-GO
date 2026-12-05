import HotspotCore
import MapKit
import SwiftUI
import UIKit

/// MKMapView with the ČÚZK orthophoto, the survey outline, isolines and control points.
struct OrthophotoMapView: UIViewRepresentable {
    /// Ortofoto ČR in Web Mercator (EPSG:3857), the tile cache behind the WMTS service ORTOFOTO_WM. CC BY 4.0, © ČÚZK.
    static let tileTemplate = "https://ags.cuzk.gov.cz/arcgis1/rest/services/ORTOFOTO_WM/MapServer/tile/{z}/{y}/{x}"

    let content: SurveyMapContent
    let sampled: Set<String>
    let recommendedID: String?
    let orthophoto: Bool
    let showIsolines: Bool
    /// Registry candidates near the device; selected with the key `nearbyKey(id)` so they never clash with site points.
    let nearby: [NearbyMatch]
    /// Device position the 50 m lookup circle is drawn around.
    let nearbyCenter: GeoPoint?
    /// Device position; the map opens on it and "Center on me" returns to it.
    let user: GeoPoint?
    /// Point selected for sampling; the map opens on it when the device position is unknown.
    let focusPoint: GeoPoint?
    /// Incremented to center the map on the device.
    let centerToken: Int
    @Binding var selectedID: String?
    @Binding var followHeading: Bool
    let onLongPress: @MainActor (GeoPoint) -> Void
    /// Called when a point picked on the orthophoto was dragged to a new position.
    let onMovePoint: @MainActor (String, GeoPoint) -> Void

    /// Highest zoom level the ČÚZK tile cache really has (level 21 and up answers 404).
    static let nativeMaxZoom = 20
    /// Closer zoom levels stretch the level-20 tile.
    static let overzoomMaxZoom = 23

    /// Tile overlay that enlarges the last available tile instead of returning an empty tile.
    final class OverzoomTileOverlay: MKTileOverlay {
        override func loadTile(at path: MKTileOverlayPath, result: @escaping (Data?, (any Error)?) -> Void) {
            let native = OrthophotoMapView.nativeMaxZoom
            guard path.z > native else { super.loadTile(at: path, result: result); return }
            let shift = path.z - native
            let parent = MKTileOverlayPath(x: path.x >> shift, y: path.y >> shift, z: native, contentScaleFactor: path.contentScaleFactor)
            let divisions = 1 << shift
            let column = path.x & (divisions - 1), row = path.y & (divisions - 1)
            super.loadTile(at: parent) { data, error in
                guard let data, let image = UIImage(data: data)?.cgImage else { result(nil, error); return }
                let size = CGFloat(image.width) / CGFloat(divisions)
                guard let crop = image.cropping(to: CGRect(x: CGFloat(column) * size, y: CGFloat(row) * size, width: size, height: size)) else {
                    result(nil, error); return
                }
                let side = 256 * Int(max(path.contentScaleFactor, 1))
                let renderer = UIGraphicsImageRenderer(size: CGSize(width: side, height: side),
                                                       format: { let f = UIGraphicsImageRendererFormat(); f.scale = 1; return f }())
                let output = renderer.pngData { context in
                    context.cgContext.interpolationQuality = .medium
                    // Flip: CGContext draws images upside down in UIKit coordinates.
                    context.cgContext.translateBy(x: 0, y: CGFloat(side))
                    context.cgContext.scaleBy(x: 1, y: -1)
                    context.cgContext.draw(crop, in: CGRect(x: 0, y: 0, width: side, height: side))
                }
                result(output, nil)
            }
        }
    }

    static func nearbyKey(_ identifier: String) -> String { "nearby:" + identifier }

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeUIView(context: Context) -> MKMapView {
        let map = MKMapView()
        map.delegate = context.coordinator
        map.showsUserLocation = true
        map.showsCompass = true
        map.showsScale = true
        map.pointOfInterestFilter = .excludingAll
        // Tiles end at level 20; closer levels are stretched by `OverzoomTileOverlay`.
        map.cameraZoomRange = MKMapView.CameraZoomRange(minCenterCoordinateDistance: 4)
        let press = UILongPressGestureRecognizer(target: context.coordinator, action: #selector(Coordinator.longPress(_:)))
        press.minimumPressDuration = 0.6
        map.addGestureRecognizer(press)
        return map
    }

    func updateUIView(_ map: MKMapView, context: Context) {
        let coordinator = context.coordinator
        let selection = $selectedID
        let follow = $followHeading
        coordinator.onSelect = { identifier in if selection.wrappedValue != identifier { selection.wrappedValue = identifier } }
        coordinator.onFollowChange = { value in if follow.wrappedValue != value { follow.wrappedValue = value } }
        coordinator.onLongPress = onLongPress
        coordinator.onMovePoint = onMovePoint
        // Focus first: once it has centered on the user or the selected point, the whole-site framing is skipped.
        coordinator.focus(map: map, user: user, point: focusPoint, centerToken: centerToken)
        coordinator.update(map: map, content: content, sampled: sampled, recommendedID: recommendedID,
                           orthophoto: orthophoto, showIsolines: showIsolines)
        coordinator.updateNearby(map: map, matches: nearby, center: nearbyCenter)
        coordinator.sync(map: map, selectedID: selectedID, followHeading: followHeading)
    }

    static func dismantleUIView(_ map: MKMapView, coordinator: Coordinator) {
        // Detach callbacks before removing selected annotations or changing tracking mode.
        map.delegate = nil
        coordinator.onSelect = { _ in }
        coordinator.onFollowChange = { _ in }
        coordinator.onLongPress = { _ in }
        coordinator.onMovePoint = { _, _ in }
        map.showsUserLocation = false
        map.removeOverlays(map.overlays)
        map.removeAnnotations(map.annotations)
    }

    @MainActor
    final class Coordinator: NSObject, @preconcurrency MKMapViewDelegate {
        private static let reuseIdentifier = "controlPoint"
        private static let outlineTitle = "outline"
        private static let isolineTitle = "isoline"
        private static let nearbyTitle = "nearby"
        private static let nearbyReuseIdentifier = "nearbyPoint"
        private static let siteMarkerReuseIdentifier = "siteMarker"

        /// Registry candidate; `key` is its selection key.
        final class NearbyAnnotation: MKPointAnnotation {
            var key = ""
            var source = NearbyCandidate.Source.osm
        }

        /// Site control point; `key` is the point id, the visible title is its human name.
        final class SitePointAnnotation: MKPointAnnotation {
            var key = ""
        }

        /// Shown-only site marker (TEST); not a control point, so it cannot be selected.
        final class SiteMarkerAnnotation: MKPointAnnotation {}

        var onSelect: @MainActor (String?) -> Void = { _ in }
        var onFollowChange: @MainActor (Bool) -> Void = { _ in }
        var onLongPress: @MainActor (GeoPoint) -> Void = { _ in }
        var onMovePoint: @MainActor (String, GeoPoint) -> Void = { _, _ in }
        private var content = SurveyMapContent()
        private var sampled: Set<String> = []
        private var recommendedID: String?
        private var showIsolines = false
        private var drawnShapes = false
        private var tiles: MKTileOverlay?
        private var focusState = MapFocusState()
        private var annotations: [String: MKPointAnnotation] = [:]
        private var points: [String: MapPoint] = [:]
        private var markerAnnotations: [SiteMarkerAnnotation] = []
        /// Number of map selection changes not yet delivered to SwiftUI; until then the binding is stale.
        private var pendingSelections = 0
        /// Set while annotations are replaced, so the resulting deselection does not clear the SwiftUI selection.
        private var rebuilding = false
        private var nearbyAnnotations: [String: NearbyAnnotation] = [:]
        private var nearbyCircle: MKCircle?
        private var centerToken = 0

        /// Shows candidates that are not already site points, and the lookup circle around the device.
        func updateNearby(map: MKMapView, matches: [NearbyMatch], center: GeoPoint?) {
            let siteIDs = Set(content.points.map(\.id))
            let wanted = Dictionary(matches.filter { !siteIDs.contains($0.id) }.map { (OrthophotoMapView.nearbyKey($0.id), $0) },
                                    uniquingKeysWith: { first, _ in first })
            let stale = nearbyAnnotations.filter { wanted[$0.key] == nil }
            if !stale.isEmpty {
                rebuilding = true
                map.removeAnnotations(Array(stale.values))
                rebuilding = false
                for key in stale.keys { nearbyAnnotations[key] = nil }
            }
            var added: [NearbyAnnotation] = []
            for (key, match) in wanted where nearbyAnnotations[key] == nil {
                let annotation = NearbyAnnotation()
                annotation.key = key
                annotation.source = match.candidate.source
                annotation.coordinate = CLLocationCoordinate2D(latitude: match.candidate.position.latitude,
                                                               longitude: match.candidate.position.longitude)
                annotation.title = match.candidate.displayName
                nearbyAnnotations[key] = annotation
                added.append(annotation)
            }
            if !added.isEmpty { map.addAnnotations(added) }
            if let center {
                let moved = nearbyCircle.map {
                    MapNavigation.distance(fromLat: $0.coordinate.latitude, fromLon: $0.coordinate.longitude,
                                           toLat: center.latitude, toLon: center.longitude) > 2
                } ?? true
                if moved || !map.overlays.contains(where: { $0 === nearbyCircle }) {
                    if let nearbyCircle { map.removeOverlay(nearbyCircle) }
                    let circle = MKCircle(center: CLLocationCoordinate2D(latitude: center.latitude, longitude: center.longitude),
                                          radius: NearbySelection.displayRadius)
                    circle.title = Self.nearbyTitle
                    map.addOverlay(circle, level: .aboveLabels)
                    nearbyCircle = circle
                }
            } else if let nearbyCircle {
                map.removeOverlay(nearbyCircle)
                self.nearbyCircle = nil
            }
        }

        /// Opens the map on the device position (else the selected point, else the whole site, see `frame`), follows
        /// the first fix that arrives late unless the user already moved the map, and recenters on "Center on me".
        func focus(map: MKMapView, user: GeoPoint?, point: GeoPoint?, centerToken: Int) {
            let requested = centerToken != self.centerToken
            self.centerToken = centerToken
            let focus = MapInitialFocus.choose(user: user, selectedPoint: point)
            // Site framing runs after content is loaded below.
            guard focus != .site, focusState.shouldFocus(focus, requested: requested) else { return }
            switch focus {
            case let .user(position):
                FieldDiagnostics.log.record("map_center", ["decision": requested ? "requested_user" : "initial_user",
                    "latitude": String(position.latitude), "longitude": String(position.longitude)])
                center(map, on: position, animated: requested || map.window != nil)
            case let .point(position):
                FieldDiagnostics.log.record("map_center", ["decision": "selected_point",
                    "latitude": String(position.latitude), "longitude": String(position.longitude)])
                center(map, on: position, animated: false)
            case .site: break
            }
        }

        private func center(_ map: MKMapView, on position: GeoPoint, animated: Bool) {
            let region = MKCoordinateRegion(center: CLLocationCoordinate2D(latitude: position.latitude, longitude: position.longitude),
                                            latitudinalMeters: 160, longitudinalMeters: 160)
            map.setRegion(region, animated: animated)
        }

        func mapView(_ mapView: MKMapView, regionWillChangeAnimated animated: Bool) {
            // Only a gesture in progress means the user moved the map; programmatic changes leave it alone.
            let gestures = mapView.subviews.first?.gestureRecognizers ?? []
            if gestures.contains(where: { $0.state == .began || $0.state == .changed }) {
                if !focusState.userMovedMap { FieldDiagnostics.log.record("map_center", ["decision": "user_gesture_disables_auto_center"]) }
                focusState.userMovedMap = true
            }
        }

        private func key(of annotation: any MKAnnotation) -> String? {
            if let nearby = annotation as? NearbyAnnotation { return nearby.key }
            return (annotation as? SitePointAnnotation)?.key
        }

        func update(map: MKMapView, content: SurveyMapContent, sampled: Set<String>, recommendedID: String?,
                    orthophoto: Bool, showIsolines: Bool) {
            if orthophoto, tiles == nil {
                let overlay = OverzoomTileOverlay(urlTemplate: OrthophotoMapView.tileTemplate)
                overlay.canReplaceMapContent = true
                overlay.maximumZ = OrthophotoMapView.overzoomMaxZoom
                map.insertOverlay(overlay, at: 0, level: .aboveLabels)
                tiles = overlay
            } else if !orthophoto, let overlay = tiles {
                map.removeOverlay(overlay)
                tiles = nil
            }
            let contentChanged = content != self.content
            if contentChanged || showIsolines != self.showIsolines || !drawnShapes {
                self.content = content
                self.showIsolines = showIsolines
                drawnShapes = true
                map.removeOverlays(map.overlays.filter { !($0 is MKTileOverlay) })
                if content.outline.count >= 3 {
                    let outline = Self.polygon(content.outline)
                    outline.title = Self.outlineTitle
                    map.addOverlay(outline, level: .aboveLabels)
                }
                if showIsolines {
                    for isoline in content.isolines {
                        guard let outer = isoline.rings.first else { continue }
                        let holes = isoline.rings.dropFirst().map { Self.polygon($0) }
                        let polygon = Self.polygon(outer, holes: holes)
                        polygon.title = Self.isolineTitle
                        polygon.subtitle = isoline.level.map { String($0) }
                        map.addOverlay(polygon, level: .aboveLabels)
                    }
                }
            }
            if contentChanged {
                rebuilding = true
                defer { rebuilding = false }
                map.removeAnnotations(Array(annotations.values) + markerAnnotations)
                annotations = [:]
                markerAnnotations = content.markers.map { marker in
                    let annotation = SiteMarkerAnnotation()
                    annotation.coordinate = CLLocationCoordinate2D(latitude: marker.position.latitude,
                                                                   longitude: marker.position.longitude)
                    annotation.title = marker.name
                    return annotation
                }
                map.addAnnotations(markerAnnotations)
                points = Dictionary(content.points.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
                for point in content.points where annotations[point.id] == nil {
                    let annotation = SitePointAnnotation()
                    annotation.key = point.id
                    annotation.coordinate = CLLocationCoordinate2D(latitude: point.position.latitude, longitude: point.position.longitude)
                    annotation.title = point.name
                    annotations[point.id] = annotation
                }
                map.addAnnotations(Array(annotations.values))
                FieldDiagnostics.log.record("map_point_visibility", ["visibility": "all_site_points", "count": String(annotations.count)])
                if !focusState.hasFramed { frame(map) }
            }
            if sampled != self.sampled || recommendedID != self.recommendedID {
                self.sampled = sampled
                self.recommendedID = recommendedID
                for (identifier, annotation) in annotations {
                    if let view = map.view(for: annotation) as? MKMarkerAnnotationView { style(view, identifier: identifier) }
                }
            }
        }

        func sync(map: MKMapView, selectedID: String?, followHeading: Bool) {
            guard pendingSelections == 0 else { return }
            let current = map.selectedAnnotations.compactMap { key(of: $0) }.first
            if let selectedID, selectedID != current, let annotation = annotations[selectedID] ?? nearbyAnnotations[selectedID] {
                map.selectAnnotation(annotation, animated: true)
            } else if selectedID == nil, current != nil {
                for annotation in map.selectedAnnotations { map.deselectAnnotation(annotation, animated: true) }
            }
            if followHeading, map.userTrackingMode != .followWithHeading {
                map.setUserTrackingMode(.followWithHeading, animated: true)
            } else if !followHeading, map.userTrackingMode == .followWithHeading {
                map.setUserTrackingMode(.none, animated: true)
            }
        }

        private static func polygon(_ ring: [GeoPoint], holes: [MKPolygon] = []) -> MKPolygon {
            let coordinates = ring.map { CLLocationCoordinate2D(latitude: $0.latitude, longitude: $0.longitude) }
            return MKPolygon(coordinates: coordinates, count: coordinates.count, interiorPolygons: holes)
        }

        /// Shows the whole site once, the first time it has content.
        private func frame(_ map: MKMapView) {
            let positions = content.points.map(\.position) + content.markers.map(\.position) + content.outline
            guard let first = positions.first else { return }
            var rect = MKMapRect.null
            for position in positions {
                let point = MKMapPoint(CLLocationCoordinate2D(latitude: position.latitude, longitude: position.longitude))
                rect = rect.union(MKMapRect(x: point.x, y: point.y, width: 0, height: 0))
            }
            let margin = MKMapPointsPerMeterAtLatitude(first.latitude) * 40
            rect = rect.insetBy(dx: -margin, dy: -margin)
            guard focusState.shouldFocus(.site) else { return }
            FieldDiagnostics.log.record("map_center", ["decision": "site_bounds"])
            map.setVisibleMapRect(rect, edgePadding: UIEdgeInsets(top: 90, left: 40, bottom: 220, right: 40), animated: false)
        }

        private func style(_ view: MKMarkerAnnotationView, identifier: String) {
            guard let point = points[identifier] else { return }
            let quality = MapNavigation.PointQuality(sigma: point.sigma)
            switch quality {
            case .precise: view.markerTintColor = .systemGreen
            case .usable: view.markerTintColor = .systemYellow
            case .coarse: view.markerTintColor = .systemGray
            }
            if sampled.contains(identifier) {
                view.glyphImage = UIImage(systemName: "checkmark")
                // A green check stays visible on yellow and gray markers; on a green marker it is drawn white.
                view.glyphTintColor = quality == .precise ? .white : .systemGreen
            } else {
                view.glyphImage = UIImage(systemName: identifier == recommendedID ? "star.fill" : point.isTarget ? "scope" : "mappin")
                view.glyphTintColor = .white
            }
            view.titleVisibility = .visible
            view.displayPriority = .required
            view.canShowCallout = false
            // Only points picked on the orthophoto can be dragged, and only before any sample depends on the calibration.
            view.isDraggable = point.picked && sampled.isEmpty
        }

        func mapView(_ mapView: MKMapView, annotationView view: MKAnnotationView, didChange newState: MKAnnotationView.DragState,
                     fromOldState oldState: MKAnnotationView.DragState) {
            switch newState {
            case .ending:
                view.setDragState(.none, animated: true)
                guard let point = view.annotation as? SitePointAnnotation else { return }
                let coordinate = point.coordinate
                onMovePoint(point.key, GeoPoint(latitude: coordinate.latitude, longitude: coordinate.longitude))
            case .canceling:
                view.setDragState(.none, animated: true)
            default: break
            }
        }

        private static func isolineColor(_ level: Double?) -> UIColor {
            guard let level else { return .systemPurple }
            if level >= 100 { return .systemRed }
            if level >= 10 { return .systemOrange }
            return .systemYellow
        }

        @objc func longPress(_ recognizer: UILongPressGestureRecognizer) {
            guard recognizer.state == .began, let map = recognizer.view as? MKMapView else { return }
            let coordinate = map.convert(recognizer.location(in: map), toCoordinateFrom: map)
            onLongPress(GeoPoint(latitude: coordinate.latitude, longitude: coordinate.longitude))
        }

        func mapView(_ mapView: MKMapView, rendererFor overlay: any MKOverlay) -> MKOverlayRenderer {
            if let tiles = overlay as? MKTileOverlay { return MKTileOverlayRenderer(tileOverlay: tiles) }
            if let circle = overlay as? MKCircle {
                let renderer = MKCircleRenderer(circle: circle)
                renderer.strokeColor = .systemBlue
                renderer.fillColor = UIColor.systemBlue.withAlphaComponent(0.06)
                renderer.lineWidth = 2
                renderer.lineDashPattern = [4, 6]
                return renderer
            }
            guard let polygon = overlay as? MKPolygon else { return MKOverlayRenderer(overlay: overlay) }
            let renderer = MKPolygonRenderer(polygon: polygon)
            if polygon.title == Self.outlineTitle {
                renderer.strokeColor = .systemCyan
                renderer.lineWidth = 3
                renderer.lineDashPattern = [8, 6]
            } else {
                let color = Self.isolineColor(polygon.subtitle.flatMap { Double($0) })
                renderer.strokeColor = color
                renderer.fillColor = color.withAlphaComponent(0.15)
                renderer.lineWidth = 2
            }
            return renderer
        }

        func mapView(_ mapView: MKMapView, viewFor annotation: any MKAnnotation) -> MKAnnotationView? {
            if let nearby = annotation as? NearbyAnnotation {
                let view = (mapView.dequeueReusableAnnotationView(withIdentifier: Self.nearbyReuseIdentifier) as? MKMarkerAnnotationView)
                    ?? MKMarkerAnnotationView(annotation: annotation, reuseIdentifier: Self.nearbyReuseIdentifier)
                view.annotation = annotation
                // Candidates are not part of the site yet: blue for ČÚZK geodetic marks, purple for OpenStreetMap features.
                view.markerTintColor = nearby.source.isGeodetic ? .systemBlue : .systemPurple
                view.glyphImage = UIImage(systemName: nearby.source.isGeodetic ? "triangle" : "questionmark")
                view.glyphTintColor = .white
                view.titleVisibility = .adaptive
                view.displayPriority = .defaultHigh
                view.canShowCallout = false
                return view
            }
            if annotation is SiteMarkerAnnotation {
                let view = (mapView.dequeueReusableAnnotationView(withIdentifier: Self.siteMarkerReuseIdentifier)
                    as? MKMarkerAnnotationView)
                    ?? MKMarkerAnnotationView(annotation: annotation, reuseIdentifier: Self.siteMarkerReuseIdentifier)
                view.annotation = annotation
                // Same magenta as the AR pole; never selectable, so a tap cannot pick it as a point to capture.
                view.markerTintColor = .systemPink
                view.glyphImage = UIImage(systemName: "flag.fill")
                view.glyphTintColor = .white
                view.titleVisibility = .visible
                view.displayPriority = .required
                view.canShowCallout = false
                view.isEnabled = false
                return view
            }
            guard let point = annotation as? SitePointAnnotation else { return nil }
            let identifier = point.key
            let view = (mapView.dequeueReusableAnnotationView(withIdentifier: Self.reuseIdentifier) as? MKMarkerAnnotationView)
                ?? MKMarkerAnnotationView(annotation: annotation, reuseIdentifier: Self.reuseIdentifier)
            view.annotation = annotation
            style(view, identifier: identifier)
            return view
        }

        // Selection and tracking changes can arrive while SwiftUI updates the view, so they are delivered afterwards.
        func mapView(_ mapView: MKMapView, didSelect annotation: any MKAnnotation) {
            report(key(of: annotation))
        }

        func mapView(_ mapView: MKMapView, didDeselect annotation: any MKAnnotation) {
            guard !rebuilding, mapView.selectedAnnotations.isEmpty else { return }
            report(nil)
        }

        private func report(_ identifier: String?) {
            pendingSelections += 1
            Task { @MainActor [weak self] in
                guard let self else { return }
                self.pendingSelections -= 1
                self.onSelect(identifier)
            }
        }

        func mapView(_ mapView: MKMapView, didChange mode: MKUserTrackingMode, animated: Bool) {
            let following = mode == .followWithHeading
            Task { @MainActor [weak self] in self?.onFollowChange(following) }
        }
    }
}
