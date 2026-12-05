"""End-to-end runs of the overview, maps and export steps on small synthetic surveys (no network)."""

import json
import zipfile
from xml.etree import ElementTree

import numpy as np
import pytest
import tifffile
from pyproj import Transformer
from survey_helpers import survey_frame

from hotspots.config import load_config
from hotspots.pipeline import STEPS, run

KML = {"k": "http://www.opengis.net/kml/2.2", "gx": "http://www.google.com/kml/ext/2.2"}
WINDOW = "{peak: [9, 15], left: [3, 9], right: [15, 21]}"
CONFIG = f"""
input: {{csv: data.csv}}
overview: {{basemap: null}}
isolines: {{levels_uSv_h: [1, 2, 100]}}
nuclides:
  Cs-137: {{lines_keV: [12], windows: [{WINDOW}]}}
  Co-60: {{present: false, lines_keV: [12], windows: [{WINDOW}]}}
"""


def _strict(text):
    return json.loads(text, parse_constant=lambda name: pytest.fail(f"non-standard JSON constant {name}"))


def _setup(tmp_path, extra=""):
    frame, _ = survey_frame(ncols=9, nrows=7, step=2.0, channels=8)
    frame.to_csv(tmp_path / "data.csv", index=False)
    (tmp_path / "config.yaml").write_text(CONFIG + extra)
    return load_config(tmp_path / "config.yaml")


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    base = tmp_path_factory.mktemp("survey")
    cfg = _setup(base)
    messages = []
    run(cfg, log=messages.append)
    return cfg.output_dir, messages


def test_steps_are_registered_in_run_order():
    names = list(STEPS)
    assert names[0] == "overview" and names[-1] == "export"
    assert names.index("isolines") < names.index("maps") < names.index("export")


def test_all_files_are_written(results):
    out, messages = results
    for name in (
        "rough.png",
        "isolines_total.png",
        "dose_uSv_h.tif",
        "dose_uSv_h.png",
        "results.kmz",
        "manifest.json",
        "maps/nuclide_maps.png",
    ):
        assert (out / name).is_file(), name
    for nuclide in ("Cs-137", "Co-60"):  # also the nuclide configured as absent
        for ext in ("tif", "geojson", "png"):
            assert (out / "maps" / f"{nuclide}_cps.{ext}").is_file()
    assert not any("warning" in m for m in messages)


def test_dose_geotiff_is_north_up_in_usv_h(results):
    out, _ = results
    _, dose = survey_frame(ncols=9, nrows=7, step=2.0, channels=8)
    with tifffile.TiffFile(out / "dose_uSv_h.tif") as tif:
        data = tif.pages[0].asarray()
    np.testing.assert_allclose(data, dose[::-1] * 1e6, rtol=1e-6)


def test_manifest_layers_point_at_existing_files(results):
    out, _ = results
    manifest = _strict((out / "manifest.json").read_text())
    assert manifest["schema_version"] == 1 and manifest["crs"]["source_epsg"] == 3045
    assert manifest["relocation"] is None
    assert "generated" not in json.dumps(manifest)  # no timestamps
    ids = [layer["id"] for layer in manifest["layers"]]
    assert ids == ["dose", "isolines_total", "Cs-137_cps", "Cs-137_cps_contours", "Co-60_cps", "Co-60_cps_contours"]
    for layer in manifest["layers"]:
        if layer["kind"] == "raster":
            assert (out / layer["geotiff"]["path"]).is_file()
            assert (out / layer["overlay"]["path"]).is_file()
            bins = layer["overlay"]["color_scale"]["bins"]
            assert bins[0]["low"] is None and bins[-1]["high"] is None
            assert len(layer["quad_lonlat"]) == 4
        else:
            assert (out / layer["geojson"]["path"]).is_file()
            assert [s["level"] for s in layer["styles"]] == layer["levels"]
    for path in manifest["documents"].values():
        assert (out / path).is_file()
    assert manifest["documents"]["isolines_figure"] == "isolines_total.png"
    co = next(layer for layer in manifest["layers"] if layer["id"] == "Co-60_cps")
    assert co["present"] is False and co["verdict_method"] == "config"
    assert [v["nuclide"] for v in manifest["verdicts"]] == ["Cs-137", "Co-60"]


def test_manifest_quad_is_the_raster_extent(results):
    out, _ = results
    grid = _strict((out / "manifest.json").read_text())["grid"]
    to_projected = Transformer.from_crs("EPSG:4326", "EPSG:3045", always_xy=True)
    corners = [to_projected.transform(lon, lat) for lon, lat in grid["quad_lonlat"]]
    b = grid["bounds_projected"]
    expected = [(b["west"], b["south"]), (b["east"], b["south"]), (b["east"], b["north"]), (b["west"], b["north"])]
    np.testing.assert_allclose(corners, expected, atol=1e-3)
    first = grid["first_node_projected"]
    assert b["west"] == pytest.approx(first[0] - 1.0) and b["east"] == pytest.approx(first[0] + 17.0)
    assert grid["ncols"] == 9 and grid["nrows"] == 7 and grid["step_m"] == [2.0, 2.0]
    assert grid["quad_lonlat_order"] == ["SW", "SE", "NE", "NW"]
    assert grid["raster_orientation"] == "north-up"


