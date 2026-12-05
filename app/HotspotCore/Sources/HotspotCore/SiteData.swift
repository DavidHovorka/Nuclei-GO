import Foundation

public struct DoseLayer: Equatable, Sendable {
    public let id: String
    public let levelMicroSvPerHour: Double?
    public let polygons: [[[EN]]]
    public let properties: [String: String]
    public let raster: GroundRaster?
    public init(id: String, levelMicroSvPerHour: Double?, polygons: [[[EN]]], properties: [String: String], raster: GroundRaster? = nil) {
        self.id = id; self.levelMicroSvPerHour = levelMicroSvPerHour
        self.polygons = polygons; self.properties = properties; self.raster = raster
    }
}

public enum GeoJSONLoader {
    public static let maximumVertices = 4000

    public static func loadIsolines(_ data: Data, frame: SiteFrame) throws -> [DoseLayer] {
        guard frame.origin.easting.isFinite, frame.origin.northing.isFinite,
              let root = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              root["type"] as? String == "FeatureCollection",
              let features = root["features"] as? [[String: Any]] else { throw CoreError.invalidGeoJSON }
        var vertexCount = 0
        return try features.enumerated().map { index, feature in
            guard feature["type"] as? String == "Feature",
                  let geometry = feature["geometry"] as? [String: Any],
                  let type = geometry["type"] as? String,
                  let coordinates = geometry["coordinates"] as? [Any] else { throw CoreError.invalidGeoJSON }
            let rawPolygons: [Any]
            switch type {
            case "Polygon": rawPolygons = [coordinates]
            case "MultiPolygon": rawPolygons = coordinates
            default: throw CoreError.invalidGeoJSON
            }
            let geographicPolygons: [[[EN]]] = try rawPolygons.map { rawPolygon in
                guard let rings = rawPolygon as? [Any], !rings.isEmpty else { throw CoreError.invalidGeoJSON }
                return try rings.map { rawRing in
                    guard let positions = rawRing as? [[Any]], positions.count >= 4 else { throw CoreError.invalidGeoJSON }
                    guard positions.count <= maximumVertices - vertexCount else { throw CoreError.invalidGeoJSON }
                    vertexCount += positions.count
                    let points: [EN] = try positions.map { position in
                        guard position.count >= 2, let longitude = number(position[0]), let latitude = number(position[1]),
                              (-180...180).contains(longitude), (-90...90).contains(latitude) else { throw CoreError.invalidGeoJSON }
                        if position.count > 2, !position.dropFirst(2).allSatisfy({ number($0) != nil }) { throw CoreError.invalidGeoJSON }
                        return EN(e: longitude, n: latitude)
                    }
                    guard points.first == points.last else { throw CoreError.invalidGeoJSON }
                    return points
                }
            }
            try PolygonValidation.validate(geographicPolygons)
            let polygons = try geographicPolygons.map { polygon in
                try polygon.map { ring in
                    try ring.map { position in
                        let point = frame.local(lat: position.n, lon: position.e)
                        guard point.e.isFinite, point.n.isFinite else { throw CoreError.invalidGeoJSON }
                        return point
                    }
                }
            }
            try PolygonValidation.validate(polygons)
            let rawProperties: [String: Any]
            if feature["properties"] is NSNull { rawProperties = [:] }
            else if let properties = feature["properties"] as? [String: Any] { rawProperties = properties }
            else { throw CoreError.invalidGeoJSON }
            var level: Double?
            if let rawLevel = rawProperties["level_cps"], !(rawLevel is NSNull) {
                guard let value = number(rawLevel), value >= 0 else { throw CoreError.invalidGeoJSON }
            }
            if let rawLevel = rawProperties["level_uSv_h"], !(rawLevel is NSNull) {
                guard let value = number(rawLevel), value >= 0 else { throw CoreError.invalidGeoJSON }
                level = value
            }
            var properties: [String: String] = [:]
            for (key, value) in rawProperties {
                if let string = value as? String { properties[key] = string }
                else {
                    let encoded = try JSONSerialization.data(withJSONObject: value, options: [.fragmentsAllowed, .sortedKeys])
                    properties[key] = String(decoding: encoded, as: UTF8.self)
                }
            }
            let identifier: String
            if let value = feature["id"] as? String { identifier = value }
            else if let value = feature["id"], let numeric = number(value) { identifier = String(numeric) }
            else if let value = rawProperties["id"] as? String { identifier = value }
            else { identifier = "feature-\(index)" }
            return DoseLayer(id: identifier, levelMicroSvPerHour: level, polygons: polygons, properties: properties)
        }
    }

    private static func number(_ value: Any) -> Double? {
        guard let value = value as? NSNumber, String(cString: value.objCType) != "c", value.doubleValue.isFinite else { return nil }
        return value.doubleValue
    }
}

public struct ControlPoint: Codable, Sendable {
    public let id: String
    public let utm: UTM33
    public let sigma: Double
    public let kind: Kind
    public let note: String?
    /// Reserved catalogue points measure independent accuracy and must never constrain alignment.
    public var isCheckPoint: Bool { Self.isCheckPointID(id) }
    public static func isCheckPointID(_ id: String) -> Bool { id.hasPrefix("CHECK-") }
    public enum Kind: String, Codable, Sendable { case ground, distantTarget }
    public init(id: String, utm: UTM33, sigma: Double, kind: Kind, note: String? = nil) {
        self.id = id; self.utm = utm; self.sigma = sigma; self.kind = kind; self.note = note
    }
}

