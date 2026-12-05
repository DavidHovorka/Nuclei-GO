import Foundation

/// A control point candidate found in a public registry near the device. Coordinates are geographic ETRS89 as
/// returned by the source (see `source` for the transformation and its accuracy); `sigma` is a conservative
/// one-sigma position error in metres that already includes the transformation error.
public struct NearbyCandidate: Equatable, Identifiable, Sendable {
    public enum Source: String, Sendable, CaseIterable {
        /// ČÚZK detailed horizontal control point (podrobný polohový bod).
        case cuzkPPBP
        /// ČÚZK trigonometric point.
        case cuzkZPBP
        /// ČÚZK densification point.
        case cuzkZhB
        /// OpenStreetMap node mapped by volunteers.
        case osm
        /// ČÚZK cadastral boundary point (VFK table SOBR), usually a building corner; quality codes 3 to 5 only.
        case cuzkCadastre

        public var isGeodetic: Bool { self != .osm }

        public var label: String {
            switch self {
            case .cuzkPPBP: return "ČÚZK BodovaPole PPBP"
            case .cuzkZPBP: return "ČÚZK BodovaPole ZPBP"
            case .cuzkZhB: return "ČÚZK BodovaPole ZhB"
            case .osm: return "OpenStreetMap"
            case .cuzkCadastre: return "ČÚZK Katastr (VFK)"
            }
        }
    }

    /// Identifier the point gets in `site.json`; ČÚZK identifiers match the Python `controlpoints` step.
    public let id: String
    public let source: Source
    public let title: String
    public let note: String
    public let position: GeoPoint
    public let sigma: Double
    public let descriptionURL: URL?

    public init(id: String, source: Source, title: String, note: String, position: GeoPoint, sigma: Double, descriptionURL: URL?) {
        self.id = id; self.source = source; self.title = title; self.note = note
        self.position = position; self.sigma = sigma; self.descriptionURL = descriptionURL
    }
}

/// A candidate with its distance and true azimuth from the device position.
public struct NearbyMatch: Equatable, Identifiable, Sendable {
    public let candidate: NearbyCandidate
    public let distance: Double
    public let azimuth: Double
    public var id: String { candidate.id }
}

public enum NearbyRegistryError: Error, Equatable {
    case unexpectedResponse, serviceError, truncated
}

/// Request builders and parsers for the public registries the iPad queries itself.
public enum NearbyRegistries {
    public static let bodovaPoleURL = URL(string: "https://ags.cuzk.gov.cz/arcgis/rest/services/BodovaPole/MapServer")!
    public static let overpassURLs = [
        URL(string: "https://overpass-api.de/api/interpreter")!,
        URL(string: "https://overpass.private.coffee/api/interpreter")!,
        URL(string: "https://maps.mail.ru/osm/tools/overpass/api/interpreter")!
    ]
    /// ArcGIS layer IDs of BodovaPole/MapServer (same as `hotspots/controlpoints.py`).
    public static let bodovaPoleLayers: [(source: NearbyCandidate.Source, layer: Int)] = [(.cuzkPPBP, 42), (.cuzkZPBP, 18), (.cuzkZhB, 38)]
    /// Esri/EPSG transformation 1623 "S-JTSK to ETRS89 (1)": a 7-parameter Helmert with a stated accuracy of 1 m.
    /// The server applies it when asked for WGS 84 output; the iPad cannot run the ČÚZK correction grid.
    public static let datumTransformation = 1623
    public static let transformationSigma = 1.0
    /// Mark accuracy of each layer before transformation (as in `hotspots/controlpoints.py`).
    public static let ppbpSigmaByClass: [Int: Double] = [3: 0.14, 4: 0.26, 5: 0.50, 6: 0.21, 7: 0.50, 8: 1.00]
    public static let defaultPPBPSigma = 0.14
    public static let trigonometricSigma = 0.02
    /// OpenStreetMap positions come from imagery tracing or handheld GPS and are not surveyed.
    public static let osmSigma = 3.0
    public static let maximumOSMCandidates = 30

