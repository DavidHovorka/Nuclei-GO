"""Control point step: parsing of the ČÚZK and OSM responses, selection and outputs; all HTTP is mocked."""

import io
import json
import math
import zipfile
from urllib.parse import urlparse

import numpy as np
import pytest
from PIL import Image
from pyproj import Transformer
from survey_helpers import ORIGIN, survey_frame

from hotspots import controlpoints as cp
from hotspots.config import ConfigError, ControlPointsConfig, load_config
from hotspots.export import control_point_links
from hotspots.pipeline import run

STEP = 2.0
NCOLS, NROWS = 9, 7
# Area of the test grid: half a step beyond the outer nodes.
WEST, SOUTH = ORIGIN[0] - STEP / 2, ORIGIN[1] - STEP / 2
EAST, NORTH = ORIGIN[0] + (NCOLS - 0.5) * STEP, ORIGIN[1] + (NROWS - 0.5) * STEP
AREA = cp.Area(WEST, SOUTH, EAST, NORTH)
TO_SJTSK = Transformer.from_crs("EPSG:3045", "EPSG:5514", always_xy=True)
HELMERT = cp.SjtskTransform(
    lambda x, y: Transformer.from_crs("EPSG:5514", "EPSG:3045", always_xy=True).transform(x, y),
    "Helmert S-JTSK to ETRS89 (no grid)",
    1.0,
    False,
)
EXACT = cp.SjtskTransform(HELMERT.convert, "test grid", 0.0, True)


def sjtsk(easting, northing):
    x, y = TO_SJTSK.transform(easting, northing)
    return float(x), float(y)


def options(**changes):
    return ControlPointsConfig(network=True, **changes)


def ground(ident, easting, northing, sigma=0.14):
    return cp.Candidate(ident, "ground", "test", easting, northing, sigma, None, "note")


def target(ident, easting, northing, prominence=3):
    return cp.Candidate(ident, "distantTarget", "OSM", easting, northing, 2.0, None, "note", prominence=prominence)


# ------------------------------------------------------------------------------------------------ geometry


def test_area_edge_distance_and_side():
    area = cp.Area(0, 0, 100, 100)
    assert area.edge_distance(50, 120) == pytest.approx(20) and area.side(50, 120) == "north"
    assert area.edge_distance(-10, 50) == pytest.approx(10) and area.side(-10, 50) == "west"
    assert area.edge_distance(130, -40) == pytest.approx(50) and area.side(130, -40) == "south"
    assert area.edge_distance(50, 10) == pytest.approx(-10) and area.side(50, 10) is None


def test_offline_transform_falls_back_to_helmert_with_its_accuracy():
    messages = []
    transform = cp.sjtsk_transform(False, messages.append)
    assert not transform.grid_based and transform.accuracy_m >= 0.5
    e, n = transform.convert(np.array([-743100.0]), np.array([-1041950.0]))
    # The ČÚZK grid gives 458173.749, 5549532.377 for this point in Prague; Helmert differs by decimetres.
    assert math.hypot(e[0] - 458173.749, n[0] - 5549532.377) < 2
    assert any("without the ČÚZK correction grid" in m for m in messages)


# -------------------------------------------------------------------------------------------------- parsing


def test_bodova_pole_response_is_parsed_with_sigma_and_link():
    x, y = sjtsk(458200.0, 5549420.0)
    document = {
        "features": [
            {
                "attributes": {
                    "CISLO_KU": 730122,
                    "CISLO": 638,
                    "PRESNOST": None,
                    "GEODETICKE_UDAJE": "https://geoportal.cuzk.cz/mistopis2/x?HID=1",
                    "NAZEV_KU": "Holešovice",
                },
                "geometry": {"x": x, "y": y},
            },
            {"attributes": {"CISLO": 1}, "geometry": {}},  # no geometry: skipped
        ]
    }
    (point,) = cp.parse_bodova_pole("PPBP", document, HELMERT)
    assert point.id == "PPBP-730122-638" and point.kind == "ground"
    assert point.easting == pytest.approx(458200.0, abs=0.01) and point.northing == pytest.approx(5549420.0, abs=0.01)
    assert point.sigma_m == pytest.approx(math.hypot(0.14, 1.0), abs=1e-3)  # transformation error included
    assert point.description_url.startswith("https://geoportal.cuzk.cz/")
    assert "Holešovice" in point.note and point.quality.startswith("PRESNOST empty")

    trig = {"features": [{"attributes": {"ZTLTL": "1425", "CISLO": 149}, "geometry": {"x": x, "y": y}}]}
    (point,) = cp.parse_bodova_pole("ZPBP", trig, EXACT)
    assert point.id == "ZPBP-1425-149" and point.sigma_m == pytest.approx(0.02)


