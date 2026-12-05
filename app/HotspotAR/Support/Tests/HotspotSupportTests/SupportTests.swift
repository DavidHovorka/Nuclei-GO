import Foundation
import HotspotCore
import Testing
@testable import HotspotSupport

private let origin = UTM33(easting: 500000, northing: 5540000)
private let emptyGeoJSON = Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)

private func context() -> FieldRecord {
    .context(version: 1, site: SitePackage(origin: origin, controlPoints: [
        ControlPoint(id: "ground", utm: origin, sigma: 0.2, kind: .ground),
        ControlPoint(id: "tower", utm: origin, sigma: 1, kind: .distantTarget)
    ]), geoJSON: emptyGeoJSON)
}

private func recording(_ records: [FieldRecord]) throws -> Data {
    try records.reduce(into: Data()) { data, record in data.append(try FieldRecording.line(record)) }
}

@Test func recordingRoundTripPreservesAllEvents() throws {
    let data = try recording([context(), .reset(t: 1),
        .sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")),
        .sensor(.gps(t: 2, lat: 50, lon: 15, hAcc: 4)),
        .sensor(.heading(t: 3, trueDeg: 90, accDeg: 5)),
        .sensor(.controlTap(t: 4, pointId: "ground", x: 1, y: 0, z: 2)),
        .yaw(t: 5, theta: 1, sigma: 0.1)])
    let decoded = try FieldRecording.decode(data)
    #expect(decoded.count == 7)
    #expect(decoded.last?.timestamp == 5)
    #expect(data.last == 10)
}

@Test func recordingRejectsMissingOrRepeatedContext() throws {
    #expect(throws: RecordingError.self) { try FieldRecording.decode(Data()) }
    #expect(throws: RecordingError.self) { try FieldRecording.decode(recording([context(), context()])) }
    #expect(throws: RecordingError.self) {
        try FieldRecording.decode(recording([.context(version: 2, site: SitePackage(origin: origin), geoJSON: emptyGeoJSON)]))
    }
}

@Test func recordingRejectsBackwardsAndInvalidTimes() throws {
    for event in [FieldRecord.reset(t: -1), .reset(t: 1)] {
        #expect(throws: RecordingError.self) { try FieldRecording.decode(recording([context(), .reset(t: 2), event])) }
    }
}

@Test func recordingRejectsInvalidSensorsAndUnknownControlPoints() throws {
    let events: [SensorEvent] = [
        .gps(t: 1, lat: 100, lon: 15, hAcc: 4), .gps(t: 1, lat: 50, lon: 15, hAcc: 0),
        .heading(t: 1, trueDeg: 90, accDeg: -1), .heading(t: 1, trueDeg: 361, accDeg: 2),
        .controlTap(t: 1, pointId: "missing", x: 0, y: 0, z: 0),
        .controlTap(t: 1, pointId: "tower", x: 0, y: 0, z: 0)
    ]
    for event in events {
        #expect(throws: RecordingError.self) { try FieldRecording.decode(recording([context(), .sensor(event)])) }
    }
    #expect(throws: RecordingError.self) { try FieldRecording.decode(recording([context(), .yaw(t: 1, theta: 0, sigma: 0)])) }
}

@Test func recordingAcceptsCRLFAndMissingFinalNewline() throws {
    let data = try recording([context(), .reset(t: 1)])
    let text = String(decoding: data.dropLast(), as: UTF8.self).replacingOccurrences(of: "\n", with: "\r\n")
    #expect(try FieldRecording.decode(Data(text.utf8)).count == 2)
}

@Test func recordingPreservesLateSensorDeliveryWithoutSorting() throws {
    let data = try recording([context(),
        .sensor(.arPose(t: 10, x: 0, y: 1.5, z: 0, yaw: nil, tracking: "normal")),
        .sensor(.gps(t: 9.8, lat: 50, lon: 15, hAcc: 4)),
        .sensor(.heading(t: 9.9, trueDeg: 90, accDeg: 5)), .reset(t: 11)])
    let decoded = try FieldRecording.decode(data)
    #expect(decoded.map(\.timestamp) == [nil, 10, 9.8, 9.9, 11])
    guard case let .sensor(.arPose(_, _, _, _, yaw, _)) = decoded[1] else { Issue.record("Expected AR pose"); return }
    #expect(yaw == nil)
}

@Test func recordingRejectsExcessivelyLateSensors() throws {
    #expect(throws: RecordingError.self) {
        try FieldRecording.decode(recording([context(), .reset(t: 10), .sensor(.gps(t: 6, lat: 50, lon: 15, hAcc: 4))]))
    }
}

@Test func recordingRejectsOversizedInput() {
    #expect(throws: RecordingError.self) {
        try FieldRecording.decode(Data(repeating: 32, count: FieldRecording.maximumBytes + 1))
    }
}

private func ring(_ coordinates: [(Double, Double)]) -> [EN] {
    coordinates.map { EN(e: $0.0, n: $0.1) }
}

private func area(_ vertices: [EN]) -> Double {
    stride(from: 0, to: vertices.count, by: 3).reduce(0) { total, index in
        let first = vertices[index]
        let second = vertices[index + 1]
        let third = vertices[index + 2]
        return total + abs((second.e - first.e) * (third.n - first.n) - (third.e - first.e) * (second.n - first.n)) / 2
    }
}

