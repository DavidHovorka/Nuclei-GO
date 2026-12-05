import Foundation
import HotspotCore
import Testing

private func tinySurvey() throws -> AnalysisPackage {
    let folder: URL = Bundle.module.resourceURL!.appendingPathComponent("Fixtures/tiny-survey")
    let data: Data = try Data(contentsOf: folder.appendingPathComponent("manifest.json"))
    return try AnalysisManifest.load(data) { try Data(contentsOf: folder.appendingPathComponent($0)) }
}

private func brightness(_ color: LayerColor) -> Int { Int(color.r) + Int(color.g) + Int(color.b) }

@Test func nuclideNamesAreNormalised() {
    #expect(NuclidePalette.canonicalName("Cs-137") == "Cs-137")
    #expect(NuclidePalette.canonicalName("cs137") == "Cs-137")
    #expect(NuclidePalette.canonicalName("CO 60") == "Co-60")
    #expect(NuclidePalette.canonicalName("192Ir") == "Ir-192")
    #expect(NuclidePalette.canonicalName("dose") == nil)
}

@Test func eachKnownNuclideHasItsOwnColourAndUnknownOnesShareTheFallback() {
    let names: [String] = ["Cs-137", "Co-60", "Co-57", "Ir-192"]
    let colors: [LayerColor] = names.map { NuclidePalette.base($0) }
    #expect(Set(colors).count == names.count)
    #expect(!colors.contains(NuclidePalette.fallback))
    #expect(NuclidePalette.base("Am-241") == NuclidePalette.fallback)
    #expect(NuclidePalette.base("cs137") == NuclidePalette.caesium137)
    // None of the nuclide hues is the yellow, orange or red family of the dose isolines (red channel dominant
    // with little blue).
    for color in colors {
        let doseLike: Bool = color.r > 200 && color.b < 100
        #expect(!doseLike)
    }
}

@Test func levelShadesRunFromLightTintToFullColour() {
    let count = 5
    let shades: [LayerColor] = (0..<count).map { NuclidePalette.shade("Co-60", index: $0, count: count) }
    let base: LayerColor = NuclidePalette.cobalt60
    #expect(shades.last == base.withAlpha(NuclidePalette.highestAlpha))
    #expect(shades.first?.a == NuclidePalette.lowestAlpha)
    for (lower, higher) in zip(shades, shades.dropFirst()) {
        #expect(brightness(lower) > brightness(higher))
        #expect(lower.a < higher.a)
    }
    #expect(NuclidePalette.shade("Co-60", index: 0, count: 1) == base.withAlpha(NuclidePalette.highestAlpha))
    #expect(NuclidePalette.levelIndex(500, in: [200, 500]) == 1)
    #expect(NuclidePalette.levelIndex(.nan, in: [200, 500]) == nil)
}

@Test func rasterColoursMapBinByBinToNuclideShades() throws {
    let bins: [ColorScaleBin] = [
        ColorScaleBin(low: nil, high: 2, rgba: LayerColor(r: 0, g: 0, b: 0, a: 0)),
        ColorScaleBin(low: 2, high: 5, rgba: LayerColor(r: 253, g: 167, b: 98, a: 150)),
        ColorScaleBin(low: 5, high: nil, rgba: LayerColor(r: 142, g: 45, b: 4, a: 230))
    ]
    let recolor = try #require(RasterRecolor(nuclide: "Ir-192", bins: bins))
    let low: LayerColor = NuclidePalette.shade("Ir-192", index: 0, count: 2)
    let high: LayerColor = NuclidePalette.shade("Ir-192", index: 1, count: 2)
    #expect(recolor.entries.count == 2)
    #expect(recolor.map(bins[1].rgba) == low)
    #expect(recolor.map(bins[2].rgba) == high)
    // A slightly blended pixel still finds its bin; a half-covered edge pixel keeps half the coverage.
    #expect(recolor.map(LayerColor(r: 140, g: 50, b: 10, a: 230)) == high)
    #expect(recolor.map(LayerColor(r: 142, g: 45, b: 4, a: 115)).a == UInt8((Double(high.a) / 2).rounded()))
    #expect(recolor.map(LayerColor(r: 0, g: 0, b: 0, a: 0)).a == 0)
    #expect(RasterRecolor(nuclide: "Ir-192", bins: [bins[0]]) == nil)
}

