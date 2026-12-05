"""Scene description: grid placement, sources and noise seed.

A scene is a JSON object; see docs/synthetic-dataset.md for the format. The grid
is axis-aligned in EPSG:3045. It is placed either by its south-west grid point
(`origin`) or by its centre in WGS 84 (`location`).
"""

from __future__ import annotations

import json
import math
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from pyproj import CRS, Transformer

from synthgen.dataset import GRID_TOLERANCE_M, infer_axis
from synthgen.errors import SynthgenError, is_nuclide_name
from synthgen.model import PlacedSource

ROW_ORDERS = ("x_major", "y_major", "shuffled")
MAX_POINTS_WITHOUT_CONFIRMATION = 5_000_000
MIN_STEP_M = 0.01
CSV_FLOAT_FORMAT = "%.10g"
_SCENE_KEYS = {
    "seed", "origin", "location", "size_m", "step_m", "row_order", "background_scale",
    "sources", "random_sources", "allow_large", "description",
}  # fmt: skip
_TO_PROJECTED = Transformer.from_crs(4326, 3045, always_xy=True)
_TO_WGS84 = Transformer.from_crs(3045, 4326, always_xy=True)


class LocationWarning(UserWarning):
    """The requested location lies outside the area of use of EPSG:3045."""


@dataclass(frozen=True)
class GridSpec:
    x0: float
    y0: float
    step_m: float
    nx: int
    ny: int

    @property
    def n_points(self) -> int:
        return self.nx * self.ny

    @property
    def width_m(self) -> float:
        return (self.nx - 1) * self.step_m

    @property
    def height_m(self) -> float:
        return (self.ny - 1) * self.step_m


@dataclass(frozen=True)
class Scene:
    seed: int
    grid: GridSpec
    sources: tuple[PlacedSource, ...]
    row_order: str = "x_major"
    background_scale: float = 1.0
    name: str = ""


def to_wgs84(e: float, n: float) -> tuple[float, float]:
    lon, lat = _TO_WGS84.transform(e, n)
    return float(lon), float(lat)


def _is_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:  # Integers beyond the float range.
        return False


def _number(obj: dict, key: str, where: str, positive: bool = False) -> float:
    if key not in obj:
        raise SynthgenError(f"{where}: missing '{key}'.")
    if not _is_number(obj[key]):
        raise SynthgenError(f"{where}: '{key}' must be a finite number.")
    if positive and obj[key] <= 0:
        raise SynthgenError(f"{where}: '{key}' must be positive.")
    return float(obj[key])


def _object(value: object, allowed: set[str], where: str) -> dict:
    if not isinstance(value, dict):
        raise SynthgenError(f"{where}: must be a JSON object.")
    unknown = set(value) - allowed
    if unknown:
        raise SynthgenError(f"{where}: {len(unknown)} unknown key(s); allowed keys are {', '.join(sorted(allowed))}.")
    return value


def _project(lon: float, lat: float, where: str) -> tuple[float, float]:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise SynthgenError(f"{where}: lat/lon out of range.")
    e, n = _TO_PROJECTED.transform(lon, lat)
    if not (math.isfinite(e) and math.isfinite(n)):
        raise SynthgenError(f"{where}: position cannot be projected to EPSG:3045.")
    return float(e), float(n)


def _warn_if_outside_area(lon: float, lat: float) -> None:
    area = CRS.from_epsg(3045).area_of_use
    if not (area.west <= lon <= area.east and area.south <= lat <= area.north):
        warnings.warn(
            "Location lies outside the area of use of EPSG:3045 (12 to 18 degrees east); "
            "projection distortion grows with distance from that zone.",
            LocationWarning,
            stacklevel=4,
        )


