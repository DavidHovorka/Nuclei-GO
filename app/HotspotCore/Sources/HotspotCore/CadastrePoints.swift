import Compression
import Foundation

/// S-JTSK (EPSG:5514, Krovak) to ETRS89 geographic coordinates, the same 1 m Helmert transformation as
/// EPSG:1623 / the PROJ fallback in `hotspots/controlpoints.py`. The ČÚZK correction grid is not available on the iPad.
public enum Sjtsk {
    private static let besselA = 6377397.155
    private static let besselE2 = 0.006674372230614
    private static let grsA = 6378137.0
    private static let grsE2 = 0.00669438002290
    private static let latitudeCentre = 49.5 * Double.pi / 180
    private static let longitudeZero = (24.0 + 50.0 / 60) * Double.pi / 180
    private static let azimuth = 30.2881397527778 * Double.pi / 180
    private static let pseudoLatitude = 78.5 * Double.pi / 180
    private static let scale = 0.9999
    private static let arcSecond = Double.pi / 180 / 3600

    private struct Constants {
        let a, b, t0, n, r0: Double
    }

    private static let constants: Constants = {
        let e = besselE2.squareRoot()
        let sinC = sin(latitudeCentre), cosC = cos(latitudeCentre)
        let a = besselA * (1 - besselE2).squareRoot() / (1 - besselE2 * sinC * sinC)
        let b = (1 + besselE2 * pow(cosC, 4) / (1 - besselE2)).squareRoot()
        let gamma0 = asin(sinC / b)
        let t0 = tan(Double.pi / 4 + gamma0 / 2) * pow((1 + e * sinC) / (1 - e * sinC), e * b / 2)
            / pow(tan(Double.pi / 4 + latitudeCentre / 2), b)
        let n = sin(pseudoLatitude)
        return Constants(a: a, b: b, t0: t0, n: n, r0: scale * a / tan(pseudoLatitude))
    }()

    /// Geographic ETRS89 position of a point given by the VFK/EPSG:5514 values `southing` (X) and `westing` (Y), both positive.
    public static func geographic(southing x: Double, westing y: Double) -> GeoPoint? {
        guard x.isFinite, y.isFinite, (900_000...1_300_000).contains(x), (400_000...950_000).contains(y) else { return nil }
        let c = constants
        let e = besselE2.squareRoot()
        let r = hypot(x, y)
        let theta = atan2(y, x)
        let d = theta / c.n
        let s = 2 * atan(pow(c.r0 / r, 1 / c.n) * tan(Double.pi / 4 + pseudoLatitude / 2)) - Double.pi / 2
        let u = asin(cos(azimuth) * sin(s) - sin(azimuth) * cos(s) * cos(d))
        let v = asin(cos(s) * sin(d) / cos(u))
        var phi = u
        for _ in 0..<12 {
            let next = 2 * atan(pow(c.t0, -1 / c.b) * pow(tan(u / 2 + Double.pi / 4), 1 / c.b)
                * pow((1 + e * sin(phi)) / (1 - e * sin(phi)), e / 2)) - Double.pi / 2
            if abs(next - phi) < 1e-13 { phi = next; break }
            phi = next
        }
        let lambda = longitudeZero - v / c.b
        // Bessel geographic -> geocentric -> Helmert (position vector) -> GRS80 geographic.
        let n = besselA / (1 - besselE2 * sin(phi) * sin(phi)).squareRoot()
        let xc = n * cos(phi) * cos(lambda), yc = n * cos(phi) * sin(lambda), zc = n * (1 - besselE2) * sin(phi)
        let rx = 4.998 * arcSecond, ry = 1.587 * arcSecond, rz = 5.261 * arcSecond, ds = 1 + 3.56e-6
        let xt = 570.8 + ds * (xc - rz * yc + ry * zc)
        let yt = 85.7 + ds * (rz * xc + yc - rx * zc)
        let zt = 462.8 + ds * (-ry * xc + rx * yc + zc)
        let p = hypot(xt, yt)
        var latitude = atan2(zt, p * (1 - grsE2))
        for _ in 0..<8 {
            let nn = grsA / (1 - grsE2 * sin(latitude) * sin(latitude)).squareRoot()
            latitude = atan2(zt + grsE2 * nn * sin(latitude), p)
        }
        let longitude = atan2(yt, xt)
        let point = GeoPoint(latitude: latitude * 180 / Double.pi, longitude: longitude * 180 / Double.pi)
        guard point.latitude.isFinite, point.longitude.isFinite, (47...52).contains(point.latitude),
              (11...20).contains(point.longitude) else { return nil }
        return point
    }

