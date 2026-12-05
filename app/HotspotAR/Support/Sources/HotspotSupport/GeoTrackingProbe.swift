import Foundation

/// Pure state evaluation, Czech UI wording, and coordinate-free diagnostic fields for probing
/// ARKit geotracking (`ARGeoTrackingConfiguration`) availability without modifying the live AR session.
public enum GeoTrackingProbe {
    /// Maximum age in seconds of the last GPS fix accepted for probing the current location.
    public static let maximumLocationAge = 30.0
    public static let diagnosticEvent = "geotracking_probe"
    public static let checkingMessage = "Ověřuji dostupnost geotrackingu…"

    public struct LocationSnapshot: Equatable, Sendable {
        public let latitude: Double
        public let longitude: Double
        public let horizontalAccuracy: Double
        public let age: Double

        public init(latitude: Double, longitude: Double, horizontalAccuracy: Double, age: Double) {
            self.latitude = latitude
            self.longitude = longitude
            self.horizontalAccuracy = horizontalAccuracy
            self.age = age
        }

        public var isUsable: Bool {
            let validLatitude: Bool = latitude.isFinite && (-90.0...90.0).contains(latitude)
            let validLongitude: Bool = longitude.isFinite && (-180.0...180.0).contains(longitude)
            let validAccuracy: Bool = horizontalAccuracy.isFinite && horizontalAccuracy > 0
            let validAge: Bool = age.isFinite && age >= 0 && age <= GeoTrackingProbe.maximumLocationAge
            return validLatitude && validLongitude && validAccuracy && validAge
        }
    }

    public enum Outcome: Equatable, Sendable {
        case available
        case unavailable
        case unsupportedDevice
        case locationUnavailable
        case failed(errorDomain: String, errorCode: Int)
    }

    public struct Result: Equatable, Sendable {
        public let deviceSupported: Bool
        public let outcome: Outcome
        public let horizontalAccuracy: Double?
        public let locationAge: Double?
        public let durationSeconds: Double?

        public init(deviceSupported: Bool, outcome: Outcome,
                    horizontalAccuracy: Double? = nil, locationAge: Double? = nil,
                    durationSeconds: Double? = nil) {
            self.deviceSupported = deviceSupported
            self.outcome = outcome
            self.horizontalAccuracy = Self.validAccuracy(horizontalAccuracy)
            self.locationAge = Self.validNonNegative(locationAge)
            self.durationSeconds = Self.validNonNegative(durationSeconds)
        }

        /// One short Czech sentence for the settings section. Contains no coordinates.
        public var message: String {
            switch outcome {
            case .available:
                return "Geotracking je v této poloze dostupný."
            case .unavailable:
                return "Geotracking není v této poloze dostupný."
            case .unsupportedDevice:
                return "Toto zařízení nepodporuje ARKit geotracking."
            case .locationUnavailable:
                return "Aktuální poloha GPS zatím není dostupná."
            case let .failed(errorDomain, _):
                if errorDomain == NSURLErrorDomain {
                    return "Dostupnost geotrackingu se nepodařilo ověřit kvůli chybě sítě."
                }
                return "Dostupnost geotrackingu se nepodařilo ověřit."
            }
        }

        /// Structured fields for `DiagnosticsLog`. Never includes coordinates or free-form error text.
        public var diagnosticFields: [String: String] {
            let outcomeLabel: String
            let availableLabel: String
            let errorDomainLabel: String
            let errorCodeLabel: String
            switch outcome {
            case .available:
                outcomeLabel = "available"
                availableLabel = "true"
                errorDomainLabel = "none"
                errorCodeLabel = "none"
            case .unavailable:
                outcomeLabel = "unavailable"
                availableLabel = "false"
                errorDomainLabel = "none"
                errorCodeLabel = "none"
            case .unsupportedDevice:
                outcomeLabel = "unsupported_device"
                availableLabel = "false"
                errorDomainLabel = "none"
                errorCodeLabel = "none"
            case .locationUnavailable:
                outcomeLabel = "location_unavailable"
                availableLabel = "unknown"
                errorDomainLabel = "none"
                errorCodeLabel = "none"
            case let .failed(domain, code):
                outcomeLabel = "failed"
                availableLabel = "unknown"
                errorDomainLabel = GeoTrackingProbe.sanitizedErrorDomain(domain)
                errorCodeLabel = String(code)
            }
            let accuracyText: String = horizontalAccuracy.map { Self.formatTenths($0) } ?? "unknown"
            let ageText: String = locationAge.map { Self.formatTenths($0) } ?? "unknown"
            let durationText: String = durationSeconds.flatMap { Self.formatMilliseconds($0) } ?? "unknown"
            return [
                "supported": deviceSupported ? "true" : "false",
                "outcome": outcomeLabel,
                "available": availableLabel,
                "location_accuracy_m": accuracyText,
                "location_age_s": ageText,
                "duration_ms": durationText,
                "error_domain": errorDomainLabel,
                "error_code": errorCodeLabel
            ]
        }

        private static func validAccuracy(_ value: Double?) -> Double? {
            guard let value, value.isFinite, value > 0 else { return nil }
            return value
        }

        private static func validNonNegative(_ value: Double?) -> Double? {
            guard let value, value.isFinite, value >= 0 else { return nil }
            return value
        }

        private static func formatTenths(_ value: Double) -> String {
            String(format: "%.1f", locale: Locale(identifier: "en_US_POSIX"), value)
        }

        private static func formatMilliseconds(_ seconds: Double) -> String? {
            let milliseconds: Double = (seconds * 1000).rounded()
            guard milliseconds.isFinite, milliseconds >= 0, milliseconds <= Double(Int.max / 2) else {
                return nil
            }
            return String(Int(milliseconds))
        }
    }

    /// Evaluates local preconditions before making a network availability call.
    /// Returns a final result when the probe cannot proceed, or `nil` when `checkAvailability(at:)` should be called.
    public static func preflight(deviceSupported: Bool, location: LocationSnapshot?) -> Result? {
        guard deviceSupported else {
            return Result(deviceSupported: false, outcome: .unsupportedDevice)
        }
        guard let location, location.isUsable else {
            return Result(
                deviceSupported: true,
                outcome: .locationUnavailable,
                horizontalAccuracy: location?.horizontalAccuracy,
                locationAge: location?.age
            )
        }
        return nil
    }

    /// Converts the result of `ARGeoTrackingConfiguration.checkAvailability(at:)` into a structured probe result.
    public static func evaluate(available: Bool, errorDomain: String?, errorCode: Int?,
                                location: LocationSnapshot, durationSeconds: Double?) -> Result {
        let outcome: Outcome
        if errorDomain != nil || errorCode != nil {
            let domain: String = sanitizedErrorDomain(errorDomain)
            outcome = .failed(errorDomain: domain, errorCode: errorCode ?? 0)
        } else {
            outcome = available ? .available : .unavailable
        }
        return Result(
            deviceSupported: true,
            outcome: outcome,
            horizontalAccuracy: location.horizontalAccuracy,
            locationAge: location.age,
            durationSeconds: durationSeconds
        )
    }

    private static func sanitizedErrorDomain(_ domain: String?) -> String {
        guard let trimmed = domain?.trimmingCharacters(in: .whitespacesAndNewlines), !trimmed.isEmpty else {
            return "unknown"
        }
        return String(trimmed.prefix(80))
    }
}
