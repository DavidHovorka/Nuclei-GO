import Foundation
import HotspotSupport
import RealityKit
import ReplayKit
import UIKit

/// Saves AR screenshots and short in-app screen clips next to the local diagnostics log during live AR.
///
/// `FieldMediaPolicy` decides when: periodically and after notable diagnostics events (rejected captures,
/// rejected sightings and calibrations, visible alignment jumps, user errors). Screenshots come from
/// `ARView.snapshot` (camera image with markers and layers, without the SwiftUI panels). Clips come from
/// ReplayKit clip buffering, which keeps the last seconds of the whole app screen in memory and exports
/// them only on demand. iPadOS asks once per session for permission to record the screen; refusing it
/// keeps screenshots working. Media stays in `Documents/Diagnostics/Media`, is excluded from backups,
/// is never uploaded, and is pruned oldest first above `maximumBytes`.
///
/// Capture is off by default because the camera image can show passers-by; the field tester enables it
/// for a test in "Data a nastavení". Clip buffering pauses while the device is thermally serious or critical.
@MainActor
final class FieldMediaCapture {
    static let shared = FieldMediaCapture()
    /// `UserDefaults` switch; media capture is off unless this key is set to `true`.
    static let enabledKey = "fieldMediaCapture"
    nonisolated static let maximumBytes: Int64 = 600 * 1024 * 1024
    static let clipDuration: TimeInterval = 15
    /// Clips are exported a few seconds after the event so they show what happened next, too.
    static let clipDelay: Duration = .seconds(5)
    static let snapshotMaximumPixels: CGFloat = 1600

    private let directory = FieldDiagnostics.documents?.appendingPathComponent("Diagnostics/Media", isDirectory: true)
    private let io = DispatchQueue(label: "HotspotAR.media", qos: .utility)
    // These budgets survive stop/start: an older callback may still own an image or queued event.
    nonisolated private static let eventBudget = InFlightWorkBudget(maximumCount: 16)
    private let snapshotBudget = InFlightWorkBudget(maximumCount: 1)
    private weak var view: ARView?
    private var policy = FieldMediaPolicy()
    private var timer: Timer?
    private var active = false
    private var buffering = false
    private var clipPending = false
    /// True while ReplayKit writes a clip. Unlike `clipPending` it survives `stop()`, so a quick
    /// stop and start never runs two exports at once.
    private var exportInFlight = false
    private var thermalPaused = false
    private var thermalObserver: NSObjectProtocol?
    /// Increments on every start and stop, so a delayed clip export never leaks into a later session.
    private var session = 0

    static var isEnabled: Bool { UserDefaults.standard.bool(forKey: enabledKey) }
    private var enabled: Bool { Self.isEnabled }
    private static var thermallyLimited: Bool {
        let state = ProcessInfo.processInfo.thermalState
        return state == .serious || state == .critical
    }
    private var now: Double { ProcessInfo.processInfo.systemUptime }

    /// Diagnostics observer. Runs on the recording thread, so it filters before hopping to the main actor.
    nonisolated static func observe(_ event: String, _ fields: [String: String]) {
        guard FieldMediaPolicy.isRelevant(event), eventBudget.acquire() else { return }
        Task { @MainActor in
            defer { eventBudget.release() }
            shared.handle(event: event, fields: fields)
        }
    }

    /// Small scalar counters only, sampled with process memory. No images or event payloads escape.
    var memoryCounts: [String: Int] {
        let events = Self.eventBudget.counts
        let snapshots = snapshotBudget.counts
        return [
            "media_events_pending": events.pending,
            "media_events_dropped": events.dropped,
            "media_snapshots_pending": snapshots.pending,
            "media_snapshots_dropped": snapshots.dropped,
            "media_clip_buffering": buffering ? 1 : 0,
            "media_clip_exporting": exportInFlight ? 1 : 0
        ]
    }

    func attach(_ view: ARView) { self.view = view }