    /// Approximate (about 1 m) S-JTSK southing/westing of a geographic position, found by Newton iteration on `geographic`.
    public static func southingWesting(of point: GeoPoint) -> (southing: Double, westing: Double)? {
        var x = 1_100_000.0, y = 650_000.0
        for _ in 0..<12 {
            guard let here = geographic(southing: x, westing: y) else { return nil }
            let dLat = point.latitude - here.latitude, dLon = point.longitude - here.longitude
            if abs(dLat) < 1e-9, abs(dLon) < 1e-9 { return (x, y) }
            guard let px = geographic(southing: x + 10, westing: y), let py = geographic(southing: x, westing: y + 10) else { return nil }
            let a = (px.latitude - here.latitude) / 10, b = (py.latitude - here.latitude) / 10
            let c = (px.longitude - here.longitude) / 10, d = (py.longitude - here.longitude) / 10
            let det = a * d - b * c
            guard abs(det) > 1e-20 else { return nil }
            x += (d * dLat - b * dLon) / det
            y += (-c * dLat + a * dLon) / det
        }
        return nil
    }
}

/// Cadastral boundary points (VFK table SOBR) near the device, from the same ČÚZK sources as the Python `controlpoints` step:
/// the RUIAN layer of cadastral areas and the monthly VFK exchange files.
public enum CadastreRegistry {
    public static let areasURL = URL(string: "https://ags.cuzk.gov.cz/arcgis/rest/services/RUIAN/MapServer/7")!
    public static let vfkBase = URL(string: "https://services.cuzk.gov.cz/vfk/stavy")!
    /// Standard coordinate error by quality code KK (Decree 357/2013 Coll.), as `CADASTRE_SIGMA_M` in Python.
    /// Only codes 3, 4 and 5 are offered; worse or unknown codes are dropped.
    public static let sigmaByQuality: [Int: Double] = [3: 0.14, 4: 0.26, 5: 0.50]
    public static let maximumAreas = 3
    public static let maximumInflatedBytes = 200 * 1024 * 1024

    public static func areaQuery(center: GeoPoint) -> URL {
        var components = URLComponents(url: areasURL.appendingPathComponent("query"), resolvingAgainstBaseURL: false)!
        components.queryItems = [
            URLQueryItem(name: "geometry", value: String(format: "%.6f,%.6f", center.longitude, center.latitude)),
            URLQueryItem(name: "geometryType", value: "esriGeometryPoint"),
            URLQueryItem(name: "inSR", value: "4326"),
            URLQueryItem(name: "spatialRel", value: "esriSpatialRelIntersects"),
            URLQueryItem(name: "outFields", value: "kod"),
            URLQueryItem(name: "returnGeometry", value: "false"),
            URLQueryItem(name: "f", value: "json")
        ]
        return components.url!
    }

    public static func parseAreaCodes(_ data: Data) throws -> [Int] {
        guard let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { throw NearbyRegistryError.unexpectedResponse }
        if root["error"] != nil { throw NearbyRegistryError.serviceError }
        guard let features = root["features"] as? [[String: Any]] else { throw NearbyRegistryError.unexpectedResponse }
        let codes = features.compactMap { ($0["attributes"] as? [String: Any])?["kod"] as? Int }.filter { (100_000...999_999).contains($0) }
        return Array(Set(codes)).sorted().prefix(maximumAreas).map { $0 }
    }

