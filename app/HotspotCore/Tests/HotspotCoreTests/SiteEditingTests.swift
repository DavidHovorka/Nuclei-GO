import Foundation
import XCTest
import HotspotCore

final class SiteEditingTests: XCTestCase {
    private let origin = UTM33(easting: 458178, northing: 5549533)
    private var site: SitePackage {
        SitePackage(origin: origin, controlPoints: [
            ControlPoint(id: "A", utm: UTM33(easting: 458178, northing: 5549508), sigma: 0.03, kind: .ground, note: "Survey nail"),
            ControlPoint(id: "TOWER", utm: UTM33(easting: 458400, northing: 5549900), sigma: 1, kind: .distantTarget)
        ], relocation: SitePackage.Relocation(dE: 12.5, dN: -40, rotationDeg: 27, pivot: UTM33(easting: 458178, northing: 5549508)),
        synthetic: true)
    }

    func testAddingAndRemovingReturnNewPackagesAndKeepTheOriginal() throws {
        let original = site
        let point = ControlPoint(id: "ORTHO-1", utm: UTM33(easting: 458190, northing: 5549520), sigma: 0.3, kind: .ground)
        let added = try original.adding(point)
        XCTAssertEqual(added.controlPoints.map(\.id), ["A", "TOWER", "ORTHO-1"])
        XCTAssertEqual(original.controlPoints.count, 2)
        XCTAssertTrue(added.hasSamePlacement(as: original))
        XCTAssertEqual(added.synthetic, true)
        let removed = try added.removing(pointID: "A")
        XCTAssertEqual(removed.controlPoints.map(\.id), ["TOWER", "ORTHO-1"])
        XCTAssertEqual(added.controlPoints.count, 3)
        XCTAssertThrowsError(try removed.removing(pointID: "A"))
        XCTAssertThrowsError(try added.adding(point))
        for invalid in [
            ControlPoint(id: "", utm: point.utm, sigma: 0.3, kind: .ground),
            ControlPoint(id: "X", utm: UTM33(easting: .nan, northing: 0), sigma: 0.3, kind: .ground),
            ControlPoint(id: "X", utm: point.utm, sigma: 0, kind: .ground),
            ControlPoint(id: "X", utm: point.utm, sigma: .infinity, kind: .ground)
        ] { XCTAssertThrowsError(try original.adding(invalid)) }
    }

    func testUnusedPointIDSkipsTakenIdentifiers() throws {
        var package = site
        XCTAssertEqual(package.unusedPointID(), "ORTHO-1")
        let utm = UTM33(easting: 458190, northing: 5549520)
        package = try package.adding(ControlPoint(id: "ORTHO-1", utm: utm, sigma: 0.3, kind: .ground))
        package = try package.adding(ControlPoint(id: "ORTHO-3", utm: utm, sigma: 0.3, kind: .ground))
        XCTAssertEqual(package.unusedPointID(), "ORTHO-2")
        package = try package.adding(ControlPoint(id: package.unusedPointID(), utm: utm, sigma: 0.3, kind: .ground))
        XCTAssertEqual(package.unusedPointID(), "ORTHO-4")
        XCTAssertEqual(Set(package.controlPoints.map(\.id)).count, package.controlPoints.count)
        XCTAssertEqual(package.unusedPointID(prefix: "P"), "P1")
    }

    func testPickedPointWithoutRelocationStoresProjectedCoordinates() throws {
        let plain = SitePackage(origin: Projection.utm33(lat: 50, lon: 15))
        let point = try plain.pickedPoint(lat: 50.0001, lon: 15.0002)
        let expected = Projection.utm33(lat: 50.0001, lon: 15.0002)
        XCTAssertEqual(point.utm.easting, expected.easting, accuracy: 1e-9)
        XCTAssertEqual(point.utm.northing, expected.northing, accuracy: 1e-9)
        XCTAssertEqual(point.kind, .ground)
        XCTAssertEqual(point.sigma, 0.3)
        XCTAssertEqual(point.note, "picked on orthophoto")
        XCTAssertEqual(point.id, "ORTHO-1")
        // EPSG:3045 reference: the central meridian maps to easting 500 000 m and 50° N to 0.9996 times the
        // GRS80 meridian arc of 5 540 847.04 m.
        let reference = Projection.utm33(lat: 50, lon: 15)
        XCTAssertEqual(reference.easting, 500000, accuracy: 1e-6)
        XCTAssertEqual(reference.northing, 5538630.70, accuracy: 0.01)
    }

