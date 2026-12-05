import Foundation

extension SitePackage.Relocation {
    /// Inverse of `apply`: maps a point of the relocated site back to the original site coordinates.
    public func unapply(_ point: UTM33) -> UTM33 {
        let shifted = EN(e: point.easting - dE - pivot.easting, n: point.northing - dN - pivot.northing)
        let offset = rotated(shifted, -rotationDeg * .pi / 180)
        return UTM33(easting: pivot.easting + offset.e, northing: pivot.northing + offset.n)
    }
}

extension SitePackage {
    /// Ortofoto ČR has about 0.2 m positional error; picking a feature by hand adds roughly as much again.
    public static let pickedPointSigma = 0.3
    public static let pickedPointNote = "picked on orthophoto"
    public static let pickedPointPrefix = "ORTHO-"
    /// Picked points farther than this from the site origin are rejected as accidental.
    public static let maximumPickDistance = 10_000.0

    /// Position where a stored control point is shown, after any relocation.
    public func shownPosition(of point: ControlPoint) -> UTM33 { relocation?.apply(point.utm) ?? point.utm }

    /// True when both packages share origin and relocation, so local site frames and calibrations are interchangeable.
    public func hasSamePlacement(as other: SitePackage) -> Bool {
        guard origin == other.origin else { return false }
        switch (relocation, other.relocation) {
        case (nil, nil): return true
        case let (left?, right?):
            return left.dE == right.dE && left.dN == right.dN && left.rotationDeg == right.rotationDeg && left.pivot == right.pivot
        default: return false
        }
    }

    /// Returns a new package with `point` appended. The point must satisfy the same rules as `load`.
    public func adding(_ point: ControlPoint) throws -> SitePackage {
        guard !point.id.isEmpty, !controlPoints.contains(where: { $0.id == point.id }),
              point.utm.easting.isFinite, point.utm.northing.isFinite,
              point.sigma.isFinite, point.sigma > 0 else { throw CoreError.invalidValue }
        return SitePackage(schemaVersion: schemaVersion, origin: origin, controlPoints: controlPoints + [point],
                           relocation: relocation, synthetic: synthetic)
    }

    /// Returns a new package without the control point `identifier`.
    public func removing(pointID identifier: String) throws -> SitePackage {
        guard controlPoints.contains(where: { $0.id == identifier }) else { throw CoreError.invalidValue }
        return SitePackage(schemaVersion: schemaVersion, origin: origin, controlPoints: controlPoints.filter { $0.id != identifier },
                           relocation: relocation, synthetic: synthetic)
    }

    /// First identifier `<prefix><n>` (n = 1, 2, ...) that no control point uses yet.
    public func unusedPointID(prefix: String = SitePackage.pickedPointPrefix) -> String {
        let used = Set(controlPoints.map(\.id))
        var index = 1
        while used.contains("\(prefix)\(index)") { index += 1 }
        return "\(prefix)\(index)"
    }

    /// Ground control point for a position picked on the orthophoto. `lat`/`lon` are where the user sees the feature,
    /// so the stored EPSG:3045 coordinates undo any relocation: `shownPosition(of:)` returns the picked position again.
    public func pickedPoint(lat: Double, lon: Double) throws -> ControlPoint {
        guard lat.isFinite, lon.isFinite, (-90...90).contains(lat), (-180...180).contains(lon) else { throw CoreError.invalidValue }
        let shown = Projection.utm33(lat: lat, lon: lon)
        guard shown.easting.isFinite, shown.northing.isFinite else { throw CoreError.invalidValue }
        let stored = relocation?.unapply(shown) ?? shown
        let shownOrigin = relocation?.apply(origin) ?? origin
        guard stored.easting.isFinite, stored.northing.isFinite,
              hypot(shown.easting - shownOrigin.easting, shown.northing - shownOrigin.northing) <= Self.maximumPickDistance else {
            throw CoreError.invalidValue
        }
        return ControlPoint(id: unusedPointID(), utm: stored, sigma: Self.pickedPointSigma, kind: .ground, note: Self.pickedPointNote)
    }

    /// Pretty `site.json` encoding that `SitePackage.load` reads back unchanged.
    public func encodedJSON() throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        return try encoder.encode(self)
    }
}
