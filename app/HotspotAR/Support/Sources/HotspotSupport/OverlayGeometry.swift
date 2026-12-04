import Foundation
import HotspotCore

public enum OverlayGeometry {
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
            let middle = (lower + upper) / 2
            let active = edges.filter { min($0.start.n, $0.end.n) < middle && max($0.start.n, $0.end.n) > middle }
                .sorted { $0.east(at: middle) < $1.east(at: middle) }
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
