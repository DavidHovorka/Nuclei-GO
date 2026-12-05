"""Pull private iPad diagnostics or build an offline report without exposing private fields."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import quote


class PullError(Exception):
    """An operation failed; details stay in the private output directory."""


def devicectl(output, name, arguments):
    """Keep raw command output, including identifiers, out of the terminal."""
    metadata = output / (name + ".json")
    try:
        with (output / (name + ".log")).open("wb") as log:
            result = subprocess.run(
                [
                    "xcrun",
                    "devicectl",
                    "--timeout",
                    "120" if arguments[:2] == ["device", "copy"] else "20",
                    *arguments,
                    "--json-output",
                    str(metadata),
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=130 if arguments[:2] == ["device", "copy"] else 30,
                check=False,
            )
        if result.returncode:
            raise PullError("Device command failed.")
        return json.loads(metadata.read_text(encoding="utf-8"))["result"]
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        raise PullError("Device command did not return usable metadata.") from None


def select_ipad(result):
    """Prefer an available iPad, matching the install script's hardware selection."""
    devices = [d for d in result["devices"] if d.get("hardwareProperties", {}).get("deviceType") == "iPad"]
    devices.sort(key=lambda d: d.get("connectionProperties", {}).get("tunnelState") != "connected")
    for device in devices:
        identifier = device["hardwareProperties"].get("udid") or device.get("identifier")
        if identifier:
            return identifier
    raise PullError("No iPad found. Connect the cable, unlock the iPad and trust this Mac.")


def document_entries(result):
    """Accept common devicectl name keys, rejecting paths outside Documents."""
    entries = set()
    for entry in result["files"]:
        name = entry.get("relativePath") or entry.get("name") or entry.get("fileName")
        if not isinstance(name, str):
            raise PullError("Unsupported container listing. Inspect the saved metadata locally.")
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts:
            raise PullError("Unsafe container listing. No files were copied.")
        parts = path.parts
        if parts and parts[0] == "Documents":
            parts = parts[1:]
        if parts:
            entries.add(parts[0])
    return entries


