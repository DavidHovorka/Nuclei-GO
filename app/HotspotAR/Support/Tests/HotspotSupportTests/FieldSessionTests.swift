import Foundation
import HotspotCore
import Testing
@testable import HotspotSupport

private let emptyCollection = Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)

@Test func fieldSessionRoundTripsAndValidates() throws {
    let site = SitePackage(origin: UTM33(easting: 500000, northing: 5540000), controlPoints: [
        ControlPoint(id: "A", utm: UTM33(easting: 500000, northing: 5540000), sigma: 0.2, kind: .ground)
    ], relocation: .init(dE: 10, dN: -5, rotationDeg: 30, pivot: UTM33(easting: 500000, northing: 5540000)))
    var session = FieldSession(site: site, keepSite: true, geoJSON: emptyCollection)
    session.addResultsFolder(.init(bookmark: Data([1, 2, 3]), name: "results"))
    let decoded = try FieldSession.decode(session.encoded())
    #expect(decoded.keepSite)
    #expect(decoded.site.relocation?.rotationDeg == 30)
    #expect(decoded.site.controlPoints.map(\.id) == ["A"])
    #expect(decoded.resultsFolders == session.resultsFolders)
    #expect(decoded.geoJSON == emptyCollection)

    for index in 0..<(FieldSession.maximumResultsFolders + 3) {
        session.addResultsFolder(.init(bookmark: Data([UInt8(index % 256)]), name: "folder-\(index)"))
    }
    #expect(session.resultsFolders.count == FieldSession.maximumResultsFolders)
    #expect(session.resultsFolders.last?.name == "folder-\(FieldSession.maximumResultsFolders + 2)")

    var future = session
    future.version = 2
    #expect(throws: RecordingError.self) { try FieldSession.decode(future.encoded()) }
    var broken = session
    broken.geoJSON = Data("{}".utf8)
    #expect(throws: (any Error).self) { try FieldSession.decode(broken.encoded()) }
    var emptyBookmark = session
    emptyBookmark.resultsFolders = [.init(bookmark: Data(), name: "x")]
    #expect(throws: RecordingError.self) { try FieldSession.decode(emptyBookmark.encoded()) }
}

@Test func newRunKeepsReferencePointsWithoutPreviousScanImports() throws {
    let site = SitePackage(origin: UTM33(easting: 500000, northing: 5540000), controlPoints: [
        ControlPoint(id: "A", utm: UTM33(easting: 500000, northing: 5540000), sigma: 0.2, kind: .ground)
    ])
    let previous = FieldSession(site: site, keepSite: true, geoJSON: Data("previous scan".utf8),
                                resultsFolders: [.init(bookmark: Data([1]), name: "previous")])
    let clean = try FieldSession.decode(previous.newRun.encoded())
    #expect(clean.site.controlPoints.map(\.id) == ["A"])
    #expect(clean.keepSite)
    #expect(clean.resultsFolders.isEmpty)
    #expect(try GeoJSONLoader.loadIsolines(clean.geoJSON, frame: SiteFrame(origin: site.origin)).isEmpty)
    #expect(previous.resultsFolders.count == 1)
    #expect(previous.geoJSON == Data("previous scan".utf8))
}