def test_bodova_pole_error_response_is_rejected():
    with pytest.raises(cp.ControlPointsError):
        cp._json(b'{"error": {"code": 400}}')
    with pytest.raises(cp.ControlPointsError):
        cp.parse_bodova_pole("PPBP", {"nothing": 1}, EXACT)


def vfk_archive(rows):
    """A VFK ZIP with a SOBR table; ``rows`` are (number, easting, northing, quality code text, state)."""
    lines = [
        '&HVERZE;"6.1"',
        "&BSOBR;ID N30;STAV_DAT N2;KATUZE_KOD N6;CISLO_ZPMZ N5;CISLO_TL N4;CISLO_BODU N12;UPLNE_CISLO N12;"
        "SOURADNICE_Y N10.2;SOURADNICE_X N10.2;KODCHB_KOD N2",
    ]
    for number, easting, northing, code, state in rows:
        x, y = sjtsk(easting, northing)
        lines.append(f"&DSOBR;{number}101;{state};730122;451;;{number};451{number:04d};{-x:.2f};{-y:.2f};{code}")
    lines.append("&K")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("730122.vfk", "\r\n".join(lines).encode("cp1250"))
    return buffer.getvalue()


def test_vfk_points_keep_only_accepted_quality_codes():
    envelope = cp._sjtsk_envelope(AREA.expanded(100))
    payload = vfk_archive(
        [
            (1, WEST - 10, SOUTH + 5, "3", 0),
            (2, WEST - 12, SOUTH + 6, "4", 0),
            (3, WEST - 14, SOUTH + 7, "", 0),  # unknown quality: dropped
            (4, WEST - 16, SOUTH + 8, "8", 0),  # KMD: not accepted
            (5, WEST - 18, SOUTH + 9, "3", 1),  # not the current state
            (6, WEST - 5000, SOUTH, "3", 0),  # outside the envelope
        ]
    )
    points, counts = cp.parse_vfk_points(payload, envelope, EXACT, (3, 4))
    assert [p.id for p in points] == ["KN-730122-451-1", "KN-730122-451-2"]
    assert [p.sigma_m for p in points] == [0.14, 0.26]
    assert [p.quality for p in points] == ["KK 3", "KK 4"]
    assert points[0].easting == pytest.approx(WEST - 10, abs=0.01)
    assert counts == {"3": 1, "4": 1, "empty": 1, "8": 1}


def test_vfk_without_sobr_table_is_an_error():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("1.vfk", b'&HVERZE;"6.1"\r\n')
    with pytest.raises(cp.ControlPointsError):
        cp.parse_vfk_points(buffer.getvalue(), (0, 0, 1, 1), EXACT, (3,))


def test_vfk_months_go_back_across_new_year():
    assert cp._vfk_months(cp.dt.date(2026, 2, 15), 3) == ["20260201", "20260101", "20251201"]


def test_osm_prominence_ranks_landmarks_and_skips_clutter():
    assert cp.osm_prominence({"man_made": "chimney"}) == 0
    assert cp.osm_prominence({"man_made": "mast", "tower:type": "lighting", "height": "40"}) == 0
    assert cp.osm_prominence({"power": "tower"}) == 2
    landmark = {"man_made": "tower", "tower:type": "observation", "height": "60 m", "name": "Rozhledna"}
    assert cp.osm_prominence(landmark) == 5


