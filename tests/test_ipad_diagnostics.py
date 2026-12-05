import json
import os
import subprocess
from pathlib import Path

import pytest

from scripts import ipad_diagnostics as diagnostics


def test_select_ipad_prefers_connected_device():
    result = {
        "devices": [
            {"hardwareProperties": {"deviceType": "iPhone", "udid": "phone"}},
            {"hardwareProperties": {"deviceType": "iPad", "udid": "offline"}},
            {
                "hardwareProperties": {"deviceType": "iPad", "udid": "available"},
                "connectionProperties": {"tunnelState": "connected"},
            },
        ]
    }
    assert diagnostics.select_ipad(result) == "available"
    with pytest.raises(diagnostics.PullError, match="Connect the cable"):
        diagnostics.select_ipad({"devices": []})


def test_document_entries_accepts_name_variants():
    assert diagnostics.document_entries(
        {
            "files": [
                {"relativePath": "Documents/Diagnostics"},
                {"name": "sensors-abc-123.jsonl"},
                {"fileName": "BUILD.txt"},
                {"name": "results-123"},
            ]
        }
    ) == {"Diagnostics", "sensors-abc-123.jsonl", "BUILD.txt", "results-123"}


@pytest.mark.parametrize("entry", [{"name": "../private"}, {"name": "/private"}, {"unexpected": "value"}])
def test_document_entries_rejects_unsafe_or_unknown_paths(entry):
    with pytest.raises(diagnostics.PullError):
        diagnostics.document_entries({"files": [entry]})


def test_summary_counts_runs_sizes_and_latest_without_decoding_jsonl(tmp_path):
    logs = tmp_path / "Documents" / "Diagnostics"
    logs.mkdir(parents=True)
    old = logs / "run-old.jsonl"
    old.write_bytes(b'{"synthetic":true}\n')
    newest = logs / "run-new.jsonl"
    newest.write_bytes(b'{"unfinished":')
    os.utime(old, (10, 10))
    os.utime(newest, (20, 20))
    (logs.parent / "sensors-abc.jsonl").write_bytes(b"{}\n")
    stamp = logs.parent / "BUILD.txt"
    stamp.write_text("version 0.1.4\ncommit abcdef123\nref origin/main\n", encoding="utf-8")
    summary = diagnostics.summarize(tmp_path)
    assert summary["diagnostic_runs"] == 2
    assert summary["sensor_recordings"] == 1
    assert summary["newest_diagnostics_file"] == "Documents/Diagnostics/run-new.jsonl"
    assert summary["total_bytes"] == sum(p.stat().st_size for p in logs.parent.rglob("*") if p.is_file())
    assert summary["version"] == "0.1.4"
    assert summary["commit"] == "abcdef123"
    assert json.loads((tmp_path / "summary.json").read_text()) == summary


def test_summary_tolerates_missing_optional_data_and_rejects_raw_build_values(tmp_path):
    assert diagnostics.summarize(tmp_path)["diagnostic_runs"] == 0
    documents = tmp_path / "Documents"
    documents.mkdir()
    (documents / "BUILD.txt").write_text("commit private-value\nversion private-value\n", encoding="utf-8")
    summary = diagnostics.summarize(tmp_path)
    assert summary["version"] is None
    assert summary["commit"] is None
    assert summary["newest_diagnostics_file"] is None


