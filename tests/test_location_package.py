"""Location packages use real control point coordinates and never silently emit empty calibration data."""

import argparse
import dataclasses
import json
import math
import zipfile

import pytest

from hotspots import __version__
from hotspots import controlpoints as cp
from hotspots.config import load_config
from scripts import make_location_package as package
from scripts import make_ntk_package as ntk
from synthgen.scene import load_scene

CENTRE = (456379.61, 5550317.57)


def candidate(ident, de, dn, source="ČÚZK", sigma=0.14):
    return cp.Candidate(ident, "ground", source, CENTRE[0] + de, CENTRE[1] + dn, sigma, None, "public mark")


@pytest.mark.parametrize("text", ["456379.61,5550317.57", "50.1035069,14.3900936"])
def test_centre_accepts_projected_or_latitude_longitude(text):
    centre = package.parse_centre(text)
    if text.startswith("50."):
        assert package.TO_WGS.transform(*centre) == pytest.approx((14.3900936, 50.1035069), abs=1e-8)
    else:
        assert centre == CENTRE


@pytest.mark.parametrize("text", ["", "1", "1,2,3", "secret,other", "nan,1", "inf,4"])
def test_bad_centre_is_rejected_without_echoing_values(text):
    with pytest.raises(argparse.ArgumentTypeError) as error:
        package.parse_centre(text)
    if text:
        assert text not in str(error.value)


@pytest.mark.parametrize("text", ["51.05,13.74", "48.2082,16.3738", "51.5,-0.1", "40,-74"])
def test_locations_outside_czech_coverage_are_refused(text):
    with pytest.raises(argparse.ArgumentTypeError, match="outside Czech coverage"):
        package.parse_centre(text)


def test_uniform_scaling_preserves_relative_sources_and_strengths():
    original = load_scene(ntk.SCENARIO)
    centre = package.parse_centre("49.1951,16.6068")
    scaled = package.scaled_scene(original, centre, 72)
    assert package.grid_centre(scaled) == pytest.approx(centre, abs=0.001)
    assert scaled.grid.width_m == scaled.grid.height_m == 72
    for old, new in zip(original.sources, scaled.sources, strict=True):
        assert new.e - scaled.grid.x0 == pytest.approx(2 * (old.e - original.grid.x0))
        assert new.n - scaled.grid.y0 == pytest.approx(2 * (old.n - original.grid.y0))
        assert new.strength == old.strength
    assert scaled.background_scale == original.background_scale and scaled.seed == original.seed


@pytest.mark.parametrize("size", [0, -5, math.nan, math.inf, 501])
def test_invalid_size_is_refused(size):
    with pytest.raises(ValueError, match="size must"):
        package.scaled_scene(load_scene(ntk.SCENARIO), CENTRE, size)


def test_pair_prefers_surveyed_marks_and_keeps_check_separate():
    marks = [
        candidate("A", -40, 0),
        candidate("B", 40, 0),
        candidate("C", 0, 40),
        candidate("OSM-1", 0, -100, "OSM", 3),
    ]
    pair, check = package.select_points(marks, CENTRE)
    assert {p.id for p in pair} == {"A", "B"}
    assert check.id == "C" and check not in pair
    assert math.dist((pair[0].easting, pair[0].northing), (pair[1].easting, pair[1].northing)) == 80


def test_no_usable_points_fails_before_writing_output(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "fetch_points", lambda *a: package.select_points([], CENTRE))
    with pytest.raises(ValueError, match="no usable calibration pair"):
        package.build_package(tmp_path / "out", name="empty", centre=CENTRE)
    assert not (tmp_path / "out").exists()


def test_network_outage_falls_back_to_explicitly_marked_osm(monkeypatch):
    monkeypatch.setattr(cp, "sjtsk_transform", lambda *a: type("Transform", (), {"description": "mock"})())
    monkeypatch.setattr(cp, "query_bodova_pole", lambda *a: [])
    monkeypatch.setattr(cp, "query_cadastre", lambda *a: [])
    records = [
        {
            "id": f"OSM-{i}",
            "easting": CENTRE[0] + de,
            "northing": CENTRE[1] + dn,
            "kind": "street lamp",
            "url": "https://www.openstreetmap.org/",
        }
        for i, (de, dn) in enumerate([(-40, 0), (40, 0), (0, 40)])
    ]
    monkeypatch.setattr(package, "query_osm_ground", lambda *a: (records, "snapshot"))
    messages = []
    pair, check, provenance = package.fetch_points(
        CENTRE, load_config(package.ROOT / "config.yaml").controlpoints, messages.append
    )
    assert all(p.source == "OSM" and p.sigma_m == 3 and "OSM FALLBACK" in p.note for p in [*pair, check])
    assert any("OSM fallback" in m for m in messages)
    assert provenance["transformation"] == "mock"


