import Foundation

/// How importing a results folder treats the site that is already loaded.
public enum ResultsImportDecision: Equatable, Sendable {
    /// The folder brings its own `site.json` that differs from the loaded site: use it, drop the old layers.
    case replaceSite
    /// Load into the current site; `append` adds the layers to the ones already shown.
    case keepCurrentSite(append: Bool)
    /// Nothing to keep and no site in the folder: build a site from the manifest grid (no control points).
    case manifestGrid

    /// - Parameters:
    ///   - packageSite: the folder's own site (manifest `site` key or a sibling `site.json`), nil when it has none.
    ///   - currentSite: the loaded site, nil when nothing is loaded.
    ///   - hasLayers: whether layers are currently loaded.
    ///   - siteIsPinned: the user imported, edited or placed the current site on purpose.
    public static func decide(packageSite: SitePackage?, currentSite: SitePackage?, hasLayers: Bool,
                              siteIsPinned: Bool) -> ResultsImportDecision {
        if let packageSite {
            // Same dataset imported again (or a second folder of it): keep stacking layers.
            if let currentSite, currentSite.sameContent(as: packageSite) { return .keepCurrentSite(append: hasLayers) }
            return .replaceSite
        }
        guard currentSite != nil, hasLayers || siteIsPinned else { return .manifestGrid }
        return .keepCurrentSite(append: hasLayers)
    }
}

extension SitePackage {
    /// True when both sites encode to the same JSON (origin, points, relocation, synthetic flag).
    public func sameContent(as other: SitePackage) -> Bool {
        guard let left = try? encodedJSON(), let right = try? other.encodedJSON() else { return false }
        return left == right
    }
}

/// Distances and guidance for sampling a ground point with horizontal-plane raycasts.
public enum GroundSampling {
    /// Hits farther than this from the camera are rejected; plane raycasts get unreliable at grazing angles.
    public static let maximumRange = 15.0
    /// Above this range the sample is accepted with a warning and a larger measurement sigma.
    public static let comfortableRange = 8.0
    /// Where the user should stand relative to the point for a good sample.
    public static let recommendedRange = 5.0

    /// Extra horizontal uncertainty (m) of a raycast hit `range` metres from the camera: none up to
    /// `comfortableRange` (unchanged behaviour for close samples), then 5 cm per further metre for the grazing
    /// angle and the harder aim at a small mark, so a 15 m sample adds 0.35 m.
    public static func rangeSigma(_ range: Double) -> Double {
        guard range.isFinite, range > comfortableRange else { return 0 }
        return 0.05 * (range - comfortableRange)
    }

    /// Measurement sigma of a control point sampled from `range` metres. Never below 10 cm.
    public static func sigma(pointSigma: Double, range: Double) -> Double {
        hypot(max(0.1, pointSigma), rangeSigma(range))
    }

    /// Instruction shown on a point card before sampling, or nil when the user is already close enough.
    public static func approachText(distance: Double?, reliable: Bool) -> String? {
        guard let distance, distance.isFinite, distance > recommendedRange else { return nil }
        let qualifier = reliable ? "" : " (GPS uncertain)"
        return String(format: "Walk to the point: about %.0f m away%@. Stand within ~%.0f m and aim the crosshair at the mark.",
                      distance, qualifier, recommendedRange)
    }

    /// A usable ground hit must be below the camera and within the bounded plane-raycast range.
    /// Invalid geometry must allow the next raycast result or fallback target to be tried.
    public static func acceptsHit(range: Double, verticalOffset: Double) -> Bool {
        range.isFinite && (0...maximumRange).contains(range)
            && verticalOffset.isFinite && verticalOffset < -0.3
    }

    /// Short field guidance when the target cannot be captured. Czech wording was requested for field use.
    public static func noGroundText(distance: Double?, farHit: Double?) -> String {
        "Přijděte blíž k bodu a namiřte na zem."
    }

    /// Warning appended to the status after a sample beyond `comfortableRange`, or nil for a close sample.
    public static func rangeWarning(range: Double) -> String? {
        guard range.isFinite, range > comfortableRange else { return nil }
        return String(format: "Sampled from %.0f m, so it counts less (σ +%.2f m). Walk closer and sample again for a better fit.",
                      range, rangeSigma(range))
    }
}

