import Testing
@testable import HotspotSupport

@Test func gpsWarmUpStartsWithAFreshFixRatherThanPermissionOrCachedLocation() {
    var preparation = GPSPreparation()
    preparation.setAccess(.precise)
    #expect(preparation.snapshot(at: 100).phase == .waitingForFix)
    preparation.receiveFix(accuracy: 5, timestamp: 90, now: 100)
    #expect(preparation.snapshot(at: 100).phase == .waitingForFix)
    preparation.receiveFix(accuracy: 5.2, timestamp: 99, now: 100)
    #expect(preparation.snapshot(at: 100) == .init(phase: .warmingUp(remainingSeconds: 20), accuracy: 6))
    #expect(preparation.snapshot(at: 101.1).phase == .warmingUp(remainingSeconds: 19))
}

@Test func gpsWarmUpNeedsTwentySecondsAndDoesNotClaimAccuracyForAWeakFix() {
    for accuracy in [5.0, 10.0, 10.1, 1000.0] {
        var preparation = GPSPreparation()
        preparation.setAccess(.precise)
        for time in 0..<20 {
            preparation.receiveFix(accuracy: accuracy, timestamp: Double(time), now: Double(time))
        }
        #expect(preparation.snapshot(at: 19.9).phase == .warmingUp(remainingSeconds: 1))
        #expect(preparation.snapshot(at: 20).phase == (accuracy <= 10 ? .settled : .poorAccuracy))
        preparation.receiveFix(accuracy: 4, timestamp: 21, now: 21)
        #expect(preparation.snapshot(at: 21).phase == .settled)
    }
}

@Test func gpsWarmUpRestartsAfterSignalLossEvenWithoutATimerTick() {
    var preparation = GPSPreparation()
    preparation.setAccess(.precise)
    for time in 0...20 {
        preparation.receiveFix(accuracy: 5, timestamp: Double(time), now: Double(time))
    }
    #expect(preparation.snapshot(at: 20).phase == .settled)
    #expect(preparation.snapshot(at: 23.1).phase == .waitingForFix)
    preparation.receiveFix(accuracy: 5, timestamp: 30, now: 30)
    #expect(preparation.snapshot(at: 30).phase == .warmingUp(remainingSeconds: 20))
    preparation.receiveFix(accuracy: 5, timestamp: 60, now: 60)
    #expect(preparation.snapshot(at: 60).phase == .warmingUp(remainingSeconds: 20))
}

@Test func gpsWarmUpDoesNotAdvanceWithoutPrecisePermissionAndResetsAfterStop() {
    let blocked: [(GPSPreparation.Access, GPSPreparation.Phase)] = [
        (.inactive, .inactive), (.waitingForPermission, .waitingForPermission),
        (.denied, .denied), (.reducedAccuracy, .reducedAccuracy)
    ]
    for (access, phase) in blocked {
        var preparation = GPSPreparation()
        preparation.setAccess(.precise)
        preparation.receiveFix(accuracy: 5, timestamp: 0, now: 0)
        preparation.setAccess(access)
        preparation.receiveFix(accuracy: 5, timestamp: 20, now: 20)
        #expect(preparation.snapshot(at: 20) == .init(phase: phase))
        preparation.setAccess(.precise)
        #expect(preparation.snapshot(at: 21).phase == .waitingForFix)
        preparation.receiveFix(accuracy: 5, timestamp: 21, now: 21)
        #expect(preparation.snapshot(at: 21).phase == .warmingUp(remainingSeconds: 20))
    }
}

@Test func gpsWarmUpRejectsInvalidFutureAndOutOfOrderFixes() {
    var preparation = GPSPreparation()
    preparation.setAccess(.precise)
    for accuracy in [Double.nan, .infinity, 0, -1] {
        preparation.receiveFix(accuracy: accuracy, timestamp: 10, now: 10)
    }
    preparation.receiveFix(accuracy: 5, timestamp: .nan, now: 10)
    preparation.receiveFix(accuracy: 5, timestamp: 10, now: .infinity)
    preparation.receiveFix(accuracy: 5, timestamp: 11, now: 10)
    #expect(preparation.snapshot(at: 10).phase == .waitingForFix)
    preparation.receiveFix(accuracy: 5, timestamp: 10, now: 10)
    preparation.receiveFix(accuracy: 100, timestamp: 9, now: 10)
    preparation.receiveFix(accuracy: 100, timestamp: 10, now: 10)
    #expect(preparation.snapshot(at: 10).accuracy == 5)
}
