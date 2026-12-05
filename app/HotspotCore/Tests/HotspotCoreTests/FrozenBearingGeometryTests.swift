import Foundation
import XCTest
@testable import HotspotCore

final class FrozenBearingGeometryTests: XCTestCase {
    private let identity = BearingDisplayTransform(a: 1, b: 0, c: 0, d: 1, tx: 0, ty: 0)

    private func camera(scale: Double = 1, transform: BearingDisplayTransform? = nil,
                        right: SIMD3<Double> = SIMD3(1, 0, 0),
                        up: SIMD3<Double> = SIMD3(0, 1, 0),
                        back: SIMD3<Double> = SIMD3(0, 0, 1)) -> FrozenBearingGeometry {
        FrozenBearingGeometry(width: 2000 * scale, height: 1000 * scale,
                              fx: 1000 * scale, fy: 800 * scale, cx: 1000 * scale, cy: 500 * scale,
                              right: right, up: up, back: back, displayToImage: transform ?? identity)
    }

    func testCenterAndOffAxisPixelUseIntrinsicsAndARPlanarConvention() throws {
        let center = try XCTUnwrap(camera().measurement(displayX: 0.5, displayY: 0.5, zoom: 1, pointsPerImagePixel: 1))
        let right = try XCTUnwrap(camera().measurement(displayX: 0.75, displayY: 0.5, zoom: 1, pointsPerImagePixel: 1))
        XCTAssertEqual(center.azimuthAR, .pi / 2, accuracy: 1e-12)
        XCTAssertEqual(right.azimuthAR, atan2(1, 0.5), accuracy: 1e-12)
    }

    func testPortraitAndBothLandscapeDisplayTransformsMapToTheSamePixel() throws {
        let transforms = [identity,
                          BearingDisplayTransform(a: 0, b: -1, c: 1, d: 0, tx: 0, ty: 1),
                          BearingDisplayTransform(a: -1, b: 0, c: 0, d: -1, tx: 1, ty: 1),
                          BearingDisplayTransform(a: 0, b: 1, c: -1, d: 0, tx: 1, ty: 0)]
        let points = [(0.75, 0.4), (0.6, 0.75), (0.25, 0.6), (0.4, 0.25)]
        for (transform, point) in zip(transforms, points) {
            let value = try XCTUnwrap(camera(transform: transform).measurement(
                displayX: point.0, displayY: point.1, zoom: 1, pointsPerImagePixel: 1))
            XCTAssertEqual(value.azimuthAR, atan2(1, 0.5), accuracy: 1e-12)
        }
    }

    func testScalingImageAndIntrinsicsTogetherPreservesBearingAndSigma() throws {
        let original = try XCTUnwrap(camera().measurement(displayX: 0.7, displayY: 0.4, zoom: 1, pointsPerImagePixel: 0.25))
        let scaled = try XCTUnwrap(camera(scale: 0.5).measurement(displayX: 0.7, displayY: 0.4, zoom: 1, pointsPerImagePixel: 0.5))
        XCTAssertEqual(original.azimuthAR, scaled.azimuthAR, accuracy: 1e-12)
        XCTAssertEqual(original.aimSigmaRad, scaled.aimSigmaRad, accuracy: 1e-12)
    }

    func testPoseRotationRollAndVerticalImageAxisAffectBearing() throws {
        let yawed = camera(right: SIMD3(0, 0, -1), back: SIMD3(1, 0, 0))
        let center = try XCTUnwrap(yawed.measurement(displayX: 0.5, displayY: 0.5, zoom: 1, pointsPerImagePixel: 1))
        XCTAssertEqual(abs(center.azimuthAR), .pi, accuracy: 1e-12)
        let rolled = camera(right: SIMD3(0, 1, 0), up: SIMD3(-1, 0, 0))
        let lower = try XCTUnwrap(rolled.measurement(displayX: 0.5, displayY: 0.9, zoom: 1, pointsPerImagePixel: 1))
        XCTAssertEqual(lower.azimuthAR, atan2(1, 0.5), accuracy: 1e-12)
    }

    func testZoomReducesPixelSigmaUntilAngularFloorAndInvalidInputsAreRejected() throws {
        let wide = try XCTUnwrap(camera().measurement(displayX: 0.5, displayY: 0.5, zoom: 1, pointsPerImagePixel: 0.25))
        let zoomed = try XCTUnwrap(camera().measurement(displayX: 0.5, displayY: 0.5, zoom: 8, pointsPerImagePixel: 0.25))
        XCTAssertEqual(wide.pixelSigma, 12)
        XCTAssertEqual(zoomed.pixelSigma, 1.5)
        XCTAssertLessThan(zoomed.aimSigmaRad, wide.aimSigmaRad)
        XCTAssertEqual(zoomed.aimSigmaRad, 0.1 * .pi / 180, accuracy: 1e-12)
        XCTAssertNil(camera().measurement(displayX: -0.1, displayY: 0.5, zoom: 1, pointsPerImagePixel: 1))
        XCTAssertNil(camera().measurement(displayX: 0.5, displayY: 0.5, zoom: 0, pointsPerImagePixel: 1))
        let steep = camera(up: SIMD3(0, 0, 1), back: SIMD3(0, 1, 0))
        XCTAssertNil(steep.measurement(displayX: 0.5, displayY: 0.5, zoom: 1, pointsPerImagePixel: 1))
        let combined = try XCTUnwrap(BearingSighting.angularSigma(pointSigma: 0.144, distance: 100, aimSigma: zoomed.aimSigmaRad))
        XCTAssertEqual(combined, hypot(zoomed.aimSigmaRad, atan(0.144 / 100)), accuracy: 1e-12)
        XCTAssertNil(BearingSighting.angularSigma(pointSigma: 0.144, distance: 100, aimSigma: .nan))
    }
}
