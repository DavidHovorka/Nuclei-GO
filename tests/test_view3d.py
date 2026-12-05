"""Offline scene, raster orientation, terrain draping and mocked public services."""

import base64
import io
import json
from dataclasses import replace

import numpy as np
import pytest
from PIL import Image
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
from survey_helpers import survey_frame

from hotspots.colors import DOSE_SCALE
from hotspots.config import ConfigError, parse_config
from hotspots.dataset import load_survey
from hotspots.pipeline import run
from hotspots.view3d import build_viewer, drape, draped_ring, terrain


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
    assert [layer["name"] for layer in data["layers"]] == ["Dose rate", "Cs-137"]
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


def test_failed_network_is_nonfatal_and_logs_no_private_values(config, monkeypatch):
    options = replace(config.view3d, dem_url="https://example.test/dem", orthophoto_url="https://example.test/wms")
    config = replace(config, view3d=options)

    def unavailable(*args, **kwargs):
        raise OSError("private-person-name secret-path")

    monkeypatch.setattr("hotspots.view3d.download", unavailable)
    messages = []
    grid = load_survey(config.input)
    result = build_viewer(config, grid, grid.dose_usv_h, [], messages.append)
    assert result["terrain"]["flat"] and result["texture"]["fallback"]
    assert sum("warning" in message for message in messages) == 2
    assert "private-person-name" not in " ".join(messages)
    assert "secret-path" not in (config.output_dir / "view3d/index.html").read_text()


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
    assert "three@0.160.1" in html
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
        {"orthophoto_url": 7},
        {"unknown": True},
        {"orthophoto_layer": ""},
    ],
)
def test_invalid_viewer_config_is_rejected(options, tmp_path):
    with pytest.raises(ConfigError, match="view3d"):
        parse_config({"input": {"csv": "data.csv"}, "view3d": options}, tmp_path)
