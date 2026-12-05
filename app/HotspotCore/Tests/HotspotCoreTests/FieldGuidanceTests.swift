import Foundation
import XCTest
@testable import HotspotCore

final class ControlPointNamesTests: XCTestCase {
    private func point(_ id: String, kind: ControlPoint.Kind = .ground, note: String? = nil) -> ControlPoint {
        ControlPoint(id: id, utm: UTM33(easting: 500000, northing: 5500000), sigma: 0.1, kind: kind, note: note)
    }

    func testRegistryCodesBecomeLetteredSurveyMarksInSiteOrder() {
        let names = ControlPointNames(points: [
            point("PPBP-729272-1055"), point("ZPBP-1425-149"), point("ZhB-12-3"),
            point("OSM-W7645353", kind: .distantTarget, note: "observation tower 'Petřínská rozhledna' 60 m tall"),
            point("PPBP-729272-1056"), point("CHECK-PPBP-729272-1054", note: "ČÚZK mark kept as an independent check")
        ])
        XCTAssertEqual(names.name("PPBP-729272-1055"), "Survey mark A")
        XCTAssertEqual(names.name("ZPBP-1425-149"), "Survey mark B")
        XCTAssertEqual(names.name("ZhB-12-3"), "Survey mark C")
        XCTAssertEqual(names.name("PPBP-729272-1056"), "Survey mark D")
        XCTAssertEqual(names.name("OSM-W7645353"), "Petřínská rozhledna")
        XCTAssertEqual(names.category("PPBP-729272-1055"), .surveyMark)
        XCTAssertEqual(names.name("CHECK-PPBP-729272-1054"), "Check point 1")
        XCTAssertEqual(names.category("CHECK-PPBP-729272-1054"), .checkPoint)
        XCTAssertEqual(names.name("missing"), "Unnamed point")
    }

    func testPickedRegistryAndOpenStreetMapPointsGetEverydayNames() {
        let names = ControlPointNames(points: [
            point("ORTHO-1", note: SitePackage.pickedPointNote),
            point("ORTHO-2", note: SitePackage.pickedPointNote),
            point("OSM-1", note: SitePackage.registryNotePrefix + "OpenStreetMap: Street lamp base from OpenStreetMap node 1"),
            point("OSM-2", note: SitePackage.registryNotePrefix + "OpenStreetMap: Street lamp base from OpenStreetMap node 2"),
            point("OSM-3", note: SitePackage.registryNotePrefix + "OpenStreetMap: Manhole cover from OpenStreetMap node 3"),
            point("OSM-4", note: SitePackage.registryNotePrefix + "OpenStreetMap: Survey point from OpenStreetMap node 4"),
            point("12-34", note: SitePackage.registryNotePrefix + "ČÚZK BodovaPole PPBP: Detailed control point"),
            point("CP1"), point("CP2"),
            point("DEMO-A", note: "Synthetic point."),
            point("T", kind: .distantTarget)
        ])
        XCTAssertEqual(names.name("ORTHO-1"), "Picked on map 1")
        XCTAssertEqual(names.name("ORTHO-2"), "Picked on map 2")
        XCTAssertEqual(names.name("OSM-1"), "Lamp post 1")
        XCTAssertEqual(names.name("OSM-2"), "Lamp post 2")
        XCTAssertEqual(names.name("OSM-3"), "Manhole cover 1")
        XCTAssertEqual(names.name("OSM-4"), "Survey mark A")
        XCTAssertEqual(names.name("12-34"), "Survey mark B")
        XCTAssertEqual(names.name("CP1"), "Point 1")
        XCTAssertEqual(names.name("CP2"), "Point 2")
        XCTAssertEqual(names.name("DEMO-A"), "Demo point 1")
        XCTAssertEqual(names.name("T"), "Landmark 1")
    }

    func testLettersContinuePastZ() {
        XCTAssertEqual(ControlPointNames.letters(0), "A")
        XCTAssertEqual(ControlPointNames.letters(25), "Z")
        XCTAssertEqual(ControlPointNames.letters(26), "AA")
        XCTAssertEqual(ControlPointNames.letters(27), "AB")
    }