    func testPickedPointRoundTripsThroughRelocationAndProjection() throws {
        let package = site
        let shownAnchor = Projection.latLon(package.shownPosition(of: package.controlPoints[0]))
        for (dLat, dLon) in [(0.0, 0.0), (0.0003, -0.0002), (-0.0007, 0.0011)] {
            let lat = shownAnchor.lat + dLat, lon = shownAnchor.lon + dLon
            let point = try package.pickedPoint(lat: lat, lon: lon)
            let shown = Projection.latLon(package.shownPosition(of: point))
            XCTAssertEqual(shown.lat, lat, accuracy: 1e-9)
            XCTAssertEqual(shown.lon, lon, accuracy: 1e-9)
            let relocation = try XCTUnwrap(package.relocation)
            let back = relocation.unapply(relocation.apply(point.utm))
            XCTAssertEqual(back.easting, point.utm.easting, accuracy: 1e-6)
            XCTAssertEqual(back.northing, point.utm.northing, accuracy: 1e-6)
        }
        XCTAssertThrowsError(try package.pickedPoint(lat: .nan, lon: 15))
        XCTAssertThrowsError(try package.pickedPoint(lat: 91, lon: 15))
        XCTAssertThrowsError(try package.pickedPoint(lat: shownAnchor.lat + 1, lon: shownAnchor.lon))
    }

    func testEncodedSitePackageRoundTripsThroughLoad() throws {
        let edited = try site.adding(site.pickedPoint(lat: 50.1, lon: 14.45))
        let data = try edited.encodedJSON()
        let decoded = try SitePackage.load(data)
        XCTAssertEqual(decoded.schemaVersion, 1)
        XCTAssertEqual(decoded.origin, edited.origin)
        XCTAssertEqual(decoded.synthetic, true)
        XCTAssertTrue(decoded.hasSamePlacement(as: edited))
        XCTAssertEqual(decoded.controlPoints.count, edited.controlPoints.count)
        for (left, right) in zip(decoded.controlPoints, edited.controlPoints) {
            XCTAssertEqual(left.id, right.id)
            XCTAssertEqual(left.utm, right.utm)
            XCTAssertEqual(left.sigma, right.sigma)
            XCTAssertEqual(left.kind, right.kind)
            XCTAssertEqual(left.note, right.note)
        }
        XCTAssertEqual(try decoded.encodedJSON(), data)

        let bundled = """
        {"schemaVersion":1,"origin":{"easting":500000,"northing":5540000},"controlPoints":[{"id":"DEMO-A","utm":{"easting":500000,"northing":5540000},"sigma":0.2,"kind":"ground"}],"relocation":null}
        """
        let plain = try SitePackage.load(Data(bundled.utf8))
        let reloaded = try SitePackage.load(plain.encodedJSON())
        XCTAssertNil(reloaded.relocation)
        XCTAssertNil(reloaded.synthetic)
        XCTAssertNil(reloaded.controlPoints[0].note)
        XCTAssertTrue(reloaded.hasSamePlacement(as: plain))
    }

    func testPlacementComparison() throws {
        let package = site
        XCTAssertTrue(package.hasSamePlacement(as: package))
        XCTAssertFalse(package.hasSamePlacement(as: SitePackage(origin: origin, controlPoints: package.controlPoints)))
        let moved = try package.placed(anchor: "A", toward: "TOWER", at: origin, bearingDeg: 10)
        XCTAssertFalse(package.hasSamePlacement(as: moved))
    }
}
