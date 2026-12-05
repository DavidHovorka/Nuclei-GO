# Veřejné API HotspotCore

Deklarace bez těl metod; automaticky syntetizované metody `Codable` a `Equatable` plynou z uvedených konformit. Všechny podpisy integračního kontraktu jsou zachované. Konstruktory, parametry `FilterConfig`, `ARPlanar(x:y:)`, `CoreError` a `Relocation.apply(_:)` jsou navíc. Význam jednotek, směrů a časů je v [README](README.md).

```swift
import Foundation

public struct EN: Equatable, Codable, Sendable {
    public var e: Double
    public var n: Double
    public init(e: Double, n: Double)
}
public struct UTM33: Equatable, Codable, Sendable {
    public var easting: Double
    public var northing: Double
    public init(easting: Double, northing: Double)
}
public enum Projection {
    public static func utm33(lat: Double, lon: Double) -> UTM33
    public static func latLon(_ p: UTM33) -> (lat: Double, lon: Double)
    public static func gridConvergenceDeg(lat: Double, lon: Double) -> Double
}
public struct SiteFrame: Codable, Sendable {
    public let origin: UTM33
    public init(origin: UTM33)
    public func local(_ p: UTM33) -> EN
    public func utm(_ p: EN) -> UTM33
    public func local(lat: Double, lon: Double) -> EN
}
public struct ARPlanar: Equatable, Codable, Sendable {
    public var x: Double
    public var y: Double
    public init(arX: Double, arZ: Double)
    public init(x: Double, y: Double)
}
public struct Alignment: Codable, Sendable {
    public var theta: Double
    public var t: EN
    public init(theta: Double, t: EN)
    public func toMap(_ q: ARPlanar) -> EN
    public func toAR(_ p: EN) -> ARPlanar
}
public enum CoreError: Error, Equatable {
    case insufficientPoints, degenerateGeometry, invalidValue, invalidGeoJSON, invalidSitePackage
}
public enum RigidFit {
    public static func solve(pairs: [(ar: ARPlanar, map: EN, sigma: Double)]) throws -> (alignment: Alignment, rmsResidual: Double, residuals: [Double], sigmaThetaRad: Double, sigmaPosM: Double)
}
public struct FilterConfig: Codable, Sendable {
    public var sigB: Double
    public var tauB: Double
    public var vioDrift: Double
    public var gpsGate: Double
    public var compassGate: Double
    public var rejectionLimit: Int
    public var gridConvergenceDeg: Double
    public static let `default`: FilterConfig
    public init(sigB: Double = 4, tauB: Double = 300, vioDrift: Double = 0.015,
                gpsGate: Double = 13.8, compassGate: Double = 10.8,
                rejectionLimit: Int = 8, gridConvergenceDeg: Double = 0)
}
public struct GeoAlignFilter: Sendable {
    public static let maximumCompassAccuracyDegrees = 25.0
    public static let maximumUnobservedSpeed = 2.0
    public init(config: FilterConfig = .default)
    public mutating func predict(userAR: ARPlanar, timestamp: TimeInterval)
    public mutating func predict(userAR: ARPlanar, timestamp: TimeInterval, pathLength: Double?)
    public var predictedDistance: Double { get }
    @discardableResult
    public mutating func updateGPS(_ p: EN, horizontalAccuracy: Double, timestamp: TimeInterval) -> Bool
    @discardableResult
    public mutating func updateCompass(trueHeadingDeg: Double, accuracyDeg: Double, deviceYawAR: Double) -> Bool
    public mutating func updateControlPoint(pointAR: ARPlanar, userAR: ARPlanar, map: EN, sigma: Double,
                                            walkedSinceCapture: Double = 0,
                                            vioDriftPerMetre: Double = ControlSampleAging.driftPerMetre)
    public mutating func updateYaw(theta: Double, sigma: Double)
    public mutating func onSessionReset(userAR: ARPlanar, timestamp: TimeInterval)
    public var alignment: Alignment { get }
    public var sigmaPos: Double { get }
    public var sigmaTheta: Double { get }
    public var isInitialized: Bool { get }
    public func positionSigma(atMap point: EN) -> Double
}
public enum ControlSampleAging {
    public static let driftPerMetre = 0.02
    public static let driftPerMetre: Double
    public static let degradedDriftPerMetre: Double
    public static func sigma(_ sigma: Double, walkedSinceCapture walked: Double,
                             driftPerMetre rate: Double = ControlSampleAging.driftPerMetre) -> Double
}
public enum SafetyMargin {
    public static func radius(distance d: Double, sigmaPos: Double, sigmaTheta: Double, k: Double = 2) -> Double
}
public struct RenderSmoother: Sendable {
    public struct Response: Equatable, Sendable {
        public static let calibrated: Response
        public static let approximate: Response
        public init(timeConstant: Double, maximumAngularSpeedDegrees: Double, maximumSpeed: Double)
    }
    public init(timeConstant: Double = 1.5)
    public init(response: Response, snapDistance: Double = 500)
    public mutating func setResponse(_ response: Response)
    public mutating func step(target: Alignment, userAR: ARPlanar, dt: Double) -> (shown: Alignment, needsCrossfade: Bool)
}
public enum YawSighting {
    public static func theta(userMap: EN, targetMap: EN, rayAR: ARPlanar) -> Double
    public static func sigma(distance: Double, userPosSigma: Double, aimSigmaRad: Double) -> Double
}
public struct DoseLayer: Sendable {
    public let id: String
    public let levelMicroSvPerHour: Double?
    public let polygons: [[[EN]]]
    public let properties: [String: String]
    public init(id: String, levelMicroSvPerHour: Double?, polygons: [[[EN]]], properties: [String: String])
}
public enum GeoJSONLoader {
    public static let maximumVertices = 4000
    public static func loadIsolines(_ data: Data, frame: SiteFrame) throws -> [DoseLayer]
}
public struct ControlPoint: Codable, Sendable {
    public let id: String
    public let utm: UTM33
    public let sigma: Double
    public let kind: Kind
    public let note: String?
    public enum Kind: String, Codable, Sendable { case ground, distantTarget }
    public init(id: String, utm: UTM33, sigma: Double, kind: Kind, note: String? = nil)
}
public struct SitePackage: Codable, Sendable {
    public let schemaVersion: Int
    public let origin: UTM33
    public let controlPoints: [ControlPoint]
    public let relocation: Relocation?
    public let synthetic: Bool?
    public struct Relocation: Codable, Sendable {
        public let dE: Double
        public let dN: Double
        public let rotationDeg: Double
        public let pivot: UTM33
        public init(dE: Double, dN: Double, rotationDeg: Double, pivot: UTM33)
        public func apply(_ point: UTM33) -> UTM33
    }
    public init(schemaVersion: Int = 1, origin: UTM33, controlPoints: [ControlPoint] = [], relocation: Relocation? = nil, synthetic: Bool? = nil)
    public static func load(_ data: Data) throws -> SitePackage
    public func placed(anchor: String, toward: String, at position: UTM33, bearingDeg: Double) throws -> SitePackage
}
public enum SensorEvent: Codable, Sendable {
    case arPose(t: Double, x: Double, y: Double, z: Double, yaw: Double?, tracking: String)
    case gps(t: Double, lat: Double, lon: Double, hAcc: Double)
    case heading(t: Double, trueDeg: Double, accDeg: Double)
    case controlTap(t: Double, pointId: String, x: Double, y: Double, z: Double, range: Double? = nil)
}
public struct SensorLog {
    public static func encodeLine(_ e: SensorEvent) throws -> Data
    public static func decode(_ data: Data) throws -> [SensorEvent]
}
```

## Volitelná data kontrolních bodů

`AnalysisManifest.load(_:site:adjacentSite:read:)` přijímá volitelná data sourozeneckého `site.json`. Manifest může odkazovat na lokalitu klíčem `site` a na metadata a PNG pomocí `control_points.geojson` a `control_points.images` (mapa identifikátoru na relativní cestu). Dosavadní volání bez těchto parametrů funguje stejně. `AnalysisPackage.controlPointDetails` vrací slovník `ControlPointDetail` s `note`, `source`, `descriptionURL` a `png`; číselná data bodů zůstávají v lokalitě. `AnalysisResultsFolder.load(_:site:)` načte balíček ze složky nebo manifestu, automaticky vyhledá sousední lokalitu a ověří, že skutečné cesty zůstávají uvnitř složky. Volající drží oprávnění k celé složce po dobu synchronního volání. [Kontrakt souborů](../HotspotAR/README.md#karty-kontrolních-bodů-a-volitelné-soubory).