@Test func premultipliedBufferIsRecolouredInPlace() throws {
    let source = LayerColor(r: 148, g: 196, b: 223, a: 150)
    let bins: [ColorScaleBin] = [ColorScaleBin(low: 2, high: nil, rgba: source)]
    let recolor = try #require(RasterRecolor(nuclide: "Cs-137", bins: bins))
    func premultiplied(_ channel: UInt8, _ alpha: UInt8) -> UInt8 {
        UInt8((Double(channel) * Double(alpha) / 255).rounded())
    }
    var buffer: [UInt8] = [premultiplied(source.r, source.a), premultiplied(source.g, source.a),
                           premultiplied(source.b, source.a), source.a, 0, 0, 0, 0]
    recolor.apply(premultipliedRGBA: &buffer)
    let target: LayerColor = NuclidePalette.shade("Cs-137", index: 0, count: 1)
    let expected: [UInt8] = [premultiplied(target.r, target.a), premultiplied(target.g, target.a),
                             premultiplied(target.b, target.a), target.a, 0, 0, 0, 0]
    #expect(buffer == expected)
}

@Test func colourScaleRoundTripsThroughLayerProperties() throws {
    let bins: [ColorScaleBin] = [ColorScaleBin(low: nil, high: 1, rgba: LayerColor(r: 0, g: 0, b: 0, a: 0)),
                                 ColorScaleBin(low: 1, high: nil, rgba: LayerColor(r: 1, g: 2, b: 3, a: 4))]
    let text = try #require(ColorScaleBin.encode(bins))
    #expect(ColorScaleBin.decode(text) == bins)
    #expect(ColorScaleBin.decode("not json").isEmpty)
    #expect(ColorScaleBin.decode(nil).isEmpty)
}

@Test func manifestImportGroupsEachNuclideAndKeepsItsColourScale() throws {
    let layers: [DoseLayer] = try tinySurvey().layers
    let caesium: [DoseLayer] = layers.filter { $0.properties["nuclide"] == "Cs-137" }
    #expect(Set(caesium.compactMap { $0.properties["import_group"] }).count == 1)
    let raster = try #require(caesium.first { $0.raster != nil })
    #expect(ColorScaleBin.decode(raster.properties["color_scale"]).count == 3)
    #expect(NuclideLayers.rasterRecolor(raster) != nil)
    let dose = try #require(layers.first { $0.raster != nil && $0.properties["nuclide"] == "" })
    #expect(NuclideLayers.rasterRecolor(dose) == nil)
    #expect(layers.filter { $0.properties["nuclide"] == "Co-60" }.allSatisfy { $0.properties["present"] == "false" })
    // Dose layers keep one toggle per manifest layer.
    let doseGroups: Set<String> = Set(layers.filter { $0.properties["nuclide"] == "" }.compactMap { $0.properties["import_group"] })
    #expect(doseGroups.count == 2)
}

@Test func legendListsEveryNuclideWithFoundState() throws {
    let layers: [DoseLayer] = try tinySurvey().layers
    let legend: [NuclideLayers.LegendEntry] = NuclideLayers.legend(layers)
    #expect(legend.map(\.nuclide) == ["Cs-137", "Co-60", "Co-57", "Ir-192"])
    let caesium = try #require(legend.first)
    #expect(caesium.found)
    #expect(caesium.levels == [200, 500])
    #expect(caesium.shades.count == 2)
    #expect(caesium.color == NuclidePalette.caesium137)
    #expect(NuclideLayers.levelSummary(caesium) == "200–500 counts/s")
    #expect(caesium.layerIndices.count == 3)
    let cobalt = try #require(legend.first { $0.nuclide == "Co-60" })
    #expect(!cobalt.found)
    #expect(!cobalt.hasContours)
    #expect(!cobalt.canToggle)
    #expect(NuclideLayers.levelSummary(cobalt) == "≥ 5 counts/s")
    // Declared absent by the analysis but with a contour: listed as not found, still switchable.
    let iridium = try #require(legend.first { $0.nuclide == "Ir-192" })
    #expect(!iridium.found)
    #expect(iridium.hasContours)
    #expect(iridium.canToggle)
}

