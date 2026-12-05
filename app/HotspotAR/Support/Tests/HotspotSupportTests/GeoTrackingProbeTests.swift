import Foundation
import Testing
@testable import HotspotSupport

@Test func geoTrackingPreflightRejectsUnsupportedDeviceEvenWithoutLocation() {
    let result: GeoTrackingProbe.Result? = GeoTrackingProbe.preflight(deviceSupported: false, location: nil)
    #expect(result?.deviceSupported == false)
    #expect(result?.outcome == .unsupportedDevice)
    #expect(result?.message == "Toto zařízení nepodporuje ARKit geotracking.")
    #expect(result?.diagnosticFields == [
        "supported": "false",
        "outcome": "unsupported_device",
        "available": "false",
        "location_accuracy_m": "unknown",
        "location_age_s": "unknown",
        "duration_ms": "unknown",
        "error_domain": "none",
        "error_code": "none"
    ])
}

@Test func geoTrackingPreflightRejectsMissingStaleAndInvalidLocations() throws {
    let missing: GeoTrackingProbe.Result = try #require(
        GeoTrackingProbe.preflight(deviceSupported: true, location: nil)
    )
    #expect(missing.outcome == .locationUnavailable)
    #expect(missing.message == "Aktuální poloha GPS zatím není dostupná.")
    #expect(missing.diagnosticFields["location_accuracy_m"] == "unknown")
    #expect(missing.diagnosticFields["location_age_s"] == "unknown")

    let stale = GeoTrackingProbe.LocationSnapshot(
        latitude: 45.1234, longitude: 12.6543, horizontalAccuracy: 6.4, age: 30.1
    )
    let staleResult: GeoTrackingProbe.Result = try #require(
        GeoTrackingProbe.preflight(deviceSupported: true, location: stale)
    )
    #expect(staleResult.outcome == .locationUnavailable)
    #expect(staleResult.diagnosticFields["location_accuracy_m"] == "6.4")
    #expect(staleResult.diagnosticFields["location_age_s"] == "30.1")

    let invalidSnapshots: [GeoTrackingProbe.LocationSnapshot] = [
        .init(latitude: .nan, longitude: 12.65, horizontalAccuracy: 5, age: 1),
        .init(latitude: 91, longitude: 12.65, horizontalAccuracy: 5, age: 1),
        .init(latitude: 45.1, longitude: 181, horizontalAccuracy: 5, age: 1),
        .init(latitude: 45.1, longitude: 12.65, horizontalAccuracy: 0, age: 1),
        .init(latitude: 45.1, longitude: 12.65, horizontalAccuracy: -3, age: 1),
        .init(latitude: 45.1, longitude: 12.65, horizontalAccuracy: 5, age: -0.5)
    ]
    for snapshot in invalidSnapshots {
        let rejected: GeoTrackingProbe.Result = try #require(
            GeoTrackingProbe.preflight(deviceSupported: true, location: snapshot)
        )
        #expect(rejected.outcome == .locationUnavailable)
    }

    let valid = GeoTrackingProbe.LocationSnapshot(
        latitude: 45.1234, longitude: 12.6543, horizontalAccuracy: 8.0, age: 30.0
    )
    #expect(GeoTrackingProbe.preflight(deviceSupported: true, location: valid) == nil)
}

