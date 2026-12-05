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
