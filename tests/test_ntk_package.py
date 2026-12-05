"""NTK site comparison and synthetic package builder; every network access is mocked or forbidden."""

import json
import math
import re
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import pytest
from pyproj import Transformer

from hotspots import controlpoints as cp
from hotspots.config import ControlPointsConfig
from scripts import compare_ntk_sites as compare
from scripts import make_ntk_package as package
from synthgen.scene import load_scene

ROOT = Path(__file__).resolve().parents[1]
TO_SJTSK = Transformer.from_crs("EPSG:3045", "EPSG:5514", always_xy=True)
TO_SITE = Transformer.from_crs("EPSG:4326", "EPSG:3045", always_xy=True)
EXACT = cp.SjtskTransform(
    lambda x, y: Transformer.from_crs("EPSG:5514", "EPSG:3045", always_xy=True).transform(x, y), "test grid", 0.0, True
)
SWIFT_LOOKUP = ROOT / "app/HotspotCore/Sources/HotspotCore/NearbyControlPoints.swift"


def centre(key):
    area = next(a for a in compare.CANDIDATES if a.key == key)
    east, north = TO_SITE.transform(area.lon, area.lat)
    return float(east), float(north)


def offline(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("network access")

    monkeypatch.setattr(cp, "fetch", refuse)
    monkeypatch.setattr("urllib.request.urlopen", refuse)


# ------------------------------------------------------------------------------------------- comparison


def test_osm_filter_matches_the_ipad_lookup():
    swift = SWIFT_LOOKUP.read_text(encoding="utf-8")
    block = re.search(r"let filters = \[(.*?)\]\n", swift, re.S).group(1)
    swift_filters = [f.replace('\\"', '"') for f in re.findall(r'"((?:[^"\\]|\\.)*)"', block)]
    assert swift_filters == list(compare.OSM_FILTERS)
    assert "out body 200" in compare.overpass_query(14.39, 50.1, 120)
    assert "(around:120,50.100000,14.390000)" in compare.overpass_query(14.39, 50.1, 120)


def test_overpass_elements_keep_ground_features_only():
    document = {
        "osm3s": {"timestamp_osm_base": "2026-12-05T13:42:50Z"},
        "elements": [
            {"type": "node", "id": 1, "lat": 50.1035, "lon": 14.3901, "tags": {"highway": "street_lamp", "ref": "1"}},
            {"type": "node", "id": 2, "lat": 50.1036, "lon": 14.3902, "tags": {"emergency": "fire_hydrant"}},
            {"type": "node", "id": 3, "lat": 50.1036, "lon": 14.3902, "tags": {"amenity": "bench"}},
            {"type": "way", "id": 4, "tags": {"highway": "street_lamp"}},
        ],
    }
    found = compare.parse_overpass(document, TO_SITE)
    assert [(p["id"], p["kind"], p["ref"]) for p in found] == [
        ("OSM-1", "street lamp", "1"),
        ("OSM-2", "fire hydrant", None),
    ]
    assert found[0]["sigma_m"] == compare.OSM_SIGMA_M
    with pytest.raises(cp.ControlPointsError):
        compare.parse_overpass({"remark": "runtime error", "elements": []}, TO_SITE)


def fake_services(geodetic, lamps, requests, bodova_fails=False):
    """BodovaPole PPBP returns ``geodetic`` (EPSG:3045) points, no cadastral area, OSM fails once then ``lamps``."""
    state = {"overpass_failed": False}

    def fetch(url, params, timeout, data=None):
        requests.append(url)
        host = urlparse(url).hostname
        if host == "overpass.test":
            if not state["overpass_failed"]:
                state["overpass_failed"] = True
                raise OSError("busy")
            elements = [
                {"type": "node", "id": i, "lat": lat, "lon": lon, "tags": {"highway": "street_lamp"}}
                for i, (lon, lat) in enumerate(lamps, start=1)
            ]
            return json.dumps({"osm3s": {"timestamp_osm_base": "T"}, "elements": elements}).encode()
        if url.endswith("/42/query"):
            if bodova_fails:
                raise OSError("down")
            features = []
            for number, (east, north) in enumerate(geodetic, start=1):
                x, y = TO_SJTSK.transform(east, north)
                features.append(
                    {"attributes": {"CISLO_KU": 729272, "CISLO": number, "PRESNOST": 3}, "geometry": {"x": x, "y": y}}
                )
            return json.dumps({"features": features}).encode()
        if "/BodovaPole/" in url:
            return b'{"features": []}'
        if url.endswith("/RUIAN/MapServer/7/query"):
            return b'{"features": []}'
        raise AssertionError(f"unexpected request {url}")

    return fetch


OPTIONS = ControlPointsConfig(network=True, overpass_urls=("https://overpass.test/a", "https://overpass.test/b"))


def test_comparison_counts_both_areas_and_prefers_marks_close_to_the_area(monkeypatch):
    park, university = centre("park"), centre("universities")
    # Two marks 40 m from the park centre on opposite sides; three marks 80-110 m from the university centre.
    geodetic = [
        (park[0], park[1] - 40),
        (park[0] - 40, park[1]),
        (university[0] + 80, university[1] + 30),
        (university[0] + 60, university[1] + 70),
        (university[0], university[1] - 110),
    ]
    lamps = [(14.3901, 50.10353), (14.39115, 50.10351)]
    requests = []
    monkeypatch.setattr(cp, "fetch", fake_services(geodetic, lamps, requests))
    messages = []
    report = compare.compare_sites(OPTIONS, EXACT, log=messages.append)
    assert report["chosen"] == "park"
    assert report["incomplete_sources"] == []
    assert report["transformation"] == "test grid"
    park_summary = report["sites"]["park"]["summary"]
    uni_summary = report["sites"]["universities"]["summary"]
    assert park_summary["geodetic_within_app_radius"] == 2
    assert uni_summary["geodetic_within_app_radius"] == 0
    assert uni_summary["geodetic"] >= 3
    assert park_summary["cadastral"] == 0 and report["sites"]["park"]["cadastral"] == []
    assert park_summary["geodetic_distribution"]["quadrants"] == ["SW", "NW"]
    assert park_summary["osm_ground"] == 2
    # The first Overpass server failed, the error is kept, the second one answered.
    park_messages = report["sites"]["park"]["messages"]
    assert any("overpass.test/a) unavailable (OSError)" in m for m in park_messages)
    assert report["sites"]["park"]["osm_snapshot"] == "T"
    assert all(p["distance_m"] <= compare.RADIUS_M for p in report["sites"]["universities"]["geodetic"])
    json.dumps(report)  # serialisable


def test_failed_registry_is_null_not_empty_and_blocks_the_choice(monkeypatch):
    requests = []
    monkeypatch.setattr(cp, "fetch", fake_services([], [], requests, bodova_fails=True))
    report = compare.compare_sites(OPTIONS, EXACT, log=lambda _: None)
    assert report["sites"]["park"]["geodetic"] is None
    assert report["sites"]["park"]["summary"]["geodetic"] is None
    assert report["chosen"] is None
    assert "park:geodetic" in report["incomplete_sources"]


def test_osm_outage_is_reported_after_all_rounds(monkeypatch):
    def fetch(url, params, timeout, data=None):
        raise OSError("busy")

    monkeypatch.setattr(cp, "fetch", fetch)
    pauses, messages = [], []
    area = compare.CANDIDATES[0]
    found, snapshot = compare.query_osm_ground(OPTIONS, area, TO_SITE, messages.append, rounds=2, pause=pauses.append)
    assert found is None and snapshot is None
    assert pauses == [compare.OVERPASS_PAUSE_S]
    assert len(messages) == 4


def summary(within, total, quadrants=(), baseline=0.0, osm=0):
    return {
        "summary": {
            "geodetic": total,
            "geodetic_within_app_radius": within,
            "cadastral": 0,
            "cadastral_within_app_radius": 0,
            "osm_ground": osm,
            "osm_ground_within_app_radius": osm,
            "geodetic_distribution": {"quadrants": list(quadrants), "max_baseline_m": baseline},
        },
        "geodetic": [],
        "cadastral": [],
        "osm_ground": [],
    }


def test_choice_ranks_close_marks_then_count_then_spread_and_refuses_ties():
    assert compare.choose({"a": summary(2, 3), "b": summary(0, 4)}) == "a"
    assert compare.choose({"a": summary(1, 2, ["NE"]), "b": summary(1, 2, ["NE", "SW"])}) == "b"
    assert compare.choose({"a": summary(1, 2, osm=3), "b": summary(1, 2, osm=3)}) is None


# ---------------------------------------------------------------------------------------------- package


def test_committed_scenario_is_centred_on_the_chosen_park_area():
    scene = load_scene(package.SCENARIO)
    east, north = package.grid_centre(scene)
    assert math.dist((east, north), centre("park")) < 0.01
    assert (scene.grid.nx, scene.grid.ny, scene.grid.step_m) == (37, 37, 1.0)


def test_committed_control_points_are_real_separated_and_outside_the_grid():
    scene = load_scene(package.SCENARIO)
    calibration, check, provenance = package.load_control_points(package.CONTROL_POINTS, package.grid_centre(scene))
    assert [p["id"] for p in calibration] == ["PPBP-729272-1055", "PPBP-729272-539"]
    assert check["id"] == "CHECK-PPBP-729272-1054"
    assert provenance["queried_at"].startswith("2026-12-05")
    x0, y0 = scene.grid.x0, scene.grid.y0
    for point in [*calibration, check]:
        east, north = point["utm"]["easting"], point["utm"]["northing"]
        inside = x0 <= east <= x0 + scene.grid.width_m and y0 <= north <= y0 + scene.grid.height_m
        assert not inside, point["id"]
        assert point["sigma"] == pytest.approx(math.hypot(0.14, 0.035), abs=1e-3)


def write_points(tmp_path, calibration, check):
    path = tmp_path / "points.json"
    path.write_text(json.dumps({"calibration": calibration, "independent_check": check}), encoding="utf-8")
    return path


def point(ident, east, north, sigma=0.1):
    return {"id": ident, "utm": {"easting": east, "northing": north}, "sigma": sigma, "kind": "ground"}


@pytest.mark.parametrize(
    ("calibration", "check", "message"),
    [
        ([point("A", 0, 0)], point("CHECK-C", 0, 50), "two calibration"),
        ([point("A", 0, 0), point("B", 10, 0)], point("CHECK-C", 0, 50), "closer than"),
        ([point("A", 0, 0), point("B", 40, 0)], point("CHECK-A", 0, 50), "must not also be"),
        ([point("A", 0, 0), point("B", 40, 0)], point("C", 0, 50), "only the independent check"),
        ([point("A", 0, 0), point("B", 40, 0, sigma=0)], point("CHECK-C", 0, 50), "positive sigma"),
        ([point("A", 0, 0), point("B", 400, 0)], point("CHECK-C", 0, 50), "farther than"),
    ],
)
def test_control_point_file_is_validated(tmp_path, calibration, check, message):
    with pytest.raises(ValueError, match=message):
        package.load_control_points(write_points(tmp_path, calibration, check), (0.0, 0.0))


@pytest.fixture
def small_ntk_scenario(tmp_path):
    """A 12 m grid with the same centre as the committed scenario and the nuclides of the toy model."""
    scene = load_scene(package.SCENARIO)
    east, north = package.grid_centre(scene)
    path = tmp_path / "ntk_small.json"
    document = {
        "description": "SYNTHETIC test scene",
        "seed": 5,
        "origin": {"e": east - 6, "n": north - 6},
        "size_m": 12,
        "step_m": 1,
        "sources": [{"nuclide": "Cs-137", "x_m": 4, "y_m": 7}, {"nuclide": "Co-60", "x_m": 9, "y_m": 3}],
    }
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_package_is_built_offline_flagged_and_keeps_real_points(toy_model, small_ntk_scenario, tmp_path, monkeypatch):
    offline(monkeypatch)
    out = tmp_path / "ntk"
    folder = package.build_package(out, scenario=small_ntk_scenario, model=toy_model, log=lambda _: None)
    assert folder == out / "ipad" / package.PACKAGE_NAME

    frozen = json.loads(package.CONTROL_POINTS.read_text(encoding="utf-8"))
    site = json.loads((folder / "site.json").read_text(encoding="utf-8"))
    # By default the grid is centred exactly on the team's NTK test point; the ČÚZK points do not move.
    scene = package.centred_scene(load_scene(small_ntk_scenario), package.NTK_TEST_POINT)
    east, north = package.NTK_TEST_POINT
    assert package.grid_centre(scene) == (pytest.approx(east, abs=1e-6), pytest.approx(north, abs=1e-6))
    assert site["synthetic"] is True and site["relocation"] is None and site["schemaVersion"] == 1
    assert site["origin"] == {"easting": pytest.approx(east), "northing": pytest.approx(north)}
    expected = [*frozen["calibration"], frozen["independent_check"]]
    assert [(p["id"], p["utm"]) for p in site["controlPoints"]] == [(p["id"], p["utm"]) for p in expected]
    # The TEST marker is separate from the control points, so it never reaches calibration or the capture list.
    assert [(m["id"], m["name"], m["utm"]) for m in site["markers"]] == [
        ("TEST", "TEST", {"easting": pytest.approx(east), "northing": pytest.approx(north)})
    ]
    assert all(p["id"] != "TEST" for p in site["controlPoints"])

    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["synthetic"] is True and "NOT MEASURED" in manifest["synthetic_notice"]
    assert manifest["site"] == "site.json" and manifest["relocation"] is None
    # Cards in the app: description sheet links and the committed orthophoto crops of every point.
    links = manifest["control_points"]
    assert links["geojson"] == "control_points.geojson"
    assert set(links["images"]) == {p["id"] for p in site["controlPoints"]}
    assert all((folder / path).is_file() for path in links["images"].values())
    assert manifest["layers"] and all(layer["title"].startswith("SYNTHETIC - ") for layer in manifest["layers"])
    bounds = manifest["grid"]["bounds_projected"]
    assert bounds["west"] == pytest.approx(scene.grid.x0 - 0.5)
    assert bounds["south"] == pytest.approx(scene.grid.y0 - 0.5)
    for layer in manifest["layers"]:
        for key in ("geojson", "geotiff", "overlay"):
            if key in layer:
                assert (folder / layer[key]["path"]).is_file()
    geojsons = sorted(folder.rglob("*.geojson"))
    assert geojsons
    for path in geojsons:
        document = json.loads(path.read_text(encoding="utf-8"))
        assert document["synthetic"] is True
        assert all(feature["properties"]["synthetic"] is True for feature in document["features"])

    truth = json.loads((folder / "synthetic_truth" / "truth.json").read_text(encoding="utf-8"))
    assert truth["grid"]["x0"] == pytest.approx(east - 6) and truth["grid"]["y0"] == pytest.approx(north - 6)
    assert [(s["x_m"], s["y_m"]) for s in truth["sources"]] == [(4, 7), (9, 3)]
    notice = (folder / "README-SYNTHETIC-DATA.txt").read_text(encoding="utf-8")
    assert "NOT A MEASUREMENT" in notice and f"E {east:.2f}, N {north:.2f}" in notice
    with zipfile.ZipFile(folder.parent / f"{package.PACKAGE_NAME}.zip") as archive:
        names = archive.namelist()
    assert f"{package.PACKAGE_NAME}/manifest.json" in names and f"{package.PACKAGE_NAME}/site.json" in names
    build = json.loads((out / "package-build.json").read_text(encoding="utf-8"))
    assert build["scale"] == 1 and build["relocation"] is None and build["synthetic"] is True
    assert build["independent_check_id"] == "CHECK-PPBP-729272-1054"
    assert build["grid_centre"] == {"easting": pytest.approx(east), "northing": pytest.approx(north)}
    original_east, original_north = package.grid_centre(load_scene(small_ntk_scenario))
    assert build["scenario_shift_m"] == {
        "dE": pytest.approx(east - original_east, abs=1e-3),
        "dN": pytest.approx(north - original_north, abs=1e-3),
    }

    with pytest.raises(ValueError, match="absent or an empty"):
        package.build_package(out, scenario=small_ntk_scenario, model=toy_model, log=lambda _: None)


def test_cli_refuses_output_outside_the_ignored_folder(tmp_path):
    with pytest.raises(SystemExit):
        package.main(["--out", str(tmp_path / "elsewhere")])
    with pytest.raises(SystemExit):
        package.main(["--out", str(package.OUTPUT_ROOT)])


def test_default_centre_is_the_team_test_point_near_the_committed_grid():
    scene = load_scene(package.SCENARIO)
    moved = package.centred_scene(scene, package.NTK_TEST_POINT)
    assert package.NTK_TEST_POINT == (456379.61, 5550317.57)
    assert math.dist(package.grid_centre(scene), package.NTK_TEST_POINT) == pytest.approx(5.2, abs=0.1)
    assert package.grid_centre(moved) == (pytest.approx(456379.61, abs=1e-6), pytest.approx(5550317.57, abs=1e-6))
    # A pure translation: same grid size and step, every source keeps its place relative to the grid.
    assert (moved.grid.nx, moved.grid.ny, moved.grid.step_m) == (scene.grid.nx, scene.grid.ny, scene.grid.step_m)
    relative = [(s.nuclide, s.e - scene.grid.x0, s.n - scene.grid.y0, s.strength) for s in scene.sources]
    moved_relative = [(s.nuclide, s.e - moved.grid.x0, s.n - moved.grid.y0, s.strength) for s in moved.sources]
    assert moved_relative == [(n, pytest.approx(x), pytest.approx(y), w) for n, x, y, w in relative]
    # The real control points stay usable around the moved grid.
    calibration, check, _ = package.load_control_points(package.CONTROL_POINTS, package.grid_centre(moved))
    assert calibration and check
    marker = package.test_marker(moved)
    assert marker["id"] == marker["name"] == "TEST"
    assert marker["utm"] == {"easting": 456379.61, "northing": 5550317.57}


def test_centre_is_validated():
    scene = load_scene(package.SCENARIO)
    east, north = package.grid_centre(scene)
    with pytest.raises(ValueError, match="farther than"):
        package.centred_scene(scene, (east + package.MAX_CENTRE_SHIFT_M + 1, north))
    with pytest.raises(ValueError, match="finite"):
        package.centred_scene(scene, (math.nan, north))
    assert package.parse_centre("456379.61,5550317.57") == (456379.61, 5550317.57)
    for text in ("456379.61", "1,2,3", "a,b", "nan,1", "inf,1"):
        with pytest.raises(package.argparse.ArgumentTypeError):
            package.parse_centre(text)


def test_cli_passes_the_centre_and_rejects_a_bad_one(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(package, "build_package", lambda output, **kwargs: calls.append((output, kwargs)))
    out = package.OUTPUT_ROOT / "ntk-cli-test"
    package.main(["--out", str(out)])
    package.main(["--out", str(out), "--center", "456380,5550320"])
    assert [kwargs["centre"] for _, kwargs in calls] == [package.NTK_TEST_POINT, (456380.0, 5550320.0)]
    with pytest.raises(SystemExit):
        package.main(["--out", str(out), "--center", "456380"])


def test_moved_package_omits_stale_grid_relative_directions():
    centre = (package.NTK_TEST_POINT[0] + 50, package.NTK_TEST_POINT[1])
    calibration, check, _ = package.load_control_points(package.CONTROL_POINTS, centre)
    original = json.loads(package.CONTROL_POINTS.read_text(encoding="utf-8"))
    for actual, frozen in zip(
        [*calibration, check], [*original["calibration"], original["independent_check"]], strict=True
    ):
        assert "of the grid centre" not in actual["note"]
        assert "of the synthetic grid" not in actual["note"]
        assert actual["utm"] == frozen["utm"]
        assert package.description_url(actual["note"]) == package.description_url(frozen["note"])
    assert "INDEPENDENT CHECK, do not sample" in check["note"]