extension NearbyCandidate {
    /// Human label for a registry candidate that is not in the site yet, without its registry code.
    public var displayName: String {
        source == .cuzkCadastre ? title : source.isGeodetic ? "Survey mark (ČÚZK)" : ControlPointNames.featureKind(note) ?? "Map feature (OpenStreetMap)"
    }
}

/// Where the map opens: the user, else the selected point, else the whole site.
public enum MapInitialFocus: Equatable, Sendable {
    case user(GeoPoint)
    case point(GeoPoint)
    case site

    /// Cached, future-dated or inaccurate fixes must not claim the initial user focus.
    public static func acceptsLocation(age: Double, accuracy: Double) -> Bool {
        age.isFinite && (0..<15).contains(age) && accuracy.isFinite
            && accuracy > 0 && accuracy <= NearbyCache.maximumAccuracy
    }

    private static func isValid(_ point: GeoPoint) -> Bool {
        (-90...90).contains(point.latitude) && (-180...180).contains(point.longitude)
    }

    public static func choose(user: GeoPoint?, selectedPoint: GeoPoint?) -> MapInitialFocus {
        if let user, isValid(user) { return .user(user) }
        if let selectedPoint, isValid(selectedPoint) { return .point(selectedPoint) }
        return .site
    }
}

/// One initial device focus, with a late fix allowed until the user moves the map.
public struct MapFocusState: Sendable {
    public private(set) var hasFramed = false
    private var centeredOnUser = false
    public var userMovedMap = false

    public init() {}

    public mutating func shouldFocus(_ focus: MapInitialFocus, requested: Bool = false) -> Bool {
        switch focus {
        case .user:
            guard requested || (!centeredOnUser && !userMovedMap) else { return false }
            centeredOnUser = true
        case .point, .site:
            guard !hasFramed && !userMovedMap else { return false }
        }
        hasFramed = true
        return true
    }
}

/// A loaded site must be near a fresh, reasonably accurate consumer GPS fix: both its effective origin and its
/// nearest ground control point. A site whose origin is close but whose every ground point is kilometres away is
/// still unusable here, so the larger of the two distances is compared with the threshold.
public enum SiteGPSProximity {
    public static let warningDistance = 2_000.0
    public static let maximumAccuracy = 50.0
    public static let maximumAge = 3.0

    /// Returns distance rounded to 100 m for diagnostics, or nil when no warning is justified.
    /// Stale, future-dated, missing or inaccurate fixes must not accuse a site of being misplaced.
    public static func farDistance(site: SitePackage, fix: UTM33?, accuracy: Double?, age: Double?) -> Double? {
        guard let distance = siteDistance(site: site, fix: fix, accuracy: accuracy, age: age),
              distance > warningDistance else { return nil }
        return (distance / 100).rounded() * 100
    }

    /// True or false from a usable fix; nil when the fix cannot decide, so the caller keeps its last verdict
    /// instead of hiding the warning between GPS updates.
    public static func isFar(site: SitePackage, fix: UTM33?, accuracy: Double?, age: Double?) -> Bool? {
        guard let distance = siteDistance(site: site, fix: fix, accuracy: accuracy, age: age) else { return nil }
        return distance > warningDistance
    }

    private static func siteDistance(site: SitePackage, fix: UTM33?, accuracy: Double?, age: Double?) -> Double? {
        guard let fix, let accuracy, let age,
              accuracy.isFinite, accuracy > 0, accuracy <= maximumAccuracy,
              age.isFinite, (0...maximumAge).contains(age) else { return nil }
        guard fix.easting.isFinite, fix.northing.isFinite else { return nil }
        func distance(_ point: UTM33) -> Double? {
            let placed: UTM33 = site.relocation?.apply(point) ?? point
            let value: Double = hypot(fix.easting - placed.easting, fix.northing - placed.northing)
            return value.isFinite ? value : nil
        }
        guard let originDistance = distance(site.origin) else { return nil }
        let groundDistances: [Double] = site.controlPoints.filter { $0.kind == .ground }.compactMap { distance($0.utm) }
        guard let nearestGround = groundDistances.min() else { return originDistance }
        return max(originDistance, nearestGround)
    }
}
