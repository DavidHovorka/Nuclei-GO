"""Pipeline steps. Each step reads the configuration and writes its outputs to ``output_dir``.

A step is a function ``step_<name>(ctx: Context) -> None`` registered in :data:`STEPS`; the registry order is the
run order and also the choice list of ``--steps``. Adding a step means one function and one ``STEPS`` entry.
Steps share data only through :class:`Context`, whose properties load or compute everything lazily and cache it:

``ctx.grid``         survey grid (:class:`~hotspots.dataset.SurveyGrid`), missing nodes marked by ``grid.valid``
``ctx.raster``       GeoTIFF aligned to the grid, or ``None`` (not configured, or unusable with ``dose.source: csv``)
``ctx.dose``         dose rate field of ``dose.source`` in uSv/h, unsmoothed, NaN where missing
``ctx.net_rate(n)``  net count rate of nuclide ``n`` (:class:`~hotspots.spectra.NetRate`)
``ctx.verdicts``     presence verdicts by nuclide name (:mod:`hotspots.verdicts`)

Planned steps, in run order (names reserved; only ``isolines`` exists so far):

``overview``  L0: ``rough.png``, dose raster on a basemap
``isolines``  L1: ``isolines_total.geojson`` and its summary
``spectra``   L2: ``summary_spectrum.png``, ``nuclides.md``, ``nuclides.json``
``maps``      L3: ``maps/<nuclide>_cps.{tif,geojson,png}`` for every configured nuclide
``export``    ``dose_uSv_h.tif``, ``results.kmz``, ``manifest.json`` for the AR viewer
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from . import __version__
from .config import Config
from .dataset import DatasetError, DoseRaster, SurveyGrid, load_dose_raster, load_survey
from .geo import write_json
from .isolines import compute_isolines, isolines_geojson
from .smoothing import smooth
from .spectra import NetRate, nuclide_net_rate
from .verdicts import NuclideVerdict, compute_verdicts


@dataclass
class Context:
    """Data shared between steps, loaded lazily so a step only reads what it needs."""

    config: Config
    log: Callable[[str], None] = print
    _grid: SurveyGrid | None = None
    _raster: DoseRaster | None = None
    _raster_loaded: bool = False
    _net_rates: dict[str, NetRate] = field(default_factory=dict)
    _verdicts: dict[str, NuclideVerdict] | None = None
    summary: dict[str, Any] = field(default_factory=dict)

    @property
    def grid(self) -> SurveyGrid:
        if self._grid is None:
            self._grid = load_survey(self.config.input)
            rows, cols = self._grid.shape
            east, north = self._grid.step_m
            self.log(f"grid: {cols} x {rows} points, step {east:g} m x {north:g} m, {self._grid.n_channels} channels")
            if self._grid.missing_nodes:
                self.log(f"grid: {self._grid.missing_nodes} grid node(s) without a measurement")
        return self._grid

    @property
    def raster(self) -> DoseRaster | None:
        """The GeoTIFF on the grid. With ``dose.source: csv`` it is only used for a comparison, so a GeoTIFF that
        cannot be read or does not line up with the grid gives a warning and ``None`` instead of an error."""
        if not self._raster_loaded:
            self._raster_loaded = True
            if self.config.input.geotiff is not None:
                try:
                    self._raster = load_dose_raster(self.config.input, self.grid)
                except DatasetError as exc:
                    if self.config.dose.source == "geotiff":
                        raise
                    self.log(f"warning: GeoTIFF not used, comparison with the CSV skipped: {exc}")
        return self._raster

    @property
    def dose(self) -> np.ndarray:
        """Dose rate of the configured source in uSv/h (row 0 south), unsmoothed; NaN at missing nodes."""
        if self.config.dose.source == "geotiff":
            raster = self.raster
            if raster is None:
                raise DatasetError("dose source geotiff needs input.geotiff")
            if raster.missing_pixels:
                raise DatasetError("GeoTIFF has no-data pixels; set dose.source to csv")
            return raster.values_usv_h
        return self.grid.dose_usv_h

    def net_rate(self, name: str) -> NetRate:
        """Net count rate of the configured nuclide ``name`` (sum of its windows), cached."""
        if name not in self._net_rates:
            self._net_rates[name] = nuclide_net_rate(self.grid, self.config.nuclide(name), self.config.spectrum)
        return self._net_rates[name]

    @property
    def verdicts(self) -> dict[str, NuclideVerdict]:
        """Presence verdict of every configured nuclide, in configuration order (see :mod:`hotspots.verdicts`)."""
        if self._verdicts is None:
            rates = {n.name: self.net_rate(n.name) for n in self.config.nuclides}
            self._verdicts = compute_verdicts(self.grid, self.config, rates)
        return self._verdicts


def dose_comparison(grid: SurveyGrid, raster: DoseRaster) -> dict[str, float]:
    """How well the GeoTIFF and the CSV agree; a low correlation hints at a misread orientation."""
    valid = np.isfinite(raster.values_usv_h) & np.isfinite(grid.dose_usv_h)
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
        "max_csv_uSv_h": round(float(np.nanmax(grid.dose_usv_h)), 3),
        "max_geotiff_uSv_h": round(float(tif.max()), 3) if tif.size else None,
    }


def step_isolines(ctx: Context) -> None:
    cfg = ctx.config
    grid = ctx.grid
    dose = smooth(ctx.dose, cfg.dose.smoothing_sigma_m, grid.step_m)
    raster = ctx.raster

    results = compute_isolines(grid.easting, grid.northing, dose, cfg.isolines.levels_usv_h)
    props = {"source": cfg.dose.source, "smoothing_sigma_m": cfg.dose.smoothing_sigma_m}
    out = cfg.output_dir / "isolines_total.geojson"
    write_json(out, isolines_geojson(results, cfg.input.crs, props))

    top = float(np.nanmax(dose))
    summary: dict[str, Any] = {
        "tool_version": __version__,
        **props,
        "max_uSv_h": round(top, 3),
        "missing_grid_nodes": grid.missing_nodes,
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
    ctx.log(f"isolines: written {out.name} (source {cfg.dose.source}, max {top:.3g} uSv/h)")


STEPS: dict[str, Callable[[Context], None]] = {
    # "overview": step_overview,  (L0, phase 2b)
    "isolines": step_isolines,
    # "spectra": step_spectra,    (L2, phase 2a)
    # "maps": step_maps,          (L3, phase 2b)
    # "export": step_export,      (KMZ, manifest, dose GeoTIFF; phase 2b, must stay last)
}


def run(config: Config, steps: list[str] | None = None, log: Callable[[str], None] = print) -> Context:
    ctx = Context(config=config, log=log)
    for name in steps or list(STEPS):
        STEPS[name](ctx)
    return ctx
