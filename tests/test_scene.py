import json
import warnings

import numpy as np
import pytest
from conftest import REFERENCE_ORIGIN

from synthgen.errors import SynthgenError
from synthgen.scene import LocationWarning, load_scene, parse_scene, to_wgs84


def _base(**overrides):
    raw = {"seed": 1, "origin": dict(REFERENCE_ORIGIN), "size_m": 100}
    raw.update(overrides)
    return raw


def test_square_grid_from_origin():
    scene = parse_scene(_base(step_m=2))
    g = scene.grid
    assert (g.x0, g.y0, g.nx, g.ny, g.step_m) == (458128.0275, 5549483.632, 51, 51, 2.0)
    assert scene.row_order == "x_major" and scene.background_scale == 1.0 and scene.sources == ()


def test_location_centres_the_grid_on_the_reference_site():
    # Reference grid centre in WGS 84; the derived origin must land on the reference origin.
    lon, lat = to_wgs84(REFERENCE_ORIGIN["e"] + 50, REFERENCE_ORIGIN["n"] + 50)
    raw = _base(location={"lat": lat, "lon": lon})
    del raw["origin"]
    g = parse_scene(raw).grid
    assert g.x0 == pytest.approx(REFERENCE_ORIGIN["e"], abs=1e-3)
    assert g.y0 == pytest.approx(REFERENCE_ORIGIN["n"], abs=1e-3)
    assert round(g.x0, 3) == g.x0 and round(g.y0, 3) == g.y0


def test_location_outside_epsg3045_warns():
    raw = _base(location={"lat": 49.8, "lon": 18.5})
    del raw["origin"]
    with pytest.warns(LocationWarning):
        parse_scene(raw)
    raw["location"]["lon"] = 16.6
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        parse_scene(raw)


def test_source_position_forms_agree():
    e, n = REFERENCE_ORIGIN["e"] + 30.5, REFERENCE_ORIGIN["n"] + 70.25
    lon, lat = to_wgs84(e, n)
    sources = [
        {"nuclide": "Cs-137", "x_m": 30.5, "y_m": 70.25},
        {"nuclide": "Cs-137", "e": e, "n": n},
        {"nuclide": "Cs-137", "lat": lat, "lon": lon, "strength": 0.5},
    ]
    placed = parse_scene(_base(sources=sources)).sources
    for s in placed:
        assert s.e == pytest.approx(e, abs=1e-6) and s.n == pytest.approx(n, abs=1e-6)
    assert [s.strength for s in placed] == [1.0, 1.0, 0.5]


def test_random_sources_are_deterministic_and_inside_margin():
    raw = _base(random_sources={"count": 20, "nuclides": ["Cs-137", "Co-60"], "strength": [0.2, 0.4], "margin_m": 10})
    a, b = parse_scene(raw).sources, parse_scene(raw).sources
    assert a == b and len(a) == 20
    assert {s.nuclide for s in a} == {"Cs-137", "Co-60"}
    for s in a:
        assert 10 <= s.e - REFERENCE_ORIGIN["e"] <= 90 and 10 <= s.n - REFERENCE_ORIGIN["n"] <= 90
        assert 0.2 <= s.strength <= 0.4
    raw["seed"] = 2
    assert parse_scene(raw).sources != a


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"size_m": 0}, "must be positive"),
        ({"size_m": 10, "step_m": 3}, "whole multiple"),
        ({"size_m": [10]}, "size_m"),
        ({"seed": -1}, "seed"),
        ({"seed": True}, "seed"),
        ({"row_order": "random"}, "row_order"),
        ({"background_scale": -1}, "background_scale"),
        ({"location": {"lat": 50, "lon": 14}}, "exactly one of 'origin' or 'location'"),
        ({"colour": "red"}, "1 unknown key"),
        ({"origin": None}, "scene.origin: must be a JSON object"),
        ({"sources": [None]}, r"sources\[0\]: must be a JSON object"),
        ({"random_sources": None}, "random_sources: must be a JSON object"),
        ({"size_m": 3000, "allow_large": "false"}, "allow_large"),
        ({"size_m": 0.001, "step_m": 0.0001}, "at least 0.01"),
        ({"size_m": 1e-12, "step_m": 1e-12}, "at least 0.01"),
        ({"step_m": 1e-320}, "at least 0.01"),
        ({"origin": {"e": 10**400, "n": 1}}, "finite number"),
        ({"origin": {"e": 1e9, "n": 5549483.632}, "size_m": 1, "step_m": 0.01}, "too fine"),
        ({"origin": {"e": 10000000004.99, "n": 0}, "size_m": 9.95, "step_m": 9.95}, "too fine"),
        ({"random_sources": {"count": 1, "nuclides": ["Cs-137"], "strength": [0, float("inf")]}}, "strength"),
        ({"sources": [{"nuclide": "Cs-137", "lat": 100, "lon": 14}]}, "out of range"),
        ({"sources": [{"nuclide": "../../x", "x_m": 1, "y_m": 1}]}, "nuclide"),
        ({"random_sources": {"count": 1, "nuclides": ["a/b"]}}, "nuclides"),
        ({"sources": [{"nuclide": "Cs-137"}]}, "exactly one of x_m/y_m"),
        ({"sources": [{"nuclide": "Cs-137", "x_m": 1, "y_m": 1, "e": 1, "n": 1}]}, "exactly one of x_m/y_m"),
        ({"sources": [{"nuclide": "Cs-137", "x_m": 1, "y_m": 1, "strength": -2}]}, "strength"),
        ({"sources": [{"x_m": 1, "y_m": 1}]}, "nuclide"),
        ({"random_sources": {"count": 1, "nuclides": ["Cs-137"], "margin_m": 60}}, "margin_m"),
        ({"random_sources": {"count": 1, "nuclides": ["Cs-137"], "strength": [2, 1]}}, "strength"),
        ({"size_m": 3000}, "allow_large"),
        (
            {
                "origin": {"e": 1e300, "n": 0},
                "size_m": 1e299,
                "step_m": 1e299,
                "sources": [{"nuclide": "Cs-137", "x_m": 1.7976931348623157e308, "y_m": 0}],
            },
            "position must be finite",
        ),
        (
            {
                "origin": {"e": 0, "n": 1e300},
                "size_m": 1e299,
                "step_m": 1e299,
                "sources": [{"nuclide": "Cs-137", "x_m": 0, "y_m": 1.7976931348623157e308}],
            },
            "position must be finite",
        ),
    ],
)
def test_invalid_scenes_are_rejected(overrides, message):
    with pytest.raises(ValueError, match=message):
        parse_scene(_base(**overrides))


