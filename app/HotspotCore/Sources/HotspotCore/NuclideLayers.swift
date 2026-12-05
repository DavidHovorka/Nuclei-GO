import Foundation

/// An 8-bit straight (not premultiplied) RGBA colour.
public struct LayerColor: Equatable, Hashable, Codable, Sendable {
    public let r: UInt8
    public let g: UInt8
    public let b: UInt8
    public let a: UInt8

    public init(r: UInt8, g: UInt8, b: UInt8, a: UInt8 = 255) {
        self.r = r; self.g = g; self.b = b; self.a = a
    }

    /// Colour with the same RGB and another alpha.
    public func withAlpha(_ alpha: UInt8) -> LayerColor { LayerColor(r: r, g: g, b: b, a: alpha) }
}

/// One bin of a stepped colour scale from `manifest.json` (`overlay.color_scale.bins`): values with
/// `low <= v < high` take `rgba`; a nil bound is unbounded.
public struct ColorScaleBin: Equatable, Codable, Sendable {
    public let low: Double?
    public let high: Double?
    public let rgba: LayerColor

    public init(low: Double?, high: Double?, rgba: LayerColor) {
        self.low = low; self.high = high; self.rgba = rgba
    }

    /// Bins are stored in layer properties as compact JSON.
    public static func encode(_ bins: [ColorScaleBin]) -> String? {
        guard let data = try? JSONEncoder().encode(bins) else { return nil }
        return String(data: data, encoding: .utf8)
    }

    public static func decode(_ text: String?) -> [ColorScaleBin] {
        guard let text, let data = text.data(using: .utf8),
              let bins = try? JSONDecoder().decode([ColorScaleBin].self, from: data) else { return [] }
        return bins
    }
}

/// Per-nuclide colours. The hues come from the Okabe-Ito palette (safe for the common colour-vision deficiencies)
/// and avoid the yellow, orange and red of the dose isolines; each contour level is a shade of its nuclide's hue.
public enum NuclidePalette {
    public static let caesium137 = LayerColor(r: 0, g: 114, b: 178)
    public static let cobalt60 = LayerColor(r: 204, g: 121, b: 167)
    public static let cobalt57 = LayerColor(r: 0, g: 158, b: 115)
    public static let iridium192 = LayerColor(r: 86, g: 180, b: 233)
    /// Any other nuclide: neutral grey, still distinct from the dose colours.
    public static let fallback = LayerColor(r: 150, g: 150, b: 150)

    /// Lowest and highest shade alpha, so higher levels read stronger.
    public static let lowestAlpha: UInt8 = 150
    public static let highestAlpha: UInt8 = 230

    /// Canonical name such as "Cs-137" from spellings like "cs137", "Cs 137" or "137Cs"; nil when not recognisable.
    public static func canonicalName(_ nuclide: String) -> String? {
        let letters: String = nuclide.filter(\.isLetter)
        let digits: String = nuclide.filter(\.isNumber)
        guard !letters.isEmpty, !digits.isEmpty, letters.count <= 2 else { return nil }
        let symbol: String = letters.prefix(1).uppercased() + letters.dropFirst().lowercased()
        return "\(symbol)-\(digits)"
    }

    public static func base(_ nuclide: String) -> LayerColor {
        switch canonicalName(nuclide) {
        case "Cs-137": return caesium137
        case "Co-60": return cobalt60
        case "Co-57": return cobalt57
        case "Ir-192": return iridium192
        default: return fallback
        }
    }

    /// Shade of level `index` out of `count` ascending levels: the lowest level is a light tint, the highest the
    /// full nuclide colour.
    public static func shade(_ nuclide: String, index: Int, count: Int) -> LayerColor {
        let base: LayerColor = base(nuclide)
        let position: Double = count > 1 ? Double(min(max(index, 0), count - 1)) / Double(count - 1) : 1
        let strength: Double = 0.4 + 0.6 * position
        func mix(_ channel: UInt8) -> UInt8 {
            let value: Double = 255 + (Double(channel) - 255) * strength
            return UInt8(min(255, max(0, value.rounded())))
        }
        let alphaRange: Double = Double(highestAlpha) - Double(lowestAlpha)
        let alpha: Double = Double(lowestAlpha) + alphaRange * position
        return LayerColor(r: mix(base.r), g: mix(base.g), b: mix(base.b), a: UInt8(alpha.rounded()))
    }

