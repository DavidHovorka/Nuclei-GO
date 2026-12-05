"""Orthophoto crops of the control points: writing, refreshing, the committed results and the NTK package."""

import io
import json
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from hotspots import controlpoints as cp
from hotspots.config import ControlPointsConfig
from hotspots.geo import write_json
from scripts import make_ntk_package as package
from scripts import refresh_control_point_crops as refresh

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
OPTIONS = ControlPointsConfig(crop_pixels=64)


def candidate(ident: str, kind: str = "ground") -> cp.Candidate:
    return cp.Candidate(ident, kind, "test", 458100.0, 5549500.0, 0.14, "3", "note")


def fake_fetch(failing: set[str] = frozenset()):
    def fetch_crop(options, point):
        if point.id in failing:
            raise cp.ControlPointsError("WMS down")
        return np.full((options.crop_pixels, options.crop_pixels, 3), 120, dtype=np.uint8)

    return fetch_crop


def test_crop_is_a_small_paletted_png():
    rgb = np.random.default_rng(1).integers(0, 255, (256, 256, 3), dtype=np.uint8)
    png = cp.render_crop(rgb, "PPBP-1-2", 30.0)
    with Image.open(io.BytesIO(png)) as image:
        assert image.format == "PNG" and image.mode == "P" and image.size == (256, 256)
    assert "CC BY 4.0" in cp.CROP_ATTRIBUTION
    assert cp.crop_path("KN 1/2") == "control_points/KN_1_2.png"


def test_write_crops_replaces_stale_crops_and_skips_failures(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "fetch_crop", fake_fetch({"B"}))
    stale = tmp_path / "control_points" / "OLD.png"
    stale.parent.mkdir()
    stale.write_bytes(b"old")
    logs: list[str] = []
    images = cp.write_crops(OPTIONS, [candidate("A"), candidate("B")], tmp_path, logs.append)
    assert images == {"A": "control_points/A.png"}
    assert not stale.exists() and (tmp_path / "control_points" / "A.png").is_file()
    assert any("B unavailable" in line for line in logs)


def test_write_crops_without_orthophoto_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "fetch_crop", fake_fetch())
    options = ControlPointsConfig(orthophoto_url=None)
    assert cp.write_crops(options, [candidate("A")], tmp_path, lambda _: None) == {}


def feature(ident: str, kind: str, selected: bool) -> dict:
    properties = {
        "id": ident,
        "kind": kind,
        "source": "test",
        "sigma_m": 0.14,
        "quality": "3",
        "note": "note",
        "description_url": None,
        "easting": 458100.0,
        "northing": 5549500.0,
        "selected": selected,
        "image": "control_points/stale.png",
    }
    return {"type": "Feature", "id": ident, "properties": properties, "geometry": None}


def test_refresh_keeps_the_selection_and_links_the_crops(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "fetch_crop", fake_fetch({"G2"}))
    features = [
        feature("G1", "ground", True),
        feature("G2", "ground", True),
        feature("G3", "ground", False),
        feature("T1", "distantTarget", True),
    ]
    write_json(tmp_path / "control_points.geojson", {"type": "FeatureCollection", "features": features})
    (tmp_path / "site.json").write_text("{}", encoding="utf-8")
    write_json(tmp_path / "manifest.json", {"schema": "x", "control_points": {"geojson": "x", "images": {}}})

    images = refresh.refresh_results(tmp_path, OPTIONS, log=lambda _: None)

    assert images == {"G1": "control_points/G1.png"}
    document = json.loads((tmp_path / "control_points.geojson").read_text(encoding="utf-8"))
    assert [f["properties"]["image"] for f in document["features"]] == ["control_points/G1.png", None, None, None]
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["site"] == "site.json"
    assert manifest["control_points"] == {"geojson": "control_points.geojson", "images": images}


