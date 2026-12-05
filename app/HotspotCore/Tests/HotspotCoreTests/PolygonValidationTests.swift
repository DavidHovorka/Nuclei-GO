import Foundation
@testable import HotspotCore
import XCTest

final class PolygonValidationTests: XCTestCase {
    private let frame = SiteFrame(origin: Projection.utm33(lat: 49, lon: 15))

    private func ring(_ points: [(Double, Double)]) -> [[Double]] {
        points.map { [15 + $0.0 * 0.0001, 49 + $0.1 * 0.0001] }
    }

    private func load(_ polygons: [[[[Double]]]]) throws -> [DoseLayer] {
        let value: [String: Any] = ["type": "FeatureCollection", "features": [
            ["type": "Feature", "properties": [:], "geometry": ["type": "MultiPolygon", "coordinates": polygons]]
        ]]
        return try GeoJSONLoader.loadIsolines(JSONSerialization.data(withJSONObject: value), frame: frame)
    }

    private var outer: [[Double]] { ring([(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]) }

    func testRejectsSelfIntersectionAndRepeatedInteriorVertex() {
        let bowTie = ring([(0, 0), (10, 10), (0, 10), (10, 0), (0, 0)])
        let touching = ring([(0, 0), (10, 0), (5, 5), (10, 10), (0, 10), (5, 5), (0, 0)])
        for boundary in [bowTie, touching, Array(bowTie.reversed())] {
            XCTAssertThrowsError(try load([[boundary]]))
        }
    }

    func testRejectsZeroAreaAndBacktrackingEdges() {
        let collinear = ring([(0, 0), (0, 5), (0, 10), (0, 0)])
        let reversal = ring([(0, 0), (10, 0), (5, 0), (10, 10), (0, 10), (0, 0)])
        let collapsed = ring([(0, 0), (0, 0), (0, 0), (0, 0)])
        for boundary in [collinear, reversal, collapsed] {
            XCTAssertThrowsError(try load([[boundary]]))
        }
    }

    func testRejectsHolesOutsideCrossingOrTouchingShell() {
        let outside = ring([(11, 1), (12, 1), (12, 2), (11, 1)])
        let crossing = ring([(9, 1), (11, 1), (11, 3), (9, 1)])
        let touching = ring([(0, 0), (2, 1), (1, 2), (0, 0)])
        for hole in [outside, crossing, touching] {
            XCTAssertThrowsError(try load([[outer, hole]]))
        }
    }

    func testRejectsOverlappingAndNestedHoles() {
        let first = ring([(1, 1), (6, 1), (6, 6), (1, 6), (1, 1)])
        let overlapping = ring([(5, 5), (8, 5), (8, 8), (5, 8), (5, 5)])
        let nested = ring([(2, 2), (3, 2), (3, 3), (2, 2)])
        XCTAssertThrowsError(try load([[outer, first, overlapping]]))
        XCTAssertThrowsError(try load([[outer, first, nested]]))
    }

    func testAcceptsConcavitySeparateHolesAndEitherWinding() throws {
        let shell = ring([(0, 0), (10, 0), (10, 4), (5, 4), (5, 10), (0, 10), (0, 0)])
        let first = ring([(1, 1), (2, 1), (2, 2), (1, 1)])
        let second = ring([(1, 6), (2, 6), (2, 7), (1, 6)])
        for boundaries in [[shell, first, second], [Array(shell.reversed()), Array(first.reversed()), second]] {
            XCTAssertEqual(try load([boundaries]).first?.polygons.first?.count, 3)
        }
    }

    func testAcceptsAdjacentDuplicateCoordinatesWithoutChangingStoredRing() throws {
        var boundary = outer
        boundary.insert(boundary[1], at: 1)
        XCTAssertEqual(try load([[boundary]]).first?.polygons.first?.first?.count, boundary.count)
    }

    func testRejectsOverlappingMultiPolygonInteriors() {
        let crossing = ring([(5, 5), (15, 5), (15, 15), (5, 15), (5, 5)])
        let enclosed = ring([(2, 2), (3, 2), (3, 3), (2, 2)])
        let sharedEdge = ring([(10, 0), (12, 0), (12, 10), (10, 10), (10, 0)])
        for second in [crossing, enclosed, sharedEdge, outer] {
            XCTAssertThrowsError(try load([[outer], [second]]))
        }
    }

    func testAcceptsPointTouchingComponentsAndIslandInsideHole() throws {
        let touching = ring([(10, 10), (12, 10), (12, 12), (10, 10)])
        XCTAssertEqual(try load([[outer], [touching]]).first?.polygons.count, 2)
        let hole = ring([(1, 1), (9, 1), (9, 9), (1, 9), (1, 1)])
        let island = ring([(3, 3), (4, 3), (4, 4), (3, 3)])
        XCTAssertEqual(try load([[outer, hole], [island]]).first?.polygons.count, 2)
    }

    func testRejectsOverlapWhenAllVerticesLieOnOtherBoundary() {
        let square = [(0.0, 0.0), (10, 0), (10, 10), (0, 10), (0, 0)].map { EN(e: $0.0, n: $0.1) }
        let diamond = [(5.0, 0.0), (10, 5), (5, 10), (0, 5), (5, 0)].map { EN(e: $0.0, n: $0.1) }
        for polygons in [[[square], [diamond]], [[diamond], [square]]] {
            XCTAssertThrowsError(try PolygonValidation.validate(polygons))
        }
    }

    func testRejectsOverlapThroughAnotherComponentsVertices() {
        let notched = [(0.0, 0.0), (10, 0), (10, 10), (8, 10), (8, 4), (6, 4),
                       (6, 10), (4, 10), (4, 4), (2, 4), (2, 10), (0, 10), (0, 0)]
            .map { EN(e: $0.0, n: $0.1) }
        let crossing = [(-1.0, 4.0), (11, 4), (11, 12), (-1, 12), (-1, 4)]
            .map { EN(e: $0.0, n: $0.1) }
        XCTAssertThrowsError(try PolygonValidation.validate([[notched], [crossing]]))
    }

    func testAcceptsVertexTouchingAnExteriorEdge() throws {
        let square = [(0.0, 0.0), (10, 0), (10, 10), (0, 10), (0, 0)].map { EN(e: $0.0, n: $0.1) }
        let triangle = [(10.0, 5.0), (12, 4), (12, 6), (10, 5)].map { EN(e: $0.0, n: $0.1) }
        try PolygonValidation.validate([[square], [triangle]])
    }

    func testRejectsVertexBudgetBeforeTopologyWork() throws {
        let count = 4000
        var boundary: [[Double]] = (0..<count).map { index in
            let angle = Double(index) * 2 * .pi / Double(count)
            return [15 + cos(angle) * 0.001, 49 + sin(angle) * 0.001]
        }
        boundary.append(boundary[0])
        XCTAssertThrowsError(try load([[boundary]]))
    }

    func testVertexBudgetIncludesClosureAndAllFeatures() throws {
        var exactBudget = outer
        exactBudget.insert(contentsOf: Array(repeating: outer[0], count: GeoJSONLoader.maximumVertices - outer.count), at: 0)
        XCTAssertEqual(try load([[exactBudget]]).first?.polygons.first?.first?.count, GeoJSONLoader.maximumVertices)
        let feature: [String: Any] = ["type": "Feature", "properties": [:],
                                      "geometry": ["type": "Polygon", "coordinates": [exactBudget]]]
        let single = try JSONSerialization.data(withJSONObject: ["type": "FeatureCollection", "features": [feature]])
        XCTAssertEqual(try GeoJSONLoader.loadIsolines(single, frame: frame).count, 1)
        let multiple = try JSONSerialization.data(withJSONObject: ["type": "FeatureCollection", "features": [feature, feature]])
        XCTAssertThrowsError(try GeoJSONLoader.loadIsolines(multiple, frame: frame))
    }
}
