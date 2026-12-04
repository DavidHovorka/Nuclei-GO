import Foundation

public struct Point2: Codable, Equatable, Sendable {
    public var x: Double
    public var y: Double
    public init(x: Double, y: Double) { self.x = x; self.y = y }
    public func distance(to other: Self) -> Double { hypot(x - other.x, y - other.y) }
}

public struct ControlPoint: Codable, Identifiable, Sendable {
    public enum Role: String, Codable, Sendable { case calibration, check }
    public let id: String
    public let role: Role
    public let position: Point2
}

public struct TestSite: Codable, Sendable {
    public let schemaVersion: Int
    public let points: [ControlPoint]

    public static func decode(_ data: Data) throws -> Self {
        guard data.count <= 100_000,
              let site = try? JSONDecoder().decode(Self.self, from: data),
              site.schemaVersion == 1,
              (4...50).contains(site.points.count),
              Set(site.points.map(\.id)).count == site.points.count,
              site.points.allSatisfy({
                  !$0.id.isEmpty && $0.id.count <= 40 &&
                  $0.position.x.isFinite && $0.position.y.isFinite &&
                  abs($0.position.x) <= 1_000 && abs($0.position.y) <= 1_000
              }),
              site.points.filter({ $0.role == .calibration }).count >= 3,
              site.points.contains(where: { $0.role == .check }) else {
            throw CalibrationError.invalidSite
        }
        return site
    }
}

public enum CalibrationError: Error { case invalidSite, insufficientGeometry }

public struct Correspondence: Sendable {
    public let expected: Point2
    public let observed: Point2
    public init(expected: Point2, observed: Point2) {
        self.expected = expected; self.observed = observed
    }
}

public struct RigidFit: Codable, Sendable {
    public let angle: Double
    public let translation: Point2
    public let rms: Double
    public let maximumResidual: Double
    public let scaleDiagnostic: Double
    public let baseline: Double

    public func apply(_ point: Point2) -> Point2 {
        Point2(x: cos(angle) * point.x - sin(angle) * point.y + translation.x,
               y: sin(angle) * point.x + cos(angle) * point.y + translation.y)
    }

    public static func solve(_ pairs: [Correspondence]) throws -> Self {
        guard pairs.count >= 3,
              pairs.allSatisfy({ [$0.expected.x, $0.expected.y, $0.observed.x, $0.observed.y].allSatisfy(\.isFinite) }) else {
            throw CalibrationError.insufficientGeometry
        }
        let n = Double(pairs.count)
        let a = Point2(x: pairs.reduce(0) { $0 + $1.expected.x } / n,
                       y: pairs.reduce(0) { $0 + $1.expected.y } / n)
        let b = Point2(x: pairs.reduce(0) { $0 + $1.observed.x } / n,
                       y: pairs.reduce(0) { $0 + $1.observed.y } / n)
        var dot = 0.0, cross = 0.0, energy = 0.0, observedEnergy = 0.0, baseline = 0.0
        for pair in pairs {
            let x = pair.expected.x - a.x, y = pair.expected.y - a.y
            let u = pair.observed.x - b.x, v = pair.observed.y - b.y
            dot += x * u + y * v
            cross += x * v - y * u
            energy += x * x + y * y
            observedEnergy += u * u + v * v
            for other in pairs { baseline = max(baseline, pair.expected.distance(to: other.expected)) }
        }
        guard baseline >= 2, energy > 0, observedEnergy > 0,
              hypot(dot, cross) / sqrt(energy * observedEnergy) > 0.5 else {
            throw CalibrationError.insufficientGeometry
        }
        let angle = atan2(cross, dot)
        let translation = Point2(x: b.x - cos(angle) * a.x + sin(angle) * a.y,
                                 y: b.y - sin(angle) * a.x - cos(angle) * a.y)
        let provisional = Self(angle: angle, translation: translation, rms: 0,
                               maximumResidual: 0, scaleDiagnostic: 1, baseline: baseline)
        let residuals = pairs.map { provisional.apply($0.expected).distance(to: $0.observed) }
        return Self(angle: angle, translation: translation,
                    rms: sqrt(residuals.reduce(0) { $0 + $1 * $1 } / n),
                    maximumResidual: residuals.max() ?? 0,
                    scaleDiagnostic: hypot(dot, cross) / energy, baseline: baseline)
    }
}
