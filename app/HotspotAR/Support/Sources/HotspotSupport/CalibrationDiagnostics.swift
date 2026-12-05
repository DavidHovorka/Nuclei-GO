import Foundation
import HotspotCore

public extension CalibrationCheck {
    /// String fields for the bounded local JSONL logger. Per-point maps are encoded as JSON strings.
    /// Unavailable sigmas stay explicit without introducing non-finite JSON numbers.
    var diagnosticFields: [String: String] {
        func number(_ value: Double) -> String { value.isFinite ? String(value) : "unavailable" }
        func values(_ map: [String: Double]) -> String {
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.sortedKeys]
            encoder.nonConformingFloatEncodingStrategy = .convertToString(
                positiveInfinity: "unavailable", negativeInfinity: "unavailable", nan: "unavailable")
            guard let data = try? encoder.encode(map) else { return "{}" }
            return String(decoding: data, as: UTF8.self)
        }
        return ["decision": decision.rawValue, "residuals": values(residuals), "leave_one_out": values(leaveOneOut),
                "chi_square": number(chiSquare), "limit": number(chiSquareLimit),
                "geometry_heading_sigma_deg": number(geometryHeadingSigmaDeg),
                "fit_heading_sigma_deg": number(fitHeadingSigmaDeg), "baseline_m": number(baselineM),
                "near_collinear": String(nearCollinear), "suspect_id": suspectID ?? ""]
    }
}