    func testMapContentCarriesNames() {
        let site = SitePackage(origin: Projection.utm33(lat: 50.1, lon: 14.4), controlPoints: [
            ControlPoint(id: "PPBP-1-2", utm: Projection.utm33(lat: 50.1, lon: 14.4), sigma: 0.1, kind: .ground)
        ])
        XCTAssertEqual(SurveyMapContent(site: site, layers: []).points.first?.name, "Survey mark A")
    }
}

final class ResultsImportDecisionTests: XCTestCase {
    private let old = SitePackage(origin: UTM33(easting: 458178, northing: 5549533), controlPoints: [
        ControlPoint(id: "DEMO-A", utm: UTM33(easting: 458178, northing: 5549533), sigma: 0.1, kind: .ground)
    ])
    private let ntk = SitePackage(origin: UTM33(easting: 459000, northing: 5550000), controlPoints: [
        ControlPoint(id: "PPBP-729272-1055", utm: UTM33(easting: 459010, northing: 5550010), sigma: 0.14, kind: .ground)
    ])

    func testPackageSiteReplacesRememberedSiteEvenWithLayersOrPinnedSite() {
        for layers in [false, true] {
            for pinned in [false, true] {
                XCTAssertEqual(ResultsImportDecision.decide(packageSite: ntk, currentSite: old, hasLayers: layers, siteIsPinned: pinned),
                               .replaceSite)
            }
        }
        XCTAssertEqual(ResultsImportDecision.decide(packageSite: ntk, currentSite: nil, hasLayers: false, siteIsPinned: false), .replaceSite)
    }

    func testSamePackageSiteAppendsLayers() {
        XCTAssertEqual(ResultsImportDecision.decide(packageSite: ntk, currentSite: ntk, hasLayers: true, siteIsPinned: false),
                       .keepCurrentSite(append: true))
        XCTAssertEqual(ResultsImportDecision.decide(packageSite: ntk, currentSite: ntk, hasLayers: false, siteIsPinned: false),
                       .keepCurrentSite(append: false))
    }

    func testFolderWithoutSiteKeepsPinnedOrLayeredSiteOtherwiseUsesGrid() {
        XCTAssertEqual(ResultsImportDecision.decide(packageSite: nil, currentSite: old, hasLayers: true, siteIsPinned: false),
                       .keepCurrentSite(append: true))
        XCTAssertEqual(ResultsImportDecision.decide(packageSite: nil, currentSite: old, hasLayers: false, siteIsPinned: true),
                       .keepCurrentSite(append: false))
        XCTAssertEqual(ResultsImportDecision.decide(packageSite: nil, currentSite: old, hasLayers: false, siteIsPinned: false),
                       .manifestGrid)
        XCTAssertEqual(ResultsImportDecision.decide(packageSite: nil, currentSite: nil, hasLayers: false, siteIsPinned: true),
                       .manifestGrid)
    }

