import Foundation
import XCTest
import HotspotCore

final class NearbyControlPointsTests: XCTestCase {
    /// Trimmed real response of BodovaPole layer 42 (PPBP) queried with outSR=4326 and datumTransformation=1623.
    private let ppbpResponse = Data("""
    {"features":[
      {"attributes":{"CISLO_KU":727181,"CISLO":963,"PRESNOST":null,"NAZEV_KU":"Nové Město",
        "GEODETICKE_UDAJE":"https://geoportal.cuzk.cz/mistopis2/mistopis_soap_hh.asp?NAME=BP_PPBP&TYP=PPBP&HID=aba807c6b0ffeebc035b46b3f232286f"},
       "geometry":{"x":14.420703079421306,"y":50.075569523652085}},
      {"attributes":{"CISLO_KU":727181,"CISLO":1015,"PRESNOST":4,"NAZEV_KU":"Nové Město","GEODETICKE_UDAJE":"http://insecure"},
       "geometry":{"x":14.4222,"y":50.0745}},
      {"attributes":{"CISLO":1},"geometry":{"x":"bad","y":50}}
    ]}
    """.utf8)

    private let overpassResponse = Data("""
    {"elements":[
      {"type":"node","id":9828645259,"lat":50.0754935,"lon":14.4205607,"tags":{"highway":"street_lamp","ref":"201651"}},
      {"type":"node","id":42,"lat":50.0756,"lon":14.4196,"tags":{"manhole":"sewer"}},
      {"type":"node","id":43,"lat":50.0757,"lon":14.4197,"tags":{"emergency":"fire_hydrant","fire_hydrant:type":"underground"}},
      {"type":"node","id":44,"lat":50.0757,"lon":14.4197,"tags":{"amenity":"bench"}},
      {"type":"way","id":45,"tags":{"manhole":"sewer"}}
    ]}
    """.utf8)

    func testBodovaPoleQueryAsksForThePinnedTransformationAroundThePoint() throws {
        let url = NearbyRegistries.bodovaPoleQuery(source: .cuzkPPBP, layer: 42, center: GeoPoint(latitude: 50.0755, longitude: 14.4195), radius: 100)
        let items = Dictionary(uniqueKeysWithValues: try XCTUnwrap(URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems)
            .map { ($0.name, $0.value ?? "") })
        XCTAssertTrue(url.path.hasSuffix("/BodovaPole/MapServer/42/query"))
        XCTAssertEqual(items["geometry"], "14.419500,50.075500")
        XCTAssertEqual(items["inSR"], "4326")
        XCTAssertEqual(items["outSR"], "4326")
        XCTAssertEqual(items["datumTransformation"], "1623")
        XCTAssertEqual(items["distance"], "100")
        XCTAssertEqual(items["units"], "esriSRUnit_Meter")
        XCTAssertEqual(items["outFields"], "CISLO,CISLO_KU,PRESNOST,GEODETICKE_UDAJE,NAZEV_KU")
        XCTAssertFalse(NearbyRegistries.outFields(.cuzkZhB).contains("PRESNOST"), "ZPBP and ZhB have no PRESNOST field")
    }

    func testBodovaPoleParserKeepsPythonIdentifiersAndAddsTransformationSigma() throws {
        let points = try NearbyRegistries.parseBodovaPole(ppbpResponse, source: .cuzkPPBP)
        XCTAssertEqual(points.map(\.id), ["PPBP-727181-963", "PPBP-727181-1015"])
        // Empty class is taken as 3 (0.14 m); either way the 1 m Helmert transformation dominates.
        XCTAssertEqual(points[0].sigma, (hypot(0.14, 1.0) * 1000).rounded() / 1000, accuracy: 1e-9)
        XCTAssertEqual(points[1].sigma, (hypot(0.26, 1.0) * 1000).rounded() / 1000, accuracy: 1e-9)
        XCTAssertTrue(points.allSatisfy { $0.sigma >= NearbyRegistries.transformationSigma })
        XCTAssertEqual(points[0].descriptionURL?.host, "geoportal.cuzk.cz")
        XCTAssertNil(points[1].descriptionURL, "Only HTTPS description links are kept")
        XCTAssertEqual(points[0].position, GeoPoint(latitude: 50.075569523652085, longitude: 14.420703079421306))
        XCTAssertTrue(points[0].note.contains("Nové Město"))
    }

