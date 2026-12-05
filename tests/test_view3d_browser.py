"""Optional offline WebGL checks. Install requirements-browser.txt and Chromium to run."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_view3d import config as config
from test_view3d import dem_bytes

from hotspots.dataset import load_survey
from hotspots.pipeline import run
from hotspots.view3d import viewer_text

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as driver:
        if not Path(driver.chromium.executable_path).exists():
            pytest.skip("Playwright Chromium is not installed")
        browser = driver.chromium.launch(
            args=["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
        )
        yield browser
        browser.close()


@pytest.fixture
def viewer(config, browser):
    grid = load_survey(config.input)
    west, east = grid.easting[[0, -1]]
    south, north = grid.northing[[0, -1]]
    dem = config.input.base_dir / "terrain.tif"
    dem.write_bytes(dem_bytes((west - 30, south - 30, east + 30, north + 30), config.input.crs, 16))
    config = replace(config, view3d=replace(config.view3d, dem_path=dem))
    run(config, ["view3d"], log=lambda _: None)
    page = browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
    errors, requests = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: requests.append(request.url) if request.url.startswith("http") else None)
    page.goto((config.output_dir / "view3d/index.html").as_uri() + "?shot=hero")
    page.wait_for_function("window.__viewerReady === true")
    yield page, errors, requests
    assert not errors
    assert not requests
    page.close()


def snapshot(page):
    return page.evaluate("""() => {
      const v = window.hotspotsViewer;
      const positions = name => Array.from(v.scene.getObjectByName(name).geometry.attributes.position.array);
      return { terrain: positions('terrain'), points: positions('measurements'), surface: positions('radiation'),
        scale: v.terrainScale, camera: v.camera.position.toArray(),
        isolines: v.scene.getObjectByName('isolines').children.filter(o => o.geometry)
          .map(o => Array.from(o.geometry.attributes.position.array)),
        values: v.quantities.map(q => Array.from(q.raw)) };
    }""")


def test_radiation_height_is_disabled_by_default(viewer):
    page, _, _ = viewer
    toggle = page.locator('#toggles [data-k="glass"]')
    assert toggle.text_content() == "3D plocha"
    assert toggle.get_attribute("aria-pressed") == "false"


def test_terrain_changes_geometry_without_changing_radiation_values(viewer):
    page, _, _ = viewer
    page.locator('#toggles [data-k="glass"]').click()
    page.wait_for_function("document.querySelector('#toggles [data-k=glass]').ariaPressed === 'true'")
    for _ in range(3):
        page.evaluate("() => new Promise(requestAnimationFrame)")
    original = snapshot(page)
    assert original["scale"] == 1
    flat_surface = None
    for factor in (0, 1):
        page.locator(f'#terrain-controls [data-scale="{factor}"]').click()
        page.wait_for_function(f"window.hotspotsViewer.terrainScale === {factor}")
        page.evaluate("() => new Promise(requestAnimationFrame)")
        current = snapshot(page)
        assert current["values"] == original["values"]
        assert current["camera"] == pytest.approx(original["camera"])
        assert current["terrain"][::3] == original["terrain"][::3]
        assert current["terrain"][2::3] == original["terrain"][2::3]
        assert current["terrain"][1::3] == pytest.approx([y * factor for y in original["terrain"][1::3]], abs=1e-5)
        for old, now in zip(original["points"][1::3], current["points"][1::3], strict=True):
            assert now == pytest.approx((old - 0.15) * factor + 0.15, abs=1e-4)
        # Terrain changes must not multiply the independent radiation height.
        if factor == 0:
            flat_surface = current["surface"][1::3]
        expected = [
            flat + (raised - flat) * factor
            for flat, raised in zip(flat_surface, original["surface"][1::3], strict=True)
        ]
        assert current["surface"][1::3] == pytest.approx(expected, abs=1e-4)
    assert current["isolines"] == original["isolines"]
    assert page.locator("#terrain-controls button").all_text_contents() == ["Rovina", "Reliéf"]
    assert page.locator('#terrain-controls [aria-pressed="true"]').count() == 1
    assert page.locator("#notes").count() == 0
    assert page.locator("#right").count() == 0
    assert page.locator("#hint").count() == 0
    assert page.locator("#terrain-note").text_content() == viewer_text()["ui"]["no_orthophoto"]
    assert page.locator("#legend .enc").count() == 0
    assert page.locator("#quantities .layer.open .pk-note").text_content() == "Kliknutím hotspot přiblížíte"
    assert "1\u00a0mSv" in page.locator("#ctx").text_content()
    attribution = page.evaluate("JSON.parse(document.getElementById('scene-data').textContent).attribution")
    assert page.locator("#credit").text_content() == (attribution or "")
    assert page.locator("#terrain-controls .seg button.on").count() == 1
    open_peaks = page.locator("#quantities .layer.open .pk")
    assert open_peaks.count() > 0
    assert page.locator("#quantities .layer.open .pk .t").count() == open_peaks.count()
    # Map layers block sits in the top-right corner on desktop.
    layers_box = page.locator("#layers").bounding_box()
    assert layers_box and layers_box["x"] > 900 and layers_box["y"] <= 30
    # Clicking the active layer toggles its nested hotspots open and closed.
    dose_btn = page.locator('#quantities [data-id="dose"]')
    assert dose_btn.get_attribute("aria-expanded") == "true"
    dose_btn.click()
    assert dose_btn.get_attribute("aria-expanded") == "false"
    assert page.locator("#quantities .layer.open").count() == 0
    dose_btn.click()
    assert dose_btn.get_attribute("aria-expanded") == "true"
    assert page.locator("#quantities .layer.open .pk").count() == open_peaks.count()
    assert "°" in page.locator("#coords").text_content()
    toggle_ys = {round(b.bounding_box()["y"]) for b in page.locator("#toggles button").all()}
    assert len(toggle_ys) == 1
    assert page.locator(".lbl-axis").count() == 0
    base = page.evaluate("""() => {
      const v = window.hotspotsViewer;
      const plinth = v.scene.getObjectByName('plinth');
      plinth.geometry.computeBoundingBox();
      return {
        plinthTop: plinth.position.y + plinth.geometry.boundingBox.max.y,
        wallsTerrain: v.scene.getObjectByName('terrain-walls').visible,
      };
    }""")
    assert -0.1 <= base["plinthTop"] <= 0.0
    assert base["wallsTerrain"] is True
    page.locator('#terrain-controls [data-scale="0"]').click()
    page.wait_for_function("window.hotspotsViewer.terrainScale === 0")
    assert page.evaluate("window.hotspotsViewer.scene.getObjectByName('terrain-walls').visible") is False


def test_terrain_changes_keep_disabled_peak_labels_hidden(viewer):
    page, _, _ = viewer
    assert page.locator(".lbl-peak").count() > 0
    page.locator('#toggles [data-k="peaks"]').click()
    for factor in (0, 1):
        page.locator(f'#terrain-controls [data-scale="{factor}"]').click()
        page.evaluate("() => new Promise(requestAnimationFrame)")
        assert page.locator('#toggles [data-k="peaks"]').get_attribute("aria-pressed") == "false"
        assert page.locator(".lbl-peak:visible").count() == 0
    page.locator('#toggles [data-k="peaks"]').click()
    page.wait_for_function("!!document.querySelector('.lbl-peak .box')?.offsetWidth")


def test_explore_layers_and_story_restore_terrain(viewer):
    page, _, _ = viewer
    assert page.locator("#modes button").all_text_contents() == ["Volné prohlížení", "Komentovaná prohlídka"]
    camera = snapshot(page)["camera"]
    page.locator('#quantities [data-id="nuclide-0"]').click()
    assert page.locator('#quantities [data-id="nuclide-0"]').get_attribute("aria-pressed") == "true"
    assert snapshot(page)["camera"] == pytest.approx(camera)
    page.locator('#terrain-controls [data-scale="0"]').click()
    page.locator('[data-mode="story"]').click()
    assert snapshot(page)["scale"] == 1
    for time in (0, 15, 25, 38, 50):
        page.evaluate("t => window.hotspotsViewer.story.renderAt(t)", time)
        assert page.locator("#ctitle").text_content()
        assert page.locator(".lbl-layer").count() == 0
    page.locator('[data-mode="explore"]').click()
    assert snapshot(page)["scale"] == 0
    page.evaluate("window.hotspotsViewer.setMode('nuclides')")
    assert page.locator('[data-mode="explore"]').get_attribute("aria-pressed") == "true"


@pytest.mark.parametrize("width,height", [(1366, 900), (1024, 768), (768, 1024), (390, 844)])
def test_map_controls_fit_viewport(viewer, width, height):
    page, _, _ = viewer
    page.set_viewport_size({"width": width, "height": height})
    for button in page.locator("#terrain-controls button").all():
        button.scroll_into_view_if_needed()
        box = button.bounding_box()
        assert box and box["x"] >= 0 and box["y"] >= 0
        assert box["x"] + box["width"] <= width
        assert box["y"] + box["height"] <= height
        button.click()


def test_missing_dem_disables_relief(config, browser):
    run(config, ["view3d"], log=lambda _: None)
    page = browser.new_page()
    page.goto((config.output_dir / "view3d/index.html").as_uri() + "?terrain=1&shot=hero")
    page.wait_for_function("window.__viewerReady === true")
    assert page.locator("#terrain-controls button:disabled").count() == 1
    assert snapshot(page)["scale"] == 0
    assert "Chybí výškový model" in page.locator("#terrain-note").text_content()
    assert viewer_text()["ui"]["no_orthophoto"] in page.locator("#terrain-note").text_content()
    page.locator('[data-mode="story"]').click()
    assert page.locator("#terrain-note").is_visible()
    page.close()
