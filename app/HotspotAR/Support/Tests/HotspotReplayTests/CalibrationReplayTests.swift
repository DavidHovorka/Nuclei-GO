import Foundation
import HotspotCore
import HotspotReplay
import HotspotSupport
import Testing

// Synthetic recordings with a known AR-to-map alignment. Real recordings contain precise locations and are
// never committed, so every test generates its input here.

private let origin = Projection.utm33(lat: 50.1, lon: 14.4)
private let frame = SiteFrame(origin: origin)
private let groundPoints: [String: EN] = [
    "A": EN(e: 0, n: 0), "B": EN(e: 20, n: 0), "C": EN(e: 0, n: 15), "D": EN(e: 18, n: 12)
]
private let site = SitePackage(origin: origin, controlPoints: groundPoints.keys.sorted().map { id in
    ControlPoint(id: id, utm: frame.utm(groundPoints[id]!), sigma: 0.05, kind: .ground)
} + [ControlPoint(id: "T", utm: frame.utm(EN(e: 0, n: 200)), sigma: 1, kind: .distantTarget)])
private let emptyGeoJSON = Data("{\"type\":\"FeatureCollection\",\"features\":[]}".utf8)

/// A tap of ground point `id` on the pose with index `pose`, displaced by `offset` metres in the AR plane.
private struct Tap {
    let id: String
    let pose: Int
    var offset = EN(e: 0, n: 0)
    var range: Double? = nil
}

/// One AR session: the true alignment maps AR plane coordinates to site map coordinates.
private struct Segment {
    let truth: Alignment
    let taps: [Tap]
    var compassErrorDeg = 8.0
    /// Added to every GPS fix: a non-zero value puts the user far from the loaded site.
    var gpsOffset = EN(e: 0, n: 0)
}

private let poseCount = 300
private let poseStep = 0.1

private func userMap(_ index: Int) -> EN {
    let angle = Double(index) * 0.02
    return EN(e: 9 + 8 * cos(angle), n: 7 + 8 * sin(angle))
}

private func records(_ segments: [Segment]) -> [FieldRecord] {
    let geographic = Projection.latLon(origin)
    let convergence = Projection.gridConvergenceDeg(lat: geographic.lat, lon: geographic.lon)
    var result: [FieldRecord] = [.context(version: 1, site: site, geoJSON: emptyGeoJSON)]
    for (number, segment) in segments.enumerated() {
        let start = Double(number) * 100
        result.append(.reset(t: start))
        for index in 0..<poseCount {
            let time = start + poseStep * Double(index + 1)
            let user = segment.truth.toAR(userMap(index))
            result.append(.sensor(.arPose(t: time, x: user.x, y: 1.4, z: -user.y, yaw: 0, tracking: "normal")))
            if index % 10 == 0 {
                let map = userMap(index)
                let position = Projection.latLon(frame.utm(EN(e: map.e + segment.gpsOffset.e, n: map.n + segment.gpsOffset.n)))
                result.append(.sensor(.gps(t: time, lat: position.lat, lon: position.lon, hAcc: 4)))
            }
            if index % 5 == 0 {
                var heading = (convergence - segment.truth.theta * 180 / .pi + segment.compassErrorDeg)
                    .truncatingRemainder(dividingBy: 360)
                if heading < 0 { heading += 360 }
                result.append(.sensor(.heading(t: time, trueDeg: heading, accDeg: 10)))
            }
            for tap in segment.taps where tap.pose == index {
                let ar = segment.truth.toAR(groundPoints[tap.id]!)
                result.append(.sensor(.controlTap(t: time, pointId: tap.id, x: ar.x + tap.offset.e, y: 0,
                                                  z: -(ar.y + tap.offset.n), range: tap.range)))
            }
        }
    }
    return result
}

private func encoded(_ records: [FieldRecord]) throws -> Data {
    try records.reduce(into: Data()) { $0.append(try FieldRecording.line($1)) }
}

private func replay(_ segments: [Segment], checks: Set<String> = []) throws -> ReplayReport {
    let recording = try ReplayRecording.decode(encoded(records(segments)))
    return CalibrationReplay.run(recording, options: ReplayOptions(checkPointIDs: checks))
}

private let firstTruth = Alignment(theta: 0.6, t: EN(e: 3, n: -4))
private let calibration = [
    Tap(id: "A", pose: 50, offset: EN(e: 0.01, n: 0)),
    Tap(id: "B", pose: 100, offset: EN(e: 0, n: -0.01)),
    Tap(id: "C", pose: 150, offset: EN(e: -0.01, n: 0.01))
]

