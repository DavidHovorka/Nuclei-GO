import Combine
import Foundation
import HotspotCore
import HotspotSupport
import UIKit

/// JSON value of a field-link event, so events stay small and need no per-kind type.
enum LinkValue: Encodable, Sendable {
    case string(String), number(Double), bool(Bool), null

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch self {
        case let .string(value): try container.encode(value)
        case let .number(value): try container.encode(value)
        case let .bool(value): try container.encode(value)
        case .null: try container.encodeNil()
        }
    }

    /// Non-finite numbers cannot be encoded as JSON; they become `null`. Finite ones are rounded to `step`.
    static func rounded(_ value: Double, step: Double = 0.01) -> LinkValue {
        value.isFinite ? .number((value / step).rounded() * step) : .null
    }
}

struct LinkEvent: Encodable, Sendable {
    let t: Double
    let kind: String
    let fields: [String: LinkValue]
}

/// Live link from the iPad to `scripts/field_monitor.py` on the developer's Mac, normally over a private Tailscale
/// tailnet. Off by default. It only observes `FieldModel`: events are batched every 2 s, a downscaled AR snapshot is
/// sent every 5 s, and nothing ever blocks the main thread or retries in a tight loop.
@MainActor
final class FieldLink: ObservableObject {
    static let shared = FieldLink()

    static let maxQueuedEvents = 500
    static let maxBatch = 200
    static let maxDownloadBytes: Int64 = 200 * 1024 * 1024
    static let maxDownloadFiles = 100

    @Published var enabled: Bool {
        didSet {
            UserDefaults.standard.set(enabled, forKey: Keys.enabled)
            if enabled != oldValue { enabled ? start() : stop() }
        }
    }
    @Published var address: String {
        didSet { UserDefaults.standard.set(address, forKey: Keys.address) }
    }
    @Published private(set) var state = "Off"
    @Published private(set) var lastError: String?
    @Published private(set) var lastSent: Date?
    @Published private(set) var fetchStatus: String?
    @Published private(set) var fetching = false

    private enum Keys {
        static let enabled = "fieldLink.enabled"
        static let address = "fieldLink.address"
    }

