import XCTest
import HotspotCore

final class CalibrationSelectionTests: XCTestCase {
    private let origin = UTM33(easting: 500000, northing: 5540000)

    private func point(_ id: String, east: Double, kind: ControlPoint.Kind = .ground) -> ControlPoint {
        ControlPoint(id: id, utm: UTM33(easting: origin.easting + east, northing: origin.northing), sigma: 0.1, kind: kind)
    }

    func testRanksNearbyAndSeparatesFarRetainedAndSightPoints() {
        let site = SitePackage(origin: origin, controlPoints: [point("far", east: 2000), point("edge", east: 50),
            point("near", east: 5), point("sampled", east: 3000), point("excluded", east: 4000),
            point("sight", east: 100, kind: .distantTarget)])
        let result = CalibrationSelection(site: site, position: origin, accuracy: 5, age: 1, retainedIDs: ["sampled", "excluded"])
        XCTAssertEqual(result.quality, .usable)
        XCTAssertEqual(result.nearby.map(\.id), ["near", "edge"])
        XCTAssertEqual(result.retained.map(\.id), ["sampled", "excluded"])
        XCTAssertEqual(result.other.map(\.id), ["far"])
        XCTAssertEqual(NearbySelection.displayRadius, 50)
    }

    func testAllGroundPointsStayVisibleBeyondCaptureAndNearbyRanges() {
        let site = SitePackage(origin: origin, controlPoints: [point("far", east: 120), point("walk", east: 20),
            point("near", east: 5), point("sampled", east: 200), point("excluded", east: 300),
            point("sight", east: 100, kind: .distantTarget)])
        let result = CalibrationSelection(site: site, position: origin, accuracy: 5, age: 1, retainedIDs: ["sampled", "excluded"])
        XCTAssertEqual(result.visible.map(\.id), ["near", "walk", "far", "sampled", "excluded"])
        XCTAssertEqual(result.recommendedID, "near")
        XCTAssertEqual(Set(result.visible.map(\.id)).count, result.visible.count)
        XCTAssertEqual(GroundSampling.maximumRange, 15)
        XCTAssertFalse(GroundSampling.acceptsHit(range: 15.1, verticalOffset: -1))
    }

    func testRecommendationNeverHidesAlternativesOrRecommendsRetainedPoints() {
        let site = SitePackage(origin: origin, controlPoints: [point("sampled", east: 1), point("a", east: 60), point("b", east: 60)])
        let result = CalibrationSelection(site: site, position: origin, accuracy: 5, age: 1, retainedIDs: ["sampled"])
        XCTAssertEqual(result.recommendedID, "a", "The nearest unsampled point can be outside 50 m")
        XCTAssertEqual(Set(result.visible.map(\.id)), ["a", "b", "sampled"])
        let complete = CalibrationSelection(site: site, position: origin, accuracy: 5, age: 1, retainedIDs: ["sampled", "a", "b"])
        XCTAssertNil(complete.recommendedID)
        XCTAssertEqual(complete.visible.count, 3)
    }

    func testUncertainGPSAllowsEveryUnsampledPointInManualSelection() {
        let site = SitePackage(origin: origin, controlPoints: [point("far", east: 2000), point("near", east: 5)])
        for (position, accuracy, age, expected) in [
            (nil, nil, nil, CalibrationSelection.GPSQuality.missing),
            (origin, 5.0, 15.0, .stale), (origin, 31.0, 1.0, .inaccurate),
            (origin, -1.0, 1.0, .inaccurate), (origin, Double.nan, 1.0, .inaccurate),
            (origin, 5.0, -1.0, .stale)
        ] {
            let result = CalibrationSelection(site: site, position: position, accuracy: accuracy, age: age, retainedIDs: [])
            XCTAssertEqual(result.quality, expected)
            XCTAssertTrue(result.nearby.isEmpty)
            XCTAssertEqual(Set(result.other.map(\.id)), ["near", "far"])
            XCTAssertEqual(Set(result.visible.map(\.id)), ["near", "far"])
            XCTAssertNil(result.recommendedID)
        }
    }

    func testRelocationAndRadiusUseExactDistanceBeforeDisplayRounding() {
        let site = SitePackage(origin: origin, controlPoints: [point("near", east: 0), point("outside", east: 50.1)],
            relocation: SitePackage.Relocation(dE: 2000, dN: 0, rotationDeg: 90, pivot: origin))
        let result = CalibrationSelection(site: site, position: UTM33(easting: 502000, northing: 5540000),
            accuracy: 5, age: 1, retainedIDs: [])
        XCTAssertEqual(result.nearby.map(\.id), ["near"])
        XCTAssertEqual(result.other.map(\.id), ["outside"])
        XCTAssertEqual(result.other.first?.distance, 50)
    }