def _check_serializable(start: float, step: float, count: int, axis: str) -> None:
    """Reject grids that would not survive the round trip through the 10-digit CSV format.

    The written coordinates are reconstructed exactly as synthgen.dataset reads
    them, so every accepted grid can be loaded again with the same shape, each
    coordinate stays within the reader's tolerance of its true position, and each
    point maps back to its own pixel of the GeoTIFF written with the same origin.
    """
    values = start + np.arange(count) * step
    printed = np.array([float(CSV_FLOAT_FORMAT % v) for v in values])
    try:
        _, read_step, read_count = infer_axis(printed, axis)
    except SynthgenError:
        read_count, read_step = -1, 0.0
    displaced = np.abs(printed - values).max() > max(GRID_TOLERANCE_M, 0.01 * step)
    pixels = np.rint((printed - start) / step)
    if (
        read_count != count
        or (count > 1 and abs(read_step - step) > 0.01 * step)
        or displaced
        or not np.array_equal(pixels, np.arange(count))
    ):
        raise SynthgenError(f"scene: step_m is too fine for the 10-digit CSV coordinates along {axis}.")


def _grid_from(raw: dict) -> GridSpec:
    step = _number(raw, "step_m", "scene", positive=True) if "step_m" in raw else 1.0
    if step < MIN_STEP_M:
        raise SynthgenError(f"scene: 'step_m' must be at least {MIN_STEP_M} m.")
    size = raw.get("size_m")
    if isinstance(size, list):
        if len(size) != 2 or not all(_is_number(v) and v > 0 for v in size):
            raise SynthgenError("scene: 'size_m' must be a positive number or [width, height].")
        width, height = float(size[0]), float(size[1])
    else:
        width = height = _number(raw, "size_m", "scene", positive=True)
    counts = []
    for extent in (width, height):
        if extent / step > 1e8:
            raise SynthgenError("scene: size_m / step_m gives too many points.")
        intervals = round(extent / step)
        if intervals < 1 or abs(intervals * step - extent) > 1e-6:
            raise SynthgenError("scene: size_m must be a positive whole multiple of step_m.")
        counts.append(intervals + 1)
    nx, ny = counts
    allow_large = raw.get("allow_large", False)
    if not isinstance(allow_large, bool):
        raise SynthgenError("scene: 'allow_large' must be true or false.")
    if nx * ny > MAX_POINTS_WITHOUT_CONFIRMATION and not allow_large:
        raise SynthgenError(
            f"scene: grid has {nx * ny} points; set 'allow_large': true to generate more than "
            f"{MAX_POINTS_WITHOUT_CONFIRMATION}."
        )
    if ("origin" in raw) == ("location" in raw):
        raise SynthgenError("scene: give exactly one of 'origin' or 'location'.")
    if "origin" in raw:
        origin = _object(raw["origin"], {"e", "n"}, "scene.origin")
        x0, y0 = _number(origin, "e", "scene.origin"), _number(origin, "n", "scene.origin")
    else:
        loc = _object(raw["location"], {"lat", "lon"}, "scene.location")
        lat, lon = _number(loc, "lat", "scene.location"), _number(loc, "lon", "scene.location")
        ce, cn = _project(lon, lat, "scene.location")
        _warn_if_outside_area(lon, lat)
        # Round to millimetres so the coordinates survive the 10-digit CSV format exactly.
        x0, y0 = round(ce - (nx - 1) * step / 2, 3), round(cn - (ny - 1) * step / 2, 3)
    _check_serializable(x0, step, nx, "X")
    _check_serializable(y0, step, ny, "Y")
    return GridSpec(x0=x0, y0=y0, step_m=step, nx=nx, ny=ny)


def _source_from(value: object, grid: GridSpec, index: int) -> PlacedSource:
    where = f"scene.sources[{index}]"
    raw = _object(value, {"nuclide", "x_m", "y_m", "e", "n", "lat", "lon", "strength"}, where)
    nuclide = raw.get("nuclide")
    if not is_nuclide_name(nuclide):
        raise SynthgenError(f"{where}: 'nuclide' must be a name such as Cs-137.")
    strength = _number(raw, "strength", where) if "strength" in raw else 1.0
    if strength < 0:
        raise SynthgenError(f"{where}: 'strength' must not be negative.")
    forms = [keys for keys in (("x_m", "y_m"), ("e", "n"), ("lat", "lon")) if any(k in raw for k in keys)]
    if len(forms) != 1:
        raise SynthgenError(f"{where}: give the position as exactly one of x_m/y_m, e/n or lat/lon.")
    a, b = (_number(raw, k, where) for k in forms[0])
    if forms[0] == ("x_m", "y_m"):
        e, n = grid.x0 + a, grid.y0 + b
    elif forms[0] == ("e", "n"):
        e, n = a, b
    else:
        e, n = _project(b, a, where)
    if not (math.isfinite(e) and math.isfinite(n)):
        raise SynthgenError(f"{where}: position must be finite.")
    return PlacedSource(nuclide=nuclide, e=float(e), n=float(n), strength=strength)


