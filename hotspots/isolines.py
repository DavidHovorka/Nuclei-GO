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

MIN_RING_AREA_M2 = 1e-6  # drops degenerate rings around a single node that equals the level


@dataclass
class LevelResult:
    level_usv_h: float
    polygons: list[list[np.ndarray]]  # each polygon: outer ring, then holes, in projected metres
    nodes_at_or_above: int

    @property
    def reached(self) -> bool:
        """True when at least one grid node is at or above the level, even if its polygon area is negligible."""
        return self.nodes_at_or_above > 0

    @property
    def area_m2(self) -> float:
        return sum(abs(signed_area(p[0])) - sum(abs(signed_area(h)) for h in p[1:]) for p in self.polygons)


def smooth(dose: np.ndarray, sigma_m: float, step_m: tuple[float, float]) -> np.ndarray:
    if sigma_m <= 0:
        return dose
    return gaussian_filter(dose, sigma=(sigma_m / step_m[1], sigma_m / step_m[0]), mode="nearest")


def filled_polygons(easting: np.ndarray, northing: np.ndarray, dose: np.ndarray, level: float) -> list:
    """Polygons covering ``dose >= level``. Regions touching the survey edge are closed along the edge.

    contourpy fills ``lower < z <= upper``, so the lower bound is moved just below the level to keep nodes that
    equal it exactly, such as a plateau at the level or a maximum equal to it.
    """
    top = float(np.max(dose))
    if top < level:
        return []
    lower = float(np.nextafter(level, -np.inf))
    generator = contour_generator(x=easting, y=northing, z=dose, fill_type=FillType.OuterOffset)
    points, offsets = generator.filled(lower, top)
    polygons = []
    for pts, offs in zip(points, offsets, strict=True):
        rings = [pts[offs[i] : offs[i + 1]] for i in range(len(offs) - 1)]
        kept = [r for r in rings if len(r) >= 4 and abs(signed_area(r)) > MIN_RING_AREA_M2]
        if kept and kept[0] is rings[0]:  # never promote a hole when the outer ring is degenerate
            polygons.append(kept)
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
        coordinates = [c for p in result.polygons if (c := polygon_to_lonlat(p, transformer)) is not None]
        if not coordinates:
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
                    "coordinates": coordinates,
                },
            }
        )
    return feature_collection(features)
