"""Pull private iPad diagnostics without displaying raw device output or user data."""

import argparse
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath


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
    parser.parse_args(argv)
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
