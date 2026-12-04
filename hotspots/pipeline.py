"""Pipeline steps. Each step reads the configuration and writes its outputs to ``output_dir``."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from . import __version__
from .config import Config
from .dataset import DatasetError, DoseRaster, SurveyGrid, load_dose_raster, load_survey
from .geo import write_json
from .isolines import compute_isolines, isolines_geojson, smooth


@dataclass
class Context:
    """Data shared between steps, loaded lazily so a step only reads what it needs."""

    config: Config
    log: Callable[[str], None] = print
    _grid: SurveyGrid | None = None
    _raster: DoseRaster | None = None
    _raster_loaded: bool = False
    summary: dict[str, Any] = field(default_factory=dict)

    @property
    def grid(self) -> SurveyGrid:
        if self._grid is None:
            self._grid = load_survey(self.config.input)
            rows, cols = self._grid.shape
            east, north = self._grid.step_m
            self.log(
                f"grid: {cols} x {rows} points, step {east:g} m x {north:g} m, {self._grid.counts.shape[2]} channels"
            )
        return self._grid

    @property
    def raster(self) -> DoseRaster | None:
        if not self._raster_loaded:
            self._raster_loaded = True
            if self.config.input.geotiff is not None:
                self._raster = load_dose_raster(self.config.input, self.grid)
        return self._raster


def dose_comparison(grid: SurveyGrid, raster: DoseRaster) -> dict[str, float]:
    """How well the GeoTIFF and the CSV agree; a low correlation hints at a misread orientation."""
    valid = np.isfinite(raster.values_usv_h)
    tif, csv = raster.values_usv_h[valid], grid.dose_usv_h[valid]
    # Statistics that are undefined for this data (constant fields, zero dose) are reported as null.
    correlation = None
    if tif.size >= 2 and tif.std() > 0 and csv.std() > 0:
        correlation = round(float(np.corrcoef(tif, csv)[0, 1]), 4)
    positive = csv > 0
    relative_sd = round(float((tif[positive] / csv[positive] - 1).std()), 4) if positive.any() else None
    return {
        "compared_pixels": int(valid.sum()),
        "missing_pixels": raster.missing_pixels,
        "correlation": correlation,
        "relative_difference_sd": relative_sd,
        "max_csv_uSv_h": round(float(grid.dose_usv_h.max()), 3),
        "max_geotiff_uSv_h": round(float(tif.max()), 3) if tif.size else None,
    }


def step_isolines(ctx: Context) -> None:
    cfg = ctx.config
    grid = ctx.grid
    raster = ctx.raster
    if cfg.dose.source == "geotiff":
        if raster is None:
            raise DatasetError("dose source geotiff needs input.geotiff")
        if raster.missing_pixels:
            raise DatasetError("GeoTIFF has no-data pixels; set dose.source to csv")
        dose = raster.values_usv_h
    else:
        dose = grid.dose_usv_h
    dose = smooth(dose, cfg.dose.smoothing_sigma_m, grid.step_m)

    results = compute_isolines(grid.easting, grid.northing, dose, cfg.isolines.levels_usv_h)
    props = {"source": cfg.dose.source, "smoothing_sigma_m": cfg.dose.smoothing_sigma_m}
    out = cfg.output_dir / "isolines_total.geojson"
    write_json(out, isolines_geojson(results, cfg.input.crs, props))

    summary: dict[str, Any] = {
        "tool_version": __version__,
        **props,
        "max_uSv_h": round(float(dose.max()), 3),
        "levels": [
            {
                "level_uSv_h": r.level_usv_h,
                "reached": r.reached,
                "polygons": len(r.polygons),
                "area_m2": round(r.area_m2, 1),
                "grid_points_at_or_above": r.nodes_at_or_above,
            }
            for r in results
        ],
    }
    if raster is not None:
        summary["geotiff_vs_csv"] = dose_comparison(grid, raster)
        summary["geotiff_samples_at_pixel_centres"] = raster.samples_at_pixel_centres
    write_json(cfg.output_dir / "isolines_total_summary.json", summary)

    for r in results:
        state = f"{len(r.polygons)} polygon(s), {r.area_m2:.0f} m2" if r.reached else "not reached"
        ctx.log(f"isolines: {r.level_usv_h:g} uSv/h: {state}")
    ctx.log(f"isolines: written {out.name} (source {cfg.dose.source}, max {dose.max():.3g} uSv/h)")


STEPS: dict[str, Callable[[Context], None]] = {
    "isolines": step_isolines,
}


def run(config: Config, steps: list[str] | None = None, log: Callable[[str], None] = print) -> Context:
    ctx = Context(config=config, log=log)
    for name in steps or list(STEPS):
        STEPS[name](ctx)
    return ctx
