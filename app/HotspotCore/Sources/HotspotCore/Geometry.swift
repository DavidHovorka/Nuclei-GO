import Foundation

public struct EN: Equatable, Codable, Sendable {
    public var e: Double
    public var n: Double
    public init(e: Double, n: Double) { self.e = e; self.n = n }
}

public struct UTM33: Equatable, Codable, Sendable {
    public var easting: Double
    public var northing: Double
    public init(easting: Double, northing: Double) {
        self.easting = easting; self.northing = northing
    }
}

func wrapped(_ angle: Double) -> Double {
    guard angle.isFinite else { return .nan }
    let value = angle.remainder(dividingBy: 2 * .pi)
    return value <= -.pi ? value + 2 * .pi : value
}

func rotated(_ point: EN, _ theta: Double) -> EN {
    EN(e: cos(theta) * point.e - sin(theta) * point.n,
       n: sin(theta) * point.e + cos(theta) * point.n)
}

public enum Projection {
    private static let flattening = 1 / 298.257222101
    private static let eccentricity = sqrt(flattening * (2 - flattening))
    private static let thirdFlattening = flattening / (2 - flattening)
    private static let radius: Double = {
        let value = thirdFlattening
        return 6378137 / (1 + value) * (1 + pow(value, 2) / 4 + pow(value, 4) / 64 + pow(value, 6) / 256)
    }()
    private static let alpha: [Double] = {
        let value = thirdFlattening
        return [
            value / 2 - 2 * pow(value, 2) / 3 + 5 * pow(value, 3) / 16 + 41 * pow(value, 4) / 180 - 127 * pow(value, 5) / 288 + 7891 * pow(value, 6) / 37800,
            13 * pow(value, 2) / 48 - 3 * pow(value, 3) / 5 + 557 * pow(value, 4) / 1440 + 281 * pow(value, 5) / 630 - 1983433 * pow(value, 6) / 1935360,
            61 * pow(value, 3) / 240 - 103 * pow(value, 4) / 140 + 15061 * pow(value, 5) / 26880 + 167603 * pow(value, 6) / 181440,
            49561 * pow(value, 4) / 161280 - 179 * pow(value, 5) / 168 + 6601661 * pow(value, 6) / 7257600,
            34729 * pow(value, 5) / 80640 - 3418889 * pow(value, 6) / 1995840,
            212378941 * pow(value, 6) / 319334400
        ]
    }()

    public static func utm33(lat: Double, lon: Double) -> UTM33 {
        guard lat.isFinite, lon.isFinite, abs(lat) < 90, abs(lon - 15) < 90 else {
            return UTM33(easting: .nan, northing: .nan)
        }
        let latitude = lat * .pi / 180
        let longitude = (lon - 15) * .pi / 180
        let tau = tan(latitude)
        let sigma = sinh(eccentricity * atanh(eccentricity * tau / hypot(1, tau)))
        let tauPrime = tau * hypot(1, sigma) - sigma * hypot(1, tau)
        let xiPrime = atan2(tauPrime, cos(longitude))
        let etaPrime = asinh(sin(longitude) / hypot(tauPrime, cos(longitude)))
        var xi = xiPrime
        var eta = etaPrime
        for (index, coefficient) in alpha.enumerated() {
            let order = Double(2 * (index + 1))
            xi += coefficient * sin(order * xiPrime) * cosh(order * etaPrime)
            eta += coefficient * cos(order * xiPrime) * sinh(order * etaPrime)
        }
        return UTM33(easting: 500000 + 0.9996 * radius * eta, northing: 0.9996 * radius * xi)
    }