def test_osm_elements_become_distant_targets():
    to_site = Transformer.from_crs("EPSG:4326", "EPSG:3045", always_xy=True)
    centre = AREA.centre
    document = {
        "elements": [
            {
                "type": "way",
                "id": 7,
                "center": {"lat": 50.087, "lon": 14.395},
                "tags": {"man_made": "tower", "tower:type": "bell_tower", "height": "30", "name": "Věž"},
            },
            {"type": "node", "id": 8, "lat": 50.1, "lon": 14.4, "tags": {"power": "tower"}},
            {"type": "node", "id": 9, "tags": {"man_made": "mast"}},  # no position
        ]
    }
    tower, pylon = cp.parse_osm(document, to_site, centre, 2.0)
    assert tower.id == "OSM-W7" and tower.kind == "distantTarget" and tower.sigma_m == 2.0
    assert tower.note.startswith("bell tower 'Věž' 30 m tall") and "bell tower tower" not in tower.note
    assert tower.description_url == "https://www.openstreetmap.org/way/7"
    assert pylon.id == "OSM-N8" and "high-voltage pylon" in pylon.note


# ------------------------------------------------------------------------------------------------ selection


def test_assessment_bands_and_hotspots():
    opts = options(hotspot_clearance_m=10)
    hot = np.array([[EAST, NORTH]])
    assessments = {
        name: cp.assess(ground(name, e, n), AREA, hot, opts)
        for name, e, n in (
            ("inside", WEST + 1, SOUTH + 1),
            ("near", WEST - 2, SOUTH + 5),
            ("band", WEST - 20, SOUTH + 5),
            ("fallback", WEST - 70, SOUTH + 5),
            ("far", WEST - 200, SOUTH + 5),
            ("hot", EAST + 1, NORTH + 6),
        )
    }
    assert assessments["inside"].reason == "inside the survey area"
    assert assessments["near"].reason == "outside the search band"
    assert assessments["band"].eligible and assessments["band"].band == "preferred"
    assert assessments["fallback"].eligible and assessments["fallback"].band == "fallback"
    assert assessments["far"].reason == "outside the search band"
    assert assessments["hot"].reason == "too close to a hotspot"

    near_target = cp.assess(target("t", WEST - 100, SOUTH), AREA, hot, opts)
    plain = cp.assess(target("p", WEST - 2000, SOUTH, prominence=0), AREA, hot, opts)
    good = cp.assess(target("g", WEST - 2000, SOUTH), AREA, hot, opts)
    assert near_target.reason == "outside the target range" and plain.reason == "not prominent enough"
    assert good.eligible and good.bearing_deg == pytest.approx(270, abs=1)


def test_hotspot_nodes_use_the_threshold():
    grid = type("G", (), {"easting": np.array([0.0, 1.0]), "northing": np.array([10.0, 11.0])})()
    dose = np.array([[0.5, 2.0], [np.nan, 1.0]])
    np.testing.assert_array_equal(cp.hotspot_nodes(grid, dose, 1.0), [[1.0, 10.0]])


def test_ground_selection_covers_two_sides_before_lower_sigma():
    opts = options(max_ground_points=3)
    candidates = [
        ground("S1", WEST + 4, SOUTH - 10, 0.14),
        ground("S2", EAST - 4, SOUTH - 12, 0.14),
        ground("S3", WEST + 9, SOUTH - 15, 0.14),
        ground("E1", EAST + 10, NORTH - 2, 0.26),
        ground("FAR", WEST - 80, SOUTH, 0.02),  # fallback band: not used while the preferred band suffices
    ]
    assessments = {c.id: cp.assess(c, AREA, np.empty((0, 2)), opts) for c in candidates}
    chosen = [c.id for c in cp.select_ground(candidates, assessments, opts)]
    assert chosen[:2] == ["S1", "E1"] and chosen[2] == "S2"  # second side first, then the widest spread
    assert "FAR" not in chosen


def test_ground_selection_uses_fallback_band_when_needed():
    opts = options()
    candidates = [ground("S1", WEST + 4, SOUTH - 10), ground("FAR", EAST + 70, NORTH)]
    assessments = {c.id: cp.assess(c, AREA, np.empty((0, 2)), opts) for c in candidates}
    assert {c.id for c in cp.select_ground(candidates, assessments, opts)} == {"S1", "FAR"}


