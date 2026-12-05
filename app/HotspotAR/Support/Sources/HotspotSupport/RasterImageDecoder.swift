import CoreGraphics
import Foundation
import HotspotCore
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
    /// With `recolor`, the downsampled pixels are mapped to the nuclide shades (see `RasterRecolor`) before return;
    /// a failed recolouring returns nil instead of the pipeline colours.
    public func decode(_ data: Data, rasterCount: Int, recolor: RasterRecolor? = nil) throws -> CGImage? {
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
        guard let image, let recolor else { return image }
        let recoloured: CGImage? = autoreleasepool { Self.recolored(image, recolor) }
        try Task.checkCancellation()
        return recoloured
    }

    /// Draws `image` into a premultiplied RGBA8 buffer, maps every pixel and builds a new image from the buffer.
    public nonisolated static func recolored(_ image: CGImage, _ recolor: RasterRecolor) -> CGImage? {
        let width: Int = image.width
        let height: Int = image.height
        guard width > 0, height > 0 else { return nil }
        let bytesPerRow: Int = width * 4
        var pixels = [UInt8](repeating: 0, count: bytesPerRow * height)
        let space: CGColorSpace = CGColorSpaceCreateDeviceRGB()
        let info: UInt32 = CGImageAlphaInfo.premultipliedLast.rawValue
        let drawn: Bool = pixels.withUnsafeMutableBytes { buffer in
            guard let context = CGContext(data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8,
                                          bytesPerRow: bytesPerRow, space: space, bitmapInfo: info) else { return false }
            context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
            return true
        }
        guard drawn else { return nil }
        recolor.apply(premultipliedRGBA: &pixels)
        guard let provider = CGDataProvider(data: Data(pixels) as CFData) else { return nil }
        return CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: bytesPerRow,
                       space: space, bitmapInfo: CGBitmapInfo(rawValue: info), provider: provider, decode: nil,
                       shouldInterpolate: true, intent: .defaultIntent)
    }
}
