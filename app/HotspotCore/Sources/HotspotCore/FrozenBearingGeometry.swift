import Foundation

/// Maps a normalized, top-left display point back to the original camera image.
/// Coefficients follow CGAffineTransform: x' = a*x + c*y + tx, y' = b*x + d*y + ty.
public struct BearingDisplayTransform: Sendable {
    public let a, b, c, d, tx, ty: Double

    public init(a: Double, b: Double, c: Double, d: Double, tx: Double, ty: Double) {
        self.a = a; self.b = b; self.c = c; self.d = d; self.tx = tx; self.ty = ty
    }
}

/// Immutable camera calibration and pose from the exact frame shown to the user. No ARFrame or pixel buffer.
public struct FrozenBearingGeometry: Sendable {
    public let width, height, fx, fy, cx, cy: Double
    public let right, up, back: SIMD3<Double>
    public let displayToImage: BearingDisplayTransform

    public init(width: Double, height: Double, fx: Double, fy: Double, cx: Double, cy: Double,
                right: SIMD3<Double>, up: SIMD3<Double>, back: SIMD3<Double>,
                displayToImage: BearingDisplayTransform) {
        self.width = width; self.height = height
        self.fx = fx; self.fy = fy; self.cx = cx; self.cy = cy
        self.right = right; self.up = up; self.back = back
        self.displayToImage = displayToImage
    }

    public struct Measurement: Sendable {
        public let azimuthAR: Double
        public let aimSigmaRad: Double
        public let pixelSigma: Double
    }

    /// `pointsPerImagePixel` is the base rendered scale before the user's pinch zoom.
    /// A three-point tap sigma becomes source pixels, then a horizontal angular sigma with a 0.1 degree floor.
    public func measurement(displayX: Double, displayY: Double, zoom: Double,
                            pointsPerImagePixel: Double, tapSigmaPoints: Double = 3) -> Measurement? {
        let values = [width, height, fx, fy, cx, cy, displayX, displayY, zoom,
                      pointsPerImagePixel, tapSigmaPoints]
        guard values.allSatisfy(\.isFinite), width > 0, height > 0, fx > 0, fy > 0,
              (0...1).contains(displayX), (0...1).contains(displayY),
              zoom > 0, pointsPerImagePixel > 0, tapSigmaPoints > 0 else { return nil }
        let transform = displayToImage
        let x = (transform.a * displayX + transform.c * displayY + transform.tx) * width
        let y = (transform.b * displayX + transform.d * displayY + transform.ty) * height
        guard x.isFinite, y.isFinite, x >= 0, y >= 0, x <= width, y <= height,
              let azimuth = self.azimuth(pixelX: x, pixelY: y) else { return nil }
        let pixelSigma = tapSigmaPoints / (pointsPerImagePixel * zoom)
        // Propagate independent source-pixel perturbations through the camera pose into horizontal bearing.
        guard let plusX = self.azimuth(pixelX: x + pixelSigma, pixelY: y),
              let minusX = self.azimuth(pixelX: x - pixelSigma, pixelY: y),
              let plusY = self.azimuth(pixelX: x, pixelY: y + pixelSigma),
              let minusY = self.azimuth(pixelX: x, pixelY: y - pixelSigma) else { return nil }
        let sigmaX = wrappedDifference(plusX, minusX) / 2
        let sigmaY = wrappedDifference(plusY, minusY) / 2
        let sigma = max(0.1 * .pi / 180, hypot(sigmaX, sigmaY))
        guard sigma.isFinite, pixelSigma.isFinite else { return nil }
        return Measurement(azimuthAR: azimuth, aimSigmaRad: sigma, pixelSigma: pixelSigma)
    }

    private func azimuth(pixelX: Double, pixelY: Double) -> Double? {
        // Image y points down; ARKit camera y points up and its forward axis is -z.
        let ray = right * ((pixelX - cx) / fx) - up * ((pixelY - cy) / fy) - back
        let length = sqrt(ray.x * ray.x + ray.y * ray.y + ray.z * ray.z)
        let horizontal = hypot(ray.x, ray.z)
        guard length.isFinite, length > 0, horizontal / length > 0.2 else { return nil }
        // ARPlanar uses (x, -z), with azimuth measured counterclockwise from +x.
        return atan2(-ray.z, ray.x)
    }

    private func wrappedDifference(_ lhs: Double, _ rhs: Double) -> Double {
        atan2(sin(lhs - rhs), cos(lhs - rhs))
    }
}
