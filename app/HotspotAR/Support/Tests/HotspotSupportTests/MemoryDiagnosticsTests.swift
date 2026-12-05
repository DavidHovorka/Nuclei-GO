import Foundation
import Testing
@testable import HotspotSupport

@Test func processMemoryUsageReadsPositiveFootprint() throws {
    let usage = try #require(ProcessMemoryUsage.current())
    #expect(usage.physFootprintBytes > 0)
    #expect(usage.residentBytes > 0)
}

@Test func memoryFootprintEventFormatsFieldsAndUnavailableFallback() {
    let counts = MemoryFootprintCounts(
        layers: 6,
        rasters: 2,
        rasterPNGBytes: 1_500_000,
        rkEntities: 240,
        rkTextures: 2,
        rkWarningMeshes: 6,
        rkMarkers: 4,
        thermalState: 1
    )
    let usage = ProcessMemoryUsage(physFootprintBytes: 262_144_000, residentBytes: 314_572_800)
    let populated = MemoryFootprintEvent(trigger: .periodic, memory: usage, counts: counts).fields
    #expect(populated["trigger"] == "periodic")
    #expect(populated["phys_footprint_bytes"] == "262144000")
    #expect(populated["phys_footprint_mib"] == "250.0")
    #expect(populated["resident_bytes"] == "314572800")
    #expect(populated["thermal_state"] == "1")
    #expect(populated["layers"] == "6")
    #expect(populated["rasters"] == "2")
    #expect(populated["raster_png_bytes"] == "1500000")
    #expect(populated["rk_entities"] == "240")
    #expect(populated["rk_textures"] == "2")
    #expect(populated["rk_warning_meshes"] == "6")
    #expect(populated["rk_markers"] == "4")
    #expect(!populated.keys.contains { $0.hasPrefix("count_") })

    let missing = MemoryFootprintEvent(trigger: .memoryWarning, memory: nil, counts: counts).fields
    #expect(missing["trigger"] == "memory_warning")
    #expect(missing["phys_footprint_bytes"] == "unavailable")
    #expect(missing["phys_footprint_mib"] == "unavailable")
    #expect(missing["resident_bytes"] == "unavailable")
}

@Test func memorySamplingScheduleRespectsIntervalAndMemoryWarnings() {
    var schedule = MemorySamplingSchedule(interval: 30)
    #expect(schedule.shouldRecord(at: .nan) == false)
    #expect(schedule.shouldRecord(at: 100) == true)
    #expect(schedule.nextDelay(at: 100) == 30)
    #expect(schedule.shouldRecord(at: 110) == false)
    #expect(schedule.nextDelay(at: 110) == 20)
    // Forced memory_warning samples always record without shifting the periodic cadence.
    #expect(schedule.shouldRecord(at: 115, force: true) == true)
    #expect(schedule.lastSampleTime == 100)
    #expect(schedule.shouldRecord(at: 129.9) == false)
    #expect(schedule.shouldRecord(at: 130) == true)
    #expect(schedule.lastSampleTime == 130)
    schedule.reset()
    #expect(schedule.lastSampleTime == nil)
    #expect(schedule.shouldRecord(at: 131) == true)
}

/// Every collection `FieldModel.memoryCollectionCounts()` logs, with large values so the size budget is pessimistic.
private let productionCollectionCounts: [String: Int] = [
    "ar_anchors": 4096,
    "ar_plane_anchors": 4096,
    "rk_scene_anchors": 4096,
    "nearby_cache_entries": 4096,
    "nearby_cache_candidates": 65_536,
    "nearby_matches": 4096,
    "control_point_details": 4096,
    "control_point_png_bytes": 99_999_999,
    "site_points": 4096,
    "alignment_samples": 4096,
    "pending_bearings": 4096,
    "diagnostics_pending": 65_536,
    "recording_bytes": 999_999_999,
    "media_events_pending": 16,
    "media_events_dropped": 999_999,
    "media_snapshots_pending": 1,
    "media_snapshots_dropped": 999_999,
    "media_clip_buffering": 1,
    "media_clip_exporting": 1
]

@Test func hourlyMemoryFootprintLogVolumeStaysWellWithinCap() throws {
    let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: directory) }
    let log = DiagnosticsLog(directory: directory)
    log.startRun(event: "app_launch")
    let usage = ProcessMemoryUsage(physFootprintBytes: 512_000_000, residentBytes: 640_000_000)
    let counts = MemoryFootprintCounts(
        layers: 24,
        rasters: 8,
        rasterPNGBytes: 12_582_912,
        rkEntities: 2500,
        rkTextures: 8,
        rkWarningMeshes: 24,
        rkMarkers: 12,
        thermalState: 2,
        collections: productionCollectionCounts
    )
    let fields = MemoryFootprintEvent(trigger: .periodic, memory: usage, counts: counts).fields
    #expect(fields.count >= productionCollectionCounts.count)
    // 120 samples = 1 hour at 30 s cadence.
    for _ in 0..<120 {
        log.record(MemoryFootprintEvent.eventName, fields)
    }
    log.flush()
    let files = try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
    let file = try #require(files.first)
    let data = try Data(contentsOf: file)
    let text = String(decoding: data, as: UTF8.self)
    let lines = text.split(separator: "\n")
    #expect(lines.count == 121)
    #expect(!text.contains("\"log_limit\""))
    // 1 hour of samples including media backpressure stays under 160 KiB (7.82% of a 2 MiB segment).
    #expect(data.count < 160 * 1024)
    #expect(fields.count <= 64)
    let sampleLine = try #require(lines.last)
    let row = try #require(JSONSerialization.jsonObject(with: Data(sampleLine.utf8)) as? [String: Any])
    #expect(row["event"] as? String == "memory_footprint")
    let loggedFields = try #require(row["fields"] as? [String: String])
    #expect(loggedFields["phys_footprint_bytes"] == "512000000")
    #expect(loggedFields["rk_entities"] == "2500")
    #expect(loggedFields["count_recording_bytes"] == "999999999")
}

@Test func collectionCountsAreLoggedWithAPrefix() {
    let counts = MemoryFootprintCounts(layers: 1, rasters: 0, rasterPNGBytes: 0, rkEntities: 5, rkTextures: 0,
                                       rkWarningMeshes: 0, rkMarkers: 2, thermalState: 0,
                                       collections: ["ar_anchors": 12, "nearby_cache_entries": 3])
    let fields = MemoryFootprintEvent(trigger: .periodic, memory: nil, counts: counts).fields
    #expect(fields["count_ar_anchors"] == "12")
    #expect(fields["count_nearby_cache_entries"] == "3")
    #expect(fields["layers"] == "1")
}
