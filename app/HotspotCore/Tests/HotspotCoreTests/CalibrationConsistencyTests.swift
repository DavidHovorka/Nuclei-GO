import Foundation
import HotspotCore
import Testing

/// Builds AR taps of map points through a known rigid transform, with optional per-point tap errors in metres.
private func samples(_ map: [String: EN], sigma: Double = 0.2, errors: [String: EN] = [:]) -> [CalibrationSample] {
    let truth = Alignment(theta: 0.7, t: EN(e: 12, n: -30))
    return map.keys.sorted().map { id in
        let point = map[id]!
        let error = errors[id] ?? EN(e: 0, n: 0)
        let ar = truth.toAR(EN(e: point.e + error.e, n: point.n + error.n))
        return CalibrationSample(id: id, ar: ar, map: point, sigma: sigma)
    }
}

private let triangle = ["a": EN(e: 0, n: 0), "b": EN(e: 25, n: 0), "c": EN(e: 10, n: 20)]

@Test func consistentTapsAreAccepted() {
    let check = CalibrationCheck.evaluate(samples(triangle, errors: ["a": EN(e: 0.1, n: -0.1), "c": EN(e: -0.15, n: 0.05)]))
    #expect(check.decision == .accepted)
    #expect(check.isUsable)
    #expect(check.suspectID == nil)
    #expect(check.leaveOneOut.count == 3)
    #expect(check.fitHeadingSigmaDeg < CalibrationCheck.maximumHeadingSigmaDeg)
}

/// Naming the bad tap needs redundancy: with three taps every pair fits exactly, so four are used here.
@Test func oneWrongTapIsRejectedAndIdentified() {
    var quad = triangle
    quad["d"] = EN(e: 30, n: 25)
    let check = CalibrationCheck.evaluate(samples(quad, errors: ["c": EN(e: 6, n: -4)]))
    #expect(check.decision == .inconsistent)
    #expect(!check.isUsable)
    #expect(check.suspectID == "c")
    #expect((check.leaveOneOut["c"] ?? 0) > 5)
}

/// Mirrors issue #35: three taps that all disagree by metres cannot be applied, and no single culprit is claimed.
@Test func threeMutuallyInconsistentTapsAreRejected() {
    let check = CalibrationCheck.evaluate(samples(triangle, errors: [
        "a": EN(e: 2, n: 1), "b": EN(e: -6, n: 3), "c": EN(e: 9, n: -11)
    ]))
    #expect(check.decision == .inconsistent)
    #expect(!check.isUsable)
}

@Test func oneWrongTapOfThreeIsRejected() {
    let check = CalibrationCheck.evaluate(samples(triangle, errors: ["c": EN(e: 6, n: -4)]))
    #expect(check.decision == .inconsistent)
    #expect(!check.isUsable)
}

@Test func twoTapsWithWrongDistanceAreRejectedWithoutSuspect() {
    let check = CalibrationCheck.evaluate(samples(["a": EN(e: 0, n: 0), "b": EN(e: 20, n: 0)],
                                                  errors: ["b": EN(e: 3, n: 0)]))
    #expect(check.decision == .inconsistent)
    #expect(check.suspectID == nil)
}

@Test func shortBaselineIsPoorGeometry() {
    let check = CalibrationCheck.evaluate(samples(["a": EN(e: 0, n: 0), "b": EN(e: 1.5, n: 0.5)]))
    #expect(check.decision == .poorGeometry)
    #expect(!check.isUsable)
}

@Test func nearCollinearPointsAreFlaggedAndCannotNameSuspect() {
    let line = ["a": EN(e: 0, n: 0), "b": EN(e: 15, n: 0.3), "c": EN(e: 30, n: 0)]
    let clean = CalibrationCheck.evaluate(samples(line))
    #expect(clean.nearCollinear)
    #expect(clean.decision == .accepted)
    // A sideways error on the middle point fits any pair equally well, so no single point is blamed.
    let bad = CalibrationCheck.evaluate(samples(line, errors: ["b": EN(e: 0, n: 5)]))
    #expect(bad.nearCollinear)
    #expect(bad.decision == .inconsistent)
    #expect(bad.suspectID == nil)
}

@Test func singleTapIsNotEvaluated() {
    #expect(CalibrationCheck.evaluate(samples(["a": EN(e: 0, n: 0)])).decision == .insufficient)
}

/// Issue #72: a lamp set (sigma 3 m) whose layout fixes the heading only to about 8 degrees used to pass the
/// former 10 degree limit and then locked the alignment. Under 5 degrees it is rejected; a wider pair passes.
@Test func lampSetNeedsHeadingSigmaWithinFiveDegrees() {
    #expect(CalibrationCheck.maximumHeadingSigmaDeg == 5)
    let short = CalibrationCheck.evaluate(samples(["a": EN(e: 0, n: 0), "b": EN(e: 30, n: 0)], sigma: 3))
    #expect(short.decision == .poorGeometry)
    #expect(short.geometryHeadingSigmaDeg > 5)
    #expect(short.geometryHeadingSigmaDeg < 10)
    let wide = CalibrationCheck.evaluate(samples(["a": EN(e: 0, n: 0), "b": EN(e: 60, n: 0)], sigma: 3))
    #expect(wide.decision == .accepted)
    #expect(wide.geometryHeadingSigmaDeg <= 5)
}