    func testStableSnapshotsIgnoreSubmetreDisplayJitter() {
        let site = SitePackage(origin: origin, controlPoints: [point("near", east: 10)])
        let first = CalibrationSelection(site: site, position: origin, accuracy: 5, age: 1, retainedIDs: [])
        let second = CalibrationSelection(site: site, position: UTM33(easting: origin.easting + 0.1, northing: origin.northing),
            accuracy: 5.1, age: 2, retainedIDs: [])
        XCTAssertEqual(first, second)
    }

    func testDisplayQuantizationAndNonfiniteValues() {
        XCTAssertEqual(DisplayValue.rounded(1.21), DisplayValue.rounded(1.24))
        XCTAssertNotEqual(DisplayValue.rounded(1.21), DisplayValue.rounded(1.29))
        XCTAssertEqual(DisplayValue.rounded(.nan), .infinity)
        XCTAssertEqual(DisplayValue.rounded(-.infinity), .infinity)
        XCTAssertEqual(DisplayValue.rounded(1, step: 0), .infinity)
    }

    func testRetainedPointsStayVisibleWithoutGPSAndStaleFixKeepsUncertainDistances() {
        let site = SitePackage(origin: origin, controlPoints: [point("b", east: 900), point("a", east: 3), point("sampled", east: 2000)])
        let missing = CalibrationSelection(site: site, position: nil, accuracy: nil, age: nil, retainedIDs: ["sampled"])
        XCTAssertEqual(missing.retained.map(\.id), ["sampled"])
        XCTAssertNil(missing.retained.first?.distance)
        XCTAssertEqual(missing.other.map(\.id), ["a", "b"], "Without a position the order falls back to the identifier")
        let stale = CalibrationSelection(site: site, position: origin, accuracy: 4, age: 60, retainedIDs: [])
        XCTAssertEqual(stale.quality, .stale)
        XCTAssertTrue(stale.nearby.isEmpty)
        XCTAssertEqual(stale.other.map(\.id), ["a", "b", "sampled"])
        XCTAssertEqual(stale.other.first?.distance, 3)
        XCTAssertEqual(stale.accuracy, 4)
    }

    func testNonfinitePositionIsTreatedAsMissing() {
        let site = SitePackage(origin: origin, controlPoints: [point("a", east: 3)])
        let result = CalibrationSelection(site: site, position: UTM33(easting: .nan, northing: origin.northing),
            accuracy: 5, age: 1, retainedIDs: [])
        XCTAssertEqual(result.quality, .missing)
        XCTAssertNil(result.other.first?.distance)
    }

    func testManyPointsKeepNearbyListShortAndOrdered() {
        let points = (0..<5000).map { index in point("P\(index)", east: Double(index)) }
        let site = SitePackage(origin: origin, controlPoints: points.reversed())
        let result = CalibrationSelection(site: site, position: origin, accuracy: 3, age: 0, retainedIDs: ["P4999"])
        XCTAssertEqual(result.nearby.count, 51)
        XCTAssertEqual(result.nearby.first?.id, "P0")
        XCTAssertEqual(result.nearby.last?.id, "P50")
        XCTAssertEqual(result.other.count, 5000 - 51 - 1)
        XCTAssertEqual(result.other.first?.id, "P51")
        XCTAssertEqual(result.retained.map(\.id), ["P4999"])
        XCTAssertEqual(result.visible.count, 5000, "The scrolling list must not truncate far points")
        XCTAssertEqual(Set(result.visible.map(\.id)).count, 5000)
    }

    func testOriginSeparatesSyntheticRegistryMapAndImportedPoints() {
        let utm = origin
        func classify(_ note: String?, synthetic: Bool = false, source: String? = nil) -> ControlPointOrigin {
            ControlPointOrigin(point: ControlPoint(id: "X", utm: utm, sigma: 0.1, kind: .ground, note: note),
                               siteIsSynthetic: synthetic, source: source)
        }
        XCTAssertEqual(classify(SitePackage.pickedPointNote, synthetic: true), .mapPicked)
        XCTAssertEqual(classify(SitePackage.registryNotePrefix + "ČÚZK BodovaPole ZhB: stone", synthetic: true),
                       .registry("ČÚZK BodovaPole ZhB"))
        XCTAssertEqual(classify(SitePackage.registryNotePrefix + "OpenStreetMap: survey point"), .openStreetMap)
        XCTAssertEqual(classify("taped corner", synthetic: true), .synthetic)
        XCTAssertEqual(classify(nil, source: "GNSS RTK survey"), .imported("GNSS RTK survey"))
        XCTAssertEqual(classify(nil, source: ""), .imported(nil))
        XCTAssertNotEqual(ControlPointOrigin.synthetic.label, ControlPointOrigin.imported(nil).label)
    }

