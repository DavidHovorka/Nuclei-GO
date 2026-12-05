import Foundation

/// One translucent vertical wall: the boundary of one contour level of a nuclide (or of a dose group), drawn in AR
/// so the user sees at a glance where not to walk.
public struct WallPlan: Equatable, Sendable {
    /// Stable key for toggles and the chosen level: "nuclide|<batch>|<nuclide>" or "dose|<import group>".
    public let key: String
    /// Nuclide name, or nil for a dose wall.
    public let nuclide: String?
    /// Short text above the wall: the nuclide, or the dose level ("≥ 10 µSv/h").
    public let title: String
    /// Layer whose polygons form the wall.
    public let layerIndex: Int
    public let level: Double?
    /// Unit of `level` and `levels` ("counts/s" for nuclides, "µSv/h" for dose).
    public let unit: String
    /// Levels with contour geometry the wall can be built from, lowest first.
    public let levels: [Double]
    /// Simplified closed rings per polygon (outer ring first, holes after), used for the mesh.
    public let rings: [[[EN]]]
    /// Original polygons, used for the inside test so simplification never moves the warning boundary.
    public let polygons: [[[EN]]]
    /// Found nuclides start with walls on; dose walls and absent nuclides start off.
    public let defaultVisible: Bool

    /// Wall segments of the mesh (one quad each).
    public var segmentCount: Int {
        rings.reduce(0) { total, polygon in total + polygon.reduce(0) { $0 + max(0, $1.count - 1) } }
    }
}

/// Vertex data of a wall mesh in renderer coordinates: x east, y up, z south, relative to a pivot.
public struct WallMesh: Equatable, Sendable {
    public var positions: [SIMD3<Float>] = []
    public var normals: [SIMD3<Float>] = []
    public var indices: [UInt32] = []
    public init() {}
}

/// Building, simplifying and testing the AR boundary walls (issue #102).
public enum BoundaryWalls {
    public static let height = 2.0
    /// Height of the opaque band along the top edge.
    public static let edgeBand = 0.08
    /// Starting Douglas–Peucker tolerance; it doubles until a wall fits `maximumSegments`.
    public static let tolerance = 0.15
    public static let maximumTolerance = 5.0
    public static let maximumSegments = 800
    /// Leaving an area needs this distance outside the boundary, so GPS-free AR jitter does not toggle the warning.
    public static let exitMargin = 0.5

    /// Wall key of the group a layer belongs to, matching the legend (nuclides) and the dose toggles.
    public static func key(_ layers: [DoseLayer], index: Int) -> String {
        let layer: DoseLayer = layers[index]
        if let group = NuclideLayers.groupKey(layer, index: index) { return "nuclide|\(group)" }
        let group: String = layer.properties["import_group"] ?? "bundled-\(index)"
        return "dose|\(group)"
    }

    /// One wall per nuclide (and import) and per dose group that has contour polygons. `chosenLevels` overrides the
    /// default highest level per key; a level without geometry falls back to the highest.
    public static func plans(_ layers: [DoseLayer], chosenLevels: [String: Double] = [:]) -> [WallPlan] {
        var order: [String] = []
        var groups: [String: [Int]] = [:]
        for index in layers.indices where layers[index].raster == nil {
            let hasGeometry: Bool = layers[index].polygons.contains { ($0.first?.count ?? 0) >= 4 }
            guard hasGeometry else { continue }
            let groupKey: String = key(layers, index: index)
            if groups[groupKey] == nil { order.append(groupKey) }
            groups[groupKey, default: []].append(index)
        }
        let absent: Set<String> = absentNuclideKeys(layers)
        return order.compactMap { groupKey in
            guard let indices = groups[groupKey] else { return nil }
            return plan(groupKey, indices: indices, layers: layers, chosen: chosenLevels[groupKey],
                        declaredAbsent: absent.contains(groupKey))
        }
    }

    private static func absentNuclideKeys(_ layers: [DoseLayer]) -> Set<String> {
        var result: Set<String> = []
        for index in layers.indices where layers[index].properties["present"] == "false" {
            result.insert(key(layers, index: index))
        }
        return result
    }