    /// VFK states are published per month (`YYYYMM01`); the newest one may not be out yet.
    public static func vfkURLs(area: Int, today: Date = Date(), count: Int = 3) -> [URL] {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Europe/Prague") ?? .current
        var parts = calendar.dateComponents([.year, .month], from: today)
        var urls: [URL] = []
        for _ in 0..<count {
            guard let year = parts.year, let month = parts.month else { break }
            urls.append(vfkBase.appendingPathComponent(String(format: "%04d%02d01", year, month)).appendingPathComponent("\(area).zip"))
            parts.month = month > 1 ? month - 1 : 12
            parts.year = month > 1 ? year : year - 1
        }
        return urls
    }

    /// Reads the SOBR rows of a VFK stream chunk by chunk and keeps the good-quality ones near `center`.
    public struct VFKScanner {
        public let center: GeoPoint
        public let radius: Double
        private let centreSjtsk: (southing: Double, westing: Double)?
        private var columns: [String]?
        private var pending = Data()
        public private(set) var found: [NearbyCandidate] = []
        /// Counts of quality codes of current rows near the centre, so a missing code shows up in diagnostics.
        public private(set) var qualityCounts: [String: Int] = [:]

        public init(center: GeoPoint, radius: Double) {
            self.center = center; self.radius = radius
            centreSjtsk = Sjtsk.southingWesting(of: center)
        }

        public mutating func feed(_ chunk: Data) {
            pending.append(chunk)
            while let newline = pending.firstIndex(of: 0x0A) {
                let line = pending[pending.startIndex..<newline]
                consume(line)
                pending.removeSubrange(pending.startIndex...newline)
            }
            if pending.count > 1_000_000 { pending.removeAll() }
        }

        public mutating func finish() {
            if !pending.isEmpty { consume(pending); pending.removeAll() }
        }

        public var sawSOBRTable: Bool { columns != nil }

