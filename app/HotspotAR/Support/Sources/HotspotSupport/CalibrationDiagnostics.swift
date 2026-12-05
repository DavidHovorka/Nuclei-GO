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
        let reason: String
        switch decision {
        case .accepted: reason = geometryWeak ? "accepted_weak_geometry" : "accepted"
        case .inconsistent: reason = "rejected_inconsistent"
        case .poorGeometry: reason = "rejected_degenerate"
        case .insufficient: reason = "insufficient"
        }
        let pairData: Data? = try? JSONEncoder().encode(suspectPairIDs)
        let pairText: String = pairData.map { String(decoding: $0, as: UTF8.self) } ?? "[]"
        let suspect: String = suspectID ?? suspectPairIDs.joined(separator: " or ")
        let shortBaseline: Bool = baselineM < Self.minimumBaselineM
        let headingLimit: Double = shortBaseline ? Self.weakHeadingSigmaDeg : Self.maximumHeadingSigmaDeg
        return ["decision": decision.rawValue, "decision_reason": reason,
                "residuals": values(residuals), "leave_one_out": values(leaveOneOut),
                "chi_square": number(chiSquare), "limit": number(chiSquareLimit),
                "geometry_heading_sigma_deg": number(geometryHeadingSigmaDeg),
                "fit_heading_sigma_deg": number(fitHeadingSigmaDeg), "baseline_m": number(baselineM),
                "short_baseline": String(shortBaseline), "heading_sigma_limit_deg": number(headingLimit),
                "near_collinear": String(nearCollinear), "geometry_weak": String(geometryWeak),
                "suspect_id": suspect, "suspect_pair_ids": pairText]
    }
}
