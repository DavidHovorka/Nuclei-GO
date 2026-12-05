import Foundation

public enum PolygonValidation {
    private enum Location { case inside, outside, boundary }

    private struct Edge {
        let start: EN
        let end: EN
    }

    public static func validate(_ polygons: [[[EN]]]) throws {
        guard !polygons.isEmpty else { throw CoreError.invalidGeoJSON }
        let normalized = try polygons.map { polygon in
            guard !polygon.isEmpty else { throw CoreError.invalidGeoJSON }
            let rings = try polygon.map(validRing)
            for holeIndex in rings.indices.dropFirst() {
                let hole = rings[holeIndex]
                guard locate(hole[0], in: rings[0]) == .inside,
                      !intersects(hole, rings[0]) else { throw CoreError.invalidGeoJSON }
                for otherIndex in 1..<holeIndex {
                    let other = rings[otherIndex]
                    guard !intersects(hole, other), locate(hole[0], in: other) == .outside,
                          locate(other[0], in: hole) == .outside else { throw CoreError.invalidGeoJSON }
                }
            }
            return rings
        }
        for firstIndex in normalized.indices {
            let first = normalized[firstIndex]
            for secondIndex in normalized.indices.dropFirst(firstIndex + 1) {
                let second = normalized[secondIndex]
                for firstRing in first {
                    for secondRing in second {
                        guard !intersects(firstRing, secondRing, allowingPointContact: true) else {
                            throw CoreError.invalidGeoJSON
                        }
                    }
                }
                guard !boundaryEntersInterior(first, of: second),
                      !boundaryEntersInterior(second, of: first) else {
                    throw CoreError.invalidGeoJSON
                }
            }
        }
    }

    private static func validRing(_ ring: [EN]) throws -> [EN] {
        var points: [EN] = []
        for point in ring where point != points.last { points.append(point) }
        guard points.count >= 4, points.first == points.last else { throw CoreError.invalidGeoJSON }
        let origin = points[0]
        let area = zip(points, points.dropFirst()).reduce(0.0) { total, pair in
            total + turn(origin, pair.0, pair.1)
        }
        guard area.isFinite, area != 0 else { throw CoreError.invalidGeoJSON }
        let segments = edges(points)
        for index in segments.indices {
            let current = segments[index]
            let next = segments[(index + 1) % segments.count]
            if turn(current.start, current.end, next.end) == 0 {
                let direction = (current.end.e - current.start.e) * (next.end.e - next.start.e)
                    + (current.end.n - current.start.n) * (next.end.n - next.start.n)
                guard direction >= 0 else { throw CoreError.invalidGeoJSON }
            }
            for otherIndex in segments.indices.dropFirst(index + 1) {
                if otherIndex == index + 1 || (index == 0 && otherIndex == segments.count - 1) { continue }
                guard !intersects(current, segments[otherIndex]) else { throw CoreError.invalidGeoJSON }
            }
        }
        return points
    }

    private static func edges(_ ring: [EN]) -> [Edge] {
        zip(ring, ring.dropFirst()).map { Edge(start: $0.0, end: $0.1) }
    }

    private static func turn(_ first: EN, _ second: EN, _ third: EN) -> Double {
        (second.e - first.e) * (third.n - first.n) - (second.n - first.n) * (third.e - first.e)
    }

    private static func onSegment(_ point: EN, _ edge: Edge) -> Bool {
        turn(edge.start, edge.end, point) == 0
            && point.e >= min(edge.start.e, edge.end.e) && point.e <= max(edge.start.e, edge.end.e)
            && point.n >= min(edge.start.n, edge.end.n) && point.n <= max(edge.start.n, edge.end.n)
    }

    private static func intersects(_ first: [EN], _ second: [EN], allowingPointContact: Bool = false) -> Bool {
        let secondEdges = edges(second)
        return edges(first).contains { edge in
            secondEdges.contains { intersects(edge, $0, allowingPointContact: allowingPointContact) }
        }
    }

    private static func intersects(_ first: Edge, _ second: Edge, allowingPointContact: Bool = false) -> Bool {
        guard max(min(first.start.e, first.end.e), min(second.start.e, second.end.e))
                <= min(max(first.start.e, first.end.e), max(second.start.e, second.end.e)),
              max(min(first.start.n, first.end.n), min(second.start.n, second.end.n))
                <= min(max(first.start.n, first.end.n), max(second.start.n, second.end.n)) else { return false }
        let firstStart = turn(first.start, first.end, second.start)
        let firstEnd = turn(first.start, first.end, second.end)
        let secondStart = turn(second.start, second.end, first.start)
        let secondEnd = turn(second.start, second.end, first.end)
        let crossesFirst = (firstStart < 0 && firstEnd > 0) || (firstStart > 0 && firstEnd < 0)
        let crossesSecond = (secondStart < 0 && secondEnd > 0) || (secondStart > 0 && secondEnd < 0)
        if crossesFirst && crossesSecond { return true }
        if allowingPointContact {
            guard firstStart == 0, firstEnd == 0 else { return false }
            let useEast = abs(first.end.e - first.start.e) >= abs(first.end.n - first.start.n)
            let firstLow = useEast ? min(first.start.e, first.end.e) : min(first.start.n, first.end.n)
            let firstHigh = useEast ? max(first.start.e, first.end.e) : max(first.start.n, first.end.n)
            let secondLow = useEast ? min(second.start.e, second.end.e) : min(second.start.n, second.end.n)
            let secondHigh = useEast ? max(second.start.e, second.end.e) : max(second.start.n, second.end.n)
            return max(firstLow, secondLow) < min(firstHigh, secondHigh)
        }
        return onSegment(second.start, first) || onSegment(second.end, first)
            || onSegment(first.start, second) || onSegment(first.end, second)
    }

    private static func locate(_ point: EN, in ring: [EN]) -> Location {
        var inside = false
        for edge in edges(ring) {
            if onSegment(point, edge) { return .boundary }
            let start = edge.start
            let end = edge.end
            if (start.n > point.n) != (end.n > point.n),
               point.e < start.e + (end.e - start.e) * (point.n - start.n) / (end.n - start.n) {
                inside.toggle()
            }
        }
        return inside ? .inside : .outside
    }

    private static func contains(_ point: EN, polygon: [[EN]]) -> Bool {
        locate(point, in: polygon[0]) == .inside
            && polygon.dropFirst().allSatisfy { locate(point, in: $0) == .outside }
    }

    private static func boundaryEntersInterior(_ polygon: [[EN]], of other: [[EN]]) -> Bool {
        let otherVertices = other.flatMap { $0.dropLast() }
        for ring in polygon {
            for edge in edges(ring) {
                if contains(edge.start, polygon: other) { return true }
                let useEast = abs(edge.end.e - edge.start.e) >= abs(edge.end.n - edge.start.n)
                let contacts = ([edge.start, edge.end] + otherVertices.filter { onSegment($0, edge) }).sorted {
                    useEast ? $0.e < $1.e : $0.n < $1.n
                }
                for (start, end) in zip(contacts, contacts.dropFirst()) where start != end {
                    let midpoint = EN(e: start.e + (end.e - start.e) / 2,
                                      n: start.n + (end.n - start.n) / 2)
                    if contains(midpoint, polygon: other) { return true }
                }
            }
        }
        return false
    }
}
