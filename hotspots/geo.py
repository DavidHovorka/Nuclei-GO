"""Coordinate transformation and GeoJSON helpers.

GeoJSON (RFC 7946) uses WGS 84 longitude/latitude. Transformers are always created with ``always_xy=True`` so
inputs are (easting, northing) and outputs are (longitude, latitude), regardless of the official axis order of
the source CRS (EPSG:3045 lists northing first).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from pyproj import CRS, Transformer

WGS84 = "EPSG:4326"
LONLAT_DECIMALS = 8  # about 1 mm


def to_lonlat_transformer(source_crs: str) -> Transformer:
    return Transformer.from_crs(CRS.from_user_input(source_crs), WGS84, always_xy=True)


def signed_area(ring: np.ndarray) -> float:
    """Shoelace area; positive for counter-clockwise rings in an x-east, y-north system.

    Coordinates are taken relative to the first vertex: with raw UTM values (millions of metres) the products
    cancel catastrophically and small rings get wrong areas, even the wrong sign.
    """
    x, y = ring[:, 0] - ring[0, 0], ring[:, 1] - ring[0, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def close_ring(ring: np.ndarray) -> np.ndarray:
    return ring if np.array_equal(ring[0], ring[-1]) else np.vstack([ring, ring[:1]])


def orient(ring: np.ndarray, counter_clockwise: bool) -> np.ndarray:
    return ring if (signed_area(ring) > 0) == counter_clockwise else ring[::-1]


def _lonlat_ring(ring: np.ndarray, transformer: Transformer, counter_clockwise: bool) -> list[list[float]] | None:
    """Transform and round one ring; ``None`` when rounding collapses it to fewer than three distinct points."""
    lon, lat = transformer.transform(ring[:, 0], ring[:, 1])
    coords = np.round(np.column_stack([lon, lat]), LONLAT_DECIMALS)
    keep = np.concatenate([[True], np.any(np.diff(coords, axis=0) != 0, axis=1)])
    coords = close_ring(coords[keep])
    if len(coords) < 4 or signed_area(coords) == 0:
        return None
    return orient(coords, counter_clockwise).tolist()


def polygon_to_lonlat(rings: list[np.ndarray], transformer: Transformer) -> list[list[list[float]]] | None:
    """Convert one polygon (outer ring first, then holes) to RFC 7946 coordinates with the right-hand rule.

    Holes that collapse after rounding are dropped; ``None`` means the outer ring itself collapsed.
    """
    outer = _lonlat_ring(rings[0], transformer, counter_clockwise=True)
    if outer is None:
        return None
    holes = [_lonlat_ring(ring, transformer, counter_clockwise=False) for ring in rings[1:]]
    return [outer, *(hole for hole in holes if hole is not None)]


def feature_collection(features: list[dict[str, Any]], **members: Any) -> dict[str, Any]:
    return {"type": "FeatureCollection", **members, "features": features}


def write_json(path: Path, document: dict[str, Any]) -> None:
    # allow_nan=False: NaN and Infinity are not valid JSON and break standard readers. Serializing before opening
    # the file means a failure never leaves a truncated output behind.
    text = json.dumps(document, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")