def test_all_service_outages_never_become_empty_success(monkeypatch):
    monkeypatch.setattr(cp, "sjtsk_transform", lambda *a: type("Transform", (), {"description": "mock"})())
    monkeypatch.setattr(cp, "query_bodova_pole", lambda *a: [])
    monkeypatch.setattr(cp, "query_cadastre", lambda *a: [])
    monkeypatch.setattr(package, "query_osm_ground", lambda *a: (None, None))
    with pytest.raises(ValueError, match="no usable calibration pair"):
        package.fetch_points(CENTRE, load_config(package.ROOT / "config.yaml").controlpoints, lambda _: None)


def test_complete_package_manifest_marker_viewer_and_frozen_points(tmp_path, toy_model):
    scenario = json.loads(ntk.SCENARIO.read_text())
    scenario["sources"] = [s for s in scenario["sources"] if s["nuclide"] in toy_model.nuclides]
    source = tmp_path / "scene.json"
    source.write_text(json.dumps(scenario))
    base = load_config(package.ROOT / "config.yaml")
    config = dataclasses.replace(
        base,
        controlpoints=dataclasses.replace(base.controlpoints, orthophoto_url=None),
        view3d=dataclasses.replace(base.view3d, dem_url=None, dsm_url=None, orthophoto_url=None, geocode_url=None),
    )
    out = tmp_path / "demo"
    folder = package.build_package(
        out,
        name="test-demo",
        centre=CENTRE,
        size=12,
        scenario=source,
        control_points=ntk.CONTROL_POINTS,
        model=toy_model,
        config=config,
        log=lambda _: None,
    )
    manifest = json.loads((folder / "manifest.json").read_text())
    assert manifest["synthetic"] and manifest["site"] == "site.json"
    assert manifest["synthetic_notice"] == package.NOTICE
    assert all(layer["title"].startswith("SYNTHETIC - ") for layer in manifest["layers"])
    assert manifest["control_points"]["geojson"] == "control_points.geojson"
    assert (folder / "view3d/index.html").is_file()
    scene = json.loads((folder / "view3d/scene.json").read_text())
    assert scene["app_version"] == __version__
    assert f'<meta name="application-version" content="{__version__}">' in (folder / "view3d/index.html").read_text()
    site = json.loads((folder / "site.json").read_text())
    assert site["synthetic"] and site["relocation"] is None
    assert site["markers"][0]["id"] == "TEST"
    assert len(site["controlPoints"]) == 3 and all(p["id"] != "TEST" for p in site["controlPoints"])
    frozen = json.loads(ntk.CONTROL_POINTS.read_text())
    assert site["controlPoints"][0]["utm"] == frozen["calibration"][0]["utm"]
    points = json.loads((out / "control-points.json").read_text())
    assert points["check_point"]["id"].startswith("CHECK-")
    again = package.frozen_points(out / "control-points.json", CENTRE)
    assert len(again[0]) == 2 and again[1].id == points["check_point"]["id"]
    build = json.loads((out / "package-build.json").read_text())
    assert build["tool_version"] == __version__ and build["files_sha256"]
    with zipfile.ZipFile(folder.parent / f"{folder.name}.zip") as archive:
        assert f"{folder.name}/view3d/index.html" in archive.namelist()
    with pytest.raises(ValueError, match="absent or an empty"):
        package.build_package(out, name="test-demo", centre=CENTRE)


def test_all_mode_reuses_results_without_regenerating_and_builds_other_locations(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(package, "build_package", lambda *a, **kw: calls.append((a, kw)))
    package.main(["--all"])
    assert [kw["name"] for _, kw in calls] == ["ntk-technicka", "karlovo-namesti"]
    assert calls[0][1]["control_points"] == ntk.CONTROL_POINTS
    assert calls[1][1]["control_points"] is None


def test_cli_refuses_unsafe_output_and_invalid_size(tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        package.main(["--name", "new", "--center", "50.1,14.4", "--out", str(tmp_path)])
    calls = []
    monkeypatch.setattr(package, "build_package", lambda *a, **kw: calls.append(kw))
    package.main(["--name", "new", "--center", "50.1,14.4", "--size", "0"])
    assert calls[0]["size"] == 0  # The builder rejects this value; the CLI must not silently replace it with 36.
