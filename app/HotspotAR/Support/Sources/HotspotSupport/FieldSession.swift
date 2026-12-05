import Foundation
import HotspotCore

/// What the app reloads at launch: the last site (including a placement made in the field), manually imported
/// GeoJSON layers and the analysis results folders imported since, as security-scoped bookmarks in import order.
public struct FieldSession: Codable, Sendable {
    public struct ResultsFolder: Codable, Sendable, Equatable {
        /// Bookmark created while the folder (or manifest) picked in Files was accessible.
        public var bookmark: Data
        /// Last path component, kept for diagnostics; never shown in error messages (it can contain personal data).
        public var name: String
        public init(bookmark: Data, name: String) { self.bookmark = bookmark; self.name = name }
    }

    public static let currentVersion = 1
    public static let maximumBytes = 40 * 1024 * 1024
    public static let maximumResultsFolders = 64

    public var version: Int
    public var site: SitePackage
    /// Whether the next results import keeps `site` instead of deriving one from its manifest.
    public var keepSite: Bool
    public var geoJSON: Data
    public var resultsFolders: [ResultsFolder]

    public init(site: SitePackage, keepSite: Bool, geoJSON: Data, resultsFolders: [ResultsFolder] = []) {
        version = Self.currentVersion
        self.site = site; self.keepSite = keepSite; self.geoJSON = geoJSON; self.resultsFolders = resultsFolders
    }

    /// Retains reference points but never brings previous run overlays or scan imports into a new run.
    public var newRun: FieldSession {
        FieldSession(site: site, keepSite: keepSite,
                     geoJSON: Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8))
    }

    /// Appends a folder; the oldest entries are dropped beyond `maximumResultsFolders`.
    public mutating func addResultsFolder(_ folder: ResultsFolder) {
        resultsFolders.append(folder)
        if resultsFolders.count > Self.maximumResultsFolders {
            resultsFolders.removeFirst(resultsFolders.count - Self.maximumResultsFolders)
        }
    }

    public func encoded() throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        let data = try encoder.encode(self)
        guard data.count <= Self.maximumBytes else { throw RecordingError.oversizedRecording }
        return data
    }

    /// Decodes and validates a saved session with the same rules as freshly imported site data.
    public static func decode(_ data: Data) throws -> FieldSession {
        guard data.count <= maximumBytes else { throw RecordingError.oversizedRecording }
        let session = try JSONDecoder().decode(FieldSession.self, from: data)
        guard session.version == currentVersion, session.resultsFolders.count <= maximumResultsFolders,
              session.resultsFolders.allSatisfy({ !$0.bookmark.isEmpty }) else { throw RecordingError.invalidContext }
        _ = try SitePackage.load(JSONEncoder().encode(session.site))
        _ = try GeoJSONLoader.loadIsolines(session.geoJSON, frame: SiteFrame(origin: session.site.origin))
        return session
    }
}