@Test func replayRecoversKnownAlignmentAndCheckPointError() throws {
    let report = try replay([Segment(truth: firstTruth, taps: calibration + [Tap(id: "D", pose: 200)])], checks: ["D"])
    let summary = report.summary
    #expect(summary.initialized)
    #expect(summary.segments == 1)
    let theta = try #require(summary.thetaDeg)
    #expect(abs(theta - 0.6 * 180 / .pi) < 0.2)
    #expect(report.controlPoints.map(\.pointId) == ["A", "B", "C", "D"])
    #expect(report.controlPoints.map(\.role) == [.calibration, .calibration, .calibration, .check])

    let check = report.controlPoints[3]
    #expect(check.fitResidual == nil)
    #expect(try #require(check.errorBefore) < 0.05)
    #expect(try #require(check.sigmaBefore) > 0)
    #expect(try #require(check.markerError) < 0.05)
    for point in report.controlPoints.prefix(3) {
        #expect(try #require(point.fitResidual) < 0.05)
        #expect(try #require(point.markerError) < 0.05)
        #expect(try #require(point.shownError) < 0.05)
        #expect(try #require(point.leaveOneOut) < 0.05)
    }
    #expect(summary.independentCount == 4)
    #expect(try #require(summary.independentRMS) < 0.05)

    let last = try #require(report.samples.last)
    let truthPosition = userMap(poseCount - 1)
    let east = try #require(last.east)
    let north = try #require(last.north)
    #expect(hypot(east - truthPosition.e, north - truthPosition.n) < 0.05)
    #expect(try #require(last.sigmaPos) < 1)
}

@Test func withheldCheckPointMeasuresKnownTapDisplacement() throws {
    let shifted = Tap(id: "D", pose: 200, offset: EN(e: 0.3, n: -0.4))
    let report = try replay([Segment(truth: firstTruth, taps: calibration + [shifted])], checks: ["D"])
    let check = try #require(report.controlPoints.last)
    #expect(check.role == .check)
    let errorBefore = try #require(check.errorBefore)
    let markerError = try #require(check.markerError)
    #expect(abs(errorBefore - 0.5) < 0.05)
    #expect(abs(markerError - 0.5) < 0.05)
}

@Test func calibratingWithDisplacedTapShowsInLeaveOneOut() throws {
    let taps = calibration + [Tap(id: "D", pose: 200, offset: EN(e: 0.3, n: -0.4))]
    let report = try replay([Segment(truth: firstTruth, taps: taps)])
    let displaced = try #require(report.controlPoints.last)
    #expect(displaced.role == .calibration)
    let errorBefore = try #require(displaced.errorBefore)
    let leaveOneOut = try #require(displaced.leaveOneOut)
    #expect(abs(errorBefore - 0.5) < 0.05)
    #expect(abs(leaveOneOut - 0.5) < 0.05)
    // The fit absorbs part of the displacement, so the fit residual understates the real error.
    #expect(try #require(displaced.fitResidual) < 0.45)
}

@Test func firstRigidFitResetsSmootherLikeTheApp() throws {
    let report = try replay([Segment(truth: firstTruth, taps: Array(calibration.prefix(2)))])
    let index = try #require(report.samples.lastIndex { $0.event == "controlPoint" })
    let nextPose = try #require(report.samples[(index + 1)...].first { $0.event == "pose" })
    #expect(try #require(nextPose.smootherLag) < 1e-6)
    #expect(report.summary.maxSmootherLag != nil)
}

@Test func tapWithoutAcceptedFitKeepsTheSmoother() throws {
    // One ground tap cannot fix the rotation, so it is retained without a fit. The overlay must not snap to the
    // current GPS alignment as if a first fit had been made.
    let report = try replay([Segment(truth: firstTruth, taps: [Tap(id: "A", pose: 150)])])
    #expect(report.controlPoints.count == 1)
    #expect(report.summary.initialized)
    #expect(report.summary.smootherSnaps == ["initial": 1])
}

@Test func subsequentRefitPreservesSmootherAndSettlesLikeTheApp() throws {
    let taps = Array(calibration.prefix(2)) + [Tap(id: "C", pose: 150, offset: EN(e: 0.4, n: -0.3))]
    let report = try replay([Segment(truth: firstTruth, taps: taps)])
    let index = try #require(report.samples.lastIndex { $0.event == "controlPoint" })
    let nextPose = try #require(report.samples[(index + 1)...].first { $0.event == "pose" })
    #expect(try #require(nextPose.smootherLag) > 0.01)
    #expect(try #require(report.samples.last?.smootherLag) < 0.001)
}

