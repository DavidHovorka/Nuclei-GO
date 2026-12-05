import Foundation

public enum LayerCollection {
    public static func adding(_ additions: [DoseLayer], to existing: [DoseLayer]) throws -> [DoseLayer] {
        let combined = existing + additions
        guard combined.count <= 256,
              combined.reduce(0, { $0 + $1.polygons.flatMap { $0 }.reduce(0) { $0 + $1.count } }) <= GeoJSONLoader.maximumVertices,
              combined.reduce(0, { $0 + ($1.raster?.png.count ?? 0) }) <= AnalysisManifest.maximumBytes else {
            throw CoreError.invalidGeoJSON
        }
        return combined
    }
}