    func testPackageSiteIsFoundBySiteKeyOrSiblingFile() throws {
        let temporary = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let folder = temporary.appendingPathComponent("NTK")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: temporary) }
        var root: [String: Any] = ["schema": "hotspots-results-manifest", "schema_version": 1,
            "crs": ["geographic": "EPSG:4326"],
            "grid": ["centre_lonlat": [14.39, 50.10], "raster_orientation": "north-up", "quad_lonlat_order": ["SW", "SE", "NE", "NW"]],
            "layers": []]
        let manifestURL = folder.appendingPathComponent("manifest.json")
        try JSONSerialization.data(withJSONObject: root).write(to: manifestURL)
        XCTAssertNil(try AnalysisResultsFolder.packageSite(folder))
        try JSONEncoder().encode(ntk).write(to: folder.appendingPathComponent("site.json"))
        XCTAssertEqual(try AnalysisResultsFolder.packageSite(folder)?.controlPoints.first?.id, "PPBP-729272-1055")
        XCTAssertEqual(try AnalysisResultsFolder.packageSite(manifestURL)?.controlPoints.first?.id, "PPBP-729272-1055")
        root["site"] = "meta/site-ntk.json"
        try JSONSerialization.data(withJSONObject: root).write(to: manifestURL)
        try FileManager.default.createDirectory(at: folder.appendingPathComponent("meta"), withIntermediateDirectories: true)
        try JSONEncoder().encode(old).write(to: folder.appendingPathComponent("meta/site-ntk.json"))
        XCTAssertEqual(try AnalysisResultsFolder.packageSite(folder)?.controlPoints.first?.id, "DEMO-A")
        root["site"] = "../outside.json"
        try JSONSerialization.data(withJSONObject: root).write(to: manifestURL)
        XCTAssertThrowsError(try AnalysisResultsFolder.packageSite(folder))
        // The decision and the loader agree: loading without a site uses the package's own one.
        root["site"] = nil
        try JSONSerialization.data(withJSONObject: root).write(to: manifestURL)
        XCTAssertEqual(try AnalysisResultsFolder.load(folder).site.controlPoints.first?.id, "PPBP-729272-1055")
    }
}

final class GroundSamplingTests: XCTestCase {
    func testCloseSamplesKeepPointSigmaAndFarOnesCountLess() {
        XCTAssertEqual(GroundSampling.sigma(pointSigma: 0.144, range: 3), 0.144, accuracy: 1e-12)
        XCTAssertEqual(GroundSampling.sigma(pointSigma: 0.144, range: 8), 0.144, accuracy: 1e-12)
        XCTAssertEqual(GroundSampling.sigma(pointSigma: 0.02, range: 0), 0.1, accuracy: 1e-12)
        XCTAssertEqual(GroundSampling.rangeSigma(15), 0.35, accuracy: 1e-12)
        XCTAssertGreaterThan(GroundSampling.sigma(pointSigma: 0.144, range: 12), 0.144)
        XCTAssertNil(GroundSampling.rangeWarning(range: 7.9))
        XCTAssertNotNil(GroundSampling.rangeWarning(range: 12))
    }

    func testGuidanceNamesDistanceAndActions() {
        XCTAssertNil(GroundSampling.approachText(distance: 4, reliable: true))
        XCTAssertNil(GroundSampling.approachText(distance: nil, reliable: true))
        let walk = GroundSampling.approachText(distance: 34, reliable: true) ?? ""
        XCTAssertTrue(walk.contains("34 m away"), walk)
        XCTAssertTrue(walk.contains("within ~5 m"), walk)
        XCTAssertTrue(GroundSampling.approachText(distance: 34, reliable: false)?.contains("GPS uncertain") == true)
        XCTAssertEqual(GroundSampling.noGroundText(distance: 34, farHit: 22), "Přijděte blíž k bodu a namiřte na zem.")
    }

    func testMapOpensOnUserThenSelectedPointThenSite() {
        let user = GeoPoint(latitude: 50.1, longitude: 14.39)
        let point = GeoPoint(latitude: 50.2, longitude: 14.4)
        XCTAssertEqual(MapInitialFocus.choose(user: user, selectedPoint: point), .user(user))
        XCTAssertEqual(MapInitialFocus.choose(user: nil, selectedPoint: point), .point(point))
        XCTAssertEqual(MapInitialFocus.choose(user: nil, selectedPoint: nil), .site)
    }
}

final class MapInitialFocusTests: XCTestCase {
    private let user = GeoPoint(latitude: 50.1, longitude: 14.4)
    private let point = GeoPoint(latitude: 49, longitude: 15)

    func testLateFirstFixOverridesSiteOrPointOnce() {
        for fallback in [MapInitialFocus.site, .point(point)] {
            var state = MapFocusState()
            XCTAssertTrue(state.shouldFocus(fallback))
            XCTAssertTrue(state.shouldFocus(.user(user)))
            XCTAssertFalse(state.shouldFocus(.user(point)))
            XCTAssertFalse(state.shouldFocus(.site))
            XCTAssertTrue(state.shouldFocus(.user(user), requested: true))
        }
    }