/// A labelled place that is only shown (AR pole, map pin), e.g. the TEST spot of a synthetic package. Unlike a
/// `ControlPoint` it is never captured and never constrains the alignment.
public struct SiteMarker: Codable, Equatable, Sendable {
    public let id: String
    public let name: String
    public let utm: UTM33
    public let note: String?
    public init(id: String, name: String, utm: UTM33, note: String? = nil) {
        self.id = id; self.name = name; self.utm = utm; self.note = note
    }
}

public struct SitePackage: Codable, Sendable {
    public let schemaVersion: Int
    public let origin: UTM33
    public let controlPoints: [ControlPoint]
    public let relocation: Relocation?
    public let synthetic: Bool?
    /// Optional in site.json; packages written before markers existed decode with none. Kept apart from
    /// `controlPoints` so calibration, capture lists and editing never see them.
    public let markers: [SiteMarker]?
    public var shownMarkers: [SiteMarker] { markers ?? [] }
    public struct Relocation: Codable, Sendable {
        public let dE: Double
        public let dN: Double
        public let rotationDeg: Double
        public let pivot: UTM33
        public init(dE: Double, dN: Double, rotationDeg: Double, pivot: UTM33) {
            self.dE = dE; self.dN = dN; self.rotationDeg = rotationDeg; self.pivot = pivot
        }
        public func apply(_ point: UTM33) -> UTM33 {
            let offset = rotated(EN(e: point.easting - pivot.easting, n: point.northing - pivot.northing), rotationDeg * .pi / 180)
            return UTM33(easting: pivot.easting + offset.e + dE, northing: pivot.northing + offset.n + dN)
        }
    }
    public init(schemaVersion: Int = 1, origin: UTM33, controlPoints: [ControlPoint] = [], relocation: Relocation? = nil,
                synthetic: Bool? = nil, markers: [SiteMarker]? = nil) {
        self.schemaVersion = schemaVersion; self.origin = origin
        self.controlPoints = controlPoints; self.relocation = relocation
        self.synthetic = synthetic; self.markers = markers
    }
    public static func load(_ data: Data) throws -> SitePackage {
        let package = try JSONDecoder().decode(SitePackage.self, from: data)
        guard package.schemaVersion == 1, finite(package.origin),
              package.controlPoints.allSatisfy({ finite($0.utm) && $0.sigma.isFinite && $0.sigma > 0 && !$0.id.isEmpty }),
              Set(package.controlPoints.map(\.id)).count == package.controlPoints.count else { throw CoreError.invalidSitePackage }
        let markers = package.shownMarkers
        guard markers.allSatisfy({ finite($0.utm) && !$0.id.isEmpty && !$0.name.isEmpty }),
              Set(markers.map(\.id)).count == markers.count else { throw CoreError.invalidSitePackage }
        if let relocation = package.relocation {
            guard [relocation.dE, relocation.dN, relocation.rotationDeg].allSatisfy(\.isFinite), finite(relocation.pivot) else {
                throw CoreError.invalidSitePackage
            }
        }
        return package
    }
    private static func finite(_ point: UTM33) -> Bool { point.easting.isFinite && point.northing.isFinite }

    /// Moves the whole site for a field test away from the surveyed location: ground point `anchor` lands on
    /// `position` and the direction from `anchor` to `toward` gets the grid bearing `bearingDeg` (clockwise from
    /// grid north). Replaces any previous relocation; the original coordinates are never modified.
    public func placed(anchor: String, toward: String, at position: UTM33, bearingDeg: Double) throws -> SitePackage {
        guard let a = controlPoints.first(where: { $0.id == anchor }), let b = controlPoints.first(where: { $0.id == toward }),
              Self.finite(position), bearingDeg.isFinite else { throw CoreError.invalidValue }
        let dE = b.utm.easting - a.utm.easting, dN = b.utm.northing - a.utm.northing
        guard hypot(dE, dN) > 0.1 else { throw CoreError.degenerateGeometry }
        let sourceBearing = atan2(dE, dN) * 180 / .pi
        // A counter-clockwise rotation by r lowers every bearing by r.
        var rotation = (sourceBearing - bearingDeg).truncatingRemainder(dividingBy: 360)
        if rotation > 180 { rotation -= 360 } else if rotation <= -180 { rotation += 360 }
        let relocation = Relocation(dE: position.easting - a.utm.easting, dN: position.northing - a.utm.northing,
                                    rotationDeg: rotation, pivot: a.utm)
        return SitePackage(schemaVersion: schemaVersion, origin: origin, controlPoints: controlPoints,
                           relocation: relocation, synthetic: synthetic, markers: markers)
    }
}

public enum SensorEvent: Codable, Sendable {
    case arPose(t: Double, x: Double, y: Double, z: Double, yaw: Double?, tracking: String)
    case gps(t: Double, lat: Double, lon: Double, hAcc: Double)
    case heading(t: Double, trueDeg: Double, accDeg: Double)
    /// `range` is the camera-to-hit distance in metres; nil in recordings made before it was stored.
    /// `captureSigma` is the capture part of the measurement uncertainty (source, distance, sample spread, see
    /// `CaptureSigma`); nil in older recordings, which keep the range-only sigma.
    case controlTap(t: Double, pointId: String, x: Double, y: Double, z: Double, range: Double? = nil,
                    captureSigma: Double? = nil)
}

public struct SensorLog {
    public static func encodeLine(_ e: SensorEvent) throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        var data = try encoder.encode(e)
        data.append(10)
        return data
    }
    public static func decode(_ data: Data) throws -> [SensorEvent] {
        try data.split(separator: 10).compactMap { line in
            if line.allSatisfy({ $0 == 13 || $0 == 32 || $0 == 9 }) { return nil }
            return try JSONDecoder().decode(SensorEvent.self, from: Data(line))
        }
    }
}
