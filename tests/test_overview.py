"""Level 0 figure. No test touches the network: the basemap is either off or its download is replaced."""

import inspect
import json

import numpy as np
import pytest
import tifffile
from survey_helpers import ORIGIN, survey_frame, write_geotiff

from hotspots import overview
from hotspots.colors import DOSE_SCALE, ColorBin, ColorScale, level_scale
from hotspots.config import ConfigError, parse_config
from hotspots.dataset import SurveyGrid
from hotspots.overview import grid_extent, nice_length, plot_overview, stepped_colorbar
from hotspots.pipeline import run

PNG = b"\x89PNG\r\n\x1a\n"


def test_source_and_cartographic_annotations(tmp_path, monkeypatch):
    figures = []
    monkeypatch.setattr(overview, "save_figure", lambda figure, *_args: figures.append(figure))
    grid = _grid()
    plot_overview(tmp_path / "map.png", grid, grid.dose_usv_h, "EPSG:3045", None, source_label="GeoTIFF")
    axis = figures[0].axes[0]
    assert "GeoTIFF" in axis.get_title() and "EPSG:3045" in axis.get_title()
    assert figures[0].axes[1].get_ylabel() == "H*(10) dose rate [µSv/h]"
    assert any(text.get_text() == "N" for text in axis.texts)
    assert any(text.get_text().endswith(" m") for text in axis.texts)


def _geotiff_config(tmp_path, enabled=True):
    frame, dose = survey_frame()
    frame.to_csv(tmp_path / "data.csv", index=False)
    raster = dose * 3
    raster[0, 0] = np.nan
    write_geotiff(tmp_path / "dose.tif", raster[::-1], ORIGIN, 2.0)
    config = parse_config(
        {
            "input": {"csv": "data.csv", "geotiff": "dose.tif"},
            "overview": {"basemap": None, "geotiff": enabled},
            "nuclides": {},
        },
        tmp_path,
    )
    return config, dose, raster


def test_geotiff_overview_is_independent_of_csv_and_preserves_no_data(tmp_path, monkeypatch):
    import hotspots.pipeline as pipeline

    plotted = {}

    def capture(path, grid, values, *args, **kwargs):
        plotted[path.name] = values.copy()
        return plot_overview(path, grid, values, *args, **kwargs)

    monkeypatch.setattr(pipeline, "plot_overview", capture)
    config, dose, raster = _geotiff_config(tmp_path)
    context = run(config, ["overview", "export"], log=lambda _: None)
    np.testing.assert_allclose(context.dose, dose * 1e6)
    np.testing.assert_allclose(plotted["rough.png"], dose * 1e6)
    np.testing.assert_allclose(plotted["overview_geotiff.png"], raster * 1e6, rtol=1e-6)
    out = config.output_dir
    assert (out / "rough.png").read_bytes()[:8] == PNG
    assert (out / "overview_geotiff.png").read_bytes()[:8] == PNG
    with tifffile.TiffFile(out / "overview_geotiff_uSv_h.tif") as image:
        np.testing.assert_allclose(image.asarray()[::-1], raster * 1e6, rtol=1e-6)
        assert image.pages[0].geotiff_tags["ProjectedCSTypeGeoKey"] == 3045
        assert image.pages[0].tags[42113].value == "nan"
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["documents"]["overview_geotiff"] == "overview_geotiff.png"
    assert manifest["documents"]["overview_geotiff_raster"] == "overview_geotiff_uSv_h.tif"


@pytest.mark.parametrize("mode", ["disabled", "missing", "invalid", "export_only"])
def test_manifest_never_links_stale_geotiff_overview(tmp_path, mode):
    from dataclasses import replace

    config, _, _ = _geotiff_config(tmp_path, enabled=mode != "disabled")
    config.output_dir.mkdir()
    for name in ("overview_geotiff.png", "overview_geotiff_uSv_h.tif"):
        (config.output_dir / name).write_bytes(b"stale")
    if mode == "missing":
        config = replace(config, input=replace(config.input, geotiff=None))
    elif mode == "invalid":
        (tmp_path / "dose.tif").write_bytes(b"invalid")
    run(config, ["export"] if mode == "export_only" else ["overview", "export"], log=lambda _: None)
    documents = json.loads((config.output_dir / "manifest.json").read_text())["documents"]
    assert not any(key.startswith("overview_geotiff") for key in documents)


def test_overview_geotiff_flag_requires_boolean(tmp_path):
    with pytest.raises(ConfigError, match="overview.geotiff"):
        _geotiff_config(tmp_path, enabled="yes")


