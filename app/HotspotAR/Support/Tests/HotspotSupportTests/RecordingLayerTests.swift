import Foundation
import HotspotCore
import Testing
@testable import HotspotSupport

private let fixtureFolder = URL(fileURLWithPath: #filePath)
    .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
    .deletingLastPathComponent().deletingLastPathComponent()
    .appendingPathComponent("HotspotCore/Tests/HotspotCoreTests/Fixtures/tiny-survey")
private let emptyCollection = Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)

private func manifestPackage() throws -> AnalysisPackage {
    try AnalysisManifest.load(Data(contentsOf: fixtureFolder.appendingPathComponent("manifest.json"))) {
        try Data(contentsOf: fixtureFolder.appendingPathComponent($0))
    }
}

private func fixturePNG(_ reference: RecordedLayer.RasterReference) -> Data? {
    try? Data(contentsOf: fixtureFolder.appendingPathComponent(reference.path))
}

private func lines(_ records: [FieldRecord]) throws -> Data {
    try records.reduce(into: Data()) { data, record in data.append(try FieldRecording.line(record)) }
}

private func contextLayers(_ records: [FieldRecord]) -> [RecordedLayer]? {
    guard case let .context(_, _, _, layers) = records.first else { return nil }
    return layers
}

private func nearlyEqual(_ first: [[[EN]]], _ second: [[[EN]]]) -> Bool {
    let left = first.flatMap { $0.flatMap { $0 } }, right = second.flatMap { $0.flatMap { $0 } }
    return left.count == right.count && zip(left, right).allSatisfy { abs($0.e - $1.e) < 1e-9 && abs($0.n - $1.n) < 1e-9 }
}

/// Shape written by version 1 of the app, before manifest layers existed in the context.
private enum LegacyFieldRecord: Decodable {
    case context(version: Int, site: SitePackage, geoJSON: Data)
    case sensor(SensorEvent)
    case reset(t: Double)
    case yaw(t: Double, theta: Double, sigma: Double)
}

@Test func contentHashMatchesPublishedVectors() {
    #expect(ContentHash.sha256Hex(Data()) == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
    #expect(ContentHash.sha256Hex(Data("abc".utf8)) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
    #expect(ContentHash.sha256Hex(Data("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq".utf8))
        == "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1")
    #expect(ContentHash.sha256Hex(Data(repeating: 0x61, count: 1000))
        == "41edece42d63e8d9bf515a9ba6932e1c20cbc9f5a5d134645adb5db1b9737ea3")
}

@Test func oldFormatRecordingStillDecodes() throws {
    let geoJSON = "eyJ0eXBlIjoiRmVhdHVyZUNvbGxlY3Rpb24iLCJmZWF0dXJlcyI6W3sidHlwZSI6IkZlYXR1cmUiLCJpZCI6Im9sZC16b25lIiwicHJvcGVydGllcyI6eyJsZXZlbF91U3ZfaCI6MS41fSwiZ2VvbWV0cnkiOnsidHlwZSI6IlBvbHlnb24iLCJjb29yZGluYXRlcyI6W1tbMTUuMCw1MC4wMTJdLFsxNS4wMDAxLDUwLjAxMl0sWzE1LjAwMDEsNTAuMDEyMV0sWzE1LjAsNTAuMDEyXV1dfX1dfQ=="
    let site = "{\"controlPoints\":[{\"id\":\"ground\",\"kind\":\"ground\",\"sigma\":0.2,\"utm\":{\"easting\":500000,\"northing\":5540000}}],"
        + "\"origin\":{\"easting\":500000,\"northing\":5540000},\"schemaVersion\":1}"
    let text = """
    {"context":{"geoJSON":"\(geoJSON)","site":\(site),"version":1}}
    {"reset":{"t":1}}
    {"sensor":{"_0":{"arPose":{"t":1.5,"tracking":"normal","x":0,"y":1.5,"yaw":0,"z":0}}}}
    {"sensor":{"_0":{"gps":{"hAcc":4,"lat":50,"lon":15,"t":2}}}}
    {"sensor":{"_0":{"controlTap":{"pointId":"ground","t":3,"x":1,"y":0,"z":2}}}}
    {"yaw":{"sigma":0.1,"t":4,"theta":1}}

    """
    let records = try FieldRecording.decode(Data(text.utf8))
    #expect(records.count == 6)
    guard case let .context(version, decodedSite, decodedGeoJSON, layers) = records[0] else {
        Issue.record("Expected a context line"); return
    }
    #expect(version == 1)
    #expect(layers == nil)
    let restored = try RecordedLayers.contextLayers(site: decodedSite, geoJSON: decodedGeoJSON, layers: layers)
    #expect(restored.layers.map(\.id) == ["old-zone"])
    #expect(restored.missingRasters.isEmpty)
}

@Test func recordingWithoutManifestLayersKeepsOriginalContextShape() throws {
    let line = try FieldRecording.line(.context(version: 1, site: SitePackage(origin: UTM33(easting: 500000, northing: 5540000)),
                                                geoJSON: emptyCollection))
    #expect(!String(decoding: line, as: UTF8.self).contains("\"layers\""))
}

@Test func olderReadersIgnoreRecordedManifestLayers() throws {
    let package = try manifestPackage()
    let recorded = RecordedLayers.make(from: package.layers).layers
    let line = try FieldRecording.line(.context(version: 1, site: package.site, geoJSON: emptyCollection, layers: recorded))
    let legacy = try JSONDecoder().decode(LegacyFieldRecord.self, from: line)
    guard case let .context(version, site, _) = legacy else { Issue.record("Expected a context line"); return }
    #expect(version == 1)
    #expect(site.origin == package.site.origin)
}

