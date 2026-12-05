import Foundation
import HotspotCore

/// An independent horizontal measurement, with no raw coordinates retained in the result or diagnostic fields.
public struct CheckPointVerification: Equatable, Sendable {
    public let pointID: String
    public let timestamp: Double
    public let errorMetres: Double
    public let walkedSinceCalibrationMetres: Double
    public let measurementSigma: Double
    public let captureSigma: Double?
    public let calibrationPointCount: Int
    public let baselineMetres: Double?
    public let geometryHeadingSigmaDegrees: Double?
    public let nearCollinear: Bool?

    /// A GPS/compass alignment cannot verify accuracy.
    public static func measure(pointID: String, timestamp: Double, tap: ARPlanar, catalogue: EN,
                               alignment: Alignment, calibrated: Bool, walkedSinceCalibration: Double,
                               measurementSigma: Double, captureSigma: Double? = nil, calibrationPointCount: Int,
                               geometry: CalibrationCheck?) -> CheckPointVerification? {
        guard calibrated, timestamp.isFinite,
              [tap.x, tap.y, catalogue.e, catalogue.n, walkedSinceCalibration, measurementSigma].allSatisfy(\.isFinite),
              walkedSinceCalibration >= 0, measurementSigma > 0 else { return nil }
        if let captureSigma, !captureSigma.isFinite || captureSigma <= 0 { return nil }
        let measured: EN = alignment.toMap(tap)
        let error: Double = hypot(measured.e - catalogue.e, measured.n - catalogue.n)
        guard error.isFinite else { return nil }
        return CheckPointVerification(pointID: pointID, timestamp: timestamp, errorMetres: error,
                                      walkedSinceCalibrationMetres: walkedSinceCalibration,
                                      measurementSigma: measurementSigma, captureSigma: captureSigma,
                                      calibrationPointCount: calibrationPointCount,
                                      baselineMetres: geometry?.baselineM,
                                      geometryHeadingSigmaDegrees: geometry?.geometryHeadingSigmaDeg,
                                      nearCollinear: geometry?.nearCollinear)
    }

    public func diagnosticFields(source: String, appVersion: String) -> [String: String] {
        var fields: [String: String] = ["point_id": pointID, "error_m": String(errorMetres),
            "walked_since_calibration_m": String(walkedSinceCalibrationMetres), "capture_source": source,
            "sigma_m": String(measurementSigma), "calibration_point_count": String(calibrationPointCount),
            "app_version": appVersion]
        if let captureSigma { fields["capture_sigma_m"] = String(captureSigma) }
        if let baselineMetres { fields["baseline_m"] = String(baselineMetres) }
        if let sigma = geometryHeadingSigmaDegrees, sigma.isFinite { fields["geometry_heading_sigma_deg"] = String(sigma) }
        if let nearCollinear { fields["near_collinear"] = String(nearCollinear) }
        return fields
    }
}