@Test func olderRecordingsWithPerLayerGroupsStillShareOneEntry() throws {
    // Recordings made before nuclide groups stored "<batch>/<manifest layer id>" for every layer.
    let layers: [DoseLayer] = try tinySurvey().layers.map { layer in
        guard NuclideLayers.nuclide(layer) != nil else { return layer }
        var properties: [String: String] = layer.properties
        let suffix: String = layer.raster == nil ? "contours" : "raster"
        properties["import_group"] = "batch/\(properties["nuclide"] ?? "")_\(suffix)"
        return DoseLayer(id: layer.id, levelMicroSvPerHour: layer.levelMicroSvPerHour, polygons: layer.polygons,
                         properties: properties, raster: layer.raster)
    }
    let legend: [NuclideLayers.LegendEntry] = NuclideLayers.legend(layers)
    #expect(legend.map(\.nuclide) == ["Cs-137", "Co-60", "Co-57", "Ir-192"])
    let caesium = try #require(legend.first)
    #expect(caesium.layerIndices.count == 3)
    #expect(caesium.canToggle)
    // A second import of the same results gets its own entries.
    let twice: [DoseLayer] = layers + layers.map { layer in
        var properties: [String: String] = layer.properties
        properties["import_group"] = properties["import_group"].map { "other/" + ($0.split(separator: "/").last.map(String.init) ?? "") }
        return DoseLayer(id: layer.id, levelMicroSvPerHour: layer.levelMicroSvPerHour, polygons: layer.polygons,
                         properties: properties, raster: layer.raster)
    }
    #expect(NuclideLayers.legend(twice).count == 8)
}

@Test func rasterOnlyNuclideIsFoundAndSwitchable() {
    let corners: [EN] = [EN(e: 0, n: 0), EN(e: 10, n: 0), EN(e: 10, n: 10), EN(e: 0, n: 10)]
    let raster = DoseLayer(id: "Cs-137_cps", levelMicroSvPerHour: nil, polygons: [[corners + [corners[0]]]],
                           properties: ["nuclide": "Cs-137", "import_group": "batch/nuclide/Cs-137", "unit": "counts/s"],
                           raster: GroundRaster(png: Data([137, 80, 78, 71]), corners: corners))
    let entry: NuclideLayers.LegendEntry? = NuclideLayers.legend([raster]).first
    #expect(entry?.found == true)
    #expect(entry?.canToggle == true)
    #expect(entry?.hasContours == false)
}

@Test func onlyDoseContourLinesStartVisible() throws {
    let layers: [DoseLayer] = try tinySurvey().layers
    let visible: Set<Int> = NuclideLayers.defaultVisible(layers)
    #expect(!visible.isEmpty)
    for index in layers.indices {
        let isNuclide: Bool = layers[index].properties["nuclide"]?.isEmpty == false
        let isContour: Bool = ARLayerVisibility.kind(layers[index]) == .contour
        #expect(visible.contains(index) == (isContour && !isNuclide))
    }
}

@Test func contourColourFollowsTheLevelShade() throws {
    let layers: [DoseLayer] = try tinySurvey().layers
    let top = try #require(layers.first { $0.properties["nuclide"] == "Cs-137" && NuclideLayers.contourLevel($0) == 500 })
    #expect(NuclideLayers.contourColor(top) == NuclidePalette.shade("Cs-137", index: 1, count: 2))
    let dose = try #require(layers.first { $0.levelMicroSvPerHour != nil })
    #expect(NuclideLayers.contourColor(dose) == nil)
}