    /// Index of `level` in the ascending `levels` (nearest match), or nil without levels.
    public static func levelIndex(_ level: Double, in levels: [Double]) -> Int? {
        guard level.isFinite, !levels.isEmpty else { return nil }
        let distances: [Double] = levels.map { abs($0 - level) }
        guard let smallest = distances.min() else { return nil }
        return distances.firstIndex(of: smallest)
    }
}

/// Maps the colours of a pipeline PNG, coloured by its manifest `color_scale`, to the nuclide shades. Transparent
/// bins stay transparent; the remaining bins take the shades in ascending order, matching the contour levels.
public struct RasterRecolor: Equatable, Sendable {
    public struct Entry: Equatable, Sendable {
        public let source: LayerColor
        public let target: LayerColor
    }

    public let entries: [Entry]

    public init?(nuclide: String, bins: [ColorScaleBin]) {
        let visible: [ColorScaleBin] = bins.filter { $0.rgba.a > 0 }
        guard !visible.isEmpty else { return nil }
        entries = visible.enumerated().map { index, bin in
            Entry(source: bin.rgba, target: NuclidePalette.shade(nuclide, index: index, count: visible.count))
        }
    }

    /// Target of one straight-alpha pixel: the nearest source colour by RGB, with the pixel's coverage kept (an
    /// antialiased or downsampled edge pixel with half the bin alpha gets half the target alpha).
    public func map(_ pixel: LayerColor) -> LayerColor {
        guard pixel.a > 0, let entry = nearest(pixel) else { return LayerColor(r: 0, g: 0, b: 0, a: 0) }
        let coverage: Double = min(1, Double(pixel.a) / Double(max(1, entry.source.a)))
        let alpha: Double = (Double(entry.target.a) * coverage).rounded()
        return entry.target.withAlpha(UInt8(min(255, alpha)))
    }

    private func nearest(_ pixel: LayerColor) -> Entry? {
        func distance(_ entry: Entry) -> Int {
            let dr: Int = Int(pixel.r) - Int(entry.source.r)
            let dg: Int = Int(pixel.g) - Int(entry.source.g)
            let db: Int = Int(pixel.b) - Int(entry.source.b)
            return dr * dr + dg * dg + db * db
        }
        return entries.min { distance($0) < distance($1) }
    }

    /// Recolours a premultiplied RGBA8 buffer (the layout of a `CGContext` with `premultipliedLast`) in place.
    public func apply(premultipliedRGBA buffer: inout [UInt8]) {
        var cache: [UInt32: (UInt8, UInt8, UInt8, UInt8)] = [:]
        var offset = 0
        while offset + 3 < buffer.count {
            let alpha: UInt8 = buffer[offset + 3]
            if alpha == 0 {
                offset += 4
                continue
            }
            let red: UInt32 = UInt32(buffer[offset]) << 24
            let green: UInt32 = UInt32(buffer[offset + 1]) << 16
            let blue: UInt32 = UInt32(buffer[offset + 2]) << 8
            let key: UInt32 = red | green | blue | UInt32(alpha)
            let result: (UInt8, UInt8, UInt8, UInt8)
            if let cached = cache[key] {
                result = cached
            } else {
                func straight(_ channel: UInt8) -> UInt8 {
                    let value: Double = (Double(channel) * 255 / Double(alpha)).rounded()
                    return UInt8(min(255, value))
                }
                let pixel = LayerColor(r: straight(buffer[offset]), g: straight(buffer[offset + 1]),
                                       b: straight(buffer[offset + 2]), a: alpha)
                let mapped: LayerColor = map(pixel)
                func premultiplied(_ channel: UInt8) -> UInt8 {
                    UInt8((Double(channel) * Double(mapped.a) / 255).rounded())
                }
                result = (premultiplied(mapped.r), premultiplied(mapped.g), premultiplied(mapped.b), mapped.a)
                cache[key] = result
            }
            buffer[offset] = result.0
            buffer[offset + 1] = result.1
            buffer[offset + 2] = result.2
            buffer[offset + 3] = result.3
            offset += 4
        }
    }
}

/// Nuclide layers of an analysis import, grouped for the legend, toggles and AR labels.
public enum NuclideLayers {
    public static let notFoundText = "nenalezeno"

    public struct LegendEntry: Equatable, Sendable {
        public let nuclide: String
        public let color: LayerColor
        /// Shades of the levels, lowest first.
        public let shades: [LayerColor]
        public let levels: [Double]
        public let unit: String
        /// Indices into the layer collection (contours and raster) that one toggle switches together.
        public let layerIndices: [Int]
        /// The analysis did not find the nuclide (`present: false`) or no contour reached a level.
        public let found: Bool
        /// True when the import has a contour polygon for the nuclide.
        public let hasContours: Bool
        /// True when the toggle has something to show: a contour, or a raster of a nuclide not declared absent.
        public let canToggle: Bool
    }

