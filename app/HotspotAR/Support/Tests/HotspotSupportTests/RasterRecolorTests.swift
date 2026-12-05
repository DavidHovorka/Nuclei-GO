import CoreGraphics
import Foundation
import HotspotCore
import Testing
@testable import HotspotSupport

/// A 2×1 image: one pixel of `color` (straight alpha) and one transparent pixel.
private func image(_ color: LayerColor) throws -> CGImage {
    func premultiplied(_ channel: UInt8) -> UInt8 { UInt8((Double(channel) * Double(color.a) / 255).rounded()) }
    let pixels: [UInt8] = [premultiplied(color.r), premultiplied(color.g), premultiplied(color.b), color.a, 0, 0, 0, 0]
    let provider = try #require(CGDataProvider(data: Data(pixels) as CFData))
    let info = CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue)
    return try #require(CGImage(width: 2, height: 1, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: 8,
                                space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: info, provider: provider, decode: nil,
                                shouldInterpolate: false, intent: .defaultIntent))
}

private func pixels(_ image: CGImage) throws -> [UInt8] {
    var buffer = [UInt8](repeating: 0, count: image.width * image.height * 4)
    let info: UInt32 = CGImageAlphaInfo.premultipliedLast.rawValue
    let drawn: Bool = buffer.withUnsafeMutableBytes { raw in
        guard let context = CGContext(data: raw.baseAddress, width: image.width, height: image.height, bitsPerComponent: 8,
                                      bytesPerRow: image.width * 4, space: CGColorSpaceCreateDeviceRGB(),
                                      bitmapInfo: info) else { return false }
        context.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        return true
    }
    #expect(drawn)
    return buffer
}

@Test func decodedNuclideRasterTakesTheNuclideShade() throws {
    let source = LayerColor(r: 231, g: 92, b: 12, a: 190)
    let bins: [ColorScaleBin] = [ColorScaleBin(low: nil, high: 20, rgba: LayerColor(r: 0, g: 0, b: 0, a: 0)),
                                 ColorScaleBin(low: 20, high: nil, rgba: source)]
    let recolor = try #require(RasterRecolor(nuclide: "Ir-192", bins: bins))
    let result = try #require(RasterImageDecoder.recolored(try image(source), recolor))
    #expect(result.width == 2 && result.height == 1)
    let values: [UInt8] = try pixels(result)
    let target: LayerColor = NuclidePalette.shade("Ir-192", index: 0, count: 1)
    #expect(values[3] == target.a)
    let straightBlue: Double = Double(values[2]) * 255 / Double(values[3])
    let straightRed: Double = Double(values[0]) * 255 / Double(values[3])
    #expect(abs(straightBlue - Double(target.b)) <= 2)
    #expect(abs(straightRed - Double(target.r)) <= 2)
    #expect(values[7] == 0)
}
