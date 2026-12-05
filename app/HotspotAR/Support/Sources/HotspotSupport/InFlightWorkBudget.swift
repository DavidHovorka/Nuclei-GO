import Foundation

/// Bounds retained asynchronous work before a task, image or queue entry is created.
/// A permit covers the entire operation, including callbacks and disk writes. Owners must not reset
/// the budget at session boundaries while old operations can still finish.
public final class InFlightWorkBudget: @unchecked Sendable {
    private let lock = NSLock()
    private let maximumCount: Int
    private var pending = 0
    private var dropped = 0

    public init(maximumCount: Int) {
        self.maximumCount = max(1, maximumCount)
    }

    /// Drops excess work immediately instead of retaining it in a waiting queue.
    public func acquire() -> Bool {
        lock.withLock {
            guard pending < maximumCount else {
                if dropped < Int.max { dropped += 1 }
                return false
            }
            pending += 1
            return true
        }
    }

    public func release() {
        lock.withLock {
            precondition(pending > 0, "Work permit released without acquisition")
            pending -= 1
        }
    }

    public var counts: (pending: Int, dropped: Int) {
        lock.withLock { (pending, dropped) }
    }
}