def _random_sources(value: object, grid: GridSpec, rng: np.random.Generator) -> list[PlacedSource]:
    where = "scene.random_sources"
    raw = _object(value, {"count", "nuclides", "strength", "margin_m"}, where)
    count = raw.get("count")
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise SynthgenError(f"{where}: 'count' must be a non-negative integer.")
    nuclides = raw.get("nuclides")
    if not isinstance(nuclides, list) or not nuclides or not all(is_nuclide_name(x) for x in nuclides):
        raise SynthgenError(f"{where}: 'nuclides' must be a non-empty list of names such as Cs-137.")
    bounds = raw.get("strength", [1.0, 1.0])
    if (
        not isinstance(bounds, list)
        or len(bounds) != 2
        or not all(_is_number(v) for v in bounds)
        or not 0 <= bounds[0] <= bounds[1]
    ):
        raise SynthgenError(f"{where}: 'strength' must be [min, max] with 0 <= min <= max.")
    low, high = float(bounds[0]), float(bounds[1])
    margin = _number(raw, "margin_m", where) if "margin_m" in raw else 0.0
    if margin < 0 or 2 * margin >= min(grid.width_m, grid.height_m):
        raise SynthgenError(f"{where}: 'margin_m' must leave room inside the grid.")
    return [
        PlacedSource(
            nuclide=str(rng.choice(nuclides)),
            e=grid.x0 + rng.uniform(margin, grid.width_m - margin),
            n=grid.y0 + rng.uniform(margin, grid.height_m - margin),
            strength=float(rng.uniform(low, high)),
        )
        for _ in range(count)
    ]


def parse_scene(raw: object, name: str = "") -> Scene:
    """Validate a scene object and resolve all positions to EPSG:3045."""
    raw = _object(raw, _SCENE_KEYS, "scene")
    seed = raw.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise SynthgenError("scene: 'seed' must be a non-negative integer.")
    grid = _grid_from(raw)
    row_order = raw.get("row_order", "x_major")
    if row_order not in ROW_ORDERS:
        raise SynthgenError(f"scene: 'row_order' must be one of {', '.join(ROW_ORDERS)}.")
    background_scale = _number(raw, "background_scale", "scene") if "background_scale" in raw else 1.0
    if background_scale < 0:
        raise SynthgenError("scene: 'background_scale' must not be negative.")
    sources_raw = raw.get("sources", [])
    if not isinstance(sources_raw, list):
        raise SynthgenError("scene: 'sources' must be a list.")
    sources = [_source_from(s, grid, i) for i, s in enumerate(sources_raw)]
    if "random_sources" in raw:
        rng = np.random.default_rng(np.random.SeedSequence(seed).spawn(1)[0])
        sources += _random_sources(raw["random_sources"], grid, rng)
    return Scene(
        seed=seed, grid=grid, sources=tuple(sources), row_order=row_order, background_scale=background_scale, name=name
    )


def _reject_constant(_: str) -> None:
    raise SynthgenError("Scene file is not valid JSON.")


def load_scene(path: str | Path) -> Scene:
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_constant)
    except json.JSONDecodeError as exc:
        raise SynthgenError(f"Scene file is not valid JSON (line {exc.lineno}).") from None
    except UnicodeDecodeError:
        raise SynthgenError("Scene file is not valid UTF-8 text.") from None
    except SynthgenError:
        raise
    except ValueError:
        raise SynthgenError("Scene file is not valid JSON.") from None
    return parse_scene(raw, name=path.stem)
