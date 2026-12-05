import Foundation
import HotspotCore
import UIKit

enum LayerImport {
    static let empty = Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)

    static func results(_ url: URL, site: SitePackage?) throws -> AnalysisPackage {
        let package = try AnalysisResultsFolder.load(url, site: site)
        for layer in package.layers {
            if let raster = layer.raster {
                guard let image = UIImage(data: raster.png)?.cgImage, image.width <= 4096, image.height <= 4096 else {
                    throw CoreError.invalidSitePackage
                }
            }
        }
        for detail in package.controlPointDetails.values {
            if let png = detail.png {
                guard let image = UIImage(data: png)?.cgImage, image.width <= 4096, image.height <= 4096 else {
                    throw CoreError.invalidSitePackage
                }
            }
        }
        return package
    }

    static func merged(_ first: Data, _ second: Data) throws -> Data {
        let documents = try [first, second].map { try JSONSerialization.jsonObject(with: $0) as? [String: Any] }
        guard let left = documents[0]?["features"] as? [[String: Any]],
              let right = documents[1]?["features"] as? [[String: Any]] else { throw CoreError.invalidGeoJSON }
        let data = try JSONSerialization.data(withJSONObject: ["type": "FeatureCollection", "features": left + right])
        guard data.count <= AnalysisManifest.maximumBytes else { throw CoreError.invalidGeoJSON }
        return data
    }

    static func tagged(_ data: Data, title: String) throws -> Data {
        guard var root = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              var features = root["features"] as? [[String: Any]] else { throw CoreError.invalidGeoJSON }
        let group = UUID().uuidString
        for index in features.indices {
            var properties = features[index]["properties"] as? [String: Any] ?? [:]
            properties["import_group"] = group
            properties["title"] = title
            properties["unit"] = properties["level_cps"] == nil ? "µSv/h" : "counts/s"
            features[index]["properties"] = properties
        }
        root["features"] = features
        return try JSONSerialization.data(withJSONObject: root)
    }
}
