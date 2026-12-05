import Foundation
import HotspotCore
import Testing

private func geometryCheck(_ points: [EN], sigma: Double = 0.2) -> CalibrationCheck {
    let samples: [CalibrationSample] = points.enumerated().map { index, point in
        CalibrationSample(id: String(index), ar: ARPlanar(x: point.e, y: point.n), map: point, sigma: sigma)
    }
    return CalibrationCheck.evaluate(samples)
}

private func pairGeometry(baseline: Double, sigma: Double = 0.2) -> CalibrationCheck {
    geometryCheck([EN(e: 0, n: 0), EN(e: baseline, n: 0)], sigma: sigma)
}

@Test func wellSeparatedPointsHaveGoodGeometry() {
    let check = pairGeometry(baseline: 60)
    let quality = CalibrationGeometryQuality.evaluate(check)
    let expectedError: Double = sqrt(2) * 0.2 / 60 * 50 + 0.2
    #expect(quality.grade == .good)
    #expect(quality.workingDistanceM == 50)
    #expect(abs(quality.predictedHorizontalErrorM - expectedError) < 1e-10)
    #expect(!quality.nearCollinear)
    #expect(check.maximumPointSigmaM == 0.2)
}

@Test func moderateBaselineHasWeakGeometry() {
    let quality = CalibrationGeometryQuality.evaluate(pairGeometry(baseline: 20))
    #expect(quality.grade == .weak)
    #expect(quality.predictedHorizontalErrorM < 1)
}

@Test func acceptedFitCanHaveInsufficientGeometry() {
    let check = pairGeometry(baseline: 5)
    let quality = CalibrationGeometryQuality.evaluate(check)
    #expect(check.decision == .accepted)
    #expect(quality.grade == .insufficient)
    #expect(quality.predictedHorizontalErrorM > 3)
}

@Test func pointSigmaLimitsQualityEvenWithPreciseHeading() {
    let weak = CalibrationGeometryQuality.evaluate(pairGeometry(baseline: 200, sigma: 1))
    let insufficient = CalibrationGeometryQuality.evaluate(pairGeometry(baseline: 4000, sigma: 10))
    #expect(weak.grade == .weak)
    #expect(weak.predictedHorizontalErrorM > 1)
    #expect(insufficient.grade == .insufficient)
    #expect(insufficient.predictedHorizontalErrorM > 10)
}

@Test func collinearityDowngradesGoodAndWeakGeometry() {
    let goodLine = geometryCheck([EN(e: 0, n: 0), EN(e: 30, n: 0), EN(e: 60, n: 0)])
    let weakLine = geometryCheck([EN(e: 0, n: 0), EN(e: 10, n: 0), EN(e: 20, n: 0)])
    let goodQuality = CalibrationGeometryQuality.evaluate(goodLine)
    let weakQuality = CalibrationGeometryQuality.evaluate(weakLine)
    #expect(goodLine.geometryHeadingSigmaDeg < CalibrationGeometryQuality.goodHeadingSigmaDeg)
    #expect(goodQuality.nearCollinear)
    #expect(goodQuality.grade == .weak)
    #expect(weakLine.geometryHeadingSigmaDeg > CalibrationGeometryQuality.goodHeadingSigmaDeg)
    #expect(weakQuality.nearCollinear)
    #expect(weakQuality.grade == .insufficient)
}

/// Synthetic geometry matching the reported 29.7 m, 8.2 degree case, without field coordinates or identifiers.
@Test func acceptedEightDegreeCollinearGeometryIsInsufficient() {
    let baseline = 29.7
    let headingRadians: Double = 8.2 * Double.pi / 180
    let sigma: Double = headingRadians * baseline / sqrt(2)
    let check = geometryCheck([EN(e: 0, n: 0), EN(e: baseline / 2, n: 0), EN(e: baseline, n: 0)], sigma: sigma)
    let quality = CalibrationGeometryQuality.evaluate(check)
    #expect(check.decision == .accepted)
    #expect(abs(check.geometryHeadingSigmaDeg - 8.2) < 1e-10)
    #expect(quality.nearCollinear)
    #expect(quality.grade == .insufficient)
    #expect(quality.predictedHorizontalErrorM > 7)
}

@Test func workingDistanceScalesOnlyTheHeadingContribution() {
    let check = pairGeometry(baseline: 60)
    let nearby = CalibrationGeometryQuality.evaluate(check, workingDistanceM: 0)
    let distant = CalibrationGeometryQuality.evaluate(check, workingDistanceM: 100)
    let normal = CalibrationGeometryQuality.evaluate(check)
    #expect(nearby.predictedHorizontalErrorM == check.maximumPointSigmaM)
    let expected: Double = 2 * normal.predictedHorizontalErrorM - check.maximumPointSigmaM
    #expect(abs(distant.predictedHorizontalErrorM - expected) < 1e-10)
}

@Test func unavailableOrTooShortGeometryIsInsufficient() {
    let missing = CalibrationGeometryQuality.evaluate(geometryCheck([]))
    let single = CalibrationGeometryQuality.evaluate(geometryCheck([EN(e: 0, n: 0)]))
    let coincident = CalibrationGeometryQuality.evaluate(pairGeometry(baseline: 0))
    let short = CalibrationGeometryQuality.evaluate(pairGeometry(baseline: 3, sigma: 0.001))
    #expect(missing.grade == .insufficient)
    #expect(single.grade == .insufficient)
    #expect(!single.predictedHorizontalErrorM.isFinite)
    #expect(coincident.grade == .insufficient)
    #expect(short.grade == .insufficient)
}

@Test func invalidWorkingDistanceCannotClaimGoodGeometry() {
    let check = pairGeometry(baseline: 60)
    for distance in [-1.0, Double.nan, Double.infinity] {
        let quality = CalibrationGeometryQuality.evaluate(check, workingDistanceM: distance)
        #expect(quality.grade == .insufficient)
        #expect(!quality.predictedHorizontalErrorM.isFinite)
    }
}

@Test func largestSampleSigmaIsUsedWhereverItIs() {
    let points: [(EN, Double)] = [(EN(e: 0, n: 0), 0.1), (EN(e: 60, n: 0), 0.2), (EN(e: 0, n: 60), 0.9)]
    let samples: [CalibrationSample] = points.enumerated().map { index, entry in
        CalibrationSample(id: String(index), ar: ARPlanar(x: entry.0.e, y: entry.0.n), map: entry.0, sigma: entry.1)
    }
    let check = CalibrationCheck.evaluate(samples)
    let quality = CalibrationGeometryQuality.evaluate(check)
    let headingError: Double = 50 * check.geometryHeadingSigmaDeg * Double.pi / 180
    let expectedError: Double = headingError + 0.9
    #expect(check.decision == .accepted)
    #expect(check.maximumPointSigmaM == 0.9)
    #expect(check.geometryHeadingSigmaDeg < CalibrationGeometryQuality.goodHeadingSigmaDeg)
    #expect(!quality.nearCollinear)
    #expect(abs(quality.predictedHorizontalErrorM - expectedError) < 1e-10)
    // With the first sample's 0.1 m sigma the same geometry would be good; the 0.9 m sample makes it weak.
    #expect(quality.predictedHorizontalErrorM > CalibrationGeometryQuality.goodHorizontalErrorM)
    #expect(quality.grade == .weak)
}