    // MARK: ČÚZK BodovaPole

    /// ArcGIS REST `query` around a point. The server buffers the point by `radius` metres; the caller still filters
    /// by true distance because the server buffer is only approximate.
    /// Attributes requested per layer. The layers differ (PPBP has `CISLO_KU` and `PRESNOST`, ZPBP and ZhB have
    /// `ZTLTL`), and the server rejects the whole query when a listed field does not exist.
    public static func outFields(_ source: NearbyCandidate.Source) -> String {
        source == .cuzkPPBP ? "CISLO,CISLO_KU,PRESNOST,GEODETICKE_UDAJE,NAZEV_KU" : "CISLO,ZTLTL,GEODETICKE_UDAJE,NAZEV_KU"
    }

    public static func bodovaPoleQuery(source: NearbyCandidate.Source, layer: Int, center: GeoPoint, radius: Double,
                                       base: URL = bodovaPoleURL) -> URL {
        var components = URLComponents(url: base.appendingPathComponent("\(layer)/query"), resolvingAgainstBaseURL: false)!
        components.queryItems = [
            URLQueryItem(name: "geometry", value: String(format: "%.6f,%.6f", center.longitude, center.latitude)),
            URLQueryItem(name: "geometryType", value: "esriGeometryPoint"),
            URLQueryItem(name: "inSR", value: "4326"),
            URLQueryItem(name: "distance", value: String(format: "%.0f", radius)),
            URLQueryItem(name: "units", value: "esriSRUnit_Meter"),
            URLQueryItem(name: "spatialRel", value: "esriSpatialRelIntersects"),
            URLQueryItem(name: "outFields", value: outFields(source)),
            URLQueryItem(name: "returnGeometry", value: "true"),
            URLQueryItem(name: "outSR", value: "4326"),
            URLQueryItem(name: "datumTransformation", value: String(datumTransformation)),
            URLQueryItem(name: "f", value: "json")
        ]
        return components.url!
    }