    private weak var model: FieldModel?
    private var observers: Set<AnyCancellable> = []
    private var lifecycle: Set<AnyCancellable> = []
    private var queue: [LinkEvent] = []
    private var dropped = 0
    private var eventsInFlight = false
    private var snapshotInFlight = false
    private var failures = 0
    private var nextAttempt = Date.distantPast
    private var foreground = true
    private var flushTimer: Timer?
    private var snapshotTimer: Timer?
    private let session: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 5
        configuration.timeoutIntervalForResource = 15
        configuration.waitsForConnectivity = false
        configuration.httpMaximumConnectionsPerHost = 2
        return URLSession(configuration: configuration)
    }()
    private let downloadSession: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 15
        configuration.timeoutIntervalForResource = 300
        configuration.waitsForConnectivity = false
        return URLSession(configuration: configuration)
    }()

    private init() {
        enabled = UserDefaults.standard.bool(forKey: Keys.enabled)
        address = UserDefaults.standard.string(forKey: Keys.address) ?? ""
        NotificationCenter.default.publisher(for: UIApplication.didEnterBackgroundNotification)
            .sink { [weak self] _ in self?.foreground = false }
            .store(in: &lifecycle)
        NotificationCenter.default.publisher(for: UIApplication.willEnterForegroundNotification)
            .sink { [weak self] _ in self?.foreground = true }
            .store(in: &lifecycle)
    }

    /// Connects the link to the app model once; called from `FieldView`.
    func attach(_ model: FieldModel) {
        guard self.model !== model else { return }
        self.model = model
        if enabled { start() }
    }

    // MARK: - Lifecycle

    private func start() {
        guard let model, observers.isEmpty else { return }
        state = "Connecting"
        lastError = nil
        failures = 0
        nextAttempt = .distantPast
        observe(model)
        flushTimer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.flush() }
        }
        snapshotTimer = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.captureSnapshot() }
        }
    }

    private func stop() {
        observers.removeAll()
        flushTimer?.invalidate()
        snapshotTimer?.invalidate()
        flushTimer = nil
        snapshotTimer = nil
        queue.removeAll()
        dropped = 0
        state = "Off"
    }

    // MARK: - Events

    private func observe(_ model: FieldModel) {
        record("link", ["app": .string(Self.appVersion), "build": Self.buildStamp.map(LinkValue.string) ?? .null])
        model.$status.removeDuplicates()
            .sink { [weak self] in self?.record("status", ["text": .string($0)]) }.store(in: &observers)
        model.$error.removeDuplicates().compactMap { $0 }
            .sink { [weak self] in self?.record("error", ["text": .string($0)]) }.store(in: &observers)
        model.$tracking.removeDuplicates()
            .sink { [weak self] in self?.record("tracking", ["state": .string($0)]) }.store(in: &observers)
        model.$locationStatus.removeDuplicates()
            .sink { [weak self] in self?.record("location", ["text": .string($0)]) }.store(in: &observers)
        model.$recording.removeDuplicates().dropFirst()
            .sink { [weak self] in self?.record("action", ["name": .string($0 ? "recording started" : "recording stopped")]) }
            .store(in: &observers)
        model.$busy.removeDuplicates().dropFirst()
            .sink { [weak self] in self?.record("action", ["name": .string($0 ? "busy" : "idle")]) }
            .store(in: &observers)
        model.$replayLoaded.removeDuplicates()
            .sink { [weak self] in self?.record("mode", ["replay": .bool($0)]) }.store(in: &observers)
        // Point samples and residuals change together after a calibration step; settle briefly, then send both.
        model.$sampledPoints.combineLatest(model.$pointResiduals)
            .debounce(for: .milliseconds(300), scheduler: RunLoop.main)
            .sink { [weak self] sampled, residuals in self?.recordPoints(sampled, residuals) }
            .store(in: &observers)
        // Telemetry values are already rounded to the displayed 0.1 step; throttle so a moving filter costs one event per 2 s.
        let telemetry = model.telemetry
        telemetry.$sigmaPosition.combineLatest(telemetry.$sigmaDegrees, telemetry.$uncertainty)
            .removeDuplicates { $0 == $1 }
            .throttle(for: .seconds(2), scheduler: RunLoop.main, latest: true)
            .sink { [weak self] position, degrees, margin in
                self?.record("sigma", ["position_m": .rounded(position, step: 0.1), "heading_deg": .rounded(degrees, step: 0.1),
                                       "margin_m": .rounded(margin, step: 0.1)])
            }
            .store(in: &observers)
        model.$site.combineLatest(model.$layers)
            .debounce(for: .milliseconds(300), scheduler: RunLoop.main)
            .sink { [weak self] site, layers in self?.recordData(site, layers) }
            .store(in: &observers)
    }

    private func recordPoints(_ sampled: [String: Double], _ residuals: [String: ControlPointResidual]) {
        var fields: [String: LinkValue] = ["sampled": .number(Double(sampled.count))]
        for (id, residual) in residuals.sorted(by: { $0.key < $1.key }).prefix(50) {
            let flag = residual.excluded ? " excluded" : residual.suspicious ? " suspicious" : ""
            fields["residual." + id] = .string(String(format: "%.2f m", residual.metres) + flag)
        }
        record("points", fields)
    }

    private func recordData(_ site: SitePackage?, _ layers: [DoseLayer]) {
        let points = site?.controlPoints ?? []
        record("data", [
            "site": .bool(site != nil),
            "synthetic": site?.synthetic.map(LinkValue.bool) ?? .null,
            "relocated": .bool(site?.relocation != nil),
            "ground_points": .number(Double(points.filter { $0.kind == .ground }.count)),
            "targets": .number(Double(points.filter { $0.kind == .distantTarget }.count)),
            "layers": .number(Double(layers.count)),
            "rasters": .number(Double(layers.filter { $0.raster != nil }.count)),
        ])
    }

    /// Appends one event; the queue is bounded and drops the oldest events first.
    private func record(_ kind: String, _ fields: [String: LinkValue]) {
        queue.append(LinkEvent(t: Date().timeIntervalSince1970, kind: kind, fields: fields))
        if queue.count > Self.maxQueuedEvents {
            let overflow = queue.count - Self.maxQueuedEvents
            queue.removeFirst(overflow)
            dropped += overflow
        }
    }

    private func flush() {
        guard enabled, foreground, !eventsInFlight, !queue.isEmpty, Date() >= nextAttempt, let base = baseURL else {
            if baseURL == nil, enabled { state = "Enter the Mac address" }
            return
        }
        let batch = Array(queue.prefix(Self.maxBatch))
        let droppedNow = dropped
        struct Payload: Encodable { let app: String; let build: String?; let dropped: Int; let events: [LinkEvent] }
        guard let body = try? JSONEncoder().encode(Payload(app: Self.appVersion, build: Self.buildStamp, dropped: droppedNow, events: batch)) else {
            queue.removeFirst(batch.count)
            return
        }
        eventsInFlight = true
        Task {
            let ok = await post(base.appendingPathComponent("events"), body: body, type: "application/json")
            eventsInFlight = false
            if ok {
                // Events recorded meanwhile were appended after the batch; drop only what was sent.
                queue.removeFirst(min(batch.count, queue.count))
                dropped -= droppedNow
            }
        }
    }

    // MARK: - Snapshots

    private func captureSnapshot() {
        guard enabled, foreground, !snapshotInFlight, Date() >= nextAttempt, let base = baseURL,
              let view = model?.camera.view, view.window != nil, view.bounds.width > 0 else { return }
        snapshotInFlight = true
        view.snapshot(saveToHDR: false) { [weak self] image in
            guard let image else {
                MainActor.assumeIsolated { self?.snapshotInFlight = false }
                return
            }
            Task.detached(priority: .utility) {
                let jpeg = FieldLink.jpeg(image, maxWidth: 960, quality: 0.5)
                await MainActor.run {
                    guard let self else { return }
                    guard let jpeg else { self.snapshotInFlight = false; return }
                    Task {
                        _ = await self.post(base.appendingPathComponent("snapshot"), body: jpeg, type: "image/jpeg")
                        self.snapshotInFlight = false
                    }
                }
            }
        }
    }

    nonisolated static func jpeg(_ image: UIImage, maxWidth: CGFloat, quality: CGFloat) -> Data? {
        let scale = min(1, maxWidth / max(image.size.width, 1))
        let size = CGSize(width: (image.size.width * scale).rounded(), height: (image.size.height * scale).rounded())
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        let resized = UIGraphicsImageRenderer(size: size, format: format).image { _ in
            image.draw(in: CGRect(origin: .zero, size: size))
        }
        return resized.jpegData(compressionQuality: quality)
    }

    // MARK: - Transport

    /// Posts once with short timeouts. Failures back off up to 30 s instead of retrying immediately.
    private func post(_ url: URL, body: Data, type: String) async -> Bool {
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue(type, forHTTPHeaderField: "Content-Type")
        do {
            let (_, response) = try await session.upload(for: request, from: body)
            guard let http = response as? HTTPURLResponse, (200..<300).contains(http.statusCode) else {
                throw URLError(.badServerResponse)
            }
            guard enabled else { return true }
            failures = 0
            nextAttempt = .distantPast
            lastSent = Date()
            lastError = nil
            state = "Connected"
            return true
        } catch {
            guard enabled else { return false }
            failures += 1
            nextAttempt = Date().addingTimeInterval(min(30, 2 * pow(2, Double(min(failures, 4)))))
            lastError = error.localizedDescription
            state = "Mac not reachable"
            return false
        }
    }

    /// Mac address as typed: `100.x.y.z:8765`, `http://mac-name:8765` or a MagicDNS name. Only http(s) is accepted.
    var baseURL: URL? { Self.baseURL(from: address) }

    nonisolated static func baseURL(from text: String) -> URL? {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return nil }
        let withScheme = trimmed.contains("://") ? trimmed : "http://" + trimmed
        guard var components = URLComponents(string: withScheme),
              let scheme = components.scheme?.lowercased(), scheme == "http" || scheme == "https",
              let host = components.host, !host.isEmpty else { return nil }
        if components.port == nil, scheme == "http" { components.port = 8765 }
        components.path = ""
        components.query = nil
        components.fragment = nil
        return components.url
    }

    // MARK: - Files from the Mac

    /// Downloads every file listed in `/outbox/index.json` to `Documents/FromMac/`, where the import menu can pick it.
    func fetchFiles() {
        guard !fetching else { return }
        guard let base = baseURL else { fetchStatus = "Enter the Mac address first."; return }
        fetching = true
        fetchStatus = "Fetching file list…"
        Task {
            defer { fetching = false }
            do {
                let (data, response) = try await session.data(from: base.appendingPathComponent("outbox/index.json"))
                guard (response as? HTTPURLResponse)?.statusCode == 200 else { throw URLError(.badServerResponse) }
                let paths = try Self.decodeIndex(data)
                guard paths.count <= Self.maxDownloadFiles else {
                    fetchStatus = "The Mac lists \(paths.count) files; the limit is \(Self.maxDownloadFiles)."
                    return
                }
                let documents = try FileManager.default.url(for: .documentDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
                let root = documents.appendingPathComponent("FromMac", isDirectory: true)
                var saved = 0
                var skipped = 0
                for path in paths {
                    guard let components = Self.safeComponents(path) else { skipped += 1; continue }
                    fetchStatus = "Downloading \(saved + 1) of \(paths.count)…"
                    var remote = base.appendingPathComponent("outbox")
                    for component in components { remote.appendPathComponent(component) }
                    let (temporary, fileResponse) = try await downloadSession.download(from: remote)
                    let size = (try? FileManager.default.attributesOfItem(atPath: temporary.path)[.size] as? Int64) ?? 0
                    guard (fileResponse as? HTTPURLResponse)?.statusCode == 200, size <= Self.maxDownloadBytes else {
                        try? FileManager.default.removeItem(at: temporary)
                        skipped += 1
                        continue
                    }
                    var target = root
                    for component in components { target.appendPathComponent(component) }
                    try FileManager.default.createDirectory(at: target.deletingLastPathComponent(), withIntermediateDirectories: true)
                    try? FileManager.default.removeItem(at: target)
                    try FileManager.default.moveItem(at: temporary, to: target)
                    saved += 1
                }
                fetchStatus = "Saved \(saved) file(s) to On My iPad › HotspotAR › FromMac" + (skipped > 0 ? "; skipped \(skipped)." : ".")
            } catch {
                fetchStatus = "Fetch failed: \(error.localizedDescription)"
            }
        }
    }

    /// Accepts either `["a/site.json", …]` or `{"files": [...]}`.
    nonisolated static func decodeIndex(_ data: Data) throws -> [String] {
        if let list = try? JSONDecoder().decode([String].self, from: data) { return list }
        struct Index: Decodable { let files: [String] }
        return try JSONDecoder().decode(Index.self, from: data).files
    }

    /// Splits a relative outbox path into safe components, or returns nil for absolute, hidden or `..` paths.
    nonisolated static func safeComponents(_ path: String) -> [String]? {
        guard !path.hasPrefix("/"), path.count <= 300 else { return nil }
        let allowed = CharacterSet.alphanumerics.union(CharacterSet(charactersIn: "._- "))
        let components = path.split(separator: "/", omittingEmptySubsequences: false).map(String.init)
        guard !components.isEmpty, components.count <= 8 else { return nil }
        for component in components {
            guard !component.isEmpty, !component.hasPrefix("."), component.count <= 120,
                  component.unicodeScalars.allSatisfy(allowed.contains) else { return nil }
        }
        return components
    }

    // MARK: - Build identity

    static let appVersion: String = {
        let info = Bundle.main.infoDictionary
        let version = info?["CFBundleShortVersionString"] as? String ?? "?"
        let build = info?["CFBundleVersion"] as? String ?? "?"
        return "\(version) (\(build))"
    }()

    /// Commit stamp written by `scripts/ipad_install.sh` to `Documents/BUILD.txt`, if present.
    static let buildStamp: String? = {
        guard let documents = try? FileManager.default.url(for: .documentDirectory, in: .userDomainMask, appropriateFor: nil, create: false),
              let text = try? String(contentsOf: documents.appendingPathComponent("BUILD.txt"), encoding: .utf8) else { return nil }
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? nil : String(trimmed.prefix(200))
    }()
}
