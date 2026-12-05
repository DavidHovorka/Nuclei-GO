import HotspotCore
import SwiftUI

struct LayerListView: View {
    @ObservedObject var model: FieldModel

    /// Layer indices grouped as the toggles show them: one toggle per imported file or results layer group.
    /// Nuclide layers are listed separately in the legend, one toggle per nuclide.
    static func groups(_ layers: [DoseLayer]) -> [[Int]] {
        var order: [String] = []
        var entries: [String: [Int]] = [:]
        for index in layers.indices where NuclideLayers.nuclide(layers[index]) == nil {
            let key = layers[index].properties["import_group"] ?? "bundled-\(index)"
            if entries[key] == nil { order.append(key) }
            entries[key, default: []].append(index)
        }
        return order.compactMap { entries[$0] }
    }

    var body: some View {
        ForEach(Self.groups(model.layers), id: \.self) { indices in
            let layer = model.layers[indices[0]]
            Toggle(isOn: Binding(get: { indices.contains { model.layerVisible($0) } }, set: { enabled in
                for index in indices where model.layerVisible(index) != enabled { model.toggleLayer(index) }
            })) {
                VStack(alignment: .leading) {
                    Text(layer.properties["title"] ?? layer.id)
                    let levels = layer.properties["levels"] ?? indices.compactMap {
                        model.layers[$0].properties["level_cps"] ?? model.layers[$0].properties["level_uSv_h"]
                    }.joined(separator: ", ")
                    Text("\(levels) \(layer.properties["unit"] ?? "µSv/h")")
                        .font(.caption)
                    if layer.raster != nil { Text("Ground raster").font(.caption) }
                }
            }
            if let plan = model.wallPlan(forLayer: indices[0]) { WallControls(model: model, plan: plan) }
        }
        let legend: [NuclideLayers.LegendEntry] = NuclideLayers.legend(model.layers)
        if !legend.isEmpty {
            Text("Radionuklidy").font(.subheadline.weight(.semibold))
            ForEach(legend, id: \.layerIndices) { entry in
                NuclideLegendRow(model: model, entry: entry)
            }
        }
        Button("Clear all layers", role: .destructive) { model.clearLayers() }
            .disabled(model.recording || model.busy || model.replayLoaded)
    }
}

/// One nuclide: its colour, the shades of its levels and one toggle for its raster and contours.
private struct NuclideLegendRow: View {
    @ObservedObject var model: FieldModel
    let entry: NuclideLayers.LegendEntry

    var body: some View {
        if entry.canToggle {
            Toggle(isOn: Binding(get: { entry.layerIndices.contains { model.layerVisible($0) } },
                                 set: { model.setNuclideVisible(entry, $0) })) { details }
        } else {
            details
        }
        if let first = entry.layerIndices.first, let plan = model.wallPlan(forLayer: first) {
            WallControls(model: model, plan: plan)
        }
    }

    private var details: some View {
        VStack(alignment: .leading, spacing: 3) {
            HStack(spacing: 6) {
                Circle().fill(Color(OverlayRenderer.uiColor(entry.color, alpha: 1))).frame(width: 10, height: 10)
                Text(entry.nuclide)
                if !entry.found { Text(NuclideLayers.notFoundText).foregroundStyle(.secondary) }
            }
            if entry.found {
                HStack(spacing: 6) {
                    HStack(spacing: 1) {
                        ForEach(entry.shades.indices, id: \.self) { index in
                            Rectangle().fill(Color(OverlayRenderer.uiColor(entry.shades[index], alpha: 1)))
                                .frame(width: 10, height: 8)
                        }
                    }
                    Text(NuclideLayers.levelSummary(entry)).font(.caption).foregroundStyle(.secondary)
                }
            }
        }
    }
}

/// Wall toggle of one nuclide or dose group, and the level the wall is built from when there are several.
private struct WallControls: View {
    @ObservedObject var model: FieldModel
    let plan: WallPlan

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Toggle("Stěny", isOn: Binding(get: { model.wallVisible(plan.key) }, set: { model.setWallVisible(plan, $0) }))
            if plan.levels.count > 1, model.wallVisible(plan.key) {
                Picker("Stěna na úrovni", selection: Binding(get: { plan.level ?? plan.levels.last ?? 0 },
                                                             set: { model.setWallLevel(plan, $0) })) {
                    ForEach(plan.levels, id: \.self) { level in
                        Text(BoundaryWalls.levelText(level, unit: plan.unit)).tag(level)
                    }
                }
                .pickerStyle(.menu)
            }
        }
        .font(.subheadline)
        .padding(.leading, 18)
    }
}
