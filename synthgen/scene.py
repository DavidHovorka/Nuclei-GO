"""Scene description: grid placement, sources and noise seed.

A scene is a JSON object; see docs/synthetic-dataset.md for the format. The grid
is axis-aligned in EPSG:3045. It is placed either by its south-west grid point
(`origin`) or by its centre in WGS 84 (`location`).
"""

from __future__ import annotations

import json
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from pyproj import CRS, Transformer

from synthgen.model import PlacedSource

ROW_ORDERS = ("x_major", "y_major", "shuffled")
MAX_POINTS_WITHOUT_CONFIRMATION = 5_000_000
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


def _number(obj: dict, key: str, where: str, positive: bool = False) -> float:
    if key not in obj:
        raise ValueError(f"{where}: missing '{key}'.")
    value = obj[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
        raise ValueError(f"{where}: '{key}' must be a finite number.")
    if positive and value <= 0:
        raise ValueError(f"{where}: '{key}' must be positive.")
    return float(value)


def _check_keys(obj: dict, allowed: set[str], where: str) -> None:
    unknown = sorted(set(obj) - allowed)
    if unknown:
        raise ValueError(f"{where}: unknown keys {', '.join(unknown)}.")


def _warn_if_outside_area(lon: float, lat: float) -> None:
    area = CRS.from_epsg(3045).area_of_use
    if not (area.west <= lon <= area.east and area.south <= lat <= area.north):
        warnings.warn(
            "Location lies outside the area of use of EPSG:3045 (12 to 18 degrees east); "
            "projection distortion grows with distance from that zone.",
            LocationWarning,
            stacklevel=3,
        )


def _grid_from(raw: dict) -> GridSpec:
    step = _number(raw, "step_m", "scene", positive=True) if "step_m" in raw else 1.0
    size = raw.get("size_m")
    if isinstance(size, list) and len(size) == 2:
        width = _number({"w": size[0]}, "w", "scene.size_m", positive=True)
        height = _number({"h": size[1]}, "h", "scene.size_m", positive=True)
    else:
        width = height = _number(raw, "size_m", "scene", positive=True)
    counts = []
    for extent in (width, height):
        intervals = round(extent / step)
        if intervals < 1 or abs(intervals * step - extent) > 1e-6:
            raise ValueError("scene: size_m must be a positive whole multiple of step_m.")
        counts.append(intervals + 1)
    nx, ny = counts
    if ("origin" in raw) == ("location" in raw):
        raise ValueError("scene: give exactly one of 'origin' or 'location'.")
    if "origin" in raw:
        origin = raw["origin"]
        _check_keys(origin, {"e", "n"}, "scene.origin")
        x0, y0 = _number(origin, "e", "scene.origin"), _number(origin, "n", "scene.origin")
    else:
        loc = raw["location"]
        _check_keys(loc, {"lat", "lon"}, "scene.location")
        lat, lon = _number(loc, "lat", "scene.location"), _number(loc, "lon", "scene.location")
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("scene.location: lat/lon out of range.")
        _warn_if_outside_area(lon, lat)
        ce, cn = _TO_PROJECTED.transform(lon, lat)
        # Round to millimetres so the coordinates survive the 10-digit CSV format exactly.
        x0, y0 = round(ce - (nx - 1) * step / 2, 3), round(cn - (ny - 1) * step / 2, 3)
    grid = GridSpec(x0=x0, y0=y0, step_m=step, nx=nx, ny=ny)
    if grid.n_points > MAX_POINTS_WITHOUT_CONFIRMATION and not raw.get("allow_large", False):
        raise ValueError(
            f"scene: grid has {grid.n_points} points; set 'allow_large': true to generate more than "
            f"{MAX_POINTS_WITHOUT_CONFIRMATION}."
        )
    return grid


def _source_from(raw: dict, grid: GridSpec, index: int) -> PlacedSource:
    where = f"scene.sources[{index}]"
    _check_keys(raw, {"nuclide", "x_m", "y_m", "e", "n", "lat", "lon", "strength"}, where)
    nuclide = raw.get("nuclide")
    if not isinstance(nuclide, str) or not nuclide:
        raise ValueError(f"{where}: 'nuclide' must be a non-empty string.")
    strength = _number(raw, "strength", where) if "strength" in raw else 1.0
    if strength < 0:
        raise ValueError(f"{where}: 'strength' must not be negative.")
    forms = [keys for keys in (("x_m", "y_m"), ("e", "n"), ("lat", "lon")) if any(k in raw for k in keys)]
    if len(forms) != 1:
        raise ValueError(f"{where}: give the position as exactly one of x_m/y_m, e/n or lat/lon.")
    a, b = (_number(raw, k, where) for k in forms[0])
    if forms[0] == ("x_m", "y_m"):
        e, n = grid.x0 + a, grid.y0 + b
    elif forms[0] == ("e", "n"):
        e, n = a, b
    else:
        e, n = _TO_PROJECTED.transform(b, a)
    return PlacedSource(nuclide=nuclide, e=float(e), n=float(n), strength=strength)


def _random_sources(raw: dict, grid: GridSpec, rng: np.random.Generator) -> list[PlacedSource]:
    where = "scene.random_sources"
    _check_keys(raw, {"count", "nuclides", "strength", "margin_m"}, where)
    count = raw.get("count")
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError(f"{where}: 'count' must be a non-negative integer.")
    nuclides = raw.get("nuclides")
    if not isinstance(nuclides, list) or not nuclides or not all(isinstance(x, str) and x for x in nuclides):
        raise ValueError(f"{where}: 'nuclides' must be a non-empty list of names.")
    bounds = raw.get("strength", [1.0, 1.0])
    if (
        not isinstance(bounds, list)
        or len(bounds) != 2
        or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in bounds)
        or not 0 <= bounds[0] <= bounds[1]
    ):
        raise ValueError(f"{where}: 'strength' must be [min, max] with 0 <= min <= max.")
    low, high = float(bounds[0]), float(bounds[1])
    margin = _number(raw, "margin_m", where) if "margin_m" in raw else 0.0
    if margin < 0 or 2 * margin >= min(grid.width_m, grid.height_m):
        raise ValueError(f"{where}: 'margin_m' must leave room inside the grid.")
    out = []
    for _ in range(count):
        out.append(
            PlacedSource(
                nuclide=str(rng.choice(nuclides)),
                e=grid.x0 + rng.uniform(margin, grid.width_m - margin),
                n=grid.y0 + rng.uniform(margin, grid.height_m - margin),
                strength=float(rng.uniform(low, high)),
            )
        )
    return out


