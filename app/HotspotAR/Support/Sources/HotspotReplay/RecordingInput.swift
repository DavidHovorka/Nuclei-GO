import Foundation
import HotspotCore
import HotspotSupport

public enum ReplayInputError: Error, Equatable, CustomStringConvertible {
    case missingContext
    case invalidSite
    case malformedLine(Int)

    public var description: String {
        switch self {
        case .missingContext: "The recording does not start with a context record."
        case .invalidSite: "The site package in the recording context is invalid."
        case let .malformedLine(line): "Line \(line) is not a JSON object."
        }
    }
}

/// A sensor recording decoded for offline analysis.
public struct ReplayRecording: Sendable {
    public let contextVersion: Int
    public let site: SitePackage
    /// Records after the context line, in file order (the order the app applied them live).
    public let records: [FieldRecord]
    /// JSON lines that do not decode as a known record, for example record kinds added by a newer app version.
    public let skippedLines: Int

    public init(contextVersion: Int, site: SitePackage, records: [FieldRecord], skippedLines: Int = 0) {
        self.contextVersion = contextVersion
        self.site = site
        self.records = records
        self.skippedLines = skippedLines
    }

    /// Decodes a `sensors-*.jsonl` recording tolerantly: unknown fields are ignored by the record decoder and
    /// unknown record kinds are skipped and counted, so recordings from newer app versions still replay.
    /// Unlike `FieldRecording.decode`, the timeline is not validated: the alignment session ignores stale
    /// or invalid events exactly as it did live, and those are reported as ignored records.
    public static func decode(_ data: Data) throws -> ReplayRecording {
        let decoder = JSONDecoder()
        var context: (version: Int, site: SitePackage)?
        var records: [FieldRecord] = []
        var skipped = 0
        for (index, rawLine) in data.split(separator: 10, omittingEmptySubsequences: false).enumerated() {
            let line = Data(rawLine)
            if line.allSatisfy({ $0 == 13 || $0 == 32 || $0 == 9 }) { continue }
            // The context is decoded on its own so that only the fields replay needs are required: newer app
            // versions add keys to it (for example manifest `layers`), and the overlay GeoJSON is not used here.
            if let contextLine = try? decoder.decode(ContextLine.self, from: line) {
                guard context == nil, records.isEmpty else { throw ReplayInputError.missingContext }
                guard let validated = try? SitePackage.load(JSONEncoder().encode(contextLine.context.site)) else {
                    throw ReplayInputError.invalidSite
                }
                context = (contextLine.context.version, validated)
                continue
            }
            guard let record = try? decoder.decode(FieldRecord.self, from: line) else {
                guard (try? JSONSerialization.jsonObject(with: line)) is [String: Any] else {
                    throw ReplayInputError.malformedLine(index + 1)
                }
                skipped += 1
                continue
            }
            if case .context = record { throw ReplayInputError.missingContext }
            guard context != nil else { throw ReplayInputError.missingContext }
            records.append(record)
        }
        guard let context else { throw ReplayInputError.missingContext }
        return ReplayRecording(contextVersion: context.version, site: context.site, records: records, skippedLines: skipped)
    }
}

/// The part of the first recording line that replay needs; unknown keys are ignored.
private struct ContextLine: Decodable {
    struct Context: Decodable {
        let version: Int
        let site: SitePackage
    }

    let context: Context
}
