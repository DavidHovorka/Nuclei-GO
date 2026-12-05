import HotspotCore
import SwiftUI

struct LayerListView: View {
    @ObservedObject var model: FieldModel

    /// Layer indices grouped as the toggles show them: one toggle per imported file or results layer group.
    static func groups(_ layers: [DoseLayer]) -> [[Int]] {
        var order: [String] = []
        var entries: [String: [Int]] = [:]
        for index in layers.indices {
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
                    Text("\(layer.properties["nuclide"] ?? "") \(levels) \(layer.properties["unit"] ?? "µSv/h")")
                        .font(.caption)
                    if layer.raster != nil { Text("Ground raster").font(.caption) }
                }
            }
        }
        Button("Clear all layers", role: .destructive) { model.clearLayers() }
            .disabled(model.recording || model.busy || model.replayLoaded)
    }
}