def parse_scene(raw: dict, name: str = "") -> Scene:
    """Validate a scene object and resolve all positions to EPSG:3045."""
    if not isinstance(raw, dict):
        raise ValueError("scene: expected a JSON object.")
    _check_keys(
        raw,
        {
            "seed",
            "origin",
            "location",
            "size_m",
            "step_m",
            "row_order",
            "background_scale",
            "sources",
            "random_sources",
            "allow_large",
            "description",
        },
        "scene",
    )
    seed = raw.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("scene: 'seed' must be a non-negative integer.")
    grid = _grid_from(raw)
    row_order = raw.get("row_order", "x_major")
    if row_order not in ROW_ORDERS:
        raise ValueError(f"scene: 'row_order' must be one of {', '.join(ROW_ORDERS)}.")
    background_scale = _number(raw, "background_scale", "scene") if "background_scale" in raw else 1.0
    if background_scale < 0:
        raise ValueError("scene: 'background_scale' must not be negative.")
    sources_raw = raw.get("sources", [])
    if not isinstance(sources_raw, list):
        raise ValueError("scene: 'sources' must be a list.")
    sources = [_source_from(s, grid, i) for i, s in enumerate(sources_raw)]
    if "random_sources" in raw:
        rng = np.random.default_rng(np.random.SeedSequence(seed).spawn(1)[0])
        sources += _random_sources(raw["random_sources"], grid, rng)
    return Scene(
        seed=seed, grid=grid, sources=tuple(sources), row_order=row_order, background_scale=background_scale, name=name
    )


def load_scene(path: str | Path) -> Scene:
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Scene file is not valid JSON (line {exc.lineno}).") from None
    return parse_scene(raw, name=path.stem)
