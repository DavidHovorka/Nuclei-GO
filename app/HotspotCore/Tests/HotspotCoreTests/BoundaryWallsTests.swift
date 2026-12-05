import Foundation
import HotspotCore
import Testing

// Issue #102: vertical boundary walls. Synthetic local coordinates only.

private func square(_ size: Double, east: Double = 0, north: Double = 0) -> [EN] {
    [EN(e: east, n: north), EN(e: east + size, n: north), EN(e: east + size, n: north + size),
     EN(e: east, n: north + size), EN(e: east, n: north)]
}

/// A closed circle with `count` vertices.
private func circle(radius: Double, count: Int) -> [EN] {
    let points: [EN] = (0..<count).map { index in
        let angle: Double = Double(index) / Double(count) * 2 * .pi
        return EN(e: radius * cos(angle), n: radius * sin(angle))
    }
    return points + [points[0]]
}

private func nuclideLayer(_ nuclide: String, level: Double, polygons: [[[EN]]], group: String = "batch/nuclide/x",
                          present: Bool = true) -> DoseLayer {
    DoseLayer(id: "\(nuclide)-\(level)", levelMicroSvPerHour: nil, polygons: polygons, properties: [
        "nuclide": nuclide, "level_cps": String(level), "levels": "10,100,1000", "import_group": group,
        "present": String(present)
    ])
}

private func doseLayer(_ level: Double, polygons: [[[EN]]], group: String = "dose-batch/dose") -> DoseLayer {
    DoseLayer(id: "dose-\(level)", levelMicroSvPerHour: level, polygons: polygons,
              properties: ["import_group": group, "unit": "µSv/h"])
}

@Test func wallUsesTheHighestLevelAndKeepsHoles() throws {
    let outer: [EN] = square(20)
    let hole: [EN] = square(4, east: 8, north: 8)
    let layers: [DoseLayer] = [
        nuclideLayer("Cs-137", level: 10, polygons: [[square(40, east: -10, north: -10)]]),
        nuclideLayer("Cs-137", level: 1000, polygons: [[outer, hole]]),
        nuclideLayer("Cs-137", level: 100, polygons: [[square(30, east: -5, north: -5)]])
    ]
    let plans: [WallPlan] = BoundaryWalls.plans(layers)
    #expect(plans.count == 1)
    let plan = try #require(plans.first)
    #expect(plan.nuclide == "Cs-137")
    #expect(plan.title == "Cs-137")
    #expect(plan.level == 1000)
    #expect(plan.layerIndex == 1)
    #expect(plan.levels == [10, 100, 1000])
    #expect(plan.unit == "counts/s")
    #expect(plan.defaultVisible)
    #expect(plan.rings.count == 1)
    #expect(plan.rings[0].count == 2)
    // Four sides on the outer ring and four around the hole.
    #expect(plan.segmentCount == 8)
    // Inside the outer ring, inside the hole, outside.
    #expect(BoundaryWalls.contains(EN(e: 2, n: 2), polygons: plan.polygons))
    #expect(!BoundaryWalls.contains(EN(e: 10, n: 10), polygons: plan.polygons))
    #expect(!BoundaryWalls.contains(EN(e: 25, n: 2), polygons: plan.polygons))
}

@Test func chosenLevelSelectsAnotherContourAndUnknownLevelsFallBack() throws {
    let layers: [DoseLayer] = [
        nuclideLayer("Co-60", level: 10, polygons: [[square(40)]]),
        nuclideLayer("Co-60", level: 1000, polygons: [[square(5)]])
    ]
    let key: String = BoundaryWalls.key(layers, index: 0)
    let chosen = try #require(BoundaryWalls.plans(layers, chosenLevels: [key: 10]).first)
    #expect(chosen.level == 10)
    #expect(chosen.layerIndex == 0)
    let fallback = try #require(BoundaryWalls.plans(layers, chosenLevels: [key: 55]).first)
    #expect(fallback.level == 1000)
}

@Test func doseWallsStartOffAndAbsentNuclidesHaveNoDefaultWall() throws {
    let layers: [DoseLayer] = [
        doseLayer(10, polygons: [[square(10)]]),
        doseLayer(100, polygons: [[square(4)]]),
        nuclideLayer("Ir-192", level: 10, polygons: [[square(6)]], group: "b/nuclide/Ir-192", present: false),
        nuclideLayer("Co-57", level: 10, polygons: [], group: "b/nuclide/Co-57"),
        DoseLayer(id: "raster", levelMicroSvPerHour: nil, polygons: [[square(50)]], properties: ["nuclide": "Cs-137"],
                  raster: GroundRaster(png: Data(), corners: square(50)))
    ]
    let plans: [WallPlan] = BoundaryWalls.plans(layers)
    // One dose group, the absent Ir-192 polygon; no wall for Co-57 (no polygons) or the raster.
    #expect(plans.map(\.key) == ["dose|dose-batch/dose", "nuclide|b|Ir-192"])
    let dose = try #require(plans.first)
    #expect(dose.nuclide == nil)
    #expect(dose.level == 100)
    #expect(dose.title == "≥ 100 µSv/h")
    #expect(dose.unit == "µSv/h")
    #expect(BoundaryWalls.levelText(2.5, unit: dose.unit) == "2.5 µSv/h")
    #expect(!dose.defaultVisible)
    #expect(!plans[1].defaultVisible)
}

