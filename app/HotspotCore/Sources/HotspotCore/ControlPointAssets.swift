import Foundation

public struct ControlPointDetail: Sendable {
    public let note: String?
    public let source: String?
    public let descriptionURL: URL?
    public let png: Data?
    public init(note: String?, source: String?, descriptionURL: URL?, png: Data?) {
        self.note = note; self.source = source; self.descriptionURL = descriptionURL; self.png = png
    }
}

/// Optional presentation data. Coordinates and uncertainties always come from the validated site.
public enum ControlPointAssets {
    public static func load(metadata: Data?, images: [String: String],
                            read: (String) throws -> Data) throws -> [String: ControlPointDetail] {
        struct Collection: Decodable {
            let type: String
            let features: [Feature]
            struct Feature: Decodable {
                let type: String
                let id: String?
                let properties: Properties
                struct Properties: Decodable {
                    let id: String?
                    let note: String?
                    let source: String?
                    let description_url: String?
                }
            }
        }
        var details: [String: ControlPointDetail] = [:]
        if let metadata {
            let collection = try JSONDecoder().decode(Collection.self, from: metadata)
            guard collection.type == "FeatureCollection", collection.features.count <= 1000 else {
                throw CoreError.invalidSitePackage
            }
            for feature in collection.features {
                guard feature.type == "Feature", let id = feature.properties.id ?? feature.id,
                      !id.isEmpty, details[id] == nil else { throw CoreError.invalidSitePackage }
                let properties = feature.properties
                var url: URL?
                if let text = properties.description_url {
                    guard let parsed = URL(string: text), ["https", "http"].contains(parsed.scheme?.lowercased() ?? ""),
                          parsed.host != nil, parsed.user == nil, parsed.password == nil else { throw CoreError.invalidSitePackage }
                    url = parsed
                }
                details[id] = ControlPointDetail(note: properties.note, source: properties.source, descriptionURL: url, png: nil)
            }
        }
        guard images.count <= 1000 else { throw CoreError.invalidSitePackage }
        for (id, path) in images {
            guard !id.isEmpty else { throw CoreError.invalidSitePackage }
            let png = try read(path)
            // Inspect IHDR before UIKit decoding to bound the decompressed image size.
            guard png.count >= 24, png.starts(with: [137, 80, 78, 71, 13, 10, 26, 10]),
                  Array(png[12..<16]) == [73, 72, 68, 82] else { throw CoreError.invalidSitePackage }
            func dimension(_ offset: Int) -> UInt32 {
                png[offset..<(offset + 4)].reduce(UInt32(0)) { ($0 << 8) | UInt32($1) }
            }
            guard (1...4096).contains(dimension(16)), (1...4096).contains(dimension(20)) else {
                throw CoreError.invalidSitePackage
            }
            let previous = details[id]
            details[id] = ControlPointDetail(note: previous?.note, source: previous?.source,
                                            descriptionURL: previous?.descriptionURL, png: png)
        }
        return details
    }
}

/// Reads only resources contained in the selected results directory, including after symlink resolution.
/// The caller holds security-scoped access for the complete synchronous load.
public enum AnalysisResultsFolder {
    public static func load(_ url: URL, site: SitePackage? = nil) throws -> AnalysisPackage {
        let isDirectory = try url.resourceValues(forKeys: [.isDirectoryKey]).isDirectory == true
        let folder = (isDirectory ? url : url.deletingLastPathComponent()).resolvingSymlinksInPath()
        let manifest = isDirectory ? folder.appendingPathComponent("manifest.json") : url
        func read(_ file: URL) throws -> Data {
            let resolved = file.resolvingSymlinksInPath()
            guard resolved.path.hasPrefix(folder.path + "/"),
                  try resolved.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile == true,
                  let size = try resolved.resourceValues(forKeys: [.fileSizeKey]).fileSize,
                  size <= AnalysisManifest.maximumBytes else { throw CoreError.invalidSitePackage }
            let data = try Data(contentsOf: resolved)
            guard data.count <= AnalysisManifest.maximumBytes else { throw CoreError.invalidSitePackage }
            return data
        }
        let manifestData = try read(manifest)
        let root = try JSONSerialization.jsonObject(with: manifestData) as? [String: Any]
        let adjacentURL = folder.appendingPathComponent("site.json")
        let adjacent: Data?
        if site == nil, root?["site"] == nil, FileManager.default.fileExists(atPath: adjacentURL.path) {
            adjacent = try read(adjacentURL)
        } else { adjacent = nil }
        return try AnalysisManifest.load(manifestData, site: site, adjacentSite: adjacent) {
            try read(folder.appendingPathComponent($0))
        }
    }
}