@Test func leaveOneOutDownweightsFarSamplesLikeLiveCalibration() throws {
    func errorAtA(range: Double?) throws -> Double {
        let taps = [Tap(id: "A", pose: 50), Tap(id: "B", pose: 100),
                    Tap(id: "C", pose: 150, offset: EN(e: 2, n: 0), range: range), Tap(id: "D", pose: 200)]
        let report = try replay([Segment(truth: firstTruth, taps: taps)])
        return try #require(report.controlPoints.first { $0.pointId == "A" }?.leaveOneOut)
    }
    let legacy = try errorAtA(range: nil)
    let close = try errorAtA(range: 5)
    let far = try errorAtA(range: 15)
    #expect(abs(legacy - close) < 1e-12)
    #expect(far < close)
}

@Test func segmentsAreEvaluatedInTheirOwnARFrame() throws {
    let secondTruth = Alignment(theta: -2.1, t: EN(e: -7, n: 12))
    let report = try replay([
        Segment(truth: firstTruth, taps: calibration + [Tap(id: "D", pose: 200)]),
        Segment(truth: secondTruth, taps: [Tap(id: "B", pose: 40), Tap(id: "D", pose: 90), Tap(id: "A", pose: 140),
                                           Tap(id: "C", pose: 220)], compassErrorDeg: -12)
    ], checks: ["C"])
    #expect(report.summary.segments == 2)
    #expect(report.controlPoints.map(\.segment) == [1, 1, 1, 1, 2, 2, 2, 2])
    let theta = try #require(report.summary.thetaDeg)
    #expect(abs(theta + 2.1 * 180 / .pi) < 0.2)
    for point in report.controlPoints {
        #expect(try #require(point.markerError) < 0.05)
    }
    // C is withheld in both AR sessions, so each session has its own independent check of C.
    let checks = report.controlPoints.filter { $0.role == .check }
    #expect(checks.map(\.pointId) == ["C", "C"])
    #expect(checks.map(\.segment) == [1, 2])
    for check in checks {
        #expect(try #require(check.errorBefore) < 0.05)
    }
    #expect(report.samples.filter { $0.event == "reset" }.count == 2)
}

@Test func replayUsesTheSameFilterAsTheApp() throws {
    let input = records([Segment(truth: firstTruth, taps: calibration)])
    let report = CalibrationReplay.run(try ReplayRecording.decode(encoded(input)))
    var session = FieldAlignmentSession(site: site)
    var ignored = 0
    for record in input.dropFirst() {
        if session.apply(record) == .ignored { ignored += 1 }
    }
    #expect(report.summary.thetaDeg == session.filter.alignment.theta * 180 / .pi)
    #expect(report.summary.sigmaPos == session.filter.sigmaPos)
    #expect(report.summary.ignoredRecords == ignored)
    #expect(report.summary.records == input.count - 1)
}

@Test func decodingIgnoresUnknownFieldsAndRecordKinds() throws {
    let input = records([Segment(truth: firstTruth, taps: calibration)])
    let plain = try encoded(input)
    var text = String(decoding: plain, as: UTF8.self)
        .replacingOccurrences(of: "\"geoJSON\":", with: "\"layers\":[{\"id\":\"dose\"}],\"geoJSON\":")
        .replacingOccurrences(of: "\"hAcc\":", with: "\"vAcc\":3,\"hAcc\":")
    text += "{\"layerSnapshot\":{\"t\":99,\"hash\":\"abc\"}}\r\n\n"
    let tolerant = try ReplayRecording.decode(Data(text.utf8))
    let reference = try ReplayRecording.decode(plain)
    #expect(tolerant.skippedLines == 1)
    #expect(tolerant.records.count == reference.records.count)
    let first = CalibrationReplay.run(tolerant)
    let second = CalibrationReplay.run(reference)
    #expect(first.summary.thetaDeg == second.summary.thetaDeg)
    #expect(first.controlPoints == second.controlPoints)
}

@Test func decodingRejectsMissingContextAndGarbage() throws {
    let input = records([Segment(truth: firstTruth, taps: [])])
    #expect(throws: ReplayInputError.missingContext) { try ReplayRecording.decode(encoded(Array(input.dropFirst()))) }
    #expect(throws: ReplayInputError.missingContext) { try ReplayRecording.decode(Data()) }
    var broken = try encoded(Array(input.prefix(3)))
    broken.append(Data("not json\n".utf8))
    #expect(throws: ReplayInputError.malformedLine(4)) { try ReplayRecording.decode(broken) }
}

