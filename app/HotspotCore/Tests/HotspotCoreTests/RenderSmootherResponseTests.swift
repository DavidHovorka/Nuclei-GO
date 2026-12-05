import Foundation
import HotspotCore
import Testing

private let user = ARPlanar(x: 0, y: 0)
private let start = Alignment(theta: 0, t: EN(e: 0, n: 0))
/// A GPS correction of the size seen in the field without calibration.
private let corrected = Alignment(theta: 0, t: EN(e: 3.8, n: 0))

private func shownEast(_ smoother: inout RenderSmoother, steps: Int) -> Double {
    var shown = start
    for _ in 0..<steps { shown = smoother.step(target: corrected, userAR: user, dt: 0.1).shown }
    return shown.toMap(user).e
}

/// Issue #72: uncalibrated corrections glide over several seconds instead of stepping.
@Test func approximateResponseGlidesThroughAGPSCorrection() {
    var smoother = RenderSmoother(response: .approximate)
    _ = smoother.step(target: start, userAR: user, dt: 0.1)
    let afterOneSecond = shownEast(&smoother, steps: 10)
    #expect(smoother.lastSnap == nil)
    #expect(afterOneSecond > 0.1)
    #expect(afterOneSecond <= RenderSmoother.Response.approximate.maximumSpeed + 1e-9)
    let settled = shownEast(&smoother, steps: 300)
    #expect(abs(settled - 3.8) < 0.05)
}

@Test func calibratedResponseSettlesQuickly() {
    var smoother = RenderSmoother(response: .calibrated)
    _ = smoother.step(target: start, userAR: user, dt: 0.1)
    #expect(shownEast(&smoother, steps: 10) > 2)
    #expect(abs(shownEast(&smoother, steps: 30) - 3.8) < 0.05)
}

@Test func changingResponseKeepsTheShownAlignment() {
    var smoother = RenderSmoother(response: .calibrated)
    _ = smoother.step(target: start, userAR: user, dt: 0.1)
    smoother.setResponse(.approximate)
    let shown = smoother.step(target: corrected, userAR: user, dt: 0.1).shown
    #expect(smoother.lastSnap == nil)
    #expect(shown.toMap(user).e <= 0.05 + 1e-9)
    // Invalid values are ignored rather than freezing or snapping the overlay.
    smoother.setResponse(RenderSmoother.Response(timeConstant: .nan, maximumAngularSpeedDegrees: -1, maximumSpeed: 0))
    let next = smoother.step(target: corrected, userAR: user, dt: 0.1).shown
    #expect(next.toMap(user).e > shown.toMap(user).e)
    #expect(next.toMap(user).e <= 0.1 + 1e-9)
}