def test_large_grid_can_be_allowed_explicitly():
    assert parse_scene(_base(size_m=3000, allow_large=True)).grid.n_points == 3001**2


def test_load_scene_reports_invalid_json_without_content(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text('{"seed": 1,\n "secret": oops}')
    with pytest.raises(ValueError, match=r"not valid JSON \(line 2\)") as info:
        load_scene(path)
    assert "oops" not in str(info.value)


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_load_scene_rejects_nonstandard_json_constants(tmp_path, constant):
    path = tmp_path / "constant.json"
    path.write_text(
        f'{{"seed": 1, "origin": {{"e": 0, "n": 0}}, "size_m": 10, "description": {constant}}}',
        encoding="utf-8",
    )
    with pytest.raises(SynthgenError, match=r"Scene file is not valid JSON\."):
        load_scene(path)


def test_load_scene_rejects_huge_digit_json_int(tmp_path):
    path = tmp_path / "huge_int.json"
    huge = "9" * 5000
    path.write_text(
        f'{{"seed": {huge}, "origin": {{"e": 0, "n": 0}}, "size_m": 10}}',
        encoding="utf-8",
    )
    with pytest.raises(SynthgenError, match=r"Scene file is not valid JSON\."):
        load_scene(path)


def test_bundled_scenarios_are_valid():
    from conftest import REPO_ROOT

    paths = sorted((REPO_ROOT / "synthetic" / "scenarios").glob("*.json"))
    assert len(paths) >= 10
    for path in paths:
        scene = load_scene(path)
        assert scene.name == path.stem
        assert json.loads(path.read_text())["description"]
        assert np.isfinite(scene.grid.x0)


@pytest.mark.parametrize(
    "overrides",
    [
        {"secret_key_name": 1},
        {"sources": [{"nuclide": "Secret-999x", "x_m": 1, "y_m": 1}]},
        {"origin": {"e": "secret-text", "n": 1}},
        {"row_order": "secret-order"},
    ],
)
def test_error_messages_do_not_echo_input_values(overrides):
    with pytest.raises(SynthgenError) as info:
        parse_scene(_base(**overrides))
    assert "secret" not in str(info.value).lower()


@pytest.mark.parametrize("step", [0.5, 1, 2, 5])
def test_ordinary_grids_pass_the_serialization_check(step):
    # Regression: floating-point noise at the 0.5 mm threshold rejected ordinary grids.
    scene = parse_scene({"seed": 1, "origin": {"e": 458128.0275, "n": 5549483.6325}, "size_m": 100, "step_m": step})
    assert scene.grid.ny == 100 / step + 1
