import Foundation

/// Bounded, local-only JSON Lines. All file state is confined to the serial writer queue.
/// Logging is best effort: storage failures disable this run without affecting the app.
public final class DiagnosticsLog: @unchecked Sendable {
    public static let maximumBytes = 2 * 1024 * 1024
    public static let maximumFiles = 20
    private let directory: URL?
    private let maximumBytes: Int
    private let maximumFiles: Int
    private let rotateAtLimit: Bool
    private let queue = DispatchQueue(label: "HotspotAR.diagnostics", qos: .utility)
    private let fileNameFormatter = ISO8601DateFormatter()
    private let timestampFormatter: ISO8601DateFormatter = {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return formatter
    }()
    private let pendingLock = NSLock()
    private var pending = 0
    private var handle: FileHandle?
    private var bytes = 0
    private var runID = ""
    private var capped = false
    private var segment = 0
    private var runFields: [String: String] = [:]
    /// Called synchronously on the recording thread with the bounded event, before it is written.
    /// Lets the app react to diagnostic events (for example field media capture) without a second log.
    private let observer: (@Sendable (String, [String: String]) -> Void)?

    public init(directory: URL?, maximumBytes: Int = DiagnosticsLog.maximumBytes,
                maximumFiles: Int = DiagnosticsLog.maximumFiles, rotateAtLimit: Bool = false,
                observer: (@Sendable (String, [String: String]) -> Void)? = nil) {
        self.directory = directory
        self.observer = observer
        self.rotateAtLimit = rotateAtLimit
        self.maximumBytes = max(1024, maximumBytes)
        self.maximumFiles = max(1, maximumFiles)
    }

    public func startRun(event: String, fields: [String: String] = [:]) {
        enqueue {
            self.runID = UUID().uuidString
            self.segment = 0
            self.runFields = fields
            self.openSegment(event: event, fields: fields)
        }
    }

    /// Opens the next bounded file synchronously on the writer queue, retaining the logical run identity.
    private func openSegment(event: String, fields: [String: String]) {
        try? handle?.close()
        handle = nil
        bytes = 0
        capped = false
        guard let directory else { return }
        do {
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            var localDirectory = directory
            var values = URLResourceValues()
            values.isExcludedFromBackup = true
            try localDirectory.setResourceValues(values)
            let stamp = fileNameFormatter.string(from: Date()).replacingOccurrences(of: ":", with: "-")
            let suffix = String(format: "%06d", segment)
            let url = directory.appendingPathComponent("diag-\(stamp)-\(runID)-\(suffix).jsonl")
            var attributes: [FileAttributeKey: Any] = [:]
            #if os(iOS)
            attributes[.protectionKey] = FileProtectionType.completeUntilFirstUserAuthentication
            #endif
            guard FileManager.default.createFile(atPath: url.path, contents: nil, attributes: attributes) else { return }
            handle = try FileHandle(forWritingTo: url)
            let files = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
                .filter { $0.lastPathComponent.hasPrefix("diag-") && $0.pathExtension == "jsonl" }
                .sorted { $0.lastPathComponent > $1.lastPathComponent }
            for old in files.filter({ $0.lastPathComponent != url.lastPathComponent }).dropFirst(maximumFiles - 1) {
                try? FileManager.default.removeItem(at: old)
            }
            write(event: event, fields: fields, allowRotation: false)
        } catch {
            try? handle?.close()
            handle = nil
        }
    }

    public func record(_ event: String, _ fields: [String: String] = [:]) {
        // Bound individual events as well as the queue, even with unexpectedly large imported notes.
        let limited = fields.sorted { $0.key < $1.key }.prefix(64).reduce(into: [String: String]()) { result, field in
            result[String(field.key.prefix(80))] = String(field.value.prefix(1024))
        }
        let name = String(event.prefix(80))
        observer?(name, limited)
        enqueue { self.write(event: name, fields: limited) }
    }

    /// Lines waiting for the writer queue (bounded at 256), for memory diagnostics.
    public var pendingCount: Int {
        pendingLock.lock()
        defer { pendingLock.unlock() }
        return pending
    }

    /// Waits for already enqueued lines, for tests and orderly lifecycle transitions.
    public func flush() { queue.sync {} }

    private func enqueue(_ work: @escaping @Sendable () -> Void) {
        pendingLock.lock()
        guard pending < 256 else { pendingLock.unlock(); return }
        pending += 1
        pendingLock.unlock()
        queue.async {
            work()
            self.pendingLock.lock()
            self.pending -= 1
            self.pendingLock.unlock()
        }
    }

    private func write(event: String, fields: [String: String], allowRotation: Bool = true) {
        guard let handle, !capped else { return }
        let now = timestampFormatter.string(from: Date())
        let line: [String: Any] = ["timestamp": now, "run_id": runID,
                                   "event": event, "fields": fields]
        guard var data = try? JSONSerialization.data(withJSONObject: line, options: [.sortedKeys]) else { return }
        data.append(0x0A)
        // With rotation, an event too large for even a fresh segment is dropped on its own: a short marker names it
        // and the open segment stays usable, so later events and media links keep being written.
        if rotateAtLimit, data.count > maximumBytes - 1024 {
            guard event != "log_event_dropped" else { return }
            write(event: "log_event_dropped", fields: ["event": event, "bytes": String(data.count)],
                  allowRotation: allowRotation)
            return
        }
        if bytes + data.count > maximumBytes - 512 {
            // A fresh segment that still cannot take the event (its header used the room) drops it, never caps.
            if rotateAtLimit, !allowRotation { return }
            // Reserve enough room for one final marker so the collector can distinguish a capped run.
            capped = true
            let marker = "{\"timestamp\":\"\(now)\",\"run_id\":\"\(runID)\",\"event\":\"log_limit\",\"fields\":{}}\n"
            try? handle.write(contentsOf: Data(marker.utf8))
            try? handle.close()
            self.handle = nil
            if rotateAtLimit, allowRotation {
                segment += 1
                openSegment(event: "log_continued", fields: runFields)
                // At most one rotation per event, even if an oversized event cannot fit a fresh segment.
                write(event: event, fields: fields, allowRotation: false)
            }
            return
        }
        do {
            try handle.write(contentsOf: data)
            bytes += data.count
        } catch {
            try? handle.close()
            self.handle = nil
        }
    }
}
