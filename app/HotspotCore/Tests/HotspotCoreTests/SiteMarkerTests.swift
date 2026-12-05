import Foundation
import XCTest
import HotspotCore

/// The TEST marker of the synthetic NTK package (scripts/make_ntk_package.py): shown only, never a control point.
final class SiteMarkerTests: XCTestCase {
    private let origin = UTM33(easting: 456379.61, northing: 5550317.57)

    private var packageJSON: String {
        """
        {"schemaVersion":1,"origin":{"easting":456379.61,"northing":5550317.57},
         "controlPoints":[
          {"id":"A","utm":{"easting":456400,"northing":5550317.57},"sigma":0.05,"kind":"ground"},
          {"id":"B","utm":{"easting":456379.61,"northing":5550350},"sigma":0.05,"kind":"ground"}],
         "markers":[{"id":"TEST","name":"TEST","utm":{"easting":456379.61,"northing":5550317.57},
          "note":"Synthetic grid centre (team test point). Not a control point: do not capture it."}],
         "relocation":null,"synthetic":true}
        """
    }

    func testMarkerFromThePythonPackageDecodesApartFromControlPoints() throws {
        let site = try SitePackage.load(Data(packageJSON.utf8))
        XCTAssertEqual(site.shownMarkers.map(\.id), ["TEST"])
        XCTAssertEqual(site.shownMarkers.first?.name, "TEST")
        XCTAssertEqual(site.shownMarkers.first?.utm, origin)
        XCTAssertEqual(site.controlPoints.map(\.id), ["A", "B"])
    }

    func testOlderPackagesWithoutMarkersStillLoad() throws {
        let json = """
        {"schemaVersion":1,"origin":{"easting":458178.028,"northing":5549533.632},"controlPoints":[],"relocation":null}
        """
        let site = try SitePackage.load(Data(json.utf8))
        XCTAssertNil(site.markers)
        XCTAssertTrue(site.shownMarkers.isEmpty)
    }

    func testInvalidMarkersAreRejected() {
        let point = #"{"id":"T","name":"TEST","utm":{"easting":1,"northing":2}}"#
        let cases = [
            #"[{"id":"","name":"TEST","utm":{"easting":1,"northing":2}}]"#,
            #"[{"id":"T","name":"","utm":{"easting":1,"northing":2}}]"#,
            #"[{"id":"T","name":"TEST","utm":{"easting":1}}]"#,
            "[\(point),\(point)]",
        ]
        for markers in cases {
            let json = """
            {"schemaVersion":1,"origin":{"easting":0,"northing":0},"controlPoints":[],"relocation":null,"markers":\(markers)}
            """
            XCTAssertThrowsError(try SitePackage.load(Data(json.utf8)), markers)
        }
    }

    func testMarkerNeverEntersCalibrationOrTheCaptureList() throws {
        let site = try SitePackage.load(Data(packageJSON.utf8))
        let selection = CalibrationSelection(site: site, position: origin, accuracy: 1, age: 0, retainedIDs: [])
        XCTAssertEqual(Set(selection.visible.map(\.id)), ["A", "B"])
        XCTAssertNotEqual(selection.recommendedID, "TEST")
    }

    func testEditingAndRelocationKeepTheMarker() throws {
        let site = try SitePackage.load(Data(packageJSON.utf8))
        let added = try site.adding(ControlPoint(id: "C", utm: UTM33(easting: 456350, northing: 5550300),
                                                 sigma: 0.1, kind: .ground))
        XCTAssertEqual(added.shownMarkers, site.shownMarkers)
        XCTAssertEqual(try added.removing(pointID: "C").shownMarkers, site.shownMarkers)
        let moved = try site.placed(anchor: "A", toward: "B", at: UTM33(easting: 500000, northing: 5500000), bearingDeg: 0)
        XCTAssertEqual(moved.shownMarkers, site.shownMarkers)
        // The marker moves with the site like every control point.
        let shown = moved.shownPosition(of: try XCTUnwrap(moved.shownMarkers.first))
        let expected = moved.relocation?.apply(origin)
        XCTAssertEqual(shown, expected)
        let roundTrip = try SitePackage.load(JSONEncoder().encode(moved))
        XCTAssertEqual(roundTrip.shownMarkers, site.shownMarkers)
    }

    func testMapShowsTheMarkerSeparatelyFromSelectablePoints() throws {
        let site = try SitePackage.load(Data(packageJSON.utf8))
        let content = SurveyMapContent(site: site, layers: [])
        XCTAssertEqual(content.points.map(\.id), ["A", "B"])
        XCTAssertEqual(content.markers.map(\.id), ["TEST"])
        XCTAssertEqual(content.markers.first?.name, "TEST")
        let expected = Projection.latLon(origin)
        let position = try XCTUnwrap(content.markers.first?.position)
        XCTAssertEqual(position.latitude, expected.lat, accuracy: 1e-9)
        XCTAssertEqual(position.longitude, expected.lon, accuracy: 1e-9)
    }
}