@Test func labelsSitOnTheHighestLevelOfEachNuclideWithGeometry() throws {
    let layers: [DoseLayer] = try tinySurvey().layers
    let labels: [NuclideLayers.Label] = NuclideLayers.labels(layers)
    #expect(labels.map(\.nuclide) == ["Cs-137", "Ir-192"])
    let caesium = try #require(labels.first)
    #expect(caesium.level == 500)
    #expect(NuclideLayers.contourLevel(layers[caesium.layerIndex]) == 500)
    let ring: [EN] = try #require(layers[caesium.layerIndex].polygons.first?.first)
    let east: [Double] = ring.map(\.e)
    let north: [Double] = ring.map(\.n)
    let minimumEast = try #require(east.min())
    let maximumEast = try #require(east.max())
    let minimumNorth = try #require(north.min())
    let maximumNorth = try #require(north.max())
    #expect((minimumEast...maximumEast).contains(caesium.position.e))
    #expect((minimumNorth...maximumNorth).contains(caesium.position.n))
}

@Test func labelAnchorStaysOnAConcaveRing() {
    let square: [EN] = [EN(e: 0, n: 0), EN(e: 4, n: 0), EN(e: 4, n: 4), EN(e: 0, n: 4), EN(e: 0, n: 0)]
    let centre: EN = NuclideLayers.anchor(square)
    #expect(abs(centre.e - 2) < 1e-9)
    #expect(abs(centre.n - 2) < 1e-9)
    // A thin U: its centroid lies in the empty notch, so the closest vertex is used.
    let shape: [EN] = [EN(e: 0, n: 0), EN(e: 10, n: 0), EN(e: 10, n: 10), EN(e: 9, n: 10), EN(e: 9, n: 1),
                       EN(e: 1, n: 1), EN(e: 1, n: 10), EN(e: 0, n: 10), EN(e: 0, n: 0)]
    let anchor: EN = NuclideLayers.anchor(shape)
    #expect(shape.contains(anchor))
    // A ring-shaped contour: the centre is in the hole, so the label moves onto the outer ring.
    let hole: [EN] = [EN(e: 1, n: 1), EN(e: 3, n: 1), EN(e: 3, n: 3), EN(e: 1, n: 3), EN(e: 1, n: 1)]
    let ringAnchor: EN = NuclideLayers.anchor(polygon: [square, hole])
    #expect(square.contains(ringAnchor))
}

@Test func rasterAndUnlevelledSiteAreaStartHiddenInAR() {
    let corners: [EN] = [EN(e: 0, n: 0), EN(e: 10, n: 0), EN(e: 10, n: 10), EN(e: 0, n: 10)]
    let polygons: [[[EN]]] = [[corners + [corners[0]]]]
    let layers: [DoseLayer] = [
        DoseLayer(id: "area", levelMicroSvPerHour: nil, polygons: polygons, properties: [:]),
        DoseLayer(id: "dose", levelMicroSvPerHour: 1, polygons: polygons, properties: [:]),
        DoseLayer(id: "raster", levelMicroSvPerHour: 1, polygons: polygons, properties: [:],
                  raster: GroundRaster(png: Data(), corners: corners)),
        DoseLayer(id: "nuclide", levelMicroSvPerHour: nil, polygons: polygons,
                  properties: ["nuclide": "Cs-137", "level_cps": "20"])
    ]
    #expect(ARLayerVisibility.defaultVisible(layers) == [1])
    #expect(ARLayerVisibility.kind(layers[0]) == .area)
    #expect(ARLayerVisibility.kind(layers[2]) == .raster)
    #expect(ARLayerVisibility.kind(layers[3]) == .contour)
    #expect(ARLayerVisibility.defaultVisible([]).isEmpty)
    let walls: [WallPlan] = BoundaryWalls.plans(layers)
    #expect(walls.contains { $0.defaultVisible && $0.nuclide == "Cs-137" })
}