@Test func simplificationKeepsCornersAndDropsCollinearPoints() {
    var ring: [EN] = []
    for step in 0..<10 { ring.append(EN(e: Double(step), n: 0)) }
    for step in 0..<10 { ring.append(EN(e: 10, n: Double(step))) }
    for step in 0..<10 { ring.append(EN(e: 10 - Double(step), n: 10)) }
    for step in 0..<10 { ring.append(EN(e: 0, n: 10 - Double(step))) }
    ring.append(ring[0])
    let simplified: [EN] = BoundaryWalls.simplify(ring: ring, tolerance: 0.1)
    #expect(simplified.count == 5)
    #expect(simplified.first == simplified.last)
    for corner in [EN(e: 0, n: 0), EN(e: 10, n: 0), EN(e: 10, n: 10), EN(e: 0, n: 10)] {
        #expect(simplified.contains(corner))
    }
}

@Test func simplificationStaysWithinToleranceAndBudget() {
    let ring: [EN] = circle(radius: 30, count: 2000)
    let simplified: [[[EN]]] = BoundaryWalls.simplified([[ring]], budget: 100)
    let result: [EN] = simplified[0][0]
    #expect(result.count - 1 <= 100)
    #expect(result.count >= 4)
    #expect(result.first == result.last)
    // Every original vertex stays close to the simplified boundary (tolerance doubled at most up to the cap).
    var worst = 0.0
    for point in ring {
        let distance: Double = BoundaryWalls.boundaryDistance(point, polygons: [[result]])
        worst = max(worst, distance)
    }
    #expect(worst <= BoundaryWalls.maximumTolerance)
    // A tiny triangle is kept as it is.
    let triangle: [EN] = [EN(e: 0, n: 0), EN(e: 0.01, n: 0), EN(e: 0, n: 0.01), EN(e: 0, n: 0)]
    #expect(BoundaryWalls.simplify(ring: triangle, tolerance: 1) == triangle)
}

@Test func insideWarningHasAnExitMargin() throws {
    let layers: [DoseLayer] = [nuclideLayer("Cs-137", level: 100, polygons: [[square(10)]])]
    let plan = try #require(BoundaryWalls.plans(layers).first)
    let visible: Set<String> = [plan.key]
    let inside: Set<String> = BoundaryWalls.containing(EN(e: 5, n: 5), plans: [plan], visible: visible, previous: [])
    #expect(inside == visible)
    #expect(BoundaryWalls.insideText(inside, plans: [plan]) == "Jsi uvnitř oblasti Cs-137.")
    // Just outside: still inside while within the margin, out beyond it.
    let near: Set<String> = BoundaryWalls.containing(EN(e: 10.3, n: 5), plans: [plan], visible: visible, previous: inside)
    #expect(near == visible)
    let away: Set<String> = BoundaryWalls.containing(EN(e: 11, n: 5), plans: [plan], visible: visible, previous: near)
    #expect(away.isEmpty)
    #expect(BoundaryWalls.insideText(away, plans: [plan]) == nil)
    // Entering needs to be inside; hidden walls never warn.
    #expect(BoundaryWalls.containing(EN(e: 10.3, n: 5), plans: [plan], visible: visible, previous: []).isEmpty)
    #expect(BoundaryWalls.containing(EN(e: 5, n: 5), plans: [plan], visible: [], previous: []).isEmpty)
}

@Test func wallMeshHasOneQuadPerSegmentAndHorizontalNormals() throws {
    let rings: [[[EN]]] = [[square(10, east: 100, north: 200)]]
    let mesh: WallMesh = BoundaryWalls.mesh(rings: rings, pivot: EN(e: 100, n: 200), bottom: 0, top: 2)
    #expect(mesh.positions.count == 16)
    #expect(mesh.normals.count == 16)
    #expect(mesh.indices.count == 24)
    #expect(mesh.positions[0] == SIMD3<Float>(0, 0, 0))
    #expect(mesh.positions[1] == SIMD3<Float>(10, 0, 0))
    #expect(mesh.positions[2] == SIMD3<Float>(10, 2, 0))
    // North is negative z in the renderer.
    #expect(mesh.positions[6] == SIMD3<Float>(10, 2, -10))
    for normal in mesh.normals {
        #expect(normal.y == 0)
        #expect(abs(normal.x * normal.x + normal.z * normal.z - 1) < 1e-5)
    }
    // The first side runs east; its normal is perpendicular to it.
    #expect(mesh.normals[0].x == 0)
    #expect(mesh.indices.allSatisfy { $0 < 16 })
}