def test_kmz_hrefs_resolve_and_overlays_use_the_quad(results):
    out, _ = results
    manifest = _strict((out / "manifest.json").read_text())
    with zipfile.ZipFile(out / "results.kmz") as kmz:
        names = kmz.namelist()
        assert names[0] == "doc.kml"
        root = ElementTree.fromstring(kmz.read("doc.kml"))
        hrefs = [e.text for e in root.iter(f"{{{KML['k']}}}href")]
        assert sorted(hrefs) == sorted(n for n in names if n != "doc.kml")
        for href in hrefs:
            assert kmz.read(href) == (out / href).read_bytes()  # same path as in results/
    assert "dose_uSv_h.png" in hrefs and "maps/Cs-137_cps.png" in hrefs
    quads = root.findall(".//gx:LatLonQuad/k:coordinates", KML)
    assert len(quads) == len(hrefs)
    pairs = [[float(v) for v in p.split(",")] for p in quads[0].text.split()]
    np.testing.assert_allclose(pairs, manifest["grid"]["quad_lonlat"], atol=1e-8)
    styles = {s.get("id") for s in root.iter(f"{{{KML['k']}}}Style")}
    for url in root.iter(f"{{{KML['k']}}}styleUrl"):
        assert url.text[1:] in styles


def test_outputs_are_deterministic(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    for base in (a, b):
        run(_setup(base), ["maps", "export"], log=lambda _: None)
    for name in (
        "manifest.json",
        "results.kmz",
        "isolines_total.png",
        "dose_uSv_h.tif",
        "dose_uSv_h.png",
        "maps/Cs-137_cps.geojson",
    ):
        assert (a / "results" / name).read_bytes() == (b / "results" / name).read_bytes(), name


def test_export_alone_creates_what_it_needs(tmp_path):
    cfg = _setup(tmp_path)
    run(cfg, ["export"], log=lambda _: None)
    out = cfg.output_dir
    assert (out / "isolines_total.geojson").is_file() and (out / "maps" / "Co-60_cps.geojson").is_file()
    assert "overview" not in _strict((out / "manifest.json").read_text())["documents"]


def test_export_alone_never_links_reports_of_an_earlier_run(tmp_path):
    cfg = _setup(tmp_path)
    out = cfg.output_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / "rough.png").write_bytes(b"earlier dataset")
    (out / "nuclides.json").write_text('{"measured_nodes": 10201}')
    run(cfg, ["export"], log=lambda _: None)
    documents = _strict((out / "manifest.json").read_text())["documents"]
    assert "overview" not in documents
    assert documents["nuclides_verdicts"] == "nuclides.json"
    assert "10201" not in (out / "nuclides.json").read_text()  # regenerated by this run
    verdicts = _strict((out / "manifest.json").read_text())["verdicts"]
    written = _strict((out / "nuclides.json").read_text())
    assert [v["nuclide"] for v in verdicts] == [n["name"] for n in written["nuclides"]]


def test_without_overlays_and_kmz(tmp_path):
    cfg = _setup(tmp_path, "outputs: {kmz: false, png_overlays: false}\n")
    run(cfg, ["maps", "export"], log=lambda _: None)
    out = cfg.output_dir
    assert not (out / "results.kmz").exists() and not (out / "dose_uSv_h.png").exists()
    assert not (out / "maps" / "Cs-137_cps.png").exists()
    manifest = _strict((out / "manifest.json").read_text())
    assert all(layer["overlay"] is None for layer in manifest["layers"] if layer["kind"] == "raster")
    assert "kmz" not in manifest["documents"]


def test_relocation_is_passed_to_the_viewer(tmp_path):
    extra = (
        "relocation:\n  anchor_source: {easting: 458130, northing: 5549490}\n"
        "  anchor_target: {lat: 50.1, lon: 14.4}\n  rotation_deg: 30\n"
    )
    cfg = _setup(tmp_path, extra)
    run(cfg, ["export"], log=lambda _: None)
    relocation = _strict((cfg.output_dir / "manifest.json").read_text())["relocation"]
    assert relocation["anchor_source"] == {"easting": 458130.0, "northing": 5549490.0}
    assert relocation["anchor_target"] == {"lat": 50.1, "lon": 14.4}
    assert relocation["rotation_deg"] == 30.0 and relocation["rotation_sense"] == "clockwise"
    assert relocation["rotation_frame"] == "local_enu_true_north"
    assert relocation["rotation_pivot"] == "anchor_target"
    lon, lat = relocation["anchor_source_lonlat"]
    assert 14 < lon < 15 and 50 < lat < 51


