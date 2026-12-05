import Foundation

/// Snapshot of the ground control points for the calibration panel: usable points within the nearby radius sorted by
/// source quality then GPS distance, with sampled and excluded points kept for manual selection.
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
        public let origin: ControlPointOrigin
        /// GPS distance in whole metres to the shown (possibly relocated) point; nil without a position.
        public let distance: Double?
    }

    public let quality: GPSQuality
    /// Reported horizontal GPS uncertainty in whole metres, when the fix reports a valid one.
    public let accuracy: Double?
    /// Unsampled nearby ground points, ČÚZK first and OSM last, then nearest. Empty unless GPS is usable.
    public let nearby: [Entry]
    /// Sampled and excluded points in source and distance order, with residuals visible at any distance.
    public let retained: [Entry]
    /// Every other ground point: farther than the radius, or all unsampled points when GPS cannot confirm proximity.
    public let other: [Entry]

    /// Every ground point stays available, including far points and points without a usable GPS fix.
    /// Proximity only affects ordering and recommendation, never visibility or capture eligibility.
    public var visible: [Entry] {
        let entries = nearby + other + retained
        return [0, 1, 2].flatMap { priority in entries.filter { $0.origin.calibrationPriority == priority } }
    }

    public let hasRegistryPoints: Bool

    /// Prefer an unsampled ČÚZK point even beyond the lookup radius. OSM is never recommended while the site
    /// contains ČÚZK points, including when those points have already been sampled or excluded.
    public var recommendedID: String? {
        guard quality == .usable else { return nil }
        let candidates: [Entry] = (nearby + other).filter { !ControlPoint.isCheckPointID($0.id) }
        if let registry = candidates.first(where: { $0.origin.isCuzk }) { return registry.id }
        return candidates.first { !hasRegistryPoints || $0.origin != .openStreetMap }?.id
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
        let groundPoints: [ControlPoint] = site.controlPoints.filter { $0.kind == .ground }
        let rawEntries: [Entry] = groundPoints.map { point in
            let placed = site.relocation?.apply(point.utm) ?? point.utm
            let distance = usablePosition.map { hypot(placed.easting - $0.easting, placed.northing - $0.northing) }
            let origin = ControlPointOrigin(point: point, siteIsSynthetic: site.synthetic == true, source: nil)
            return Entry(id: point.id, origin: origin, distance: distance.flatMap { $0.isFinite ? $0 : nil })
        }
        let entries: [Entry] = rawEntries.sorted {
            if $0.origin.calibrationPriority != $1.origin.calibrationPriority {
                return $0.origin.calibrationPriority < $1.origin.calibrationPriority
            }
            if $0.distance != $1.distance { return ($0.distance ?? .infinity) < ($1.distance ?? .infinity) }
            return $0.id < $1.id
        }
        hasRegistryPoints = entries.contains { $0.origin.isCuzk }
        // The radius test uses the exact distance; only the displayed value is rounded.
        let isNearby = { (entry: Entry) in
            fixQuality == .usable && (entry.distance ?? .infinity) <= NearbySelection.displayRadius
        }
        retained = entries.filter { retainedIDs.contains($0.id) }.map(Self.displayEntry)
        nearby = entries.filter { !retainedIDs.contains($0.id) && isNearby($0) }.map(Self.displayEntry)
        other = entries.filter { !retainedIDs.contains($0.id) && !isNearby($0) }.map(Self.displayEntry)
    }

    private static func displayEntry(_ entry: Entry) -> Entry {
        Entry(id: entry.id, origin: entry.origin, distance: entry.distance.map { $0.rounded() })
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
        } else if point.id.hasPrefix("OSM-") || source == NearbyCandidate.Source.osm.label {
            self = .openStreetMap
        } else if let source, source.hasPrefix("CUZK") || source.hasPrefix("ČÚZK") {
            self = .registry(source)
        } else if ["PPBP-", "ZPBP-", "ZhB-"].contains(where: { point.id.hasPrefix($0) }) {
            // Pipeline sites keep the catalogue identifier even without a registry-prefixed note.
            self = .registry("ČÚZK")
        } else {
            self = .imported(source.flatMap { $0.isEmpty ? nil : $0 })
        }
    }

    public var isCuzk: Bool {
        if case let .registry(name) = self { return name.hasPrefix("ČÚZK") || name.hasPrefix("CUZK") }
        return false
    }

    /// Registry marks precede other points; OSM features always come last.
    fileprivate var calibrationPriority: Int { isCuzk ? 0 : self == .openStreetMap ? 2 : 1 }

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
