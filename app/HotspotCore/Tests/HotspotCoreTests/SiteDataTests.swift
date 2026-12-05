import Foundation
import XCTest
import HotspotCore

final class SiteDataTests: XCTestCase {
    func testSyntheticSiteMetadataSurvivesRecordingRoundTrip() throws {
        let package = SitePackage(origin: UTM33(easting: 500000, northing: 5500000), synthetic: true)
        let decoded = try SitePackage.load(JSONEncoder().encode(package))
        XCTAssertEqual(decoded.synthetic, true)
        XCTAssertTrue(decoded.controlPoints.isEmpty)
        let legacy = SitePackage(origin: package.origin)
        XCTAssertNil(try SitePackage.load(JSONEncoder().encode(legacy)).synthetic)
    }

    /// `results/site.json` written by the Python step `controlpoints` (hotspots/controlpoints.py) must decode here.
    func testControlPointSiteFromPythonPipelineLoads() throws {
        let url = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
            .appendingPathComponent("../../../../results/site.json").standardizedFileURL
        guard FileManager.default.fileExists(atPath: url.path) else {
            throw XCTSkip("results/site.json has not been generated")
        }
        let site = try SitePackage.load(Data(contentsOf: url))
        XCTAssertEqual(site.schemaVersion, 1)
        XCTAssertNil(site.relocation)
        XCTAssertGreaterThanOrEqual(site.controlPoints.filter { $0.kind == .ground }.count, 2)
        for point in site.controlPoints {
            XCTAssertFalse(point.note?.isEmpty ?? true)
            let distance = hypot(point.utm.easting - site.origin.easting, point.utm.northing - site.origin.northing)
            XCTAssertLessThan(distance, point.kind == .ground ? 500 : 6000, point.id)
        }
    }

    /// The committed `results/` folder imports as in the app: site, layers and control point metadata from the
    /// top-level manifest keys written by the Python pipeline, with every linked crop present.
    func testCommittedResultsFolderLoadsControlPointMetadata() throws {
        let folder = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
            .appendingPathComponent("../../../../results").standardizedFileURL
        let manifest = folder.appendingPathComponent("manifest.json")
        guard FileManager.default.fileExists(atPath: folder.appendingPathComponent("site.json").path) else {
            throw XCTSkip("results/site.json has not been generated")
        }
        let root = try XCTUnwrap(JSONSerialization.jsonObject(with: Data(contentsOf: manifest)) as? [String: Any])
        XCTAssertEqual(root["site"] as? String, "site.json")
        let package = try AnalysisResultsFolder.load(folder)
        XCTAssertFalse(package.layers.isEmpty)
        for point in package.site.controlPoints {
            let detail = try XCTUnwrap(package.controlPointDetails[point.id], point.id)
            XCTAssertEqual(detail.descriptionURL?.scheme, "https", point.id)
        }
    }

    func testControlPointSiteWithoutPointsLoads() throws {
        let json = """
        {"schemaVersion":1,"origin":{"easting":458178.028,"northing":5549533.632},"controlPoints":[],"relocation":null}
        """
        XCTAssertTrue(try SitePackage.load(Data(json.utf8)).controlPoints.isEmpty)
    }

    private let frame = SiteFrame(origin: Projection.utm33(lat: 49, lon: 15))
    private let multiPolygon = """
    {"type":"FeatureCollection","features":[{"type":"Feature","id":"synthetic","properties":{"level_uSv_h":1.0,"name":"Test area","flag":true},"geometry":{"type":"MultiPolygon","coordinates":[[[[15,49],[15.001,49],[15.001,49.001],[15,49.001],[15,49]],[[15.0002,49.0002],[15.0003,49.0002],[15.0003,49.0003],[15.0002,49.0002]]],[[[15.002,49],[15.003,49],[15.003,49.001],[15.002,49]]]]}}]}
    """

