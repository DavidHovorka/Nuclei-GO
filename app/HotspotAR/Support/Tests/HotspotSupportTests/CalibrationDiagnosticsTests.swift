import Foundation
import HotspotCore
import Testing
@testable import HotspotSupport

@Test func calibrationDiagnosticsRecordRejectedCheckAndPerPointErrors() throws {
    let map = [EN(e: 0, n: 0), EN(e: 25, n: 0), EN(e: 10, n: 20), EN(e: 30, n: 25)]
    let ids = ["a", "b", "c\"\n", "d"]
    let check = CalibrationCheck.evaluate(map.indices.map { index in
        CalibrationSample(id: ids[index], ar: ARPlanar(x: map[index].e + (index == 2 ? 6 : 0),
                                                      y: map[index].n + (index == 2 ? -4 : 0)),
                          map: map[index], sigma: 0.2)
    })
    let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: directory) }
    let log = DiagnosticsLog(directory: directory)
    log.startRun(event: "launch")
    log.record("calibration_check", check.diagnosticFields)
    log.flush()
    let file = try #require(FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil).first)
    let line = try #require(String(contentsOf: file, encoding: .utf8).split(separator: "\n").last)
    let event = try #require(JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any])
    #expect(event["event"] as? String == "calibration_check")
    let fields = try #require(event["fields"] as? [String: String])
    #expect(fields["decision"] == "inconsistent")
    #expect(fields["decision_reason"] == "rejected_inconsistent")
    #expect(fields["suspect_id"] == ids[2])
    #expect(fields["near_collinear"] == "false")
    for key in ["residuals", "leave_one_out"] {
        let data = Data(try #require(fields[key]).utf8)
        let errors = try JSONDecoder().decode([String: Double].self, from: data)
        #expect(Set(errors.keys) == Set(ids))
        #expect(try #require(errors[ids[2]]) > 1)
    }
    for key in ["chi_square", "limit", "geometry_heading_sigma_deg", "fit_heading_sigma_deg", "baseline_m"] {
        let text = try #require(fields[key])
        let value = try #require(Double(text))
        #expect(value.isFinite && value > 0)
    }
}

@Test func calibrationDiagnosticsRepresentUnavailableSigmas() {
    let fields = CalibrationCheck.evaluate([]).diagnosticFields
    #expect(fields["decision"] == "insufficient")
    #expect(fields["geometry_heading_sigma_deg"] == "unavailable")
    #expect(fields["fit_heading_sigma_deg"] == "unavailable")
    #expect(fields["residuals"] == "{}")
    #expect(fields["leave_one_out"] == "{}")
    #expect(fields["suspect_id"] == "")
}

@Test func calibrationDiagnosticsExplainPreciseShortBaselineAcceptance() {
    let samples = [
        CalibrationSample(id: "A", ar: ARPlanar(x: 0, y: 0), map: EN(e: 0, n: 0), sigma: 0.03),
        CalibrationSample(id: "B", ar: ARPlanar(x: 2, y: 0), map: EN(e: 2, n: 0), sigma: 0.03)
    ]
    let fields = CalibrationCheck.evaluate(samples).diagnosticFields
    #expect(fields["decision"] == "accepted")
    #expect(fields["short_baseline"] == "true")
    #expect(fields["heading_sigma_limit_deg"] == "5.0")
    #expect(fields["baseline_m"] == "2.0")
}

@Test func calibrationDiagnosticsDistinguishWeakAcceptanceFromDegenerateRejection() {
    for (baseline, reason) in [(14.7, "accepted_weak_geometry"), (10.0, "rejected_degenerate")] {
        let samples = [
            CalibrationSample(id: "A", ar: ARPlanar(x: 0, y: 0), map: EN(e: 0, n: 0), sigma: 3),
            CalibrationSample(id: "B", ar: ARPlanar(x: baseline, y: 0), map: EN(e: baseline, n: 0), sigma: 3)
        ]
        let fields = CalibrationCheck.evaluate(samples).diagnosticFields
        #expect(fields["decision_reason"] == reason)
        #expect(fields["geometry_weak"] == "true")
    }
}

@Test func calibrationDiagnosticsReportAmbiguousPair() throws {
    let samples = [
        CalibrationSample(id: "A", ar: ARPlanar(x: 0, y: 0), map: EN(e: 0, n: 0), sigma: 3),
        CalibrationSample(id: "B", ar: ARPlanar(x: -0.29, y: 0), map: EN(e: 14.72, n: 0), sigma: 3),
        CalibrationSample(id: "C", ar: ARPlanar(x: 0.13, y: 0), map: EN(e: 29.69, n: 0), sigma: 3)
    ]
    let fields = CalibrationCheck.evaluate(samples).diagnosticFields
    #expect(fields["decision_reason"] == "rejected_inconsistent")
    #expect(fields["suspect_id"] == "A or C")
    let pairText = try #require(fields["suspect_pair_ids"])
    let pair = try JSONDecoder().decode([String].self, from: Data(pairText.utf8))
    #expect(pair == ["A", "C"])
}
