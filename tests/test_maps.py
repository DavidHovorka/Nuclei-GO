import dataclasses
import json
import math
from pathlib import Path

import numpy as np
import pytest
from pyproj import Transformer
from survey_helpers import ORIGIN

from hotspots.colors import level_scale
from hotspots.config import EnergyWindow, NuclideConfig, parse_config
from hotspots.dataset import SurveyGrid
from hotspots.isolines import LevelResult
from hotspots.maps import (
    NuclideMap,
    _nice_series,
    _verdict_text,
    auto_levels,
    compute_nuclide_map,
    half_sample_mode,
    nuclide_geojson,
    plot_nuclide_maps,
    remove_islands,
)
from hotspots.spectra import NetRate
from hotspots.verdicts import NuclideVerdict

NUCLIDE = NuclideConfig(
    name="Cs-137",
    present=None,
    lines_kev=(661.7,),
    windows=(EnergyWindow(peak=(615, 711), left=(510, 546), right=(729, 765)),),
)
TO_PROJECTED = Transformer.from_crs("EPSG:4326", "EPSG:3045", always_xy=True)


def _grid(nrows=40, ncols=50, step=(1.0, 1.0)) -> SurveyGrid:
    shape = (nrows, ncols)
    return SurveyGrid(
        easting=ORIGIN[0] + step[0] * np.arange(ncols),
        northing=ORIGIN[1] + step[1] * np.arange(nrows),
        height_m=np.full(shape, 1.05),
        dose_usv_h=np.full(shape, 0.1),
        counts=np.zeros((*shape, 1), dtype=np.int64),
    )


def _rate(grid, peak_cps=0.0, centre=(30.0, 15.0), offset=0.0, sigma=0.3, seed=0, width_m=3.0) -> NetRate:
    """Gaussian hotspot of ``peak_cps`` at ``centre`` (metres east/north of the first node) plus noise."""
    rng = np.random.default_rng(seed)
    x = grid.easting - grid.easting[0]
    y = grid.northing - grid.northing[0]
    r2 = (x[None, :] - centre[0]) ** 2 + (y[:, None] - centre[1]) ** 2
    signal = peak_cps * np.exp(-0.5 * r2 / width_m**2)
    noise = rng.normal(0.0, sigma, grid.shape)
    return NetRate(cps=offset + signal + noise, sigma_cps=np.full(grid.shape, sigma))


def _config(**maps):
    return parse_config({"input": {"csv": "a.csv"}, "maps": {"smoothing_sigma_m": 1, **maps}}, Path("."))


def _verdict(present=True):
    return NuclideVerdict("Cs-137", present, "auto", 12.0 if present else 1.0, {})


def _centroid(ring):
    lon = sum(p[0] for p in ring[:-1]) / (len(ring) - 1)
    lat = sum(p[1] for p in ring[:-1]) / (len(ring) - 1)
    return TO_PROJECTED.transform(lon, lat)


def test_auto_levels_are_a_1_2_5_series_from_the_noise_threshold():
    assert auto_levels(0.2, 11.0, 5.0) == [1.0, 2.0, 5.0, 10.0]
    assert auto_levels(0.21, 11.0, 5.0) == [2.0, 5.0, 10.0]  # first level at or above 1.05
    assert auto_levels(0.3, 0.5, 5.0) == [2.0]  # never reached, but the threshold is on record
    assert auto_levels(0.0, 10.0, 5.0) == [] and auto_levels(math.nan, 10.0, 5.0) == []


def test_auto_levels_are_thinned_for_strong_sources():
    levels = auto_levels(0.35, 4000.0, 5.0)
    assert levels == [2.0, 5.0, 10.0, 20.0, 50.0, 100.0, 200.0, 500.0, 1000.0, 2000.0]
    levels = auto_levels(0.01, 1e6, 5.0)
    assert len(levels) <= 10 and levels[0] == 0.1 and levels[-1] <= 1e6


def test_half_sample_mode_ignores_both_tails():
    rng = np.random.default_rng(1)
    background = rng.normal(-1.2, 0.3, 3000)
    hot = rng.uniform(5, 4000, 5000)  # a wide positive field over 60 % of the nodes
    cold = rng.uniform(-60, -5, 300)  # negative cross-talk
    values = np.concatenate([background, hot, cold, [np.nan]])
    assert half_sample_mode(values) == pytest.approx(-1.2, abs=0.15)
    assert np.median(values[np.isfinite(values)]) > 0.5  # what a median would have given
    assert half_sample_mode(np.array([1.0, 2.0])) == 1.5
    assert math.isnan(half_sample_mode(np.array([np.nan])))