    func testManualPanPreventsLateFixButAllowsExplicitCenter() {
        var state = MapFocusState()
        state.userMovedMap = true
        XCTAssertFalse(state.shouldFocus(.user(user)))
        XCTAssertFalse(state.shouldFocus(.point(point)))
        XCTAssertTrue(state.shouldFocus(.user(user), requested: true))
    }

    func testInvalidCoordinatesAndStaleFixCannotClaimUserFocus() {
        XCTAssertEqual(MapInitialFocus.choose(user: GeoPoint(latitude: 91, longitude: 14), selectedPoint: point), .point(point))
        XCTAssertEqual(MapInitialFocus.choose(user: GeoPoint(latitude: .nan, longitude: 14), selectedPoint: nil), .site)
        XCTAssertTrue(MapInitialFocus.acceptsLocation(age: 1, accuracy: 4))
        for age in [-1.0, 15, .infinity, .nan] {
            XCTAssertFalse(MapInitialFocus.acceptsLocation(age: age, accuracy: 4))
        }
        XCTAssertTrue(MapInitialFocus.acceptsLocation(age: 1, accuracy: NearbyCache.maximumAccuracy))
        for accuracy in [-1.0, 0, NearbyCache.maximumAccuracy + 0.1, 1000, .infinity, .nan] {
            XCTAssertFalse(MapInitialFocus.acceptsLocation(age: 1, accuracy: accuracy))
        }
    }

    func testCoarseFirstFixLeavesAutomaticCenterAvailableForPreciseFix() {
        var state = MapFocusState()
        XCTAssertTrue(state.shouldFocus(.point(point)))
        for accuracy in [1000.0, 4] {
            let position = MapInitialFocus.acceptsLocation(age: 1, accuracy: accuracy) ? user : nil
            let focus = MapInitialFocus.choose(user: position, selectedPoint: point)
            XCTAssertEqual(state.shouldFocus(focus), accuracy == 4)
        }
        XCTAssertFalse(state.shouldFocus(.user(point)))
    }
}

final class GroundHitValidationTests: XCTestCase {
    func testFarHorizontalPlanesRemainUsableWithinFifteenMetres() {
        for range in [3.0, 8, 12, 15] {
            XCTAssertTrue(GroundSampling.acceptsHit(range: range, verticalOffset: -1.5))
        }
        XCTAssertGreaterThan(GroundSampling.sigma(pointSigma: 0.1, range: 12),
                             GroundSampling.sigma(pointSigma: 0.1, range: 3))
    }

    func testRejectedResultsLeaveFallbackAvailable() {
        let hits: [(range: Double, offset: Double)] = [(18, -1.5), (4, 0.2), (.nan, -1.5), (12, -1.5)]
        let accepted = hits.first { GroundSampling.acceptsHit(range: $0.range, verticalOffset: $0.offset) }
        XCTAssertEqual(accepted?.range, 12)
        for range in [-1.0, 15.01, .infinity, .nan] {
            XCTAssertFalse(GroundSampling.acceptsHit(range: range, verticalOffset: -1.5))
        }
        for height in [-0.3, 0, .infinity, .nan] {
            XCTAssertFalse(GroundSampling.acceptsHit(range: 5, verticalOffset: height))
        }
    }
}

final class SiteGPSProximityTests: XCTestCase {
    private let origin = UTM33(easting: 500000, northing: 5500000)

    func testThresholdAndRoundedDistance() {
        let site = SitePackage(origin: origin)
        for distance in [0.0, 1999, 2000] {
            let fix = UTM33(easting: origin.easting + distance, northing: origin.northing)
            XCTAssertNil(SiteGPSProximity.farDistance(site: site, fix: fix, accuracy: 10, age: 0))
        }
        let fix = UTM33(easting: origin.easting + 2249, northing: origin.northing)
        XCTAssertEqual(SiteGPSProximity.farDistance(site: site, fix: fix, accuracy: 50, age: 3), 2200)
        let justFar = UTM33(easting: origin.easting + 2001, northing: origin.northing)
        XCTAssertNotNil(SiteGPSProximity.farDistance(site: site, fix: justFar, accuracy: 10, age: 0))
    }

