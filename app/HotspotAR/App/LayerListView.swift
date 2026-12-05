import HotspotCore
import SwiftUI

struct LayerListView: View {
    @ObservedObject var model: FieldModel

    private var groups: [[Int]] {
        var order: [String] = []
        var entries: [String: [Int]] = [:]
        for index in model.layers.indices {
            let key = model.layers[index].properties["import_group"] ?? "bundled-\(index)"
            if entries[key] == nil { order.append(key) }
            entries[key, default: []].append(index)
        }
        return order.compactMap { entries[$0] }
    }

    var body: some View {
        ForEach(groups, id: \.self) { indices in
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
