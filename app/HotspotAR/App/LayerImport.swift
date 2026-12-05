import Foundation
import HotspotCore
import HotspotSupport
import UIKit

enum LayerImport {
    static let empty = Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)

    static func results(_ url: URL, site: SitePackage?) throws -> AnalysisPackage {
        let isDirectory = try url.resourceValues(forKeys: [.isDirectoryKey]).isDirectory == true
        let folder = try resultsFolder(url)
        let manifest = isDirectory ? folder.appendingPathComponent("manifest.json") : url
        let package = try AnalysisManifest.load(read(manifest, in: folder), site: site) {
            try read(folder.appendingPathComponent($0), in: folder)
        }
        for layer in package.layers {
            if let raster = layer.raster {
                guard let image = UIImage(data: raster.png)?.cgImage, image.width <= 4096, image.height <= 4096 else {
                    throw CoreError.invalidSitePackage
                }
            }
        }
        return package
    }

    /// Reads a file referenced by a manifest (for example a raster PNG) from a results folder or manifest URL.
    static func file(_ path: String, inResults url: URL) throws -> Data {
        guard RecordedLayers.isSafeRelativePath(path) else { throw CoreError.invalidSitePackage }
        let folder = try resultsFolder(url)
        return try read(folder.appendingPathComponent(path), in: folder)
    }

    /// Bookmark for a results folder or manifest picked in Files; call it while the URL is accessible.
    static func bookmark(_ url: URL) -> FieldSession.ResultsFolder? {
        guard let data = try? url.bookmarkData(options: .minimalBookmark, includingResourceValuesForKeys: nil, relativeTo: nil) else {
            return nil
        }
        return FieldSession.ResultsFolder(bookmark: data, name: url.lastPathComponent)
    }

    /// Resolves a remembered results folder, runs `body` while it is accessible and returns a refreshed bookmark
    /// when the stored one went stale.
    static func open<T>(_ folder: FieldSession.ResultsFolder, _ body: (URL) throws -> T) throws -> (value: T, folder: FieldSession.ResultsFolder) {
        var stale = false
        let url = try URL(resolvingBookmarkData: folder.bookmark, options: [], relativeTo: nil, bookmarkDataIsStale: &stale)
        let access = url.startAccessingSecurityScopedResource()
        defer { if access { url.stopAccessingSecurityScopedResource() } }
        let value = try body(url)
        return (value, stale ? bookmark(url) ?? folder : folder)
    }

    private static func resultsFolder(_ url: URL) throws -> URL {
        let isDirectory = try url.resourceValues(forKeys: [.isDirectoryKey]).isDirectory == true
        return (isDirectory ? url : url.deletingLastPathComponent()).resolvingSymlinksInPath()
    }

    private static func read(_ file: URL, in folder: URL) throws -> Data {
        let resolved = file.resolvingSymlinksInPath()
        guard resolved.path.hasPrefix(folder.path + "/"),
              try resolved.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0 <= AnalysisManifest.maximumBytes else {
            throw CoreError.invalidSitePackage
        }
        return try Data(contentsOf: resolved)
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