@Test func recordingRoundTripRestoresManifestPolygonsAndRasters() throws {
    let package = try manifestPackage()
    let made = RecordedLayers.make(from: package.layers)
    #expect(made.omittedRasters.isEmpty)
    #expect(made.layers.count == package.layers.count)
    let data = try lines([.context(version: 1, site: package.site, geoJSON: emptyCollection, layers: made.layers),
                          .reset(t: 1), .sensor(.gps(t: 2, lat: 50, lon: 15, hAcc: 4))])
    let records = try FieldRecording.decode(data)
    #expect(records.count == 3)
    let recorded = try #require(contextLayers(records))
    #expect(recorded == made.layers)
    let restored = RecordedLayers.restore(recorded, png: fixturePNG)
    #expect(restored.missingRasters.isEmpty)
    #expect(restored.layers.count == package.layers.count)
    for (original, copy) in zip(package.layers, restored.layers) {
        #expect(copy.id == original.id)
        #expect(copy.properties == original.properties)
        #expect(copy.levelMicroSvPerHour == original.levelMicroSvPerHour)
        #expect(nearlyEqual(copy.polygons, original.polygons))
        #expect(copy.raster?.png == original.raster?.png)
        #expect(copy.raster?.path == original.raster?.path)
        #expect(nearlyEqual([[copy.raster?.corners ?? []]], [[original.raster?.corners ?? []]]))
    }
    #expect(restored.layers.contains { $0.raster != nil })
    #expect(restored.layers.contains { $0.properties["nuclide"] == "Cs-137" && $0.raster == nil && !$0.polygons.isEmpty })
}

@Test func replayOmitsRastersThatAreMissingOrChanged() throws {
    let package = try manifestPackage()
    let recorded = RecordedLayers.make(from: package.layers).layers
    let rasterTitles = package.layers.filter { $0.raster != nil }.map { $0.properties["title"] ?? $0.id }
    let resolvers: [(RecordedLayer.RasterReference) -> Data?] = [
        { _ in nil },
        { reference in fixturePNG(reference).map { $0 + Data([0]) } }
    ]
    for resolver in resolvers {
        let restored = RecordedLayers.restore(recorded, png: resolver)
        #expect(restored.missingRasters == rasterTitles)
        #expect(restored.layers.count == package.layers.count - rasterTitles.count)
        #expect(restored.layers.allSatisfy { $0.raster == nil })
    }
}

@Test func rastersWithoutRelativePathAreLeftOutOfRecording() throws {
    let corners = [EN(e: 0, n: 0), EN(e: 1, n: 0), EN(e: 1, n: 1), EN(e: 0, n: 1)]
    let layer = DoseLayer(id: "orphan", levelMicroSvPerHour: nil, polygons: [[corners + [corners[0]]]],
                          properties: ["title": "Orphan raster"], raster: GroundRaster(png: Data([1, 2, 3]), corners: corners))
    let made = RecordedLayers.make(from: [layer])
    #expect(made.layers.isEmpty)
    #expect(made.omittedRasters == ["Orphan raster"])
}

@Test func recordingRejectsInvalidManifestLayers() throws {
    let package = try manifestPackage()
    let site = package.site
    let base = try #require(RecordedLayers.make(from: package.layers).layers.first { $0.raster != nil })
    let reference = try #require(base.raster)
    func variant(path: String = reference.path, sha256: String = reference.sha256, corners: [EN]? = nil,
                 polygons: [[[EN]]]? = nil, level: Double? = nil, id: String = "layer") -> RecordedLayer {
        RecordedLayer(id: id, levelMicroSvPerHour: level, polygons: polygons ?? base.polygons, properties: base.properties,
                      raster: .init(path: path, sha256: sha256, byteCount: reference.byteCount, corners: corners ?? reference.corners))
    }
    let invalid = [
        variant(path: "../outside.png"), variant(path: "/absolute.png"), variant(sha256: "abc"),
        variant(sha256: String(repeating: "G", count: 64)), variant(corners: Array(reference.corners.prefix(3))),
        variant(polygons: [[[EN(e: 0, n: 0), EN(e: 1, n: 0), EN(e: 0, n: 0)]]]),
        variant(polygons: [[[EN(e: 0, n: 0), EN(e: 1, n: 1), EN(e: 1, n: 0), EN(e: 0, n: 1), EN(e: 0, n: 0)]]]),
        variant(level: -1), variant(id: "")
    ]
    #expect(try FieldRecording.decode(lines([.context(version: 1, site: site, geoJSON: emptyCollection, layers: [variant()])])).count == 1)
    for layer in invalid {
        #expect(throws: RecordingError.self) {
            try FieldRecording.decode(lines([.context(version: 1, site: site, geoJSON: emptyCollection, layers: [layer])]))
        }
    }
    let tooMany = Array(repeating: RecordedLayer(id: "empty", levelMicroSvPerHour: nil, polygons: [], properties: [:]),
                        count: RecordedLayers.maximumLayers + 1)
    #expect(throws: RecordingError.self) {
        try FieldRecording.decode(lines([.context(version: 1, site: site, geoJSON: emptyCollection, layers: tooMany)]))
    }
}