@Test func csvAndTextOutputsListEveryRow() throws {
    let report = try replay([Segment(truth: firstTruth, taps: calibration + [Tap(id: "D", pose: 200)])], checks: ["D"])
    let series = ReplayOutput.timeSeriesCSV(report.samples).split(separator: "\n")
    #expect(series.first.map(String.init) == ReplayOutput.timeSeriesHeader)
    #expect(series.count == report.samples.count + 1)
    #expect(series.allSatisfy { $0.split(separator: ",", omittingEmptySubsequences: false).count == 16 })
    let points = ReplayOutput.controlPointCSV(report.controlPoints).split(separator: "\n")
    #expect(points.count == 5)
    #expect(points.last?.hasPrefix("D,1,") == true)
    #expect(points.last?.contains(",check,") == true)
    let text = ReplayOutput.text(report)
    #expect(text.contains("Independent error RMS"))
    #expect(text.split(separator: "\n").filter { $0.hasPrefix("D ") }.count == 1)
    let json = try JSONDecoder().decode(ReplayReport.self, from: ReplayOutput.json(report))
    #expect(json.controlPoints == report.controlPoints)
    #expect(json.samples.count == report.samples.count)
}

@Test func sampleIntervalThinsOnlyPoseRows() throws {
    let input = try ReplayRecording.decode(encoded(records([Segment(truth: firstTruth, taps: calibration)])))
    let all = CalibrationReplay.run(input)
    let thinned = CalibrationReplay.run(input, options: ReplayOptions(sampleInterval: 0.95))
    let poses = thinned.samples.filter { $0.event == "pose" }.count
    #expect(poses >= 29 && poses <= 31)
    #expect(all.samples.filter { $0.event != "pose" }.count == thinned.samples.filter { $0.event != "pose" }.count)
}

@Test func commandLineParsing() throws {
    let command = try ReplayCommand.parse(["rec.jsonl", "--check", "C", "--check", "D", "--interval", "0.5",
                                           "--csv", "out", "--json", "-"])
    #expect(command == ReplayCommand(input: "rec.jsonl", checkPointIDs: ["C", "D"], sampleInterval: 0.5,
                                     csvDirectory: "out", jsonPath: "-"))
    #expect(command.options.checkPointIDs == ["C", "D"])
    #expect(throws: ReplayCommand.ParseError.help) { try ReplayCommand.parse(["--help"]) }
    for invalid in [[], ["a", "b"], ["a", "--interval", "-1"], ["a", "--check"], ["a", "--bogus"]] {
        #expect(throws: ReplayCommand.ParseError.self) { try ReplayCommand.parse(invalid) }
    }
}

@Test func correctlyPlacedSiteInitializesWithoutLag() throws {
    let report = try replay([Segment(truth: firstTruth, taps: [])])
    #expect(report.summary.initialized)
    #expect(report.summary.smootherSnaps == ["initial": 1])
    #expect(report.summary.maxSnapDistance == nil)
    #expect(try #require(report.summary.maxSmootherLag) < 30)
}

@Test func siteFarFromGPSSnapsInsteadOfReportingLag() throws {
    // Synthetic stand-in for a site package loaded tens of kilometres from where the iPad is.
    let far = EN(e: 31_000, n: -31_500)
    // An AR reset preserves map position. Keep both sessions at the same distant location instead
    // of simulating an unrelated GPS teleport after the reset.
    let report = try replay([Segment(truth: firstTruth, taps: [], gpsOffset: far),
                             Segment(truth: firstTruth, taps: [], gpsOffset: far)])
    #expect(report.summary.segments == 2)
    #expect(report.summary.smootherSnaps == ["initial": 2])
    #expect(try #require(report.summary.maxSmootherLag) < 30)
    let gpsRows = report.samples.filter { $0.event == "gps" }
    #expect(gpsRows.allSatisfy { ($0.smootherLag ?? 0) < 30 })
    let secondStart = try #require(report.samples.first { $0.segment == 2 && $0.snap == "initial" })
    let east = try #require(secondStart.east)
    let north = try #require(secondStart.north)
    #expect(hypot(east, north) > 40_000)
}

