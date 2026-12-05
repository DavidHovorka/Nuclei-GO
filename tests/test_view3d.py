"""Offline scene, raster orientation, terrain draping and mocked public services."""

import base64
import io
import json
import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
from survey_helpers import survey_frame

from hotspots import __version__
from hotspots.colors import DOSE_SCALE
from hotspots.config import ConfigError, parse_config
from hotspots.dataset import load_survey
from hotspots.pipeline import run
from hotspots.view3d import (
    SIZE_TARGET_BYTES,
    THREE_MODULES,
    build_viewer,
    decode_grid,
    drape,
    draped_ring,
    encode_grid,
    find_peaks,
    grid_stride,
    pool_grid,
    terrain,
    texture,
    viewer_text,
)


@pytest.fixture
def config(tmp_path):
    frame, _ = survey_frame(ncols=9, nrows=7, step=2, channels=8)
    frame.to_csv(tmp_path / "data.csv", index=False)
    return parse_config(
        {
            "input": {"csv": "data.csv"},
            "overview": {"basemap": None},
            "view3d": {"resolution": 16, "texture_size": 32, "margin_m": 5},
            "isolines": {"levels_uSv_h": [1, 10, 100]},
            "nuclides": {
                "Cs-137": {"lines_keV": [12], "windows": [{"peak": [9, 15], "left": [3, 9], "right": [15, 21]}]}
            },
        },
        tmp_path,
    )


def scene_data(config):
    html = (config.output_dir / "view3d/index.html").read_text()
    return json.loads(html.split('<script id="scene-data" type="application/json">')[1].split("</script>")[0])


