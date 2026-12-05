import Foundation
import HotspotCore
import XCTest

final class SurveyMapContentTests: XCTestCase {
    private let origin = UTM33(easting: 500000, northing: 5500000)
    private let outer = [EN(e: 0, n: 0), EN(e: 20, n: 0), EN(e: 20, n: 20), EN(e: 0, n: 20), EN(e: 0, n: 0)]
    private let hole = [EN(e: 5, n: 5), EN(e: 5, n: 10), EN(e: 10, n: 10), EN(e: 10, n: 5), EN(e: 5, n: 5)]

    func testIsolineKeepsInteriorRingsAndTheirCoordinates() throws {
        let layer = DoseLayer(id: "dose", levelMicroSvPerHour: 10, polygons: [[outer, hole]], properties: [:])
        let content = SurveyMapContent(site: SitePackage(origin: origin), layers: [layer])
        let isoline = try XCTUnwrap(content.isolines.first)
        XCTAssertEqual(isoline.level, 10)
        XCTAssertEqual(isoline.rings.map(\.count), [5, 5])
        let frame = SiteFrame(origin: origin)
        for (source, projected) in zip([outer, hole], isoline.rings) {
            for (expected, actual) in zip(source, projected) {
                let local = frame.local(lat: actual.latitude, lon: actual.longitude)
                XCTAssertEqual(local.e, expected.e, accuracy: 0.001)
                XCTAssertEqual(local.n, expected.n, accuracy: 0.001)
            }
        }
        XCTAssertEqual(content.outline.count, 4)
    }

    func testRelocatedPointsAndLayersUseTheSameMapFrame() throws {
        let point = ControlPoint(id: "A", utm: origin, sigma: 0.3, kind: .ground)
        let relocation = SitePackage.Relocation(dE: 100, dN: 200, rotationDeg: 30, pivot: origin)
        let site = SitePackage(origin: origin, controlPoints: [point], relocation: relocation)
        let layer = DoseLayer(id: "dose", levelMicroSvPerHour: 1, polygons: [[outer, hole]], properties: [:])
        let content = SurveyMapContent(site: site, layers: [site.placed(layer)])
        let mapPoint = try XCTUnwrap(content.points.first)
        let corner = try XCTUnwrap(content.isolines.first?.rings.first?.first)
        XCTAssertEqual(mapPoint.position.latitude, corner.latitude, accuracy: 1e-9)
        XCTAssertEqual(mapPoint.position.longitude, corner.longitude, accuracy: 1e-9)
        let expected = Projection.latLon(relocation.apply(origin))
        XCTAssertEqual(corner.latitude, expected.lat, accuracy: 1e-9)
        XCTAssertEqual(corner.longitude, expected.lon, accuracy: 1e-9)
    }

    func testRasterContributesOnlyToOutlineAndMissingSiteIsEmpty() {
        let raster = GroundRaster(png: Data(), corners: Array(outer.dropLast()))
        let layer = DoseLayer(id: "raster", levelMicroSvPerHour: nil, polygons: [[outer]], properties: [:], raster: raster)
        let content = SurveyMapContent(site: SitePackage(origin: origin), layers: [layer])
        XCTAssertTrue(content.isolines.isEmpty)
        XCTAssertEqual(content.outline.count, 4)
        XCTAssertEqual(SurveyMapContent(site: nil, layers: [layer]), SurveyMapContent())
    }
}
