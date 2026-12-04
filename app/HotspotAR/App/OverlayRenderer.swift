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
    private var layers: [DoseLayer] = []
    private var lastRadius = -1.0
    var visibleLayers: Set<Int> = []

    init(view: ARView) {
        anchor.addChild(root)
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
            for polygon in layer.polygons {
                let vertices = OverlayGeometry.triangles(rings: polygon)
                if !vertices.isEmpty {
                    var descriptor = MeshDescriptor(name: "isoline-\(index)")
                    descriptor.positions = MeshBuffers.Positions(vertices.map { SIMD3(Float($0.e - pivot.e), Float(index) * 0.006, -Float($0.n - pivot.n)) })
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
        root.addChild(warning)
        lastRadius = -1
        root.isEnabled = false
    }

    private func segment(_ start: EN, _ end: EN, width: Double, color: UIColor) -> Entity {
        let length = hypot(end.e - start.e, end.n - start.n)
        guard length > 0.0001, length < 10000 else { return Entity() }
        let mesh = MeshResource.generateBox(size: SIMD3(Float(length), 0.015, Float(width)))
        let entity = ModelEntity(mesh: mesh, materials: [UnlitMaterial(color: color)])
        entity.position = SIMD3(Float((start.e + end.e) / 2 - pivot.e), 0.04, -Float((start.n + end.n) / 2 - pivot.n))
        entity.orientation = simd_quatf(angle: Float(atan2(end.n - start.n, end.e - start.e)), axis: SIMD3(0, 1, 0))
        return entity
    }

    func update(alignment: Alignment, groundHeight: Float?, radius: Double, opacity: Double, enabled: Bool) {
        guard enabled, let groundHeight, radius.isFinite, radius <= 20 else { root.isEnabled = false; return }
        let position = alignment.toAR(pivot)
        guard hypot(position.x, position.y) < 2000 else { root.isEnabled = false; return }
        root.isEnabled = true
        root.position = SIMD3(Float(position.x), groundHeight + 0.025, -Float(position.y))
        root.orientation = simd_quatf(angle: -Float(alignment.theta), axis: SIMD3(0, 1, 0))
        for (index, entity) in entities.enumerated() {
            entity.isEnabled = visibleLayers.contains(index)
            entity.components.set(OpacityComponent(opacity: Float(opacity)))
        }
        if abs(lastRadius - radius) > 0.5 {
            warning.children.removeAll()
            for (index, layer) in layers.enumerated() where visibleLayers.contains(index) {
                for polygon in layer.polygons {
                    for ring in polygon {
                        for (start, end) in zip(ring, ring.dropFirst()) {
                            warning.addChild(segment(start, end, width: max(0.1, 2 * radius), color: UIColor.systemCyan.withAlphaComponent(0.12)))
                        }
                    }
                }
            }
            lastRadius = radius
        }
        warning.components.set(OpacityComponent(opacity: Float(opacity)))
    }

    func toggle(_ index: Int) {
        if visibleLayers.contains(index) { visibleLayers.remove(index) } else { visibleLayers.insert(index) }
        lastRadius = -1
    }
}