def test_offline_cli_step_manifest_and_nuclide_layers(config, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("offline viewer attempted a network request")

    monkeypatch.setattr("hotspots.view3d.urlopen", forbidden)
    messages = []
    ctx = run(config, ["view3d", "export"], log=messages.append)
    data = scene_data(config)
    manifest = json.loads((config.output_dir / "manifest.json").read_text())
    assert manifest["documents"]["view3d"] == "view3d/index.html"
    assert manifest["documents"]["view3d_scene"] == "view3d/scene.json"
    assert "view3d" in ctx.done
    assert data["terrain"]["flat"] and data["texture"]["fallback"]
    assert [layer["name"] for layer in data["layers"]] == ["Dávkový příkon", "Cs-137"]
    assert data["layers"][1]["unit"] == "counts/s above baseline"
    assert [contour["level"] for contour in data["contours"]] == [1, 10, 100]
    assert not data["contours"][-1]["rings"]
    assert len(data["points"]) == 63
    assert any("flat plane" in message for message in messages)
    assert any("dose raster colours" in message for message in messages)


def test_stale_viewer_is_not_in_export_manifest(config):
    folder = config.output_dir / "view3d"
    folder.mkdir(parents=True)
    (folder / "index.html").write_text("stale viewer")
    run(config, ["export"], log=lambda _: None)
    manifest = json.loads((config.output_dir / "manifest.json").read_text())
    assert "view3d" not in manifest["documents"]


@pytest.mark.parametrize("failed_sources", [("DEM",), ("orthophoto",), ("DEM", "orthophoto")])
def test_failed_network_is_nonfatal_and_logs_no_private_values(config, monkeypatch, failed_sources):
    options = replace(config.view3d, dem_url="https://example.test/dem", orthophoto_url="https://example.test/wms")
    config = replace(config, view3d=options)

    def unavailable(url, params, timeout):
        source = "DEM" if "exportImage" in url else "orthophoto"
        if source in failed_sources:
            raise OSError("private-person-name secret-path")
        if source == "DEM":
            bounds = tuple(map(float, params["bbox"].split(",")))
            return dem_bytes(bounds, "EPSG:3857", options.resolution)
        buffer = io.BytesIO()
        Image.new("RGB", (options.texture_size, options.texture_size), (40, 100, 25)).save(buffer, format="PNG")
        return buffer.getvalue()

    monkeypatch.setattr("hotspots.view3d.download", unavailable)
    messages = []
    grid = load_survey(config.input)
    result = build_viewer(config, grid, grid.dose_usv_h, [], messages.append)
    assert result["terrain"]["flat"] is ("DEM" in failed_sources)
    assert result["texture"]["fallback"] is ("orthophoto" in failed_sources)
    warnings = [message for message in messages if message.startswith("WARNING:")]
    assert len(warnings) == len(failed_sources)
    assert all(any(f"view3d: {source} unavailable" in message for message in warnings) for source in failed_sources)
    html = html_of(config)
    note = re.search(r'<p id="terrain-note"[^>]*>(.*?)</p>', html).group(1)
    assert (viewer_text()["ui"]["no_dem"] in note) is ("DEM" in failed_sources)
    assert (viewer_text()["ui"]["no_orthophoto"] in note) is ("orthophoto" in failed_sources)
    assert 'id="terrain-note" class="hidden"' not in html
    status = re.search(r'<div id="status"[^>]*>(.*?)</div>', html, re.DOTALL).group(1)
    assert note in status
    for private_value in ("private-person-name", "secret-path", "example.test"):
        assert private_value not in " ".join(messages) + html


def dem_bytes(bounds, crs, size):
    values = np.indices((size, size))[0].astype("float32") + 200
    with MemoryFile() as memory:
        with memory.open(
            driver="GTiff",
            width=size,
            height=size,
            count=1,
            dtype="float32",
            crs=crs,
            transform=from_bounds(*bounds, size, size),
        ) as dataset:
            dataset.write(values, 1)
        return memory.read()


@pytest.mark.parametrize(
    "transparent_pixels,alpha,color,mode,expected_fallback",
    [
        (1024, 0, (40, 100, 25), "RGBA", True),
        (205, 0, (40, 100, 25), "RGBA", True),
        (205, 128, (40, 100, 25), "RGBA", True),
        (204, 0, (40, 100, 25), "RGBA", False),
        (0, 255, (40, 100, 25), "RGBA", False),
        (0, 255, (40, 100, 25), "RGB", False),
        (0, 255, (0, 0, 0), "RGB", True),
        (0, 255, (255, 255, 255), "RGB", True),
        (1024, 0, (40, 100, 25), "P", True),
    ],
)
def test_wms_coverage_before_discarding_alpha(
    config, monkeypatch, transparent_pixels, alpha, color, mode, expected_fallback
):
    config = replace(config, view3d=replace(config.view3d, orthophoto_url="https://example.test/wms"))
    pixels = np.full((32, 32, 4), (*color, 255), dtype=np.uint8)
    pixels.reshape(-1, 4)[:transparent_pixels, 3] = alpha
    image = Image.fromarray(pixels)
    if mode == "RGB":
        image = image.convert(mode)
    elif mode == "P":
        image = image.convert("RGB").convert(mode)
        image.info["transparency"] = image.getpixel((0, 0))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    monkeypatch.setattr("hotspots.view3d.download", lambda *args: buffer.getvalue())
    messages = []
    uri, metadata = texture(config, (458100, 5549450, 458200, 5549550), "dose-fallback", messages.append)
    assert metadata["fallback"] is expected_fallback
    if expected_fallback:
        assert uri == "dose-fallback"
        assert len(messages) == 1 and "WARNING: view3d: orthophoto" in messages[0]
    else:
        assert uri.startswith("data:image/jpeg;base64,") and not messages


def test_mocked_dem_and_wms_are_downloaded_and_reprojected(config, monkeypatch):
    options = replace(config.view3d, dem_url="https://example.test/dem", orthophoto_url="https://example.test/wms")
    config = replace(config, view3d=options)
    requests = []

    def response(url, params, timeout):
        requests.append((url, params, timeout))
        bounds = tuple(map(float, params["bbox"].split(",")))
        if "exportImage" in url:
            assert params["pixelType"] == "F32"
            assert json.loads(params["renderingRule"])["rasterFunction"] == "None"
            return dem_bytes(bounds, "EPSG:3857", options.resolution)
        assert params["srs"] == "EPSG:3857" and params["version"] == "1.1.1"
        buffer = io.BytesIO()
        Image.new("RGB", (options.texture_size, options.texture_size), (40, 100, 25)).save(buffer, format="PNG")
        return buffer.getvalue()

    monkeypatch.setattr("hotspots.view3d.download", response)
    grid = load_survey(config.input)
    result = build_viewer(config, grid, grid.dose_usv_h, [], lambda _: None)
    data = scene_data(config)
    assert len(requests) == 2
    assert not result["terrain"]["flat"] and not result["texture"]["fallback"]
    assert re.search(r'<p id="terrain-note"[^>]*>(.*?)</p>', html_of(config)).group(1) == ""
    assert '<p id="status-note"></p>' in html_of(config)
    assert np.mean(data["heights"][0]) > np.mean(data["heights"][-1])
    assert all(request[2] == options.timeout_s for request in requests)
    for contour in data["contours"]:
        for ring in contour["rings"]:
            assert np.min(np.array(ring)[:, 1]) >= 0.079


def test_local_dem_relative_path_and_nodata_fallback(config):
    bounds = (458100, 5549450, 458200, 5549550)
    path = config.input.base_dir / "terrain.tif"
    path.write_bytes(dem_bytes(bounds, "EPSG:3045", 64))
    config = replace(config, view3d=replace(config.view3d, dem_path=path))
    heights, metadata = terrain(config, (458120, 5549470, 458170, 5549520), lambda _: None)
    assert not metadata["flat"] and metadata["source"] == "local GeoTIFF"
    assert heights[0, 0] > heights[-1, 0]
    heights, metadata = terrain(config, (458000, 5549400, 458300, 5549600), lambda _: None)
    assert metadata["flat"] and not heights.any()
    parsed = parse_config({"input": {"csv": "data.csv"}, "view3d": {"dem_path": "terrain.tif"}}, path.parent)
    assert parsed.view3d.dem_path == path


def test_triangle_interpolation_and_exact_edge_splitting():
    heights = np.array([[0, 2], [4, 10]], dtype=float)
    bounds = (0, 0, 10, 10)
    positions = drape(np.array([[0, 0], [10, 10], [2, 3], [8, 7]]), heights, bounds)
    np.testing.assert_allclose(positions[:, 1], [0, 10, 1.6, 6.4])
    np.testing.assert_allclose(positions[[0, 1], [0, 2]], [-5, -5])
    ring = np.array([[0, 1], [10, 9], [0, 1]], dtype=float)
    output = np.array(draped_ring(ring, heights, bounds))
    assert len(output) == 5
    np.testing.assert_allclose(output[1], [0, 3.08, 0])
    np.testing.assert_allclose(output[0], output[-1])


def test_embedded_dose_texture_is_north_up_and_outside_survey_transparent(config):
    grid = load_survey(config.input)
    dose = np.zeros(grid.shape)
    dose[0] = 100
    dose[-1] = 1
    build_viewer(config, grid, dose, [], lambda _: None)
    data = scene_data(config)
    pixels = np.asarray(Image.open(io.BytesIO(base64.b64decode(data["layers"][0]["image"].split(",")[1]))))
    np.testing.assert_array_equal(pixels[8, 16], DOSE_SCALE.color_of(1))
    np.testing.assert_array_equal(pixels[23, 16], DOSE_SCALE.color_of(100))
    assert pixels[0, 0, 3] == 0


def test_html_is_embedded_and_escapes_config_text(config):
    config = replace(config, view3d=replace(config.view3d, attribution='</script><script>alert("unsafe")</script>'))
    grid = load_survey(config.input)
    build_viewer(config, grid, grid.dose_usv_h, [], lambda _: None)
    html = (config.output_dir / "view3d/index.html").read_text()
    assert "Three.js 0.160.1" in html and "MIT License" in html
    assert "fetch(" not in html
    assert "data:image/png;base64," in html
    assert '</script><script>alert("unsafe")' not in html
    assert scene_data(config)["attribution"] == config.view3d.attribution


@pytest.mark.parametrize(
    "options",
    [
        {"resolution": 7},
        {"resolution": 513},
        {"resolution": True},
        {"texture_size": 2049},
        {"timeout_s": 0},
        {"margin_m": -1},
        {"dem_url": "http://example.test"},
        {"dsm_url": "http://example.test"},
        {"orthophoto_url": 7},
        {"geocode_url": "http://example.test"},
        {"unknown": True},
        {"orthophoto_layer": ""},
        {"library": "unpkg"},
        {"texture_format": "webp"},
        {"max_grid_nodes": 1000},
        {"max_grid_nodes": 2.5},
        {"max_peaks": -1},
        {"max_peaks": True},
    ],
)
def test_invalid_viewer_config_is_rejected(options, tmp_path):
    with pytest.raises(ConfigError, match="view3d"):
        parse_config({"input": {"csv": "data.csv"}, "view3d": options}, tmp_path)


def test_new_viewer_options_are_parsed(tmp_path):
    parsed = parse_config(
        {
            "input": {"csv": "data.csv"},
            "view3d": {"library": "cdn", "texture_format": "png", "max_grid_nodes": 4096, "max_peaks": 0},
        },
        tmp_path,
    )
    assert (parsed.view3d.library, parsed.view3d.texture_format) == ("cdn", "png")
    assert (parsed.view3d.max_grid_nodes, parsed.view3d.max_peaks) == (4096, 0)
    defaults = parse_config({"input": {"csv": "data.csv"}}, tmp_path).view3d
    assert (defaults.library, defaults.texture_format) == ("inline", "jpeg")
    assert defaults.margin_m == 80


def html_of(config):
    return (config.output_dir / "view3d/index.html").read_text()


def import_map(html):
    return json.loads(html.split('<script type="importmap">')[1].split("</script>")[0])["imports"]


def test_scene_contract_v2_keys_and_survey(config):
    run(config, ["view3d"], log=lambda _: None)
    data = scene_data(config)
    assert data["schema_version"] == 2
    assert data["app_version"] == __version__
    assert f'<meta name="application-version" content="{__version__}">' in html_of(config)
    for key in ("heights", "orthophoto", "layers", "contours", "points", "grids", "peaks", "thresholds", "survey"):
        assert key in data
    assert data["heights_row_order"] == "south-to-north"
    assert data["frame"] == {"x": "east", "y": "up", "z": "-north", "origin": "centre of bounds_projected", "unit": "m"}
    survey = data["survey"]
    assert survey["shape"] == [7, 9] and survey["step_m"] == [2.0, 2.0]
    assert survey["row_order"] == "north-to-south" and survey["margin_m"] == 5
    west, south, east, north = survey["bounds_projected"]
    assert (east - west, north - south) == pytest.approx((18.0, 14.0))
    outer = data["bounds_projected"]
    assert outer[0] == pytest.approx(west - 5) and outer[3] == pytest.approx(north + 5)
    assert survey["local_rect"] == pytest.approx([-9.0, -7.0, 9.0, 7.0])
    lon, lat = survey["centre_lonlat"]
    assert -180 <= lon <= 180 and -90 <= lat <= 90
    assert [g["id"] for g in data["grids"]] == ["dose", "nuclide-0"]
    assert [g["kind"] for g in data["grids"]] == ["dose", "nuclide"]
    assert data["grids"][0]["scale"] == DOSE_SCALE.to_json()
    assert all(contour["grid"] == "dose" for contour in data["contours"])
    assert data["thresholds"][0]["kind"] == "background"
    assert [t["value"] for t in data["thresholds"] if t["kind"] == "isoline"] == [1, 10, 100]
    limit = next(t for t in data["thresholds"] if t["kind"] == "public_annual_limit")
    assert (limit["value"], limit["unit"]) == (1000.0, "uSv")
    metadata = json.loads((config.output_dir / "view3d/scene.json").read_text())
    assert metadata["schema_version"] == 2 and metadata["library"]["mode"] == "inline"
    assert metadata["sizes"]["html_bytes"] == len(html_of(config).encode("utf-8"))
    assert "grids" not in metadata and "heights" not in metadata


def test_grid_round_trip_is_north_up_and_keeps_nan(config):
    grid = load_survey(config.input)
    dose = np.arange(63, dtype=float).reshape(7, 9)
    dose[0, 0] = np.nan  # south-west node
    build_viewer(config, grid, dose, [], lambda _: None)
    entry = scene_data(config)["grids"][0]
    assert entry["encoding"] == "f32-le-b64" and entry["row_order"] == "north-to-south"
    assert entry["shape"] == [7, 9] and entry["stride"] == 1
    decoded = decode_grid(entry["data"], tuple(entry["shape"]))
    np.testing.assert_array_equal(decoded, dose[::-1].astype(np.float32))
    assert np.isnan(decoded[-1, 0]) and decoded[0, 0] == 54  # row 0 = north
    assert (entry["min"], entry["max"]) == (1, 62)
    raw = base64.b64decode(entry["data"])
    assert np.frombuffer(raw[:4], "<f4")[0] == 54


def test_encode_grid_and_pooling():
    values = np.array([[1.0, 2.0], [3.0, np.nan]])
    np.testing.assert_array_equal(decode_grid(encode_grid(values), (2, 2)), values[::-1])
    np.testing.assert_array_equal(decode_grid(encode_grid(values, north_up=True), (2, 2)), values)
    assert grid_stride((101, 101), 65536) == 1
    assert grid_stride((301, 301), 65536) == 2
    assert grid_stride((301, 301), 10000) == 4
    north_up = np.array([[1, 5, 2], [np.nan, 3, 9], [4, 0, 1]], dtype=float)
    np.testing.assert_array_equal(pool_grid(north_up, 2, "max"), [[5, 9], [4, 1]])
    np.testing.assert_allclose(pool_grid(north_up, 2, "mean"), [[3, 5.5], [2, 1]])
    assert np.isnan(pool_grid(np.full((2, 2), np.nan), 2, "max")).all()


def test_large_grid_is_pooled_and_within_size_budget(tmp_path):
    frame, _ = survey_frame(ncols=301, nrows=301, step=1, channels=4, shuffle=False)
    x, y = frame["X"] - frame["X"].min(), frame["Y"] - frame["Y"].min()
    rng = np.random.default_rng(1)
    blobs = 40 * np.exp(-((x - 90) ** 2 + (y - 200) ** 2) / 200) + 8 * np.exp(-((x - 220) ** 2 + (y - 80) ** 2) / 400)
    frame["H10"] = (0.15 + blobs) * rng.uniform(0.95, 1.05, len(frame)) * 1e-6
    frame.to_csv(tmp_path / "data.csv", index=False)
    config = parse_config(
        {
            "input": {"csv": "data.csv"},
            "view3d": {"resolution": 128, "texture_size": 1024, "margin_m": 20},
            "isolines": {"levels_uSv_h": [1, 2, 5]},
        },
        tmp_path,
    )
    grid = load_survey(config.input)
    build_viewer(config, grid, grid.dose_usv_h, [], lambda _: None)
    html = html_of(config)
    entry = scene_data(config)["grids"][0]
    assert entry["stride"] == 2 and entry["shape"] == [151, 151] and entry["pooling"] == "max"
    assert np.nanmax(decode_grid(entry["data"], (151, 151))) == pytest.approx(np.nanmax(grid.dose_usv_h), rel=1e-6)
    assert len(html.encode("utf-8")) < SIZE_TARGET_BYTES


def test_peak_is_placed_on_its_node_and_on_the_drape(config):
    grid = load_survey(config.input)
    dose = np.full(grid.shape, 0.1)
    dose[3, 6] = 50.0  # pipeline order: row 0 = south
    dose[1, 1] = 3.0
    build_viewer(config, grid, dose, [], lambda _: None)
    data = scene_data(config)
    peaks = data["peaks"]
    assert [p["rank"] for p in peaks] == [1, 2]
    first = peaks[0]
    assert first["value"] == 50.0 and first["unit"] == "uSv/h"
    assert first["easting"] == pytest.approx(grid.easting[6]) and first["northing"] == pytest.approx(grid.northing[3])
    assert (first["row"], first["col"]) == (7 - 1 - 3, 6)
    decoded = decode_grid(data["grids"][0]["data"], (7, 9))
    assert decoded[first["row"], first["col"]] == 50.0
    expected = drape(
        np.array([[first["easting"], first["northing"]]]), np.array(data["heights"]), data["bounds_projected"]
    )[0]
    np.testing.assert_allclose(first["local"], expected, atol=1e-3)
    centre_e = (data["bounds_projected"][0] + data["bounds_projected"][2]) / 2
    centre_n = (data["bounds_projected"][1] + data["bounds_projected"][3]) / 2
    assert first["local"][0] == pytest.approx(first["easting"] - centre_e, abs=1e-3)
    assert first["local"][2] == pytest.approx(centre_n - first["northing"], abs=1e-3)  # z = -north
    assert peaks[1]["value"] == 3.0 and peaks[1]["nuclides"] == []


def test_find_peaks_merges_close_maxima_and_respects_threshold():
    values = np.zeros((40, 40))
    values[10, 10], values[10, 12] = 9.0, 8.0  # 2 m apart: one hotspot
    values[30, 30] = 5.0
    values[20, 35] = 0.5  # below threshold
    peaks = find_peaks(values, (1.0, 1.0), 1.0, 10)
    assert [(r, c, v) for r, c, v in peaks] == [(10, 10, 9.0), (30, 30, 5.0)]
    assert find_peaks(values, (1.0, 1.0), 1.0, 1) == [(10, 10, 9.0)]
    assert find_peaks(values, (1.0, 1.0), 1.0, 0) == []
    assert find_peaks(np.full((3, 3), np.nan), (1.0, 1.0), 1.0, 5) == []


def test_configured_absent_nuclide_has_config_verdict(config):
    nuclides = {
        "Cs-137": {
            "present": False,
            "lines_keV": [12],
            "windows": [{"peak": [9, 15], "left": [3, 9], "right": [15, 21]}],
        }
    }
    config = parse_config(
        {
            "input": {"csv": "data.csv"},
            "overview": {"basemap": None},
            "view3d": {"resolution": 16, "texture_size": 32, "margin_m": 5},
            "isolines": {"levels_uSv_h": [1, 10, 100]},
            "nuclides": nuclides,
        },
        config.input.base_dir,
    )
    run(config, ["view3d"], log=lambda _: None)
    entry = scene_data(config)["grids"][1]
    assert entry["name"] == "Cs-137" and entry["kind"] == "nuclide" and entry["unit"] == "counts/s"
    verdict = entry["verdict"]
    assert verdict["present"] is False and verdict["method"] == "config"
    assert verdict["lines_keV"] == [12] and verdict["threshold_z"] == config.spectra.detection_z
    assert {"score", "baseline_cps", "noise_cps", "levels", "levels_reached"} <= set(verdict)
    assert entry["peaks"] == []
    assert all(n["name"] != "Cs-137" for p in scene_data(config)["peaks"] for n in p["nuclides"])


def test_template_and_viewer_script_are_data_driven():
    folder = Path(__file__).parents[1] / "hotspots"
    text = (folder / "view3d.html").read_text() + (folder / "view3d.js").read_text()
    for name in ("Cs-137", "Co-60", "Co-57", "Ir-192", "Am-241", "K-40"):
        assert name not in text
    assert not re.search(r"\b(458|5549|616|5450)\d{3}", text)  # projected coordinates of known sites
    assert "EPSG:3045" not in text
    assert "fetch(" not in text
    for placeholder in ("__SCENE_DATA__", "__VIEWER_TEXT__", "__IMPORT_MAP__", "__VIEWER_JS__", "__LIBRARY_NOTICE__"):
        assert placeholder in (folder / "view3d.html").read_text()
    script = (folder / "view3d.js").read_text()
    for hook in ("window.__viewerReady", "window.hotspotsViewer", 'params.get("shot")', 'params.get("mode")'):
        assert hook in script


def test_viewer_text_covers_every_visible_string(config):
    text = viewer_text()
    folder = Path(__file__).parents[1] / "hotspots"
    script = (folder / "view3d.js").read_text()
    template = (folder / "view3d.html").read_text()
    assert set(re.findall(r"\bT\.(\w+)", script)) <= set(text["ui"])
    assert set(re.findall(r"TEXT\.html\.(\w+)", script) + re.findall(r"\btext\.(\w+)", template)) <= set(text["html"])
    assert set(re.findall(r"__TEXT_(\w+?)__", template)) <= set(text["html"]) | {"lang"}
    plurals = {key: value for key, value in text["ui"].items() if isinstance(value, dict) and key != "units"}
    assert plurals and all("other" in forms for forms in plurals.values())
    grid = load_survey(config.input)
    build_viewer(config, grid, grid.dose_usv_h, [], lambda _: None)
    html = html_of(config)
    assert '<html lang="cs">' in html
    assert f"<title>{text['html']['title']}</title>" in html
    assert "__TEXT_" not in html and "__VIEWER_TEXT__" not in html
    embedded = re.search(r'<script id="viewer-text" type="application/json">(.*?)</script>', html).group(1)
    assert json.loads(embedded) == text


def test_viewer_hud_omits_verbose_explanatory_panels():
    folder = Path(__file__).parents[1] / "hotspots"
    html = (folder / "view3d.html").read_text()
    script = (folder / "view3d.js").read_text()
    assert 'id="notes"' not in html
    assert 'id="right"' not in html
    assert 'id="peaks"' not in html
    assert 'id="hint"' not in html
    assert 'id="kicker"' not in html
    assert 'id="storykeys"' not in html
    assert 'id="story-bottom"' in html
    assert "Gamma survey on a 3D tabletop" not in html
    assert 'data-scale="5"' not in html
    assert 'data-scale="10"' not in html
    assert "Height of the glass surface" not in script
    assert "Radiation height uses its own scale." not in script
    assert "Measured maxima; nuclides =" not in script
    assert "stepped colour scale of the pipeline" not in script
    assert "Drag to orbit" not in script
    assert "· noise only" not in script
    assert "T.below_detection" in script
    assert "T.hotspot_hint" in script
    for decoration in ("textPlate", "scaleBarTexture", "northTexture"):  # nothing printed on the plinth
        assert decoration not in script
    assert 'id="credit"' in html


def test_inline_library_is_offline_and_cdn_mode_is_pinned(config, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("offline viewer attempted a network request")

    monkeypatch.setattr("hotspots.view3d.urlopen", forbidden)
    grid = load_survey(config.input)
    build_viewer(config, grid, grid.dose_usv_h, [], lambda _: None)
    html = html_of(config)
    imports = import_map(html)
    assert set(imports) == set(THREE_MODULES)
    assert all(url.startswith("data:text/javascript;base64,") for url in imports.values())
    assert not re.search(r"""(src|href)=["']?https?://""", html)
    assert "https://cdn" not in html
    assert "Copyright" in html and "three.js authors" in html
    for specifier, url in imports.items():
        code = base64.b64decode(url.split(",", 1)[1]).decode("utf-8")
        relative = re.findall(r"""from\s*["'](\.[^"']*)["']""", code)
        assert not relative, (specifier, relative)
    config = replace(config, view3d=replace(config.view3d, library="cdn"))
    build_viewer(config, grid, grid.dose_usv_h, [], lambda _: None)
    imports = import_map(html_of(config))
    assert imports["three"] == "https://cdn.jsdelivr.net/npm/three@0.160.1/build/three.module.min.js"
    assert imports["three/addons/"] == "https://cdn.jsdelivr.net/npm/three@0.160.1/examples/jsm/"
    assert json.loads((config.output_dir / "view3d/scene.json").read_text())["library"]["mode"] == "cdn"


def test_dsm_trees_are_detected_and_failure_is_nonfatal(config, monkeypatch):
    options = replace(config.view3d, dem_url="https://example.test/dem", dsm_url="https://example.test/dsm")
    config = replace(config, view3d=options)

    def response(url, params, timeout):
        bounds = tuple(map(float, params["bbox"].split(",")))
        size = int(params["size"].split(",")[0])
        values = np.broadcast_to(np.linspace(200.0, 215.0, size, dtype="float32")[:, None], (size, size)).copy()
        if "dsm" in url:
            values[size // 4 : 3 * size // 4, size // 4 : 3 * size // 4] += 12.0
        with MemoryFile() as memory:
            with memory.open(
                driver="GTiff",
                width=size,
                height=size,
                count=1,
                dtype="float32",
                crs="EPSG:3857",
                transform=from_bounds(*bounds, size, size),
            ) as dataset:
                dataset.write(values, 1)
            return memory.read()

    monkeypatch.setattr("hotspots.view3d.download", response)
    grid = load_survey(config.input)
    build_viewer(config, grid, grid.dose_usv_h, [], lambda _: None)
    trees = scene_data(config)["trees"]
    assert len(trees) >= 1
    x, z, h, r, rgb = trees[0]
    assert h > 8.0 and r >= 1.9 and len(rgb) == 3

    def fail_dsm(url, params, timeout):
        if "dsm" in url:
            raise OSError("dsm down")
        return response(url, params, timeout)

    messages = []
    monkeypatch.setattr("hotspots.view3d.download", fail_dsm)
    build_viewer(config, grid, grid.dose_usv_h, [], messages.append)
    assert scene_data(config)["trees"] == []
    assert any("DSM unavailable" in message for message in messages)


def test_reverse_geocode_embeds_location_and_handles_failure(config, monkeypatch):
    options = replace(config.view3d, geocode_url="https://example.test/reverse")
    config = replace(config, view3d=options)

    def ok(url, params, timeout):
        assert url == "https://example.test/reverse"
        assert params["format"] == "jsonv2"
        return json.dumps({"name": "Letenske sady", "address": {"suburb": "Bubenec", "city": "Prague"}}).encode()

    monkeypatch.setattr("hotspots.view3d.download", ok)
    grid = load_survey(config.input)
    result = build_viewer(config, grid, grid.dose_usv_h, [], lambda _: None)
    assert result["survey"]["location_name"] == "Letenske sady, Prague"
    assert scene_data(config)["survey"]["location_name"] == "Letenske sady, Prague"

    def fail(*args, **kwargs):
        raise OSError("network down")

    messages = []
    monkeypatch.setattr("hotspots.view3d.download", fail)
    result = build_viewer(config, grid, grid.dose_usv_h, [], messages.append)
    assert result["survey"]["location_name"] is None
    assert any("reverse geocoding" in message for message in messages)


def test_orthophoto_is_jpeg_by_default(config, monkeypatch):
    options = replace(config.view3d, orthophoto_url="https://example.test/wms")
    config = replace(config, view3d=options)

    def response(url, params, timeout):
        buffer = io.BytesIO()
        Image.new("RGB", (options.texture_size, options.texture_size), (40, 100, 25)).save(buffer, format="PNG")
        return buffer.getvalue()

    monkeypatch.setattr("hotspots.view3d.download", response)
    grid = load_survey(config.input)
    result = build_viewer(config, grid, grid.dose_usv_h, [], lambda _: None)
    assert scene_data(config)["orthophoto"].startswith("data:image/jpeg;base64,")
    assert result["texture"]["format"] == "jpeg"
