import Foundation
import Testing
@testable import HotspotSupport

private let identityDisplay = CaptureDepthSampling.DisplayTransform(a: 1, b: 0, c: 0, d: 1, tx: 0, ty: 0)

@Test func depthPixelInvertsLandscapeAspectFillCrop() throws {
    // Image x=0.35 maps to viewport x=0.2 after a 2x horizontal crop.
    let display = CaptureDepthSampling.DisplayTransform(a: 2, b: 0, c: 0, d: 1, tx: -0.5, ty: 0)
    let pixel = try #require(CaptureDepthSampling.depthPixel(viewX: 200, viewY: 150,
        viewportWidth: 1000, viewportHeight: 600, display: display, depthWidth: 200, depthHeight: 100))
    #expect(abs(pixel.x - 70) < 1e-10)
    #expect(abs(pixel.y - 25) < 1e-10)
}

@Test func depthPixelInvertsPortraitRotationAndCrop() throws {
    // A quarter turn plus vertical crop: (u,v) -> (1-v, 2u-0.5).
    let display = CaptureDepthSampling.DisplayTransform(a: 0, b: 2, c: -1, d: 0, tx: 1, ty: -0.5)
    let pixel = try #require(CaptureDepthSampling.depthPixel(viewX: 240, viewY: 200,
        viewportWidth: 600, viewportHeight: 1000, display: display, depthWidth: 200, depthHeight: 100))
    #expect(abs(pixel.x - 70) < 1e-10)
    #expect(abs(pixel.y - 60) < 1e-10)
}

@Test func depthPixelInvertsOppositeLandscapeOrientation() throws {
    let display = CaptureDepthSampling.DisplayTransform(a: -1, b: 0, c: 0, d: -1, tx: 1, ty: 1)
    let pixel = try #require(CaptureDepthSampling.depthPixel(viewX: 200, viewY: 150,
        viewportWidth: 1000, viewportHeight: 600, display: display, depthWidth: 200, depthHeight: 100))
    #expect(abs(pixel.x - 160) < 1e-10)
    #expect(abs(pixel.y - 75) < 1e-10)
}

@Test func depthPixelRejectsInvalidTransformsAndViewportPoints() {
    let singular = CaptureDepthSampling.DisplayTransform(a: 0, b: 0, c: 0, d: 1, tx: 0, ty: 0)
    #expect(CaptureDepthSampling.depthPixel(viewX: 50, viewY: 50, viewportWidth: 100, viewportHeight: 100,
        display: singular, depthWidth: 10, depthHeight: 10) == nil)
    for point in [Double.nan, Double.infinity, -1, 100] {
        #expect(CaptureDepthSampling.depthPixel(viewX: point, viewY: 50, viewportWidth: 100, viewportHeight: 100,
            display: identityDisplay, depthWidth: 10, depthHeight: 10) == nil)
    }
    #expect(CaptureDepthSampling.depthPixel(viewX: 0, viewY: 0, viewportWidth: 0, viewportHeight: 100,
        display: identityDisplay, depthWidth: 10, depthHeight: 10) == nil)
    let outside = CaptureDepthSampling.DisplayTransform(a: 1, b: 0, c: 0, d: 1, tx: 2, ty: 0)
    #expect(CaptureDepthSampling.depthPixel(viewX: 50, viewY: 50, viewportWidth: 100, viewportHeight: 100,
        display: outside, depthWidth: 10, depthHeight: 10) == nil)
}

private func sampleSyntheticPatch(depths: [Float], confidences: [UInt8]) -> CaptureDepthSampling.Patch {
    CaptureDepthSampling.patch(at: .init(x: 2.5, y: 2.5), width: 5, height: 5) { x, y in
        (depths[y * 5 + x], confidences[y * 5 + x])
    }
}

@Test func depthPatchUsesHighConfidenceMedianAndReportsCoverage() throws {
    var depths = [Float](repeating: 2, count: 25)
    var confidences = [UInt8](repeating: 2, count: 25)
    // Seven low-confidence outliers must not contaminate an otherwise valid patch.
    for index in 0..<7 { depths[index] = 4; confidences[index] = 1 }
    let patch = sampleSyntheticPatch(depths: depths, confidences: confidences)
    let depth = try #require(patch.depth)
    #expect(depth == 2)
    #expect(patch.validPixelFraction == 18.0 / 25)
    #expect(patch.meanConfidence == 43.0 / 25)
    #expect(patch.fallbackReason == nil)
    confidences[7] = 0
    let rejected = sampleSyntheticPatch(depths: depths, confidences: confidences)
    #expect(rejected.depth == nil)
    #expect(rejected.fallbackReason == "insufficient_high_confidence")
}

@Test func depthPatchRejectsPoleEdgeAndInvalidDepths() {
    var depths = [Float](repeating: 2, count: 25)
    let confidences = [UInt8](repeating: 2, count: 25)
    for index in 0..<10 { depths[index] = 4 }
    let edge = sampleSyntheticPatch(depths: depths, confidences: confidences)
    #expect(edge.depth == nil)
    #expect(edge.validPixelFraction == 1)
    #expect(edge.fallbackReason == "depth_discontinuity")
    let invalid: [Float] = [.nan, .infinity, -.infinity, 0, -1]
    for index in 0..<25 { depths[index] = invalid[index % invalid.count] }
    let empty = sampleSyntheticPatch(depths: depths, confidences: confidences)
    #expect(empty.depth == nil)
    #expect(empty.validPixelFraction == 0)
    #expect(empty.fallbackReason == "insufficient_high_confidence")
}