    public struct Label: Equatable, Sendable {
        public let nuclide: String
        /// Index of the contour layer that carries the label.
        public let layerIndex: Int
        public let position: EN
        public let level: Double?
    }

    /// Nuclide name of a layer, or nil for dose layers.
    public static func nuclide(_ layer: DoseLayer) -> String? {
        guard let value = layer.properties["nuclide"]?.trimmingCharacters(in: .whitespaces), !value.isEmpty else { return nil }
        return value
    }

    public static func levels(_ text: String?) -> [Double] {
        guard let text else { return [] }
        let values: [Double] = text.split(separator: ",").compactMap { Double($0.trimmingCharacters(in: .whitespaces)) }
        return values.filter(\.isFinite).sorted()
    }

    /// Contour level of one feature layer (`level_cps`), or nil.
    public static func contourLevel(_ layer: DoseLayer) -> Double? {
        guard let text = layer.properties["level_cps"], let value = Double(text), value.isFinite else { return nil }
        return value
    }

    /// Default AR visibility: dose contour lines on, rasters, areas and nuclide layers off.
    public static func defaultVisible(_ layers: [DoseLayer]) -> Set<Int> {
        ARLayerVisibility.defaultVisible(layers)
    }

    /// Colour of a nuclide contour feature: the shade of its level among the layer's levels.
    public static func contourColor(_ layer: DoseLayer) -> LayerColor? {
        guard let name = nuclide(layer) else { return nil }
        let ladder: [Double] = Self.levels(layer.properties["levels"])
        guard let level = contourLevel(layer), let index = NuclidePalette.levelIndex(level, in: ladder) else {
            return NuclidePalette.base(name)
        }
        return NuclidePalette.shade(name, index: index, count: ladder.count)
    }

    /// Recolouring for a nuclide raster with a colour scale in its properties, or nil.
    public static func rasterRecolor(_ layer: DoseLayer) -> RasterRecolor? {
        guard layer.raster != nil, let name = nuclide(layer) else { return nil }
        return RasterRecolor(nuclide: name, bins: ColorScaleBin.decode(layer.properties["color_scale"]))
    }

    /// Legend key: the import batch (the part of `import_group` before the first "/") and the nuclide. Recordings
    /// made before nuclide groups existed stored "<batch>/<layer id>" per manifest layer, so the raster and the
    /// contours of one nuclide still meet in one entry.
    public static func groupKey(_ layer: DoseLayer, index: Int) -> String? {
        guard let name = nuclide(layer) else { return nil }
        guard let group = layer.properties["import_group"], !group.isEmpty else { return "layer-\(index)|\(name)" }
        let batch: String = group.split(separator: "/", maxSplits: 1, omittingEmptySubsequences: false).first.map(String.init) ?? group
        return "\(batch)|\(name)"
    }

    /// One entry per nuclide and import, in collection order.
    public static func legend(_ layers: [DoseLayer]) -> [LegendEntry] {
        var order: [String] = []
        var groups: [String: [Int]] = [:]
        for index in layers.indices {
            guard let key = groupKey(layers[index], index: index) else { continue }
            if groups[key] == nil { order.append(key) }
            groups[key, default: []].append(index)
        }
        return order.compactMap { key in
            guard let indices = groups[key], let first = indices.first, let name = nuclide(layers[first]) else { return nil }
            return entry(name, indices: indices, layers: layers)
        }
    }

    private static func entry(_ name: String, indices: [Int], layers: [DoseLayer]) -> LegendEntry {
        let members: [DoseLayer] = indices.map { layers[$0] }
        let contours: [DoseLayer] = members.filter { $0.raster == nil }
        let hasContours: Bool = contours.contains { layer in layer.polygons.contains { !$0.isEmpty } }
        var ladder: [Double] = members.lazy.map { Self.levels($0.properties["levels"]) }.first { !$0.isEmpty } ?? []
        if ladder.isEmpty {
            let bins: [ColorScaleBin] = members.lazy.map { ColorScaleBin.decode($0.properties["color_scale"]) }
                .first { !$0.isEmpty } ?? []
            ladder = bins.filter { $0.rgba.a > 0 }.compactMap(\.low)
        }
        let declaredAbsent: Bool = members.contains { $0.properties["present"] == "false" }
        let hasRaster: Bool = members.contains { $0.raster != nil }
        // Without contour layers a raster alone shows the nuclide; with (empty) contour layers no level was reached.
        let rasterOnly: Bool = hasRaster && contours.isEmpty
        let found: Bool = !declaredAbsent && (hasContours || rasterOnly)
        let canToggle: Bool = hasContours || (hasRaster && !declaredAbsent)
        let shades: [LayerColor] = ladder.indices.map { NuclidePalette.shade(name, index: $0, count: ladder.count) }
        let unit: String = members.first?.properties["unit"] ?? "counts/s"
        return LegendEntry(nuclide: name, color: NuclidePalette.base(name), shades: shades, levels: ladder, unit: unit,
                           layerIndices: indices, found: found, hasContours: hasContours, canToggle: canToggle)
    }

