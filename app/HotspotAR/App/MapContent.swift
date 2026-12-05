import CoreTransferable
import Foundation
import HotspotCore
import UniformTypeIdentifiers

/// Saves sites edited on the map next to the user's own files without overwriting an imported `site.json`.
enum EditedSiteStore {
    static let fileName = "site-edited.json"

    @discardableResult
    static func save(_ site: SitePackage) throws -> URL {
        let directory = try FileManager.default.url(for: .documentDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
        let url = directory.appendingPathComponent(fileName)
        try site.encodedJSON().write(to: url, options: .atomic)
        return url
    }
}

/// Current site as a `site.json` file for the share sheet.
struct SiteJSONExport: Transferable, Sendable {
    let site: SitePackage

    static var transferRepresentation: some TransferRepresentation {
        DataRepresentation(exportedContentType: .json) { export in try export.site.encodedJSON() }
            .suggestedFileName("site.json")
    }
}
