import json
import math

import numpy as np
import pytest
from pyproj import Transformer

from hotspots.dataset import SurveyGrid
from hotspots.geo import signed_area
from hotspots.isolines import (
    LevelResult,
    compute_isolines,
    filled_polygons,
    isolines_geojson,
    nodes_at_or_above,
    plot_isolines,
)
from hotspots.smoothing import smooth

E0, N0 = 458128.0275, 5549483.632


def bump_grid(size=61, step=1.0, peak=50.0, width=5.0, centre=(30, 30)):
    east = E0 + np.arange(size) * step
    north = N0 + np.arange(size) * step
    rows, cols = np.indices((size, size))
    r2 = ((rows - centre[0]) ** 2 + (cols - centre[1]) ** 2) * step**2
    return east, north, 0.1 + peak * np.exp(-r2 / (2 * width**2))


def test_area_matches_analytic_circle():
    east, north, dose = bump_grid()
    level = 10.0
    radius = 5.0 * math.sqrt(2 * math.log(50.0 / (level - 0.1)))
    (result,) = compute_isolines(east, north, dose, (level,))
    assert len(result.polygons) == 1
    assert result.area_m2 == pytest.approx(math.pi * radius**2, rel=0.02)


def test_unreached_level_has_no_polygons():
    east, north, dose = bump_grid(peak=40.0)
    low, high = compute_isolines(east, north, dose, (1.0, 100.0))
    assert low.reached and not high.reached
    assert high.nodes_at_or_above == 0


def test_region_touching_the_edge_is_closed():
    east, north, dose = bump_grid(centre=(0, 30))
    polygons = filled_polygons(east, north, dose, 10.0)
    ring = polygons[0][0]
    assert ring[:, 1].min() == pytest.approx(north[0])
    assert abs(signed_area(ring)) > 0


def test_ring_shaped_field_produces_a_hole():
    east, north, _ = bump_grid()
    rows, cols = np.indices((61, 61))
    r = np.hypot(rows - 30, cols - 30)
    dose = 20.0 * np.exp(-((r - 12.0) ** 2) / 8.0)
    polygons = filled_polygons(east, north, dose, 5.0)
    assert len(polygons) == 1 and len(polygons[0]) == 2


def test_separate_hotspots_give_separate_polygons():
    east, north, a = bump_grid(centre=(15, 15))
    _, _, b = bump_grid(centre=(45, 45))
    polygons = filled_polygons(east, north, a + b, 10.0)
    assert len(polygons) == 2


def test_smoothing_lowers_the_peak_and_zero_is_identity():
    _, _, dose = bump_grid(width=1.5)
    assert smooth(dose, 0, (1.0, 1.0)) is dose
    assert smooth(dose, 2.0, (1.0, 1.0)).max() < dose.max()


def test_geojson_is_wgs84_with_right_hand_rule():
    east, north, dose = bump_grid()
    rows, cols = np.indices(dose.shape)
    dose = dose - 48.0 * np.exp(-((rows - 30) ** 2 + (cols - 30) ** 2) / 2.0)  # dip in the middle: a hole
    results = compute_isolines(east, north, dose, (5.0,))
    doc = json.loads(json.dumps(isolines_geojson(results, "EPSG:3045", {"source": "csv"})))
    (feature,) = doc["features"]
    assert feature["properties"]["level_uSv_h"] == 5.0
    polygon = feature["geometry"]["coordinates"][0]
    assert len(polygon) == 2
    outer, hole = (np.array(r) for r in polygon)
    assert outer[0].tolist() == outer[-1].tolist()
    assert signed_area(outer) > 0 > signed_area(hole)
    lon, lat = outer[:, 0].mean(), outer[:, 1].mean()
    assert 14.0 < lon < 15.0 and 49.5 < lat < 50.5  # (lon, lat) order, not (lat, lon)
    back = Transformer.from_crs("EPSG:4326", "EPSG:3045", always_xy=True)
    centre = back.transform(lon, lat)
    assert centre[0] == pytest.approx(east[30], abs=0.5)
    assert centre[1] == pytest.approx(north[30], abs=0.5)


def test_plateau_equal_to_the_level_is_included():
    axis = np.arange(4.0)
    (result,) = compute_isolines(axis, axis, np.ones((4, 4)), (1.0,))
    assert result.reached
    assert result.area_m2 == pytest.approx(9.0)


def test_maximum_equal_to_the_level_is_reached():
    east, north, dose = bump_grid(peak=9.9)  # peak value 0.1 + 9.9 = 10.0 exactly
    (result,) = compute_isolines(east, north, dose, (float(dose.max()),))
    assert result.reached and result.nodes_at_or_above == 1


def test_signed_area_is_exact_at_utm_magnitudes():
    square = np.array([[E0, N0], [E0 + 0.01, N0], [E0 + 0.01, N0 + 0.01], [E0, N0 + 0.01]])
    assert signed_area(square) == pytest.approx(1e-4, rel=1e-6)
    assert signed_area(square[::-1]) == pytest.approx(-1e-4, rel=1e-6)


@pytest.mark.parametrize("peak", [1.01, 1.0001, 1.000001])
def test_tiny_isolated_peaks_at_utm_coordinates(peak):
    east, north = E0 + np.arange(4.0), N0 + np.arange(4.0)
    dose = np.zeros((4, 4))
    dose[1, 1] = peak
    (result,) = compute_isolines(east, north, dose, (1.0,))
    assert result.reached
    if peak == 1.01:  # about 2e-4 m2, well above the degenerate-ring threshold
        assert len(result.polygons) == 1
        assert result.area_m2 == pytest.approx(1.96e-4, rel=0.05)
    doc = isolines_geojson([result], "EPSG:3045", {})
    for feature in doc["features"]:
        for polygon in feature["geometry"]["coordinates"]:
            for ring in polygon:
                assert len({tuple(p) for p in ring}) >= 3
                assert ring[0] == ring[-1]


