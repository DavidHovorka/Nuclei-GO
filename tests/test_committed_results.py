"""The committed results package must stay self-contained and consistent with config.yaml."""

import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from hotspots.config import load_config

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def _tracked(paths: list[str]) -> set[str]:
    try:
        output = subprocess.run(
            ["git", "ls-files", "--", *paths], cwd=RESULTS, capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git metadata is not available")
    return set(output.splitlines())


def _referenced(manifest: dict) -> list[str]:
    paths = list(manifest.get("documents", {}).values())
    for layer in manifest.get("layers", []):
        for key in ("geojson", "overlay", "geotiff"):
            entry = layer.get(key)
            if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                paths.append(entry["path"])
    if isinstance(manifest.get("site"), str):
        paths.append(manifest["site"])
    control_points = manifest.get("control_points")
    if isinstance(control_points, dict):
        if isinstance(control_points.get("geojson"), str):
            paths.append(control_points["geojson"])
        images = control_points.get("images")
        if isinstance(images, dict):
            paths.extend(path for path in images.values() if isinstance(path, str))
    return paths


def test_committed_manifest_references_only_tracked_files():
    manifest = json.loads((RESULTS / "manifest.json").read_text(encoding="utf-8"))
    paths = _referenced(manifest)
    assert paths
    missing_on_disk = sorted(p for p in set(paths) if not (RESULTS / p).is_file())
    assert not missing_on_disk, f"manifest references missing files: {missing_on_disk}"
    missing = sorted(set(paths) - _tracked(paths))
    assert not missing, f"manifest references files that are not committed: {missing}"


def test_committed_results_are_consistent_with_config_and_each_other():
    cfg = load_config(ROOT / "config.yaml")
    manifest = json.loads((RESULTS / "manifest.json").read_text(encoding="utf-8"))
    iso_summary = json.loads((RESULTS / "isolines_total_summary.json").read_text(encoding="utf-8"))
    iso_geojson = json.loads((RESULTS / "isolines_total.geojson").read_text(encoding="utf-8"))
    nuclides = json.loads((RESULTS / "nuclides.json").read_text(encoding="utf-8"))
    nuclides_md = (RESULTS / "nuclides.md").read_text(encoding="utf-8")

    # Original survey coordinates are preserved in the committed results.
    assert manifest["relocation"] is None
    assert manifest["crs"]["source"] == cfg.input.crs
    assert nuclides["coordinates_crs"] == cfg.input.crs

    # Core JSON reports come from the same tool version and configuration.
    assert manifest["tool_version"] == iso_summary["tool_version"] == nuclides["tool_version"]
    assert iso_summary["source"] == cfg.dose.source
    assert iso_summary["smoothing_sigma_m"] == cfg.dose.smoothing_sigma_m

    # Dose layer, isolines summary, and isolines GeoJSON agree.
    dose_layer = next(layer for layer in manifest["layers"] if layer["id"] == "dose")
    iso_layer = next(layer for layer in manifest["layers"] if layer["id"] == "isolines_total")
    assert f"({cfg.dose.source})" in dose_layer["quantity"]
    assert dose_layer["geotiff"]["value_range"]["max"] == pytest.approx(iso_summary["max_uSv_h"], abs=1e-2)
    assert iso_layer["levels"] == list(cfg.isolines.levels_usv_h)
    assert [lv["level_uSv_h"] for lv in iso_summary["levels"]] == list(cfg.isolines.levels_usv_h)
    reached_summary = [lv["level_uSv_h"] for lv in iso_summary["levels"] if lv["reached"]]
    assert iso_layer["levels_reached"] == reached_summary
    assert [f["properties"]["level_uSv_h"] for f in iso_geojson["features"]] == reached_summary
    for lv in iso_summary["levels"]:
        if lv["reached"]:
            feat = next(f for f in iso_geojson["features"] if f["properties"]["level_uSv_h"] == lv["level_uSv_h"])
            assert feat["properties"]["source"] == cfg.dose.source
            assert feat["properties"]["area_m2"] == lv["area_m2"]
            assert feat["properties"]["polygons"] == lv["polygons"]

    # Nuclide verdicts, stripping details, unexplained features, and maps agree.
    configured_names = [n.name for n in cfg.nuclides]
    assert [v["nuclide"] for v in manifest["verdicts"]] == configured_names
    assert [n["name"] for n in nuclides["nuclides"]] == configured_names
    for entry in nuclides["nuclides"]:
        name = entry["name"]
        mv = next(v for v in manifest["verdicts"] if v["nuclide"] == name)
        assert mv["present"] == entry["present"]
        assert mv["method"] == entry["method"]
        assert mv["score"] == pytest.approx(entry["score"], rel=1e-3, abs=1e-2)
        if cfg.stripping.enabled:
            assert "stripping" in entry["details"]

        map_doc = json.loads((RESULTS / "maps" / f"{name}_cps.geojson").read_text(encoding="utf-8"))
        meta = map_doc["metadata"]
        assert meta["present"] == entry["present"]
        assert meta["verdict_method"] == entry["method"]
        assert meta["verdict_score"] == pytest.approx(entry["score"], rel=1e-3, abs=1e-2)
        contours = next(layer for layer in manifest["layers"] if layer["id"] == f"{name}_cps_contours")
        assert contours["levels"] == meta["levels_cps"]
        assert contours["levels_reached"] == [f["properties"]["level_cps"] for f in map_doc["features"]]

    features = nuclides.get("unexplained_features")
    assert isinstance(features, list)
    for feat in features:
        assert f"{round(feat['energy_keV'])} keV" in nuclides_md

    # KMZ contains the exact committed overlay PNGs referenced by manifest.json.
    expected_overlays = sorted(
        layer["overlay"]["path"]
        for layer in manifest["layers"]
        if layer["kind"] == "raster" and layer.get("overlay") is not None
    )
    with zipfile.ZipFile(RESULTS / "results.kmz") as kmz:
        names = kmz.namelist()
        assert names[0] == "doc.kml"
        assert sorted(n for n in names if n != "doc.kml") == expected_overlays
        for overlay in expected_overlays:
            assert kmz.read(overlay) == (RESULTS / overlay).read_bytes()
