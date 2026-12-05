import json

from scripts import ipad_diagnostics as diagnostics


def diagnostic_event(timestamp, name, fields=None, run_id="run-1"):
    return {"timestamp": timestamp, "run_id": run_id, "event": name, "fields": fields or {}}


def diagnostics_folder(tmp_path):
    folder = tmp_path / "Documents" / "Diagnostics"
    media = folder / "Media"
    media.mkdir(parents=True)
    return folder


def write_run(folder, name, rows, incomplete=False):
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    if incomplete:
        text += '{"timestamp":'
    (folder / name).write_text(text, encoding="utf-8")


def test_report_pairs_media_with_nearest_event_across_run_parts(tmp_path):
    folder = diagnostics_folder(tmp_path)
    (folder / "Media" / "snap-1.jpg").write_bytes(b"\xff\xd8")
    (folder / "Media" / "clip-1.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42")
    write_run(
        folder,
        "diag-2026-12-05-first.jsonl",
        [
            diagnostic_event(
                "2026-12-05T10:00:00.000Z",
                "capture_result",
                {"outcome": "rejected", "reason": "unstable_ground_hits"},
            )
        ],
    )
    write_run(
        folder,
        "diag-2026-12-05-second.jsonl",
        [
            diagnostic_event(
                "2026-12-05T10:00:02.000Z",
                "media_snapshot",
                {"file": "snap-1.jpg", "reason": "capture_rejected"},
            ),
            diagnostic_event(
                "2026-12-05T10:00:07.000Z",
                "bearing_sighting",
                {"accepted": "false", "reason": "tracking_not_normal"},
            ),
            diagnostic_event(
                "2026-12-05T10:00:09.000Z",
                "media_clip",
                {"file": "clip-1.mp4", "reason": "bearing_rejected"},
            ),
            diagnostic_event(
                "2026-12-05T10:00:20.000Z",
                "capture_result",
                {"outcome": "accepted", "reason": "future_event_must_not_be_shown"},
            ),
        ],
    )

    output = diagnostics.generate_media_report(folder)
    report = output.read_text(encoding="utf-8")

    assert output == folder / "media-report.html"
    assert report.count('<section class="run">') == 1
    assert "diag-2026-12-05-first.jsonl" in report
    assert "diag-2026-12-05-second.jsonl" in report
    assert '<img src="Media/snap-1.jpg"' in report
    assert '<video controls preload="metadata" src="Media/clip-1.mp4">' in report
    assert report.count("Nearest preceding event: capture_result") == 1
    assert report.count("Nearest preceding event: bearing_sighting") == 1
    assert report.count("2.0 s earlier") == 2
    assert "unstable_ground_hits" in report
    assert "tracking_not_normal" in report
    assert "future_event_must_not_be_shown" not in report
    assert "capture_rejected" in report
    assert "bearing_rejected" in report
    assert "https://" not in report
    assert "http://" not in report


def test_report_handles_pruned_missing_and_unpaired_files(tmp_path):
    folder = diagnostics_folder(tmp_path)
    (folder / "Media" / "clip-orphan.mp4").write_bytes(b"\x00")
    write_run(
        folder,
        "diag-2026-12-05.jsonl",
        [
            diagnostic_event(
                "2026-12-05T10:00:00.000Z",
                "capture_result",
                {"outcome": "rejected", "reason": "too_old_to_pair"},
            ),
            diagnostic_event(
                "2026-12-05T10:00:11.000Z",
                "media_snapshot",
                {"file": "snap-pruned.jpg", "reason": "capture_rejected"},
            ),
            diagnostic_event("2026-12-05T10:00:12.000Z", "media_clip", {"reason": "file_field_missing"}),
        ],
        incomplete=True,
    )

    report = diagnostics.generate_media_report(folder).read_text(encoding="utf-8")

    assert report.count("File not available") == 2
    assert report.count("No relevant event was found in the preceding 10 seconds.") == 2
    assert "<strong>2</strong><span>events without an available file</span>" in report
    assert "<strong>1</strong><span>files without an event</span>" in report
    assert "snap-pruned.jpg" in report
    assert "(file field missing)" in report
    assert "clip-orphan.mp4" in report
    assert 'src="Media/snap-pruned.jpg"' not in report
    assert "too_old_to_pair" not in report
    assert "Skipped 1 unreadable, incomplete, or unsupported JSONL rows." in report


def test_report_escapes_text_and_omits_sensitive_fields(tmp_path):
    folder = diagnostics_folder(tmp_path)
    (folder / "Media" / "snap-<unsafe>-1.jpg").write_bytes(b"\xff\xd8")
    write_run(
        folder,
        "diag-2026-12-05.jsonl",
        [
            diagnostic_event(
                "2026-12-05T10:00:00.000Z",
                "capture_result",
                {
                    "outcome": "rejected",
                    "reason": 'bad <reason> & "unsafe"',
                    "point_name": "Secret point <name>",
                    "point_id": "osm-node-123",
                    "osm_id": "123",
                    "latitude": 50.123456,
                    "longitude": 14.654321,
                    "coordinates": "50.123456,14.654321",
                },
                run_id="run-<private>-1",
            ),
            diagnostic_event(
                "2026-12-05T10:00:01.000Z",
                "media_snapshot",
                {"file": "snap-<unsafe>-1.jpg", "reason": 'capture_<rejected> & "unsafe"'},
                run_id="run-<private>-1",
            ),
        ],
    )

    report = diagnostics.generate_media_report(folder).read_text(encoding="utf-8")

    assert "bad &lt;reason&gt; &amp; &quot;unsafe&quot;" in report
    assert "capture_&lt;rejected&gt; &amp; &quot;unsafe&quot;" in report
    assert "run-&lt;private&gt;-1" in report
    assert "run-<private>-1" not in report
    assert "Media/snap-%3Cunsafe%3E-1.jpg" in report
    assert "snap-&lt;unsafe&gt;-1.jpg" in report
    assert "Secret point" not in report
    assert "osm-node-123" not in report
    assert "50.123456" not in report
    assert "14.654321" not in report
    assert "point_name" not in report
    assert "point_id" not in report
    assert "osm_id" not in report
    assert "latitude" not in report
    assert "longitude" not in report
    assert "coordinates" not in report


def test_report_explains_runs_without_media(tmp_path):
    folder = diagnostics_folder(tmp_path)
    write_run(
        folder,
        "diag-2026-12-05-first.jsonl",
        [diagnostic_event("2026-12-05T10:00:00.000Z", "app_launch", run_id="run-1")],
    )
    write_run(
        folder,
        "diag-2026-12-05-second.jsonl",
        [diagnostic_event("2026-12-05T11:00:00.000Z", "app_launch", run_id="run-2")],
    )

    report = diagnostics.generate_media_report(folder).read_text(encoding="utf-8")

    assert report.count("No screenshots or clips were recorded in this run.") == 2
    assert report.count("Záznam snímků a klipů") == 2
    assert "No media events were recorded." in report
    assert "<img" not in report
    assert "<video" not in report


def test_report_subcommand_is_offline_and_writes_into_selected_folder(tmp_path, monkeypatch, capsys):
    folder = diagnostics_folder(tmp_path)
    write_run(
        folder,
        "diag-2026-12-05.jsonl",
        [diagnostic_event("2026-12-05T10:00:00.000Z", "app_launch")],
    )
    monkeypatch.setattr(diagnostics.shutil, "which", lambda _: None)

    assert diagnostics.main(["report", str(folder)]) == 0

    assert (folder / "media-report.html").is_file()
    assert "Media report written to" in capsys.readouterr().out
