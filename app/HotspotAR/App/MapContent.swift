import CoreTransferable
import Foundation
import HotspotCore
import UniformTypeIdentifiers

struct GeoPoint: Equatable, Sendable {
    let latitude: Double
    let longitude: Double
}

struct MapPoint: Equatable, Identifiable, Sendable {
    let id: String
    let position: GeoPoint
    let sigma: Double
    let isTarget: Bool
    let note: String?
    /// Added on the orthophoto in this app, so it may be deleted again.
    let picked: Bool
}

struct MapIsoline: Equatable, Sendable {
    let ring: [GeoPoint]
    let level: Double?
}

/// Everything the map draws, in WGS84 after any site relocation. Built off the main thread because every vertex
/// goes through the iterative EPSG:3045 inverse projection.
struct MapContent: Equatable, Sendable {
    var points: [MapPoint] = []
    var outline: [GeoPoint] = []
    var isolines: [MapIsoline] = []

    init() {}

    init(site: SitePackage?, layers: [DoseLayer]) {
        guard let site else { return }
        func geographic(_ utm: UTM33) -> GeoPoint? {
            let value = Projection.latLon(utm)
            guard value.lat.isFinite, value.lon.isFinite else { return nil }
            return GeoPoint(latitude: value.lat, longitude: value.lon)
        }
        points = site.controlPoints.compactMap { point in
            guard let position = geographic(site.shownPosition(of: point)) else { return nil }
            return MapPoint(id: point.id, position: position, sigma: point.sigma, isTarget: point.kind == .distantTarget,
                            note: point.note, picked: point.note == SitePackage.pickedPointNote)
        }
        // Layers in FieldModel are already placed in the frame of the relocated origin.
        let frame = SiteFrame(origin: site.relocation?.apply(site.origin) ?? site.origin)
        var vertices: [EN] = []
        for layer in layers {
            for polygon in layer.polygons {
                guard let ring = polygon.first else { continue }
                vertices += ring
                guard layer.raster == nil else { continue }
                let converted = ring.compactMap { geographic(frame.utm($0)) }
                if converted.count >= 3 { isolines.append(MapIsoline(ring: converted, level: layer.levelMicroSvPerHour)) }
            }
            if let raster = layer.raster { vertices += raster.corners }
        }
        outline = MapNavigation.convexHull(vertices).compactMap { geographic(frame.utm($0)) }
    }
}

/// Saves sites edited on the map next to the user's own files without overwriting an imported `site.json`.
enum EditedSiteStore {
    static let fileName = "site-edited.json"

    @discardableResult
    static func save(_ site: SitePackage) throws -> URL {
        let directory = try FileManager.default.url(for: .documentDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
        let url = directory.appendingPathComponent(fileName)
        try site.encodedJSON().write(to: url, options: .atomic)
        return url
    }
}

/// Current site as a `site.json` file for the share sheet.
struct SiteJSONExport: Transferable, Sendable {
    let site: SitePackage

    static var transferRepresentation: some TransferRepresentation {
        DataRepresentation(exportedContentType: .json) { export in try export.site.encodedJSON() }
            .suggestedFileName("site.json")
    }
}