def test_remove_islands_drops_small_and_insignificant_groups():
    values = np.zeros((12, 12))
    sd = np.ones((12, 12))
    values[1, 1] = 9.0  # one node: smaller than 5 m^2
    values[6:9, 6:9] = 9.0  # nine nodes, significant
    values[1:4, 8:11] = 6.0  # nine nodes, but locally only 2 sd
    sd[1:4, 8:11] = 3.0
    out, removed = remove_islands(values, sd, 5.0, 5.0, 5.0, (1.0, 1.0))
    assert removed == 2
    assert out[1, 1] < 5 and (out[1:4, 8:11] < 5).all()
    assert (out[6:9, 6:9] == 9.0).all()
    assert values[1, 1] == 9.0  # input untouched


def test_remove_islands_scales_with_the_cell_area():
    values = np.zeros((10, 10))
    values[2, 2] = values[2, 3] = 9.0  # two nodes
    sd = np.ones((10, 10))
    _, removed_fine = remove_islands(values, sd, 5.0, 5.0, 5.0, (1.0, 1.0))  # 2 m^2 < 5 m^2
    _, removed_coarse = remove_islands(values, sd, 5.0, 5.0, 5.0, (2.0, 2.0))  # 8 m^2
    assert removed_fine == 1 and removed_coarse == 0
    _, removed_single = remove_islands(values, sd, 5.0, 0.0, 5.0, (1.0, 1.0))
    assert removed_single == 0  # min area 0 keeps everything significant


def test_hotspot_contour_is_centred_on_the_source_and_offset_removed():
    grid = _grid()
    nmap = compute_nuclide_map(grid, _config(), NUCLIDE, _rate(grid, 50.0, offset=-1.15), _verdict())
    assert nmap.baseline_cps == pytest.approx(-1.15, abs=0.1)
    assert nmap.noise_cps == pytest.approx(0.3 / (2 * math.sqrt(math.pi)), rel=0.1)  # sigma 1 m on a 1 m grid
    assert nmap.levels[0] >= 5 * nmap.noise_cps and nmap.levels[-1] <= nmap.max_excess_cps
    assert nmap.levels_reached == nmap.levels
    doc = nuclide_geojson(nmap, "EPSG:3045")
    json.dumps(doc, allow_nan=False)
    top = doc["features"][-1]
    assert top["properties"]["level_cps"] == nmap.levels[-1]
    assert top["properties"]["nuclide"] == "Cs-137" and top["properties"]["present"] is True
    assert top["properties"]["unit"] == "counts/s" and top["properties"]["smoothing_sigma_m"] == 1.0
    east, north = _centroid(top["geometry"]["coordinates"][0][0])
    assert east - ORIGIN[0] == pytest.approx(30.0, abs=0.5)
    assert north - ORIGIN[1] == pytest.approx(15.0, abs=0.5)
    for feature in doc["features"]:  # RFC 7946: outer rings counter-clockwise
        ring = np.array(feature["geometry"]["coordinates"][0][0])
        assert 0.5 * np.sum(ring[:-1, 0] * ring[1:, 1] - ring[1:, 0] * ring[:-1, 1]) > 0


def test_absent_nuclide_gets_an_empty_map_with_its_verdict():
    grid = _grid()
    nmap = compute_nuclide_map(grid, _config(), NUCLIDE, _rate(grid, 0.0, offset=-1.15), _verdict(False))
    doc = nuclide_geojson(nmap, "EPSG:3045")
    assert doc["features"] == []
    assert doc["metadata"]["present"] is False and doc["metadata"]["verdict_method"] == "auto"
    assert doc["metadata"]["levels_not_reached"] == nmap.levels and len(nmap.levels) == 1
    assert nmap.raw_cps.shape == grid.shape  # the raster is still there


def test_anisotropic_grid_and_configured_levels():
    grid = _grid(nrows=20, ncols=60, step=(1.0, 2.0))
    cfg = _config(levels_cps=[3, 10])
    nmap = compute_nuclide_map(grid, cfg, NUCLIDE, _rate(grid, 30.0, centre=(20.0, 20.0)), _verdict())
    assert nmap.levels == [3.0, 10.0] and nmap.levels_source == "config"
    doc = nuclide_geojson(nmap, "EPSG:3045")
    east, north = _centroid(doc["features"][-1]["geometry"]["coordinates"][0][0])
    assert east - ORIGIN[0] == pytest.approx(20.0, abs=0.7)
    assert north - ORIGIN[1] == pytest.approx(20.0, abs=1.0)


