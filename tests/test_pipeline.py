"""End-to-end run on the provided dataset (tracked in the repository as a ZIP archive)."""

import dataclasses
import json
from pathlib import Path

import numpy as np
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
    cfg = dataclasses.replace(base, output_dir=out)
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
    assert (provided / "isolines_total.png").is_file()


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
    from survey_helpers import survey_frame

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


def test_geotiff_no_data_blocks_geotiff_source_but_not_comparison(tmp_path, capsys):
    from survey_helpers import ORIGIN, survey_frame, write_geotiff

    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    north_up = dose[::-1].copy()
    north_up[1, 1] = 9999.0
    write_geotiff(tmp_path / "dose.tif", north_up, ORIGIN, 1.0, nodata=9999)
    base = "input: {csv: data.csv, geotiff: dose.tif}\n"
    (tmp_path / "geotiff.yaml").write_text(base + "dose: {source: geotiff}\n")
    assert main(["--config", str(tmp_path / "geotiff.yaml")]) == 2
    assert "no-data" in capsys.readouterr().err

    (tmp_path / "csv.yaml").write_text(base)
    assert main(["--config", str(tmp_path / "csv.yaml")]) == 0
    summary = json.loads((tmp_path / "results" / "isolines_total_summary.json").read_text())
    assert summary["geotiff_vs_csv"]["missing_pixels"] == 1
    assert summary["geotiff_vs_csv"]["compared_pixels"] == 19
    assert summary["geotiff_vs_csv"]["max_geotiff_uSv_h"] < 9999


@pytest.mark.parametrize("kind", ["constant", "with_zero"])
def test_summary_is_strict_json_for_degenerate_dose_fields(tmp_path, kind):
    from survey_helpers import ORIGIN, survey_frame, write_geotiff

    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0, shuffle=False)
    if kind == "constant":
        dose[:] = 2e-6
    else:
        dose[0, 0] = 0.0
    frame["H10"] = dose.ravel()
    frame.to_csv(tmp_path / "data.csv", index=False)
    write_geotiff(tmp_path / "dose.tif", dose[::-1], ORIGIN, 1.0)
    (tmp_path / "config.yaml").write_text("input: {csv: data.csv, geotiff: dose.tif}\n")
    assert main(["--config", str(tmp_path / "config.yaml")]) == 0
    text = (tmp_path / "results" / "isolines_total_summary.json").read_text()
    summary = json.loads(text, parse_constant=lambda name: pytest.fail(f"non-standard JSON constant {name}"))
    comparison = summary["geotiff_vs_csv"]
    if kind == "constant":
        assert comparison["correlation"] is None
    else:
        assert comparison["correlation"] == pytest.approx(1.0)
        assert comparison["relative_difference_sd"] is not None


def test_write_json_refuses_nan(tmp_path):
    from hotspots.geo import write_json

    with pytest.raises(ValueError):
        write_json(tmp_path / "x.json", {"value": float("nan")})
    assert not (tmp_path / "x.json").exists()


@pytest.mark.parametrize(
    "argv", [["--steps", "private-person-name"], ["--private-token=secret-value"], ["private-positional"]]
)
def test_invalid_arguments_are_not_echoed(argv, capsys):
    with pytest.raises(SystemExit) as info:
        main(argv)
    assert info.value.code == 2
    captured = capsys.readouterr()
    assert "invalid command line arguments" in captured.err
    for text in (captured.out, captured.err):
        assert "private" not in text and "secret" not in text


def test_misaligned_geotiff_only_warns_with_csv_source(tmp_path, capsys):
    from survey_helpers import ORIGIN, survey_frame, write_geotiff

    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    write_geotiff(tmp_path / "dose.tif", dose[::-1], (ORIGIN[0] + 10, ORIGIN[1]), 1.0)
    base = "input: {csv: data.csv, geotiff: dose.tif}\n"
    (tmp_path / "csv.yaml").write_text(base)
    assert main(["--config", str(tmp_path / "csv.yaml")]) == 0
    assert "warning: GeoTIFF not used" in capsys.readouterr().out
    summary = json.loads((tmp_path / "results" / "isolines_total_summary.json").read_text())
    assert "geotiff_vs_csv" not in summary

    (tmp_path / "geotiff.yaml").write_text(base + "dose: {source: geotiff}\n")
    assert main(["--config", str(tmp_path / "geotiff.yaml")]) == 2
    assert "line up" in capsys.readouterr().err


