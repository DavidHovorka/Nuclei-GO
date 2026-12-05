import Foundation
import HotspotCore

public enum FieldRecord: Codable, Sendable {
    /// First line of every recording. `layers` holds analysis manifest layers and is omitted when there are none,
    /// so recordings without them keep the original version 1 format and older readers ignore the extra key.
    case context(version: Int, site: SitePackage, geoJSON: Data, layers: [RecordedLayer]? = nil)
    case sensor(SensorEvent)
    /// Explicit calibration resets also discard the fitted position. Missing in older recordings and interruptions.
    case reset(t: Double, clearCalibration: Bool? = nil)
    case bearing(t: Double, pointId: String, azimuthAR: Double, aimSigmaRad: Double? = nil, userAR: ARPlanar? = nil)
    case yaw(t: Double, theta: Double, sigma: Double)
    /// The user withdrew the stored bearing of a point ("Vrátit směr"); missing in older recordings.
    case removeBearing(t: Double, pointId: String)

    public var timestamp: Double? {
        switch self {
        case .context: nil
        case let .sensor(event):
            switch event {
            case let .arPose(time, _, _, _, _, _), let .gps(time, _, _, _),
                 let .heading(time, _, _), let .controlTap(time, _, _, _, _, _, _): time
            }
        case let .reset(time, _), let .yaw(time, _, _), let .bearing(time, _, _, _, _), let .removeBearing(time, _): time
        }
    }
}

public enum RecordingError: Error { case invalidContext, invalidTimeline, oversizedRecording }

public enum FieldRecording {
    public static let maximumBytes = 32 * 1024 * 1024
    public static let maximumSensorDelay = 3.0

    public static func line(_ record: FieldRecord) throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        var data = try encoder.encode(record)
        data.append(10)
        return data
    }

    public static func decode(_ data: Data) throws -> [FieldRecord] {
        guard data.count <= maximumBytes else { throw RecordingError.oversizedRecording }
        let records = try data.split(separator: 10).map { try JSONDecoder().decode(FieldRecord.self, from: Data($0)) }
        guard let first = records.first, case let .context(version, site, geoJSON, layers) = first, version == 1 else {
            throw RecordingError.invalidContext
        }
        _ = try SitePackage.load(JSONEncoder().encode(site))
        let geoLayers = try GeoJSONLoader.loadIsolines(geoJSON, frame: SiteFrame(origin: site.origin))
        try RecordedLayers.validate(layers ?? [], alongside: geoLayers)
        var previous = -Double.infinity
        for record in records.dropFirst() {
            guard let time = record.timestamp, time.isFinite, time >= 0 else {
                throw RecordingError.invalidTimeline
            }
            if time < previous {
                guard case .sensor = record, previous - time <= maximumSensorDelay else {
                    throw RecordingError.invalidTimeline
                }
            }
            switch record {
            case let .sensor(event):
                let values: [Double]
                switch event {
                case let .arPose(_, east, height, south, yaw, _): values = [east, height, south] + (yaw.map { [$0] } ?? [])
                case let .gps(_, latitude, longitude, accuracy):
                    guard (-90...90).contains(latitude), (-180...180).contains(longitude), accuracy > 0 else {
                        throw RecordingError.invalidTimeline
                    }
                    values = [latitude, longitude, accuracy]
                case let .heading(_, heading, accuracy):
                    guard (0...360).contains(heading), accuracy >= 0 else { throw RecordingError.invalidTimeline }
                    values = [heading, accuracy]
                case let .controlTap(_, identifier, east, height, south, range, captureSigma):
                    guard site.controlPoints.contains(where: { $0.id == identifier && $0.kind == .ground }),
                          (range ?? 0) >= 0, (captureSigma ?? 0) >= 0 else {
                        throw RecordingError.invalidContext
                    }
                    let optional: [Double] = (range.map { [$0] } ?? []) + (captureSigma.map { [$0] } ?? [])
                    values = [east, height, south] + optional
                }
                guard values.allSatisfy(\.isFinite) else { throw RecordingError.invalidTimeline }
            case let .yaw(_, theta, sigma):
                guard theta.isFinite, sigma.isFinite, sigma > 0 else { throw RecordingError.invalidTimeline }
            case let .bearing(_, identifier, azimuth, aimSigma, station):
                guard azimuth.isFinite, (aimSigma ?? BearingSighting.aimSigmaRad).isFinite,
                      (aimSigma ?? BearingSighting.aimSigmaRad) > 0,
                      (station?.x ?? 0).isFinite, (station?.y ?? 0).isFinite, site.controlPoints.contains(where: { $0.id == identifier }) else {
                    throw RecordingError.invalidTimeline
                }
            case let .removeBearing(_, identifier):
                guard site.controlPoints.contains(where: { $0.id == identifier }) else { throw RecordingError.invalidTimeline }
            case .reset: break
            case .context: throw RecordingError.invalidContext
            }
            previous = max(previous, time)
        }
        return records
    }
}
