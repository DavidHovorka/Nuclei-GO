import HotspotCore
import RealityKit
import UIKit

@MainActor
enum GroundTexture {
    static func entity(_ raster: GroundRaster, pivot: EN, height: Float) -> ModelEntity? {
        guard raster.corners.count == 4, let image = UIImage(data: raster.png)?.cgImage,
              image.width <= 4096, image.height <= 4096 else { return nil }
        do {
            let texture = try TextureResource.generate(from: image, options: .init(semantic: .color))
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