def _tracked(paths: list[str]) -> set[str]:
    try:
        output = subprocess.run(
            ["git", "ls-files", "--", *paths], cwd=RESULTS, capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git metadata is not available")
    return set(output.splitlines())


def test_committed_results_link_a_crop_of_every_selected_ground_point():
    manifest = json.loads((RESULTS / "manifest.json").read_text(encoding="utf-8"))
    document = json.loads((RESULTS / "control_points.geojson").read_text(encoding="utf-8"))
    site = json.loads((RESULTS / "site.json").read_text(encoding="utf-8"))
    ground = {p["id"] for p in site["controlPoints"] if p["kind"] == "ground"}
    images = manifest["control_points"]["images"]
    assert set(images) == ground
    by_id = {f["properties"]["id"]: f["properties"] for f in document["features"]}
    for ident, path in images.items():
        assert by_id[ident]["image"] == path == cp.crop_path(ident)
        with Image.open(RESULTS / path) as image:
            assert image.format == "PNG" and max(image.size) <= 4096
        assert (RESULTS / path).stat().st_size < 400_000
    assert set(images.values()) <= _tracked(list(images.values()))


def test_ntk_points_have_committed_crops_and_description_links():
    frozen = json.loads(package.CONTROL_POINTS.read_text(encoding="utf-8"))
    for point in [*frozen["calibration"], frozen["independent_check"]]:
        assert (package.CROPS / cp.crop_path(point["id"])).is_file()
        url = package.description_url(point["note"])
        assert url and url.startswith("https://geoportal.cuzk.cz/mistopis")


def test_ntk_notes_do_not_rely_on_the_original_grid_centre():
    note = (
        "Real ČÚZK detailed control point (PPBP, accuracy class 3), "
        "46 m SSE of the grid centre, south of the synthetic grid. "
        "Find the mark with its description sheet: https://geoportal.cuzk.cz/mistopis2/x"
    )

    portable = package.note_without_grid_centre_distance(note)

    assert "grid centre" not in portable
    assert "south of the synthetic grid" in portable
    assert portable.endswith("https://geoportal.cuzk.cz/mistopis2/x")


def test_ntk_control_points_file_links_crops(tmp_path):
    crops = tmp_path / "crops"
    (crops / "control_points").mkdir(parents=True)
    calibration = [
        {"id": "P-1", "utm": {"easting": 456399.0, "northing": 5550276.5}, "sigma": 0.144, "kind": "ground",
         "note": "Mark. Sheet: https://geoportal.cuzk.cz/mistopis2/x.asp?HID=1"},
        {"id": "P-2", "utm": {"easting": 456337.0, "northing": 5550326.9}, "sigma": 0.144, "kind": "ground",
         "note": "No link"},
    ]  # fmt: skip
    check = {**calibration[0], "id": "CHECK-P-3"}
    (crops / "control_points" / "P-1.png").write_bytes(b"png")
    out = tmp_path / "package"
    out.mkdir()

    assert package.write_control_points(out, calibration, check, crops) == 1

    document = json.loads((out / "control_points.geojson").read_text(encoding="utf-8"))
    properties = [f["properties"] for f in document["features"]]
    assert [p["id"] for p in properties] == ["P-1", "P-2", "CHECK-P-3"]
    assert [p["image"] for p in properties] == ["control_points/P-1.png", None, None]
    assert properties[0]["description_url"] == "https://geoportal.cuzk.cz/mistopis2/x.asp?HID=1"
    assert properties[1]["description_url"] is None
    assert (out / "control_points" / "P-1.png").read_bytes() == b"png"


@pytest.mark.parametrize("failing", [{"G1", "G2"}, {"G2"}])
def test_refresh_preserves_existing_crops_and_links_until_replacement_succeeds(tmp_path, monkeypatch, failing):
    monkeypatch.setattr(cp, "fetch_crop", fake_fetch(failing))
    features = [feature("G1", "ground", True), feature("G2", "ground", True)]
    old_images = {ident: cp.crop_path(ident) for ident in ("G1", "G2")}
    (tmp_path / "control_points").mkdir()
    for entry in features:
        ident = entry["properties"]["id"]
        entry["properties"]["image"] = old_images[ident]
        (tmp_path / old_images[ident]).write_bytes(f"existing-{ident}".encode())
    write_json(tmp_path / "control_points.geojson", {"type": "FeatureCollection", "features": features})
    write_json(tmp_path / "manifest.json", {"schema": "unchanged", "control_points": {"images": old_images}})

    images = refresh.refresh_results(tmp_path, OPTIONS, log=lambda _: None)

    assert images == old_images
    document = json.loads((tmp_path / "control_points.geojson").read_text())
    assert [entry["properties"]["image"] for entry in document["features"]] == list(old_images.values())
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["schema"] == "unchanged"
    assert manifest["control_points"]["images"] == old_images
    for ident, path in images.items():
        payload = (tmp_path / path).read_bytes()
        if ident in failing:
            assert payload == f"existing-{ident}".encode()
        else:
            assert payload.startswith(b"\x89PNG")


def test_ntk_refresh_preserves_existing_crop_during_an_outage(tmp_path, monkeypatch):
    monkeypatch.setattr(cp, "fetch_crop", fake_fetch({"A", "B"}))
    monkeypatch.setattr(refresh, "ntk_candidates", lambda _: [candidate("A"), candidate("B")])
    path = tmp_path / cp.crop_path("A")
    path.parent.mkdir()
    path.write_bytes(b"existing-crop")

    images = refresh.refresh_ntk(OPTIONS, target=tmp_path, log=lambda _: None)

    assert images == {"A": cp.crop_path("A")}
    assert path.read_bytes() == b"existing-crop"
    assert not (tmp_path / cp.crop_path("B")).exists()
