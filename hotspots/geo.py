"""Coordinate transformation and GeoJSON helpers.

GeoJSON (RFC 7946) uses WGS 84 longitude/latitude. Transformers are always created with ``always_xy=True`` so
inputs are (easting, northing) and outputs are (longitude, latitude), regardless of the official axis order of
the source CRS (EPSG:3045 lists northing first).
"""

from __future__ import annotations

import json
import math
import os
import secrets
from pathlib import Path
from typing import Any

import numpy as np
from pyproj import CRS, Proj, Transformer
from pyproj.exceptions import CRSError, ProjError

WGS84 = "EPSG:4326"
LONLAT_DECIMALS = 8  # about 1 mm


def to_lonlat_transformer(source_crs: str) -> Transformer:
    return Transformer.from_crs(CRS.from_user_input(source_crs), WGS84, always_xy=True)


def scale_error(source_crs: str, easting: float, northing: float) -> float:
    """Largest relative deviation of the projection's point scale (along the meridian and the parallel) from 1.

    The analysis treats coordinate differences as metres on the ground. That holds for local systems (UTM: 0.04 %,
    S-JTSK: 0.01 %) but not for global ones such as Web Mercator (EPSG:3857), whose scale is ``1 / cos(latitude)``:
    55 % at 50 degrees, so areas would come out 2.4 times too large. NaN when the point lies outside the domain of
    the projection.
    """
    try:
        crs = CRS.from_user_input(source_crs)
        geodetic = crs.geodetic_crs
        if geodetic is None:
            return math.nan
        lon, lat = Transformer.from_crs(crs, geodetic, always_xy=True).transform(easting, northing)
        factors = Proj(crs).get_factors(lon, lat)
    except (CRSError, ProjError):
        return math.nan
    scales = (factors.meridional_scale, factors.parallel_scale)
    if not all(math.isfinite(s) and s > 0 for s in scales):
        return math.nan
    return max(abs(s - 1.0) for s in scales)


def signed_area(ring: np.ndarray) -> float:
    """Shoelace area; positive for counter-clockwise rings in an x-east, y-north system.

    Coordinates are taken relative to the first vertex: with raw UTM values (millions of metres) the products
    cancel catastrophically and small rings get wrong areas, even the wrong sign. Fewer than three points have
    no area.
    """
    if len(ring) < 3:
        return 0.0
    x, y = ring[:, 0] - ring[0, 0], ring[:, 1] - ring[0, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def close_ring(ring: np.ndarray) -> np.ndarray:
    if len(ring) == 0 or np.array_equal(ring[0], ring[-1]):
        return ring
    return np.vstack([ring, ring[:1]])


def orient(ring: np.ndarray, counter_clockwise: bool) -> np.ndarray:
    return ring if (signed_area(ring) > 0) == counter_clockwise else ring[::-1]


def _twice_area_units(coords: np.ndarray) -> int:
    """Twice the shoelace area of rounded lon/lat coordinates, exactly, in units of ``10**-LONLAT_DECIMALS`` squared.

    Longitudes are unwrapped first so a ring crossing the antimeridian keeps its winding. Python integers make
    the zero test exact: a float shoelace leaves noise such as 1e-22 on a collinear sliver.
    """
    lon = np.unwrap(coords[:, 0], period=360.0)
    scaled = np.rint(np.column_stack([lon, coords[:, 1]]) * 10**LONLAT_DECIMALS).astype(np.int64)
    x, y = scaled[:, 0].astype(object), scaled[:, 1].astype(object)  # Python ints: the products exceed int64
    return int(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def _lonlat_ring(ring: np.ndarray, transformer: Transformer, counter_clockwise: bool) -> list[list[float]] | None:
    """Transform and round one ring; ``None`` when rounding collapses it to fewer than three distinct points or
    to zero area, or when it lies outside the domain of the projection."""
    if len(ring) < 3:
        return None
    lon, lat = transformer.transform(ring[:, 0], ring[:, 1])
    coords = np.column_stack([lon, lat])
    if not np.isfinite(coords).all():
        return None
    coords = np.round(coords, LONLAT_DECIMALS)
    keep = np.concatenate([[True], np.any(np.diff(coords, axis=0) != 0, axis=1)])
    coords = close_ring(coords[keep])
    if len(coords) < 4:
        return None
    area = _twice_area_units(coords)
    if area == 0:
        return None
    return (coords if (area > 0) == counter_clockwise else coords[::-1]).tolist()


def polygon_to_lonlat(rings: list[np.ndarray], transformer: Transformer) -> list[list[list[float]]] | None:
    """Convert one polygon (outer ring first, then holes) to RFC 7946 coordinates with the right-hand rule.

    Holes that collapse after rounding are dropped; ``None`` means the outer ring itself collapsed (or is missing).
    """
    if not rings:
        return None
    outer = _lonlat_ring(rings[0], transformer, counter_clockwise=True)
    if outer is None:
        return None
    holes = [_lonlat_ring(ring, transformer, counter_clockwise=False) for ring in rings[1:]]
    return [outer, *(hole for hole in holes if hole is not None)]


def feature_collection(features: list[dict[str, Any]], **members: Any) -> dict[str, Any]:
    return {"type": "FeatureCollection", **members, "features": features}


def write_atomic(path: Path, data: bytes) -> None:
    """Write ``data`` atomically: readers see the old file or the complete new one, never a truncated one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # A plain open() (not tempfile) so the file gets the usual umask permissions; the temporary file lies in the
    # target directory so os.replace is a rename on the same file system.
    temp = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    try:
        with temp.open("xb") as handle:
            handle.write(data)
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def write_json(path: Path, document: dict[str, Any]) -> None:
    """Write ``document`` as compact UTF-8 JSON with :func:`write_atomic`."""
    # allow_nan=False: NaN and Infinity are not valid JSON and break standard readers.
    text = json.dumps(document, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    write_atomic(path, (text + "\n").encode("utf-8"))