def test_missing_nodes_are_transparent_in_overlays(tmp_path):
    from matplotlib.image import imread

    frame, _ = survey_frame(ncols=9, nrows=7, step=2.0, channels=8, shuffle=False)
    frame.drop(index=[0]).to_csv(tmp_path / "data.csv", index=False)  # south-west node
    (tmp_path / "config.yaml").write_text(CONFIG)
    cfg = load_config(tmp_path / "config.yaml")
    run(cfg, ["maps", "export"], log=lambda _: None)
    image = imread(cfg.output_dir / "dose_uSv_h.png")
    assert image.shape == (7, 9, 4)
    assert image[-1, 0, 3] == 0 and image[0, 0, 3] > 0
    manifest = _strict((cfg.output_dir / "manifest.json").read_text())
    assert manifest["grid"]["missing_nodes"] == 1


def test_nuclide_fits_excluded_when_no_nuclides_configured(tmp_path):
    frame, _ = survey_frame(ncols=9, nrows=7, step=2.0, channels=8)
    frame.to_csv(tmp_path / "data.csv", index=False)
    (tmp_path / "config.yaml").write_text(
        "input: {csv: data.csv}\noverview: {basemap: null}\nisolines: {levels_uSv_h: [1, 2]}\nnuclides: {}\n"
    )
    cfg = load_config(tmp_path / "config.yaml")
    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    stale = cfg.output_dir / "nuclide_fits.png"
    stale.write_bytes(b"stale")
    run(cfg, ["spectra", "export"], log=lambda _: None)
    manifest = _strict((cfg.output_dir / "manifest.json").read_text())
    assert stale.is_file()
    assert "nuclide_fits" not in manifest["documents"]


def test_nuclide_maps_figure_excluded_when_no_nuclides_configured(tmp_path):
    frame, _ = survey_frame(ncols=9, nrows=7, step=2.0, channels=8)
    frame.to_csv(tmp_path / "data.csv", index=False)
    (tmp_path / "config.yaml").write_text(
        "input: {csv: data.csv}\noverview: {basemap: null}\nisolines: {levels_uSv_h: [1, 2]}\nnuclides: {}\n"
    )
    cfg = load_config(tmp_path / "config.yaml")
    stale = cfg.output_dir / "maps" / "nuclide_maps.png"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"stale")
    run(cfg, ["export"], log=lambda _: None)
    manifest = _strict((cfg.output_dir / "manifest.json").read_text())
    assert "nuclide_maps_figure" not in manifest["documents"]


def test_kmz_with_a_missing_overlay_keeps_the_previous_archive(tmp_path):
    from hotspots.colors import DOSE_SCALE
    from hotspots.export import RasterLayer, write_kmz

    layer = RasterLayer(
        id="dose",
        title="dose",
        quantity="q",
        unit="uSv/h",
        geotiff="dose_uSv_h.tif",
        values=np.zeros((2, 2)),
        overlay="missing.png",
        overlay_quantity="q",
        scale=DOSE_SCALE,
    )
    target = tmp_path / "results.kmz"
    target.write_bytes(b"previous")
    quad = [[14.0, 50.0], [14.1, 50.0], [14.1, 50.1], [14.0, 50.1]]
    with pytest.raises(FileNotFoundError):
        write_kmz(target, tmp_path, [layer], quad)
    assert target.read_bytes() == b"previous"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["results.kmz"]

    (tmp_path / "missing.png").write_bytes(b"png")
    write_kmz(target, tmp_path, [layer], quad)
    with zipfile.ZipFile(target) as archive:
        assert archive.namelist() == ["doc.kml", "missing.png"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["missing.png", "results.kmz"]


def test_grid_outside_the_crs_domain_is_a_dataset_error(tmp_path):
    from hotspots.dataset import DatasetError, SurveyGrid
    from hotspots.export import build_manifest, quad_lonlat

    shape = (2, 2)
    grid = SurveyGrid(
        easting=1e12 + np.arange(2.0),
        northing=1e12 + np.arange(2.0),
        height_m=np.ones(shape),
        dose_usv_h=np.full(shape, 0.1),
        counts=np.zeros((*shape, 1), dtype=np.int64),
    )
    with pytest.raises(DatasetError, match="valid domain"):
        quad_lonlat(grid, "EPSG:3045")
    cfg = _setup(tmp_path)
    with pytest.raises(DatasetError, match="valid domain"):
        build_manifest(cfg, grid, [], {}, tmp_path, {"export"})
