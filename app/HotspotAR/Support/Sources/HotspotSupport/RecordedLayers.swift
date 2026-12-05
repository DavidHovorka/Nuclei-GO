import Foundation
import HotspotCore

/// An analysis manifest layer embedded in a sensor recording context.
///
/// Polygons are stored inline in the frame of the recorded `site.origin`, before any relocation, exactly like
/// the layers the app keeps for re-placing the site. Raster PNGs are not embedded: the layer keeps its corners,
/// the PNG path relative to the results folder and its SHA-256, so replay can reload the identical file.
public struct RecordedLayer: Codable, Sendable, Equatable {
    public struct RasterReference: Codable, Sendable, Equatable {
        public let path: String
        public let sha256: String
        public let byteCount: Int
        public let corners: [EN]

        public init(path: String, sha256: String, byteCount: Int, corners: [EN]) {
            self.path = path; self.sha256 = sha256; self.byteCount = byteCount; self.corners = corners
        }

        /// True when `png` is the exact file this reference was recorded from.
        public func matches(_ png: Data) -> Bool {
            png.count == byteCount && ContentHash.sha256Hex(png) == sha256
        }
    }

    public let id: String
    public let levelMicroSvPerHour: Double?
    public let polygons: [[[EN]]]
    public let properties: [String: String]
    public let raster: RasterReference?

    public init(id: String, levelMicroSvPerHour: Double?, polygons: [[[EN]]], properties: [String: String],
                raster: RasterReference? = nil) {
        self.id = id; self.levelMicroSvPerHour = levelMicroSvPerHour
        self.polygons = polygons; self.properties = properties; self.raster = raster
    }

    /// Human-readable name used in warnings about rasters that cannot be recorded or restored.
    public var title: String { properties["title"].flatMap { $0.isEmpty ? nil : $0 } ?? id }
}

/// Layers rebuilt from a recording context, with the raster layers that could not be restored.
public struct RestoredLayers: Sendable {
    public let layers: [DoseLayer]
    public let missingRasters: [String]
}

public enum RecordedLayers {
    public static let maximumLayers = 256

    /// Converts imported analysis layers for a recording context. Raster layers without a known relative PNG path
    /// cannot be reloaded on replay, so they are left out and reported by title.
    public static func make(from layers: [DoseLayer]) -> (layers: [RecordedLayer], omittedRasters: [String]) {
        var recorded: [RecordedLayer] = []
        var omitted: [String] = []
        for layer in layers {
            var reference: RecordedLayer.RasterReference?
            if let raster = layer.raster {
                guard let path = raster.path, isSafeRelativePath(path) else {
                    omitted.append(layer.properties["title"] ?? layer.id)
                    continue
                }
                reference = RecordedLayer.RasterReference(path: path, sha256: ContentHash.sha256Hex(raster.png),
                                                          byteCount: raster.png.count, corners: raster.corners)
            }
            recorded.append(RecordedLayer(id: layer.id, levelMicroSvPerHour: layer.levelMicroSvPerHour,
                                          polygons: layer.polygons, properties: layer.properties, raster: reference))
        }
        return (recorded, omitted)
    }

    /// Rebuilds the recorded layers. `png` returns a candidate file for a raster reference (for example from a
    /// remembered results folder); a raster layer is restored only when that file matches the recorded hash,
    /// otherwise it is left out and listed in `missingRasters`, so replay never shows a different raster.
    public static func restore(_ recorded: [RecordedLayer],
                               png: (RecordedLayer.RasterReference) -> Data? = { _ in nil }) -> RestoredLayers {
        var layers: [DoseLayer] = []
        var missing: [String] = []
        for layer in recorded {
            var raster: GroundRaster?
            if let reference = layer.raster {
                guard let data = png(reference), reference.matches(data) else {
                    missing.append(layer.title)
                    continue
                }
                raster = GroundRaster(png: data, corners: reference.corners, path: reference.path)
            }
            layers.append(DoseLayer(id: layer.id, levelMicroSvPerHour: layer.levelMicroSvPerHour,
                                    polygons: layer.polygons, properties: layer.properties, raster: raster))
        }
        return RestoredLayers(layers: layers, missingRasters: missing)
    }

    /// All layers of a recording context in the frame of `site.origin`: GeoJSON layers first, then the restored
    /// manifest layers. The caller places them with `site.placed(_:)` like freshly imported layers.
    public static func contextLayers(site: SitePackage, geoJSON: Data, layers recorded: [RecordedLayer]?,
                                     png: (RecordedLayer.RasterReference) -> Data? = { _ in nil }) throws -> RestoredLayers {
        let geoLayers = try GeoJSONLoader.loadIsolines(geoJSON, frame: SiteFrame(origin: site.origin))
        let restored = restore(recorded ?? [], png: png)
        return RestoredLayers(layers: geoLayers + restored.layers, missingRasters: restored.missingRasters)
    }

    /// Rejects recorded layers that the app could not have produced from a valid manifest import.
    static func validate(_ recorded: [RecordedLayer], alongside geoLayers: [DoseLayer]) throws {
        func vertices(_ polygons: [[[EN]]]) -> Int { polygons.reduce(0) { $0 + $1.reduce(0) { $0 + $1.count } } }
        let vertexCount = (geoLayers.map(\.polygons) + recorded.map(\.polygons)).reduce(0) { $0 + vertices($1) }
        let rasterBytes = recorded.reduce(0) { $0 + ($1.raster?.byteCount ?? 0) }
        guard geoLayers.count + recorded.count <= maximumLayers, vertexCount <= GeoJSONLoader.maximumVertices,
              rasterBytes <= AnalysisManifest.maximumBytes else { throw RecordingError.invalidContext }
        for layer in recorded {
            guard !layer.id.isEmpty, layer.levelMicroSvPerHour.map({ $0.isFinite && $0 >= 0 }) ?? true,
                  layer.polygons.allSatisfy({ $0.allSatisfy { $0.allSatisfy(finite) } }) else {
                throw RecordingError.invalidContext
            }
            do {
                if !layer.polygons.isEmpty { try PolygonValidation.validate(layer.polygons) }
            } catch { throw RecordingError.invalidContext }
            if let raster = layer.raster {
                let hexDigits = Set("0123456789abcdef")
                guard isSafeRelativePath(raster.path), raster.sha256.count == 64, raster.sha256.allSatisfy(hexDigits.contains),
                      (1...AnalysisManifest.maximumBytes).contains(raster.byteCount),
                      raster.corners.count == 4, raster.corners.allSatisfy(finite) else { throw RecordingError.invalidContext }
            }
        }
    }

    /// Same rule as manifest resource paths: relative, no empty, `.` or `..` components, no escapes.
    public static func isSafeRelativePath(_ path: String) -> Bool {
        let parts = path.split(separator: "/", omittingEmptySubsequences: false)
        return !parts.isEmpty && parts.allSatisfy { !$0.isEmpty && $0 != "." && $0 != ".." }
            && !path.contains("\\") && !path.contains(":") && !path.contains("%")
    }

    private static func finite(_ point: EN) -> Bool { point.e.isFinite && point.n.isFinite }
}
