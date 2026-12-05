import HotspotCore
import Testing

// Issue #80: a missing, stale or weak GPS fix must never turn a ground capture ("Zaměřit") into a bearing sight.
// Synthetic positions only.

private let captureOrigin = UTM33(easting: 500000, northing: 5540000)

private func groundPoint(_ id: String, east: Double, sigma: Double = 0.1) -> ControlPoint {
    ControlPoint(id: id, utm: UTM33(easting: captureOrigin.easting + east, northing: captureOrigin.northing),
                 sigma: sigma, kind: .ground)
}

@Test func untrustedPositionAlwaysKeepsGroundCapture() {
    for quality in [CalibrationSelection.GPSQuality.missing, .stale, .inaccurate] {
        let far = PointCaptureMode.decide(distance: 400, quality: quality, accuracy: 80, pointSigma: 0.1, groundFailed: false)
        #expect(far == .ground)
    }
    let unknown = PointCaptureMode.decide(distance: nil, quality: .usable, accuracy: 5, pointSigma: 0.1, groundFailed: false)
    #expect(unknown == .ground)
}

@Test func usablePositionStillOffersBearingForFarPoints() {
    let far = PointCaptureMode.decide(distance: 40, quality: .usable, accuracy: 5, pointSigma: 0.1, groundFailed: false)
    #expect(far == .bearing)
    let near = PointCaptureMode.decide(distance: 4, quality: .usable, accuracy: 5, pointSigma: 0.1, groundFailed: false)
    #expect(near == .ground)
}

@Test func reportedAccuracyKeepsPossiblyNearPointsOnTheGround() {
    // 16 m away with 10 m uncertainty may be 6 m away: within comfortable raycast range, so ground capture first.
    let uncertain = PointCaptureMode.decide(distance: 16, quality: .usable, accuracy: 10, pointSigma: 0.1, groundFailed: false)
    #expect(uncertain == .ground)
    let confident = PointCaptureMode.decide(distance: 16, quality: .usable, accuracy: 2, pointSigma: 0.1, groundFailed: false)
    #expect(confident == .bearing)
}

@Test func failedGroundCaptureFallsBackToBearingWithoutGPS() {
    let mode = PointCaptureMode.decide(distance: nil, quality: .missing, accuracy: nil, pointSigma: 0.1, groundFailed: true)
    #expect(mode == .bearing)
}

/// The whole calibration panel right after import, before any GPS fix and with a weak, far-off fix.
@Test func everyGroundCardCapturesOnTheGroundWithoutUsableGPS() {
    let site = SitePackage(origin: captureOrigin, controlPoints: [groundPoint("A", east: 0), groundPoint("B", east: 25),
                                                                  groundPoint("C", east: 300, sigma: 3)])
    let noFix = CalibrationSelection(site: site, position: nil, accuracy: nil, age: nil, retainedIDs: [])
    // A weak fix 500 m off: before the fix, every card turned into "Zamiř" here.
    let offset = UTM33(easting: captureOrigin.easting + 500, northing: captureOrigin.northing)
    let weakFix = CalibrationSelection(site: site, position: offset, accuracy: 120, age: 1, retainedIDs: [])
    #expect(noFix.quality == .missing)
    #expect(weakFix.quality == .inaccurate)
    for selection in [noFix, weakFix] {
        #expect(selection.visible.count == 3)
        for entry in selection.visible {
            let sigma: Double = site.controlPoints.first { $0.id == entry.id }?.sigma ?? 0.1
            let mode = PointCaptureMode.decide(distance: entry.distance, quality: selection.quality,
                                               accuracy: selection.accuracy, pointSigma: sigma, groundFailed: false)
            #expect(mode == .ground)
        }
    }
}