    private static func level(_ layer: DoseLayer) -> Double? {
        NuclideLayers.nuclide(layer) == nil ? layer.levelMicroSvPerHour : NuclideLayers.contourLevel(layer)
    }

    private static func plan(_ groupKey: String, indices: [Int], layers: [DoseLayer], chosen: Double?,
                             declaredAbsent: Bool) -> WallPlan? {
        let ranked: [Int] = indices.sorted { left, right in
            (level(layers[left]) ?? -.infinity) < (level(layers[right]) ?? -.infinity)
        }
        let levels: [Double] = Array(Set(ranked.compactMap { level(layers[$0]) })).sorted()
        let matching: Int? = chosen.flatMap { wanted in ranked.last { level(layers[$0]) == wanted } }
        guard let selected = matching ?? ranked.last else { return nil }
        let layer: DoseLayer = layers[selected]
        // A level can come from several features (separate areas); the wall and the warning cover all of them.
        let selectedLevel: Double? = level(layer)
        let members: [Int] = ranked.filter { level(layers[$0]) == selectedLevel }
        let polygons: [[[EN]]] = members.flatMap { index in
            layers[index].polygons.filter { ($0.first?.count ?? 0) >= 4 }
        }
        let rings: [[[EN]]] = simplified(polygons)
        let name: String? = NuclideLayers.nuclide(layer)
        let unit: String = layer.properties["unit"] ?? (name == nil ? "µSv/h" : "counts/s")
        let title: String
        if let name {
            title = name
        } else if let value = level(layer) {
            title = "≥ \(levelText(value, unit: unit))"
        } else {
            title = layer.properties["title"] ?? layer.id
        }
        return WallPlan(key: groupKey, nuclide: name, title: title, layerIndex: selected, level: level(layer),
                        unit: unit, levels: levels, rings: rings, polygons: polygons,
                        defaultVisible: name != nil && !declaredAbsent)
    }

    /// "10 µSv/h", "2000 counts/s".
    public static func levelText(_ value: Double, unit: String) -> String {
        "\(String(format: "%g", value)) \(unit)"
    }

    /// Simplifies every ring with one tolerance, doubled (up to `maximumTolerance`) until the wall has at most
    /// `budget` segments. If even the largest tolerance cannot reach the budget (for example many tiny areas), the
    /// largest polygons that fit are kept (a polygon with too many holes keeps only its outer ring) and the rest are
    /// left out of the mesh; the inside warning still uses all original polygons.
    public static func simplified(_ polygons: [[[EN]]], budget: Int = maximumSegments) -> [[[EN]]] {
        var current: Double = tolerance
        while true {
            let result: [[[EN]]] = polygons.map { polygon in polygon.map { simplify(ring: $0, tolerance: current) } }
            if segmentCount(result) <= budget { return result }
            if current >= maximumTolerance { return largest(result, budget: budget) }
            current = min(current * 2, maximumTolerance)
        }
    }

    private static func segmentCount(_ polygons: [[[EN]]]) -> Int {
        polygons.reduce(0) { total, polygon in total + polygon.reduce(0) { $0 + max(0, $1.count - 1) } }
    }

    /// The largest polygons (by outer-ring area) whose segments fit the budget, in their original order.
    private static func largest(_ polygons: [[[EN]]], budget: Int) -> [[[EN]]] {
        let areas: [Double] = polygons.map { polygon in abs(signedArea(polygon.first ?? [])) }
        let order: [Int] = polygons.indices.sorted { areas[$0] > areas[$1] }
        var kept: Set<Int> = []
        var used = 0
        var outerOnly: Set<Int> = []
        for index in order {
            let cost: Int = segmentCount([polygons[index]])
            if used + cost <= budget {
                kept.insert(index)
                used += cost
                continue
            }
            // Too many holes: the outer ring alone still marks the area.
            let outerCost: Int = segmentCount([Array(polygons[index].prefix(1))])
            guard outerCost > 0, used + outerCost <= budget else { continue }
            kept.insert(index)
            outerOnly.insert(index)
            used += outerCost
        }
        return polygons.indices.filter { kept.contains($0) }.map { index in
            outerOnly.contains(index) ? Array(polygons[index].prefix(1)) : polygons[index]
        }
    }