def test_survey_with_missing_points_runs_end_to_end(tmp_path):
    from survey_helpers import survey_frame

    frame, _ = survey_frame(ncols=8, nrows=6, step=1.0)
    frame.drop(index=frame.index[:5]).to_csv(tmp_path / "data.csv", index=False)
    (tmp_path / "config.yaml").write_text("input: {csv: data.csv}\nisolines: {levels_uSv_h: [1, 3]}\n")
    assert main(["--config", str(tmp_path / "config.yaml")]) == 0
    summary = json.loads((tmp_path / "results" / "isolines_total_summary.json").read_text())
    assert summary["missing_grid_nodes"] == 5


def test_provided_dataset_context_and_verdicts():
    cfg = load_config(ROOT / "config.yaml")
    from hotspots.pipeline import Context

    ctx = Context(cfg, log=lambda _: None)
    assert [n.name for n in cfg.nuclides] == ["Cs-137", "Co-60", "Co-57", "Ir-192"]
    rate = ctx.net_rate("Co-60")
    assert ctx.net_rate("Co-60") is rate  # cached
    # Co-60 near the centre of the site, far above the per-point noise.
    assert rate.cps[48:53, 48:53].mean() > 10 and np.nanmedian(rate.sigma_cps) < 1
    verdicts = ctx.verdicts
    assert list(verdicts) == ["Cs-137", "Co-60", "Co-57", "Ir-192"]
    assert {name: v.present for name, v in verdicts.items()} == {
        "Cs-137": True,
        "Co-60": True,
        "Co-57": False,
        "Ir-192": False,
    }
    assert all(v.method == "auto" for v in verdicts.values())
    json.dumps([v.details for v in verdicts.values()], allow_nan=False)


@pytest.fixture(scope="module")
def provided_maps(tmp_path_factory):
    from hotspots.config import OverviewConfig

    out = tmp_path_factory.mktemp("maps")
    base = load_config(ROOT / "config.yaml")
    cfg = dataclasses.replace(base, output_dir=out, overview=OverviewConfig(basemap=None))
    ctx = run(cfg, ["maps", "export"], log=lambda _: None)
    return out, ctx


def _top_level_centroids(path):
    doc = json.loads(path.read_text())
    feature = doc["features"][-1]
    to_projected = Transformer.from_crs("EPSG:4326", "EPSG:3045", always_xy=True)
    centres = []
    for polygon in feature["geometry"]["coordinates"]:
        ring = polygon[0][:-1]
        lon = sum(p[0] for p in ring) / len(ring)
        lat = sum(p[1] for p in ring) / len(ring)
        east, north = to_projected.transform(lon, lat)
        centres.append((east - 458128.0275, north - 5549483.632))
    return sorted(centres)


def test_provided_dataset_nuclide_hotspots(provided_maps):
    out, _ = provided_maps
    cs = _top_level_centroids(out / "maps" / "Cs-137_cps.geojson")
    assert len(cs) == 2
    np.testing.assert_allclose(cs, [(36.0, 30.0), (61.0, 27.0)], atol=1.5)
    (co,) = _top_level_centroids(out / "maps" / "Co-60_cps.geojson")
    np.testing.assert_allclose(co, (50.0, 50.0), atol=1.5)
    for absent in ("Co-57", "Ir-192"):  # no contours, but the map and its verdict are there
        doc = json.loads((out / "maps" / f"{absent}_cps.geojson").read_text())
        assert doc["features"] == [] and doc["metadata"]["present"] is False
        assert (out / "maps" / f"{absent}_cps.tif").is_file()