    func testMultiPolygonPreservesRingsAndProperties() throws {
        let layers = try GeoJSONLoader.loadIsolines(Data(multiPolygon.utf8), frame: frame)
        XCTAssertEqual(layers.count, 1)
        XCTAssertEqual(layers[0].id, "synthetic")
        XCTAssertEqual(layers[0].levelMicroSvPerHour, 1)
        XCTAssertEqual(layers[0].polygons.count, 2)
        XCTAssertEqual(layers[0].polygons[0].count, 2)
        XCTAssertEqual(layers[0].polygons[0][0][0].e, 0, accuracy: 1e-8)
        XCTAssertEqual(layers[0].polygons[0][0][0].n, 0, accuracy: 1e-8)
        XCTAssertGreaterThan(layers[0].polygons[0][0][1].e, 70)
        XCTAssertEqual(layers[0].properties["name"], "Test area")
        XCTAssertEqual(layers[0].properties["flag"], "true")
    }

    func testPolygonAndOptionalLevel() throws {
        let json = """
        {"type":"FeatureCollection","features":[{"type":"Feature","properties":{},"geometry":{"type":"Polygon","coordinates":[[[15,49],[15.001,49],[15.001,49.001],[15,49]]]}}]}
        """
        let layers = try GeoJSONLoader.loadIsolines(Data(json.utf8), frame: frame)
        XCTAssertEqual(layers[0].polygons.count, 1)
        XCTAssertNil(layers[0].levelMicroSvPerHour)
        XCTAssertEqual(layers[0].id, "feature-0")
        XCTAssertEqual(try GeoJSONLoader.loadIsolines(Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8), frame: frame).count, 0)
    }

    func testMalformedGeoJSONIsRejected() {
        for json in [
            "{}",
            multiPolygon.replacingOccurrences(of: "MultiPolygon", with: "LineString"),
            multiPolygon.replacingOccurrences(of: "[15,49]", with: "[true,49]"),
            multiPolygon.replacingOccurrences(of: "[15,49]", with: "[15,149]"),
            multiPolygon.replacingOccurrences(of: "\"level_uSv_h\":1.0", with: "\"level_uSv_h\":true"),
            multiPolygon.replacingOccurrences(of: "\"level_uSv_h\":1.0", with: "\"level_uSv_h\":-1")
        ] { XCTAssertThrowsError(try GeoJSONLoader.loadIsolines(Data(json.utf8), frame: frame)) }
        let openRing = """
        {"type":"FeatureCollection","features":[{"type":"Feature","properties":{},"geometry":{"type":"Polygon","coordinates":[[[15,49],[15.001,49],[15.001,49.001],[15,49.002]]]}}]}
        """
        XCTAssertThrowsError(try GeoJSONLoader.loadIsolines(Data(openRing.utf8), frame: frame))
    }

    func testSitePackageLoadsZeroPointsAndRelocationWithoutScale() throws {
        let json = """
        {"schemaVersion":1,"origin":{"easting":500000,"northing":5500000},"controlPoints":[],"relocation":{"dE":20,"dN":-10,"rotationDeg":90,"pivot":{"easting":500000,"northing":5500000}}}
        """
        let package = try SitePackage.load(Data(json.utf8))
        XCTAssertEqual(package.schemaVersion, 1)
        XCTAssertTrue(package.controlPoints.isEmpty)
        let relocation = try XCTUnwrap(package.relocation)
        let point = relocation.apply(UTM33(easting: 500003, northing: 5500004))
        XCTAssertEqual(point.easting, 500016, accuracy: 1e-8)
        XCTAssertEqual(point.northing, 5499993, accuracy: 1e-8)
        let pivot = relocation.apply(package.origin)
        XCTAssertEqual(hypot(point.easting - pivot.easting, point.northing - pivot.northing), 5, accuracy: 1e-8)
        XCTAssertThrowsError(try SitePackage.load(Data(json.replacingOccurrences(of: "\"schemaVersion\":1", with: "\"schemaVersion\":2").utf8)))
        XCTAssertThrowsError(try SitePackage.load(Data(json.replacingOccurrences(of: "500000", with: "1e999").utf8)))
    }

    func testSitePackageControlValidationAndRoundTrip() throws {
        let point = ControlPoint(id: "synthetic-control", utm: frame.origin, sigma: 0.2, kind: .ground, note: "Synthetic point")
        let package = SitePackage(origin: frame.origin, controlPoints: [point])
        let encoder = JSONEncoder()
        let decoded = try SitePackage.load(encoder.encode(package))
        XCTAssertEqual(decoded.controlPoints[0].id, point.id)
        XCTAssertEqual(decoded.controlPoints[0].kind, .ground)
        XCTAssertThrowsError(try SitePackage.load(encoder.encode(SitePackage(origin: frame.origin, controlPoints: [point, point]))))
        let invalid = ControlPoint(id: "invalid", utm: frame.origin, sigma: -1, kind: .distantTarget)
        XCTAssertThrowsError(try SitePackage.load(encoder.encode(SitePackage(origin: frame.origin, controlPoints: [invalid]))))
    }

    func testSensorLogAllEventsRoundTripAndNoImages() throws {
        let events: [SensorEvent] = [
            .arPose(t: 1, x: 2, y: 1.5, z: -4, yaw: 0.3, tracking: "normal"),
            .gps(t: 2, lat: 49, lon: 15, hAcc: 4),
            .heading(t: 3, trueDeg: 90, accDeg: 5),
            .controlTap(t: 4, pointId: "synthetic", x: 3, y: 0, z: -5)
        ]
        var data = Data()
        for event in events {
            let line = try SensorLog.encodeLine(event)
            XCTAssertEqual(line.last, 10)
            XCTAssertFalse(String(decoding: line, as: UTF8.self).contains("image"))
            data.append(line)
        }
        data.append(Data("\r\n \n".utf8))
        let decoded = try SensorLog.decode(data)
        XCTAssertEqual(decoded.count, events.count)
        for (original, replay) in zip(events, decoded) {
            XCTAssertEqual(try SensorLog.encodeLine(original), try SensorLog.encodeLine(replay))
        }
        XCTAssertEqual(try SensorLog.decode(Data()).count, 0)
        XCTAssertThrowsError(try SensorLog.decode(Data("{bad json}\n".utf8)))
        XCTAssertThrowsError(try SensorLog.encodeLine(.heading(t: .nan, trueDeg: 0, accDeg: 1)))
    }
    func testPlacingSitePutsAnchorOnPositionAndAimsTowardPoint() throws {
        let site = SitePackage(origin: UTM33(easting: 458178, northing: 5549533), controlPoints: [
            ControlPoint(id: "A", utm: UTM33(easting: 458178, northing: 5549508), sigma: 0.03, kind: .ground),
            ControlPoint(id: "B", utm: UTM33(easting: 458188, northing: 5549508), sigma: 0.03, kind: .ground),
            ControlPoint(id: "C", utm: UTM33(easting: 458183, northing: 5549516.66), sigma: 0.03, kind: .ground)
        ], relocation: SitePackage.Relocation(dE: 5, dN: 5, rotationDeg: 30, pivot: UTM33(easting: 0, northing: 0)))
        let target = UTM33(easting: 456000.5, northing: 5550100.25)
        for bearing in [0.0, 37.5, 90, 181, 300] {
            let placed = try site.placed(anchor: "A", toward: "B", at: target, bearingDeg: bearing)
            let relocation = try XCTUnwrap(placed.relocation)
            let a = relocation.apply(site.controlPoints[0].utm), b = relocation.apply(site.controlPoints[1].utm)
            let c = relocation.apply(site.controlPoints[2].utm)
            XCTAssertEqual(a.easting, target.easting, accuracy: 1e-6)
            XCTAssertEqual(a.northing, target.northing, accuracy: 1e-6)
            var placedBearing = atan2(b.easting - a.easting, b.northing - a.northing) * 180 / .pi
            if placedBearing < 0 { placedBearing += 360 }
            XCTAssertEqual(placedBearing, bearing.truncatingRemainder(dividingBy: 360), accuracy: 1e-6)
            XCTAssertEqual(hypot(c.easting - a.easting, c.northing - a.northing), hypot(5, 8.66), accuracy: 1e-6)
            // Rigid move: C stays on the same side of AB (left when looking from A to B).
            let cross = (b.easting - a.easting) * (c.northing - a.northing) - (b.northing - a.northing) * (c.easting - a.easting)
            XCTAssertGreaterThan(cross, 0)
        }
        XCTAssertThrowsError(try site.placed(anchor: "A", toward: "missing", at: target, bearingDeg: 0))
        XCTAssertThrowsError(try site.placed(anchor: "A", toward: "A", at: target, bearingDeg: 0))
        XCTAssertThrowsError(try site.placed(anchor: "A", toward: "B", at: target, bearingDeg: .nan))
    }
}