    public static func parseBodovaPole(_ data: Data, source: NearbyCandidate.Source) throws -> [NearbyCandidate] {
        guard source.isGeodetic, let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw NearbyRegistryError.unexpectedResponse
        }
        if root["error"] != nil { throw NearbyRegistryError.serviceError }
        if root["exceededTransferLimit"] as? Bool == true { throw NearbyRegistryError.truncated }
        guard let features = root["features"] as? [[String: Any]] else { throw NearbyRegistryError.unexpectedResponse }
        let kind: String
        switch source {
        case .cuzkPPBP: kind = "PPBP"
        case .cuzkZPBP: kind = "ZPBP"
        case .cuzkZhB: kind = "ZhB"
        case .osm, .cuzkCadastre: throw NearbyRegistryError.unexpectedResponse
        }
        return features.compactMap { feature in
            let attributes = feature["attributes"] as? [String: Any] ?? [:]
            guard let geometry = feature["geometry"] as? [String: Any],
                  let longitude = (geometry["x"] as? NSNumber)?.doubleValue, let latitude = (geometry["y"] as? NSNumber)?.doubleValue,
                  latitude.isFinite, longitude.isFinite, (47...52).contains(latitude), (11...20).contains(longitude),
                  let number = text(attributes["CISLO"]) else { return nil }
            let prefix = text(source == .cuzkPPBP ? attributes["CISLO_KU"] : attributes["ZTLTL"])
            let identifier = prefix.map { "\(kind)-\($0)-\(number)" } ?? "\(kind)-\(number)"
            var markSigma = source == .cuzkPPBP ? defaultPPBPSigma : trigonometricSigma
            var quality = ""
            if source == .cuzkPPBP {
                if let value = (attributes["PRESNOST"] as? NSNumber)?.intValue, let sigma = ppbpSigmaByClass[value] {
                    markSigma = sigma; quality = " (accuracy class \(value))"
                } else { quality = " (accuracy class not given, taken as 3)" }
            }
            let name: String
            switch source {
            case .cuzkPPBP: name = "Detailed control point"
            case .cuzkZPBP: name = "Trigonometric point"
            default: name = "Densification point"
            }
            let area = (attributes["NAZEV_KU"] as? String)?.trimmingCharacters(in: .whitespaces)
            let title = "\(name) \(identifier.split(separator: "-", maxSplits: 1).last.map(String.init) ?? number)"
            let sigma = (hypot(markSigma, transformationSigma) * 1000).rounded() / 1000
            let note = "\(title)\(area.map { $0.isEmpty ? "" : " in \($0)" } ?? "")\(quality). Find the mark with its description sheet. "
                + String(format: "σ %.2f m includes the 1 m S-JTSK to ETRS89 Helmert transformation (EPSG 1623).", sigma)
            var url: URL?
            if let link = attributes["GEODETICKE_UDAJE"] as? String, let parsed = URL(string: link), parsed.scheme == "https", parsed.host != nil {
                url = parsed
            }
            return NearbyCandidate(id: identifier, source: source, title: title, note: note,
                                   position: GeoPoint(latitude: latitude, longitude: longitude), sigma: sigma, descriptionURL: url)
        }
    }

    // MARK: OpenStreetMap Overpass

    /// Point features with a small, recognisable footprint at ground level. Lines, areas and building corners are not
    /// used because their vertices are rarely identifiable to better than a few metres.
    public static func overpassQuery(center: GeoPoint, radius: Double) -> String {
        let around = String(format: "(around:%.0f,%.6f,%.6f)", radius, center.latitude, center.longitude)
        let filters = [
            "[\"man_made\"=\"survey_point\"]", "[\"manhole\"]", "[\"emergency\"=\"fire_hydrant\"]",
            "[\"highway\"=\"street_lamp\"]", "[\"power\"~\"^(pole|tower)$\"]", "[\"historic\"~\"^(boundary_stone|wayside_cross)$\"]"
        ]
        return "[out:json][timeout:25];(" + filters.map { "node\($0)\(around);" }.joined() + ");out body 200;"
    }

    public static func parseOverpass(_ data: Data) throws -> [NearbyCandidate] {
        guard let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let elements = root["elements"] as? [[String: Any]] else { throw NearbyRegistryError.unexpectedResponse }
        return elements.compactMap { element in
            guard element["type"] as? String == "node", let identifier = (element["id"] as? NSNumber)?.int64Value,
                  let latitude = (element["lat"] as? NSNumber)?.doubleValue, let longitude = (element["lon"] as? NSNumber)?.doubleValue,
                  latitude.isFinite, longitude.isFinite, (-90...90).contains(latitude), (-180...180).contains(longitude),
                  let tags = element["tags"] as? [String: String], let kind = osmKind(tags) else { return nil }
            let reference = tags["ref"].map { " \($0)" } ?? ""
            let title = kind + reference
            let note = "\(title) from OpenStreetMap node \(identifier) (volunteer data, not surveyed). Sample the centre of the "
                + String(format: "feature at ground level. σ %.0f m is an estimate, not a stated accuracy.", osmSigma)
            return NearbyCandidate(id: "OSM-\(identifier)", source: .osm, title: title, note: note,
                                   position: GeoPoint(latitude: latitude, longitude: longitude), sigma: osmSigma,
                                   descriptionURL: URL(string: "https://www.openstreetmap.org/node/\(identifier)"))
        }
    }

    static func osmKind(_ tags: [String: String]) -> String? {
        if tags["man_made"] == "survey_point" { return "Survey point" }
        if tags["manhole"] != nil { return "Manhole cover" }
        if tags["emergency"] == "fire_hydrant" {
            return tags["fire_hydrant:type"] == "underground" ? "Underground hydrant cover" : "Fire hydrant"
        }
        if tags["historic"] == "boundary_stone" { return "Boundary stone" }
        if tags["historic"] == "wayside_cross" { return "Wayside cross" }
        if tags["power"] == "tower" { return "Power pylon (centre)" }
        if tags["power"] == "pole" { return "Power pole base" }
        if tags["highway"] == "street_lamp" { return "Street lamp base" }
        return nil
    }

    private static func text(_ value: Any?) -> String? {
        if let number = value as? NSNumber {
            let double = number.doubleValue
            guard double.isFinite else { return nil }
            return double == double.rounded() ? String(Int64(double)) : String(double)
        }
        guard let string = (value as? String)?.trimmingCharacters(in: .whitespaces), !string.isEmpty else { return nil }
        return string
    }
}

