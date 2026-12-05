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
    /// Radius-independent band per layer; a radius change rewrites vertex positions in the existing mesh resource.
    private var warningBands: [WarningBand] = []
    /// One unit box shared by every isoline outline segment (scaled per segment) instead of one mesh per segment.
    private let segmentMesh = MeshResource.generateBox(size: 1)
    /// Shared meshes reused by every ground-point marker pole and base.
    private let markerPoleMesh = MeshResource.generateBox(size: SIMD3<Float>(0.04, 0.9, 0.04))
    private let markerBaseMesh = MeshResource.generateBox(size: SIMD3<Float>(0.3, 0.01, 0.3))
    /// Shown-only site markers (TEST) stand three times as tall as a control point, so they read from afar.
    private let siteMarkerPoleMesh = MeshResource.generateBox(size: SIMD3<Float>(0.08, 3, 0.08))
    private let siteMarkerBaseMesh = MeshResource.generateBox(size: SIMD3<Float>(0.6, 0.01, 0.6))
    private let warningMaterial: UnlitMaterial = {
        var material = UnlitMaterial(color: UIColor.systemCyan.withAlphaComponent(0.12))
        material.faceCulling = .none
        return material
    }()
    private var layers: [DoseLayer] = []
    private var lastRadius = -1.0
    private var lastOpacity: Double?
    private var lastVisibleLayers: Set<Int>?
    private var textureTask: Task<Void, Never>?
    private var textureGeneration = 0
    private var loadedTextures: Set<Int> = []
    private var attachedTextures: Set<Int> = []
    private var suspended = false
    private let warningHeight: Float = 0.025
    private let markerRoot = Entity()
    private var markerVisuals: [String: [ModelEntity]] = [:]
    private var markerPositions: [String: EN] = [:]
    private var lastSampled: Set<String>?
    private var lastRecommendedID: String?
    private var lastCalibrated: Bool?
    private var lastMarkerVisibility = ""
    private let outlineHeight: Float = 0.05
    var visibleLayers: Set<Int> = []
    /// Boundary walls (issue #102): one entity per wall plan under `wallRoot`, keyed by `WallPlan.key`.
    private var wallRoot = Entity()
    private var wallEntities: [String: Entity] = [:]
    private(set) var wallPlans: [WallPlan] = []
    /// Level chosen per wall key; walls without an entry use their highest level.
    private(set) var wallLevels: [String: Double] = [:]
    var visibleWalls: Set<String> = []
    private var lastVisibleWalls: Set<String>?
    /// Wall materials shared per colour, so walls of one nuclide reuse one body and one edge material.
    private var wallMaterials: [String: (body: UnlitMaterial, edge: UnlitMaterial)] = [:]
    /// Vertices in the wall meshes built by the last `load` or level change, for diagnostics.
    private(set) var wallVertexCount = 0

    struct DiagnosticsCounts {
        let entities: Int
        let textures: Int
        let warningMeshes: Int
        let markers: Int
    }

    struct Marker {
        let id: String
        /// Human label drawn above the marker ("Survey mark A"); `id` stays the key.
        let label: String
        let map: EN
        /// A shown-only site marker (TEST): taller pole in its own colour, never recoloured as sampled/recommended.
        var isSiteMarker = false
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

    static func uiColor(_ color: LayerColor, alpha: CGFloat? = nil) -> UIColor {
        let channels: [CGFloat] = [color.r, color.g, color.b].map { CGFloat($0) / 255 }
        let opacity: CGFloat = alpha ?? CGFloat(color.a) / 255
        return UIColor(red: channels[0], green: channels[1], blue: channels[2], alpha: opacity)
    }

    /// Outline colour of a layer: the nuclide shade of its level, otherwise the dose colour.
    static func outlineColor(_ layer: DoseLayer) -> UIColor {
        guard let shade = NuclideLayers.contourColor(layer) else { return color(layer.levelMicroSvPerHour) }
        return uiColor(shade, alpha: 1)
    }

    /// Fill colour of a layer: nuclide fills are lighter than dose fills, so overlapping contours stay readable.
    static func fillColor(_ layer: DoseLayer) -> UIColor {
        guard let shade = NuclideLayers.contourColor(layer) else {
            return color(layer.levelMicroSvPerHour).withAlphaComponent(0.3)
        }
        return uiColor(shade, alpha: 0.22)
    }

    func load(_ layers: [DoseLayer]) {
        // Re-applying the same collection keeps the existing entities, textures and layer visibility.
        guard self.layers != layers else { return }
        cancelTextures()
        self.layers = layers
        loadedTextures.removeAll()
        attachedTextures.removeAll()
        visibleLayers = NuclideLayers.defaultVisible(layers)
        pivot = layers.first?.polygons.first?.first?.first ?? EN(e: 0, n: 0)
        // Dropping every reference releases the old meshes, materials and textures together with their entities.
        root.children.removeAll()
        entities.removeAll()
        warning.children.removeAll()
        warningEntities.removeAll()
        warningBands.removeAll()
        for (index, layer) in layers.enumerated() {
            let entity = Entity()
            let outlineMaterial = UnlitMaterial(color: Self.outlineColor(layer))
            for polygon in layer.raster == nil ? layer.polygons : [] {
                let vertices = OverlayGeometry.triangles(rings: polygon)
                if !vertices.isEmpty {
                    var descriptor = MeshDescriptor(name: "isoline-\(index)")
                    let height = Float(index) / Float(max(1, layers.count)) * 0.015
                    descriptor.positions = MeshBuffers.Positions(vertices.map { SIMD3(Float($0.e - pivot.e), height, -Float($0.n - pivot.n)) })
                    descriptor.normals = MeshBuffers.Normals(Array(repeating: SIMD3<Float>(0, 1, 0), count: vertices.count))
                    descriptor.primitives = .triangles(vertices.indices.map { UInt32($0) })
                    if let mesh = try? MeshResource.generate(from: [descriptor]) {
                        var material = UnlitMaterial(color: Self.fillColor(layer))
                        material.faceCulling = .none
                        entity.addChild(ModelEntity(mesh: mesh, materials: [material]))
                    }
                }
                for ring in polygon {
                    for (start, end) in zip(ring, ring.dropFirst()) {
                        if let segment = segment(start, end, width: 0.08, material: outlineMaterial) { entity.addChild(segment) }
                    }
                }
            }
            root.addChild(entity)
            entities.append(entity)
        }
        addNuclideLabels(layers)
        loadWalls(layers)
        warning = Entity()
        warningBands = layers.map { WarningBand(rings: $0.polygons.flatMap { $0 }) }
        warningEntities = warningBands.map { _ in
            let entity = ModelEntity()
            warning.addChild(entity)
            return entity
        }
        root.addChild(warning)
        lastRadius = -1
        lastOpacity = nil
        lastVisibleLayers = nil
        lastVisibleWalls = nil
        root.isEnabled = false
        startTextures()
    }

    /// Rebuilds every wall. Walls known before keep their visibility and level; new walls start in their default
    /// state (on for found nuclides, off for dose).
    private func loadWalls(_ layers: [DoseLayer]) {
        let previousKeys: Set<String> = Set(wallPlans.map(\.key))
        let plans: [WallPlan] = BoundaryWalls.plans(layers, chosenLevels: wallLevels)
        let keys: Set<String> = Set(plans.map(\.key))
        let added: [String] = plans.filter { !previousKeys.contains($0.key) && $0.defaultVisible }.map(\.key)
        visibleWalls = visibleWalls.intersection(previousKeys).intersection(keys).union(added)
        wallLevels = wallLevels.filter { keys.contains($0.key) }
        wallPlans = plans
        wallMaterials.removeAll()
        wallEntities.removeAll()
        wallRoot = Entity()
        for plan in plans {
            let entity: Entity = wallEntity(plan)
            wallRoot.addChild(entity)
            wallEntities[plan.key] = entity
        }
        wallVertexCount = countWallVertices()
        root.addChild(wallRoot)
    }

    /// Builds the wall of one key again from another contour level of the same group.
    func setWallLevel(_ key: String, level: Double) {
        guard let current = wallPlans.firstIndex(where: { $0.key == key }), wallPlans[current].level != level else { return }
        wallLevels[key] = level
        guard let plan = BoundaryWalls.plans(layers, chosenLevels: wallLevels).first(where: { $0.key == key }) else { return }
        wallPlans[current] = plan
        wallEntities[key]?.removeFromParent()
        let entity: Entity = wallEntity(plan)
        entity.isEnabled = visibleWalls.contains(key)
        wallRoot.addChild(entity)
        wallEntities[key] = entity
        wallVertexCount = countWallVertices()
    }

    private func countWallVertices() -> Int {
        wallPlans.reduce(0) { $0 + 8 * $1.segmentCount }
    }

    private func wallColor(_ plan: WallPlan) -> LayerColor {
        if let nuclide = plan.nuclide { return NuclidePalette.base(nuclide) }
        let color: UIColor = Self.color(plan.level)
        var red: CGFloat = 0
        var green: CGFloat = 0
        var blue: CGFloat = 0
        var alpha: CGFloat = 0
        _ = color.getRed(&red, green: &green, blue: &blue, alpha: &alpha)
        func channel(_ value: CGFloat) -> UInt8 { UInt8(max(0, min(255, (value * 255).rounded()))) }
        return LayerColor(r: channel(red), g: channel(green), b: channel(blue), a: 255)
    }

    private func wallMaterial(_ color: LayerColor) -> (body: UnlitMaterial, edge: UnlitMaterial) {
        let key = "\(color.r)-\(color.g)-\(color.b)"
        if let cached = wallMaterials[key] { return cached }
        var body = UnlitMaterial(color: Self.uiColor(color, alpha: 0.28))
        body.faceCulling = .none
        var edge = UnlitMaterial(color: Self.uiColor(color, alpha: 0.9))
        edge.faceCulling = .none
        let pair = (body: body, edge: edge)
        wallMaterials[key] = pair
        return pair
    }

    private func wallMeshResource(_ mesh: WallMesh, name: String) -> MeshResource? {
        guard !mesh.indices.isEmpty else { return nil }
        var descriptor = MeshDescriptor(name: name)
        descriptor.positions = MeshBuffers.Positions(mesh.positions)
        descriptor.normals = MeshBuffers.Normals(mesh.normals)
        descriptor.primitives = .triangles(mesh.indices)
        return try? MeshResource.generate(from: [descriptor])
    }

    /// A translucent, double-sided wall with a stronger band along its top edge and a short label above it.
    private func wallEntity(_ plan: WallPlan) -> Entity {
        let holder = Entity()
        let color: LayerColor = wallColor(plan)
        let materials = wallMaterial(color)
        let top: Double = BoundaryWalls.height
        let edgeBottom: Double = top - BoundaryWalls.edgeBand
        let bodyMesh: WallMesh = BoundaryWalls.mesh(rings: plan.rings, pivot: pivot, bottom: 0, top: edgeBottom)
        let edgeMesh: WallMesh = BoundaryWalls.mesh(rings: plan.rings, pivot: pivot, bottom: edgeBottom, top: top)
        if let mesh = wallMeshResource(bodyMesh, name: "wall-body") {
            holder.addChild(ModelEntity(mesh: mesh, materials: [materials.body]))
        }
        if let mesh = wallMeshResource(edgeMesh, name: "wall-edge") {
            holder.addChild(ModelEntity(mesh: mesh, materials: [materials.edge]))
        }
        if let point = BoundaryWalls.labelPoint(plan) {
            let text: MeshResource = MeshResource.generateText(plan.title, extrusionDepth: 0.004,
                                                               font: .boldSystemFont(ofSize: 0.25))
            let label = ModelEntity(mesh: text, materials: [UnlitMaterial(color: Self.uiColor(color, alpha: 1))])
            let center: SIMD3<Float> = text.bounds.center
            label.position = SIMD3(-center.x, 0, 0)
            let labelHolder = Entity()
            labelHolder.position = SIMD3(Float(point.e - pivot.e), Float(top + 0.3), -Float(point.n - pivot.n))
            labelHolder.components.set(BillboardComponent())
            labelHolder.addChild(label)
            holder.addChild(labelHolder)
        }
        holder.isEnabled = visibleWalls.contains(plan.key)
        return holder
    }

    /// One short label with the nuclide name above the largest polygon of its highest contour level. It is a child of
    /// that layer's entity, so it follows the nuclide toggle and the layer opacity.
    private func addNuclideLabels(_ layers: [DoseLayer]) {
        let labels: [NuclideLayers.Label] = NuclideLayers.labels(layers)
        for label in labels where entities.indices.contains(label.layerIndex) {
            let mesh = MeshResource.generateText(label.nuclide, extrusionDepth: 0.004, font: .boldSystemFont(ofSize: 0.3))
            let color: UIColor = Self.uiColor(NuclidePalette.base(label.nuclide), alpha: 1)
            let text = ModelEntity(mesh: mesh, materials: [UnlitMaterial(color: color)])
            let center: SIMD3<Float> = mesh.bounds.center
            text.position = SIMD3(-center.x, 0, 0)
            let holder = Entity()
            holder.position = SIMD3(Float(label.position.e - pivot.e), 1.2, -Float(label.position.n - pivot.n))
            holder.components.set(BillboardComponent())
            holder.addChild(text)
            entities[label.layerIndex].addChild(holder)
        }
        labelCount = labels.count
    }

    /// Number of nuclide labels placed by the last `load`, for diagnostics.
    private(set) var labelCount = 0

    deinit { textureTask?.cancel() }

    /// Stops texture work while the app is inactive; rasters not yet loaded are decoded again on `resume`.
    func suspend() {
        suspended = true
        cancelTextures()
    }

    func resume() {
        suspended = false
        startTextures()
    }

    private func cancelTextures() {
        textureGeneration += 1
        textureTask?.cancel()
        textureTask = nil
    }

    /// Decodes rasters one at a time off the main actor (see `RasterImageDecoder`) and attaches them when ready.
    /// A load, clear or suspend bumps the generation, so a late result from an older task is dropped.
    private func startTextures() {
        guard !suspended, textureTask == nil else { return }
        let pending = layers.indices.filter { layers[$0].raster != nil && !loadedTextures.contains($0) }
        guard !pending.isEmpty else { return }
        let generation = textureGeneration
        let snapshot = layers
        let pivot = pivot
        let count = snapshot.filter { $0.raster != nil }.count
        textureTask = Task { [weak self] in
            for index in pending {
                guard let raster = snapshot[index].raster else { continue }
                let recolor: RasterRecolor? = NuclideLayers.rasterRecolor(snapshot[index])
                let entity = await GroundTexture.entity(raster, pivot: pivot,
                    height: -0.02 + Float(index) / Float(max(1, snapshot.count)) * 0.01, rasterCount: count,
                    recolor: recolor)
                guard let self, !Task.isCancelled, self.textureGeneration == generation else { return }
                if let entity {
                    self.entities[index].addChild(entity)
                    self.attachedTextures.insert(index)
                }
                self.loadedTextures.insert(index)
            }
            guard let self, self.textureGeneration == generation else { return }
            self.textureTask = nil
        }
    }

    private func segment(_ start: EN, _ end: EN, width: Double, material: UnlitMaterial) -> ModelEntity? {
        let length = hypot(end.e - start.e, end.n - start.n)
        guard length > 0.0001, length < 10000 else { return nil }
        let entity = ModelEntity(mesh: segmentMesh, materials: [material])
        entity.scale = SIMD3(Float(length), 0.015, Float(width))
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
        if lastVisibleLayers != visibleLayers {
            for (index, entity) in entities.enumerated() { entity.isEnabled = visibleLayers.contains(index) }
            for (index, entity) in warningEntities.enumerated() { entity.isEnabled = visibleLayers.contains(index) }
            lastVisibleLayers = visibleLayers
        }
        if lastVisibleWalls != visibleWalls {
            for (key, entity) in wallEntities { entity.isEnabled = visibleWalls.contains(key) }
            lastVisibleWalls = visibleWalls
        }
        if lastOpacity != opacity {
            for entity in entities { entity.components.set(OpacityComponent(opacity: Float(opacity))) }
            wallRoot.components.set(OpacityComponent(opacity: Float(opacity)))
            warning.components.set(OpacityComponent(opacity: Float(opacity)))
            lastOpacity = opacity
        }
        if lastRadius != renderedRadius {
            for (index, band) in warningBands.enumerated() {
                guard updateWarning(warningEntities[index], band: band, index: index, radius: renderedRadius) else {
                    root.isEnabled = false
                    return
                }
            }
            lastRadius = renderedRadius
        }
    }

    /// Writes the band for `radius` into the layer's warning mesh. The first call creates the mesh resource, later
    /// calls replace its contents in place, so changing the radius does not allocate new resources per layer.
    private func updateWarning(_ entity: ModelEntity, band: WarningBand, index: Int, radius: Double) -> Bool {
        let vertices = band.vertices(radius: radius)
        guard !vertices.isEmpty else {
            entity.model = nil
            return true
        }
        let height = warningHeight + Float(index) / Float(max(1, layers.count)) * 0.01
        var part = MeshResource.Part(id: "band", materialIndex: 0)
        part.positions = MeshBuffers.Positions(vertices.map { SIMD3(Float($0.e - pivot.e), height, -Float($0.n - pivot.n)) })
        part.normals = MeshBuffers.Normals(Array(repeating: SIMD3<Float>(0, 1, 0), count: vertices.count))
        part.triangleIndices = MeshBuffers.TriangleIndices(vertices.indices.map { UInt32($0) })
        var contents = MeshResource.Contents()
        contents.models = MeshModelCollection([MeshResource.Model(id: "warning", parts: [part])])
        contents.instances = MeshInstanceCollection([MeshResource.Instance(id: "warning", model: "warning")])
        do {
            if let mesh = entity.model?.mesh {
                try mesh.replace(with: contents)
            } else {
                entity.model = ModelComponent(mesh: try MeshResource.generate(from: contents), materials: [warningMaterial])
            }
        } catch {
            return false
        }
        return true
    }

    /// Builds one pole and base per known ground point, in the site frame (origin at the site origin).
    func loadMarkers(_ markers: [Marker]) {
        markerRoot.children.removeAll()
        markerVisuals = [:]
        markerPositions = [:]
        lastSampled = nil
        lastRecommendedID = nil
        lastCalibrated = nil
        for marker in markers {
            if marker.isSiteMarker {
                markerRoot.addChild(siteMarkerEntity(marker))
                continue
            }
            let holder = Entity()
            holder.position = SIMD3(Float(marker.map.e), 0, -Float(marker.map.n))
            let pole = ModelEntity(mesh: markerPoleMesh, materials: [UnlitMaterial(color: .systemOrange)])
            pole.position = SIMD3(0, 0.45, 0)
            let base = ModelEntity(mesh: markerBaseMesh, materials: [UnlitMaterial(color: .systemOrange)])
            base.position = SIMD3(0, 0.005, 0)
            holder.addChild(pole)
            holder.addChild(base)
            let label = ModelEntity(mesh: .generateText(marker.label, extrusionDepth: 0.002, font: .boldSystemFont(ofSize: 0.12)),
                                    materials: [UnlitMaterial(color: .white)])
            label.position = SIMD3(0.06, 0.95, 0)
            label.components.set(BillboardComponent())
            holder.addChild(label)
            markerRoot.addChild(holder)
            markerVisuals[marker.id] = [pole, base]
            markerPositions[marker.id] = marker.map
        }
        let siteMarkers = markers.filter(\.isSiteMarker).count
        FieldDiagnostics.log.record("ar_marker_load", ["count": String(markers.count - siteMarkers),
                                                       "site_markers": String(siteMarkers),
                                                       "visibility": "all_ground_points"])
    }

    /// A 3 m magenta pole with a large label; it only marks a place and is not tracked as a control point.
    private func siteMarkerEntity(_ marker: Marker) -> Entity {
        let holder = Entity()
        holder.position = SIMD3(Float(marker.map.e), 0, -Float(marker.map.n))
        let material = UnlitMaterial(color: .systemPink)
        let pole = ModelEntity(mesh: siteMarkerPoleMesh, materials: [material])
        pole.position = SIMD3(0, 1.5, 0)
        let base = ModelEntity(mesh: siteMarkerBaseMesh, materials: [material])
        base.position = SIMD3(0, 0.005, 0)
        let text = MeshResource.generateText(marker.label, extrusionDepth: 0.004, font: .boldSystemFont(ofSize: 0.3))
        let label = ModelEntity(mesh: text, materials: [material])
        label.position = SIMD3(0.1, 3.1, 0)
        label.components.set(BillboardComponent())
        holder.addChild(pole)
        holder.addChild(base)
        holder.addChild(label)
        return holder
    }

    /// Every ground point is shown, regardless of capture range. GPS/compass placement is dimmed until calibrated.
    func updateMarkers(alignment: Alignment, groundHeight: Float?, sampled: Set<String>, enabled: Bool,
                       recommendedID: String? = nil, calibrated: Bool = false) {
        guard enabled, let groundHeight, groundHeight.isFinite else {
            setMarkerVisibility(false, reason: enabled ? "no_ground" : "tracking_replay_or_alignment", calibrated: calibrated)
            return
        }
        let position = alignment.toAR(EN(e: 0, n: 0))
        guard hypot(position.x, position.y) < 2000 else {
            setMarkerVisibility(false, reason: "alignment_out_of_bounds", calibrated: calibrated)
            return
        }
        setMarkerVisibility(true, reason: "all_ground_points", calibrated: calibrated)
        markerRoot.position = SIMD3(Float(position.x), groundHeight, -Float(position.y))
        markerRoot.orientation = simd_quatf(angle: -Float(alignment.theta), axis: SIMD3(0, 1, 0))
        guard lastSampled != sampled || lastRecommendedID != recommendedID || lastCalibrated != calibrated else { return }
        markerRoot.components.set(OpacityComponent(opacity: calibrated ? 1 : 0.35))
        for (id, visuals) in markerVisuals {
            let color: UIColor = sampled.contains(id) ? .systemGreen : id == recommendedID ? .systemBlue : .systemOrange
            for visual in visuals { visual.model?.materials = [UnlitMaterial(color: color)] }
        }
        lastSampled = sampled
        lastRecommendedID = recommendedID
        lastCalibrated = calibrated
    }

    private func setMarkerVisibility(_ visible: Bool, reason: String, calibrated: Bool) {
        markerRoot.isEnabled = visible
        let state = "\(visible):\(reason):\(calibrated)"
        guard state != lastMarkerVisibility else { return }
        lastMarkerVisibility = state
        FieldDiagnostics.log.record("ar_marker_visibility", ["visible": String(visible), "reason": reason,
            "placement": calibrated ? "control_fit" : "approximate", "count": String(markerVisuals.count)])
    }

    func diagnosticsCounts() -> DiagnosticsCounts {
        let layerChildren = entities.reduce(0) { $0 + $1.children.count }
        let markerChildren = markerRoot.children.reduce(0) { $0 + 1 + $1.children.count }
        // Wall holder, body, edge and label holder with its text.
        let wallChildren: Int = wallEntities.values.reduce(0) { total, wall in
            total + 1 + wall.children.reduce(0) { $0 + 1 + $1.children.count }
        }
        // anchor + root + layer holders + layer children + warning root + warning entities + marker root + markers
        // + wall root + walls.
        let totalEntities = 5 + entities.count + layerChildren + warningEntities.count + markerChildren + wallChildren
        let warningMeshes = warningEntities.reduce(0) { $0 + ($1.model?.mesh == nil ? 0 : 1) }
        return DiagnosticsCounts(
            entities: totalEntities,
            textures: attachedTextures.count,
            warningMeshes: warningMeshes,
            markers: markerVisuals.count
        )
    }

    func toggle(_ index: Int) {
        if visibleLayers.contains(index) { visibleLayers.remove(index) } else { visibleLayers.insert(index) }
    }
}
