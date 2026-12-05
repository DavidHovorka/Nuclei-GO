import HotspotCore

public enum BoundaryEnvelope {
    public static func corners(_ points: [EN]) -> [EN] {
        guard let first = points.first else { return [] }
        var minimumEast = first.e
        var maximumEast = first.e
        var minimumNorth = first.n
        var maximumNorth = first.n
        for point in points.dropFirst() {
            minimumEast = min(minimumEast, point.e)
            maximumEast = max(maximumEast, point.e)
            minimumNorth = min(minimumNorth, point.n)
            maximumNorth = max(maximumNorth, point.n)
        }
        return [EN(e: minimumEast, n: minimumNorth), EN(e: maximumEast, n: minimumNorth),
                EN(e: maximumEast, n: maximumNorth), EN(e: minimumEast, n: maximumNorth)]
    }
}