/// Distance filter and ordering shown on the map.
public enum NearbySelection {
    public static let displayRadius = 50.0

    /// Candidates whose great-circle distance from `position` is at most `radius`, deduplicated by identifier.
    /// Geodetic points come first, then by distance.
    public static func within(_ candidates: [NearbyCandidate], of position: GeoPoint, radius: Double = displayRadius) -> [NearbyMatch] {
        var seen = Set<String>()
        var matches: [NearbyMatch] = []
        for candidate in candidates where seen.insert(candidate.id).inserted {
            let distance = MapNavigation.distance(fromLat: position.latitude, fromLon: position.longitude,
                                                  toLat: candidate.position.latitude, toLon: candidate.position.longitude)
            guard distance.isFinite, distance <= radius else { continue }
            let azimuth = MapNavigation.azimuth(fromLat: position.latitude, fromLon: position.longitude,
                                                toLat: candidate.position.latitude, toLon: candidate.position.longitude)
            matches.append(NearbyMatch(candidate: candidate, distance: distance, azimuth: azimuth))
        }
        return matches.sorted {
            if $0.candidate.source.isGeodetic != $1.candidate.source.isGeodetic { return $0.candidate.source.isGeodetic }
            return $0.distance < $1.distance
        }
    }
}

/// In-memory results of earlier queries and the rule for when the next network query is due.
public struct NearbyCache: Sendable {
    /// Query centres snap to this grid (about 22 × 21 m in Czechia), so the services see a rounded position and
    /// nearby fixes reuse the same query.
    public static let latitudeStep = 0.0002
    public static let longitudeStep = 0.0003
    /// Larger than the 50 m display radius plus the snapping offset, so the user can walk about 35 m before a refresh.
    public static let queryRadius = 100.0
    public static let maximumAge: TimeInterval = 30 * 60
    public static let minimumInterval: TimeInterval = 20
    public static let failureBackoff: TimeInterval = 60
    public static let maximumAccuracy = 30.0
    public static let maximumEntries = 16
    public static let maximumCandidatesPerEntry = 512

    public struct Entry: Sendable {
        public let center: GeoPoint
        public let radius: Double
        public let time: Date
        public let candidates: [NearbyCandidate]
        /// False when at least one source failed; such an entry is shown but does not stop a later retry.
        public let complete: Bool
        public init(center: GeoPoint, radius: Double, time: Date, candidates: [NearbyCandidate], complete: Bool) {
            self.center = center; self.radius = radius; self.time = time; self.candidates = candidates; self.complete = complete
        }
    }

    public enum Decision: Equatable, Sendable {
        case waitForAccurateFix
        case useCache
        case throttled
        case fetch(center: GeoPoint)
    }

    public private(set) var entries: [Entry] = []
    public private(set) var lastAttempt: Date?
    public private(set) var lastFailure: Date?

    public init() {}

    public static func snapped(_ position: GeoPoint) -> GeoPoint {
        GeoPoint(latitude: (position.latitude / latitudeStep).rounded() * latitudeStep,
                 longitude: (position.longitude / longitudeStep).rounded() * longitudeStep)
    }

    /// Fresh complete entry whose query circle contains the whole display circle around `position`.
    public func covering(_ position: GeoPoint, radius: Double = NearbySelection.displayRadius, now: Date) -> Entry? {
        entries.last { entry in
            guard entry.complete, now.timeIntervalSince(entry.time) <= Self.maximumAge else { return false }
            let offset = MapNavigation.distance(fromLat: entry.center.latitude, fromLon: entry.center.longitude,
                                                toLat: position.latitude, toLon: position.longitude)
            return offset.isFinite && offset + radius <= entry.radius
        }
    }