    func testMissingInaccurateStaleAndFutureFixesDoNotWarn() {
        let site = SitePackage(origin: origin)
        let fix = UTM33(easting: origin.easting + 30000, northing: origin.northing)
        let invalidAccuracies: [Double?] = [nil, -1, 0, 50.1, .infinity, .nan]
        for accuracy in invalidAccuracies {
            XCTAssertNil(SiteGPSProximity.farDistance(site: site, fix: fix, accuracy: accuracy, age: 0))
        }
        let invalidAges: [Double?] = [nil, -0.1, 3.1, .infinity, .nan]
        for age in invalidAges {
            XCTAssertNil(SiteGPSProximity.farDistance(site: site, fix: fix, accuracy: 10, age: age))
        }
        XCTAssertNil(SiteGPSProximity.farDistance(site: site, fix: nil, accuracy: 10, age: 0))
        XCTAssertNil(SiteGPSProximity.farDistance(site: site, fix: UTM33(easting: .nan, northing: 0), accuracy: 10, age: 0))
    }

    func testDistantGroundPointsWarnEvenWithANearOrigin() {
        // The origin is 1.5 km away, but the only ground point (the one a user would aim at) is 2.1 km away.
        let point = ControlPoint(id: "A", utm: UTM33(easting: origin.easting + 600, northing: origin.northing),
                                 sigma: 0.05, kind: .ground)
        let target = ControlPoint(id: "T", utm: UTM33(easting: origin.easting - 5000, northing: origin.northing),
                                  sigma: 1, kind: .distantTarget)
        let site = SitePackage(origin: origin, controlPoints: [point, target])
        let fix = UTM33(easting: origin.easting - 1500, northing: origin.northing)
        XCTAssertEqual(SiteGPSProximity.farDistance(site: site, fix: fix, accuracy: 5, age: 0), 2100)
        XCTAssertEqual(SiteGPSProximity.isFar(site: site, fix: fix, accuracy: 5, age: 0), true)
        // Standing next to the point is fine, and distant targets never count as the nearest ground point.
        let near = UTM33(easting: origin.easting + 500, northing: origin.northing)
        XCTAssertEqual(SiteGPSProximity.isFar(site: site, fix: near, accuracy: 5, age: 0), false)
        XCTAssertNil(SiteGPSProximity.farDistance(site: site, fix: near, accuracy: 5, age: 0))
    }

    func testUndecidableFixKeepsTheLastVerdict() {
        let site = SitePackage(origin: origin)
        let far = UTM33(easting: origin.easting + 3000, northing: origin.northing)
        XCTAssertNil(SiteGPSProximity.isFar(site: site, fix: far, accuracy: 5, age: 10))
        XCTAssertNil(SiteGPSProximity.isFar(site: site, fix: far, accuracy: 80, age: 0))
        XCTAssertNil(SiteGPSProximity.isFar(site: site, fix: nil, accuracy: 5, age: 0))
        XCTAssertEqual(SiteGPSProximity.isFar(site: site, fix: far, accuracy: 5, age: 0), true)
    }

    func testDistanceUsesBothAxesAndRelocatedOrigin() {
        let fix = UTM33(easting: origin.easting + 3000, northing: origin.northing + 4000)
        XCTAssertEqual(SiteGPSProximity.farDistance(site: SitePackage(origin: origin), fix: fix, accuracy: 10, age: 0), 5000)
        let placed = SitePackage(origin: origin, relocation: .init(dE: 3000, dN: 4000, rotationDeg: 0, pivot: origin))
        XCTAssertNil(SiteGPSProximity.farDistance(site: placed, fix: fix, accuracy: 10, age: 0))
        XCTAssertEqual(SiteGPSProximity.farDistance(site: placed, fix: origin, accuracy: 10, age: 0), 5000)
    }
}