def _grid():
    shape = (6, 8)
    dose = np.linspace(-0.1, 60.0, 48).reshape(shape)  # zero and negative values must not break the colours
    dose[2, 3] = np.nan
    return SurveyGrid(
        easting=ORIGIN[0] + 2.0 * np.arange(8),
        northing=ORIGIN[1] + 2.0 * np.arange(6),
        height_m=np.ones(shape),
        dose_usv_h=dose,
        counts=np.zeros((*shape, 1), dtype=np.int64),
    )


def test_grid_extent_is_half_a_step_beyond_the_nodes():
    west, east, south, north = grid_extent(_grid())
    assert (west, south) == (ORIGIN[0] - 1.0, ORIGIN[1] - 1.0)
    assert (east, north) == (ORIGIN[0] + 15.0, ORIGIN[1] + 11.0)


@pytest.mark.parametrize(("target", "length"), [(23.0, 20.0), (9.9, 5.0), (1.0, 1.0), (0.31, 0.2)])
def test_nice_length(target, length):
    assert nice_length(target) == pytest.approx(length)


def test_without_basemap(tmp_path):
    grid = _grid()
    messages = []
    drawn = plot_overview(tmp_path / "rough.png", grid, grid.dose_usv_h, "EPSG:3045", None, messages.append)
    assert not drawn
    assert (tmp_path / "rough.png").read_bytes()[:8] == PNG
    assert not any("warning" in m for m in messages)


def test_failed_download_falls_back_with_a_warning(tmp_path, monkeypatch):
    import contextily

    def offline(*_args, **_kwargs):
        raise ConnectionError("no network")

    monkeypatch.setattr(contextily, "add_basemap", offline)
    grid = _grid()
    messages = []
    drawn = plot_overview(
        tmp_path / "rough.png", grid, grid.dose_usv_h, "EPSG:3045", "Esri.WorldImagery", messages.append
    )
    assert not drawn
    assert (tmp_path / "rough.png").read_bytes()[:8] == PNG
    assert any(m.startswith("warning: overview: basemap download failed (ConnectionError)") for m in messages)


def test_unknown_provider_falls_back_with_a_warning(tmp_path):
    grid = _grid()
    messages = []
    assert not plot_overview(tmp_path / "r.png", grid, grid.dose_usv_h, "EPSG:3045", "No.SuchProvider", messages.append)
    assert any("provider not found" in m for m in messages)
    assert (tmp_path / "r.png").is_file()


def test_basemap_is_drawn_in_the_survey_crs(tmp_path, monkeypatch):
    import contextily

    calls = []

    def fake(ax, crs, source, **kwargs):
        calls.append((crs, source.name, ax.get_xlim()))

    monkeypatch.setattr(contextily, "add_basemap", fake)
    grid = _grid()
    assert plot_overview(tmp_path / "r.png", grid, grid.dose_usv_h, "EPSG:3045", "Esri.WorldImagery", lambda _: None)
    crs, name, xlim = calls[0]
    assert crs == "EPSG:3045" and name == "Esri.WorldImagery"
    west, east, _, _ = grid_extent(grid)
    assert xlim[0] < west and xlim[1] > east  # limits set before the tiles are requested


def test_centre_coordinates_use_hemisphere_letters(tmp_path, monkeypatch):
    titles = []
    original_save = overview.save_figure

    def capture(fig, path, dpi):
        titles.append(fig.axes[0].get_title())
        original_save(fig, path, dpi)

    monkeypatch.setattr(overview, "save_figure", capture)

    # UTM zone 18S (EPSG:32718): Southern and Western hemisphere (~18.08° S, ~75.00° W)
    shape = (4, 4)
    sw_grid = SurveyGrid(
        easting=500000.0 + 2.0 * np.arange(4),
        northing=8000000.0 + 2.0 * np.arange(4),
        height_m=np.ones(shape),
        dose_usv_h=np.full(shape, 0.2),
        counts=np.zeros((*shape, 1), dtype=np.int64),
    )
    plot_overview(tmp_path / "sw.png", sw_grid, sw_grid.dose_usv_h, "EPSG:32718", None, lambda _: None)
    assert "° S, " in titles[0] and "° W;" in titles[0]
    assert "centre -" not in titles[0] and ", -" not in titles[0]

    # Northern and Eastern hemisphere (EPSG:3045)
    ne_grid = _grid()
    plot_overview(tmp_path / "ne.png", ne_grid, ne_grid.dose_usv_h, "EPSG:3045", None, lambda _: None)
    assert "° N, " in titles[1] and "° E;" in titles[1]