def test_target_selection_spreads_bearings():
    opts = options(max_targets=2)
    candidates = [
        target("A", AREA.centre[0], AREA.centre[1] + 2000, 4),
        target("B", AREA.centre[0] + 100, AREA.centre[1] + 2000, 4),  # 3 degrees from A
        target("C", AREA.centre[0] + 2000, AREA.centre[1], 3),
    ]
    assessments = {c.id: cp.assess(c, AREA, np.empty((0, 2)), opts) for c in candidates}
    assert [c.id for c in cp.select_targets(candidates, assessments, opts)] == ["A", "C"]


def test_duplicate_ids_are_renamed():
    assert [c.id for c in cp.dedupe([ground("X", 0, 0), ground("X", 1, 1)])] == ["X", "X-2"]


# -------------------------------------------------------------------------------------------------- outputs


def test_site_document_matches_the_app_schema():
    document = cp.site_document(AREA, [ground("A", 1.0, 2.0), target("T", 3.0, 4.0)])
    assert set(document) == {"schemaVersion", "origin", "controlPoints", "relocation"}
    assert document["schemaVersion"] == 1 and document["relocation"] is None
    assert document["origin"] == {"easting": round(AREA.centre[0], 3), "northing": round(AREA.centre[1], 3)}
    for point in document["controlPoints"]:
        assert set(point) == {"id", "utm", "sigma", "kind", "note"}
        assert set(point["utm"]) == {"easting", "northing"} and point["sigma"] > 0
    assert [p["kind"] for p in document["controlPoints"]] == ["ground", "distantTarget"]


def test_crop_has_crosshair_and_keeps_the_size():
    rgb = np.full((128, 128, 3), 90, dtype=np.uint8)
    with Image.open(io.BytesIO(cp.render_crop(rgb, "PPBP-1-2", 30.0))) as image:
        pixels = np.asarray(image.convert("RGB"))
    assert pixels.shape == (128, 128, 3)
    centre_row = pixels[64, 20:108]
    assert (np.abs(centre_row.astype(int) - [255, 220, 0]).sum(axis=1) < 60).any()  # yellow arm
    assert (pixels[64, 64] == 90).all()  # the point itself stays visible


# -------------------------------------------------------------------------------------------- end to end


CONFIG = """
input: {csv: data.csv}
overview: {basemap: null}
isolines: {levels_uSv_h: [1, 10]}
controlpoints:
  network: true
  hotspot_clearance_m: 10
  overpass_urls: [https://overpass.test/a, https://overpass.test/b]
"""


@pytest.fixture
def survey(tmp_path):
    frame, _ = survey_frame(ncols=NCOLS, nrows=NROWS, step=STEP, channels=8)
    frame["H10"] = 1e-7  # 0.1 uSv/h everywhere ...
    hot = (frame["X"] == frame["X"].max()) & (frame["Y"] == frame["Y"].max())
    frame.loc[hot, "H10"] = 2e-5  # ... except a 20 uSv/h hotspot in the north-east corner
    frame.to_csv(tmp_path / "data.csv", index=False)
    (tmp_path / "config.yaml").write_text(CONFIG)
    return load_config(tmp_path / "config.yaml")


