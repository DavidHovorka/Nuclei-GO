import Foundation

/// Snapshot of the ground control points for the calibration panel: usable points within the nearby radius sorted by
/// GPS distance, every sampled or excluded point regardless of distance, and the remaining points for manual selection.
/// Distances are rounded to whole metres, so a stationary user with GPS jitter produces equal snapshots and the UI
/// is not republished on every fix.
public struct CalibrationSelection: Equatable, Sendable {
    /// A fix older than this no longer confirms where the user stands.
    public static let maximumFixAge = 15.0

    public enum GPSQuality: String, Sendable {
        case missing, stale, inaccurate, usable
    }

    public struct Entry: Equatable, Sendable {
        public let id: String
        /// GPS distance in whole metres to the shown (possibly relocated) point; nil without a position.
        public let distance: Double?
    }

    public let quality: GPSQuality
    /// Reported horizontal GPS uncertainty in whole metres, when the fix reports a valid one.
    public let accuracy: Double?
    /// Unsampled ground points within `NearbySelection.displayRadius`, nearest first. Empty unless GPS is usable.
    public let nearby: [Entry]
    /// Sampled and excluded points, nearest first, so their residuals stay visible at any distance.
    public let retained: [Entry]
    /// Every other ground point: farther than the radius, or all unsampled points when GPS cannot confirm proximity.
    public let other: [Entry]

    /// Every ground point stays available, including far points and points without a usable GPS fix.
    /// Proximity only affects ordering and recommendation, never visibility or capture eligibility.
    public var visible: [Entry] { nearby + other + retained }

    /// Recommend the nearest unsampled point only with a usable position, even outside the lookup radius.
    public var recommendedID: String? {
        guard quality == .usable else { return nil }
        let candidates: [Entry] = nearby + other
        return candidates.first(where: { !ControlPoint.isCheckPointID($0.id) })?.id
    }

    public init(site: SitePackage, position: UTM33?, accuracy: Double?, age: Double?, retainedIDs: Set<String>) {
        let fixQuality: GPSQuality
        if let position, position.easting.isFinite, position.northing.isFinite, let accuracy, let age {
            if !age.isFinite || age < 0 || age >= Self.maximumFixAge {
                fixQuality = .stale
            } else if !accuracy.isFinite || accuracy <= 0 || accuracy > NearbyCache.maximumAccuracy {
                fixQuality = .inaccurate
            } else {
                fixQuality = .usable
            }
        } else {
            fixQuality = .missing
        }
        quality = fixQuality
        self.accuracy = accuracy.flatMap { $0.isFinite && $0 > 0 ? $0.rounded() : nil }
        let usablePosition = position.flatMap { $0.easting.isFinite && $0.northing.isFinite ? $0 : nil }
        let entries = site.controlPoints.filter { $0.kind == .ground }.map { point in
            let placed = site.relocation?.apply(point.utm) ?? point.utm
            let distance = usablePosition.map { hypot(placed.easting - $0.easting, placed.northing - $0.northing) }
            return Entry(id: point.id, distance: distance.flatMap { $0.isFinite ? $0 : nil })
        }.sorted {
            if $0.distance != $1.distance { return ($0.distance ?? .infinity) < ($1.distance ?? .infinity) }
            return $0.id < $1.id
        }
        // The radius test uses the exact distance; only the displayed value is rounded.
        let isNearby = { (entry: Entry) in
            fixQuality == .usable && (entry.distance ?? .infinity) <= NearbySelection.displayRadius
        }
        retained = entries.filter { retainedIDs.contains($0.id) }.map(Self.displayEntry)
        nearby = entries.filter { !retainedIDs.contains($0.id) && isNearby($0) }.map(Self.displayEntry)
        other = entries.filter { !retainedIDs.contains($0.id) && !isNearby($0) }.map(Self.displayEntry)
    }

    private static func displayEntry(_ entry: Entry) -> Entry {
        Entry(id: entry.id, distance: entry.distance.map { $0.rounded() })
    }
}

/// Where a control point came from, so the panel can tell surveyed, registry, map-picked and synthetic points apart.
public enum ControlPointOrigin: Equatable, Sendable {
    /// Point of a synthetic demo site; it marks nothing physical.
    case synthetic
    /// Point picked by hand on the orthophoto; its position is only as good as the tap.
    case mapPicked
    /// Geodetic point added from a public registry (ČÚZK); the label names the registry layer.
    case registry(String)
    /// Volunteer-mapped OpenStreetMap node.
    case openStreetMap
    /// Point that came with the imported site or results, with the source named there if any.
    case imported(String?)

    public init(point: ControlPoint, siteIsSynthetic: Bool, source: String?) {
        if point.note == SitePackage.pickedPointNote {
            self = .mapPicked
        } else if let note = point.note, note.hasPrefix(SitePackage.registryNotePrefix) {
            let label = note.dropFirst(SitePackage.registryNotePrefix.count).prefix { $0 != ":" }
            self = label == NearbyCandidate.Source.osm.label ? .openStreetMap : .registry(String(label))
        } else if siteIsSynthetic {
            self = .synthetic
        } else {
            self = .imported(source.flatMap { $0.isEmpty ? nil : $0 })
        }
    }

    /// Short English label shown on the point card.
    public var label: String {
        switch self {
        case .synthetic: return "Synthetic demo point, not surveyed"
        case .mapPicked: return "Picked on the map, approximate position"
        case let .registry(name): return "Registry point (\(name)). Find the physical mark."
        case .openStreetMap: return "OpenStreetMap point, mapped by volunteers. Verify on site."
        case let .imported(source): return source.map { "Imported point from \($0)" } ?? "Imported point, source not stated"
        }
    }
}

public enum DisplayValue {
    /// Rounds to the nearest `step`; non-finite input becomes infinity so the UI shows a dash.
    public static func rounded(_ value: Double, step: Double = 0.1) -> Double {
        guard value.isFinite, step.isFinite, step > 0 else { return .infinity }
        return (value / step).rounded() * step
    }

    /// Rounds up to the next `step`, for safety margins that must never be displayed smaller than computed.
    public static func roundedUp(_ value: Double, step: Double = 0.1) -> Double {
        guard value.isFinite, step.isFinite, step > 0 else { return .infinity }
        let steps = value / step
        // Tolerate binary noise such as 0.30000000000000004 so exact multiples do not jump a step.
        let nearest = steps.rounded()
        return (abs(steps - nearest) < 1e-9 ? nearest : steps.rounded(.up)) * step
    }
}
