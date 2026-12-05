import Foundation
import HotspotCore

public enum OverlayGeometry {
    public static func warningRadius(_ requested: Double) -> Double? {
        guard requested.isFinite, requested >= 0 else { return nil }
        let rounded = ceil(max(0.05, requested) * 4) / 4
        return rounded.isFinite ? rounded : nil
    }

    public static func boundaryBand(rings: [[EN]], radius: Double) -> [EN] {
        guard radius.isFinite, radius > 0 else { return [] }
        var vertices: [EN] = []
        for ring in rings {
            for (start, end) in zip(ring, ring.dropFirst()) {
                let length = hypot(end.e - start.e, end.n - start.n)
                guard length.isFinite, length > 0 else { continue }
                let east = -(end.n - start.n) / length * radius
                let north = (end.e - start.e) / length * radius
                let first = EN(e: start.e + east, n: start.n + north)
                let second = EN(e: start.e - east, n: start.n - north)
                let third = EN(e: end.e + east, n: end.n + north)
                let fourth = EN(e: end.e - east, n: end.n - north)
                vertices += [first, second, third, second, fourth, third]
            }
            for point in ring {
                let first = EN(e: point.e - radius, n: point.n - radius)
                let second = EN(e: point.e + radius, n: point.n - radius)
                let third = EN(e: point.e - radius, n: point.n + radius)
                let fourth = EN(e: point.e + radius, n: point.n + radius)
                vertices += [first, second, third, second, fourth, third]
            }
        }
        return vertices
    }

    public static func uncertaintyRadius(boundaries: [EN], userAR: ARPlanar, target: Alignment,
                                         shown: Alignment, sigmaPosition: Double, sigmaTheta: Double) -> Double {
        let userMap = target.toMap(userAR)
        let distance = boundaries.map { hypot($0.e - userMap.e, $0.n - userMap.n) }.max() ?? 0
        let lag = boundaries.map { point in
            let expected = target.toAR(point)
            let rendered = shown.toAR(point)
            return hypot(expected.x - rendered.x, expected.y - rendered.y)
        }.max() ?? 0
        guard lag.isFinite else { return .infinity }
        return SafetyMargin.radius(distance: distance, sigmaPos: sigmaPosition, sigmaTheta: sigmaTheta) + lag
    }

    public static func uncertaintyRadius(boundaries: [EN], filter: GeoAlignFilter, shown: Alignment, k: Double = 2) -> Double {
        guard filter.isInitialized, k.isFinite, k >= 0 else { return .infinity }
        if boundaries.isEmpty { return k * filter.sigmaPos }
        let target = filter.alignment
        let margin = boundaries.map { point in
            let expected = target.toAR(point)
            let rendered = shown.toAR(point)
            let lag = hypot(expected.x - rendered.x, expected.y - rendered.y)
            return k * filter.positionSigma(atMap: point) + lag
        }.max() ?? 0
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