def fake_services(requests, overpass_fails=1):
    # West of the area, inside it, and 7 m beyond the north-east corner next to the hotspot.
    ppbp = [(458100.0, 5549470.0, 1), (458135.0, 5549490.0, 2), (458150.0, 5549502.0, 3)]
    failures = {"left": overpass_fails}

    def fetch(url, params, timeout, data=None):
        requests.append(url)
        parsed = urlparse(url)
        if parsed.hostname == "overpass.test":
            assert "around:5000" in data["data"]
            if failures["left"]:
                failures["left"] -= 1
                raise OSError("busy")
            return json.dumps(
                {
                    "elements": [
                        {
                            "type": "way",
                            "id": 1,
                            "center": {"lat": 50.08, "lon": 14.40},
                            "tags": {"man_made": "tower", "tower:type": "communication", "height": "70"},
                        },
                        {"type": "node", "id": 2, "lat": 50.0966, "lon": 14.4148, "tags": {"man_made": "chimney"}},
                    ]
                }
            ).encode()
        if url.endswith("/42/query"):
            assert params["inSR"] == 5514
            features = []
            for e, n, number in ppbp:
                x, y = sjtsk(e, n)
                features.append({"attributes": {"CISLO_KU": 1, "CISLO": number}, "geometry": {"x": x, "y": y}})
            return json.dumps({"features": features}).encode()
        if "/BodovaPole/" in url:
            return b'{"features": []}'
        if url.endswith("/RUIAN/MapServer/7/query"):
            return b'{"features": [{"attributes": {"kod": 730122}}]}'
        if "/vfk/stavy/20261201/" in url:
            raise OSError("not published yet")
        if "/vfk/stavy/20261101/730122.zip" in url:
            return vfk_archive([(1, WEST - 20, SOUTH + 6, "3", 0), (2, WEST + 5, NORTH + 25, "", 0)])
        if parsed.path.endswith("/WMSServer"):
            assert params["srs"] == "EPSG:3045" and params["version"] == "1.1.1"
            size = params["width"]
            buffer = io.BytesIO()
            Image.new("RGB", (size, size), (40, 120, 40)).save(buffer, format="PNG")
            return buffer.getvalue()
        raise AssertionError("unexpected request")

    return fetch


def test_step_writes_candidates_site_crops_and_manifest_link(survey, monkeypatch):
    requests = []
    monkeypatch.setattr(cp, "fetch", fake_services(requests))
    monkeypatch.setattr(cp, "sjtsk_transform", lambda network, log: EXACT)
    monkeypatch.setattr(cp, "sleep", lambda _: None)
    monkeypatch.setattr(cp, "_today", lambda: cp.dt.date(2026, 12, 5))
    messages = []
    run(survey, ["controlpoints", "export"], log=messages.append)
    out = survey.output_dir

    collection = json.loads((out / "control_points.geojson").read_text())
    by_id = {f["properties"]["id"]: f["properties"] for f in collection["features"]}
    assert set(by_id) == {"PPBP-1-1", "PPBP-1-2", "PPBP-1-3", "KN-730122-451-1", "OSM-W1"}  # chimney left out
    for props in by_id.values():
        assert {"id", "kind", "source", "sigma_m", "quality", "note", "description_url"} <= set(props)
    assert by_id["PPBP-1-2"]["reason"] == "inside the survey area"
    assert by_id["PPBP-1-3"]["reason"] == "too close to a hotspot"
    assert by_id["KN-730122-451-1"]["selected"] and by_id["KN-730122-451-1"]["quality"] == "KK 3"
    assert by_id["OSM-W1"]["selected"] and by_id["OSM-W1"]["kind"] == "distantTarget"
    assert collection["licence"].startswith("ČÚZK data: CC BY 4.0")

    site = json.loads((out / "site.json").read_text())
    assert [p["id"] for p in site["controlPoints"]] == ["KN-730122-451-1", "PPBP-1-1", "OSM-W1"]
    assert len({p["id"] for p in site["controlPoints"]}) == len(site["controlPoints"])
    assert all(p["sigma"] > 0 and math.isfinite(p["utm"]["easting"]) for p in site["controlPoints"])

    for ident in ("KN-730122-451-1", "PPBP-1-1"):
        assert by_id[ident]["image"] == f"control_points/{ident}.png"
        with Image.open(out / by_id[ident]["image"]) as image:
            assert image.size == (512, 512)
    assert by_id["OSM-W1"]["image"] is None

    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["documents"]["site"] == "site.json"
    assert manifest["documents"]["control_points"] == "control_points.geojson"
    # The keys the iPad app reads (app/HotspotAR/README.md); crops are linked only where they exist.
    assert manifest["site"] == "site.json"
    assert manifest["control_points"] == {
        "geojson": "control_points.geojson",
        "images": {ident: f"control_points/{ident}.png" for ident in ("KN-730122-451-1", "PPBP-1-1")},
    }
    assert any("20261101" in url for url in requests)
    assert any("Overpass server unavailable" in m for m in messages)
    assert not any("http" in m for m in messages)  # no URLs (with coordinates) in the log


