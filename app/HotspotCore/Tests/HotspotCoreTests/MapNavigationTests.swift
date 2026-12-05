import Foundation
import XCTest
import HotspotCore

final class MapNavigationTests: XCTestCase {
    func testDistanceAndAzimuthForCardinalDirections() {
        let lat = 50.0, lon = 14.5
        let north = 0.0002
        let east = 0.0003
        XCTAssertEqual(MapNavigation.distance(fromLat: lat, fromLon: lon, toLat: lat + north, toLon: lon), 22.24, accuracy: 0.05)
        XCTAssertEqual(MapNavigation.azimuth(fromLat: lat, fromLon: lon, toLat: lat + north, toLon: lon), 0, accuracy: 1e-6)
        XCTAssertEqual(MapNavigation.azimuth(fromLat: lat, fromLon: lon, toLat: lat, toLon: lon + east), 90, accuracy: 0.01)
        XCTAssertEqual(MapNavigation.azimuth(fromLat: lat, fromLon: lon, toLat: lat - north, toLon: lon), 180, accuracy: 1e-6)
        XCTAssertEqual(MapNavigation.azimuth(fromLat: lat, fromLon: lon, toLat: lat, toLon: lon - east), 270, accuracy: 0.01)
        XCTAssertEqual(MapNavigation.distance(fromLat: lat, fromLon: lon, toLat: lat, toLon: lon), 0)
        XCTAssertTrue(MapNavigation.azimuth(fromLat: lat, fromLon: lon, toLat: lat, toLon: lon).isNaN)
        XCTAssertTrue(MapNavigation.distance(fromLat: .nan, fromLon: lon, toLat: lat, toLon: lon).isNaN)
        XCTAssertTrue(MapNavigation.azimuth(fromLat: 95, fromLon: lon, toLat: lat, toLon: lon).isNaN)
    }

    func testDistanceAndAzimuthAgreeWithProjectedGrid() {
        // On the site scale the spherical result stays within 0.5 % of the EPSG:3045 distance and within 0.2° of the
        // grid bearing corrected by the meridian convergence (the sphere ignores the ellipsoid's flattening).
        let from = (lat: 50.1, lon: 14.4), to = (lat: 50.1003, lon: 14.4005)
        let a = Projection.utm33(lat: from.lat, lon: from.lon), b = Projection.utm33(lat: to.lat, lon: to.lon)
        let grid = hypot(b.easting - a.easting, b.northing - a.northing)
        let distance = MapNavigation.distance(fromLat: from.lat, fromLon: from.lon, toLat: to.lat, toLon: to.lon)
        XCTAssertEqual(distance, grid / 0.9996, accuracy: grid * 0.005)
        let gridBearing = atan2(b.easting - a.easting, b.northing - a.northing) * 180 / .pi
        let azimuth = MapNavigation.azimuth(fromLat: from.lat, fromLon: from.lon, toLat: to.lat, toLon: to.lon)
        XCTAssertEqual(azimuth, gridBearing + Projection.gridConvergenceDeg(lat: from.lat, lon: from.lon), accuracy: 0.2)
    }

    func testRelativeBearingWrapsToSignedHalfCircle() {
        XCTAssertEqual(MapNavigation.relativeBearing(azimuth: 40, heading: 0), 40)
        XCTAssertEqual(MapNavigation.relativeBearing(azimuth: 10, heading: 350), 20)
        XCTAssertEqual(MapNavigation.relativeBearing(azimuth: 350, heading: 10), -20)
        XCTAssertEqual(MapNavigation.relativeBearing(azimuth: 180, heading: 0), 180)
        XCTAssertEqual(MapNavigation.relativeBearing(azimuth: 0, heading: 180), 180)
        XCTAssertEqual(MapNavigation.relativeBearing(azimuth: 90, heading: 720 + 90), 0)
        XCTAssertTrue(MapNavigation.relativeBearing(azimuth: .nan, heading: 0).isNaN)
    }

    func testGuidanceText() {
        XCTAssertEqual(MapNavigation.guidance(distance: 22.3, azimuth: 40, heading: 0), "22 m, 40° right")
        XCTAssertEqual(MapNavigation.guidance(distance: 22.3, azimuth: 300, heading: 0), "22 m, 60° left")
        XCTAssertEqual(MapNavigation.guidance(distance: 8.46, azimuth: 92, heading: 90), "8.5 m, straight ahead")
        XCTAssertEqual(MapNavigation.guidance(distance: 140, azimuth: 1, heading: 180), "140 m, behind you")
        XCTAssertEqual(MapNavigation.guidance(distance: 1250, azimuth: 45, heading: nil), "1.25 km, azimuth 45°")
        XCTAssertEqual(MapNavigation.guidance(distance: 5, azimuth: 45, heading: -1), "5.0 m, azimuth 45°")
        XCTAssertEqual(MapNavigation.guidance(distance: 0, azimuth: .nan, heading: 0), "0.0 m")
        XCTAssertEqual(MapNavigation.distanceText(.nan), "n/a")
    }

    func testPointQualityThresholds() {
        XCTAssertEqual(MapNavigation.PointQuality(sigma: 0.03), .precise)
        XCTAssertEqual(MapNavigation.PointQuality(sigma: 0.15), .precise)
        XCTAssertEqual(MapNavigation.PointQuality(sigma: 0.151), .usable)
        XCTAssertEqual(MapNavigation.PointQuality(sigma: 0.3), .usable)
        XCTAssertEqual(MapNavigation.PointQuality(sigma: 0.31), .coarse)
        XCTAssertEqual(MapNavigation.PointQuality(sigma: 1), .coarse)
        XCTAssertEqual(MapNavigation.PointQuality(sigma: 0), .coarse)
        XCTAssertEqual(MapNavigation.PointQuality(sigma: .nan), .coarse)
    }

    func testConvexHullOutlinesScatteredVertices() {
        let points = [EN(e: 0, n: 0), EN(e: 10, n: 0), EN(e: 10, n: 8), EN(e: 0, n: 8), EN(e: 5, n: 4), EN(e: 2, n: 1), EN(e: 10, n: 4)]
        let hull = MapNavigation.convexHull(points)
        XCTAssertEqual(Set(hull.map { "\($0.e),\($0.n)" }), ["0.0,0.0", "10.0,0.0", "10.0,8.0", "0.0,8.0"])
        var area = 0.0
        for index in hull.indices {
            let a = hull[index], b = hull[(index + 1) % hull.count]
            area += a.e * b.n - b.e * a.n
        }
        XCTAssertEqual(area / 2, 80, accuracy: 1e-9)
        XCTAssertTrue(MapNavigation.convexHull([EN(e: 0, n: 0), EN(e: 1, n: 1)]).isEmpty)
        XCTAssertTrue(MapNavigation.convexHull([EN(e: 0, n: 0), EN(e: 1, n: 1), EN(e: 2, n: 2)]).isEmpty)
        XCTAssertTrue(MapNavigation.convexHull([EN(e: .nan, n: 0), EN(e: 1, n: 1), EN(e: 2, n: 0)]).isEmpty)
    }
}
