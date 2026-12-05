// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "HotspotSupport",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [.library(name: "HotspotSupport", targets: ["HotspotSupport"])],
    dependencies: [.package(path: "../../HotspotCore")],
    targets: [
        .target(name: "HotspotSupport", dependencies: ["HotspotCore"]),
        .testTarget(name: "HotspotSupportTests", dependencies: ["HotspotSupport"]),
        .target(name: "HotspotReplay", dependencies: ["HotspotSupport", "HotspotCore"]),
        .executableTarget(name: "hotspot-replay", dependencies: ["HotspotReplay"]),
        .testTarget(name: "HotspotReplayTests", dependencies: ["HotspotReplay", "HotspotSupport", "HotspotCore"])
    ]
)