@Test func geoTrackingEvaluateMapsAvailableUnavailableAndErrors() {
    let fix = GeoTrackingProbe.LocationSnapshot(
        latitude: 45.123456, longitude: 12.654321, horizontalAccuracy: 7.24, age: 1.36
    )

    let available = GeoTrackingProbe.evaluate(
        available: true, errorDomain: nil, errorCode: nil, location: fix, durationSeconds: 0.428
    )
    #expect(available.outcome == .available)
    #expect(available.message == "Geotracking je v této poloze dostupný.")
    #expect(available.diagnosticFields == [
        "supported": "true",
        "outcome": "available",
        "available": "true",
        "location_accuracy_m": "7.2",
        "location_age_s": "1.4",
        "duration_ms": "428",
        "error_domain": "none",
        "error_code": "none"
    ])

    let unavailable = GeoTrackingProbe.evaluate(
        available: false, errorDomain: nil, errorCode: nil, location: fix, durationSeconds: 0.19
    )
    #expect(unavailable.outcome == .unavailable)
    #expect(unavailable.message == "Geotracking není v této poloze dostupný.")
    #expect(unavailable.diagnosticFields["available"] == "false")
    #expect(unavailable.diagnosticFields["outcome"] == "unavailable")
    #expect(unavailable.diagnosticFields["duration_ms"] == "190")

    let networkError = GeoTrackingProbe.evaluate(
        available: false, errorDomain: NSURLErrorDomain, errorCode: -1009, location: fix, durationSeconds: 1.2
    )
    #expect(networkError.outcome == .failed(errorDomain: NSURLErrorDomain, errorCode: -1009))
    #expect(networkError.message == "Dostupnost geotrackingu se nepodařilo ověřit kvůli chybě sítě.")
    #expect(networkError.diagnosticFields["available"] == "unknown")
    #expect(networkError.diagnosticFields["error_domain"] == NSURLErrorDomain)
    #expect(networkError.diagnosticFields["error_code"] == "-1009")

    // An error overrides `available` even if the callback supplied `true`.
    let arkitError = GeoTrackingProbe.evaluate(
        available: true, errorDomain: "com.apple.arkit.error", errorCode: 102, location: fix, durationSeconds: .nan
    )
    #expect(arkitError.outcome == .failed(errorDomain: "com.apple.arkit.error", errorCode: 102))
    #expect(arkitError.message == "Dostupnost geotrackingu se nepodařilo ověřit.")
    #expect(arkitError.diagnosticFields["available"] == "unknown")
    #expect(arkitError.diagnosticFields["duration_ms"] == "unknown")
}

@Test func geoTrackingDiagnosticsLogWritesValidJSONLWithoutCoordinates() throws {
    let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: directory) }
    let log = DiagnosticsLog(directory: directory)
    log.startRun(event: "app_launch")

    let fix = GeoTrackingProbe.LocationSnapshot(
        latitude: 45.123456, longitude: 12.654321, horizontalAccuracy: 5.5, age: 0.8
    )
    let result = GeoTrackingProbe.evaluate(
        available: false, errorDomain: nil, errorCode: nil, location: fix, durationSeconds: 0.312
    )
    log.record(GeoTrackingProbe.diagnosticEvent, result.diagnosticFields)
    log.flush()

    let files = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
    let file = try #require(files.first)
    let raw = try String(contentsOf: file, encoding: .utf8)
    #expect(!raw.contains("45.12"))
    #expect(!raw.contains("12.65"))
    #expect(!raw.contains("latitude"))
    #expect(!raw.contains("longitude"))

    let lines = raw.split(separator: "\n")
    #expect(lines.count == 2)
    let secondLine = Data(lines[1].utf8)
    let parsed = try JSONSerialization.jsonObject(with: secondLine)
    let row = try #require(parsed as? [String: Any])
    #expect(row["event"] as? String == "geotracking_probe")
    let fields = try #require(row["fields"] as? [String: String])
    #expect(fields["outcome"] == "unavailable")
    #expect(fields["supported"] == "true")
    #expect(fields["available"] == "false")
    #expect(fields["location_accuracy_m"] == "5.5")
    #expect(fields["location_age_s"] == "0.8")
    #expect(fields["duration_ms"] == "312")
}

@Test func geoTrackingResultHandlesNonFiniteAndOverflowDurationSafely() {
    let fix = GeoTrackingProbe.LocationSnapshot(
        latitude: 45.0, longitude: 12.0, horizontalAccuracy: 4.0, age: 2.0
    )
    let overflow = GeoTrackingProbe.evaluate(
        available: true, errorDomain: nil, errorCode: nil, location: fix, durationSeconds: .greatestFiniteMagnitude
    )
    #expect(overflow.diagnosticFields["duration_ms"] == "unknown")

    let blankDomain = GeoTrackingProbe.evaluate(
        available: false, errorDomain: "   ", errorCode: 42, location: fix, durationSeconds: -1
    )
    #expect(blankDomain.outcome == .failed(errorDomain: "unknown", errorCode: 42))
    #expect(blankDomain.diagnosticFields["error_domain"] == "unknown")
    #expect(blankDomain.diagnosticFields["duration_ms"] == "unknown")
}