@Test func withheldCheckPointAlsoWithholdsItsBearing() throws {
    let origin = Projection.utm33(lat: 49, lon: 15)
    let site = SitePackage(origin: origin, controlPoints: [
        ControlPoint(id: "check", utm: UTM33(easting: origin.easting, northing: origin.northing + 60),
                     sigma: 0.2, kind: .ground)
    ])
    let input: [FieldRecord] = [
        .context(version: 1, site: site, geoJSON: emptyGeoJSON),
        .sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")),
        .sensor(.gps(t: 1, lat: 49, lon: 15, hAcc: 4)),
        .sensor(.heading(t: 1, trueDeg: 360, accDeg: 10)),
        .bearing(t: 1, pointId: "check", azimuthAR: .pi / 2 + 0.1),
        .sensor(.controlTap(t: 1, pointId: "check", x: 0, y: 0, z: -60))
    ]
    let recording = try ReplayRecording.decode(encoded(input))
    let report = CalibrationReplay.run(recording, options: ReplayOptions(checkPointIDs: ["check"]))
    var independent = FieldAlignmentSession(site: site)
    for record in input.prefix(4) { independent.apply(record) }
    #expect(report.summary.thetaDeg == independent.filter.alignment.theta * 180 / .pi)
    #expect(report.summary.sigmaPos == independent.filter.sigmaPos)
    #expect(report.summary.sigmaThetaDeg == independent.filter.sigmaTheta * 180 / .pi)
    #expect(report.summary.ignoredRecords == 2)
    #expect(!report.samples.contains { $0.event == "bearing" })
    // GPS and compass initialization alone cannot produce a check point accuracy figure.
    #expect(report.controlPoints.isEmpty)
    #expect(report.summary.independentCount == 0)
    // Without a check designation the same valid sighting really changes the alignment.
    var calibrated = independent
    #expect(calibrated.apply(input[4]) == .bearing)
    #expect(abs(calibrated.filter.alignment.theta - independent.filter.alignment.theta) > 0.01)
}

@Test func reservedCheckPointsAutomaticallyReportIndependentErrorsFromRecordings() throws {
    let origin = UTM33(easting: 500000, northing: 5500000)
    let locations: [(String, Double, Double)] = [("A", 0, 0), ("B", 20, 0), ("CHECK-D", 10, 10)]
    let points: [ControlPoint] = locations.map { id, east, north in
        ControlPoint(id: id, utm: UTM33(easting: origin.easting + east, northing: origin.northing + north),
                     sigma: 0.1, kind: .ground)
    }
    let site = SitePackage(origin: origin, controlPoints: points)
    let input: [FieldRecord] = [
        .context(version: 1, site: site, geoJSON: emptyGeoJSON),
        .sensor(.arPose(t: 1, x: 0, y: 1.5, z: 0, yaw: 0, tracking: "normal")),
        .bearing(t: 1, pointId: "CHECK-D", azimuthAR: 0),
        .sensor(.controlTap(t: 1, pointId: "CHECK-D", x: 100, y: 0, z: -100)),
        .sensor(.controlTap(t: 1, pointId: "A", x: 0, y: 0, z: 0)),
        .sensor(.controlTap(t: 1, pointId: "B", x: 20, y: 0, z: 0)),
        .sensor(.arPose(t: 2, x: 4, y: 1.5, z: 0, yaw: 0, tracking: "normal")),
        .sensor(.controlTap(t: 2, pointId: "CHECK-D", x: 10.3, y: 0, z: -10.4)),
        .bearing(t: 2, pointId: "CHECK-D", azimuthAR: 0),
        .sensor(.arPose(t: 3, x: 6, y: 1.5, z: 0, yaw: 0, tracking: "normal")),
        .sensor(.controlTap(t: 3, pointId: "CHECK-D", x: 11, y: 0, z: -10))
    ]
    let recording = try ReplayRecording.decode(encoded(input))
    let report = CalibrationReplay.run(recording)
    #expect(report.controlPoints.map(\.role) == [.calibration, .calibration, .check, .check])
    let checks = report.controlPoints.filter { $0.role == .check }
    let firstError = try #require(checks[0].errorBefore)
    let secondError = try #require(checks[1].errorBefore)
    #expect(abs(firstError - 0.5) < 1e-8)
    #expect(abs(secondError - 1) < 1e-8)
    #expect(checks.allSatisfy { $0.fitResidual == nil && $0.leaveOneOut == nil })
    #expect(report.summary.independentCount == 2)
    let rms = try #require(report.summary.independentRMS)
    #expect(abs(rms - sqrt(0.625)) < 1e-8)
    #expect(!report.samples.contains { $0.event == "bearing" })
    #expect(ReplayOutput.text(report).contains("Independent error RMS: 0.791 m over 2 value(s)"))
    var session = FieldAlignmentSession(site: site)
    for record in input { session.apply(record) }
    #expect(session.sampledPointCount == 2)
    #expect(session.checkPointVerifications.count == 2)
    #expect(report.summary.thetaDeg == session.filter.alignment.theta * 180 / .pi)
    #expect(report.summary.sigmaPos == session.filter.sigmaPos)
}