    public static func latLon(_ p: UTM33) -> (lat: Double, lon: Double) {
        guard p.easting.isFinite, p.northing.isFinite,
              (0...10000000).contains(p.northing), (-1000000...2000000).contains(p.easting) else {
            return (.nan, .nan)
        }
        var latitude = p.northing / (0.9996 * radius) * 180 / .pi
        var longitude = 15 + (p.easting - 500000) / (0.9996 * radius * max(0.01, cos(latitude * .pi / 180))) * 180 / .pi
        for _ in 0..<12 {
            let estimate = utm33(lat: latitude, lon: longitude)
            let northStep = utm33(lat: latitude + 0.00001, lon: longitude)
            let eastStep = utm33(lat: latitude, lon: longitude + 0.00001)
            let northE = (northStep.easting - estimate.easting) / 0.00001
            let northN = (northStep.northing - estimate.northing) / 0.00001
            let eastE = (eastStep.easting - estimate.easting) / 0.00001
            let eastN = (eastStep.northing - estimate.northing) / 0.00001
            let errorE = p.easting - estimate.easting
            let errorN = p.northing - estimate.northing
            let determinant = northE * eastN - eastE * northN
            guard determinant.isFinite, abs(determinant) > 1e-12 else { return (.nan, .nan) }
            latitude += (errorE * eastN - eastE * errorN) / determinant
            longitude += (northE * errorN - errorE * northN) / determinant
            if hypot(errorE, errorN) < 1e-8 { break }
        }
        return (latitude, longitude)
    }

    public static func gridConvergenceDeg(lat: Double, lon: Double) -> Double {
        let lower = utm33(lat: lat - 0.00001, lon: lon)
        let upper = utm33(lat: lat + 0.00001, lon: lon)
        return -atan2(upper.easting - lower.easting, upper.northing - lower.northing) * 180 / .pi
    }
}

public struct SiteFrame: Codable, Sendable {
    public let origin: UTM33
    public init(origin: UTM33) { self.origin = origin }
    public func local(_ p: UTM33) -> EN {
        EN(e: p.easting - origin.easting, n: p.northing - origin.northing)
    }
    public func utm(_ p: EN) -> UTM33 {
        UTM33(easting: p.e + origin.easting, northing: p.n + origin.northing)
    }
    public func local(lat: Double, lon: Double) -> EN { local(Projection.utm33(lat: lat, lon: lon)) }
}

public struct ARPlanar: Equatable, Codable, Sendable {
    public var x: Double
    public var y: Double
    public init(arX: Double, arZ: Double) { x = arX; y = -arZ }
    public init(x: Double, y: Double) { self.x = x; self.y = y }
}

public struct Alignment: Codable, Sendable {
    public var theta: Double
    public var t: EN
    public init(theta: Double, t: EN) { self.theta = wrapped(theta); self.t = t }
    public func toMap(_ q: ARPlanar) -> EN {
        let offset = rotated(EN(e: q.x, n: q.y), theta)
        return EN(e: offset.e + t.e, n: offset.n + t.n)
    }
    public func toAR(_ p: EN) -> ARPlanar {
        let point = rotated(EN(e: p.e - t.e, n: p.n - t.n), -theta)
        return ARPlanar(x: point.e, y: point.n)
    }
}

public enum CoreError: Error, Equatable {
    case insufficientPoints, degenerateGeometry, invalidValue, invalidGeoJSON, invalidSitePackage
}

public enum RigidFit {
    public static func solve(pairs: [(ar: ARPlanar, map: EN, sigma: Double)]) throws -> (alignment: Alignment, rmsResidual: Double, residuals: [Double], sigmaThetaRad: Double, sigmaPosM: Double) {
        guard pairs.count >= 2 else { throw CoreError.insufficientPoints }
        guard pairs.allSatisfy({ [$0.ar.x, $0.ar.y, $0.map.e, $0.map.n, $0.sigma].allSatisfy(\.isFinite) && $0.sigma > 0 }) else {
            throw CoreError.invalidValue
        }
        let weights = pairs.map { 1 / ($0.sigma * $0.sigma) }
        let weightSum = weights.reduce(0, +)
        var arCenter = EN(e: 0, n: 0)
        var mapCenter = EN(e: 0, n: 0)
        for (pair, weight) in zip(pairs, weights) {
            arCenter.e += weight * pair.ar.x / weightSum; arCenter.n += weight * pair.ar.y / weightSum
            mapCenter.e += weight * pair.map.e / weightSum; mapCenter.n += weight * pair.map.n / weightSum
        }
        var dot = 0.0
        var cross = 0.0
        var spread = 0.0
        var mapSpread = 0.0
        for (pair, weight) in zip(pairs, weights) {
            let ar = EN(e: pair.ar.x - arCenter.e, n: pair.ar.y - arCenter.n)
            let map = EN(e: pair.map.e - mapCenter.e, n: pair.map.n - mapCenter.n)
            dot += weight * (ar.e * map.e + ar.n * map.n)
            cross += weight * (ar.e * map.n - ar.n * map.e)
            spread += weight * (ar.e * ar.e + ar.n * ar.n)
            mapSpread += weight * (map.e * map.e + map.n * map.n)
        }
        guard weightSum.isFinite, spread.isFinite, mapSpread.isFinite,
              spread / weightSum > 1e-12, mapSpread / weightSum > 1e-12,
              hypot(dot, cross) > 1e-12 * sqrt(spread * mapSpread) else { throw CoreError.degenerateGeometry }
        let theta = atan2(cross, dot)
        let center = rotated(arCenter, theta)
        let alignment = Alignment(theta: theta, t: EN(e: mapCenter.e - center.e, n: mapCenter.n - center.n))
        let residuals = pairs.map { pair in
            let estimate = alignment.toMap(pair.ar)
            return hypot(estimate.e - pair.map.e, estimate.n - pair.map.n)
        }
        let weightedSquared = zip(residuals, weights).reduce(0) { $0 + $1.0 * $1.0 * $1.1 }
        let inflation = max(1, weightedSquared / Double(max(1, 2 * pairs.count - 3)))
        return (alignment, sqrt(weightedSquared / weightSum), residuals,
                sqrt(inflation / spread), sqrt(inflation / weightSum))
    }
}

