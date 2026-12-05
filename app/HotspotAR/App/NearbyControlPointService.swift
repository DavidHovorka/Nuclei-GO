import CoreLocation
import Foundation
import HotspotCore

/// Looks up public control points within 50 m of the device: ČÚZK BodovaPole (PPBP, ZPBP, ZhB) and selected
/// OpenStreetMap point features. Sends only a query centre rounded to about 20 m; nothing is written to disk.
@MainActor
final class NearbyControlPointService: ObservableObject {
    enum State: Equatable {
        case disabled
        case waitingForLocation
        case waitingForAccurateFix(Double)
        case loading
        case ready(Date)
        case partial(String)
        case failed(String)
    }

    static let enabledKey = "nearbyControlPoints.autoFetch"
    static let disclosure = "Automatic lookup sends your position, rounded to about 20 m, to ČÚZK (ags.cuzk.gov.cz) and an "
        + "OpenStreetMap Overpass server to find public points within 50 m. Results stay in memory only."

    @Published private(set) var matches: [NearbyMatch] = []
    @Published private(set) var state: State
    @Published private(set) var position: GeoPoint?
    @Published private(set) var accuracy: Double?
    @Published var enabled: Bool {
        didSet {
            guard enabled != oldValue else { return }
            UserDefaults.standard.set(enabled, forKey: Self.enabledKey)
            if enabled {
                state = .waitingForLocation
                if let last = lastLocation { update(last) }
            } else {
                task?.cancel()
                task = nil
                state = .disabled
            }
        }
    }

    private var cache = NearbyCache()

    /// Cached query areas and the candidates they hold, for memory diagnostics.
    var cacheCounts: (entries: Int, candidates: Int) {
        (cache.entries.count, cache.entries.reduce(0) { $0 + $1.candidates.count })
    }
    private var task: Task<Void, Never>?
    private var lastLocation: CLLocation?
    private var suspended = false
    private let session: URLSession

    init() {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.urlCache = nil
        configuration.requestCachePolicy = .reloadIgnoringLocalCacheData
        configuration.timeoutIntervalForRequest = 20
        configuration.timeoutIntervalForResource = 40
        configuration.waitsForConnectivity = false
        configuration.httpAdditionalHeaders = ["User-Agent": "HotspotAR/1.0 (nearby control points)"]
        session = URLSession(configuration: configuration)
        let stored = UserDefaults.standard.object(forKey: Self.enabledKey) as? Bool ?? true
        enabled = stored
        state = stored ? .waitingForLocation : .disabled
    }

    /// Called for every location fix; decides between cache, waiting and a new query.
    func update(_ location: CLLocation) {
        guard !suspended else { return }
        guard location.horizontalAccuracy > 0, abs(location.timestamp.timeIntervalSinceNow) < 15 else { return }
        lastLocation = location
        let here = GeoPoint(latitude: location.coordinate.latitude, longitude: location.coordinate.longitude)
        position = here
        accuracy = location.horizontalAccuracy
        matches = cache.matches(near: here)
        guard enabled else { return }
        run(cache.decision(position: here, accuracy: location.horizontalAccuracy, now: Date()), accuracy: location.horizontalAccuracy)
    }

    /// Manual refresh, still throttled to one query per 5 s.
    func refresh() {
        guard !suspended, enabled, let location = lastLocation else { return }
        let here = GeoPoint(latitude: location.coordinate.latitude, longitude: location.coordinate.longitude)
        run(cache.decision(position: here, accuracy: location.horizontalAccuracy, now: Date(), force: true),
            accuracy: location.horizontalAccuracy)
    }

    deinit {
        task?.cancel()
        session.invalidateAndCancel()
    }

    /// Cancels an in-flight lookup while the app is inactive and ignores location fixes until `resume`.
    /// The bounded in-memory `NearbyCache` is kept, so returning to the foreground does not re-query a covered area.
    func suspend() {
        suspended = true
        task?.cancel()
        task = nil
        state = enabled ? .waitingForLocation : .disabled
    }

    func resume() { suspended = false }

    var statusText: String {
        let found = matches.isEmpty ? "No public control point within 50 m"
            : "\(matches.count) public point(s) within 50 m"
        let gps = accuracy.map { String(format: " of your GPS position (±%.0f m)", $0) } ?? ""
        switch state {
        case .disabled: return matches.isEmpty ? "Automatic lookup is off." : "Automatic lookup is off. Showing earlier results: \(found)\(gps)."
        case .waitingForLocation: return "Waiting for GPS before looking up nearby points."
        case let .waitingForAccurateFix(value):
            return String(format: "Waiting for GPS better than %.0f m (now ±%.0f m) before looking up nearby points.",
                          NearbyCache.maximumAccuracy, value)
        case .loading: return "Looking up ČÚZK and OpenStreetMap points near you…"
        case .ready: return matches.isEmpty
            ? "No public control point within 50 m\(gps). Not every place has one: walk on, long-press the orthophoto, or sight a distant target."
            : "\(found)\(gps)."
        case let .partial(message): return "\(found)\(gps). \(message)"
        case let .failed(message): return "\(message) \(matches.isEmpty ? "No cached points here." : "Showing cached points: \(found).")"
        }
    }

