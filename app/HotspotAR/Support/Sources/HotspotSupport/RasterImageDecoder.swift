import Foundation
import ImageIO

/// Decodes ground-raster PNGs away from the main actor, downsampled to `RasterTextureBudget` before any full-size
/// bitmap exists. The actor serialises decodes, so at most one raster is being decoded at a time.
public actor RasterImageDecoder {
    public static let shared = RasterImageDecoder()

    /// Pixel size from the image header only, without decoding the bitmap.
    public nonisolated static func pixelSize(_ data: Data) -> (width: Int, height: Int)? {
        guard let source = CGImageSourceCreateWithData(data as CFData, [kCGImageSourceShouldCache: false] as CFDictionary),
              CGImageSourceGetCount(source) > 0,
              let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              let width = (properties[kCGImagePropertyPixelWidth] as? NSNumber)?.intValue,
              let height = (properties[kCGImagePropertyPixelHeight] as? NSNumber)?.intValue,
              width > 0, height > 0 else { return nil }
        return (width, height)
    }

    /// Returns the image scaled so that `rasterCount` such rasters fit the shared pixel budget, or nil for invalid data.
    /// Throws `CancellationError` when the calling task is cancelled.
    public func decode(_ data: Data, rasterCount: Int) throws -> CGImage? {
        try Task.checkCancellation()
        let image: CGImage? = autoreleasepool {
            let limit = RasterTextureBudget.maximumDimension(rasterCount: rasterCount)
            guard limit > 0,
                  let source = CGImageSourceCreateWithData(data as CFData, [kCGImageSourceShouldCache: false] as CFDictionary),
                  let image = CGImageSourceCreateThumbnailAtIndex(source, 0, [
                    kCGImageSourceCreateThumbnailFromImageAlways: true,
                    kCGImageSourceThumbnailMaxPixelSize: limit,
                    kCGImageSourceShouldCacheImmediately: true
                  ] as CFDictionary), image.width <= limit, image.height <= limit else { return nil }
            return image
        }
        try Task.checkCancellation()
        return image
    }
}