    private static func signedArea(_ ring: [EN]) -> Double {
        var sum = 0.0
        for (start, end) in zip(ring, ring.dropFirst()) { sum += start.e * end.n - end.e * start.n }
        return sum / 2
    }

    /// Douglas–Peucker on a closed ring. The result is closed (first point repeated last). Rings that would collapse
    /// below a triangle are returned unchanged, since they are already tiny.
    public static func simplify(ring: [EN], tolerance: Double) -> [EN] {
        var points: [EN] = ring
        if points.count > 1, points.first == points.last { points.removeLast() }
        guard points.count > 3, tolerance > 0 else { return closed(points) }
        let start: EN = points[0]
        let distances: [Double] = points.map { hypot($0.e - start.e, $0.n - start.n) }
        guard let far = distances.indices.max(by: { distances[$0] < distances[$1] }), far > 0 else { return closed(points) }
        let first: [EN] = douglasPeucker(Array(points[0...far]), tolerance: tolerance)
        let second: [EN] = douglasPeucker(Array(points[far...]) + [start], tolerance: tolerance)
        let result: [EN] = first + second.dropFirst()
        guard result.count >= 4 else { return closed(points) }
        return result
    }

    private static func closed(_ points: [EN]) -> [EN] {
        guard let first = points.first, let last = points.last else { return points }
        if points.count > 1, last == first { return points }
        return points + [first]
    }

    /// Open-polyline Douglas–Peucker, iterative so long contours cannot exhaust the stack.
    private static func douglasPeucker(_ points: [EN], tolerance: Double) -> [EN] {
        guard points.count > 2 else { return points }
        var keep: [Bool] = Array(repeating: false, count: points.count)
        keep[0] = true
        keep[points.count - 1] = true
        var stack: [(Int, Int)] = [(0, points.count - 1)]
        while let range = stack.popLast() {
            let (low, high) = range
            guard high - low > 1 else { continue }
            var worst = 0.0
            var worstIndex = low
            for index in (low + 1)..<high {
                let distance: Double = segmentDistance(points[index], points[low], points[high])
                if distance > worst {
                    worst = distance
                    worstIndex = index
                }
            }
            if worst > tolerance {
                keep[worstIndex] = true
                stack.append((low, worstIndex))
                stack.append((worstIndex, high))
            }
        }
        return points.indices.filter { keep[$0] }.map { points[$0] }
    }

    /// Distance from `point` to the segment `start`–`end`.
    public static func segmentDistance(_ point: EN, _ start: EN, _ end: EN) -> Double {
        let de: Double = end.e - start.e
        let dn: Double = end.n - start.n
        let lengthSquared: Double = de * de + dn * dn
        guard lengthSquared > 0 else { return hypot(point.e - start.e, point.n - start.n) }
        let projection: Double = ((point.e - start.e) * de + (point.n - start.n) * dn) / lengthSquared
        let t: Double = min(1, max(0, projection))
        let closestE: Double = start.e + t * de
        let closestN: Double = start.n + t * dn
        return hypot(point.e - closestE, point.n - closestN)
    }

    /// True inside the outer ring of any polygon and outside all of its holes.
    public static func contains(_ point: EN, polygons: [[[EN]]]) -> Bool {
        polygons.contains { polygon in
            guard let outer = polygon.first, inside(point, ring: outer) else { return false }
            return !polygon.dropFirst().contains { inside(point, ring: $0) }
        }
    }

    /// Shortest distance from `point` to any ring of the polygons.
    public static func boundaryDistance(_ point: EN, polygons: [[[EN]]]) -> Double {
        var best: Double = .infinity
        for polygon in polygons {
            for ring in polygon {
                for (start, end) in zip(ring, ring.dropFirst() + ring.prefix(1)) {
                    best = min(best, segmentDistance(point, start, end))
                }
            }
        }
        return best
    }

