import Foundation

/// Small, synchronous depth operations. No camera frames or pixel buffers are retained here.
public enum CaptureDepthSampling {
    public static let maximumDistance = 5.0
    public static let patchRadius = 2

    /// ARKit's normalized image-to-viewport affine transform, including orientation and aspect-fill cropping.
    public struct DisplayTransform: Sendable {
        public let a, b, c, d, tx, ty: Double

        public init(a: Double, b: Double, c: Double, d: Double, tx: Double, ty: Double) {
            self.a = a
            self.b = b
            self.c = c
            self.d = d
            self.tx = tx
            self.ty = ty
        }
    }

    public struct Pixel: Equatable, Sendable {
        /// Continuous image coordinates; floor selects the containing depth pixel.
        public let x, y: Double
        public init(x: Double, y: Double) { self.x = x; self.y = y }
    }

    public struct Intrinsics: Sendable {
        public let fx, fy, cx, cy: Double
        public init(fx: Double, fy: Double, cx: Double, cy: Double) {
            self.fx = fx; self.fy = fy; self.cx = cx; self.cy = cy
        }
    }

    public struct Patch: Sendable {
        public let depth: Double?
        public let validPixelFraction: Double
        /// Mean of confidence levels (0, 1, 2) across the full patch, including rejected pixels.
        public let meanConfidence: Double
        public let fallbackReason: String?
    }

    /// Inverts the frame display transform before mapping a viewport point into the depth image.
    public static func depthPixel(viewX: Double, viewY: Double, viewportWidth: Double, viewportHeight: Double,
                                  display: DisplayTransform, depthWidth: Int, depthHeight: Int) -> Pixel? {
        guard viewportWidth.isFinite, viewportHeight.isFinite, viewportWidth > 0, viewportHeight > 0,
              viewX.isFinite, viewY.isFinite, (0..<viewportWidth).contains(viewX),
              (0..<viewportHeight).contains(viewY), depthWidth > 0, depthHeight > 0 else { return nil }
        let determinant = display.a * display.d - display.b * display.c
        guard determinant.isFinite, abs(determinant) > 1e-12 else { return nil }
        let x = viewX / viewportWidth - display.tx
        let y = viewY / viewportHeight - display.ty
        let imageX = (display.d * x - display.c * y) / determinant
        let imageY = (-display.b * x + display.a * y) / determinant
        guard imageX.isFinite, imageY.isFinite, (0..<1.0).contains(imageX), (0..<1.0).contains(imageY) else { return nil }
        return Pixel(x: imageX * Double(depthWidth), y: imageY * Double(depthHeight))
    }

    /// Reads only a 5x5 patch. Only finite positive pixels with ARConfidenceLevel.high (2) contribute depth.
    public static func patch(at pixel: Pixel, width: Int, height: Int,
                             read: (Int, Int) -> (depth: Float, confidence: UInt8)) -> Patch {
        guard pixel.x.isFinite, pixel.y.isFinite, width >= 5, height >= 5,
              pixel.x >= 2, pixel.y >= 2, pixel.x < Double(width - 2), pixel.y < Double(height - 2) else {
            return Patch(depth: nil, validPixelFraction: 0, meanConfidence: 0, fallbackReason: "patch_outside_image")
        }
        let centerX = Int(pixel.x.rounded(.down))
        let centerY = Int(pixel.y.rounded(.down))
        var depths: [Double] = []
        depths.reserveCapacity(25)
        var confidenceSum = 0.0
        for y in (centerY - patchRadius)...(centerY + patchRadius) {
            for x in (centerX - patchRadius)...(centerX + patchRadius) {
                let sample = read(x, y)
                confidenceSum += Double(min(sample.confidence, 2))
                if sample.confidence == 2, sample.depth.isFinite, sample.depth > 0 {
                    depths.append(Double(sample.depth))
                }
            }
        }
        let fraction = Double(depths.count) / 25
        let confidence = confidenceSum / 25
        guard depths.count >= 18 else {
            return Patch(depth: nil, validPixelFraction: fraction, meanConfidence: confidence,
                         fallbackReason: "insufficient_high_confidence")
        }
        depths.sort()
        let median = depths[depths.count / 2]
        // A pole edge must not blend foreground and background, even if both have high confidence.
        guard depths[depths.count - 1] - depths[0] <= max(0.08, median * 0.03) else {
            return Patch(depth: nil, validPixelFraction: fraction, meanConfidence: confidence,
                         fallbackReason: "depth_discontinuity")
        }
        return Patch(depth: median, validPixelFraction: fraction, meanConfidence: confidence, fallbackReason: nil)
    }

    /// Scales camera-image intrinsics to the depth resolution. ARKit camera space looks along negative Z,
    /// with positive Y up; the depth image has positive Y down. Depth is axial Z, not radial distance.
    public static func unproject(_ pixel: Pixel, depth: Double, intrinsics: Intrinsics,
                                 imageWidth: Double, imageHeight: Double, depthWidth: Int, depthHeight: Int) -> SIMD3<Double>? {
        guard imageWidth.isFinite, imageHeight.isFinite, imageWidth > 0, imageHeight > 0,
              depthWidth > 0, depthHeight > 0, depth.isFinite, depth > 0, depth <= maximumDistance,
              pixel.x.isFinite, pixel.y.isFinite,
              (0..<Double(depthWidth)).contains(pixel.x), (0..<Double(depthHeight)).contains(pixel.y),
              intrinsics.fx.isFinite, intrinsics.fy.isFinite, intrinsics.fx > 0, intrinsics.fy > 0,
              intrinsics.cx.isFinite, intrinsics.cy.isFinite else { return nil }
        let scaleX = Double(depthWidth) / imageWidth
        let scaleY = Double(depthHeight) / imageHeight
        let x = (pixel.x - intrinsics.cx * scaleX) * depth / (intrinsics.fx * scaleX)
        let y = -(pixel.y - intrinsics.cy * scaleY) * depth / (intrinsics.fy * scaleY)
        let point = SIMD3(x, y, -depth)
        let distance = sqrt(x * x + y * y + depth * depth)
        guard distance.isFinite, distance <= maximumDistance else { return nil }
        return point
    }
}