public enum SafetyMargin {
    public static func radius(distance d: Double, sigmaPos: Double, sigmaTheta: Double, k: Double = 2) -> Double {
        guard [d, sigmaPos, sigmaTheta, k].allSatisfy(\.isFinite), d >= 0, sigmaPos >= 0, sigmaTheta >= 0, k >= 0 else { return .infinity }
        return k * (sigmaPos + d * sigmaTheta)
    }
}

public enum YawSighting {
    public static func theta(userMap: EN, targetMap: EN, rayAR: ARPlanar) -> Double {
        guard [userMap.e, userMap.n, targetMap.e, targetMap.n, rayAR.x, rayAR.y].allSatisfy(\.isFinite),
              hypot(rayAR.x, rayAR.y) > 0, hypot(targetMap.e - userMap.e, targetMap.n - userMap.n) > 0 else { return .nan }
        return wrapped(atan2(targetMap.n - userMap.n, targetMap.e - userMap.e) - atan2(rayAR.y, rayAR.x))
    }
    public static func sigma(distance: Double, userPosSigma: Double, aimSigmaRad: Double) -> Double {
        guard [distance, userPosSigma, aimSigmaRad].allSatisfy(\.isFinite), distance > 0, userPosSigma >= 0, aimSigmaRad >= 0 else { return .infinity }
        return hypot(userPosSigma / distance, aimSigmaRad)
    }
}

public struct RenderSmoother: Sendable {
    /// Why the last `step` jumped straight to the target instead of easing towards it.
    public enum Snap: String, Sendable {
        /// First step after creation or `reset()`: there is no previous overlay to ease from.
        case initial
        /// The target moved the user's map position by more than `snapDistance`, far beyond any AR or GPS
        /// correction (for example a new site origin); easing would crawl for minutes or hours.
        case jump
    }

    /// How fast the shown alignment follows the filter.
    public struct Response: Equatable, Sendable {
        public let timeConstant: Double
        public let maximumAngularSpeedDegrees: Double
        /// Largest position change per second at the user, in metres.
        public let maximumSpeed: Double

        public init(timeConstant: Double, maximumAngularSpeedDegrees: Double, maximumSpeed: Double) {
            self.timeConstant = timeConstant
            self.maximumAngularSpeedDegrees = maximumAngularSpeedDegrees
            self.maximumSpeed = maximumSpeed
        }

        /// Deliberate control point refits settle within about a second.
        public static let calibrated = Response(timeConstant: 0.35, maximumAngularSpeedDegrees: 30, maximumSpeed: 2.5)
        /// Without a control fit every GPS or compass correction would move the overlay in visible steps (in the
        /// field every 12 to 15 s, by up to 4 m). They glide over several seconds instead; the overlay is only
        /// approximate anyway and is drawn dimmed.
        public static let approximate = Response(timeConstant: 4, maximumAngularSpeedDegrees: 3, maximumSpeed: 0.5)
    }

