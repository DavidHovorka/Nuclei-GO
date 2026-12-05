import HotspotCore
import HotspotSupport
import RealityKit
import UIKit

@MainActor
final class OverlayRenderer {
    private let anchor = AnchorEntity(world: .zero)
    private let root = Entity()
    private var pivot = EN(e: 0, n: 0)
    private var entities: [Entity] = []
    private var warning = Entity()
    private var warningEntities: [ModelEntity] = []
    private var layers: [DoseLayer] = []
    private var lastRadius = -1.0
    private let warningHeight: Float = 0.025
    private let markerRoot = Entity()
    private var markerVisuals: [String: [ModelEntity]] = [:]
    private var markerPositions: [String: EN] = [:]
    private var lastSampled: Set<String>?
    private let outlineHeight: Float = 0.05
    var visibleLayers: Set<Int> = []

    struct Marker {
        let id: String
        let map: EN
    }

    init(view: ARView) {
        anchor.addChild(root)
        anchor.addChild(markerRoot)
        markerRoot.isEnabled = false
        view.scene.addAnchor(anchor)
    }

    static func color(_ level: Double?) -> UIColor {
        guard let level else { return .systemPurple }
        if level >= 100 { return .systemRed }
        if level >= 10 { return .systemOrange }
        return .systemYellow
    }

    func load(_ layers: [DoseLayer]) {
        self.layers = layers
        visibleLayers = Set(layers.indices)
        pivot = layers.first?.polygons.first?.first?.first ?? EN(e: 0, n: 0)
        root.children.removeAll()
        entities = []
        for (index, layer) in layers.enumerated() {
            let entity = Entity()
            if let raster = layer.raster, let texture = GroundTexture.entity(raster, pivot: pivot,
                height: -0.02 + Float(index) / Float(max(1, layers.count)) * 0.01) { entity.addChild(texture) }
            for polygon in layer.raster == nil ? layer.polygons : [] {
                let vertices = OverlayGeometry.triangles(rings: polygon)
                if !vertices.isEmpty {
                    var descriptor = MeshDescriptor(name: "isoline-\(index)")
                    let height = Float(index) / Float(max(1, layers.count)) * 0.015
                    descriptor.positions = MeshBuffers.Positions(vertices.map { SIMD3(Float($0.e - pivot.e), height, -Float($0.n - pivot.n)) })
                    descriptor.normals = MeshBuffers.Normals(Array(repeating: SIMD3<Float>(0, 1, 0), count: vertices.count))
                    descriptor.primitives = .triangles(vertices.indices.map { UInt32($0) })
                    if let mesh = try? MeshResource.generate(from: [descriptor]) {
                        var material = UnlitMaterial(color: Self.color(layer.levelMicroSvPerHour).withAlphaComponent(0.3))
                        material.faceCulling = .none
                        entity.addChild(ModelEntity(mesh: mesh, materials: [material]))
                    }
                }
                for ring in polygon {
                    for (start, end) in zip(ring, ring.dropFirst()) {
                        entity.addChild(segment(start, end, width: 0.08, color: Self.color(layer.levelMicroSvPerHour)))
                    }
                }
            }
            root.addChild(entity)
            entities.append(entity)
        }
        warning = Entity()
        warningEntities = layers.map { _ in
            let entity = ModelEntity()
            warning.addChild(entity)
            return entity
        }
        root.addChild(warning)
        lastRadius = -1
        root.isEnabled = false
    }

    private func segment(_ start: EN, _ end: EN, width: Double, color: UIColor) -> Entity {
        let length = hypot(end.e - start.e, end.n - start.n)
        guard length > 0.0001, length < 10000 else { return Entity() }
        let mesh = MeshResource.generateBox(size: SIMD3(Float(length), 0.015, Float(width)))
        let entity = ModelEntity(mesh: mesh, materials: [UnlitMaterial(color: color)])
        entity.position = SIMD3(Float((start.e + end.e) / 2 - pivot.e), outlineHeight, -Float((start.n + end.n) / 2 - pivot.n))
        entity.orientation = simd_quatf(angle: Float(atan2(end.n - start.n, end.e - start.e)), axis: SIMD3(0, 1, 0))
        return entity
    }