def summarize(output):
    """Summarize file metadata only; never decode or merge location-bearing JSONL."""
    documents = output / "Documents"
    diagnostics = sorted((documents / "Diagnostics").rglob("*.jsonl"))
    sensors = sorted(documents.glob("sensors-*.jsonl"))
    media = documents / "Diagnostics" / "Media"
    snapshots = sorted(media.glob("snap-*.jpg")) if media.is_dir() else []
    clips = sorted(media.glob("clip-*.mp4")) if media.is_dir() else []
    files = sorted(p for p in documents.rglob("*") if p.is_file())
    build = documents / "BUILD.txt"
    stamp = build.read_text(encoding="utf-8", errors="replace") if build.is_file() else ""
    commit = re.search(r"(?m)^commit\s+([0-9a-fA-F]{7,40})\s*$", stamp)
    version = re.search(r"(?m)^version\s+([0-9]+(?:\.[0-9]+){1,3})\s*$", stamp)
    newest = max(diagnostics, key=lambda p: p.stat().st_mtime) if diagnostics else None
    summary = {
        "diagnostic_runs": len(diagnostics),
        "sensor_recordings": len(sensors),
        "media_snapshots": len(snapshots),
        "media_clips": len(clips),
        "total_bytes": sum(p.stat().st_size for p in files),
        "files": [{"path": p.relative_to(output).as_posix(), "bytes": p.stat().st_size} for p in files],
        "newest_diagnostics_file": newest.relative_to(output).as_posix() if newest else None,
        "commit": commit[1] if commit else None,
        "version": version[1] if version else None,
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


MEDIA_EVENT_LABELS = {"media_snapshot": "Screenshot", "media_clip": "Screen clip"}
RELEVANT_EVENTS = {
    "capture_result",
    "bearing_sighting",
    "calibration_check",
    "alignment_update",
    "user_error",
    "overlay_snap",
    "ar_tracking",
}
CONTEXT_FIELDS = {
    "outcome": "Outcome",
    "decision": "Decision",
    "decision_reason": "Decision reason",
    "accepted": "Accepted",
    "reason": "Reason",
    "trigger": "Trigger",
    "state": "State",
    "delta": "Delta",
    "delta_position_at_user_m": "Position delta at user (m)",
    "delta_heading_deg": "Heading delta (degrees)",
    "source": "Capture source",
    "precision": "Precision",
    "geometry_quality": "Geometry quality",
}
REPORT_CSS = """
:root {
  color-scheme: light;
  --paper: #f5f7f4;
  --surface: #ffffff;
  --ink: #18231d;
  --muted: #5d6a62;
  --line: #cbd5ce;
  --green: #245c46;
  --green-soft: #e2ede6;
  --amber: #8a5316;
  --amber-soft: #fff4df;
  --media: #152019;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--paper);
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  line-height: 1.5;
}
main { width: min(1380px, calc(100% - 48px)); margin: 0 auto; padding: 32px 0 56px; }
header { border-bottom: 4px solid var(--green); padding-bottom: 24px; }
h1 { margin: 0 0 8px; font-size: clamp(1.8rem, 3vw, 2.65rem); line-height: 1.12; }
h2, h3, p { overflow-wrap: anywhere; }
h2 { margin: 0; font-size: 1.3rem; }
h3 { margin: 0 0 10px; font-size: 1.08rem; }
p { max-width: 78ch; }
.intro { margin: 0; color: var(--muted); }
.summary { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(280px, 1fr); gap: 28px; padding: 24px 0; }
.summary h2 { margin-bottom: 12px; font-size: 1rem; }
.totals {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border: 1px solid var(--line);
  background: var(--surface);
}
.total { padding: 14px 16px; }
.total + .total { border-left: 1px solid var(--line); }
.total strong { display: block; font-size: 1.65rem; line-height: 1.2; }
.total span { color: var(--muted); font-size: 0.88rem; }
.reasons { margin: 0; border-top: 1px solid var(--line); }
.reason-row {
  display: flex;
  justify-content: space-between;
  gap: 20px;
  padding: 7px 0;
  border-bottom: 1px solid var(--line);
}
.reason-row span { overflow-wrap: anywhere; }
.reason-row strong { flex: none; }
.file-issues { grid-column: 1 / -1; }
.file-issues details { margin-top: 8px; }
.file-issues li { overflow-wrap: anywhere; }
.warning { color: var(--amber); }
.run { margin-top: 34px; border-top: 1px solid var(--green); padding-top: 18px; }
.run-heading { display: flex; align-items: baseline; justify-content: space-between; gap: 20px; margin-bottom: 16px; }
.run-heading p { margin: 0; color: var(--muted); text-align: right; font-size: 0.9rem; }
.empty { padding: 20px; border-left: 4px solid var(--line); background: var(--surface); }
.media-item {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(300px, 1fr);
  margin: 0 0 22px;
  border: 1px solid var(--line);
  background: var(--surface);
}
.media-frame { min-width: 0; min-height: 240px; display: grid; place-items: center; background: var(--media); }
.media-frame img, .media-frame video {
  display: block;
  width: 100%;
  height: auto;
  max-height: 640px;
  object-fit: contain;
}
.media-frame.missing { padding: 28px; background: var(--amber-soft); color: var(--amber); text-align: center; }
.media-frame.missing strong { display: block; margin-bottom: 6px; }
.media-details { min-width: 0; padding: 20px 22px; border-left: 3px solid var(--green-soft); }
.media-reason { margin: 0 0 3px; font-weight: 650; }
.media-time, .filename { margin: 0; color: var(--muted); font-size: 0.9rem; }
.filename { margin-top: 5px; font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }
.trigger { margin-top: 18px; padding-top: 14px; border-top: 1px solid var(--line); }
.trigger h4 { margin: 0 0 5px; font-size: 0.96rem; }
.trigger p { margin: 0; }
.trigger dl {
  display: grid;
  grid-template-columns: minmax(110px, auto) minmax(0, 1fr);
  gap: 4px 14px;
  margin: 12px 0 0;
}
.trigger dt { color: var(--muted); }
.trigger dd { margin: 0; overflow-wrap: anywhere; }
.skipped { margin-top: 24px; padding: 12px 16px; border-left: 4px solid var(--amber); background: var(--amber-soft); }
footer {
  margin-top: 34px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font-size: 0.88rem;
}
@media (max-width: 820px) {
  main { width: min(100% - 28px, 700px); padding-top: 20px; }
  .summary, .media-item { grid-template-columns: 1fr; }
  .run-heading { display: block; }
  .run-heading p { margin-top: 5px; text-align: left; }
  .media-frame { min-height: 180px; }
  .media-details { border-left: 0; border-top: 3px solid var(--green-soft); }
}
@media (max-width: 520px) {
  .totals { grid-template-columns: 1fr; }
  .total + .total { border-left: 0; border-top: 1px solid var(--line); }
  .trigger dl { grid-template-columns: 1fr; gap: 0; }
  .trigger dd { margin-bottom: 7px; }
}
@media print {
  body { background: white; }
  main { width: 100%; padding: 0; }
  .media-item { break-inside: avoid; }
  .media-frame img, .media-frame video { max-height: 420px; }
}
"""


@dataclass
class DiagnosticEvent:
    run_id: str
    name: str
    timestamp_text: str
    timestamp: datetime | None
    fields: dict[str, str]
    source: str
    sequence: int


@dataclass
class DiagnosticRun:
    run_id: str
    sources: list[str]
    events: list[DiagnosticEvent]


@dataclass
class MediaRecord:
    event: DiagnosticEvent
    filename: str
    path: Path | None
    available: bool
    context: DiagnosticEvent | None
    context_delta: float | None


class MediaReportError(Exception):
    """The selected folder cannot be used as a pulled Diagnostics folder."""


def _timestamp(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)  # noqa: UP017 - Python 3.9 compatibility
    return parsed.astimezone(timezone.utc)  # noqa: UP017 - Python 3.9 compatibility


def _scalar_fields(value):
    if not isinstance(value, dict):
        return {}
    return {str(key): str(item) for key, item in value.items() if isinstance(item, (str, int, float, bool))}


def _read_diagnostic_runs(directory):
    runs = {}
    skipped = 0
    sequence = 0
    for path in sorted(directory.glob("diag-*.jsonl")):
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    skipped += 1
                    continue
                if not isinstance(row, dict) or not isinstance(row.get("event"), str) or not row["event"]:
                    skipped += 1
                    continue
                run_id_value = row.get("run_id")
                has_run_id = isinstance(run_id_value, (str, int)) and bool(str(run_id_value))
                run_id = str(run_id_value) if has_run_id else path.stem + " (run_id unavailable)"
                timestamp_text = row.get("timestamp") if isinstance(row.get("timestamp"), str) else "Unknown time"
                event = DiagnosticEvent(
                    run_id=run_id,
                    name=row["event"],
                    timestamp_text=timestamp_text,
                    timestamp=_timestamp(timestamp_text),
                    fields=_scalar_fields(row.get("fields")),
                    source=path.name,
                    sequence=sequence,
                )
                sequence += 1
                run = runs.setdefault(run_id, DiagnosticRun(run_id=run_id, sources=[], events=[]))
                if path.name not in run.sources:
                    run.sources.append(path.name)
                run.events.append(event)
    for run in runs.values():
        run.events.sort(
            key=lambda event: (
                event.timestamp is None,
                event.timestamp.timestamp() if event.timestamp else 0.0,
                event.sequence,
            )
        )
    return list(runs.values()), skipped


def _media_file(directory, event):
    filename = event.fields.get("file", "")
    expected_suffix = ".jpg" if event.name == "media_snapshot" else ".mp4"
    if (
        not filename
        or Path(filename).name != filename
        or "/" in filename
        or "\\" in filename
        or Path(filename).suffix.lower() != expected_suffix
    ):
        return filename, None, False
    path = directory / "Media" / filename
    return filename, path, path.is_file()


def _nearest_context(history, media_event):
    if media_event.timestamp is None:
        return None, None
    for candidate in reversed(history):
        if candidate.timestamp is None:
            continue
        delta = (media_event.timestamp - candidate.timestamp).total_seconds()
        if delta < 0:
            continue
        if delta <= 10:
            return candidate, delta
        break
    return None, None


def _collect_media(runs, directory):
    by_run = {}
    referenced = set()
    for run in runs:
        records = []
        history = []
        for event in run.events:
            if event.name in MEDIA_EVENT_LABELS:
                context, delta = _nearest_context(history, event)
                filename, path, available = _media_file(directory, event)
                records.append(MediaRecord(event, filename, path, available, context, delta))
                if path is not None:
                    referenced.add(filename)
            if event.name in RELEVANT_EVENTS:
                history.append(event)
        by_run[run.run_id] = records
    media_directory = directory / "Media"
    files = []
    if media_directory.is_dir():
        files = sorted(
            path for path in media_directory.iterdir() if path.is_file() and path.suffix.lower() in {".jpg", ".mp4"}
        )
    unpaired = [path for path in files if path.name not in referenced]
    return by_run, unpaired


def _escaped(value):
    return html.escape(str(value), quote=True)


def _render_context(record):
    context = record.context
    if context is None:
        return (
            '<div class="trigger"><h4>Triggering diagnostics event</h4>'
            "<p>No relevant event was found in the preceding 10 seconds.</p></div>"
        )
    timestamp = _escaped(context.timestamp_text)
    delta = f"{record.context_delta:.1f}"
    rows = []
    for key, label in CONTEXT_FIELDS.items():
        value = context.fields.get(key)
        if value:
            rows.append(f"<dt>{_escaped(label)}</dt><dd>{_escaped(value)}</dd>")
    details = "<dl>" + "".join(rows) + "</dl>" if rows else "<p>No display-safe detail fields were recorded.</p>"
    return (
        '<div class="trigger"><h4>Nearest preceding event: '
        f"{_escaped(context.name)}</h4>"
        f"<p>{timestamp} ({delta} s earlier)</p>{details}</div>"
    )


def _render_media(record):
    event = record.event
    kind = MEDIA_EVENT_LABELS[event.name]
    reason = event.fields.get("reason") or "Unspecified reason"
    filename = record.filename or "(file field missing)"
    if record.available and record.path is not None:
        source = "Media/" + quote(record.filename, safe="")
        escaped_source = _escaped(source)
        alt = _escaped(f"{kind}: {reason} at {event.timestamp_text}")
        if event.name == "media_snapshot":
            media = f'<img src="{escaped_source}" alt="{alt}" loading="lazy">'
        else:
            media = (
                f'<video controls preload="metadata" src="{escaped_source}">'
                "Open the MP4 file directly if your browser cannot play it.</video>"
            )
        frame_class = "media-frame"
    else:
        media = (
            "<div><strong>File not available</strong>"
            "<span>It may have been pruned or the transfer may be incomplete.</span></div>"
        )
        frame_class = "media-frame missing"
    return (
        '<article class="media-item">'
        + f'<div class="{frame_class}">{media}</div>'
        + '<div class="media-details">'
        + f"<h3>{_escaped(kind)}</h3>"
        + f'<p class="media-reason">{_escaped(reason)}</p>'
        + f'<p class="media-time">{_escaped(event.timestamp_text)}</p>'
        + f'<p class="filename">{_escaped(filename)}</p>'
        + _render_context(record)
        + "</div></article>"
    )


def _file_list(title, names, css_class=""):
    if not names:
        return ""
    items = "".join(f"<li>{_escaped(name or '(file field missing)')}</li>" for name in sorted(set(names)))
    return f'<details class="{_escaped(css_class)}"><summary>{_escaped(title)}</summary><ul>{items}</ul></details>'


def _render_report(runs, media_by_run, unpaired, skipped):
    all_media = [record for records in media_by_run.values() for record in records]
    missing = [record for record in all_media if not record.available]
    reasons = Counter(record.event.fields.get("reason") or "Unspecified reason" for record in all_media)
    reason_rows = "".join(
        f'<div class="reason-row"><span>{_escaped(reason)}</span><strong>{count}</strong></div>'
        for reason, count in sorted(reasons.items())
    )
    if not reason_rows:
        reason_rows = "<p>No media events were recorded.</p>"
    missing_names = [record.filename for record in missing]
    issues = _file_list("Referenced files that are unavailable", missing_names, "warning")
    issues += _file_list("Media files without a diagnostics event", [path.name for path in unpaired])
    if not issues:
        issues = "<p>No missing or unpaired media files.</p>"
    sections = []
    for run in runs:
        records = media_by_run[run.run_id]
        sources = ", ".join(_escaped(source) for source in run.sources)
        body = "".join(_render_media(record) for record in records)
        if not body:
            body = (
                '<p class="empty">No screenshots or clips were recorded in this run. '
                "The &quot;Záznam snímků a klipů&quot; toggle was probably off.</p>"
            )
        sections.append(
            '<section class="run">'
            '<div class="run-heading">'
            f"<h2>Run {_escaped(run.run_id)}</h2><p>{sources}</p></div>{body}</section>"
        )
    if not sections:
        sections.append('<p class="empty">No diag-*.jsonl runs were found in this folder.</p>')
    skipped_note = ""
    if skipped:
        skipped_note = f'<p class="skipped">Skipped {skipped} unreadable, incomplete, or unsupported JSONL rows.</p>'
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>iPad field media report</title>
<style>{REPORT_CSS}</style>
</head>
<body>
<main>
<header>
<h1>iPad field media report</h1>
<p class="intro">Each screenshot or clip is paired with the nearest relevant diagnostics event from the preceding
10 seconds. Sensitive locations and point identifiers are intentionally omitted.</p>
</header>
<section class="summary" aria-label="Report summary">
<div>
<h2>Media overview</h2>
<div class="totals">
<div class="total"><strong>{len(all_media)}</strong><span>media events</span></div>
<div class="total"><strong>{len(missing)}</strong><span>events without an available file</span></div>
<div class="total"><strong>{len(unpaired)}</strong><span>files without an event</span></div>
</div>
</div>
<div><h2>Counts by reason</h2><div class="reasons">{reason_rows}</div></div>
<div class="file-issues"><h2>File check</h2>{issues}</div>
</section>
{skipped_note}
{"".join(sections)}
<footer>This static report uses only relative media paths and no network resources.
Media files themselves may show people, surroundings, or other private details.</footer>
</main>
</body>
</html>
"""


def generate_media_report(directory):
    """Write media-report.html beside diag-*.jsonl and Media in a pulled Diagnostics folder."""
    directory = Path(directory)
    if not directory.is_dir():
        raise MediaReportError("The selected diagnostics folder does not exist or is not a directory.")
    runs, skipped = _read_diagnostic_runs(directory)
    media_by_run, unpaired = _collect_media(runs, directory)
    output = directory / "media-report.html"
    output.write_text(_render_report(runs, media_by_run, unpaired, skipped), encoding="utf-8")
    return output


def pull(output, device, bundle):
    if not device:
        device = select_ipad(devicectl(output, "devices", ["list", "devices"]))
    try:
        devicectl(output, "device-info", ["device", "info", "details", "--device", device])
    except PullError:
        raise PullError(
            "iPad unreachable. Connect the cable, unlock the iPad and trust this Mac, then retry."
        ) from None
    container = ["--device", device, "--domain-type", "appDataContainer", "--domain-identifier", bundle]
    # A Documents listing covers all current diagnostic and sensor paths without exporting imported datasets.
    listing = devicectl(
        output, "container-files", ["device", "info", "files", *container, "--subdirectory", "Documents"]
    )
    entries = document_entries(listing)
    sources = sorted(name for name in entries if re.fullmatch(r"sensors-[A-Za-z0-9-]+\.jsonl", name))
    sources += [name for name in ("Diagnostics", "BUILD.txt") if name in entries]
    (output / "Documents").mkdir()
    failures = 0
    for index, source in enumerate(sources):
        destination = output / "Documents" / source
        try:
            devicectl(
                output,
                f"copy-{index:04d}",
                [
                    "device",
                    "copy",
                    "from",
                    *container,
                    "--source",
                    "Documents/" + source,
                    "--destination",
                    str(destination),
                ],
            )
        except PullError:
            failures += 1
            if destination.exists():
                incomplete = output / "incomplete"
                incomplete.mkdir(exist_ok=True)
                destination.rename(incomplete / source)
            print("Warning: one transfer failed. Private details were saved locally; retry with a cable.")
    summary = summarize(output)
    summary["failed_transfers"] = failures
    summary["missing_optional_sources"] = [name for name in ("Diagnostics", "BUILD.txt") if name not in entries]
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Diagnostics runs: {summary['diagnostic_runs']}; sensor recordings: {summary['sensor_recordings']}")
    print(f"Screenshots: {summary['media_snapshots']}; screen clips: {summary['media_clips']}")
    print(f"Files: {len(summary['files'])}; total bytes: {summary['total_bytes']}")
    print(f"App version: {summary['version'] or 'not recorded'}; commit: {summary['commit'] or 'not recorded'}")
    print("Newest diagnostics filename and individual file sizes: see summary.json in the saved snapshot.")
    if summary["missing_optional_sources"]:
        print("Some optional diagnostics are absent in this app container. See summary.json.")
    return 1 if failures else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    report = commands.add_parser("report", help="Build an offline HTML report from a pulled Diagnostics folder.")
    report.add_argument("directory", type=Path, help="Folder containing diag-*.jsonl and Media/")
    args = parser.parse_args(argv)
    if args.command == "report":
        os.umask(0o077)
        try:
            output = generate_media_report(args.directory)
        except (MediaReportError, OSError, ValueError, TypeError):
            print("Could not build the media report. Check the pulled Diagnostics folder and try again.")
            return 1
        print(f"Media report written to {output}")
        return 0
    if not shutil.which("xcrun"):
        print("Xcode command-line tools are required. Run this command on the Mac paired with the iPad.")
        return 1
    os.umask(0o077)
    try:
        snapshots = Path(".cache/ipad-diagnostics")
        snapshots.mkdir(parents=True, exist_ok=True)
        # Keep this standalone Mac helper compatible with Xcode's Python 3.9.
        output = snapshots / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")  # noqa: UP017
        output.mkdir(mode=0o700)
        print(f"Saving private diagnostics to {output}")
        return pull(
            output, os.environ.get("HOTSPOT_DEVICE"), os.environ.get("HOTSPOT_BUNDLE_ID", "cz.hackfjfi.hotspotar")
        )
    except (PullError, OSError, ValueError, KeyError, TypeError):
        print("Pull incomplete. Connect the cable, unlock the iPad and check the app is installed, then retry.")
        print("Raw details remain in the private snapshot. Never attach it to issues or pull requests.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
