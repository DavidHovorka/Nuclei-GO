import Foundation
import XCTest
@testable import HotspotCore

final class ControlPointAssetsTests: XCTestCase {
    private let png = Data(base64Encoded: "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")!
    private let site = SitePackage(origin: UTM33(easting: 500000, northing: 5500000), controlPoints: [
        ControlPoint(id: "A", utm: UTM33(easting: 500000, northing: 5500000), sigma: 0.2, kind: .ground)
    ])

    private func manifest(sitePath: String? = nil, imagePath: String? = nil, metadata: Bool = false) throws -> Data {
        var root: [String: Any] = ["schema": "hotspots-results-manifest", "schema_version": 1,
            "crs": ["geographic": "EPSG:4326"],
            "grid": ["centre_lonlat": [15, 49], "raster_orientation": "north-up", "quad_lonlat_order": ["SW", "SE", "NE", "NW"]],
            "layers": []]
        if let sitePath { root["site"] = sitePath }
        var points: [String: Any] = [:]
        if let imagePath { points["images"] = ["A": imagePath] }
        if metadata { points["geojson"] = "control_points.geojson" }
        if !points.isEmpty { root["control_points"] = points }
        return try JSONSerialization.data(withJSONObject: root)
    }

    func testManifestLoadsSiteMetadataAndImageWithoutChangingCoordinates() throws {
        let metadata = Data("""
        {"type":"FeatureCollection","features":[{"type":"Feature","properties":{"id":"A","note":"Curb corner","source":"Survey","description_url":"https://example.org/point"},"geometry":{"type":"Point","coordinates":[15,49]}}]}
        """.utf8)
        let resources = ["site.json": try JSONEncoder().encode(site), "control_points.geojson": metadata, "control_points/A.png": png]
        let package = try AnalysisManifest.load(manifest(sitePath: "site.json", imagePath: "control_points/A.png", metadata: true)) {
            try XCTUnwrap(resources[$0])
        }
        XCTAssertEqual(package.site.controlPoints.first?.utm, site.controlPoints.first?.utm)
        let detail = try XCTUnwrap(package.controlPointDetails["A"])
        XCTAssertEqual(detail.note, "Curb corner")
        XCTAssertEqual(detail.source, "Survey")
        XCTAssertEqual(detail.descriptionURL?.absoluteString, "https://example.org/point")
        XCTAssertEqual(detail.png, png)
    }

    func testOldManifestAndAbsentPresentationDataRemainValid() throws {
        let package = try AnalysisManifest.load(manifest()) { _ in XCTFail("Unexpected resource read"); return Data() }
        XCTAssertTrue(package.controlPointDetails.isEmpty)
        XCTAssertTrue(package.site.controlPoints.isEmpty)
        let withSite = try AnalysisManifest.load(manifest(), adjacentSite: JSONEncoder().encode(site)) { _ in Data() }
        XCTAssertEqual(withSite.site.controlPoints.first?.id, "A")
        let preserved = SitePackage(origin: UTM33(easting: 500100, northing: 5500100))
        let existing = try AnalysisManifest.load(manifest(sitePath: "site.json"), site: preserved) { _ in try JSONEncoder().encode(self.site) }
        XCTAssertEqual(existing.site.origin, preserved.origin)
    }

    func testRejectsTraversalBeforeReadingReferencedResources() throws {
        for path in ["../outside.png", "/outside.png", "control_points/../outside.png", "control_points\\outside.png", "file:outside", "%2e%2e/outside"] {
            for data in [try manifest(sitePath: path), try manifest(imagePath: path)] {
                XCTAssertThrowsError(try AnalysisManifest.load(data) { _ in XCTFail("Unsafe resource read"); return self.png })
            }
        }
    }

    func testInvalidImagesLinksAndDuplicateMetadataAreRejected() throws {
        for image in [Data(), Data("invalid".utf8), oversizedPNG()] {
            XCTAssertThrowsError(try ControlPointAssets.load(metadata: nil, images: ["A": "image.png"]) { _ in image })
        }
        for link in ["file:///private/data", "javascript:alert(1)", "https://user:password@example.org"] {
            let metadata = try JSONSerialization.data(withJSONObject: ["type": "FeatureCollection", "features": [
                ["type": "Feature", "properties": ["id": "A", "description_url": link]]
            ]])
            XCTAssertThrowsError(try ControlPointAssets.load(metadata: metadata, images: [:]) { _ in Data() })
        }
        let duplicate = Data("""
        {"type":"FeatureCollection","features":[{"type":"Feature","properties":{"id":"A"}},{"type":"Feature","properties":{"id":"A"}}]}
        """.utf8)
        XCTAssertThrowsError(try ControlPointAssets.load(metadata: duplicate, images: [:]) { _ in Data() })
    }

    private func oversizedPNG() -> Data {
        var data = png
        data.replaceSubrange(16..<20, with: [0, 0, 32, 0])
        return data
    }

    func testFolderFindsAdjacentSiteAndRejectsSymlinkEscapes() throws {
        let temporary = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let folder = temporary.appendingPathComponent("results")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: temporary) }
        let manifestURL = folder.appendingPathComponent("manifest.json")
        try manifest().write(to: manifestURL)
        try JSONEncoder().encode(site).write(to: folder.appendingPathComponent("site.json"))
        for url in [folder, manifestURL] {
            XCTAssertEqual(try AnalysisResultsFolder.load(url).site.controlPoints.first?.id, "A")
        }
        let outside = temporary.appendingPathComponent("outside.png")
        try png.write(to: outside)
        try FileManager.default.createSymbolicLink(at: folder.appendingPathComponent("escape.png"), withDestinationURL: outside)
        try manifest(imagePath: "escape.png").write(to: manifestURL)
        XCTAssertThrowsError(try AnalysisResultsFolder.load(folder))
        try FileManager.default.removeItem(at: folder.appendingPathComponent("site.json"))
        try JSONEncoder().encode(site).write(to: temporary.appendingPathComponent("outside.json"))
        try FileManager.default.createSymbolicLink(at: folder.appendingPathComponent("site.json"), withDestinationURL: temporary.appendingPathComponent("outside.json"))
        try manifest().write(to: manifestURL)
        XCTAssertThrowsError(try AnalysisResultsFolder.load(folder))
    }
}
