import HotspotCore
import HotspotSupport
import RealityKit
import UIKit

@MainActor
enum GroundTexture {
    static func entity(_ raster: GroundRaster, pivot: EN, height: Float, rasterCount: Int,
                       recolor: RasterRecolor? = nil) async -> ModelEntity? {
        guard raster.corners.count == 4 else { return nil }
        do {
            guard let image = try await RasterImageDecoder.shared.decode(raster.png, rasterCount: rasterCount, recolor: recolor) else { return nil }
            try Task.checkCancellation()
            let texture = try await TextureResource(image: image, options: .init(semantic: .color))
            try Task.checkCancellation()
            var descriptor = MeshDescriptor(name: "ground-raster")
            descriptor.positions = MeshBuffers.Positions(raster.corners.map {
                SIMD3(Float($0.e - pivot.e), height, -Float($0.n - pivot.n))
            })
            descriptor.normals = MeshBuffers.Normals(Array(repeating: SIMD3<Float>(0, 1, 0), count: 4))
            descriptor.textureCoordinates = MeshBuffers.TextureCoordinates([
                SIMD2<Float>(0, 0), SIMD2<Float>(1, 0), SIMD2<Float>(1, 1), SIMD2<Float>(0, 1)
            ])
            descriptor.primitives = .triangles([0, 2, 1, 0, 3, 2])
            var material = UnlitMaterial()
            material.color = .init(tint: .white, texture: .init(texture))
            material.blending = .transparent(opacity: .init(floatLiteral: 0.6))
            material.faceCulling = .none
            return ModelEntity(mesh: try MeshResource.generate(from: [descriptor]), materials: [material])
        } catch { return nil }
    }
}
