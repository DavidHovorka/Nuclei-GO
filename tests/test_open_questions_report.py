"""The diagnostic report script must not print paths or raw values."""

import importlib.util
import re
import zipfile
from pathlib import Path

import numpy as np
import pytest
import tifffile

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
    private = tmp_path / "private-person-name"
    with zipfile.ZipFile(SCRIPT.parents[1] / "assignments" / "4" / "Dataset.zip") as archive:
        archive.extractall(private)
    argv = ["--csv", str(private / "Hackathon_data.csv"), "--tif", str(private / "Complete_dose_map.tif")]
    assert report.main([*argv, "--out", str(private / "r.html")]) == 0
    assert (private / "r.html").stat().st_size > 0
    assert "private" not in capsys.readouterr().out


def test_fmt_and_axes_handle_values_without_a_position(report):
    assert report.fmt(float("nan")) == "n/a" and report.fmt(float("inf")) == "n/a"
    ax = report.Axes(100, 100, (1, 10), (5, 5), xlog=True)
    assert ax._t(0, ax.xdom, True) == 0.0  # Non-positive values sit at the lower edge of a log axis.
    assert ax._t(5, ax.ydom, False) == 0.5  # Degenerate domain.


def test_channels_are_read_in_numeric_order(report, tmp_path):
    channels = [f"ch_{k}" for k in (0, 1, 10, 2, 3, 4, 5, 6, 7, 8, 9)]
    header = "X,Y,Z,H10," + ",".join(channels)
    rows = [f"{x},{y},1,1e-7," + ",".join(c[3:] for c in channels) for x in (0, 1) for y in (0, 1)]
    path = tmp_path / "data.csv"
    path.write_text(header + "\n" + "\n".join(rows) + "\n")
    grid = report.load_grid(path)
    assert grid.spectra[0, 0].tolist() == list(range(11))


def _grid(report, nrows, ncols, nch=4):
    return report.Grid(
        easting=np.arange(ncols, dtype=float),
        northing=np.arange(nrows, dtype=float),
        dose=np.ones((nrows, ncols)),
        spectra=np.ones((nrows, ncols, nch)),
    )


def test_north_up_geotiff_with_tiepoint_is_aligned(report, tmp_path):
    values = np.array([[3.0, 4.0], [1.0, 2.0]], dtype=np.float32)  # Row 0 is north.
    path = tmp_path / "north_up.tif"
    tags = [(33550, "d", 3, (1.0, 1.0, 0.0), True), (33922, "d", 6, (0, 0, 0, 10.0, 21.0, 0), True)]
    tifffile.imwrite(path, values, extratags=tags)
    aligned, transform = report.load_geotiff(path, _grid(report, 2, 2))
    np.testing.assert_array_equal(aligned / report.SV_TO_USV, [[1.0, 2.0], [3.0, 4.0]])
    assert transform[5] < 0 and transform[7] == 21.0
    text = report.section_pixels(_grid(report, 2, 2), aligned, transform)
    assert "north-up" in text and "south-up" not in text


def _pixel_iou(report, tif):
    text = report.section_pixels(_grid(report, *tif.shape), tif, [1, 0, 0, 0, 0, 1, 0, 0])
    return re.findall(r"<td>([0-9.]+|n/a)</td></tr>", text)


def test_half_pixel_shift_keeps_masks_on_the_north_east_edge(report):
    interior, corner = np.zeros((4, 4)), np.zeros((4, 4))
    interior[1, 1] = corner[3, 3] = 0.7  # Above the 0.5 level only.
    assert _pixel_iou(report, interior)[0] == _pixel_iou(report, corner)[0] == "0.143"
    assert _pixel_iou(report, interior)[1] == "n/a"  # Empty mask at 1 µSv/h.


def test_band_section_handles_spectra_that_end_mid_bin(report):
    grid = _grid(report, 101, 101, nch=230)  # Channels 33 to 229 are not a whole number of 5-channel bins.
    grid.spectra = np.random.default_rng(1).poisson(50, grid.spectra.shape).astype(float)
    assert "q2" in report.section_band(grid, {})


def test_hover_script_uses_rows_and_columns_separately(report):
    assert "grid[0].length" in report.SCRIPT and "row = nrows - 1 - top" in report.SCRIPT


def test_help_works_without_docstrings(report, monkeypatch, capsys):
    monkeypatch.setattr(report, "__doc__", None)  # As under python -OO.
    with pytest.raises(SystemExit) as info:
        report.main(["--help"])
    assert info.value.code == 0


def test_histogram_includes_the_largest_difference(report, tmp_path):
    dataset = SCRIPT.parents[1] / "assignments" / "4" / "Dataset.zip"
    if not dataset.exists():
        pytest.skip("Reference dataset is not available.")
    with zipfile.ZipFile(dataset) as archive:
        archive.extractall(tmp_path)
    grid = report.load_grid(tmp_path / "Hackathon_data.csv")
    tif, _ = report.load_geotiff(tmp_path / "Complete_dose_map.tif", grid)
    text = report.section_sources(grid, tif, {})
    # Regression: the bins ended at +30 %, so the +30.5 % point was dropped from the histogram.
    assert "30 to 33 %: 1 points" in text
    assert sum(int(n) for n in re.findall(r"%: (\d+) points", text)) == grid.dose.size
