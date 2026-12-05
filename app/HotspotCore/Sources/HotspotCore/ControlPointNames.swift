import Foundation

/// Human labels for control points, so the field UI says "Survey mark A" instead of a registry code such as
/// `PPBP-729272-1055`. Letters and numbers follow the order of the points in `site.json`, so a label does not
/// change while the user walks; it changes only when points are added or removed. The raw id stays available
/// through `ControlPoint.id` for a details row.
public struct ControlPointNames: Equatable, Sendable {
    public enum Category: String, Sendable {
        /// ČÚZK geodetic mark (PPBP, ZPBP, ZhB) or an OpenStreetMap `survey_point`.
        case surveyMark
        /// Point picked by hand on the orthophoto.
        case mapPicked
        /// Volunteer-mapped OpenStreetMap feature (lamp, manhole, hydrant, ...).
        case mapFeature
        /// Distant landmark used for heading only.
        case landmark
        /// Independent check point (`CHECK-` prefix, as written by `scripts/make_ntk_package.py`); compare, do not sample.
        case checkPoint
        /// Any other imported or synthetic ground point.
        case other
    }

    private var names: [String: String] = [:]
    private var categories: [String: Category] = [:]

    public init() {}

    public init(points: [ControlPoint]) {
        var counters: [String: Int] = [:]
        for point in points {
            let category = Self.category(of: point)
            categories[point.id] = category
            let base: String
            switch category {
            case .surveyMark: base = "Survey mark"
            case .mapPicked: base = "Picked on map"
            case .checkPoint: base = "Check point"
            case .other: base = point.note?.localizedCaseInsensitiveContains("synthetic") == true ? "Demo point" : "Point"
            case .mapFeature: base = Self.featureKind(point.note) ?? "Map feature"
            case .landmark:
                if let name = Self.quotedName(point.note) { names[point.id] = name; continue }
                base = "Landmark"
            }
            let index = counters[base, default: 0]
            counters[base] = index + 1
            // Survey marks get letters (A, B, ...), so "mark A" and "mark B" read as a pair; the rest get numbers.
            names[point.id] = base + " " + (category == .surveyMark ? Self.letters(index) : String(index + 1))
        }
    }

    /// Human label for a point id; an unknown id (for example a point removed meanwhile) gets a neutral label.
    public func name(_ id: String) -> String { names[id] ?? "Unnamed point" }

    public func category(_ id: String) -> Category? { categories[id] }

    /// Spreadsheet-style letters: 0 → A, 25 → Z, 26 → AA.
    public static func letters(_ index: Int) -> String {
        var value = max(0, index)
        var result = ""
        repeat {
            result = String(UnicodeScalar(UInt8(65 + value % 26))) + result
            value = value / 26 - 1
        } while value >= 0
        return result
    }

    public static func category(of point: ControlPoint) -> Category {
        if point.kind == .distantTarget { return .landmark }
        let id = point.id.uppercased()
        let note = point.note ?? ""
        if id.hasPrefix("CHECK-") { return .checkPoint }
        if note == SitePackage.pickedPointNote || id.hasPrefix(SitePackage.pickedPointPrefix) { return .mapPicked }
        if ["PPBP-", "ZPBP-", "ZHB-"].contains(where: { id.hasPrefix($0) }) || note.contains("ČÚZK") { return .surveyMark }
        if id.hasPrefix("OSM-") || note.contains(NearbyCandidate.Source.osm.label) {
            return featureKind(note) == "Survey mark" ? .surveyMark : .mapFeature
        }
        return .other
    }

    /// Short everyday name of an OpenStreetMap feature, read from the note written by `NearbyRegistries`.
    public static func featureKind(_ note: String?) -> String? {
        guard let note = note?.lowercased() else { return nil }
        let kinds: [(String, String)] = [
            ("survey point", "Survey mark"), ("street lamp", "Lamp post"), ("underground hydrant", "Hydrant cover"),
            ("fire hydrant", "Hydrant"), ("manhole", "Manhole cover"), ("power pylon", "Pylon"),
            ("power pole", "Power pole"), ("boundary stone", "Boundary stone"), ("wayside cross", "Wayside cross")
        ]
        return kinds.first { note.contains($0.0) }?.1
    }

    /// Name in single quotes, as the Python `controlpoints` step writes landmarks: "observation tower 'Petřín' ...".
    static func quotedName(_ note: String?) -> String? {
        guard let note, let start = note.firstIndex(of: "'") else { return nil }
        let rest = note[note.index(after: start)...]
        guard let end = rest.firstIndex(of: "'") else { return nil }
        let name = rest[..<end].trimmingCharacters(in: .whitespaces)
        return name.isEmpty || name.count > 40 ? nil : name
    }
}
