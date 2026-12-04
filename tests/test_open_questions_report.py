"""The diagnostic report script must not print paths or raw values."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "open_questions_report.py"


@pytest.fixture(scope="module")
def report():
    spec = importlib.util.spec_from_file_location("open_questions_report", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_missing_input_reports_only_the_error_type(report, tmp_path, capsys):
    private = tmp_path / "private-person-name"
    argv = ["--csv", str(private / "a.csv"), "--tif", str(private / "b.tif"), "--out", str(private / "r.html")]
    assert report.main(argv) == 1
    captured = capsys.readouterr()
    assert "FileNotFoundError" in captured.err
    assert "private" not in captured.out + captured.err


def test_invalid_arguments_are_not_echoed(report, capsys):
    with pytest.raises(SystemExit):
        report.main(["--secret-option=value"])
    captured = capsys.readouterr()
    assert "secret" not in captured.out + captured.err


def test_success_message_has_no_path(report, tmp_path, capsys):
    import zipfile

    private = tmp_path / "private-person-name"
    with zipfile.ZipFile(SCRIPT.parents[1] / "assignments" / "4" / "Dataset.zip") as archive:
        archive.extractall(private)
    argv = ["--csv", str(private / "Hackathon_data.csv"), "--tif", str(private / "Complete_dose_map.tif")]
    assert report.main([*argv, "--out", str(private / "r.html")]) == 0
    assert (private / "r.html").stat().st_size > 0
    assert "private" not in capsys.readouterr().out
