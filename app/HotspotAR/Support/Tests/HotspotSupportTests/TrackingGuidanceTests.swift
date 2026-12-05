import HotspotSupport
import Testing

@Test func normalTrackingNeedsNoGuidance() {
    #expect(TrackingGuidance.text(tracking: "normal", reason: nil) == nil)
    #expect(TrackingGuidance.text(tracking: "normal", reason: "insufficient_features") == nil)
}

@Test func limitedTrackingIsExplainedByItsReason() {
    #expect(TrackingGuidance.text(tracking: "limited", reason: "insufficient_features")
        == "Málo detailů. Posviť na zem a pomalu pohni iPadem.")
    #expect(TrackingGuidance.text(tracking: "limited", reason: "excessive_motion") == TrackingGuidance.excessiveMotionText)
    #expect(TrackingGuidance.text(tracking: "limited", reason: "initializing") == TrackingGuidance.initializingText)
    #expect(TrackingGuidance.text(tracking: "limited", reason: "relocalizing") == TrackingGuidance.relocalizingText)
    #expect(TrackingGuidance.text(tracking: "limited", reason: "unknown") == TrackingGuidance.limitedText)
    #expect(TrackingGuidance.text(tracking: "limited", reason: nil) == TrackingGuidance.limitedText)
    #expect(TrackingGuidance.text(tracking: "limited", reason: "something_new") == TrackingGuidance.limitedText)
}

@Test func unavailableTrackingHasItsOwnText() {
    #expect(TrackingGuidance.text(tracking: "unavailable", reason: nil) == TrackingGuidance.unavailableText)
    #expect(TrackingGuidance.text(tracking: "", reason: "initializing") == TrackingGuidance.unavailableText)
}

@Test func everyTextIsShortCzechAndDistinct() {
    let texts: [String] = TrackingGuidance.Reason.allCases.compactMap {
        TrackingGuidance.text(tracking: "limited", reason: $0.rawValue)
    } + [TrackingGuidance.unavailableText]
    #expect(Set(texts).count == texts.count)
    for text in texts {
        #expect(text.count <= 60)
        #expect(!text.contains("Aim"))
    }
}
