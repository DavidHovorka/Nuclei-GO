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
    #expect(check.suspectPairIDs.isEmpty)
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

/// Issue #35: a tape layout at home is precise despite being shorter than the old 4 m cutoff.
@Test func preciseTwoMetreBaselineIsAccepted() {
    for baseline in [2.0, 2.2] {
        // Live ground sampling retains a 0.1 m floor even when the surveyed points have sigma 0.03 m.
        for sigma in [0.03, 0.1] {
            let map = ["a": EN(e: 0, n: 0), "b": EN(e: baseline, n: 0)]
            let check = CalibrationCheck.evaluate(samples(map, sigma: sigma))
            #expect(check.decision == .accepted)
            #expect(!check.geometryWeak)
            #expect(check.geometryHeadingSigmaDeg <= CalibrationCheck.weakHeadingSigmaDeg)
        }
    }
}

@Test func shortOSMBaselineStillCannotCalibrate() {
    let check = CalibrationCheck.evaluate(samples(["a": EN(e: 0, n: 0), "b": EN(e: 2, n: 0)], sigma: 3))
    #expect(check.decision == .poorGeometry)
    #expect(!check.isUsable)
}

@Test func preciseCoincidentPointsStillCannotCalibrate() {
    let check = CalibrationCheck.evaluate(samples(["a": EN(e: 0, n: 0), "b": EN(e: 0, n: 0)], sigma: 0.03))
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
    #expect(bad.suspectPairIDs.isEmpty)
}

@Test func singleTapIsNotEvaluated() {
    #expect(CalibrationCheck.evaluate(samples(["a": EN(e: 0, n: 0)])).decision == .insufficient)
}

/// Issue #99: weak lamp geometry is advisory, and consistent taps still apply and lock the alignment.
@Test func lampSetWithWeakGeometryIsAccepted() {
    let short = CalibrationCheck.evaluate(samples(["a": EN(e: 0, n: 0), "b": EN(e: 30, n: 0)], sigma: 3))
    #expect(short.decision == .accepted)
    #expect(short.geometryWeak)
    #expect(short.geometryHeadingSigmaDeg > 5)
    #expect(short.geometryHeadingSigmaDeg < 10)
    let wide = CalibrationCheck.evaluate(samples(["a": EN(e: 0, n: 0), "b": EN(e: 60, n: 0)], sigma: 3))
    #expect(wide.decision == .accepted)
    #expect(!wide.geometryWeak)
    #expect(wide.geometryHeadingSigmaDeg <= 5)
}

/// Synthetic collinear layout with the field baselines 14.7, 15.0 and 29.7 m and OSM sigma 3 m.
@Test func agreeingFieldLampPairsAndTripleAreAcceptedAsWeak() {
    let map = ["A": EN(e: 0, n: 0), "B": EN(e: 14.7, n: 0), "C": EN(e: 29.7, n: 0)]
    for ids in [["A", "B"], ["B", "C"], ["A", "C"], ["A", "B", "C"]] {
        let subset: [String: EN] = map.filter { ids.contains($0.key) }
        let check = CalibrationCheck.evaluate(samples(subset, sigma: 3))
        #expect(check.decision == .accepted)
        #expect(check.isUsable)
        #expect(check.geometryWeak)
        #expect(check.geometryHeadingSigmaDeg > 8)
        #expect(check.geometryHeadingSigmaDeg < 17)
        #expect(check.chiSquare < check.chiSquareLimit)
    }
}

@Test func geometryBeyondSanityLimitIsRejected() {
    let check = CalibrationCheck.evaluate(samples(["a": EN(e: 0, n: 0), "b": EN(e: 10, n: 0)], sigma: 3))
    #expect(check.geometryHeadingSigmaDeg > CalibrationCheck.maximumHeadingSigmaDeg)
    #expect(check.decision == .poorGeometry)
    #expect(!check.isUsable)
}