    func start() {
        guard enabled, !active, directory != nil else { return }
        active = true
        session += 1
        policy.reset(now: now)
        prepareDirectory()
        thermalPaused = Self.thermallyLimited
        if thermalPaused {
            FieldDiagnostics.log.record("media_clip_paused", ["reason": "thermal_state",
                "state": String(ProcessInfo.processInfo.thermalState.rawValue)])
        } else {
            startBuffering()
        }
        timer = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.tick() }
        }
        thermalObserver = NotificationCenter.default.addObserver(
            forName: ProcessInfo.thermalStateDidChangeNotification, object: nil, queue: .main
        ) { [weak self] _ in
            MainActor.assumeIsolated { self?.thermalStateChanged() }
        }
    }

    /// Pauses clip buffering while the iPad is thermally serious or critical and resumes once it cools down.
    private func thermalStateChanged() {
        guard active else { return }
        let state = String(ProcessInfo.processInfo.thermalState.rawValue)
        if Self.thermallyLimited, !thermalPaused {
            thermalPaused = true
            stopBuffering()
            FieldDiagnostics.log.record("media_clip_paused", ["reason": "thermal_state", "state": state])
        } else if !Self.thermallyLimited, thermalPaused {
            thermalPaused = false
            FieldDiagnostics.log.record("media_clip_resumed", ["state": state])
            startBuffering()
        }
    }

    private func stopBuffering() {
        guard buffering else { return }
        buffering = false
        RPScreenRecorder.shared().stopClipBuffering { _ in }
    }

    func stop() {
        guard active else { return }
        active = false
        session += 1
        clipPending = false
        thermalPaused = false
        timer?.invalidate()
        timer = nil
        if let thermalObserver { NotificationCenter.default.removeObserver(thermalObserver) }
        thermalObserver = nil
        stopBuffering()
    }

    private func handle(event: String, fields: [String: String]) {
        guard active else { return }
        perform(policy.decide(event: event, fields: fields, now: now))
    }

    private func tick() {
        guard active else { return }
        perform(policy.tick(now: now))
    }

    private func perform(_ actions: [FieldMediaPolicy.Action]) {
        for action in actions {
            switch action {
            case let .snapshot(reason): snapshot(reason: reason)
            case let .clip(reason): clip(reason: reason)
            }
        }
    }

    private func startBuffering() {
        let recorder = RPScreenRecorder.shared()
        guard recorder.isAvailable else {
            FieldDiagnostics.log.record("media_clip_unavailable", ["reason": "recorder_unavailable"])
            return
        }
        recorder.isMicrophoneEnabled = false
        recorder.startClipBuffering { [weak self] error in
            let code = (error as NSError?).map { String($0.code) }
            Task { @MainActor in
                guard let self else { return }
                if let code {
                    FieldDiagnostics.log.record("media_clip_unavailable", ["reason": "start_failed", "code": code])
                    return
                }
                guard self.active, !self.thermalPaused else {
                    RPScreenRecorder.shared().stopClipBuffering { _ in }
                    return
                }
                self.buffering = true
                FieldDiagnostics.log.record("media_clip_buffering", [:])
            }
        }
    }

    private func snapshot(reason: String) {
        guard let view, view.window != nil, let url = fileURL(kind: "snap", reason: reason, extension: "jpg") else { return }
        guard snapshotBudget.acquire() else { return }
        let budget = snapshotBudget
        let io = self.io, directory = url.deletingLastPathComponent(), maximumPixels = Self.snapshotMaximumPixels
        view.snapshot(saveToHDR: false) { image in
            guard let image else { budget.release(); return }
            io.async {
                defer { budget.release() }
                // Drain UIKit temporaries after every write, even when the serial queue stays busy.
                autoreleasepool {
                    let longest = max(image.size.width, image.size.height)
                    let scale = longest > 0 ? min(1, maximumPixels / longest) : 1
                    let size = CGSize(width: (image.size.width * scale).rounded(), height: (image.size.height * scale).rounded())
                    let format = UIGraphicsImageRendererFormat()
                    format.scale = 1
                    let data = UIGraphicsImageRenderer(size: size, format: format).jpegData(withCompressionQuality: 0.7) { _ in
                        image.draw(in: CGRect(origin: .zero, size: size))
                    }
                    do {
                        try data.write(to: url, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
                    } catch {
                        return
                    }
                    Self.prune(directory)
                    let name = url.lastPathComponent
                    Task { @MainActor in
                        FieldDiagnostics.log.record("media_snapshot", ["file": name, "reason": reason, "bytes": String(data.count)])
                    }
                }
            }
        }
    }

    private func clip(reason: String) {
        guard buffering, !thermalPaused, !clipPending, !exportInFlight else { return }
        clipPending = true
        let session = self.session
        Task { @MainActor [weak self] in
            try? await Task.sleep(for: Self.clipDelay)
            guard let self, self.session == session else { return }
            guard self.active, self.buffering, !self.thermalPaused, let url = self.fileURL(kind: "clip", reason: reason, extension: "mp4") else {
                self.clipPending = false
                return
            }
            guard !self.exportInFlight else {
                self.clipPending = false
                return
            }
            self.exportInFlight = true
            let io = self.io
            RPScreenRecorder.shared().exportClip(to: url, duration: Self.clipDuration) { error in
                let code = (error as NSError?).map { String($0.code) }
                io.async {
                    if code == nil {
                        try? FileManager.default.setAttributes(
                            [.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication], ofItemAtPath: url.path)
                        Self.prune(url.deletingLastPathComponent())
                    }
                    let name = url.lastPathComponent
                    Task { @MainActor in
                        let capture = FieldMediaCapture.shared
                        capture.exportInFlight = false
                        if capture.session == session { capture.clipPending = false }
                        if let code {
                            FieldDiagnostics.log.record("media_clip_failed", ["reason": reason, "code": code])
                        } else {
                            FieldDiagnostics.log.record("media_clip", ["file": name, "reason": reason,
                                                                       "duration_s": String(Self.clipDuration)])
                        }
                    }
                }
            }
        }
    }

    private func prepareDirectory() {
        guard let directory else { return }
        io.async {
            try? FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            var local = directory
            var values = URLResourceValues()
            values.isExcludedFromBackup = true
            try? local.setResourceValues(values)
        }
    }

    private func fileURL(kind: String, reason: String, extension ext: String) -> URL? {
        guard let directory else { return nil }
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        let stamp = formatter.string(from: Date()).replacingOccurrences(of: ":", with: "-")
        let safeReason = String(reason.unicodeScalars.filter { CharacterSet.alphanumerics.contains($0) || $0 == "_" }.prefix(40))
        return directory.appendingPathComponent("\(kind)-\(stamp)-\(safeReason.isEmpty ? "event" : safeReason).\(ext)")
    }

    /// Deletes the oldest media until the folder fits `maximumBytes`. File names start with a UTC stamp.
    nonisolated private static func prune(_ directory: URL) {
        let keys: Set<URLResourceKey> = [.fileSizeKey, .isRegularFileKey]
        guard let files = try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: Array(keys))
        else { return }
        let sized = files.compactMap { url -> (url: URL, stamp: String, bytes: Int64)? in
            guard let values = try? url.resourceValues(forKeys: keys), values.isRegularFile == true else { return nil }
            let name = url.lastPathComponent
            let stamp = name.split(separator: "-", maxSplits: 1).last.map(String.init) ?? name
            return (url, stamp, Int64(values.fileSize ?? 0))
        }.sorted { $0.stamp < $1.stamp }
        var total = sized.reduce(0) { $0 + $1.bytes }
        for file in sized where total > maximumBytes {
            try? FileManager.default.removeItem(at: file.url)
            total -= file.bytes
        }
    }
}
