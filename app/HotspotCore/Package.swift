// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "HotspotCore",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [.library(name: "HotspotCore", targets: ["HotspotCore"])],
    targets: [
        .target(name: "HotspotCore"),
        .testTarget(name: "HotspotCoreTests", dependencies: ["HotspotCore"], resources: [.copy("Fixtures")])
    ]
)