def test_provided_dataset_ir192_offset_and_cs137_cross_talk_are_removed(provided_maps):
    _, ctx = provided_maps
    ir = next(m for m in ctx.summary["maps"] if m.name == "Ir-192")
    assert -1.5 < ir.baseline_cps < -1.0
    assert not ir.levels_reached and np.nanmax(ir.contoured_cps) < ir.levels[0]
    # 10 to 25 m from the Cs-137 hot spots the raw Ir-192 window reads about 1 cps below the far field; stripping
    # removes that bias (Co-57 likewise, about 0.5 cps).
    rows, cols = np.indices(ctx.grid.shape)
    distance = np.minimum(np.hypot(rows - 30, cols - 36), np.hypot(rows - 27, cols - 61))
    ring, far = (distance > 10) & (distance < 25), distance > 60
    for name, raw_bias in (("Ir-192", -0.8), ("Co-57", -0.4)):
        raw, stripped = ctx.raw_net_rate(name).cps, ctx.net_rate(name).cps
        assert np.nanmean(raw[ring]) - np.nanmedian(raw[far]) < raw_bias
        assert abs(np.nanmean(stripped[ring]) - np.nanmedian(stripped[far])) < 0.2
    assert [c["source"] for c in ctx.verdicts["Ir-192"].details["stripping"]] == ["Co-60", "Cs-137"]
    assert ctx.verdicts["Cs-137"].details["stripping"] == []


def test_export_step_overwrites_stale_isolines_with_updated_levels(tmp_path):
    from survey_helpers import survey_frame

    frame, _ = survey_frame(ncols=8, nrows=6, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)

    cfg_old = tmp_path / "old.yaml"
    cfg_old.write_text("input: {csv: data.csv}\nisolines: {levels_uSv_h: [1.0, 2.0]}\n")
    assert main(["--config", str(cfg_old), "--steps", "isolines"]) == 0
    old_doc = json.loads((tmp_path / "results" / "isolines_total.geojson").read_text())
    assert [f["properties"]["level_uSv_h"] for f in old_doc["features"]] == [1.0, 2.0]

    cfg_new = tmp_path / "new.yaml"
    cfg_new.write_text("input: {csv: data.csv}\nisolines: {levels_uSv_h: [1.5, 3.0]}\noutputs: {kmz: false}\n")
    assert main(["--config", str(cfg_new), "--steps", "export"]) == 0

    new_doc = json.loads((tmp_path / "results" / "isolines_total.geojson").read_text())
    assert [f["properties"]["level_uSv_h"] for f in new_doc["features"]] == [1.5, 3.0]
    new_summary = json.loads((tmp_path / "results" / "isolines_total_summary.json").read_text())
    assert [lv["level_uSv_h"] for lv in new_summary["levels"]] == [1.5, 3.0]
    manifest = json.loads((tmp_path / "results" / "manifest.json").read_text())
    dose_layer = next(layer for layer in manifest["layers"] if layer["id"] == "isolines_total")
    assert dose_layer["levels"] == [1.5, 3.0]
    assert dose_layer["levels_reached"] == [1.5, 3.0]


def test_export_step_writes_maps_even_when_nuclide_maps_already_cached(tmp_path):
    from survey_helpers import survey_frame

    from hotspots.config import parse_config
    from hotspots.pipeline import Context, nuclide_maps, step_export

    frame, _ = survey_frame(ncols=8, nrows=6, step=1.0, channels=25)
    frame.to_csv(tmp_path / "data.csv", index=False)
    cfg = parse_config(
        {
            "input": {"csv": "data.csv"},
            "outputs": {"kmz": False},
            "nuclides": {
                "Cs-137": {
                    "lines_keV": [36.0],
                    "windows": [{"peak": [24, 48], "left": [9, 21], "right": [51, 63]}],
                }
            },
        },
        tmp_path,
    )
    ctx = Context(cfg, log=lambda _: None)
    assert len(nuclide_maps(ctx)) == 1
    assert "maps" not in ctx.done

    step_export(ctx)
    assert {"isolines", "maps", "export"} <= ctx.done
    assert (cfg.output_dir / "maps" / "Cs-137_cps.geojson").is_file()
    assert (cfg.output_dir / "manifest.json").is_file()


