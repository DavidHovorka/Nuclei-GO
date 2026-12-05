import Foundation

/// AR uses contour lines by default. Rasters and unlevelled site areas remain optional.
/// This policy does not affect the 2D map or the independent boundary walls.
public enum ARLayerVisibility {
    public enum Kind: String, Sendable {
        case contour, raster, area
    }

    public static func kind(_ layer: DoseLayer) -> Kind {
        if layer.raster != nil { return .raster }
        if layer.levelMicroSvPerHour != nil || NuclideLayers.contourLevel(layer) != nil
            || NuclideLayers.nuclide(layer) != nil { return .contour }
        return .area
    }

    public static func defaultVisible(_ layers: [DoseLayer]) -> Set<Int> {
        Set(layers.indices.filter { kind(layers[$0]) == .contour && NuclideLayers.nuclide(layers[$0]) == nil })
    }
}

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