        private mutating func consume(_ line: Data) {
            guard line.count > 7 else { return }
            if line.starts(with: Data("&BSOBR;".utf8)) {
                let text = String(decoding: line, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
                columns = text.split(separator: ";", omittingEmptySubsequences: false).dropFirst()
                    .map { String($0.split(separator: " ").first ?? "") }
                return
            }
            guard line.starts(with: Data("&DSOBR;".utf8)), let columns, let centreSjtsk else { return }
            let text = String(decoding: line, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
            let values = text.split(separator: ";", omittingEmptySubsequences: false).dropFirst().map(String.init)
            var row: [String: String] = [:]
            for (name, value) in zip(columns, values) { row[name] = value }
            if let candidate = Self.candidate(row, center: center, radius: radius, centreSjtsk: centreSjtsk, counts: &qualityCounts) {
                found.append(candidate)
            }
        }

        static func candidate(_ row: [String: String], center: GeoPoint, radius: Double,
                              centreSjtsk: (southing: Double, westing: Double), counts: inout [String: Int]) -> NearbyCandidate? {
            guard row["STAV_DAT", default: "0"].trimmingCharacters(in: .whitespaces).isEmpty
                    || row["STAV_DAT"]?.trimmingCharacters(in: .whitespaces) == "0",
                  let x = row["SOURADNICE_X"].flatMap(Double.init), let y = row["SOURADNICE_Y"].flatMap(Double.init),
                  x.isFinite, y.isFinite,
                  abs(x - centreSjtsk.southing) <= radius * 1.1, abs(y - centreSjtsk.westing) <= radius * 1.1 else { return nil }
            let codeText = row["KODCHB_KOD", default: ""].trimmingCharacters(in: .whitespaces)
            counts[codeText.isEmpty ? "empty" : codeText, default: 0] += 1
            guard let code = Int(codeText), let markSigma = sigmaByQuality[code],
                  let position = Sjtsk.geographic(southing: x, westing: y) else { return nil }
            let area = row["KATUZE_KOD", default: ""].trimmingCharacters(in: .whitespaces)
            let zpmz = row["CISLO_ZPMZ", default: ""].trimmingCharacters(in: .whitespaces)
            let number = row["CISLO_BODU", default: ""].trimmingCharacters(in: .whitespaces)
            guard !area.isEmpty, !number.isEmpty else { return nil }
            let label = zpmz.isEmpty ? number : "\(zpmz)-\(number)"
            let sigma = (hypot(markSigma, NearbyRegistries.transformationSigma) * 1000).rounded() / 1000
            let title = "Katastr – roh budovy / lomový bod (kód kvality \(code))"
            let note = "\(title), bod \(label). Zaměřuje se pata zdi na zemi, ne okraj střechy. "
                + String(format: "σ %.2f m zahrnuje chybu převodu S-JTSK → ETRS89 (1 m).", sigma)
            return NearbyCandidate(id: "KN-\(area)-\(label)", source: .cuzkCadastre, title: title, note: note,
                                   position: position, sigma: sigma, descriptionURL: nil)
        }
    }

    // MARK: ZIP

    public enum ZipError: Error { case notZip, unsupported, truncated, tooLarge }

    /// Streams the first member of a ZIP file (deflate or stored) in chunks, without keeping it in memory.
    public static func inflateFirstMember(of file: URL, into sink: (Data) -> Void) throws {
        let handle = try FileHandle(forReadingFrom: file)
        defer { try? handle.close() }
        guard let header = try handle.read(upToCount: 30), header.count == 30, header.starts(with: [0x50, 0x4B, 0x03, 0x04]) else {
            throw ZipError.notZip
        }
        let flags = UInt16(header[6]) | UInt16(header[7]) << 8
        let method = UInt16(header[8]) | UInt16(header[9]) << 8
        let nameLength = Int(header[26]) | Int(header[27]) << 8
        let extraLength = Int(header[28]) | Int(header[29]) << 8
        guard flags & 1 == 0, method == 8 || method == 0 else { throw ZipError.unsupported }
        _ = try handle.read(upToCount: nameLength + extraLength)

        let bufferSize = 64 * 1024
        let destination = UnsafeMutablePointer<UInt8>.allocate(capacity: bufferSize)
        defer { destination.deallocate() }
        var total = 0
        if method == 0 {
            while let chunk = try handle.read(upToCount: bufferSize), !chunk.isEmpty {
                total += chunk.count
                guard total <= maximumInflatedBytes else { throw ZipError.tooLarge }
                sink(chunk)
            }
            return
        }
        let streamPointer = UnsafeMutablePointer<compression_stream>.allocate(capacity: 1)
        defer { streamPointer.deallocate() }
        var seed = compression_stream(dst_ptr: destination, dst_size: bufferSize, src_ptr: destination, src_size: 0, state: nil)
        streamPointer.initialize(to: seed)
        guard compression_stream_init(streamPointer, COMPRESSION_STREAM_DECODE, COMPRESSION_ZLIB) == COMPRESSION_STATUS_OK else {
            throw ZipError.unsupported
        }
        defer { compression_stream_destroy(streamPointer) }
        seed = streamPointer.pointee
        var finished = false
        while !finished {
            guard let input = try handle.read(upToCount: bufferSize), !input.isEmpty else { throw ZipError.truncated }
            try input.withUnsafeBytes { (raw: UnsafeRawBufferPointer) in
                streamPointer.pointee.src_ptr = raw.bindMemory(to: UInt8.self).baseAddress!
                streamPointer.pointee.src_size = input.count
                while streamPointer.pointee.src_size > 0 || !finished {
                    streamPointer.pointee.dst_ptr = destination
                    streamPointer.pointee.dst_size = bufferSize
                    let status = compression_stream_process(streamPointer, 0)
                    let produced = bufferSize - streamPointer.pointee.dst_size
                    if produced > 0 {
                        total += produced
                        guard total <= maximumInflatedBytes else { throw ZipError.tooLarge }
                        sink(Data(bytes: destination, count: produced))
                    }
                    switch status {
                    case COMPRESSION_STATUS_END: finished = true; return
                    case COMPRESSION_STATUS_OK:
                        if streamPointer.pointee.src_size == 0 && produced < bufferSize { return }
                    default: throw ZipError.unsupported
                    }
                }
            }
        }
    }
}
