import Foundation
import HotspotCore
import ImageIO
import Testing
@testable import HotspotSupport

@Test func textureBudgetBoundsAllLayersAndPreservesAspect() throws {
    for count in [1, 2, 3, 8, 64, 4096, RasterTextureBudget.totalPixels] {
        let dimension = RasterTextureBudget.maximumDimension(rasterCount: count)
        #expect(dimension <= 2048)
        #expect(dimension * dimension * count <= RasterTextureBudget.totalPixels)
        let size = try #require(RasterTextureBudget.dimensions(width: 4096, height: 2048, rasterCount: count))
        #expect(size.width <= dimension)
        #expect(size.height <= dimension)
        #expect(abs(Double(size.height) - Double(size.width) / 2) <= 1)
    }
    let unchanged = try #require(RasterTextureBudget.dimensions(width: 80, height: 40, rasterCount: 1))
    #expect(unchanged.width == 80 && unchanged.height == 40)
    let portrait = try #require(RasterTextureBudget.dimensions(width: 100, height: 4000, rasterCount: 1))
    #expect(portrait.height == 2048 && portrait.width == 51)
}

@Test func textureBudgetRejectsInvalidSizesAndCounts() {
    for count in [0, -1, Int.max] {
        #expect(RasterTextureBudget.maximumDimension(rasterCount: count) == 0)
        #expect(RasterTextureBudget.dimensions(width: 10, height: 10, rasterCount: count) == nil)
    }
    #expect(RasterTextureBudget.dimensions(width: 0, height: 1, rasterCount: 1) == nil)
    #expect(RasterTextureBudget.dimensions(width: 1, height: -1, rasterCount: 1) == nil)
}

private func rasterPNG() throws -> Data {
    let context = try #require(CGContext(data: nil, width: 4096, height: 128, bitsPerComponent: 8,
        bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
    let image = try #require(context.makeImage())
    let output = NSMutableData()
    let destination = try #require(CGImageDestinationCreateWithData(output, "public.png" as CFString, 1, nil))
    CGImageDestinationAddImage(destination, image, nil)
    #expect(CGImageDestinationFinalize(destination))
    return output as Data
}

@Test func rasterDecoderDownsamplesBeforeTextureUpload() async throws {
    let png = try rasterPNG()
    for count in [1, 8] {
        let image = try #require(try await RasterImageDecoder.shared.decode(png, rasterCount: count))
        #expect(image.width == RasterTextureBudget.maximumDimension(rasterCount: count))
        #expect(image.height <= 128)
        #expect(image.width * image.height * count <= RasterTextureBudget.totalPixels)
    }
    #expect(try await RasterImageDecoder.shared.decode(Data(), rasterCount: 1) == nil)
}

@Test func rasterDecoderHonorsCancellation() async throws {
    let operation = Task {
        withUnsafeCurrentTask { $0?.cancel() }
        return try await RasterImageDecoder.shared.decode(Data(), rasterCount: 1)
    }
    do {
        _ = try await operation.value
        Issue.record("Cancelled decode should throw")
    } catch is CancellationError {
    }
}

@Test func warningRadiusBucketsJitterWithoutUnderestimating() throws {
    #expect(OverlayGeometry.warningRadius(1.01) == OverlayGeometry.warningRadius(1.24))
    #expect(OverlayGeometry.warningRadius(1.25) == 1.25)
    #expect(OverlayGeometry.warningRadius(1.25001) == 1.5)
    let buckets = try Set((1...2000).map { try #require(OverlayGeometry.warningRadius(Double($0) / 100)) })
    #expect(buckets.count == 80)
}

@Test func rasterHeaderSizeDoesNotNeedDecoding() throws {
    let size = try #require(RasterImageDecoder.pixelSize(try rasterPNG()))
    #expect(size.width == 4096 && size.height == 128)
    #expect(RasterImageDecoder.pixelSize(Data()) == nil)
    #expect(RasterImageDecoder.pixelSize(Data("not an image".utf8)) == nil)
}

@Test func reusableWarningBandMatchesFreshGeometryForEveryRadius() {
    let rings = [
        [EN(e: 0, n: 0), EN(e: 10, n: 0), EN(e: 10, n: 10), EN(e: 0, n: 10), EN(e: 0, n: 0)],
        [EN(e: 3, n: 3), EN(e: 3, n: 3), EN(e: 3, n: 7), EN(e: 7, n: 7), EN(e: 3, n: 3)],
    ]
    let band = WarningBand(rings: rings)
    #expect(band.count == band.offsets.count)
    // 4 + 3 non-degenerate edges and 5 + 5 corners, 6 vertices each.
    #expect(band.count == (7 + 10) * 6)
    for radius in [0.05, 0.25, 1, 7.5, 20] {
        let vertices = band.vertices(radius: radius)
        #expect(vertices.count == band.count)
        for (point, base) in zip(vertices, band.bases) {
            let distance = hypot(point.e - base.e, point.n - base.n)
            #expect(abs(distance - radius) < 1e-9 || abs(distance - radius * Double(2).squareRoot()) < 1e-9)
        }
        #expect(vertices == OverlayGeometry.boundaryBand(rings: rings, radius: radius))
    }
    for invalid in [0, -1, Double.nan, .infinity] {
        #expect(band.vertices(radius: invalid).isEmpty)
    }
    #expect(WarningBand(rings: []).count == 0)
}
