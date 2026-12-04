"""Level 0 figure. No test touches the network: the basemap is either off or its download is replaced."""

import numpy as np
import pytest
from survey_helpers import ORIGIN

from hotspots import overview
from hotspots.dataset import SurveyGrid
from hotspots.overview import grid_extent, nice_length, plot_overview

PNG = b"\x89PNG\r\n\x1a\n"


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
