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

/// Distances and texts for sampling a ground point with the LiDAR raycast.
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

    /// Error shown when no stable ground hit was found.
    /// - Parameters:
    ///   - distance: estimated distance from the user to the point, if known.
    ///   - farHit: range of a ground hit that was rejected for being beyond `maximumRange`, if any.
    public static func noGroundText(distance: Double?, farHit: Double?) -> String {
        var parts: [String] = []
        if let farHit, farHit.isFinite {
            parts.append(String(format: "The ground under the crosshair is %.0f m away; sampling works up to %.0f m.", farHit, maximumRange))
        } else {
            parts.append(String(format: "No flat ground found under the crosshair within %.0f m.", maximumRange))
        }
        if let distance, distance.isFinite, distance > recommendedRange {
            parts.append(String(format: "The point is about %.0f m away: walk to within ~%.0f m of it.", distance, recommendedRange))
        }
        parts.append("Aim the crosshair lower, at the mark itself, and sweep the iPad slowly over the ground first. "
            + "Plain, wet or shiny surfaces may not be detected; textured pavement or grass works best.")
        return parts.joined(separator: " ")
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
        source.isGeodetic ? "Survey mark (ČÚZK)" : ControlPointNames.featureKind(note) ?? "Map feature (OpenStreetMap)"
    }
}

/// Where the map opens: the user, else the selected point, else the whole site.
public enum MapInitialFocus: Equatable, Sendable {
    case user(GeoPoint)
    case point(GeoPoint)
    case site

    public static func choose(user: GeoPoint?, selectedPoint: GeoPoint?) -> MapInitialFocus {
        if let user, user.latitude.isFinite, user.longitude.isFinite { return .user(user) }
        if let selectedPoint { return .point(selectedPoint) }
        return .site
    }
}
