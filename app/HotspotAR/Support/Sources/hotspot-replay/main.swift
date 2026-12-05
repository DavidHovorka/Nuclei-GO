import Foundation
import HotspotReplay

private func fail(_ message: String, code: Int32) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(code)
}

let command: ReplayCommand
do {
    command = try ReplayCommand.parse(Array(CommandLine.arguments.dropFirst()))
} catch ReplayCommand.ParseError.help {
    print(ReplayCommand.usage)
    exit(0)
} catch {
    fail(String(describing: error), code: 2)
}

do {
    let data = try Data(contentsOf: URL(fileURLWithPath: command.input))
    let recording = try ReplayRecording.decode(data)
    let site = Set(recording.site.controlPoints.filter { $0.kind == .ground }.map(\.id))
    for id in command.checkPointIDs where !site.contains(id) {
        fail("Unknown ground point \(id). Known points: \(site.sorted().joined(separator: ", "))", code: 2)
    }
    let report = CalibrationReplay.run(recording, options: command.options)
    if let directory = command.csvDirectory {
        let url = URL(fileURLWithPath: directory, isDirectory: true)
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        try Data(ReplayOutput.timeSeriesCSV(report.samples).utf8).write(to: url.appendingPathComponent("timeseries.csv"))
        try Data(ReplayOutput.controlPointCSV(report.controlPoints).utf8)
            .write(to: url.appendingPathComponent("control-points.csv"))
    }
    let summary = Data(ReplayOutput.text(report).utf8)
    if let path = command.jsonPath {
        let json = try ReplayOutput.json(report)
        if path == "-" {
            FileHandle.standardOutput.write(json)
            FileHandle.standardError.write(summary)
            exit(0)
        }
        try json.write(to: URL(fileURLWithPath: path))
    }
    FileHandle.standardOutput.write(summary)
} catch {
    fail("hotspot-replay: \(error)", code: 1)
}