@Test func inconsistentNearlyCoincidentPairHasBoundedFitSigma() {
    for separation in [0.01, 0.1] {
        let pair = [
            CalibrationSample(id: "A", ar: ARPlanar(x: 0, y: 0), map: EN(e: 0, n: 0), sigma: 3),
            CalibrationSample(id: "B", ar: ARPlanar(x: separation, y: 0), map: EN(e: 14.72, n: 0), sigma: 3)
        ]
        let check = CalibrationCheck.evaluate(pair)
        #expect(check.decision == .inconsistent)
        #expect(check.chiSquare > check.chiSquareLimit)
        #expect(check.fitHeadingSigmaDeg.isFinite)
        #expect(check.fitHeadingSigmaDeg == CalibrationCheck.maximumFitHeadingSigmaDeg)
        #expect(check.geometryWeak)
    }
}

/// A and C have about 14.8 m residuals, B about 0.16 m, and every leave-one-out pair fails.
@Test func ambiguousFieldTripleNamesDisagreeingOuterPair() {
    let triple = [
        CalibrationSample(id: "A", ar: ARPlanar(x: 0, y: 0), map: EN(e: 0, n: 0), sigma: 3),
        CalibrationSample(id: "B", ar: ARPlanar(x: -0.29, y: 0), map: EN(e: 14.72, n: 0), sigma: 3),
        CalibrationSample(id: "C", ar: ARPlanar(x: 0.13, y: 0), map: EN(e: 29.69, n: 0), sigma: 3)
    ]
    for ordering in [triple, Array(triple.reversed())] {
        let check = CalibrationCheck.evaluate(ordering)
        #expect(check.decision == .inconsistent)
        #expect(check.suspectID == nil)
        #expect(check.suspectPairIDs == ["A", "C"])
        #expect((check.residuals["A"] ?? 0) > 14.7)
        #expect((check.residuals["C"] ?? 0) > 14.7)
        #expect((check.residuals["B"] ?? 1) < 0.17)
        #expect(abs(check.chiSquare - 48.5) < 0.1)
    }
}

@Test func collinearMapWithNoARRotationInformationIsRejected() {
    let triple: [CalibrationSample] = [0.0, 15.0, 30.0].enumerated().map { index, east in
        CalibrationSample(id: String(index), ar: ARPlanar(x: 1, y: 1), map: EN(e: east, n: 0), sigma: 3)
    }
    let check = CalibrationCheck.evaluate(triple)
    #expect(check.decision == .poorGeometry)
    #expect(check.nearCollinear)
    #expect(!check.isUsable)
}

@Test func fitSigmaAloneCannotRejectSubMetreResiduals() {
    let pair = [
        // Sigma 0.35 m: chi-square 13.2 exceeds its limit 11.2, yet both 0.9 m residuals stay below the 1 m floor.
        CalibrationSample(id: "A", ar: ARPlanar(x: 0, y: 0), map: EN(e: 0, n: 0), sigma: 0.35),
        CalibrationSample(id: "B", ar: ARPlanar(x: 2.2, y: 0), map: EN(e: 4, n: 0), sigma: 0.35)
    ]
    let check = CalibrationCheck.evaluate(pair)
    #expect(check.chiSquare > check.chiSquareLimit)
    #expect(check.decision == .accepted)
    #expect(check.residuals.values.allSatisfy { $0 < CalibrationCheck.minimumInconsistencyM })
}

/// Two precise taps made almost at the same spot cannot stand in for marks 2 m apart (Greptile on #121).
@Test func preciseOverlappingCapturesAreRejected() {
    let pair = [
        CalibrationSample(id: "A", ar: ARPlanar(x: 0, y: 0), map: EN(e: 0, n: 0), sigma: 0.1),
        CalibrationSample(id: "B", ar: ARPlanar(x: 0, y: 0.1), map: EN(e: 2, n: 0), sigma: 0.1)
    ]
    let check = CalibrationCheck.evaluate(pair)
    #expect(check.decision != .accepted)
    #expect(!check.isUsable)
}