    private var timeConstant: Double
    private var maximumAngularSpeed: Double
    private var maximumSpeed: Double
    /// Position change in metres above which the overlay snaps instead of easing in.
    public let snapDistance: Double
    private var previous: Alignment?
    /// Set by the most recent `step`; nil when that step eased or rejected a non-finite target.
    public private(set) var lastSnap: Snap?
    /// Distance in metres the most recent snap skipped (0 for an initial snap).
    public private(set) var lastSnapDistance: Double = 0

    public init(timeConstant: Double = 1.5, maximumAngularSpeedDegrees: Double = 1, snapDistance: Double = 500) {
        self.timeConstant = timeConstant.isFinite && timeConstant > 0 ? timeConstant : 1.5
        maximumAngularSpeed = (maximumAngularSpeedDegrees.isFinite && maximumAngularSpeedDegrees > 0
            ? maximumAngularSpeedDegrees : 1) * .pi / 180
        maximumSpeed = Response.calibrated.maximumSpeed
        self.snapDistance = snapDistance.isFinite && snapDistance > 0 ? snapDistance : 500
    }

    public init(response: Response, snapDistance: Double = 500) {
        self.init(timeConstant: response.timeConstant, maximumAngularSpeedDegrees: response.maximumAngularSpeedDegrees,
                  snapDistance: snapDistance)
        setResponse(response)
    }

    /// Changes how fast the shown alignment follows the filter without forgetting it, so switching never snaps.
    /// Invalid values are ignored.
    public mutating func setResponse(_ response: Response) {
        if response.timeConstant.isFinite, response.timeConstant > 0 { timeConstant = response.timeConstant }
        let angular: Double = response.maximumAngularSpeedDegrees
        if angular.isFinite, angular > 0 { maximumAngularSpeed = angular * .pi / 180 }
        if response.maximumSpeed.isFinite, response.maximumSpeed > 0 { maximumSpeed = response.maximumSpeed }
    }

    /// Forgets the shown alignment so the next `step` snaps, for example while the filter is not initialized.
    public mutating func reset() {
        previous = nil
        lastSnap = nil
        lastSnapDistance = 0
    }

    /// Shared live/replay gate: placeholder alignments must never seed the displayed transform.
    public mutating func stepIfInitialized(target: Alignment, userAR: ARPlanar, dt: Double,
                                          isInitialized: Bool) -> (shown: Alignment, needsCrossfade: Bool)? {
        guard isInitialized else {
            reset()
            return nil
        }
        return step(target: target, userAR: userAR, dt: dt)
    }

    public mutating func step(target: Alignment, userAR: ARPlanar, dt: Double) -> (shown: Alignment, needsCrossfade: Bool) {
        lastSnap = nil
        lastSnapDistance = 0
        guard [target.theta, target.t.e, target.t.n, userAR.x, userAR.y].allSatisfy(\.isFinite) else {
            return (previous ?? Alignment(theta: 0, t: EN(e: 0, n: 0)), false)
        }
        guard let previous else {
            self.previous = target
            lastSnap = .initial
            return (target, false)
        }
        let oldPosition = previous.toMap(userAR)
        let newPosition = target.toMap(userAR)
        let distance = hypot(newPosition.e - oldPosition.e, newPosition.n - oldPosition.n)
        if distance > snapDistance {
            self.previous = target
            lastSnap = .jump
            lastSnapDistance = distance
            return (target, false)
        }
        let elapsed = dt.isFinite && dt > 0 ? min(dt, 0.1) : 0
        let fraction = -expm1(-elapsed / timeConstant)
        let angleDifference = wrapped(target.theta - previous.theta)
        let angleLimit = elapsed * maximumAngularSpeed
        let angleStep = min(angleLimit, max(-angleLimit, fraction * angleDifference))
        let theta = wrapped(previous.theta + angleStep)
        let positionFraction = distance > 0 ? min(fraction, maximumSpeed * elapsed / distance) : 0
        let position = EN(e: oldPosition.e + positionFraction * (newPosition.e - oldPosition.e),
                          n: oldPosition.n + positionFraction * (newPosition.n - oldPosition.n))
        let offset = rotated(EN(e: userAR.x, n: userAR.y), theta)
        let shown = Alignment(theta: theta, t: EN(e: position.e - offset.e, n: position.n - offset.n))
        self.previous = shown
        return (shown, distance > 8)
    }
}