@pytest.fixture
def fake_device(monkeypatch):
    calls = []

    def run(command, *, stdout, stderr, timeout, check):
        calls.append(command)
        assert stderr == subprocess.STDOUT
        assert timeout in (30, 130)
        assert check is False
        stdout.write(b"synthetic-private-device-id\n")
        if "devices" in command:
            result = {
                "devices": [{"hardwareProperties": {"deviceType": "iPad", "udid": "synthetic-private-device-id"}}]
            }
        elif "files" in command:
            result = {
                "files": [
                    {"name": name}
                    for name in (
                        "Diagnostics",
                        "BUILD.txt",
                        "sensors-abc-123.jsonl",
                        "results-large",
                        "user-file.txt",
                    )
                ]
            }
        elif "copy" in command:
            destination = Path(command[command.index("--destination") + 1])
            if destination.name == "Diagnostics":
                destination.mkdir()
                (destination / "run-1.jsonl").write_bytes(b"{}\n")
            elif destination.name == "BUILD.txt":
                destination.write_text("commit abcdef123\n", encoding="utf-8")
            else:
                destination.write_bytes(b"{}\n")
            result = {}
        else:
            result = {"deviceProperties": {"osVersionNumber": "18.0"}}
        Path(command[command.index("--json-output") + 1]).write_text(json.dumps({"result": result}), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(diagnostics.subprocess, "run", run)
    return calls


def test_pull_copies_only_diagnostics_build_and_sensor_data(tmp_path, fake_device, capsys):
    assert diagnostics.pull(tmp_path, None, "synthetic.bundle") == 0
    output = capsys.readouterr().out
    assert "synthetic-private-device-id" not in output
    assert "Diagnostics runs: 1; sensor recordings: 1" in output
    assert "commit: abcdef123" in output
    copies = [c for c in fake_device if "copy" in c]
    assert len(copies) == 3
    assert {c[c.index("--source") + 1] for c in copies} == {
        "Documents/Diagnostics",
        "Documents/BUILD.txt",
        "Documents/sensors-abc-123.jsonl",
    }
    for command in copies:
        assert command[:6] == ["xcrun", "devicectl", "--timeout", "120", "device", "copy"]
        assert command[6] == "from"
        assert command[command.index("--device") + 1] == "synthetic-private-device-id"
        assert command[command.index("--domain-type") + 1] == "appDataContainer"
        assert command[command.index("--domain-identifier") + 1] == "synthetic.bundle"
        assert command[command.index("--destination") + 1] == str(tmp_path / command[command.index("--source") + 1])
    listing = next(c for c in fake_device if "files" in c)
    assert listing[:7] == ["xcrun", "devicectl", "--timeout", "20", "device", "info", "files"]
    assert listing[listing.index("--subdirectory") + 1] == "Documents"
    assert listing[listing.index("--domain-type") + 1] == "appDataContainer"
    assert listing[listing.index("--domain-identifier") + 1] == "synthetic.bundle"
    selection = next(c for c in fake_device if "devices" in c)
    assert selection[:6] == ["xcrun", "devicectl", "--timeout", "20", "list", "devices"]
    assert selection[selection.index("--json-output") + 1] == str(tmp_path / "devices.json")
    assert (tmp_path / "device-info.json").exists()
    assert (tmp_path / "container-files.json").exists()


def test_missing_diagnostics_does_not_abort_other_downloads(tmp_path, fake_device, monkeypatch):
    original = diagnostics.devicectl

    def without_optional(output, name, arguments):
        result = original(output, name, arguments)
        return {"files": [{"name": "sensors-abc.jsonl"}]} if name == "container-files" else result

    monkeypatch.setattr(diagnostics, "devicectl", without_optional)
    assert diagnostics.pull(tmp_path, "synthetic-device", "synthetic.bundle") == 0
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["sensor_recordings"] == 1
    assert summary["missing_optional_sources"] == ["Diagnostics", "BUILD.txt"]


def test_failed_copy_keeps_partial_data_out_of_success_counts(tmp_path, fake_device, monkeypatch):
    original = diagnostics.devicectl

    def fail_copy(output, name, arguments):
        result = original(output, name, arguments)
        if "--source" in arguments and arguments[arguments.index("--source") + 1] == "Documents/Diagnostics":
            raise diagnostics.PullError("Synthetic failure")
        return result

    monkeypatch.setattr(diagnostics, "devicectl", fail_copy)
    assert diagnostics.pull(tmp_path, "synthetic-device", "synthetic.bundle") == 1
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["failed_transfers"] == 1
    assert summary["diagnostic_runs"] == 0
    assert summary["sensor_recordings"] == 1
    assert (tmp_path / "incomplete" / "Diagnostics" / "run-1.jsonl").exists()


@pytest.mark.parametrize("failure", ["exit", "timeout", "invalid-json"])
def test_copy_failure_continues_other_transfers_and_retains_private_details(
    tmp_path, fake_device, monkeypatch, capsys, failure
):
    original = diagnostics.subprocess.run

    def fail_copy(command, **kwargs):
        result = original(command, **kwargs)
        if "--source" in command and command[command.index("--source") + 1] == "Documents/Diagnostics":
            if failure == "timeout":
                raise subprocess.TimeoutExpired(command, kwargs["timeout"])
            if failure == "invalid-json":
                Path(command[-1]).write_text("invalid", encoding="utf-8")
            else:
                return subprocess.CompletedProcess(command, 1)
        return result

    monkeypatch.setattr(diagnostics.subprocess, "run", fail_copy)
    assert diagnostics.pull(tmp_path, None, "synthetic.bundle") == 1
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["failed_transfers"] == 1
    assert summary["diagnostic_runs"] == 0
    assert summary["sensor_recordings"] == 1
    assert summary["commit"] == "abcdef123"
    assert len([c for c in fake_device if "copy" in c]) == 3
    assert (tmp_path / "incomplete" / "Diagnostics" / "run-1.jsonl").read_bytes() == b"{}\n"
    assert not (tmp_path / "Documents" / "Diagnostics").exists()
    assert "synthetic-private-device-id" in (tmp_path / "copy-0001.log").read_text()
    captured = capsys.readouterr()
    assert "synthetic-private-device-id" not in captured.out + captured.err


@pytest.mark.parametrize("failure", ["exit", "timeout", "invalid-json"])
def test_device_command_failures_are_private_and_bounded(tmp_path, monkeypatch, capsys, failure):
    def run(command, **kwargs):
        kwargs["stdout"].write(b"synthetic-sensitive-location-and-device-id")
        if failure == "timeout":
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        if failure == "invalid-json":
            Path(command[-1]).write_text("invalid", encoding="utf-8")
        return subprocess.CompletedProcess(command, 1 if failure == "exit" else 0)

    monkeypatch.setattr(diagnostics.subprocess, "run", run)
    with pytest.raises(diagnostics.PullError, match="Connect the cable"):
        diagnostics.pull(tmp_path, "synthetic-device", "synthetic.bundle")
    assert "synthetic-sensitive" not in capsys.readouterr().out


def test_shell_wrapper_loads_env_and_exports_overrides(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "ipad_pull_diagnostics.sh"
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    (tmp_path / ".ipad-install.env").write_text(
        "HOTSPOT_DEVICE=synthetic-device\nHOTSPOT_BUNDLE_ID=synthetic.bundle\n",
        encoding="utf-8",
    )
    binaries = tmp_path / "bin"
    binaries.mkdir()
    python = binaries / "python3"
    python.write_text('#!/usr/bin/env bash\nprintf "%s %s" "$HOTSPOT_DEVICE" "$HOTSPOT_BUNDLE_ID"\n', encoding="utf-8")
    python.chmod(0o700)
    result = subprocess.run(
        ["bash", str(script)],
        cwd=tmp_path,
        env={**os.environ, "PATH": str(binaries) + os.pathsep + os.environ["PATH"]},
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout == "synthetic-device synthetic.bundle"


def test_main_creates_private_ignored_snapshot(tmp_path, fake_device, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(diagnostics.shutil, "which", lambda _: "/synthetic/xcrun")
    monkeypatch.delenv("HOTSPOT_DEVICE", raising=False)
    previous_umask = os.umask(0o022)
    try:
        assert diagnostics.main([]) == 0
        snapshot = next((tmp_path / ".cache" / "ipad-diagnostics").iterdir())
        assert snapshot.stat().st_mode & 0o777 == 0o700
        assert (snapshot / "summary.json").stat().st_mode & 0o777 == 0o600
    finally:
        os.umask(previous_umask)


def test_main_without_xcode_fails_without_creating_snapshot(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(diagnostics.shutil, "which", lambda _: None)
    assert diagnostics.main([]) == 1
    assert "Run this command on the Mac" in capsys.readouterr().out
    assert not (tmp_path / ".cache").exists()


def test_summary_counts_field_media(tmp_path):
    media = tmp_path / "Documents" / "Diagnostics" / "Media"
    media.mkdir(parents=True)
    (media / "snap-2026-12-05T17-03-07.123Z-periodic.jpg").write_bytes(b"\xff\xd8")
    (media / "snap-2026-12-05T17-03-27.123Z-capture_rejected.jpg").write_bytes(b"\xff\xd8")
    (media / "clip-2026-12-05T17-04-07.123Z-periodic.mp4").write_bytes(b"\x00")
    summary = diagnostics.summarize(tmp_path)
    assert summary["media_snapshots"] == 2
    assert summary["media_clips"] == 1
    assert summary["diagnostic_runs"] == 0


def test_summary_without_media_reports_zero(tmp_path):
    summary = diagnostics.summarize(tmp_path)
    assert summary["media_snapshots"] == 0
    assert summary["media_clips"] == 0
