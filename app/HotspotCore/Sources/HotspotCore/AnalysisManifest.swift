import Foundation

public struct GroundRaster: Equatable, Sendable {
    public let png: Data
    public let corners: [EN]
    /// Path of the PNG relative to its results folder, when known, so sensor recordings can reference it.
    public let path: String?
    public init(png: Data, corners: [EN], path: String? = nil) { self.png = png; self.corners = corners; self.path = path }
}

public struct AnalysisPackage: Sendable {
    public let site: SitePackage
    public let layers: [DoseLayer]
    public let controlPointDetails: [String: ControlPointDetail]
}

public enum AnalysisManifest {
    public static let maximumBytes = 32 * 1024 * 1024

    private struct Manifest: Decodable {
        let schema: String
        let schema_version: Int
        let crs: CRS
        let grid: Grid
        let relocation: Relocation?
        let layers: [Layer]
        let site: String?
        let control_points: ControlPoints?
        struct ControlPoints: Decodable {
            let geojson: String?
            let images: [String: String]?
        }
        struct CRS: Decodable { let geographic: String }
        struct Grid: Decodable {
            let centre_lonlat: [Double]
            let raster_orientation: String
            let quad_lonlat_order: [String]
        }
        struct Relocation: Decodable {
            let anchor_source_lonlat: [Double]
            let anchor_target: Target
            let rotation_deg: Double
            let rotation_sense: String
            let rotation_frame: String
            let rotation_pivot: String
            struct Target: Decodable { let lat: Double; let lon: Double }
        }
        struct Layer: Decodable {
            let id: String
            let kind: String
            let title: String
            let unit: String
            let nuclide: String?
            let present: Bool?
            let geojson: GeoJSON?
            let levels: [Double]?
            let overlay: Overlay?
            let quad_lonlat: [[Double]]?
            struct GeoJSON: Decodable { let path: String; let level_property: String }
            struct Overlay: Decodable {
                let path: String
                let color_scale: ColorScale?
            }
            struct ColorScale: Decodable {
                let bins: [Bin]
                struct Bin: Decodable {
                    let low: Double?
                    let high: Double?
                    let rgba: [Int]
                }
            }
        }
    }