    /// Keys of the visible walls the point is inside. A wall the point was inside before (`previous`) is kept until
    /// the point is `exitMargin` outside its boundary.
    public static func containing(_ point: EN, plans: [WallPlan], visible: Set<String>, previous: Set<String>,
                                  exitMargin: Double = exitMargin) -> Set<String> {
        var result: Set<String> = []
        for plan in plans where visible.contains(plan.key) {
            if contains(point, polygons: plan.polygons) {
                result.insert(plan.key)
            } else if previous.contains(plan.key), boundaryDistance(point, polygons: plan.polygons) < exitMargin {
                result.insert(plan.key)
            }
        }
        return result
    }

    /// Short Czech warning for the walls the user is inside, or nil.
    public static func insideText(_ keys: Set<String>, plans: [WallPlan]) -> String? {
        let titles: [String] = plans.filter { keys.contains($0.key) }.map(\.title)
        guard !titles.isEmpty else { return nil }
        return "Jsi uvnitř oblasti \(titles.joined(separator: ", "))."
    }

    /// Label anchor above the wall: the midpoint of the longest segment of the largest outer ring.
    public static func labelPoint(_ plan: WallPlan) -> EN? {
        let outers: [[EN]] = plan.rings.compactMap(\.first).filter { $0.count >= 2 }
        let lengths: [Double] = outers.map { ring in
            var total = 0.0
            for (start, end) in zip(ring, ring.dropFirst()) { total += hypot(end.e - start.e, end.n - start.n) }
            return total
        }
        guard let largest = lengths.indices.max(by: { lengths[$0] < lengths[$1] }) else { return nil }
        let ring: [EN] = outers[largest]
        let segments: [(EN, EN)] = Array(zip(ring, ring.dropFirst()))
        let sizes: [Double] = segments.map { segment in
            let (start, end) = segment
            return hypot(end.e - start.e, end.n - start.n)
        }
        guard let longest = sizes.indices.max(by: { sizes[$0] < sizes[$1] }) else { return nil }
        let segment: (EN, EN) = segments[longest]
        return EN(e: (segment.0.e + segment.1.e) / 2, n: (segment.0.n + segment.1.n) / 2)
    }

    /// One vertical quad per ring segment between `bottom` and `top` (metres above the overlay root). Segments
    /// shorter than a millimetre are skipped.
    public static func mesh(rings: [[[EN]]], pivot: EN, bottom: Double, top: Double) -> WallMesh {
        var mesh = WallMesh()
        let low = Float(bottom)
        let high = Float(top)
        for polygon in rings {
            for ring in polygon {
                for (start, end) in zip(ring, ring.dropFirst()) {
                    let de: Double = end.e - start.e
                    let dn: Double = end.n - start.n
                    let length: Double = hypot(de, dn)
                    guard length > 0.001 else { continue }
                    let startX = Float(start.e - pivot.e)
                    let startZ = Float(-(start.n - pivot.n))
                    let endX = Float(end.e - pivot.e)
                    let endZ = Float(-(end.n - pivot.n))
                    // Map direction (de, dn) is (de, -dn) in x/z; (dn, de) is horizontal and perpendicular to it.
                    let normal = SIMD3<Float>(Float(dn / length), 0, Float(de / length))
                    let base = UInt32(mesh.positions.count)
                    mesh.positions.append(SIMD3<Float>(startX, low, startZ))
                    mesh.positions.append(SIMD3<Float>(endX, low, endZ))
                    mesh.positions.append(SIMD3<Float>(endX, high, endZ))
                    mesh.positions.append(SIMD3<Float>(startX, high, startZ))
                    mesh.normals.append(contentsOf: Array(repeating: normal, count: 4))
                    mesh.indices.append(contentsOf: [base, base + 1, base + 2, base, base + 2, base + 3])
                }
            }
        }
        return mesh
    }

    private static func inside(_ point: EN, ring: [EN]) -> Bool {
        var result = false
        for (start, end) in zip(ring, ring.dropFirst() + ring.prefix(1)) where (start.n > point.n) != (end.n > point.n) {
            let crossing: Double = start.e + (end.e - start.e) * (point.n - start.n) / (end.n - start.n)
            if point.e < crossing { result.toggle() }
        }
        return result
    }
}
