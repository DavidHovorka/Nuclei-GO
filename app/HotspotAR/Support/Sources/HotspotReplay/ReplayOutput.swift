import Foundation

public enum ReplayOutput {
    public static let timeSeriesHeader = "t,segment,event,tracking,initialized,theta_deg,east_m,north_m,sigma_pos_m,"
        + "sigma_theta_deg,shown_theta_deg,shown_east_m,shown_north_m,smoother_lag_m,snap,snap_distance_m"
    public static let controlPointHeader = "point_id,segment,t,role,error_before_m,sigma_before_m,fit_residual_m,"
        + "marker_error_m,shown_error_m,leave_one_out_m"

    public static func timeSeriesCSV(_ samples: [ReplaySample]) -> String {
        let rows = samples.map { row in
            [number(row.t, 3), String(row.segment), row.event, row.tracking ?? "", row.initialized ? "1" : "0",
             number(row.thetaDeg, 4), number(row.east, 3), number(row.north, 3), number(row.sigmaPos, 3),
             number(row.sigmaThetaDeg, 4), number(row.shownThetaDeg, 4), number(row.shownEast, 3),
             number(row.shownNorth, 3), number(row.smootherLag, 3), row.snap ?? "",
             number(row.snapDistance, 3)].joined(separator: ",")
        }
        return ([timeSeriesHeader] + rows).joined(separator: "\n") + "\n"
    }

    public static func controlPointCSV(_ points: [ControlPointResult]) -> String {
        let rows = points.map { row in
            [field(row.pointId), String(row.segment), number(row.t, 3), row.role.rawValue, number(row.errorBefore, 3),
             number(row.sigmaBefore, 3), number(row.fitResidual, 3), number(row.markerError, 3),
             number(row.shownError, 3), number(row.leaveOneOut, 3)].joined(separator: ",")
        }
        return ([controlPointHeader] + rows).joined(separator: "\n") + "\n"
    }

    public static func json(_ report: ReplayReport) throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        var data = try encoder.encode(report)
        data.append(10)
        return data
    }

    /// Human-readable summary with the control point table.
    public static func text(_ report: ReplayReport) -> String {
        let summary = report.summary
        var lines = [
            "Records: \(summary.records) (ignored by the filter: \(summary.ignoredRecords), "
                + "unknown lines skipped: \(summary.skippedLines)), context version \(summary.contextVersion)",
            "AR session resets: \(summary.segments), duration: \(number(summary.duration, 1)) s",
            "Final state: " + (summary.initialized
                ? "theta \(number(summary.thetaDeg, 2)) deg, sigma position \(number(summary.sigmaPos, 2)) m, "
                    + "sigma theta \(number(summary.sigmaThetaDeg, 2)) deg"
                : "filter not initialized"),
            "Largest smoother lag: \(summary.maxSmootherLag.map { number($0, 2) + " m" } ?? "-")",
            "Overlay snaps: " + (summary.smootherSnaps.isEmpty ? "none"
                : summary.smootherSnaps.sorted { $0.key < $1.key }.map { "\($0.key) \($0.value)" }.joined(separator: ", "))
                + (summary.maxSnapDistance.map { ", largest jump \(number($0, 2)) m (snapped, not lag)" } ?? ""),
            "Independent error RMS: "
                + (summary.independentRMS.map { "\(number($0, 3)) m over \(summary.independentCount) value(s)" }
                    ?? "- (needs a check point or at least three calibration points in one AR session)"),
            "",
            "Control points (metres; fit_residual is not an independent accuracy):"
        ]
        let header = ["point", "seg", "t", "role", "err_before", "sigma_before", "fit_resid", "marker_err",
                      "shown_err", "leave_1_out"]
        let rows = report.controlPoints.map { row in
            [row.pointId, String(row.segment), number(row.t, 2), row.role.rawValue, number(row.errorBefore, 3),
             number(row.sigmaBefore, 3), number(row.fitResidual, 3), number(row.markerError, 3),
             number(row.shownError, 3), number(row.leaveOneOut, 3)]
        }
        if rows.isEmpty {
            lines.append("(no control taps)")
        } else {
            let widths = header.indices.map { column in ([header] + rows).map { $0[column].count }.max() ?? 0 }
            for row in [header] + rows {
                lines.append(zip(row, widths).map { $0.0.padding(toLength: $0.1, withPad: " ", startingAt: 0) }
                    .joined(separator: "  "))
            }
        }
        return lines.joined(separator: "\n") + "\n"
    }

    static func number(_ value: Double?, _ decimals: Int) -> String {
        guard let value, value.isFinite else { return "" }
        return String(format: "%.\(decimals)f", value)
    }

    static func field(_ value: String) -> String {
        guard value.contains(where: { $0 == "," || $0 == "\"" || $0 == "\n" || $0 == "\r" }) else { return value }
        return "\"" + value.replacingOccurrences(of: "\"", with: "\"\"") + "\""
    }
}

/// Command line arguments of `hotspot-replay`.
public struct ReplayCommand: Equatable, Sendable {
    public static let usage = """
        Usage: hotspot-replay <sensors.jsonl> [--check <pointId>]... [--interval <seconds>]
                              [--csv <directory>] [--json <file|->]

        Replays a HotspotAR sensor recording through the app's alignment filter and prints the
        control point accuracy table. --check withholds a ground point from the filter and measures
        its error as an independent check point. --csv writes timeseries.csv and control-points.csv,
        --json writes the full report (use - for standard output). --interval thins pose rows of
        the time series to at most one per interval.
        """

    public var input: String
    public var checkPointIDs: [String] = []
    public var sampleInterval: Double = 0
    public var csvDirectory: String?
    public var jsonPath: String?

    public enum ParseError: Error, Equatable, CustomStringConvertible {
        case help
        case invalid(String)
        public var description: String {
            switch self {
            case .help: ReplayCommand.usage
            case let .invalid(message): message + "\n\n" + ReplayCommand.usage
            }
        }
    }

    public init(input: String, checkPointIDs: [String] = [], sampleInterval: Double = 0,
                csvDirectory: String? = nil, jsonPath: String? = nil) {
        self.input = input
        self.checkPointIDs = checkPointIDs
        self.sampleInterval = sampleInterval
        self.csvDirectory = csvDirectory
        self.jsonPath = jsonPath
    }

    public static func parse(_ arguments: [String]) throws -> ReplayCommand {
        var input: String?
        var command = ReplayCommand(input: "")
        var index = 0
        func value(_ option: String) throws -> String {
            index += 1
            guard index < arguments.count else { throw ParseError.invalid("Missing value for \(option).") }
            return arguments[index]
        }
        while index < arguments.count {
            let argument = arguments[index]
            switch argument {
            case "-h", "--help": throw ParseError.help
            case "--check": command.checkPointIDs.append(try value(argument))
            case "--interval":
                guard let seconds = Double(try value(argument)), seconds.isFinite, seconds >= 0 else {
                    throw ParseError.invalid("--interval needs a non-negative number of seconds.")
                }
                command.sampleInterval = seconds
            case "--csv": command.csvDirectory = try value(argument)
            case "--json": command.jsonPath = try value(argument)
            default:
                guard !argument.hasPrefix("-") || argument == "-", input == nil else {
                    throw ParseError.invalid("Unexpected argument \(argument).")
                }
                input = argument
            }
            index += 1
        }
        guard let input else { throw ParseError.invalid("Missing recording file.") }
        command.input = input
        return command
    }

    public var options: ReplayOptions {
        ReplayOptions(checkPointIDs: Set(checkPointIDs), sampleInterval: sampleInterval)
    }
}
