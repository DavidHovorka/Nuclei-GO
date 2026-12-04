"""End-to-end run on the provided dataset (tracked in the repository as a ZIP archive)."""

import json
from pathlib import Path

import pytest
from pyproj import Transformer

from hotspots.cli import main
from hotspots.config import load_config
from hotspots.pipeline import run

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def provided(tmp_path_factory):
    out = tmp_path_factory.mktemp("results")
    base = load_config(ROOT / "config.yaml")
    cfg = type(base)(base.input, out, base.spectrum, base.dose, base.isolines)
    run(cfg, ["isolines"], log=lambda _: None)
    return out


def test_provided_dataset_levels(provided):
    summary = json.loads((provided / "isolines_total_summary.json").read_text())
    levels = {lv["level_uSv_h"]: lv for lv in summary["levels"]}
    assert levels[1.0]["reached"] and levels[10.0]["reached"]
    assert not levels[100.0]["reached"]
    assert levels[1.0]["polygons"] == 1
    assert levels[2.0]["polygons"] == 3
    assert levels[1.0]["area_m2"] == pytest.approx(levels[1.0]["grid_points_at_or_above"], rel=0.05)
    assert summary["geotiff_vs_csv"]["correlation"] > 0.99  # orientation read correctly


def test_central_hotspot_is_where_the_peak_is(provided):
    doc = json.loads((provided / "isolines_total.geojson").read_text())
    feature = next(f for f in doc["features"] if f["properties"]["level_uSv_h"] == 10.0)
    ring = feature["geometry"]["coordinates"][0][0]
    lon = sum(p[0] for p in ring) / len(ring)
    lat = sum(p[1] for p in ring) / len(ring)
    east, north = Transformer.from_crs("EPSG:4326", "EPSG:3045", always_xy=True).transform(lon, lat)
    assert east == pytest.approx(458178.03, abs=1.5)
    assert north == pytest.approx(5549533.63, abs=1.5)


def test_cli_reports_config_errors_without_traceback(tmp_path, capsys):
    bad = tmp_path / "config.yaml"
    bad.write_text("input: {csv: missing.csv}\n")
    assert main(["--config", str(bad)]) == 2
    assert capsys.readouterr().err.startswith("error: ")


def _private_setup(tmp_path):
    """A valid dataset inside a directory whose name must never appear in error output."""
    from conftest import survey_frame

    base = tmp_path / "private-person-name"
    base.mkdir()
    frame, _ = survey_frame()
    frame.to_csv(base / "data.csv", index=False)
    return base


def test_output_path_collision_does_not_print_paths(tmp_path, capsys):
    base = _private_setup(tmp_path)
    (base / "results").write_text("a file where the output directory should be")
    (base / "config.yaml").write_text("input: {csv: data.csv}\n")
    assert main(["--config", str(base / "config.yaml")]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: could not read or write a file") and "private" not in err


def test_unexpected_errors_show_only_the_type(tmp_path, capsys, monkeypatch):
    base = _private_setup(tmp_path)
    (base / "config.yaml").write_text("input: {csv: data.csv}\n")

    def boom(*_args, **_kwargs):
        raise ValueError("raw value 123.456 at private-person-name")

    monkeypatch.setattr("hotspots.pipeline.compute_isolines", boom)
    assert main(["--config", str(base / "config.yaml")]) == 1
    err = capsys.readouterr().err
    assert "ValueError" in err and "private" not in err and "123.456" not in err
    with pytest.raises(ValueError):
        main(["--config", str(base / "config.yaml"), "--debug"])