    /// All cached candidates within `radius` of `position`, including stale or partial entries (offline fallback).
    public func matches(near position: GeoPoint, radius: Double = NearbySelection.displayRadius) -> [NearbyMatch] {
        NearbySelection.within(entries.reversed().flatMap(\.candidates), of: position, radius: radius)
    }

    public func decision(position: GeoPoint, accuracy: Double, now: Date, force: Bool = false) -> Decision {
        guard accuracy.isFinite, accuracy > 0, accuracy <= Self.maximumAccuracy,
              position.latitude.isFinite, position.longitude.isFinite else { return .waitForAccurateFix }
        if !force, covering(position, now: now) != nil { return .useCache }
        if let lastAttempt, now.timeIntervalSince(lastAttempt) < (force ? 5 : Self.minimumInterval) { return .throttled }
        if !force, let lastFailure, now.timeIntervalSince(lastFailure) < Self.failureBackoff { return .throttled }
        return .fetch(center: Self.snapped(position))
    }

    public mutating func markAttempt(at time: Date) { lastAttempt = time }

    public mutating func store(_ entry: Entry) {
        entries.removeAll { $0.center == entry.center }
        entries.append(Entry(center: entry.center, radius: entry.radius, time: entry.time,
                             candidates: Array(entry.candidates.prefix(Self.maximumCandidatesPerEntry)), complete: entry.complete))
        if entries.count > Self.maximumEntries { entries.removeFirst(entries.count - Self.maximumEntries) }
        lastFailure = entry.complete ? nil : entry.time
    }

    public mutating func recordFailure(at time: Date) { lastFailure = time }
}

extension SitePackage {
    /// Prefix of the note of points added from a public registry on the iPad; such points may be deleted again.
    public static let registryNotePrefix = "Added on iPad from "

    /// Stored EPSG:3045 coordinates for a position shown at `lat`/`lon`, undoing any relocation, or nil when the
    /// position is invalid or farther than `maximumPickDistance` from the shown site origin.
    public func storedPosition(lat: Double, lon: Double) -> UTM33? {
        guard lat.isFinite, lon.isFinite, (-90...90).contains(lat), (-180...180).contains(lon) else { return nil }
        let shown = Projection.utm33(lat: lat, lon: lon)
        guard shown.easting.isFinite, shown.northing.isFinite else { return nil }
        let stored = relocation?.unapply(shown) ?? shown
        let shownOrigin = relocation?.apply(origin) ?? origin
        guard stored.easting.isFinite, stored.northing.isFinite,
              hypot(shown.easting - shownOrigin.easting, shown.northing - shownOrigin.northing) <= Self.maximumPickDistance else {
            return nil
        }
        return stored
    }

    /// Distance in metres from a geographic position to the shown (possibly relocated) site origin.
    public func distanceFromShownOrigin(lat: Double, lon: Double) -> Double {
        let shown = Projection.utm33(lat: lat, lon: lon)
        let shownOrigin = relocation?.apply(origin) ?? origin
        return hypot(shown.easting - shownOrigin.easting, shown.northing - shownOrigin.northing)
    }

    /// Ground control point for a registry candidate. The point keeps its real position on the map: with a relocated
    /// site the stored coordinates undo the relocation, exactly as for points picked on the orthophoto.
    public func registryPoint(_ candidate: NearbyCandidate) throws -> ControlPoint {
        guard !controlPoints.contains(where: { $0.id == candidate.id }), candidate.sigma.isFinite, candidate.sigma > 0,
              let stored = storedPosition(lat: candidate.position.latitude, lon: candidate.position.longitude) else {
            throw CoreError.invalidValue
        }
        return ControlPoint(id: candidate.id, utm: stored, sigma: candidate.sigma, kind: .ground,
                            note: Self.registryNotePrefix + "\(candidate.source.label): \(candidate.note)")
    }
}