def test_step_run_alone_links_into_an_existing_manifest(survey, monkeypatch):
    run(survey, ["export"], log=lambda _: None)
    assert "site" not in json.loads((survey.output_dir / "manifest.json").read_text())["documents"]
    monkeypatch.setattr(cp, "fetch", fake_services([], overpass_fails=0))
    monkeypatch.setattr(cp, "sjtsk_transform", lambda network, log: EXACT)
    messages = []
    run(survey, ["controlpoints"], log=messages.append)
    documents = json.loads((survey.output_dir / "manifest.json").read_text())["documents"]
    assert documents["site"] == "site.json" and documents["isolines_figure"] == "isolines_total.png"
    assert "controlpoints: linked in manifest.json" in messages
    manifest = json.loads((survey.output_dir / "manifest.json").read_text())
    assert manifest["site"] == "site.json" and manifest["control_points"]["geojson"] == "control_points.geojson"
    assert set(manifest["control_points"]["images"]) == {"KN-730122-451-1", "PPBP-1-1"}


def test_missing_crops_are_not_linked(survey, monkeypatch):
    monkeypatch.setattr(cp, "fetch", fake_services([], overpass_fails=0))
    monkeypatch.setattr(cp, "sjtsk_transform", lambda network, log: EXACT)
    run(survey, ["controlpoints"], log=lambda _: None)
    out = survey.output_dir
    (out / "control_points" / "PPBP-1-1.png").unlink()  # e.g. a copy without the git-ignored crops
    # The app rejects the whole import when a linked file is missing.
    assert control_point_links(out) == {
        "site": "site.json",
        "control_points": {
            "geojson": "control_points.geojson",
            "images": {"KN-730122-451-1": "control_points/KN-730122-451-1.png"},
        },
    }
    run(survey, ["export"], log=lambda _: None)  # without the step in this run nothing is linked
    assert "control_points" not in json.loads((out / "manifest.json").read_text())


def test_relocation_skips_the_step_and_removes_earlier_control_points(survey, monkeypatch, tmp_path):
    monkeypatch.setattr(cp, "fetch", fake_services([], overpass_fails=0))
    monkeypatch.setattr(cp, "sjtsk_transform", lambda network, log: EXACT)
    run(survey, ["controlpoints", "export"], log=lambda _: None)
    out = survey.output_dir
    assert (out / "site.json").is_file()
    (tmp_path / "config.yaml").write_text(
        CONFIG + "relocation:\n  anchor_source: {easting: 458130, northing: 5549490}\n"
        "  anchor_target: {lat: 50.1, lon: 14.4}\n  rotation_deg: 30\n"
    )
    relocated = load_config(tmp_path / "config.yaml")

    def forbidden(*args, **kwargs):
        pytest.fail("network request with a relocation")

    monkeypatch.setattr(cp, "fetch", forbidden)
    messages = []
    run(relocated, ["controlpoints"], log=messages.append)
    # A site.json with relocation: null next to the manifest would cancel the relocation in the app.
    assert not (out / "site.json").exists() and not (out / "control_points.geojson").exists()
    assert not list((out / "control_points").glob("*.png"))
    manifest = json.loads((out / "manifest.json").read_text())
    assert "site" not in manifest and "control_points" not in manifest
    assert "site" not in manifest["documents"] and "control_points" not in manifest["documents"]
    assert any("skipped with a relocation" in m for m in messages)
    run(relocated, ["controlpoints", "export"], log=lambda _: None)
    assert "site" not in json.loads((out / "manifest.json").read_text())


