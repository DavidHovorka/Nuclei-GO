// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "FieldAccuracy",
    platforms: [.iOS(.v17), .macOS(.v13)],
    products: [.library(name: "FieldAccuracyCore", targets: ["FieldAccuracyCore"])],
    targets: [
        .target(name: "FieldAccuracyCore"),
        .testTarget(name: "FieldAccuracyCoreTests", dependencies: ["FieldAccuracyCore"])
    ]
)