def test_stepped_colorbar_uses_pointed_open_ends_for_dose_scale():
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    fig = Figure(figsize=(6, 5), layout="constrained")
    ax = fig.add_subplot()
    stepped_colorbar(fig, ax, DOSE_SCALE, "H*(10) dose rate [µSv/h]")
    FigureCanvasAgg(fig)
    fig.canvas.draw()

    cbar_ax = fig.axes[1]
    assert list(cbar_ax.get_yticks()) == [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    assert [t.get_text() for t in cbar_ax.get_yticklabels()] == ["0.2", "1", "2", "5", "10", "100"]
    assert cbar_ax.get_ylim() == (0.0, 5.0)
    assert len(cbar_ax.patches) == 2
    assert cbar_ax.patches[0].get_facecolor() == pytest.approx((*(c / 255 for c in DOSE_SCALE.bins[0].rgba[:3]), 1.0))
    assert cbar_ax.patches[1].get_facecolor() == pytest.approx((*(c / 255 for c in DOSE_SCALE.bins[-1].rgba[:3]), 1.0))

    # ColorScale.mpl() remains unchanged (all 7 bins in the colormap).
    cmap, norm = DOSE_SCALE.mpl()
    assert len(cmap.colors) == len(DOSE_SCALE.bins) == 7
    assert len(norm.boundaries) == 8


def test_stepped_colorbar_falls_back_for_short_or_bounded_scales():
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    short_scale = level_scale([2.0], "counts/s", 0)
    fig = Figure(figsize=(6, 5), layout="constrained")
    ax = fig.add_subplot()
    stepped_colorbar(fig, ax, short_scale, "net [cps]")
    FigureCanvasAgg(fig)
    fig.canvas.draw()
    cbar_ax = fig.axes[1]
    assert len(cbar_ax.patches) == 0
    assert [t.get_text() for t in cbar_ax.get_yticklabels()] == ["2"]

    bounded_scale = ColorScale(
        unit="u",
        bins=(
            ColorBin(0.0, 1.0, (0, 100, 0, 255), "0-1"),
            ColorBin(1.0, 2.0, (200, 200, 0, 255), "1-2"),
            ColorBin(2.0, 5.0, (200, 0, 0, 255), "2-5"),
        ),
    )
    fig2 = Figure(figsize=(6, 5), layout="constrained")
    ax2 = fig2.add_subplot()
    stepped_colorbar(fig2, ax2, bounded_scale, "bounded")
    FigureCanvasAgg(fig2)
    fig2.canvas.draw()
    assert len(fig2.axes[1].patches) == 0
    assert [t.get_text() for t in fig2.axes[1].get_yticklabels()] == ["1", "2"]


@pytest.mark.parametrize("shape", [(1, 1), (1, 4), (4, 1)])
def test_grid_extent_of_a_single_row_or_column_is_finite(shape):
    rows, cols = shape
    grid = SurveyGrid(
        easting=ORIGIN[0] + 2.0 * np.arange(cols),
        northing=ORIGIN[1] + 2.0 * np.arange(rows),
        height_m=np.ones(shape),
        dose_usv_h=np.full(shape, 0.2),
        counts=np.zeros((*shape, 1), dtype=np.int64),
    )
    west, east, south, north = grid_extent(grid)
    assert all(np.isfinite([west, east, south, north]))
    assert west < east and south < north
    step = 2.0 if max(shape) > 1 else 1.0
    assert east - west == pytest.approx(2.0 * (cols - 1) + step)
    assert north - south == pytest.approx(2.0 * (rows - 1) + step)


@pytest.mark.parametrize("target", [0.0, -1.0, np.nan, np.inf])
def test_nice_length_rejects_non_positive_or_non_finite_targets(target):
    with pytest.raises(ValueError, match="finite positive"):
        nice_length(target)


def test_basemap_download_is_given_a_timeout(tmp_path, monkeypatch):
    import contextily

    kwargs_seen = []
    monkeypatch.setattr(contextily, "add_basemap", lambda *_args, **kwargs: kwargs_seen.append(kwargs))
    grid = _grid()
    assert plot_overview(tmp_path / "r.png", grid, grid.dose_usv_h, "EPSG:3045", "Esri.WorldImagery", lambda _: None)
    assert kwargs_seen[0]["timeout"] == overview.TILE_TIMEOUT_S
    assert "timeout" in inspect.signature(contextily.plotting.add_basemap).parameters  # the real one accepts it
