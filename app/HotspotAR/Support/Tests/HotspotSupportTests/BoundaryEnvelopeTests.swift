import HotspotCore
import HotspotSupport
import XCTest

final class BoundaryEnvelopeTests: XCTestCase {
    func testEnvelopeIsConstantSizeAndContainsEveryBoundaryVertex() {
        let points = (0..<10000).map { index in EN(e: Double(index % 100), n: Double(index / 100)) }
        let corners = BoundaryEnvelope.corners(points)
        XCTAssertEqual(corners.count, 4)
        XCTAssertEqual(corners.map(\.e).min(), 0)
        XCTAssertEqual(corners.map(\.e).max(), 99)
        XCTAssertEqual(corners.map(\.n).min(), 0)
        XCTAssertEqual(corners.map(\.n).max(), 99)
        XCTAssertTrue(BoundaryEnvelope.corners([]).isEmpty)
    }

    func testSinglePointCollapsesToThatPoint() {
        let corners = BoundaryEnvelope.corners([EN(e: 3, n: -4)])
        XCTAssertEqual(corners.count, 4)
        XCTAssertTrue(corners.allSatisfy { $0.e == 3 && $0.n == -4 })
    }

    private func calibratedFilter(user: ARPlanar) -> GeoAlignFilter {
        var filter = GeoAlignFilter()
        filter.predict(userAR: user, timestamp: 0)
        filter.updateControlPoint(pointAR: ARPlanar(x: -5, y: 0), userAR: user, map: EN(e: -5, n: 0), sigma: 1)
        filter.updateControlPoint(pointAR: ARPlanar(x: 5, y: 0), userAR: user, map: EN(e: 5, n: 0), sigma: 1)
        return filter
    }

    func testEnvelopeMarginIsConservativeForInteriorPointsAndRenderLag() {
        let filter = calibratedFilter(user: ARPlanar(x: 0, y: 30))
        XCTAssertTrue(filter.isInitialized)
        let points = [EN(e: -10, n: 0), EN(e: 0, n: -20), EN(e: 10, n: 0), EN(e: 0, n: 20), EN(e: 0, n: 0)]
        let shown = Alignment(theta: 0.2, t: EN(e: 2, n: -1))
        let exact = OverlayGeometry.uncertaintyRadius(boundaries: points, filter: filter, shown: shown)
        let envelope = OverlayGeometry.uncertaintyRadius(boundaries: BoundaryEnvelope.corners(points), filter: filter, shown: shown)
        XCTAssertTrue(exact.isFinite)
        XCTAssertGreaterThanOrEqual(envelope, exact)
    }

    /// The margin is a convex function of the map position (covariance spectral norm plus render-lag norm), so its
    /// maximum over the bounding box is reached at a corner. Random layers and render lags must never beat the corners.
    func testEnvelopeNeverUnderestimatesRandomLayers() {
        var generator = SystemRandomNumberGenerator()
        for _ in 0..<200 {
            let user = ARPlanar(x: Double.random(in: -40...40, using: &generator), y: Double.random(in: -40...40, using: &generator))
            let filter = calibratedFilter(user: user)
            let center = EN(e: Double.random(in: -300...300, using: &generator), n: Double.random(in: -300...300, using: &generator))
            let points = (0..<50).map { _ in
                EN(e: center.e + Double.random(in: -80...80, using: &generator), n: center.n + Double.random(in: -80...80, using: &generator))
            }
            let shown = Alignment(theta: Double.random(in: -0.3...0.3, using: &generator),
                                  t: EN(e: Double.random(in: -5...5, using: &generator), n: Double.random(in: -5...5, using: &generator)))
            let exact = OverlayGeometry.uncertaintyRadius(boundaries: points, filter: filter, shown: shown)
            let envelope = OverlayGeometry.uncertaintyRadius(boundaries: BoundaryEnvelope.corners(points), filter: filter, shown: shown)
            XCTAssertGreaterThanOrEqual(envelope + 1e-9, exact)
        }
    }

    func testNoLayersFallsBackToPositionSigmaLikeBefore() {
        let filter = calibratedFilter(user: ARPlanar(x: 0, y: 10))
        let margin = OverlayGeometry.uncertaintyRadius(boundaries: BoundaryEnvelope.corners([]), filter: filter, shown: filter.alignment)
        XCTAssertEqual(margin, 2 * filter.sigmaPos, accuracy: 1e-12)
    }
}