def test_offline_run_keeps_control_points_of_the_same_grid_only(survey, monkeypatch, tmp_path):
    monkeypatch.setattr(cp, "fetch", fake_services([], overpass_fails=0))
    monkeypatch.setattr(cp, "sjtsk_transform", lambda network, log: EXACT)
    run(survey, ["controlpoints", "export"], log=lambda _: None)
    out = survey.output_dir
    (tmp_path / "config.yaml").write_text(CONFIG.replace("network: true", "network: false"))
    offline = load_config(tmp_path / "config.yaml")
    run(offline, ["controlpoints", "export"], log=lambda _: None)
    assert (out / "site.json").is_file() and (out / "control_points.geojson").is_file()

    site = json.loads((out / "site.json").read_text())
    site["origin"]["easting"] += 500.0  # control points of another dataset in a reused output directory
    (out / "site.json").write_text(json.dumps(site))
    messages = []
    run(offline, ["controlpoints", "export"], log=messages.append)
    assert not (out / "site.json").exists() and not (out / "control_points.geojson").exists()
    assert any("removed site.json" in m for m in messages)


def test_hand_made_site_json_is_never_removed(survey, monkeypatch, tmp_path):
    (tmp_path / "config.yaml").write_text(
        CONFIG + "relocation:\n  anchor_source: {easting: 458130, northing: 5549490}\n"
        "  anchor_target: {lat: 50.1, lon: 14.4}\n  rotation_deg: 30\n"
    )
    relocated = load_config(tmp_path / "config.yaml")
    relocated.output_dir.mkdir(parents=True, exist_ok=True)
    (relocated.output_dir / "site.json").write_text('{"schemaVersion": 1}')
    run(relocated, ["controlpoints"], log=lambda _: None)
    assert (relocated.output_dir / "site.json").read_text() == '{"schemaVersion": 1}'


def test_unavailable_services_still_write_valid_outputs(survey, monkeypatch):
    def down(url, params, timeout, data=None):
        raise OSError("offline")

    monkeypatch.setattr(cp, "fetch", down)
    monkeypatch.setattr(cp, "sjtsk_transform", lambda network, log: EXACT)
    monkeypatch.setattr(cp, "sleep", lambda _: None)
    messages = []
    run(survey, ["controlpoints"], log=messages.append)
    site = json.loads((survey.output_dir / "site.json").read_text())
    assert site["controlPoints"] == []
    assert any("only 0 ground point(s)" in m for m in messages)


def test_disabled_network_skips_the_step(tmp_path, monkeypatch):
    frame, _ = survey_frame(ncols=4, nrows=3, channels=8)
    frame.to_csv(tmp_path / "data.csv", index=False)
    (tmp_path / "config.yaml").write_text("input: {csv: data.csv}\n")
    config = load_config(tmp_path / "config.yaml")
    assert config.controlpoints.network is False  # offline unless the configuration turns it on

    def forbidden(*args, **kwargs):
        pytest.fail("network request with controlpoints.network: false")

    monkeypatch.setattr(cp, "fetch", forbidden)
    messages = []
    ctx = run(config, ["controlpoints"], log=messages.append)
    assert not (config.output_dir / "site.json").exists()
    assert "controlpoints" not in ctx.summary
    assert any("network disabled" in m for m in messages)


@pytest.mark.parametrize(
    "section, message",
    [
        ("{bodova_pole_url: http://insecure.test}", "bodova_pole_url"),
        ("{band_m: [40, 5]}", "band_m"),
        ("{band_m: [5, 40], fallback_max_m: 20}", "fallback_max_m"),
        ("{cadastre_quality_codes: [2]}", "cadastre_quality_codes"),
        ("{overpass_urls: [ftp://x]}", "overpass_urls"),
        ("{max_targets: 9}", "max_targets"),
        ("{unknown: 1}", "unknown key"),
    ],
)
def test_invalid_controlpoints_configuration_is_rejected(tmp_path, section, message):
    (tmp_path / "config.yaml").write_text(f"input: {{csv: data.csv}}\ncontrolpoints: {section}\n")
    with pytest.raises(ConfigError, match=message):
        load_config(tmp_path / "config.yaml")


def test_repository_configuration_enables_the_step():
    from pathlib import Path

    config = load_config(Path(__file__).resolve().parents[1] / "config.yaml")
    assert config.controlpoints.network and config.controlpoints.band_m == (5.0, 40.0)
    assert config.controlpoints.cadastre_quality_codes == (3, 4)