@Test func labelSitsOnTheLongestSideOfTheLargestRing() throws {
    let wide: [EN] = [EN(e: 0, n: 0), EN(e: 30, n: 0), EN(e: 30, n: 5), EN(e: 0, n: 5), EN(e: 0, n: 0)]
    let layers: [DoseLayer] = [nuclideLayer("Co-57", level: 100, polygons: [[square(3, east: 50)], [wide]])]
    let plan = try #require(BoundaryWalls.plans(layers).first)
    let point = try #require(BoundaryWalls.labelPoint(plan))
    #expect(point == EN(e: 15, n: 0))
}

@Test func separateFeaturesAtTheSameLevelAllGetWalls() throws {
    let west: [EN] = square(5)
    let east: [EN] = square(5, east: 50)
    let layers: [DoseLayer] = [
        nuclideLayer("Cs-137", level: 100, polygons: [[west]]),
        nuclideLayer("Cs-137", level: 100, polygons: [[east]]),
        nuclideLayer("Cs-137", level: 10, polygons: [[square(80, east: -10, north: -10)]])
    ]
    let plan = try #require(BoundaryWalls.plans(layers).first)
    #expect(plan.level == 100)
    #expect(plan.polygons.count == 2)
    #expect(plan.rings.count == 2)
    #expect(BoundaryWalls.contains(EN(e: 2, n: 2), polygons: plan.polygons))
    #expect(BoundaryWalls.contains(EN(e: 52, n: 2), polygons: plan.polygons))
}

@Test func toleranceStopsAtTheCapAndManySmallAreasFitTheBudget() {
    // 4.9 m teeth along the south side survive every tolerance up to 4.8 m, so simplification reaches the 5 m cap.
    // There the teeth vanish but the 8 m bump in the north side must stay; a 9.6 m step would flatten it.
    var ring: [EN] = []
    for step in 0...1998 { ring.append(EN(e: Double(step), n: step % 2 == 0 ? 0 : 4.9)) }
    ring.append(EN(e: 1998, n: 100))
    ring.append(EN(e: 999, n: 108))
    ring.append(EN(e: 0, n: 100))
    ring.append(ring[0])
    let capped: [EN] = BoundaryWalls.simplified([[ring]], budget: 20)[0][0]
    #expect(capped.count - 1 <= 20)
    #expect(capped.contains(EN(e: 999, n: 108)))
    var worst = 0.0
    for point in ring {
        worst = max(worst, BoundaryWalls.boundaryDistance(point, polygons: [[capped]]))
    }
    #expect(worst <= BoundaryWalls.maximumTolerance)
    // 300 separate triangles (900 segments) cannot be simplified; the largest that fit 800 segments are kept.
    let triangles: [[[EN]]] = (0..<300).map { index in
        let east = Double(index) * 10
        let size: Double = 1 + Double(index % 7)
        return [[EN(e: east, n: 0), EN(e: east + size, n: 0), EN(e: east, n: size), EN(e: east, n: 0)]]
    }
    let fitted: [[[EN]]] = BoundaryWalls.simplified(triangles, budget: 800)
    let segments: Int = fitted.reduce(0) { total, polygon in total + polygon.reduce(0) { $0 + $1.count - 1 } }
    #expect(segments <= 800)
    #expect(fitted.count == 266)
    // Every triangle of size 2 m and more (257 of them) is kept; only some of the 1 m ones are dropped.
    let sizes: [Double] = fitted.map { $0[0][1].e - $0[0][0].e }
    #expect(sizes.filter { $0 >= 2 }.count == 257)
}

@Test func oversizedPolygonKeepsItsOuterRingWithinTheBudget() {
    // An outer square with 30 detailed holes: the holes alone exceed the budget, so only the outer ring remains.
    var polygon: [[EN]] = [square(1000)]
    for index in 0..<30 {
        let east = 10 + Double(index) * 30
        var hole: [EN] = []
        for step in 0..<40 {
            let angle: Double = Double(step) / 40 * 2 * .pi
            hole.append(EN(e: east + 10 + 9 * cos(angle), n: 500 + 9 * sin(angle)))
        }
        hole.append(hole[0])
        polygon.append(hole)
    }
    let fitted: [[[EN]]] = BoundaryWalls.simplified([polygon], budget: 10)
    #expect(fitted.count == 1)
    #expect(fitted[0].count == 1)
    #expect(fitted[0][0].count == 5)
}
