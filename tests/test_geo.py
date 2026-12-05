import json

import numpy as np
import pytest
from pyproj import Transformer

from hotspots import geo
from hotspots.geo import close_ring, polygon_to_lonlat, signed_area, to_lonlat_transformer, write_json

IDENTITY = Transformer.from_crs("EPSG:4326", "EPSG:4326", always_xy=True)


@pytest.mark.parametrize("ring", [np.empty((0, 2)), np.array([[1.0, 2.0]]), np.array([[1.0, 2.0], [3.0, 4.0]])])
def test_degenerate_rings_have_no_area(ring):
    assert signed_area(ring) == 0.0


def test_close_ring_handles_empty_and_open_rings():
    assert close_ring(np.empty((0, 2))).shape == (0, 2)
    closed = close_ring(np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]]))
    assert closed.shape == (4, 2) and (closed[0] == closed[-1]).all()


def test_empty_polygons_and_rings_collapse_to_none():
    assert polygon_to_lonlat([], IDENTITY) is None
    assert polygon_to_lonlat([np.empty((0, 2))], IDENTITY) is None
    assert polygon_to_lonlat([np.array([[14.0, 50.0], [14.1, 50.0]])], IDENTITY) is None


def test_rings_outside_the_projection_domain_are_dropped():
    ring = np.array([[1e10, 5e6], [1e10 + 10, 5e6], [1e10 + 10, 5e6 + 10], [1e10, 5e6]])
    assert polygon_to_lonlat([ring], to_lonlat_transformer("EPSG:3045")) is None


def test_collinear_sliver_after_rounding_is_dropped():
    # The float shoelace of these rounded coordinates is about 3e-18, not 0.
    sliver = np.array(
        [[16.36961687, 12.69786714], [16.36869882, 12.6969002], [16.36686272, 12.69496632], [16.36961687, 12.69786714]]
    )
    assert polygon_to_lonlat([sliver], IDENTITY) is None


def test_ring_crossing_the_antimeridian_keeps_its_winding():
    ccw = np.array([[179.9, 0.0], [-179.9, 0.0], [-179.9, 1.0], [179.9, 1.0], [179.9, 0.0]])
    (outer,) = polygon_to_lonlat([ccw], IDENTITY)
    assert outer == ccw.tolist()
    (outer,) = polygon_to_lonlat([ccw[::-1]], IDENTITY)
    assert outer == ccw.tolist()


def test_outer_ring_is_counter_clockwise_and_holes_clockwise():
    square = np.array([[0.0, 0.0], [0.0, 2.0], [2.0, 2.0], [2.0, 0.0], [0.0, 0.0]])  # clockwise
    hole = np.array([[0.5, 0.5], [1.5, 0.5], [1.5, 1.5], [0.5, 1.5], [0.5, 0.5]])  # counter-clockwise
    outer, inner = polygon_to_lonlat([square, hole], IDENTITY)
    assert signed_area(np.array(outer)) > 0 and signed_area(np.array(inner)) < 0


def test_write_json_creates_parents_and_leaves_no_temporary_files(tmp_path):
    path = tmp_path / "sub" / "doc.json"
    write_json(path, {"a": 1})
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 1}
    assert [p.name for p in path.parent.iterdir()] == ["doc.json"]


def test_write_json_failure_keeps_the_previous_file(tmp_path, monkeypatch):
    path = tmp_path / "doc.json"
    write_json(path, {"version": 1})
    with pytest.raises(ValueError):
        write_json(path, {"bad": float("nan")})

    def broken_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(geo.os, "replace", broken_replace)
    with pytest.raises(OSError):
        write_json(path, {"version": 2})
    assert json.loads(path.read_text(encoding="utf-8")) == {"version": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["doc.json"]


def test_scale_error_is_small_for_local_systems_and_large_for_web_mercator():
    assert geo.scale_error("EPSG:3045", 458178.0, 5549534.0) < 1e-3  # UTM 33N in Prague
    assert geo.scale_error("EPSG:5514", -740000.0, -1040000.0) < 1e-3  # S-JTSK Krovak
    # Web Mercator at 50 degrees north: scale 1 / cos(50 deg).
    assert geo.scale_error("EPSG:3857", 1605000.0, 6460000.0) == pytest.approx(1 / np.cos(np.radians(50.08)) - 1, 1e-3)
    assert np.isnan(geo.scale_error("EPSG:5514", 0.0, 0.0))  # outside the domain of the projection