def test_cli_corrupt_zip_exits_with_code_2_and_no_leaks(tmp_path, capsys):
    base = tmp_path / "private-person-name"
    base.mkdir()
    (base / "corrupt.zip").write_bytes(b"not-a-zip-secret-value")
    cfg = base / "config.yaml"
    cfg.write_text("input: {archive: corrupt.zip, csv: data.csv}\n")
    assert main(["--config", str(cfg)]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "private" not in err and "secret" not in err


def test_cli_empty_csv_exits_with_code_2_and_no_leaks(tmp_path, capsys):
    base = tmp_path / "private-person-name"
    base.mkdir()
    (base / "empty.csv").write_text("")
    cfg = base / "config.yaml"
    cfg.write_text("input: {csv: empty.csv}\n")
    assert main(["--config", str(cfg)]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "private" not in err


def _small_setup(tmp_path, extra=""):
    from survey_helpers import survey_frame

    frame, _ = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    (tmp_path / "config.yaml").write_text("input: {csv: data.csv}\noverview: {basemap: null}\n" + extra)
    return load_config(tmp_path / "config.yaml")


def test_unknown_step_is_rejected_before_anything_runs(tmp_path):
    cfg = _small_setup(tmp_path)
    with pytest.raises(ValueError, match="unknown pipeline step") as info:
        run(cfg, ["isolines", "private-step"], log=lambda _: None)
    assert "private" not in str(info.value)
    assert not cfg.output_dir.exists()


def test_steps_run_in_registry_order_and_once(tmp_path):
    cfg = _small_setup(tmp_path)
    messages = []
    ctx = run(cfg, ["isolines", "overview", "isolines"], log=messages.append)
    assert ctx.done == {"overview", "isolines"}
    written = [m.split(":")[0] for m in messages if ": written" in m]
    assert written == ["overview", "isolines"]


def test_failed_geotiff_load_is_not_cached_as_missing(tmp_path):
    from survey_helpers import ORIGIN, survey_frame, write_geotiff

    from hotspots.dataset import DatasetError
    from hotspots.pipeline import Context

    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    write_geotiff(tmp_path / "dose.tif", dose[::-1], (ORIGIN[0] + 10, ORIGIN[1]), 1.0)  # misaligned
    (tmp_path / "config.yaml").write_text("input: {csv: data.csv, geotiff: dose.tif}\ndose: {source: geotiff}\n")
    ctx = Context(config=load_config(tmp_path / "config.yaml"), log=lambda _: None)
    for _ in range(2):
        with pytest.raises(DatasetError):
            _ = ctx.raster


def test_isolines_summary_is_strict_json_without_finite_dose(tmp_path):
    from hotspots.pipeline import Context, dose_comparison, step_isolines

    cfg = _small_setup(tmp_path)
    messages = []
    ctx = Context(config=cfg, log=messages.append)
    grid = dataclasses.replace(ctx.grid, dose_usv_h=np.full(ctx.grid.shape, np.nan))
    ctx._grid = grid
    step_isolines(ctx)
    text = (cfg.output_dir / "isolines_total_summary.json").read_text()
    summary = json.loads(text, parse_constant=lambda name: pytest.fail(f"non-standard JSON constant {name}"))
    assert summary["max_uSv_h"] is None
    assert any("max n/a" in m for m in messages)

    class Raster:
        values_usv_h = np.full(grid.shape, np.nan)
        missing_pixels = 20

    comparison = dose_comparison(grid, Raster())
    assert comparison["max_csv_uSv_h"] is None and comparison["max_geotiff_uSv_h"] is None
    json.dumps(comparison, allow_nan=False)


def test_dose_comparison_maxima_cover_each_whole_source(tmp_path):
    # Regression: the GeoTIFF maximum was taken only over nodes that also have a CSV value, so a GeoTIFF peak at a
    # grid node missing from the CSV was dropped while the CSV maximum covered all CSV nodes.
    from hotspots.pipeline import Context, dose_comparison

    cfg = _small_setup(tmp_path)
    grid = Context(config=cfg, log=lambda _: None).grid
    csv = grid.dose_usv_h.copy()
    csv[2, 3] = np.nan  # node without a CSV measurement
    grid = dataclasses.replace(grid, dose_usv_h=csv)
    tif = np.where(np.isfinite(csv), csv, 0.0)
    tif[2, 3] = 1000.0  # the GeoTIFF peak sits exactly there

    class Raster:
        values_usv_h = tif
        missing_pixels = 0

    comparison = dose_comparison(grid, Raster())
    assert comparison["compared_pixels"] == grid.valid.size - 1
    assert comparison["max_geotiff_uSv_h"] == 1000.0
    assert comparison["max_csv_uSv_h"] == round(float(np.nanmax(csv)), 3)


def test_mean_dose_source_averages_csv_and_geotiff(tmp_path):
    from survey_helpers import ORIGIN, survey_frame, write_geotiff

    from hotspots.pipeline import Context

    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    north_up = dose[::-1] * 1.2  # dose is in Sv/h with row 0 south; the GeoTIFF is north-up
    north_up[0, 0] = 9999.0  # no-data pixel: the north-west node keeps the CSV value
    write_geotiff(tmp_path / "dose.tif", north_up, ORIGIN, 1.0, nodata=9999)
    (tmp_path / "config.yaml").write_text("input: {csv: data.csv, geotiff: dose.tif}\ndose: {source: mean}\n")
    ctx = Context(load_config(tmp_path / "config.yaml"), log=lambda _: None)
    assert ctx.dose_source == "mean"
    expected = dose * 1e6 * 1.1
    expected[-1, 0] = dose[-1, 0] * 1e6
    np.testing.assert_allclose(ctx.dose, expected, rtol=1e-6)

    assert main(["--config", str(tmp_path / "config.yaml"), "--steps", "isolines"]) == 0
    summary = json.loads((tmp_path / "results" / "isolines_total_summary.json").read_text())
    assert summary["source"] == "mean"


def test_mean_dose_source_falls_back_to_csv_without_usable_geotiff(tmp_path, capsys):
    from survey_helpers import ORIGIN, survey_frame, write_geotiff

    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    write_geotiff(tmp_path / "dose.tif", dose[::-1], (ORIGIN[0] + 10, ORIGIN[1]), 1.0)
    (tmp_path / "config.yaml").write_text("input: {csv: data.csv, geotiff: dose.tif}\ndose: {source: mean}\n")
    assert main(["--config", str(tmp_path / "config.yaml"), "--steps", "isolines"]) == 0
    assert "dose source mean uses the CSV only" in capsys.readouterr().out
    summary = json.loads((tmp_path / "results" / "isolines_total_summary.json").read_text())
    assert summary["source"] == "csv"


def test_provided_dataset_reports_the_unexplained_local_peaks(provided_maps):
    out, _ = provided_maps  # the export step ran the spectra step too
    features = json.loads((out / "nuclides.json").read_text())["unexplained_features"]
    found = {round(f["energy_keV"] / 10): f for f in features}
    assert set(found) == {27, 38}  # 272 keV (compact, west of the Cs-137 hot spots) and 384 keV (north-west line)
    compact, line = found[27], found[38]
    assert not compact["linear"] and compact["area_m2"] < 50
    assert abs(compact["easting"] - 458150) < 3 and abs(compact["northing"] - 5549521) < 3
    assert line["linear"] and line["northing"] > 5549550 and line["easting"] < 458160
    text = (out / "nuclides.md").read_text()
    assert "## Pozorování: nevysvětlené místní píky ve spektrech" in text and "**384 keV**" in text
