import Foundation

/// Bounds the decoded size of all ground-raster textures together. The PNG file limit (32 MiB compressed) says little
/// about decoded memory: one 4096 × 4096 RGBA image alone is 64 MiB before GPU copies and mipmaps.
public enum RasterTextureBudget {
    /// Longest side of any single decoded raster texture.
    public static let maximumDimension = 2048
    /// Pixels shared by all loaded rasters (8 Mpx ≈ 32 MiB as RGBA8, before mipmaps).
    public static let totalPixels = 8 * 1024 * 1024

    /// Longest side allowed for each of `rasterCount` rasters so that their square bounds fit `totalPixels`; 0 when invalid.
    public static func maximumDimension(rasterCount: Int) -> Int {
        guard rasterCount > 0, rasterCount <= totalPixels else { return 0 }
        return min(maximumDimension, Int(Double(totalPixels / rasterCount).squareRoot()))
    }

    /// Downscaled size preserving aspect ratio, never upscaled; nil for invalid sizes or counts.
    public static func dimensions(width: Int, height: Int, rasterCount: Int) -> (width: Int, height: Int)? {
        let limit = maximumDimension(rasterCount: rasterCount)
        guard width > 0, height > 0, limit > 0 else { return nil }
        let scale = min(1, Double(limit) / Double(max(width, height)))
        return (max(1, Int((Double(width) * scale).rounded(.down))),
                max(1, Int((Double(height) * scale).rounded(.down))))
    }
}
