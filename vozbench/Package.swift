// swift-tools-version: 6.2
import PackageDescription
let package = Package(
  name: "vozbench", platforms: [.macOS(.v15)],
  dependencies: [.package(path: "../core")],
  targets: [.executableTarget(name: "vozbench", dependencies: [.product(name: "Voz", package: "core")])]
)