    func update(alignment: Alignment, groundHeight: Float?, radius: Double, opacity: Double, enabled: Bool) {
        guard enabled, let groundHeight, groundHeight.isFinite, radius <= 20,
              let renderedRadius = OverlayGeometry.warningRadius(radius) else { root.isEnabled = false; return }
        let position = alignment.toAR(pivot)
        guard hypot(position.x, position.y) < 2000 else { root.isEnabled = false; return }
        root.isEnabled = true
        root.position = SIMD3(Float(position.x), groundHeight + 0.025, -Float(position.y))
        root.orientation = simd_quatf(angle: -Float(alignment.theta), axis: SIMD3(0, 1, 0))
        for (index, entity) in entities.enumerated() {
            entity.isEnabled = visibleLayers.contains(index)
            entity.components.set(OpacityComponent(opacity: Float(opacity)))
        }
        for (index, entity) in warningEntities.enumerated() {
            entity.isEnabled = visibleLayers.contains(index)
        }
        if lastRadius != renderedRadius {
            for (index, layer) in layers.enumerated() {
                let vertices = OverlayGeometry.boundaryBand(rings: layer.polygons.flatMap { $0 }, radius: renderedRadius)
                guard !vertices.isEmpty else { warningEntities[index].model = nil; continue }
                var descriptor = MeshDescriptor(name: "warning-\(index)")
                let height = warningHeight + Float(index) / Float(max(1, layers.count)) * 0.01
                descriptor.positions = MeshBuffers.Positions(vertices.map { SIMD3(Float($0.e - pivot.e), height, -Float($0.n - pivot.n)) })
                descriptor.normals = MeshBuffers.Normals(Array(repeating: SIMD3<Float>(0, 1, 0), count: vertices.count))
                descriptor.primitives = .triangles(vertices.indices.map { UInt32($0) })
                guard let mesh = try? MeshResource.generate(from: [descriptor]) else {
                    root.isEnabled = false
                    return
                }
                var material = UnlitMaterial(color: UIColor.systemCyan.withAlphaComponent(0.12))
                material.faceCulling = .none
                warningEntities[index].model = ModelComponent(mesh: mesh, materials: [material])
            }
            lastRadius = renderedRadius
        }
        warning.components.set(OpacityComponent(opacity: Float(opacity)))
    }


    /// Builds one pole and base per known ground point, in the site frame (origin at the site origin).
    func loadMarkers(_ markers: [Marker]) {
        markerRoot.children.removeAll()
        markerVisuals = [:]
        markerPositions = [:]
        lastSampled = nil
        for marker in markers {
            let holder = Entity()
            holder.position = SIMD3(Float(marker.map.e), 0, -Float(marker.map.n))
            let pole = ModelEntity(mesh: .generateBox(size: SIMD3(0.04, 0.9, 0.04)), materials: [UnlitMaterial(color: .systemOrange)])
            pole.position = SIMD3(0, 0.45, 0)
            let base = ModelEntity(mesh: .generateBox(size: SIMD3(0.3, 0.01, 0.3)), materials: [UnlitMaterial(color: .systemOrange)])
            base.position = SIMD3(0, 0.005, 0)
            holder.addChild(pole)
            holder.addChild(base)
            let label = ModelEntity(mesh: .generateText(marker.id, extrusionDepth: 0.002, font: .boldSystemFont(ofSize: 0.12)),
                                    materials: [UnlitMaterial(color: .white)])
            label.position = SIMD3(0.06, 0.95, 0)
            label.components.set(BillboardComponent())
            holder.addChild(label)
            markerRoot.addChild(holder)
            markerVisuals[marker.id] = [pole, base]
            markerPositions[marker.id] = marker.map
        }
    }

    /// Shows the known ground points in AR: green when already sampled, orange for the expected location of the rest.
    func updateMarkers(alignment: Alignment, groundHeight: Float?, sampled: Set<String>, enabled: Bool) {
        guard enabled, let groundHeight, groundHeight.isFinite else { markerRoot.isEnabled = false; return }
        let position = alignment.toAR(EN(e: 0, n: 0))
        guard hypot(position.x, position.y) < 2000 else { markerRoot.isEnabled = false; return }
        markerRoot.isEnabled = true
        markerRoot.position = SIMD3(Float(position.x), groundHeight, -Float(position.y))
        markerRoot.orientation = simd_quatf(angle: -Float(alignment.theta), axis: SIMD3(0, 1, 0))
        guard lastSampled != sampled else { return }
        for (id, visuals) in markerVisuals {
            let color: UIColor = sampled.contains(id) ? .systemGreen : .systemOrange
            for visual in visuals { visual.model?.materials = [UnlitMaterial(color: color)] }
        }
        lastSampled = sampled
    }

    func toggle(_ index: Int) {
        if visibleLayers.contains(index) { visibleLayers.remove(index) } else { visibleLayers.insert(index) }
    }
}