    public static func load(_ data: Data, site existingSite: SitePackage? = nil,
                            adjacentSite: Data? = nil, read: (String) throws -> Data) throws -> AnalysisPackage {
        guard data.count <= maximumBytes else { throw CoreError.invalidSitePackage }
        let manifest = try JSONDecoder().decode(Manifest.self, from: data)
        guard manifest.schema == "hotspots-results-manifest", manifest.schema_version == 1,
              manifest.crs.geographic == "EPSG:4326", manifest.layers.count <= 64,
              Set(manifest.layers.map(\.id)).count == manifest.layers.count,
              manifest.grid.raster_orientation == "north-up",
              manifest.grid.quad_lonlat_order == ["SW", "SE", "NE", "NW"] else { throw CoreError.invalidSitePackage }
        let origin = try coordinate(manifest.grid.centre_lonlat)
        var relocation: SitePackage.Relocation?
        if let source = manifest.relocation {
            guard source.rotation_sense == "clockwise", source.rotation_frame == "local_enu_true_north",
                  source.rotation_pivot == "anchor_target", source.rotation_deg.isFinite else { throw CoreError.invalidSitePackage }
            let pivot = try coordinate(source.anchor_source_lonlat)
            let target = try coordinate([source.anchor_target.lon, source.anchor_target.lat])
            let sourcePosition = Projection.latLon(pivot)
            let targetPosition = Projection.latLon(target)
            let gridRotation = -source.rotation_deg
                + Projection.gridConvergenceDeg(lat: targetPosition.lat, lon: targetPosition.lon)
                - Projection.gridConvergenceDeg(lat: sourcePosition.lat, lon: sourcePosition.lon)
            relocation = SitePackage.Relocation(dE: target.easting - pivot.easting,
                dN: target.northing - pivot.northing, rotationDeg: gridRotation, pivot: pivot)
        }
        var bytes = data.count + (adjacentSite?.count ?? 0)
        guard bytes <= maximumBytes else { throw CoreError.invalidSitePackage }
        func resource(_ path: String) throws -> Data {
            let parts = path.split(separator: "/", omittingEmptySubsequences: false)
            guard !parts.isEmpty, parts.allSatisfy({ !$0.isEmpty && $0 != "." && $0 != ".." }),
                  !path.contains("\\"), !path.contains(":"), !path.contains("%") else { throw CoreError.invalidSitePackage }
            let content = try read(path)
            bytes += content.count
            guard bytes <= maximumBytes else { throw CoreError.invalidSitePackage }
            return content
        }
        let importedSite: SitePackage?
        if let path = manifest.site {
            let content = try resource(path)
            importedSite = try SitePackage.load(content)
        } else {
            importedSite = try adjacentSite.map { try SitePackage.load($0) }
        }
        let site = existingSite ?? importedSite ?? SitePackage(origin: origin, relocation: relocation)
        let frame = SiteFrame(origin: site.origin)
        let metadata: Data?
        if let path = manifest.control_points?.geojson { metadata = try resource(path) }
        else { metadata = nil }
        let details = try ControlPointAssets.load(metadata: metadata, images: manifest.control_points?.images ?? [:], read: resource)
        var layers: [DoseLayer] = []
        let batch = UUID().uuidString
        for layer in manifest.layers {
            guard !layer.id.isEmpty, !layer.title.isEmpty,
                  layer.unit == "uSv/h" || layer.unit == "counts/s",
                  (layer.levels ?? []).allSatisfy({ $0.isFinite && $0 >= 0 }) else { throw CoreError.invalidSitePackage }
            let nuclide: String = layer.nuclide?.trimmingCharacters(in: .whitespaces) ?? ""
            // A nuclide's raster and contours share one toggle; other layers keep one toggle per manifest layer.
            let group: String = nuclide.isEmpty ? "\(batch)/\(layer.id)" : "\(batch)/nuclide/\(nuclide)"
            var metadata = ["analysis_manifest": "true", "import_group": group, "title": layer.title,
                            "unit": layer.unit == "uSv/h" ? "µSv/h" : layer.unit,
                            "nuclide": nuclide, "levels": (layer.levels ?? []).map { String($0) }.joined(separator: ", ")]
            if let present = layer.present { metadata["present"] = present ? "true" : "false" }
            if let bins = try colorScale(layer.overlay?.color_scale), let text = ColorScaleBin.encode(bins) {
                metadata["color_scale"] = text
            }
            switch layer.kind {
            case "polygons":
                guard let reference = layer.geojson,
                      reference.level_property == (layer.unit == "counts/s" ? "level_cps" : "level_uSv_h") else { throw CoreError.invalidGeoJSON }
                let features = try GeoJSONLoader.loadIsolines(resource(reference.path), frame: frame)
                for feature in features {
                    guard let text = feature.properties[reference.level_property], let level = Double(text),
                          level.isFinite, level >= 0 else { throw CoreError.invalidGeoJSON }
                    layers.append(DoseLayer(id: feature.id, levelMicroSvPerHour: feature.levelMicroSvPerHour,
                        polygons: feature.polygons, properties: feature.properties.merging(metadata) { _, value in value }))
                }
                if features.isEmpty {
                    layers.append(DoseLayer(id: layer.id, levelMicroSvPerHour: nil, polygons: [], properties: metadata))
                }
            case "raster":
                guard let overlay = layer.overlay else { continue }
                guard let quad = layer.quad_lonlat, quad.count == 4 else { throw CoreError.invalidGeoJSON }
                let corners = try quad.map { frame.local(try coordinate($0)) }
                try PolygonValidation.validate([[corners + [corners[0]]]])
                let png = try resource(overlay.path)
                guard png.starts(with: [137, 80, 78, 71, 13, 10, 26, 10]) else { throw CoreError.invalidSitePackage }
                layers.append(DoseLayer(id: layer.id, levelMicroSvPerHour: nil,
                    polygons: [[corners + [corners[0]]]], properties: metadata,
                    raster: GroundRaster(png: png, corners: corners, path: overlay.path)))
            default: throw CoreError.invalidSitePackage
            }
        }
        guard layers.reduce(0, { $0 + $1.polygons.flatMap { $0 }.reduce(0) { $0 + $1.count } }) <= GeoJSONLoader.maximumVertices else {
            throw CoreError.invalidGeoJSON
        }
        return AnalysisPackage(site: site, layers: layers, controlPointDetails: details)
    }

    /// Validated colour scale bins, or nil when the manifest has none.
    private static func colorScale(_ scale: Manifest.Layer.ColorScale?) throws -> [ColorScaleBin]? {
        guard let scale else { return nil }
        guard scale.bins.count <= 64 else { throw CoreError.invalidSitePackage }
        return try scale.bins.map { bin in
            guard bin.rgba.count == 4, bin.rgba.allSatisfy({ (0...255).contains($0) }),
                  bin.low?.isFinite ?? true, bin.high?.isFinite ?? true else { throw CoreError.invalidSitePackage }
            let color = LayerColor(r: UInt8(bin.rgba[0]), g: UInt8(bin.rgba[1]), b: UInt8(bin.rgba[2]), a: UInt8(bin.rgba[3]))
            return ColorScaleBin(low: bin.low, high: bin.high, rgba: color)
        }
    }

    private static func coordinate(_ pair: [Double]) throws -> UTM33 {
        guard pair.count == 2, pair.allSatisfy(\.isFinite), (-180...180).contains(pair[0]),
              (0...84).contains(pair[1]), (6...24).contains(pair[0]) else { throw CoreError.invalidSitePackage }
        return Projection.utm33(lat: pair[1], lon: pair[0])
    }
}

extension SitePackage {
    public func placed(_ layer: DoseLayer) -> DoseLayer {
        let source = SiteFrame(origin: origin)
        let destination = SiteFrame(origin: relocation?.apply(origin) ?? origin)
        func place(_ point: EN) -> EN { destination.local(relocation?.apply(source.utm(point)) ?? source.utm(point)) }
        return DoseLayer(id: layer.id, levelMicroSvPerHour: layer.levelMicroSvPerHour,
            polygons: layer.polygons.map { $0.map { $0.map(place) } }, properties: layer.properties,
            raster: layer.raster.map { GroundRaster(png: $0.png, corners: $0.corners.map(place), path: $0.path) })
    }
}
