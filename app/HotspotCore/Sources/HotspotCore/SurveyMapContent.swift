import Foundation

public struct GeoPoint: Equatable, Sendable {
    public let latitude: Double
    public let longitude: Double

    public init(latitude: Double, longitude: Double) {
        self.latitude = latitude
        self.longitude = longitude
    }
}

public struct MapPoint: Equatable, Identifiable, Sendable {
    public let id: String
    public let position: GeoPoint
    public let sigma: Double
    public let isTarget: Bool
    public let note: String?
    /// Added in this app (picked on the orthophoto or taken from a nearby registry), so it may be deleted again.
    public let picked: Bool
    /// Human label from `ControlPointNames`; `id` stays the stable key.
    public let name: String
}

/// A shown-only marker (e.g. TEST); never selectable as a control point.
public struct MapMarker: Equatable, Identifiable, Sendable {
    public let id: String
    public let name: String
    public let position: GeoPoint
}

public struct MapIsoline: Equatable, Sendable {
    public let rings: [[GeoPoint]]
    public let level: Double?
}

/// Everything the map draws, in WGS84 after any site relocation. Every vertex uses the EPSG:3045 inverse projection.
public struct SurveyMapContent: Equatable, Sendable {
    public private(set) var points: [MapPoint] = []
    public private(set) var markers: [MapMarker] = []
    public private(set) var outline: [GeoPoint] = []
    public private(set) var isolines: [MapIsoline] = []

    public init() {}

    public init(site: SitePackage?, layers: [DoseLayer]) {
        guard let site else { return }
        func geographic(_ utm: UTM33) -> GeoPoint? {
            let value = Projection.latLon(utm)
            guard value.lat.isFinite, value.lon.isFinite else { return nil }
            return GeoPoint(latitude: value.lat, longitude: value.lon)
        }
        let names = ControlPointNames(points: site.controlPoints)
        points = site.controlPoints.compactMap { point in
            guard let position = geographic(site.shownPosition(of: point)) else { return nil }
            return MapPoint(id: point.id, position: position, sigma: point.sigma, isTarget: point.kind == .distantTarget,
                            note: point.note, picked: point.note == SitePackage.pickedPointNote
                                || point.note?.hasPrefix(SitePackage.registryNotePrefix) == true,
                            name: names.name(point.id))
        }
        markers = site.shownMarkers.compactMap { marker in
            guard let position = geographic(site.shownPosition(of: marker)) else { return nil }
            return MapMarker(id: marker.id, name: marker.name, position: position)
        }
        // Layers in FieldModel are already placed in the frame of the relocated origin.
        let frame = SiteFrame(origin: site.relocation?.apply(site.origin) ?? site.origin)
        var vertices: [EN] = []
        for layer in layers {
            for polygon in layer.polygons {
                guard let ring = polygon.first else { continue }
                vertices += ring
                guard layer.raster == nil else { continue }
                let converted = polygon.map { $0.compactMap { geographic(frame.utm($0)) } }
                if converted.allSatisfy({ $0.count >= 3 }) {
                    isolines.append(MapIsoline(rings: converted, level: layer.levelMicroSvPerHour))
                }
            }
            if let raster = layer.raster { vertices += raster.corners }
        }
        outline = MapNavigation.convexHull(vertices).compactMap { geographic(frame.utm($0)) }
    }
}

