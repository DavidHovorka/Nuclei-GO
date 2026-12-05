import Foundation
import HotspotCore

public enum OverlayGeometry {
    public static func warningRadius(_ requested: Double) -> Double? {
        guard requested.isFinite, requested >= 0 else { return nil }
        let rounded = ceil(max(0.05, requested) * 4) / 4
        return rounded.isFinite ? rounded : nil
    }

    public static func boundaryBand(rings: [[EN]], radius: Double) -> [EN] {
        WarningBand(rings: rings).vertices(radius: radius)
    }

    public static func uncertaintyRadius(boundaries: [EN], userAR: ARPlanar, target: Alignment,
                                         shown: Alignment, sigmaPosition: Double, sigmaTheta: Double) -> Double {
        let userMap = target.toMap(userAR)
        var distance = 0.0
        var lag = 0.0
        for point in boundaries {
            distance = max(distance, hypot(point.e - userMap.e, point.n - userMap.n))
            let expected = target.toAR(point)
            let rendered = shown.toAR(point)
            let offset = hypot(expected.x - rendered.x, expected.y - rendered.y)
            guard offset.isFinite else { return .infinity }
            lag = max(lag, offset)
        }
        guard lag.isFinite else { return .infinity }
        return SafetyMargin.radius(distance: distance, sigmaPos: sigmaPosition, sigmaTheta: sigmaTheta) + lag
    }

    public static func uncertaintyRadius(boundaries: [EN], filter: GeoAlignFilter, shown: Alignment, k: Double = 2) -> Double {
        guard filter.isInitialized, k.isFinite, k >= 0 else { return .infinity }
        if boundaries.isEmpty { return k * filter.sigmaPos }
        let target = filter.alignment
        var margin = 0.0
        for point in boundaries {
            let expected = target.toAR(point)
            let rendered = shown.toAR(point)
            let lag = hypot(expected.x - rendered.x, expected.y - rendered.y)
            let radius = k * filter.positionSigma(atMap: point) + lag
            guard radius.isFinite else { return .infinity }
            margin = max(margin, radius)
        }
        return margin.isFinite ? margin : .infinity
    }

    private struct Edge {
        let start: EN
        let end: EN
        func east(at north: Double) -> Double {
            start.e + (end.e - start.e) * (north - start.n) / (end.n - start.n)
        }
    }

    public static func triangles(rings: [[EN]]) -> [EN] {
        let edges = rings.flatMap { ring in
            zip(ring, ring.dropFirst()).compactMap { start, end -> Edge? in
                guard start.n != end.n else { return nil }
                return Edge(start: start, end: end)
            }
        }
        let levels = Array(Set(rings.flatMap { $0.map(\.n) })).sorted()
        var vertices: [EN] = []
        for (lower, upper) in zip(levels, levels.dropFirst()) {
            let active = edges.filter { min($0.start.n, $0.end.n) <= lower && max($0.start.n, $0.end.n) >= upper }
                .sorted {
                    let first = $0.east(at: lower) / 2 + $0.east(at: upper) / 2
                    let second = $1.east(at: lower) / 2 + $1.east(at: upper) / 2
                    if first != second { return first < second }
                    return $0.east(at: upper) < $1.east(at: upper)
                }
            guard active.count.isMultiple(of: 2) else { return [] }
            for index in stride(from: 0, to: active.count, by: 2) {
                let left = active[index]
                let right = active[index + 1]
                let bottomLeft = EN(e: left.east(at: lower), n: lower)
                let bottomRight = EN(e: right.east(at: lower), n: lower)
                let topLeft = EN(e: left.east(at: upper), n: upper)
                let topRight = EN(e: right.east(at: upper), n: upper)
                vertices += [bottomLeft, bottomRight, topLeft, bottomRight, topRight, topLeft]
            }
        }
        return vertices
    }
}

/// Radius-independent warning band geometry. Each vertex is stored as a boundary point plus a unit offset, so a new
/// warning radius only rescales the offsets: the triangle layout, vertex count and mesh resource stay the same.
public struct WarningBand: Equatable, Sendable {
    public let bases: [EN]
    public let offsets: [EN]

    public init(rings: [[EN]]) {
        var bases: [EN] = []
        var offsets: [EN] = []
        func add(_ points: [(EN, EN)]) {
            for (base, offset) in points {
                bases.append(base)
                offsets.append(offset)
            }
        }
        for ring in rings {
            for (start, end) in zip(ring, ring.dropFirst()) {
                let length = hypot(end.e - start.e, end.n - start.n)
                guard length.isFinite, length > 0 else { continue }
                let normal = EN(e: -(end.n - start.n) / length, n: (end.e - start.e) / length)
                let opposite = EN(e: -normal.e, n: -normal.n)
                add([(start, normal), (start, opposite), (end, normal), (start, opposite), (end, opposite), (end, normal)])
            }
            for point in ring {
                let first = EN(e: -1, n: -1)
                let second = EN(e: 1, n: -1)
                let third = EN(e: -1, n: 1)
                let fourth = EN(e: 1, n: 1)
                add([(point, first), (point, second), (point, third), (point, second), (point, fourth), (point, third)])
            }
        }
        self.bases = bases
        self.offsets = offsets
    }

    public var count: Int { bases.count }

    /// Triangle vertices (three per triangle) for `radius`; empty for a non-finite or non-positive radius.
    public func vertices(radius: Double) -> [EN] {
        guard radius.isFinite, radius > 0 else { return [] }
        return zip(bases, offsets).map { base, offset in EN(e: base.e + offset.e * radius, n: base.n + offset.n * radius) }
    }
}