def test_missing_nodes_are_not_contoured():
    east, north, dose = bump_grid(peak=50.0, width=8.0)
    dose[25:36, 25:36] = np.nan  # a gap over the peak
    (with_gap,) = compute_isolines(east, north, dose, (10.0,))
    assert with_gap.reached
    for polygon in with_gap.polygons:
        for ring in polygon:
            # No vertex lies inside the gap: polygons end at the last measured row/column around it.
            inside = (
                (ring[:, 0] > east[25]) & (ring[:, 0] < east[35]) & (ring[:, 1] > north[25]) & (ring[:, 1] < north[35])
            )
            assert not inside.any()
    (full,) = compute_isolines(*bump_grid(peak=50.0, width=8.0), (10.0,))
    assert with_gap.area_m2 < full.area_m2 - 90  # the 10 x 10 m gap is not counted
    assert with_gap.nodes_at_or_above == full.nodes_at_or_above - 121


def test_all_missing_field_reaches_nothing():
    axis = np.arange(4.0)
    (result,) = compute_isolines(axis, axis, np.full((4, 4), np.nan), (1.0,))
    assert not result.reached and result.polygons == []


def test_nodes_at_or_above_matches_filled_polygons_on_edge_cases():
    axis = np.arange(4.0)

    # +inf is non-finite and masked out by filled_polygons, so it must not count.
    inf_grid = np.zeros((4, 4), dtype=float)
    inf_grid[1, 1] = np.inf
    (inf_result,) = compute_isolines(axis, axis, inf_grid, (1.0,))
    assert inf_result.nodes_at_or_above == 0
    assert not inf_result.reached
    assert inf_result.polygons == []

    # float32 values must widen to float64 before comparing against a float64 level.
    f32_grid = np.ones((4, 4), dtype=np.float32)
    just_above = 1.0 + 1e-12
    assert np.float32(just_above) == np.float32(1.0)
    (f32_result,) = compute_isolines(axis, axis, f32_grid, (just_above,))
    assert f32_result.nodes_at_or_above == 0
    assert not f32_result.reached
    assert f32_result.polygons == []

    # NaN (and non-finite) nodes must never count even when level is -inf.
    mixed = np.array([np.nan, -1.0, 0.0, np.inf, -np.inf])
    assert nodes_at_or_above(mixed, -np.inf) == 2
    assert nodes_at_or_above(np.full((4, 4), np.nan), -np.inf) == 0


def test_isolines_geojson_polygon_count_matches_emitted_coordinates():
    normal = np.array(
        [
            [E0, N0],
            [E0 + 10.0, N0],
            [E0 + 10.0, N0 + 10.0],
            [E0, N0 + 10.0],
            [E0, N0],
        ]
    )
    sliver = np.array(
        [
            [E0 + 20.0, N0 + 20.0],
            [E0 + 20.0001, N0 + 20.0],
            [E0 + 20.0001, N0 + 20.0001],
            [E0 + 20.0, N0 + 20.0001],
            [E0 + 20.0, N0 + 20.0],
        ]
    )
    result = LevelResult(1.0, [[normal], [sliver]], 10)
    (feature,) = isolines_geojson([result], "EPSG:3045", {})["features"]
    assert len(feature["geometry"]["coordinates"]) == 1
    assert feature["properties"]["polygons"] == 1


def test_plot_isolines_writes_valid_deterministic_png(tmp_path):
    from PIL import Image

    east, north, dose = bump_grid(size=21, step=2.0, peak=25.0, width=6.0, centre=(10, 10))
    dose = dose.copy()
    dose[0:3, 0:3] = np.nan
    valid = np.isfinite(dose)
    grid = SurveyGrid(
        easting=east,
        northing=north,
        height_m=np.where(valid, 1.0, np.nan),
        dose_usv_h=dose,
        counts=np.zeros((*dose.shape, 4), dtype=float),
        valid=valid,
    )
    results = compute_isolines(east, north, dose, (1.0, 5.0, 10.0, 100.0))

    p1 = tmp_path / "a.png"
    p2 = tmp_path / "b.png"
    plot_isolines(p1, grid, dose, results, "EPSG:3045", smoothing_sigma_m=0.0)
    plot_isolines(p2, grid, dose, results, "EPSG:3045", smoothing_sigma_m=0.0)

    data1 = p1.read_bytes()
    assert data1.startswith(b"\x89PNG\r\n\x1a\n")
    assert data1 == p2.read_bytes()
    with Image.open(p1) as img:
        assert img.format == "PNG"
        assert img.width > 100 and img.height > 100


def test_plot_isolines_handles_all_unreached_levels(tmp_path):
    east, north, dose = bump_grid(size=11, step=2.0, peak=0.5, width=4.0, centre=(5, 5))
    grid = SurveyGrid(
        easting=east,
        northing=north,
        height_m=np.ones_like(dose),
        dose_usv_h=dose,
        counts=np.zeros((*dose.shape, 4), dtype=float),
    )
    results = compute_isolines(east, north, dose, (10.0, 100.0))
    out = tmp_path / "empty_levels.png"
    plot_isolines(out, grid, dose, results, "EPSG:3045", smoothing_sigma_m=1.5)
    assert out.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