def test_noise_islands_do_not_reach_the_geojson():
    grid = _grid()
    rate = _rate(grid, 50.0)
    rate.cps[5, 5] += 40.0  # one wild node far from the hotspot
    nmap = compute_nuclide_map(grid, _config(smoothing_sigma_m=0), NUCLIDE, rate, _verdict())
    lowest = nuclide_geojson(nmap, "EPSG:3045")["features"][0]
    assert lowest["properties"]["polygons"] == 1
    assert nmap.islands_removed == 1
    cfg = _config(smoothing_sigma_m=0, min_polygon_area_m2=0)
    unfiltered = compute_nuclide_map(grid, cfg, NUCLIDE, rate, _verdict())
    assert nuclide_geojson(unfiltered, "EPSG:3045")["features"][0]["properties"]["polygons"] == 2


def test_missing_nodes_stay_missing():
    grid = _grid()
    rate = _rate(grid, 50.0)
    grid.valid[10:14, 10:14] = False
    rate.cps[~grid.valid] = np.nan
    rate.sigma_cps[~grid.valid] = np.nan
    nmap = compute_nuclide_map(grid, _config(), NUCLIDE, rate, _verdict())
    assert np.isnan(nmap.excess_cps[10:14, 10:14]).all()
    assert np.isfinite(nmap.baseline_cps) and np.isfinite(nmap.noise_cps)


