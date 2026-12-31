// swift-tools-version: 6.0
// Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
import Foundation
import PackageDescription

let swift5Mode: [SwiftSetting] = [.swiftLanguageMode(.v5)]

let cltFrameworks = "/Library/Developer/CommandLineTools/Library/Developer/Frameworks"
let cltUsrLib = "/Library/Developer/CommandLineTools/Library/Developer/usr/lib"
let hasCLTTesting = FileManager.default.fileExists(atPath: cltFrameworks + "/Testing.framework")

let testSwiftSettings: [SwiftSetting] = swift5Mode + (
    hasCLTTesting
        ? [.unsafeFlags(["-F", cltFrameworks, "-Xfrontend", "-disable-cross-import-overlays"])]
        : []
)
let testLinkerSettings: [LinkerSetting] = hasCLTTesting
    ? [.unsafeFlags([
        "-F", cltFrameworks,
        "-Xlinker", "-rpath", "-Xlinker", cltFrameworks,
        "-Xlinker", "-rpath", "-Xlinker", cltUsrLib,
    ])]
    : []

let package = Package(
    name: "MiniSkydive",
    platforms: [.macOS(.v14)],
    products: [
        .library(name: "MiniSkydiveKit", targets: ["MiniSkydiveKit"]),
        .executable(name: "MiniSkydiveApp", targets: ["MiniSkydiveApp"]),
    ],
    targets: [
        .target(name: "ObjCGuard"),
        .target(
            name: "MiniSkydiveKit",
            dependencies: ["ObjCGuard"],
            swiftSettings: swift5Mode
        ),
        .executableTarget(
            name: "MiniSkydiveApp",
            dependencies: ["MiniSkydiveKit"],
            swiftSettings: swift5Mode
        ),
        .testTarget(
            name: "MiniSkydiveTests",
            dependencies: ["MiniSkydiveApp", "MiniSkydiveKit", "ObjCGuard"],
            swiftSettings: testSwiftSettings,
            linkerSettings: testLinkerSettings
        ),
    ]
)