    /// Compact level range for the legend, for example "2–2000 counts/s" or "≥ 5 counts/s"; empty without levels.
    public static func levelSummary(_ entry: LegendEntry) -> String {
        func number(_ value: Double) -> String { String(format: "%g", value) }
        guard let lowest = entry.levels.first, let highest = entry.levels.last else { return "" }
        if entry.levels.count == 1 { return "≥ \(number(lowest)) \(entry.unit)" }
        return "\(number(lowest))–\(number(highest)) \(entry.unit)"
    }

    /// One AR label per nuclide and import: on the largest polygon of the highest contour level that has geometry.
    public static func labels(_ layers: [DoseLayer]) -> [Label] {
        var result: [Label] = []
        for entry in legend(layers) {
            let contourIndices: [Int] = entry.layerIndices.filter { index in
                layers[index].raster == nil && layers[index].polygons.contains { !($0.first?.isEmpty ?? true) }
            }
            let ranked: [Int] = contourIndices.sorted { left, right in
                (contourLevel(layers[left]) ?? -.infinity) < (contourLevel(layers[right]) ?? -.infinity)
            }
            guard let top = ranked.last else { continue }
            let polygons: [[[EN]]] = layers[top].polygons.filter { ($0.first?.count ?? 0) >= 3 }
            let areas: [Double] = polygons.map { abs(signedArea($0[0])) }
            guard let largest = areas.indices.max(by: { areas[$0] < areas[$1] }) else { continue }
            result.append(Label(nuclide: entry.nuclide, layerIndex: top, position: anchor(polygon: polygons[largest]),
                                level: contourLevel(layers[top])))
        }
        return result
    }

    /// Area centroid of the outer ring when it lies inside the polygon (not in a hole), otherwise the outer-ring
    /// vertex closest to it, which lies on the contour itself.
    public static func anchor(polygon: [[EN]]) -> EN {
        guard let outer = polygon.first else { return EN(e: 0, n: 0) }
        let centroid: EN = centroid(outer)
        if inside(centroid, ring: outer), !polygon.dropFirst().contains(where: { inside(centroid, ring: $0) }) {
            return centroid
        }
        return closestVertex(outer, to: centroid)
    }

    /// Anchor of a single ring without holes.
    public static func anchor(_ ring: [EN]) -> EN { anchor(polygon: [ring]) }

    private static func closestVertex(_ ring: [EN], to point: EN) -> EN {
        let distances: [Double] = ring.map { hypot($0.e - point.e, $0.n - point.n) }
        guard let closest = distances.indices.min(by: { distances[$0] < distances[$1] }) else { return point }
        return ring[closest]
    }

    private static func centroid(_ ring: [EN]) -> EN {
        let area: Double = signedArea(ring)
        var east = 0.0
        var north = 0.0
        for (start, end) in zip(ring, ring.dropFirst() + ring.prefix(1)) {
            let cross: Double = start.e * end.n - end.e * start.n
            east += (start.e + end.e) * cross
            north += (start.n + end.n) * cross
        }
        let fallbackEast: Double = ring.map(\.e).reduce(0, +) / Double(max(1, ring.count))
        let fallbackNorth: Double = ring.map(\.n).reduce(0, +) / Double(max(1, ring.count))
        return abs(area) > 1e-9
            ? EN(e: east / (6 * area), n: north / (6 * area))
            : EN(e: fallbackEast, n: fallbackNorth)
    }

    private static func signedArea(_ ring: [EN]) -> Double {
        var sum = 0.0
        for (start, end) in zip(ring, ring.dropFirst() + ring.prefix(1)) { sum += start.e * end.n - end.e * start.n }
        return sum / 2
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
