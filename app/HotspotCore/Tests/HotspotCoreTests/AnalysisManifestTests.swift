import Foundation
import XCTest
@testable import HotspotCore

final class AnalysisManifestTests: XCTestCase {
    func testAddingLayersPreservesExistingCollectionAndBoundsTotalSize() throws {
        let (data, folder) = try fixture("tiny-survey")
        let package = try AnalysisManifest.load(data) { try Data(contentsOf: folder.appendingPathComponent($0)) }
        let first = try LayerCollection.adding(package.layers, to: [])
        let second = try LayerCollection.adding(package.layers, to: first)
        XCTAssertEqual(second.count, first.count * 2)
        XCTAssertEqual(second.first?.properties, first.first?.properties)
        let tooMany = Array(repeating: first[0], count: 257)
        XCTAssertThrowsError(try LayerCollection.adding(tooMany, to: first))
        XCTAssertEqual(first.count, package.layers.count)
    }

    func testExternalSyntheticPipelineManifest() throws {
        guard let path = ProcessInfo.processInfo.environment["HOTSPOT_SYNTHETIC_RESULTS"] else {
            throw XCTSkip("Set HOTSPOT_SYNTHETIC_RESULTS to verify a freshly generated synthetic results folder.")
        }
        let folder = URL(fileURLWithPath: path)
        let package = try AnalysisManifest.load(Data(contentsOf: folder.appendingPathComponent("manifest.json"))) {
            try Data(contentsOf: folder.appendingPathComponent($0))
        }
        XCTAssertTrue(package.layers.contains { $0.raster != nil })
        XCTAssertTrue(package.layers.contains { $0.properties["nuclide"] == "Co-60" })
    }

    private func fixture(_ name: String) throws -> (Data, URL) {
        let folder = Bundle.module.resourceURL!.appendingPathComponent("Fixtures/\(name)")
        return (try Data(contentsOf: folder.appendingPathComponent("manifest.json")), folder)
    }

    func testPipelineFixturesLoadDoseNuclidesAndNorthUpRasters() throws {
        for name in ["tiny-survey", "other-grid"] {
            let (data, folder) = try fixture(name)
            let package = try AnalysisManifest.load(data) { try Data(contentsOf: folder.appendingPathComponent($0)) }
            XCTAssertFalse(package.layers.isEmpty)
            XCTAssertTrue(package.layers.contains { $0.levelMicroSvPerHour != nil })
            XCTAssertTrue(package.layers.contains { $0.properties["unit"] == "counts/s" && $0.properties["nuclide"] == "Cs-137" })
            let raster = try XCTUnwrap(package.layers.first { $0.raster != nil }?.raster)
            XCTAssertEqual(raster.corners.count, 4)
            XCTAssertLessThan(raster.corners[0].n, raster.corners[3].n)
            XCTAssertLessThan(raster.corners[0].e, raster.corners[1].e)
            XCTAssertTrue(raster.png.starts(with: [137, 80, 78, 71]))
            XCTAssertTrue(package.layers.flatMap { $0.polygons.flatMap { $0.flatMap { $0 } } }.allSatisfy { hypot($0.e, $0.n) < 1000 })
        }
    }

    func testDifferentDatasetChangesOriginWithoutBuildConfiguration() throws {
        let packages = try ["tiny-survey", "other-grid"].map { name in
            let (data, folder) = try fixture(name)
            return try AnalysisManifest.load(data) { try Data(contentsOf: folder.appendingPathComponent($0)) }
        }
        XCTAssertGreaterThan(abs(packages[0].site.origin.easting - packages[1].site.origin.easting), 1000)
    }

    func testExistingSiteOverridesManifestRelocationForAllGeometry() throws {
        let (data, folder) = try fixture("tiny-survey")
        let origin = UTM33(easting: 500000, northing: 5500000)
        let relocation = SitePackage.Relocation(dE: 200, dN: 300, rotationDeg: 90, pivot: origin)
        let site = SitePackage(origin: origin, relocation: relocation)
        let package = try AnalysisManifest.load(data, site: site) { try Data(contentsOf: folder.appendingPathComponent($0)) }
        let layer = try XCTUnwrap(package.layers.first { $0.raster != nil })
        let placed = site.placed(layer)
        XCTAssertEqual(placed.polygons[0][0][0], placed.raster!.corners[0])
        XCTAssertEqual(layer.raster?.path, "dose_uSv_h.png")
        XCTAssertEqual(placed.raster?.path, layer.raster?.path)
        let before = layer.raster!.corners[0]
        let after = placed.raster!.corners[0]
        XCTAssertEqual(after.e, -before.n, accuracy: 0.00001)
        XCTAssertEqual(after.n, before.e, accuracy: 0.00001)
    }

    func testManifestClockwiseRotationUsesSamePlacementAsSitePackage() throws {
        let (data, folder) = try fixture("tiny-survey")
        var root = try JSONSerialization.jsonObject(with: data) as! [String: Any]
        let centre = (root["grid"] as! [String: Any])["centre_lonlat"] as! [Double]
        root["relocation"] = ["anchor_source_lonlat": centre,
            "anchor_target": ["lon": centre[0], "lat": centre[1]], "rotation_deg": 90,
            "rotation_sense": "clockwise", "rotation_frame": "local_enu_true_north", "rotation_pivot": "anchor_target"]
        let package = try AnalysisManifest.load(JSONSerialization.data(withJSONObject: root)) {
            try Data(contentsOf: folder.appendingPathComponent($0))
        }
        let layer = try XCTUnwrap(package.layers.first { $0.raster != nil })
        let before = layer.raster!.corners[0]
        let after = package.site.placed(layer).raster!.corners[0]
        XCTAssertEqual(after.e, before.n, accuracy: 0.00001)
        XCTAssertEqual(after.n, -before.e, accuracy: 0.00001)
    }

    func testRejectsUnsupportedSchemaTraversalMissingResourcesAndBadLevels() throws {
        let (data, folder) = try fixture("tiny-survey")
        let original = try JSONSerialization.jsonObject(with: data) as! [String: Any]
        for mutation in ["schema", "path", "level"] {
            var root = original
            if mutation == "schema" { root["schema_version"] = 2 }
            else {
                var layers = root["layers"] as! [[String: Any]]
                let index = layers.firstIndex { $0["kind"] as? String == "polygons" }!
                if mutation == "path" { layers[index]["geojson"] = ["path": "../outside.geojson", "level_property": "level_uSv_h"] }
                else { layers[index]["levels"] = [-1] }
                root["layers"] = layers
            }
            XCTAssertThrowsError(try AnalysisManifest.load(JSONSerialization.data(withJSONObject: root)) {
                try Data(contentsOf: folder.appendingPathComponent($0))
            })
        }
        XCTAssertThrowsError(try AnalysisManifest.load(data) { _ in throw CoreError.invalidGeoJSON })
    }
}