    private func run(_ decision: NearbyCache.Decision, accuracy: Double) {
        switch decision {
        case .waitForAccurateFix:
            if task == nil { state = .waitingForAccurateFix(accuracy) }
        case .useCache:
            if task == nil, let entry = cache.covering(position ?? GeoPoint(latitude: .nan, longitude: .nan), now: Date()) {
                state = .ready(entry.time)
            }
        case .throttled:
            break
        case let .fetch(center):
            // One query at a time; the next fix decides again once it finishes.
            guard task == nil else { return }
            cache.markAttempt(at: Date())
            state = .loading
            let session = session
            task = Task { [weak self] in
                let result = await Self.query(center: center, session: session)
                guard let self, !Task.isCancelled else { return }
                self.task = nil
                self.finish(result, center: center)
            }
        }
    }

    private func finish(_ result: QueryResult, center: GeoPoint) {
        let now = Date()
        if result.failures.count == result.sourceCount {
            cache.recordFailure(at: now)
            state = .failed(result.message)
        } else {
            cache.store(.init(center: center, radius: NearbyCache.queryRadius, time: now, candidates: result.candidates,
                              complete: result.failures.isEmpty))
            state = result.failures.isEmpty ? .ready(now) : .partial(result.message)
        }
        if let position { matches = cache.matches(near: position) }
    }

    // MARK: Network

    private struct QueryResult: Sendable {
        var candidates: [NearbyCandidate] = []
        var failures: [String] = []
        var reasons: [String] = []
        let sourceCount = NearbyRegistries.bodovaPoleLayers.count + 1
        var message: String {
            let reason = Set(reasons).sorted().joined(separator: ", ")
            return "Unavailable: \(failures.joined(separator: ", ")) (\(reason)). Retrying automatically in about a minute."
        }
    }

    private nonisolated static let maximumBytes = 4 * 1024 * 1024

    private nonisolated static func query(center: GeoPoint, session: URLSession) async -> QueryResult {
        async let geodetic = withTaskGroup(of: (String, Result<[NearbyCandidate], Error>).self) { group in
            for (source, layer) in NearbyRegistries.bodovaPoleLayers {
                group.addTask {
                    let url = NearbyRegistries.bodovaPoleQuery(source: source, layer: layer, center: center, radius: NearbyCache.queryRadius)
                    do {
                        let data = try await load(URLRequest(url: url), session: session)
                        return (source.label, .success(try NearbyRegistries.parseBodovaPole(data, source: source)))
                    } catch { return (source.label, .failure(error)) }
                }
            }
            var collected: [(String, Result<[NearbyCandidate], Error>)] = []
            for await item in group { collected.append(item) }
            return collected
        }
        async let osm = overpass(center: center, session: session)
        var result = QueryResult()
        for (label, outcome) in await geodetic + [await osm] {
            switch outcome {
            case let .success(points): result.candidates += points
            case let .failure(error):
                result.failures.append(label)
                result.reasons.append(reason(error))
            }
        }
        return result
    }

    private nonisolated static func overpass(center: GeoPoint, session: URLSession) async -> (String, Result<[NearbyCandidate], Error>) {
        let query = NearbyRegistries.overpassQuery(center: center, radius: NearbyCache.queryRadius)
        var allowed = CharacterSet.alphanumerics
        allowed.insert(charactersIn: "-._~")
        let body = "data=" + (query.addingPercentEncoding(withAllowedCharacters: allowed) ?? "")
        var lastError: Error = URLError(.cannotConnectToHost)
        // The public Overpass servers are run by volunteers: try them one after another, never in parallel.
        for url in NearbyRegistries.overpassURLs {
            if Task.isCancelled { return ("OpenStreetMap", .failure(CancellationError())) }
            var request = URLRequest(url: url)
            request.httpMethod = "POST"
            request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
            request.httpBody = Data(body.utf8)
            do {
                let data = try await load(request, session: session)
                let points = try NearbyRegistries.parseOverpass(data)
                return ("OpenStreetMap", .success(Array(points.prefix(NearbyRegistries.maximumOSMCandidates))))
            } catch let error as URLError where error.code == .notConnectedToInternet || error.code == .cancelled {
                return ("OpenStreetMap", .failure(error))
            } catch { lastError = error }
        }
        return ("OpenStreetMap", .failure(lastError))
    }

    private nonisolated static func load(_ request: URLRequest, session: URLSession) async throws -> Data {
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else { throw URLError(.badServerResponse) }
        guard (200..<300).contains(http.statusCode) else {
            throw http.statusCode == 429 ? HTTPFailure.rateLimited : HTTPFailure.status(http.statusCode)
        }
        guard data.count <= maximumBytes else { throw URLError(.dataLengthExceedsMaximum) }
        return data
    }

    private enum HTTPFailure: Error { case rateLimited, status(Int) }

    /// Short reason without URLs or coordinates.
    private nonisolated static func reason(_ error: Error) -> String {
        switch error {
        case let error as URLError:
            switch error.code {
            case .notConnectedToInternet, .networkConnectionLost, .dataNotAllowed: return "no internet connection"
            case .timedOut: return "timed out"
            case .cannotFindHost, .cannotConnectToHost, .dnsLookupFailed: return "server unreachable"
            case .cancelled: return "cancelled"
            default: return "network error"
            }
        case HTTPFailure.rateLimited: return "server busy, rate limited"
        case let HTTPFailure.status(code): return "server error \(code)"
        case NearbyRegistryError.truncated: return "too many results"
        case is NearbyRegistryError: return "unexpected response"
        default: return "error"
        }
    }
}