    func testBodovaPoleErrorsAndTruncationAreFailuresNotEmptyResults() {
        XCTAssertThrowsError(try NearbyRegistries.parseBodovaPole(Data(#"{"error":{"code":400}}"#.utf8), source: .cuzkZhB))
        XCTAssertThrowsError(try NearbyRegistries.parseBodovaPole(Data(#"{"features":[],"exceededTransferLimit":true}"#.utf8), source: .cuzkZPBP))
        XCTAssertThrowsError(try NearbyRegistries.parseBodovaPole(Data("<html>".utf8), source: .cuzkPPBP))
        XCTAssertEqual(try NearbyRegistries.parseBodovaPole(Data(#"{"features":[]}"#.utf8), source: .cuzkZPBP), [])
    }

    func testServerOutputProjectsToTheSameEPSG3045AsPyproj() {
        // pyproj EPSG:4258 -> EPSG:3045 of the server output for PPBP 727181-963 gives 458548.7205, 5547193.6271.
        let utm = Projection.utm33(lat: 50.075569523652085, lon: 14.420703079421306)
        XCTAssertEqual(utm.easting, 458548.7205, accuracy: 0.01)
        XCTAssertEqual(utm.northing, 5547193.6271, accuracy: 0.01)
    }

    func testOverpassParserKeepsOnlyRecognisablePointFeaturesWithConservativeSigma() throws {
        let points = try NearbyRegistries.parseOverpass(overpassResponse)
        XCTAssertEqual(points.map(\.id), ["OSM-9828645259", "OSM-42", "OSM-43"])
        XCTAssertEqual(points.map(\.title), ["Street lamp base 201651", "Manhole cover", "Underground hydrant cover"])
        XCTAssertTrue(points.allSatisfy { $0.source == .osm && $0.sigma == NearbyRegistries.osmSigma })
        XCTAssertGreaterThan(NearbyRegistries.osmSigma, NearbyRegistries.transformationSigma * 2)
        let query = NearbyRegistries.overpassQuery(center: GeoPoint(latitude: 50.0755, longitude: 14.4195), radius: 100)
        XCTAssertTrue(query.contains("node[\"manhole\"](around:100,50.075500,14.419500);"))
        XCTAssertThrowsError(try NearbyRegistries.parseOverpass(Data("{}".utf8)))
    }

    func testSelectionUsesTrueDistanceNotTheBoundingBox() {
        let center = GeoPoint(latitude: 50.0, longitude: 14.5)
        let metrePerDegreeLatitude = MapNavigation.earthRadius * .pi / 180
        func north(_ metres: Double) -> GeoPoint { GeoPoint(latitude: 50.0 + metres / metrePerDegreeLatitude, longitude: 14.5) }
        // 45 m north and 45 m east: inside the 50 m bounding box, but 63.6 m away.
        let corner = GeoPoint(latitude: north(45).latitude,
                              longitude: 14.5 + 45 / (metrePerDegreeLatitude * cos(50 * Double.pi / 180)))
        func candidate(_ id: String, _ position: GeoPoint, _ source: NearbyCandidate.Source) -> NearbyCandidate {
            NearbyCandidate(id: id, source: source, title: id, note: "", position: position, sigma: 1, descriptionURL: nil)
        }
        let matches = NearbySelection.within([
            candidate("IN-OSM", north(10), .osm), candidate("IN", north(49), .cuzkPPBP), candidate("OUT", north(51), .cuzkPPBP),
            candidate("CORNER", corner, .cuzkZhB), candidate("IN", north(1), .cuzkPPBP)
        ], of: center)
        XCTAssertEqual(matches.map(\.id), ["IN", "IN-OSM"], "Geodetic first, duplicates dropped, corner and 51 m excluded")
        XCTAssertEqual(matches[0].distance, 49, accuracy: 0.01)
        XCTAssertEqual(matches[0].azimuth, 0, accuracy: 0.01)
    }

    func testSnappingMovesTheQueryCentreByLessThanTheCacheMargin() {
        let position = GeoPoint(latitude: 50.07559, longitude: 14.41966)
        let snapped = NearbyCache.snapped(position)
        let offset = MapNavigation.distance(fromLat: position.latitude, fromLon: position.longitude,
                                            toLat: snapped.latitude, toLon: snapped.longitude)
        XCTAssertLessThan(offset, 16)
        XCTAssertGreaterThan(NearbyCache.queryRadius, NearbySelection.displayRadius + 16)
        XCTAssertEqual(NearbyCache.snapped(GeoPoint(latitude: 50.07561, longitude: 14.41969)), snapped)
    }

    func testCacheDecisionsDebounceMovementAndBackOffAfterFailures() {
        var cache = NearbyCache()
        let start = Date(timeIntervalSinceReferenceDate: 1000)
        let here = GeoPoint(latitude: 50.0, longitude: 14.5)
        XCTAssertEqual(cache.decision(position: here, accuracy: 65, now: start), .waitForAccurateFix)
        XCTAssertEqual(cache.decision(position: here, accuracy: -1, now: start), .waitForAccurateFix)
        guard case let .fetch(center) = cache.decision(position: here, accuracy: 8, now: start) else { return XCTFail() }
        cache.markAttempt(at: start)
        XCTAssertEqual(cache.decision(position: here, accuracy: 8, now: start.addingTimeInterval(5)), .throttled)
        cache.store(.init(center: center, radius: NearbyCache.queryRadius, time: start.addingTimeInterval(2), candidates: [], complete: true))
        let metrePerDegree = MapNavigation.earthRadius * .pi / 180
        let walked30 = GeoPoint(latitude: 50.0 + 30 / metrePerDegree, longitude: 14.5)
        let walked60 = GeoPoint(latitude: 50.0 + 60 / metrePerDegree, longitude: 14.5)
        XCTAssertEqual(cache.decision(position: walked30, accuracy: 8, now: start.addingTimeInterval(60)), .useCache)
        guard case .fetch = cache.decision(position: walked60, accuracy: 8, now: start.addingTimeInterval(60)) else { return XCTFail() }
        // Expired entries are refreshed but still offered offline.
        let later = start.addingTimeInterval(NearbyCache.maximumAge + 10)
        guard case .fetch = cache.decision(position: here, accuracy: 8, now: later) else { return XCTFail() }
        // A failed source leaves a partial entry and a back-off before the next automatic try; a manual refresh may go sooner.
        cache.markAttempt(at: later)
        cache.store(.init(center: center, radius: NearbyCache.queryRadius, time: later, candidates: [], complete: false))
        XCTAssertEqual(cache.decision(position: here, accuracy: 8, now: later.addingTimeInterval(30)), .throttled)
        guard case .fetch = cache.decision(position: here, accuracy: 8, now: later.addingTimeInterval(30), force: true) else { return XCTFail() }
        guard case .fetch = cache.decision(position: here, accuracy: 8, now: later.addingTimeInterval(NearbyCache.failureBackoff + 1)) else {
            return XCTFail()
        }
    }

    func testCacheKeepsOldAndPartialResultsForOfflineUse() {
        var cache = NearbyCache()
        let here = GeoPoint(latitude: 50.0, longitude: 14.5)
        let point = NearbyCandidate(id: "ZhB-1-2", source: .cuzkZhB, title: "", note: "", position: here, sigma: 1, descriptionURL: nil)
        cache.store(.init(center: here, radius: 100, time: .distantPast, candidates: [point], complete: false))
        XCTAssertNil(cache.covering(here, now: Date()))
        XCTAssertEqual(cache.matches(near: here).map(\.id), ["ZhB-1-2"])
        for index in 0..<(NearbyCache.maximumEntries + 4) {
            let center = GeoPoint(latitude: here.latitude + Double(index) * 0.001, longitude: here.longitude)
            cache.store(.init(center: center, radius: 100, time: Date(timeIntervalSinceReferenceDate: Double(index)), candidates: [], complete: true))
        }
        XCTAssertEqual(cache.entries.count, NearbyCache.maximumEntries)
        XCTAssertEqual(cache.entries.first?.time, Date(timeIntervalSinceReferenceDate: 4))
    }

    func testCacheBoundsCandidatesAndReplacesRepeatedCenters() {
        var cache = NearbyCache()
        let here = GeoPoint(latitude: 50, longitude: 14.5)
        let candidates = (0..<(NearbyCache.maximumCandidatesPerEntry + 100)).map { index in
            NearbyCandidate(id: "point-\(index)", source: .cuzkZhB, title: "", note: "", position: here, sigma: 1, descriptionURL: nil)
        }
        cache.store(.init(center: here, radius: 100, time: .distantPast, candidates: candidates, complete: false))
        XCTAssertEqual(cache.entries.first?.candidates.count, NearbyCache.maximumCandidatesPerEntry)
        cache.store(.init(center: here, radius: 100, time: .distantFuture, candidates: [], complete: true))
        XCTAssertEqual(cache.entries.count, 1)
        XCTAssertEqual(cache.entries.first?.time, .distantFuture)
        XCTAssertTrue(cache.entries.first?.candidates.isEmpty == true)
    }

    func testRegistryPointKeepsItsRealPositionOnARelocatedSite() throws {
        let origin = UTM33(easting: 458548, northing: 5547193)
        let site = SitePackage(origin: origin, controlPoints: [
            ControlPoint(id: "A", utm: origin, sigma: 0.03, kind: .ground)
        ], relocation: SitePackage.Relocation(dE: 30, dN: -20, rotationDeg: 15, pivot: origin))
        let candidates = try NearbyRegistries.parseBodovaPole(ppbpResponse, source: .cuzkPPBP)
        let point = try site.registryPoint(candidates[0])
        XCTAssertEqual(point.id, "PPBP-727181-963")
        XCTAssertEqual(point.kind, .ground)
        XCTAssertEqual(point.sigma, candidates[0].sigma)
        XCTAssertTrue(point.note?.hasPrefix(SitePackage.registryNotePrefix) == true)
        let shown = site.shownPosition(of: point)
        let real = Projection.utm33(lat: candidates[0].position.latitude, lon: candidates[0].position.longitude)
        XCTAssertEqual(shown.easting, real.easting, accuracy: 1e-6)
        XCTAssertEqual(shown.northing, real.northing, accuracy: 1e-6)
        let edited = try site.adding(point)
        XCTAssertTrue(edited.hasSamePlacement(as: site), "Adding a registry point never moves the dataset")
        XCTAssertTrue(SurveyMapContent(site: edited, layers: []).points.first { $0.id == point.id }?.picked == true)
        XCTAssertThrowsError(try edited.registryPoint(candidates[0]), "Duplicate identifiers are rejected")
        let far = SitePackage(origin: UTM33(easting: 600000, northing: 5600000))
        XCTAssertThrowsError(try far.registryPoint(candidates[0]), "Points over 10 km from the dataset are rejected")
        XCTAssertGreaterThan(far.distanceFromShownOrigin(lat: 50.0755, lon: 14.42), 10_000)
    }
}