@Test func depthPatchAcceptsSmallSurfaceNoiseAndRejectsIncompleteFootprints() throws {
    let depths = (0..<25).map { Float(2 + Double($0 % 3) * 0.01) }
    let patch = sampleSyntheticPatch(depths: depths, confidences: [UInt8](repeating: 2, count: 25))
    let depth = try #require(patch.depth)
    #expect(abs(depth - 2.01) < 1e-5)
    for pixel in [CaptureDepthSampling.Pixel(x: 1, y: 2), .init(x: 4, y: 2), .init(x: .nan, y: 2)] {
        let incomplete = CaptureDepthSampling.patch(at: pixel, width: 5, height: 5) { _, _ in
            Issue.record("An incomplete patch must not read outside the image")
            return (2, 2)
        }
        #expect(incomplete.depth == nil)
        #expect(incomplete.fallbackReason == "patch_outside_image")
    }
}

@Test func depthUnprojectionScalesIntrinsicsAndUsesARKitAxes() throws {
    let intrinsics = CaptureDepthSampling.Intrinsics(fx: 1000, fy: 800, cx: 1000, cy: 600)
    let center = try #require(CaptureDepthSampling.unproject(.init(x: 100, y: 60), depth: 2,
        intrinsics: intrinsics, imageWidth: 2000, imageHeight: 1200, depthWidth: 200, depthHeight: 120))
    #expect(center == SIMD3<Double>(0, 0, -2))
    // A point to the right and below the principal point becomes positive X, negative Y and negative Z.
    let point = try #require(CaptureDepthSampling.unproject(.init(x: 125, y: 70), depth: 2,
        intrinsics: intrinsics, imageWidth: 2000, imageHeight: 1200, depthWidth: 200, depthHeight: 120))
    #expect(abs(point.x - 0.5) < 1e-10)
    #expect(abs(point.y + 0.25) < 1e-10)
    #expect(point.z == -2)
    // A synthetic nonuniform resolution catches reuse of the horizontal scale for vertical intrinsics.
    let nonuniform = try #require(CaptureDepthSampling.unproject(.init(x: 125, y: 140), depth: 2,
        intrinsics: intrinsics, imageWidth: 2000, imageHeight: 1200, depthWidth: 200, depthHeight: 240))
    #expect(nonuniform == point)
}

@Test func depthUnprojectionBoundsRadialDistanceAndRejectsInvalidInputs() {
    let intrinsics = CaptureDepthSampling.Intrinsics(fx: 100, fy: 100, cx: 50, cy: 50)
    for depth in [Double.nan, Double.infinity, -1, 0, 5.01] {
        #expect(CaptureDepthSampling.unproject(.init(x: 50, y: 50), depth: depth, intrinsics: intrinsics,
            imageWidth: 100, imageHeight: 100, depthWidth: 100, depthHeight: 100) == nil)
    }
    #expect(CaptureDepthSampling.unproject(.init(x: 50, y: 50), depth: 5, intrinsics: intrinsics,
        imageWidth: 100, imageHeight: 100, depthWidth: 100, depthHeight: 100) != nil)
    #expect(CaptureDepthSampling.unproject(.init(x: 90, y: 90), depth: 4.9, intrinsics: intrinsics,
        imageWidth: 100, imageHeight: 100, depthWidth: 100, depthHeight: 100) == nil)
    let invalid = CaptureDepthSampling.Intrinsics(fx: 0, fy: 100, cx: 50, cy: 50)
    #expect(CaptureDepthSampling.unproject(.init(x: 50, y: 50), depth: 2, intrinsics: invalid,
        imageWidth: 100, imageHeight: 100, depthWidth: 100, depthHeight: 100) == nil)
}

@Test func depthPixelAndUnprojectionAgreeAtNativeLiDARResolution() throws {
    // Portrait display rotates the 1920x1440 camera image; depth stays in its native 256x192 orientation.
    let display = CaptureDepthSampling.DisplayTransform(a: 0, b: 1, c: -1, d: 0, tx: 1, ty: 0)
    let pixel = try #require(CaptureDepthSampling.depthPixel(viewX: 576, viewY: 640,
        viewportWidth: 768, viewportHeight: 1024, display: display, depthWidth: 256, depthHeight: 192))
    #expect(pixel == CaptureDepthSampling.Pixel(x: 160, y: 48))
    let intrinsics = CaptureDepthSampling.Intrinsics(fx: 1500, fy: 1500, cx: 960, cy: 720)
    let point = try #require(CaptureDepthSampling.unproject(pixel, depth: 2, intrinsics: intrinsics,
        imageWidth: 1920, imageHeight: 1440, depthWidth: 256, depthHeight: 192))
    #expect(abs(point.x - 0.32) < 1e-10)
    #expect(abs(point.y - 0.48) < 1e-10)
    #expect(point.z == -2)
}
