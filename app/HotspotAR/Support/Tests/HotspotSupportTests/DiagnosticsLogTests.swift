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

@Test func diagnosticsRotationPreservesMediaLinksAndRunIdentity() throws {
    let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: directory) }
    let log = DiagnosticsLog(directory: directory, maximumBytes: 2048, maximumFiles: 20, rotateAtLimit: true)
    log.startRun(event: "launch", fields: ["app_version": "0.1.25"])
    for index in 0..<6 {
        log.record("capture_result", ["attempt": String(index), "padding": String(repeating: "x", count: 500)])
        log.record("media_snapshot", ["file": "snap-\(index).jpg", "reason": "capture"])
    }
    log.flush()
    let files = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
    #expect(files.count > 1 && files.count <= 20)
    var identities = Set<String>()
    var attempts = Set<String>()
    var media = Set<String>()
    for file in files {
        let data = try Data(contentsOf: file)
        #expect(data.count <= 2048)
        for line in String(decoding: data, as: UTF8.self).split(separator: "\n") {
            let row = try #require(JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any])
            identities.insert(try #require(row["run_id"] as? String))
            let fields = try #require(row["fields"] as? [String: String])
            if row["event"] as? String == "capture_result" { attempts.insert(try #require(fields["attempt"])) }
            if row["event"] as? String == "media_snapshot" { media.insert(try #require(fields["file"])) }
            if row["event"] as? String == "log_continued" { #expect(fields["app_version"] == "0.1.25") }
        }
    }
    #expect(identities.count == 1)
    #expect(attempts == Set((0..<6).map(String.init)))
    #expect(media == Set((0..<6).map { "snap-\($0).jpg" }))
}

@Test func diagnosticsRotationRetainsFileAndByteBounds() throws {
    let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: directory) }
    let log = DiagnosticsLog(directory: directory, maximumBytes: 2048, maximumFiles: 2, rotateAtLimit: true)
    log.startRun(event: "launch")
    for _ in 0..<20 { log.record("capture", ["padding": String(repeating: "x", count: 700)]) }
    log.flush()
    let files = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
    #expect(files.count == 2)
    for file in files { #expect(try Data(contentsOf: file).count <= 2048) }
    log.record("oversized", ["a": String(repeating: "x", count: 1024), "b": String(repeating: "x", count: 1024)])
    log.flush()
    let after = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
    #expect(after.count <= 2)
    for file in after { #expect(try Data(contentsOf: file).count <= 2048) }
}

@Test func oversizedEventIsDroppedAndLaterEventsAreStillLogged() throws {
    let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: directory) }
    // Room for every part this test writes (three), so the assertions see all events. File-count retention
    // is covered by the rotation tests above.
    let log = DiagnosticsLog(directory: directory, maximumBytes: 2048, maximumFiles: 5, rotateAtLimit: true)
    log.startRun(event: "launch")
    log.record("oversized", ["a": String(repeating: "x", count: 1024), "b": String(repeating: "x", count: 1024)])
    log.record("media_snapshot", ["file": "snap-after.jpg", "reason": "capture"])
    // Also after the rotated segment is nearly full.
    for index in 0..<3 { log.record("capture", ["attempt": String(index), "padding": String(repeating: "x", count: 500)]) }
    log.record("oversized", ["a": String(repeating: "x", count: 1024), "b": String(repeating: "x", count: 1024)])
    log.record("media_clip", ["file": "clip-after.mp4"])
    log.flush()
    var events: [String] = []
    var media = Set<String>()
    let files = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
    #expect(files.count >= 2 && files.count <= 5)
    for file in files.sorted(by: { $0.lastPathComponent < $1.lastPathComponent }) {
        let data = try Data(contentsOf: file)
        #expect(data.count <= 2048)
        for line in String(decoding: data, as: UTF8.self).split(separator: "\n") {
            let row = try #require(JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any])
            let event = try #require(row["event"] as? String)
            events.append(event)
            let fields = try #require(row["fields"] as? [String: String])
            if let name = fields["file"] { media.insert(name) }
            if event == "log_event_dropped" { #expect(fields["event"] == "oversized") }
        }
    }
    #expect(!events.contains("oversized"))
    #expect(events.filter { $0 == "log_event_dropped" }.count == 2)
    #expect(media == ["snap-after.jpg", "clip-after.mp4"])
}
