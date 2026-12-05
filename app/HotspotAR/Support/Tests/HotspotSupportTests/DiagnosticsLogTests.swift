import Foundation
import Testing
@testable import HotspotSupport

@Test func diagnosticsRetainValidJSONAndRunIdentity() throws {
    let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: directory) }
    let log = DiagnosticsLog(directory: directory, maximumFiles: 2)
    for index in 0..<3 {
        log.startRun(event: "reset", fields: ["version": "0.1.9"])
        log.record("capture", ["point": "test\n\"mark\"", "attempt": String(index)])
        log.flush()
    }
    let files = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
    #expect(files.count == 2)
    for file in files {
        let lines = try String(contentsOf: file, encoding: .utf8).split(separator: "\n")
        #expect(lines.count == 2)
        let rows = try lines.map { try #require(JSONSerialization.jsonObject(with: Data($0.utf8)) as? [String: Any]) }
        #expect(rows[0]["run_id"] as? String == rows[1]["run_id"] as? String)
        #expect(ISO8601DateFormatter.fractional.date(from: try #require(rows[0]["timestamp"] as? String)) != nil)
        let fields = try #require(rows[1]["fields"] as? [String: String])
        #expect(fields["point"] == "test\n\"mark\"")
    }
}

@Test func diagnosticsCapAndStorageFailureAreNonfatal() throws {
    let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: directory) }
    let log = DiagnosticsLog(directory: directory, maximumBytes: 2048)
    log.startRun(event: "launch")
    for _ in 0..<20 { log.record("large", ["note": String(repeating: "x", count: 700)]) }
    log.flush()
    let file = try #require(FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil).first)
    let data = try Data(contentsOf: file)
    #expect(data.count <= 2048)
    #expect(String(decoding: data, as: UTF8.self).contains("log_limit"))
    // A file in place of a directory models an unwritable destination without relying on permissions.
    let blocked = DiagnosticsLog(directory: file)
    blocked.startRun(event: "launch")
    blocked.record("error")
    blocked.flush()
    #expect(try Data(contentsOf: file) == data)
}

private extension ISO8601DateFormatter {
    static var fractional: ISO8601DateFormatter {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return formatter
    }
}
