@testable import HotspotReplay
import Testing

private func outputSummary() -> ReplaySummary {
    ReplaySummary(contextVersion: 1, records: 12, ignoredRecords: 2, skippedLines: 3, segments: 2,
                  duration: 4.5, initialized: true, thetaDeg: 12.25, sigmaPos: 0.5, sigmaThetaDeg: 1.25,
                  maxSmootherLag: 2.5, smootherSnaps: ["jump": 2, "initial": 1], maxSnapDistance: 8.5,
                  independentRMS: 0.125, independentCount: 4)
}

@Test func textSummaryPreservesExactFormattingAndSnapOrder() {
    let report = ReplayReport(summary: outputSummary(), controlPoints: [], samples: [])
    let expected = """
        Records: 12 (ignored by the filter: 2, unknown lines skipped: 3), context version 1
        AR session resets: 2, duration: 4.5 s
        Final state: theta 12.25 deg, sigma position 0.50 m, sigma theta 1.25 deg
        Largest smoother lag: 2.50 m
        Overlay snaps: initial 1, jump 2, largest jump 8.50 m (snapped, not lag)
        Independent error RMS: 0.125 m over 4 value(s)

        Control points (metres; fit_residual is not an independent accuracy):
        (no control taps)

        """
    #expect(ReplayOutput.text(report) == expected)
}

@Test func textSummaryPreservesMissingValueFormatting() {
    var summary = outputSummary()
    summary.initialized = false
    summary.duration = nil
    summary.thetaDeg = nil
    summary.sigmaPos = nil
    summary.sigmaThetaDeg = nil
    summary.maxSmootherLag = nil
    summary.smootherSnaps = [:]
    summary.maxSnapDistance = nil
    summary.independentRMS = nil
    summary.independentCount = 0
    let report = ReplayReport(summary: summary, controlPoints: [], samples: [])
    let expected = """
        Records: 12 (ignored by the filter: 2, unknown lines skipped: 3), context version 1
        AR session resets: 2, duration:  s
        Final state: filter not initialized
        Largest smoother lag: -
        Overlay snaps: none
        Independent error RMS: - (needs a check point or at least three calibration points in one AR session)

        Control points (metres; fit_residual is not an independent accuracy):
        (no control taps)

        """
    #expect(ReplayOutput.text(report) == expected)
}
