@preconcurrency import Darwin
import Foundation

/// Process memory counters read from the Mach kernel via `task_vm_info`.
/// `physFootprintBytes` matches the Xcode memory gauge and iOS Jetsam accounting.
public struct ProcessMemoryUsage: Equatable, Sendable {
    public let physFootprintBytes: UInt64
    public let residentBytes: UInt64

    public init(physFootprintBytes: UInt64, residentBytes: UInt64) {
        self.physFootprintBytes = physFootprintBytes
        self.residentBytes = residentBytes
    }

    public static func current() -> ProcessMemoryUsage? {
        var info = task_vm_info_data_t()
        let integerSize = MemoryLayout<integer_t>.size
        let totalCount = mach_msg_type_number_t(MemoryLayout<task_vm_info_data_t>.size / integerSize)
        guard let physFootprintOffset = MemoryLayout<task_vm_info_data_t>.offset(of: \.phys_footprint) else {
            return nil
        }
        let minimumCount = mach_msg_type_number_t((physFootprintOffset + MemoryLayout<UInt64>.size) / integerSize)
        var count = totalCount
        let status: kern_return_t = withUnsafeMutablePointer(to: &info) { pointer in
            pointer.withMemoryRebound(to: integer_t.self, capacity: Int(totalCount)) { rebound in
                task_info(mach_task_self_, task_flavor_t(TASK_VM_INFO), rebound, &count)
            }
        }
        guard status == KERN_SUCCESS, count >= minimumCount else { return nil }
        return ProcessMemoryUsage(
            physFootprintBytes: UInt64(info.phys_footprint),
            residentBytes: UInt64(info.resident_size)
        )
    }
}

/// Cheaply available scene and data counts logged alongside process memory.
public struct MemoryFootprintCounts: Equatable, Sendable {
    public let layers: Int
    public let rasters: Int
    public let rasterPNGBytes: Int
    public let rkEntities: Int
    public let rkTextures: Int
    public let rkWarningMeshes: Int
    public let rkMarkers: Int
    public let thermalState: Int
    /// Sizes of the main growing collections (AR anchors, caches, queues), logged as `count_<name>` so memory
    /// growth during a run can be attributed.
    public let collections: [String: Int]

    public init(
        layers: Int,
        rasters: Int,
        rasterPNGBytes: Int,
        rkEntities: Int,
        rkTextures: Int,
        rkWarningMeshes: Int,
        rkMarkers: Int,
        thermalState: Int,
        collections: [String: Int] = [:]
    ) {
        self.layers = layers
        self.rasters = rasters
        self.rasterPNGBytes = rasterPNGBytes
        self.rkEntities = rkEntities
        self.rkTextures = rkTextures
        self.rkWarningMeshes = rkWarningMeshes
        self.rkMarkers = rkMarkers
        self.thermalState = thermalState
        self.collections = collections
    }
}

/// Structured payload for the `memory_footprint` diagnostic JSONL event.
public struct MemoryFootprintEvent: Equatable, Sendable {
    public static let eventName = "memory_footprint"

    public enum Trigger: String, Sendable {
        case periodic
        case memoryWarning = "memory_warning"
    }

    public let trigger: Trigger
    public let memory: ProcessMemoryUsage?
    public let counts: MemoryFootprintCounts

    public init(trigger: Trigger, memory: ProcessMemoryUsage?, counts: MemoryFootprintCounts) {
        self.trigger = trigger
        self.memory = memory
        self.counts = counts
    }

    public var fields: [String: String] {
        let physBytesText: String
        let physMiBText: String
        let residentBytesText: String
        if let memory {
            physBytesText = String(memory.physFootprintBytes)
            let mib: Double = Double(memory.physFootprintBytes) / 1_048_576.0
            physMiBText = String(format: "%.1f", mib)
            residentBytesText = String(memory.residentBytes)
        } else {
            physBytesText = "unavailable"
            physMiBText = "unavailable"
            residentBytesText = "unavailable"
        }
        var fields: [String: String] = [
            "trigger": trigger.rawValue,
            "phys_footprint_bytes": physBytesText,
            "phys_footprint_mib": physMiBText,
            "resident_bytes": residentBytesText,
            "thermal_state": String(counts.thermalState),
            "layers": String(counts.layers),
            "rasters": String(counts.rasters),
            "raster_png_bytes": String(counts.rasterPNGBytes),
            "rk_entities": String(counts.rkEntities),
            "rk_textures": String(counts.rkTextures),
            "rk_warning_meshes": String(counts.rkWarningMeshes),
            "rk_markers": String(counts.rkMarkers)
        ]
        for (name, count) in counts.collections { fields["count_\(name)"] = String(count) }
        return fields
    }
}

/// Enforces the periodic sampling cadence (~30 s) while allowing immediate forced samples on memory warnings.
public struct MemorySamplingSchedule: Equatable, Sendable {
    public static let defaultInterval: TimeInterval = 30
    public let interval: TimeInterval
    public private(set) var lastSampleTime: Double?

    public init(interval: TimeInterval = MemorySamplingSchedule.defaultInterval) {
        self.interval = max(1, interval.isFinite ? interval : MemorySamplingSchedule.defaultInterval)
    }

    /// Returns true when a sample should be recorded at `uptime` (system uptime in seconds).
    /// Forced samples (such as `memory_warning`) are always accepted and do not shift the periodic cadence.
    public mutating func shouldRecord(at uptime: Double, force: Bool = false) -> Bool {
        if force { return true }
        guard uptime.isFinite else { return false }
        if let lastSampleTime {
            let elapsed = uptime - lastSampleTime
            guard elapsed >= interval || elapsed < 0 else { return false }
        }
        lastSampleTime = uptime
        return true
    }

    /// Seconds until the next periodic sample is due.
    public func nextDelay(at uptime: Double) -> TimeInterval {
        guard uptime.isFinite, let lastSampleTime else { return interval }
        let elapsed = uptime - lastSampleTime
        if elapsed < 0 { return interval }
        let remaining = interval - elapsed
        return remaining > 0 ? remaining : interval
    }

    public mutating func reset() {
        lastSampleTime = nil
    }
}
