import Foundation

/// Distance, direction and display rules for the map screen, kept free of MapKit so they can be tested.
public enum MapNavigation {
    /// Mean Earth radius (IUGG). Over the tens to hundreds of metres used on site the spherical error is negligible.
    public static let earthRadius = 6_371_008.8
    /// Relative bearings within this many degrees of 0 or 180 are reported as straight ahead or behind.
    public static let aheadToleranceDeg = 5.0

    /// Accuracy class of a control point, used for its map colour.
    public enum PointQuality: Equatable, Sendable {
        /// σ ≤ 0.15 m: survey-grade point, shown green.
        case precise
        /// σ ≤ 0.3 m: for example a point picked on the orthophoto, shown yellow.
        case usable
        /// Larger or invalid σ, shown gray.
        case coarse

        public init(sigma: Double) {
            if sigma.isFinite, sigma > 0, sigma <= 0.15 { self = .precise }
            else if sigma.isFinite, sigma > 0, sigma <= 0.3 { self = .usable }
            else { self = .coarse }
        }
    }

    /// Great-circle distance in metres, or NaN for invalid input.
    public static func distance(fromLat: Double, fromLon: Double, toLat: Double, toLon: Double) -> Double {
        guard valid(fromLat, fromLon), valid(toLat, toLon) else { return .nan }
        let phi1 = fromLat * .pi / 180, phi2 = toLat * .pi / 180
        let deltaPhi = phi2 - phi1, deltaLambda = (toLon - fromLon) * .pi / 180
        let a = sin(deltaPhi / 2) * sin(deltaPhi / 2) + cos(phi1) * cos(phi2) * sin(deltaLambda / 2) * sin(deltaLambda / 2)
        return 2 * earthRadius * atan2(sqrt(a), sqrt(max(0, 1 - a)))
    }

    /// Initial true azimuth in degrees clockwise from true north, in [0, 360), or NaN for invalid or identical points.
    public static func azimuth(fromLat: Double, fromLon: Double, toLat: Double, toLon: Double) -> Double {
        guard valid(fromLat, fromLon), valid(toLat, toLon), fromLat != toLat || fromLon != toLon else { return .nan }
        let phi1 = fromLat * .pi / 180, phi2 = toLat * .pi / 180
        let deltaLambda = (toLon - fromLon) * .pi / 180
        let y = sin(deltaLambda) * cos(phi2)
        let x = cos(phi1) * sin(phi2) - sin(phi1) * cos(phi2) * cos(deltaLambda)
        return normalized(atan2(y, x) * 180 / .pi)
    }

    /// Direction of a target relative to the user's heading in degrees, in (-180, 180]; positive means to the right.
    public static func relativeBearing(azimuth: Double, heading: Double) -> Double {
        guard azimuth.isFinite, heading.isFinite else { return .nan }
        var value = (azimuth - heading).truncatingRemainder(dividingBy: 360)
        if value > 180 { value -= 360 } else if value <= -180 { value += 360 }
        return value
    }

    /// Short distance text such as "8.5 m", "22 m" or "1.25 km".
    public static func distanceText(_ metres: Double) -> String {
        guard metres.isFinite, metres >= 0 else { return "n/a" }
        if metres < 10 { return String(format: "%.1f m", metres) }
        if metres < 1000 { return String(format: "%.0f m", metres) }
        return String(format: "%.2f km", metres / 1000)
    }

    /// Guidance such as "22 m, 40° right". Without a valid heading the true azimuth is given instead.
    public static func guidance(distance: Double, azimuth: Double, heading: Double?) -> String {
        let length = distanceText(distance)
        guard azimuth.isFinite else { return length }
        guard let heading, heading.isFinite, heading >= 0 else { return String(format: "%@, azimuth %.0f°", length, azimuth) }
        let relative = relativeBearing(azimuth: azimuth, heading: heading)
        if abs(relative) <= aheadToleranceDeg { return "\(length), straight ahead" }
        if abs(relative) >= 180 - aheadToleranceDeg { return "\(length), behind you" }
        return String(format: "%@, %.0f° %@", length, abs(relative), relative > 0 ? "right" : "left")
    }

    /// Convex hull of the points, counter-clockwise without a repeated first point; empty for fewer than three
    /// non-collinear points. Used as the survey area outline when only isolines or raster corners are known.
    public static func convexHull(_ points: [EN]) -> [EN] {
        let sorted = points.filter { $0.e.isFinite && $0.n.isFinite }
            .sorted { $0.e == $1.e ? $0.n < $1.n : $0.e < $1.e }
        guard sorted.count >= 3 else { return [] }
        func cross(_ o: EN, _ a: EN, _ b: EN) -> Double { (a.e - o.e) * (b.n - o.n) - (a.n - o.n) * (b.e - o.e) }
        var lower: [EN] = []
        for point in sorted {
            while lower.count >= 2, cross(lower[lower.count - 2], lower[lower.count - 1], point) <= 0 { lower.removeLast() }
            lower.append(point)
        }
        var upper: [EN] = []
        for point in sorted.reversed() {
            while upper.count >= 2, cross(upper[upper.count - 2], upper[upper.count - 1], point) <= 0 { upper.removeLast() }
            upper.append(point)
        }
        let hull = Array(lower.dropLast() + upper.dropLast())
        return hull.count >= 3 ? hull : []
    }

    private static func valid(_ lat: Double, _ lon: Double) -> Bool {
        lat.isFinite && lon.isFinite && (-90...90).contains(lat) && (-180...180).contains(lon)
    }

    private static func normalized(_ degrees: Double) -> Double {
        let value = degrees.truncatingRemainder(dividingBy: 360)
        guard value < 0 else { return value }
        return value + 360 < 360 ? value + 360 : 0
    }
}