@Test func triangulationPreservesConcaveArea() {
    let polygon = ring([(0, 0), (4, 0), (4, 1), (1, 1), (1, 4), (0, 4), (0, 0)])
    #expect(abs(area(OverlayGeometry.triangles(rings: [polygon])) - 7) < 1e-10)
}

@Test func triangulationPreservesHoleAndWinding() {
    let outer = ring([(0, 0), (4, 0), (4, 4), (0, 4), (0, 0)])
    let hole = ring([(1, 1), (3, 1), (3, 3), (1, 3), (1, 1)])
    for rings in [[outer, hole], [Array(outer.reversed()), Array(hole.reversed())]] {
        #expect(abs(area(OverlayGeometry.triangles(rings: rings)) - 12) < 1e-10)
    }
}

@Test func triangulationHandlesEmptyInput() {
    #expect(OverlayGeometry.triangles(rings: []).isEmpty)
}

@Test func triangulationPreservesAdjacentDoubleSlabs() {
    let polygon = ring([(0, 0), (1, 1), (0, 1.0.nextUp), (0, 0)])
    for boundary in [polygon, Array(polygon.reversed())] {
        let vertices = OverlayGeometry.triangles(rings: [boundary])
        #expect(!vertices.isEmpty)
        #expect(abs(area(vertices) - 0.5 * 1.0.nextUp) < 1e-15)
    }
}

private func contains(_ point: EN, triangles: [EN]) -> Bool {
    stride(from: 0, to: triangles.count, by: 3).contains { index in
        let triangle = Array(triangles[index..<index + 3])
        let signs = zip(triangle, [triangle[1], triangle[2], triangle[0]]).map { start, end in
            (end.e - start.e) * (point.n - start.n) - (end.n - start.n) * (point.e - start.e)
        }
        return signs.allSatisfy { $0 >= -1e-12 } || signs.allSatisfy { $0 <= 1e-12 }
    }
}

@Test func warningBandCoversCornersAndHoleBoundariesRegardlessOfWinding() {
    let outer = ring([(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)])
    let hole = ring([(3, 3), (3, 7), (7, 7), (7, 3), (3, 3)])
    for rings in [[outer, hole], [Array(outer.reversed()), Array(hole.reversed())]] {
        let vertices = OverlayGeometry.boundaryBand(rings: rings, radius: 1)
        for point in ring([(-0.5, -0.5), (10.7, 10.7), (3.5, 3.5), (5, -0.9), (3.5, 6.5)]) {
            #expect(contains(point, triangles: vertices))
        }
        #expect(!contains(EN(e: -1.1, n: -1.1), triangles: vertices))
    }
}

@Test func warningBandCoversAcuteAndShortEdges() {
    let boundary = ring([(0, 0), (0.01, 0), (5, 0.1), (0, 0)])
    let vertices = OverlayGeometry.boundaryBand(rings: [boundary], radius: 1)
    for point in ring([(-0.7, -0.7), (5.7, 0.8), (0.5, -0.5)]) {
        #expect(contains(point, triangles: vertices))
    }
}

@Test func warningRadiusNeverUnderstatesRequest() throws {
    for requested in [0, 0.01, 1, 1.01, 1.49, 1.5, 1.51, 2, 1.01, 0.5, 20] {
        let rendered = try #require(OverlayGeometry.warningRadius(requested))
        #expect(rendered >= requested)
        #expect(rendered - requested <= 0.25)
    }
    for invalid in [-1, Double.nan, .infinity, -.infinity] {
        #expect(OverlayGeometry.warningRadius(invalid) == nil)
        #expect(OverlayGeometry.boundaryBand(rings: [], radius: invalid).isEmpty)
    }
}

@Test func marginUsesActualLayerDistanceAndRenderLag() {
    let target = Alignment(theta: 0, t: EN(e: 0, n: 0))
    let shown = Alignment(theta: 0, t: EN(e: 3, n: 0))
    let result = OverlayGeometry.uncertaintyRadius(boundaries: [EN(e: 200, n: 0)], userAR: ARPlanar(x: 0, y: 0),
        target: target, shown: shown, sigmaPosition: 1, sigmaTheta: 0.1)
    #expect(abs(result - (2 * (1 + 20) + 3)) < 1e-10)
}

@Test func marginUsesFullCovarianceWhenFilterProvided() {
    var filter = GeoAlignFilter()
    let user = ARPlanar(x: 0, y: 50)
    filter.predict(userAR: user, timestamp: 0)
    filter.updateControlPoint(pointAR: ARPlanar(x: -5, y: 0), userAR: user, map: EN(e: -5, n: 0), sigma: 1)
    filter.updateControlPoint(pointAR: ARPlanar(x: 5, y: 0), userAR: user, map: EN(e: 5, n: 0), sigma: 1)
    let result = OverlayGeometry.uncertaintyRadius(boundaries: [EN(e: 0, n: 100)], filter: filter, shown: filter.alignment)
    #expect(abs(result - 2 * sqrt(200.5)) < 1e-9)
}

@Test func bundledDemoLoadsWithoutNetworkOrMeasuredData() throws {
    let resources = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("Resources")
    let site = try SitePackage.load(Data(contentsOf: resources.appendingPathComponent("site.json")))
    let layers = try GeoJSONLoader.loadIsolines(Data(contentsOf: resources.appendingPathComponent("isolines.geojson")), frame: SiteFrame(origin: site.origin))
    #expect(site.controlPoints.count == 3)
    #expect(layers.count == 3)
    #expect(layers.allSatisfy { $0.properties["synthetic"] == "true" })
}