def test_combined_figure_is_written(tmp_path):
    grid = _grid()
    maps = [
        compute_nuclide_map(grid, _config(), NUCLIDE, _rate(grid, 50.0), _verdict()),
        compute_nuclide_map(
            grid, _config(), dataclasses.replace(NUCLIDE, name="Co-60"), _rate(grid, 0.0, seed=3), _verdict(False), 1
        ),
        compute_nuclide_map(grid, _config(), dataclasses.replace(NUCLIDE, name="Ir-192"), _rate(grid), _verdict(), 2),
    ]
    plot_nuclide_maps(tmp_path / "maps.png", grid, maps)
    assert (tmp_path / "maps.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_manual_low_levels_are_not_dropped_by_auto_min_sigma():
    grid = _grid(nrows=20, ncols=20)
    cps = np.zeros(grid.shape)
    sd = np.ones(grid.shape)
    cps[8:12, 8:12] = 3.0  # 16 m^2, local significance 3 sigma (< auto_min_sigma=5)
    cps[2, 2] = 3.0  # 1 m^2 single node (< min_polygon_area_m2=5)
    rate = NetRate(cps=cps, sigma_cps=sd)

    cfg = _config(smoothing_sigma_m=0, levels_cps=[2.0], auto_min_sigma=5.0, min_polygon_area_m2=5.0)
    nmap = compute_nuclide_map(grid, cfg, NUCLIDE, rate, _verdict())
    assert nmap.levels_source == "config"
    assert nmap.islands_removed == 1  # only the 1 m^2 node is dropped; the 16 m^2 3-sigma block survives
    assert nmap.levels_reached == [2.0]
    features = nuclide_geojson(nmap, "EPSG:3045")["features"]
    assert len(features) == 1 and features[0]["properties"]["polygons"] == 1

    cfg_keep_all = _config(smoothing_sigma_m=0, levels_cps=[2.0], auto_min_sigma=5.0, min_polygon_area_m2=0)
    nmap_all = compute_nuclide_map(grid, cfg_keep_all, NUCLIDE, rate, _verdict())
    assert nmap_all.islands_removed == 0
    assert nmap_all.contoured_cps is nmap_all.excess_cps
    assert nuclide_geojson(nmap_all, "EPSG:3045")["features"][0]["properties"]["polygons"] == 2

    # In auto mode, min_polygon_area_m2=0 still enforces the local auto_min_sigma filter.
    auto_cps = np.zeros(grid.shape)
    auto_sd = np.ones(grid.shape)
    auto_cps[8:12, 8:12] = 10.0  # 10 sigma: survives
    auto_cps[2:5, 2:5] = 8.0
    auto_sd[2:5, 2:5] = 4.0  # 2 local sigma (< 5): dropped even with min_polygon_area_m2=0
    auto_cfg = _config(smoothing_sigma_m=0, levels_cps="auto", auto_min_sigma=5.0, min_polygon_area_m2=0)
    auto_map = compute_nuclide_map(grid, auto_cfg, NUCLIDE, NetRate(cps=auto_cps, sigma_cps=auto_sd), _verdict())
    assert auto_map.islands_removed == 1
    assert nuclide_geojson(auto_map, "EPSG:3045")["features"][0]["properties"]["polygons"] == 1


def test_source_on_an_empty_background_still_gets_levels_and_polygons():
    grid = _grid()
    live_time = _config().spectrum.live_time_s
    signal = _rate(grid, 270.0, sigma=0.0, width_m=1.5).cps
    counts = np.random.default_rng(1).poisson(np.clip(signal, 0, None) * live_time)  # mostly zero far away
    cps = counts / live_time
    rate = NetRate(cps=cps, sigma_cps=np.sqrt(counts) / live_time)
    nmap = compute_nuclide_map(grid, _config(), NUCLIDE, rate, _verdict())
    assert nmap.noise_cps > 0
    assert nmap.levels
    features = nuclide_geojson(nmap, "EPSG:3045")["features"]
    assert features and features[0]["properties"]["polygons"] >= 1
    x, y = _centroid(features[0]["geometry"]["coordinates"][0][0])
    assert x - ORIGIN[0] == pytest.approx(30.0, abs=1.5) and y - ORIGIN[1] == pytest.approx(15.0, abs=1.5)


def test_nuclide_geojson_polygon_count_matches_emitted_coordinates():
    normal = np.array(
        [
            [ORIGIN[0], ORIGIN[1]],
            [ORIGIN[0] + 10.0, ORIGIN[1]],
            [ORIGIN[0] + 10.0, ORIGIN[1] + 10.0],
            [ORIGIN[0], ORIGIN[1] + 10.0],
            [ORIGIN[0], ORIGIN[1]],
        ]
    )
    sliver = np.array(
        [
            [ORIGIN[0] + 20.0, ORIGIN[1] + 20.0],
            [ORIGIN[0] + 20.0001, ORIGIN[1] + 20.0],
            [ORIGIN[0] + 20.0001, ORIGIN[1] + 20.0001],
            [ORIGIN[0] + 20.0, ORIGIN[1] + 20.0001],
            [ORIGIN[0] + 20.0, ORIGIN[1] + 20.0],
        ]
    )
    zeros = np.zeros((4, 4))
    nmap = NuclideMap(
        name="Cs-137",
        raw_cps=zeros,
        excess_cps=zeros,
        contoured_cps=zeros,
        baseline_cps=0.0,
        noise_cps=0.5,
        smoothing_sigma_m=1.0,
        levels=[2.0],
        levels_source="config",
        results=[LevelResult(2.0, [[normal], [sliver]], 10)],
        islands_removed=0,
        verdict=_verdict(),
        scale=level_scale([2.0], "counts/s", 0),
    )
    (feature,) = nuclide_geojson(nmap, "EPSG:3045")["features"]
    assert len(feature["geometry"]["coordinates"]) == 1
    assert feature["properties"]["polygons"] == 1


@pytest.mark.parametrize(
    ("verdict", "expected"),
    [
        (NuclideVerdict("Cs-137", True, "auto", 264.04, {}), "present (auto, score 264.0)"),
        (NuclideVerdict("Co-60", False, "auto", 3.0, {}), "absent (auto, score 3.0)"),
        (NuclideVerdict("Ir-192", True, "config", 12.34, {}), "present (config, score 12.3)"),
        (NuclideVerdict("Co-57", False, "config", None, {}), "absent (config)"),
    ],
)
def test_verdict_text_matches_report_wording_and_rounding(verdict, expected):
    zeros = np.zeros((2, 2))
    nmap = NuclideMap(
        name=verdict.name,
        raw_cps=zeros,
        excess_cps=zeros,
        contoured_cps=zeros,
        baseline_cps=0.0,
        noise_cps=0.5,
        smoothing_sigma_m=1.0,
        levels=[2.0],
        levels_source="auto",
        results=[],
        islands_removed=0,
        verdict=verdict,
        scale=level_scale([2.0], "counts/s", 0),
    )
    assert _verdict_text(nmap) == expected


def test_combined_figure_suptitle_states_origin_and_markers(tmp_path, monkeypatch):
    from hotspots import overview

    captured = []
    original_save = overview.save_figure

    def capture(fig, path, dpi):
        captured.append((fig.get_suptitle(), [ax.get_title() for ax in fig.axes[:2]]))
        original_save(fig, path, dpi)

    monkeypatch.setattr(overview, "save_figure", capture)
    grid = _grid()
    maps = [
        compute_nuclide_map(grid, _config(), NUCLIDE, _rate(grid, 50.0), NuclideVerdict("Cs-137", True, "auto", 264.0)),
        compute_nuclide_map(
            grid,
            _config(),
            dataclasses.replace(NUCLIDE, name="Co-60"),
            _rate(grid, 0.0, seed=3),
            NuclideVerdict("Co-60", False, "auto", 3.0),
            1,
        ),
    ]
    plot_nuclide_maps(tmp_path / "maps.png", grid, maps)
    suptitle, titles = captured[0]
    lines = suptitle.splitlines()
    assert len(lines) == 2
    assert f"E = {ORIGIN[0]:.2f}, N = {ORIGIN[1]:.2f} m" in lines[1]
    assert "grey =" in lines[1] and "+ =" in lines[1]
    assert titles[0].startswith("Cs-137: present (auto, score 264.0)\n")
    assert titles[1].startswith("Co-60: absent (auto, score 3.0)\n")


@pytest.mark.parametrize(
    ("noise", "top", "min_sigma"),
    [
        (0.0, 10.0, 5.0),
        (-1.0, 10.0, 5.0),
        (math.nan, 10.0, 5.0),
        (math.inf, 10.0, 5.0),
        (0.5, 10.0, 0.0),
        (0.5, 10.0, -2.0),
        (0.5, 10.0, math.nan),
        (0.5, 10.0, math.inf),
        (0.5, math.nan, 5.0),
        (0.5, math.inf, 5.0),
        (0.5, -math.inf, 5.0),
        (1e200, 10.0, 1e200),  # start overflows to inf
        (1e-200, 10.0, 1e-200),  # start underflows to 0.0
    ],
)
def test_auto_levels_rejects_non_finite_and_invalid_inputs(noise, top, min_sigma):
    assert auto_levels(noise, top, min_sigma) == []


def test_nice_series_and_auto_levels_do_not_overflow_near_float_max():
    assert _nice_series(1e308, 1.7e308, (1, 2, 5), 1) == [1e308]
    assert _nice_series(1e308, 1.7e308, (1,), 1) == [1e308]
    assert _nice_series(1.5e308, 1.7e308, (1, 2, 5), 1) == []
    levels = auto_levels(5e307, 1.7e308, 2.0)
    assert levels == [1e308]
    assert all(math.isfinite(lv) for lv in levels)
    assert auto_levels(1e308, 1.7e308, 1.5) == []


def test_remove_islands_handles_nan_and_zero_sd_safely():
    values = np.full((12, 12), -10.0)
    sd = np.ones((12, 12))
    values[1:4, 1:4] = 9.0
    sd[1:4, 1:4] = np.nan  # NaN sd must not become +inf
    values[1:4, 7:10] = 0.0
    sd[1:4, 7:10] = 0.0  # sd == 0 with values <= 0 must not become +inf
    values[7:10, 1:4] = 9.0
    sd[7:10, 1:4] = 0.0  # sd == 0 with values > 0 is +inf significance

    out, removed = remove_islands(values, sd, -1.0, 5.0, 5.0, (1.0, 1.0))
    assert removed == 2
    assert (out[1:4, 1:4] < -1.0).all()
    assert (out[1:4, 7:10] < -1.0).all()
    assert (out[7:10, 1:4] == 9.0).all()

    out_manual, removed_manual = remove_islands(values, sd, -1.0, 5.0, -math.inf, (1.0, 1.0))
    assert removed_manual == 0
    assert (out_manual[1:4, 1:4] == 9.0).all()
    assert (out_manual[1:4, 7:10] == 0.0).all()


def test_manual_levels_keep_contours_with_nan_sd():
    grid = _grid(nrows=20, ncols=20)
    cps = np.zeros(grid.shape)
    sd = np.full(grid.shape, np.nan)
    cps[6:10, 6:10] = 4.0  # 16 m^2 >= min_polygon_area_m2
    cps[1, 1] = 4.0  # 1 m^2 < min_polygon_area_m2
    rate = NetRate(cps=cps, sigma_cps=sd)

    cfg = _config(smoothing_sigma_m=0, levels_cps=[2.0], min_polygon_area_m2=5.0)
    nmap = compute_nuclide_map(grid, cfg, NUCLIDE, rate, _verdict())
    assert nmap.levels_source == "config"
    assert nmap.islands_removed == 1
    assert nmap.levels_reached == [2.0]
    features = nuclide_geojson(nmap, "EPSG:3045")["features"]
    assert len(features) == 1 and features[0]["properties"]["polygons"] == 1


@pytest.mark.parametrize("levels_cps", [[-5.0, -1.0, 2.0], [0.0, 2.0]])
def test_plot_nuclide_maps_handles_non_positive_manual_levels(tmp_path, levels_cps):
    grid = _grid(nrows=12, ncols=12)
    # The config rejects non-positive levels, so inject them directly to exercise the plot guard.
    cfg = _config(smoothing_sigma_m=0, levels_cps=[2.0], min_polygon_area_m2=0)
    nmap = compute_nuclide_map(grid, cfg, NUCLIDE, _rate(grid, 5.0, centre=(6.0, 6.0)), _verdict())
    nmap = dataclasses.replace(nmap, levels=levels_cps)
    out = tmp_path / "negative_levels.png"
    plot_nuclide_maps(out, grid, [nmap])
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_confirm_islands_drops_islands_without_spectral_peaks():
    from hotspots.maps import confirm_islands

    values = np.zeros((20, 30))
    values[3:6, 3:6] = 10.0  # confirmed island
    values[12:15, 20:24] = 8.0  # cross-talk island
    checked = []

    def confirm(node):
        checked.append(node)
        return 12.0 if node[0] < 10 else 1.0

    out, dropped = confirm_islands(values, 5.0, confirm, 5.0)
    assert dropped == 1 and 2 <= len(checked) <= 10  # at most five maxima per island
    assert (out[3:6, 3:6] == 10.0).all() and (out[12:15, 20:24] < 5.0).all()
    assert confirm_islands(np.zeros((4, 4)), 5.0, confirm, 5.0)[1] == 0


def test_map_uses_confirmation_only_when_enabled():
    grid = _grid()
    rate = _rate(grid, peak_cps=20.0)
    verdict = NuclideVerdict("Cs-137", True, "auto", 20.0)
    rejected = compute_nuclide_map(grid, _config(), NUCLIDE, rate, verdict, confirm=lambda node: 0.0)
    assert not rejected.levels_reached and rejected.islands_removed >= 1
    off = compute_nuclide_map(grid, _config(confirm_islands=False), NUCLIDE, rate, verdict, confirm=lambda node: 0.0)
    assert off.levels_reached
    plain = compute_nuclide_map(grid, _config(), NUCLIDE, rate, verdict)
    assert plain.levels_reached == off.levels_reached


def test_confirm_islands_keeps_an_island_when_a_weaker_maximum_confirms():
    from hotspots.maps import confirm_islands

    values = np.zeros((20, 30))
    values[5:12, 3:20] = 6.0  # one island: a residual maximum and a real source further along it
    values[8, 5] = 11.0  # residual next to a strong source, fails the spectral test
    values[8, 16] = 9.0  # real source, confirmed
    out, dropped = confirm_islands(values, 5.0, lambda node: 8.0 if node == (8, 16) else 0.5, 5.0)
    assert dropped == 0 and out is values


def test_confirm_islands_counts_a_plateau_once_and_reaches_a_weaker_maximum():
    from hotspots.maps import confirm_islands

    values = np.full((20, 30), 6.0)
    values[0, :] = values[-1, :] = values[:, 0] = values[:, -1] = 0.0  # one island
    values[4:7, 4:7] = 10.0  # 3 x 3 plateau, a residual that fails the test
    values[12, 22] = 8.0  # the real source further along the island
    tested = []

    def confirm(node):
        tested.append(node)
        return 8.0 if node == (12, 22) else 0.0

    out, dropped = confirm_islands(values, 5.0, confirm, 5.0)
    assert dropped == 0 and (12, 22) in tested
    assert sum(4 <= r <= 6 and 4 <= c <= 6 for r, c in tested) == 1


def test_confirm_islands_tests_every_island():
    from hotspots.maps import confirm_islands

    values = np.zeros((40, 130))
    for i in range(60):  # 60 separate islands
        values[(i // 20) * 12 + 2, (i % 20) * 6 + 2] = 10.0
    out, dropped = confirm_islands(values, 5.0, lambda node: 10.0, 5.0)
    assert dropped == 0 and out is values
