import Dispatch
import Testing
@testable import HotspotSupport

@Test func stalledSnapshotDropsRequestsUntilItsWriteFinishes() {
    let budget = InFlightWorkBudget(maximumCount: 1)
    #expect(budget.acquire())
    // A slow snapshot/write spanning many policy intervals must keep only one full-resolution image.
    for _ in 0..<10_000 { #expect(!budget.acquire()) }
    #expect(budget.counts.pending == 1)
    #expect(budget.counts.dropped == 10_000)
    budget.release()
    #expect(budget.counts.pending == 0)
    #expect(budget.acquire())
    budget.release()
}

@Test func concurrentEventBurstCannotExceedItsBudget() {
    let budget = InFlightWorkBudget(maximumCount: 16)
    // Hold every accepted permit until the entire burst finishes, simulating a stalled main actor.
    DispatchQueue.concurrentPerform(iterations: 10_000) { _ in
        _ = budget.acquire()
    }
    #expect(budget.counts.pending == 16)
    #expect(budget.counts.dropped == 9984)
    for _ in 0..<16 { budget.release() }
    #expect(budget.counts.pending == 0)
    #expect(budget.acquire())
    budget.release()
}

@Test func failedOrCompletedWorkReturnsItsPermit() {
    let budget = InFlightWorkBudget(maximumCount: 1)
    func operation(fails: Bool) {
        guard budget.acquire() else { return }
        defer { budget.release() }
        if fails { return }
    }
    operation(fails: true)
    #expect(budget.counts.pending == 0)
    operation(fails: false)
    #expect(budget.counts.pending == 0)
    #expect(budget.counts.dropped == 0)
}
