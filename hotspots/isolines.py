"""Level 1: dose rate isolines as filled polygons.

Each configured level becomes one GeoJSON feature whose MultiPolygon covers the area where H*(10) is at or above
that level. Values between grid nodes are linearly interpolated by the contouring algorithm. Optional Gaussian
smoothing is applied first; it is off by default because it lowers hotspot peaks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from contourpy import FillType, contour_generator
from scipy.ndimage import gaussian_filter

from .geo import feature_collection, polygon_to_lonlat, signed_area, to_lonlat_transformer


@dataclass
class LevelResult:
    level_usv_h: float
    polygons: list[list[np.ndarray]]  # each polygon: outer ring, then holes, in projected metres
    nodes_at_or_above: int

    @property
    def reached(self) -> bool:
        return bool(self.polygons)

    @property
    def area_m2(self) -> float:
        return sum(abs(signed_area(p[0])) - sum(abs(signed_area(h)) for h in p[1:]) for p in self.polygons)


def smooth(dose: np.ndarray, sigma_m: float, step_m: tuple[float, float]) -> np.ndarray:
    if sigma_m <= 0:
        return dose
    return gaussian_filter(dose, sigma=(sigma_m / step_m[1], sigma_m / step_m[0]), mode="nearest")


def filled_polygons(easting: np.ndarray, northing: np.ndarray, dose: np.ndarray, level: float) -> list:
    """Polygons covering ``dose >= level``. Regions touching the survey edge are closed along the edge."""
    top = float(np.max(dose))
    if top < level:
        return []
    generator = contour_generator(x=easting, y=northing, z=dose, fill_type=FillType.OuterOffset)
    points, offsets = generator.filled(level, top + 1.0)
    polygons = []
    for pts, offs in zip(points, offsets, strict=True):
        rings = [pts[offs[i] : offs[i + 1]] for i in range(len(offs) - 1)]
        rings = [r for r in rings if len(r) >= 4]
        if rings:
            polygons.append(rings)
    return polygons


def compute_isolines(
    easting: np.ndarray, northing: np.ndarray, dose: np.ndarray, levels: tuple[float, ...]
) -> list[LevelResult]:
    return [
        LevelResult(level, filled_polygons(easting, northing, dose, level), int((dose >= level).sum()))
        for level in levels
    ]


def isolines_geojson(results: list[LevelResult], source_crs: str, properties: dict[str, Any]) -> dict[str, Any]:
    """GeoJSON FeatureCollection in WGS 84 with one feature per reached level (property ``level_uSv_h``)."""
    transformer = to_lonlat_transformer(source_crs)
    features = []
    for result in results:
        if not result.reached:
            continue
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "level_uSv_h": result.level_usv_h,
                    "area_m2": round(result.area_m2, 1),
                    "polygons": len(result.polygons),
                    **properties,
                },
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": [polygon_to_lonlat(p, transformer) for p in result.polygons],
                },
            }
        )
    return feature_collection(features)