    private func registryPoint(_ id: String, east: Double, source: String) -> ControlPoint {
        ControlPoint(id: id, utm: UTM33(easting: origin.easting + east, northing: origin.northing),
                     sigma: source == "OpenStreetMap" ? 3 : 0.1, kind: .ground,
                     note: SitePackage.registryNotePrefix + source + ": mark")
    }

    func testRegistryPointsPrecedeNearerOSMIncludingAcrossTheNearbyRadius() {
        let osm = registryPoint("lamp", east: 1, source: "OpenStreetMap")
        let registry = registryPoint("mark", east: 100, source: "ČÚZK BodovaPole ZhB")
        let site = SitePackage(origin: origin, controlPoints: [osm, point("manual", east: 2), registry])
        let result = CalibrationSelection(site: site, position: origin, accuracy: 5, age: 1, retainedIDs: [])
        XCTAssertEqual(result.visible.map(\.id), ["mark", "manual", "lamp"])
        XCTAssertEqual(result.recommendedID, "mark")
        XCTAssertTrue(result.hasRegistryPoints)
        XCTAssertEqual(result.nearby.map(\.id), ["manual", "lamp"])
        XCTAssertEqual(result.other.map(\.id), ["mark"])
    }

    func testOSMIsNotRecommendedWhenEveryRegistryPointIsRetained() {
        let site = SitePackage(origin: origin, controlPoints: [
            registryPoint("lamp", east: 1, source: "OpenStreetMap"),
            registryPoint("mark", east: 10, source: "ČÚZK BodovaPole PPBP")
        ])
        let result = CalibrationSelection(site: site, position: origin, accuracy: 5, age: 1, retainedIDs: ["mark"])
        XCTAssertEqual(result.visible.map(\.id), ["mark", "lamp"])
        XCTAssertEqual(result.retained.map(\.id), ["mark"])
        XCTAssertNil(result.recommendedID)
    }

    func testOSMStaysAvailableAndCanBeRecommendedWithoutRegistryPoints() {
        let site = SitePackage(origin: origin, controlPoints: [registryPoint("lamp", east: 2, source: "OpenStreetMap")])
        let result = CalibrationSelection(site: site, position: origin, accuracy: 5, age: 1, retainedIDs: [])
        XCTAssertEqual(result.recommendedID, "lamp")
        XCTAssertEqual(result.visible.first?.origin, .openStreetMap)
        XCTAssertFalse(result.hasRegistryPoints)
    }

    func testRegistryOrderingWithoutGPSAndWithStaleGPSNeverRecommends() {
        let site = SitePackage(origin: origin, controlPoints: [
            registryPoint("a-lamp", east: 1, source: "OpenStreetMap"),
            registryPoint("z-mark", east: 10, source: "ČÚZK BodovaPole ZPBP")
        ])
        let positions: [UTM33?] = [nil, origin]
        for position in positions {
            let result = CalibrationSelection(site: site, position: position, accuracy: 5, age: 60, retainedIDs: [])
            XCTAssertEqual(result.visible.map(\.id), ["z-mark", "a-lamp"])
            XCTAssertNil(result.recommendedID)
        }
    }

    func testPipelineIdentifiersRetainTheirSourceWithoutCardMetadata() {
        let site = SitePackage(origin: origin, controlPoints: [point("OSM-N1", east: 1), point("ZhB-539", east: 80)])
        let result = CalibrationSelection(site: site, position: origin, accuracy: 5, age: 1, retainedIDs: [])
        XCTAssertEqual(result.visible.map(\.id), ["ZhB-539", "OSM-N1"])
        XCTAssertEqual(result.recommendedID, "ZhB-539")
        let synthetic = ControlPointOrigin(point: point("ZhB-539", east: 80), siteIsSynthetic: true, source: nil)
        XCTAssertEqual(synthetic, .synthetic)
    }

    func testRoundedUpNeverShrinksMargin() {
        XCTAssertEqual(DisplayValue.roundedUp(1.21), 1.3, accuracy: 1e-12)
        XCTAssertEqual(DisplayValue.roundedUp(0.3), 0.3, accuracy: 1e-12)
        XCTAssertEqual(DisplayValue.roundedUp(0.1 + 0.2), 0.3, accuracy: 1e-12)
        XCTAssertEqual(DisplayValue.roundedUp(1.2, step: 0.1), DisplayValue.roundedUp(1.2000000001))
        for value in stride(from: 0.0, to: 5, by: 0.037) {
            XCTAssertGreaterThanOrEqual(DisplayValue.roundedUp(value) + 1e-9, value)
        }
        XCTAssertEqual(DisplayValue.roundedUp(.nan), .infinity)
        XCTAssertEqual(DisplayValue.roundedUp(2, step: -1), .infinity)
    }
}
