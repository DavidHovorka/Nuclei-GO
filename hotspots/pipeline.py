"""Pipeline steps. Each step reads the configuration and writes its outputs to ``output_dir``.

A step is a function ``step_<name>(ctx: Context) -> None`` registered in :data:`STEPS`; the registry order is the
run order and also the choice list of ``--steps``. Adding a step means one function and one ``STEPS`` entry.
Steps share data only through :class:`Context`, whose properties load or compute everything lazily and cache it:

``ctx.grid``         survey grid (:class:`~hotspots.dataset.SurveyGrid`), missing nodes marked by ``grid.valid``
``ctx.raster``       GeoTIFF aligned to the grid, or ``None`` (not configured, or unusable unless the source is geotiff)
``ctx.dose``         dose rate field of ``dose.source`` in uSv/h, unsmoothed, NaN where missing
``ctx.dose_source``  the dose source actually used (``mean`` falls back to ``csv`` when the GeoTIFF is unusable)
``ctx.net_rate(n)``  net count rate of nuclide ``n`` after stripping (:class:`~hotspots.spectra.NetRate`)
``ctx.stripping``    stripped rates and fitted cross-talk coefficients (:mod:`hotspots.stripping`)
``ctx.verdicts``     presence verdicts by nuclide name (:mod:`hotspots.verdicts`)

Steps, in run order:

``overview``  L0: ``rough.png`` and optional independent GeoTIFF overview and aligned raster export
``isolines``  L1: ``isolines_total.geojson``, ``isolines_total.png`` and its summary
``spectra``   L2: ``summary_spectrum.png``, ``hot_vs_cold_spectra.png``, ``nuclide_fits.png``, ``nuclides.{md,json}``
              (verdicts, dose anomaly and unexplained local peaks, :mod:`hotspots.anomalies`)
``maps``      L3: ``maps/<nuclide>_cps.{tif,geojson,png}`` for every configured nuclide, ``maps/nuclide_maps.png``
``view3d``    L4: embedded ``view3d/index.html`` tabletop scene and ``view3d/scene.json`` provenance
``controlpoints`` L5: public control points (ČÚZK, cadastre, OSM): ``control_points.geojson``, ``site.json`` for the
              iPad app and ``control_points/<id>.png`` orthophoto crops; needs the network (see
              :mod:`hotspots.controlpoints`). Run alone, it adds its files to an existing ``manifest.json``
``export``    ``dose_uSv_h.{tif,png}``, ``results.kmz``, ``manifest.json`` for the AR viewer (runs ``isolines``,
              ``spectra`` and ``maps`` first when they were not selected; lists only documents of this run)
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from . import __version__
from .anomalies import find_features
from .colors import DOSE_SCALE, write_overlay_png
from .config import Config, NuclideConfig
from .controlpoints import build_control_points, grid_area
from .dataset import DatasetError, DoseRaster, SurveyGrid, load_dose_raster, load_survey
from .export import (
    DOCUMENT_STEPS,
    DOCUMENTS,
    build_manifest,
    control_point_links,
    dose_layers,
    nuclide_layers,
    quad_lonlat,
    read_geojson,
    write_kmz,
)
from .geo import write_json
from .isolines import compute_isolines, isolines_geojson, plot_isolines
from .maps import NuclideMap, compute_nuclide_map, nuclide_geojson, plot_nuclide_maps
from .nuclide_report import (
    dose_anomaly,
    fit_plots,
    identify_peaks,
    nuclides_document,
    nuclides_markdown,
    render_fits,
    render_hot_cold,
    render_summary,
    summary_spectra,
)
from .overview import SOURCE_LABELS, plot_overview
from .raster import write_geotiff
from .smoothing import smooth
from .spectra import NetRate, nuclide_net_rate
from .stripping import StrippingResult, strip_rates
from .verdicts import NuclideVerdict, compute_verdicts, spectral_reference, spectral_test
from .view3d import build_viewer


@dataclass
class Context:
    """Data shared between steps, loaded lazily so a step only reads what it needs."""

    config: Config
    log: Callable[[str], None] = print
    _grid: SurveyGrid | None = None
    _raster: DoseRaster | None = None
    _raster_loaded: bool = False
    _net_rates: dict[str, NetRate] = field(default_factory=dict)
    _stripping: StrippingResult | None = None
    _verdicts: dict[str, NuclideVerdict] | None = None
    summary: dict[str, Any] = field(default_factory=dict)
    done: set[str] = field(default_factory=set)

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
        """The GeoTIFF on the grid. With ``dose.source`` csv or mean a GeoTIFF that cannot be read or does not line
        up with the grid gives a warning and ``None`` instead of an error (mean then uses the CSV alone)."""
        if not self._raster_loaded:
            if self.config.input.geotiff is not None:
                try:
                    self._raster = load_dose_raster(self.config.input, self.grid)
                except DatasetError as exc:
                    if self.config.dose.source == "geotiff":
                        raise  # not cached: the next access fails the same way instead of returning None
                    fallback = ", dose source mean uses the CSV only" if self.config.dose.source == "mean" else ""
                    self.log(f"warning: GeoTIFF not used, comparison with the CSV skipped{fallback}: {exc}")
            self._raster_loaded = True
        return self._raster

    @property
    def dose_source(self) -> str:
        """The configured dose source, or ``csv`` when ``mean`` has no usable GeoTIFF."""
        if self.config.dose.source == "mean" and self.raster is None:
            return "csv"
        return self.config.dose.source

    @property
    def dose(self) -> np.ndarray:
        """Dose rate of the configured source in uSv/h (row 0 south), unsmoothed; NaN at missing nodes.

        ``mean`` is the average of the CSV and the GeoTIFF. Both hold the same field with independent noise
        (about 3.9 % each on the provided data), so their average halves the noise variance without the peak
        loss of spatial smoothing. Nodes the GeoTIFF marks as no-data keep the CSV value; nodes missing in the
        CSV stay missing, as for the other sources.
        """
        if self.dose_source == "mean":
            raster = self.raster
            assert raster is not None  # dose_source is csv otherwise
            csv = self.grid.dose_usv_h
            tif = raster.values_usv_h
            return np.where(np.isfinite(csv) & np.isfinite(tif), 0.5 * (csv + tif), csv)
        if self.config.dose.source == "geotiff":
            raster = self.raster
            if raster is None:
                raise DatasetError("dose source geotiff needs input.geotiff")
            if raster.missing_pixels:
                raise DatasetError("GeoTIFF has no-data pixels; set dose.source to csv")
            return raster.values_usv_h
        return self.grid.dose_usv_h

    def raw_net_rate(self, name: str) -> NetRate:
        """Window net count rate of the configured nuclide ``name`` (sum of its windows) before stripping, cached."""
        if name not in self._net_rates:
            self._net_rates[name] = nuclide_net_rate(self.grid, self.config.nuclide(name), self.config.spectrum)
        return self._net_rates[name]

    @property
    def stripping(self) -> StrippingResult:
        if self._stripping is None:
            cfg = self.config
            raw = {n.name: self.raw_net_rate(n.name) for n in cfg.nuclides}
            reference = spectral_reference(self.grid, cfg.spectra, cfg.spectrum, cfg.nuclides, dose_usv_h=self.dose)
            sigma_m = cfg.spectra.detection_smoothing_sigma_m

            def confirm(name: str, node: tuple[int, int]) -> float:
                return spectral_test(self.grid, cfg.nuclide(name), reference, node, sigma_m)[0]

            self._stripping = strip_rates(self.grid, cfg, raw, confirm)
            for target, coefficients in self._stripping.coefficients.items():
                for c in coefficients:
                    self.log(f"stripping: {target} window minus {c.k:.4g} x {c.source} net rate (quadratic {c.q:.4g})")
        return self._stripping

    def net_rate(self, name: str) -> NetRate:
        """Net count rate of the configured nuclide ``name`` after stripping (:mod:`hotspots.stripping`)."""
        self.config.nuclide(name)  # KeyError for an unknown nuclide, as before
        return self.stripping.rates[name]

    @property
    def verdicts(self) -> dict[str, NuclideVerdict]:
        """Presence verdict of every configured nuclide, in configuration order (see :mod:`hotspots.verdicts`)."""
        if self._verdicts is None:
            rates = {n.name: self.net_rate(n.name) for n in self.config.nuclides}
            verdicts = compute_verdicts(self.grid, self.config, rates, dose_usv_h=self.dose)
            self._verdicts = {
                name: replace(v, details={**v.details, "stripping": self.stripping.details(name)})
                for name, v in verdicts.items()
            }
        return self._verdicts


def _finite_max(values: np.ndarray) -> float | None:
    """Maximum of the finite values, ``None`` when there are none (NaN is not valid JSON)."""
    finite = values[np.isfinite(values)]
    return float(finite.max()) if finite.size else None


def _round(value: float | None, digits: int = 3) -> float | None:
    return None if value is None else round(value, digits)


def dose_comparison(grid: SurveyGrid, raster: DoseRaster) -> dict[str, float | int | None]:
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
        # Each maximum is over its whole source: the GeoTIFF also has values at grid nodes missing in the CSV.
        "max_csv_uSv_h": _round(_finite_max(grid.dose_usv_h)),
        "max_geotiff_uSv_h": _round(_finite_max(raster.values_usv_h)),
    }


def step_isolines(ctx: Context) -> None:
    cfg = ctx.config
    grid = ctx.grid
    dose = smooth(ctx.dose, cfg.dose.smoothing_sigma_m, grid.step_m)
    raster = ctx.raster

    results = compute_isolines(grid.easting, grid.northing, dose, cfg.isolines.levels_usv_h)
    props = {"source": ctx.dose_source, "smoothing_sigma_m": cfg.dose.smoothing_sigma_m}
    out = cfg.output_dir / "isolines_total.geojson"
    write_json(out, isolines_geojson(results, cfg.input.crs, props))
    plot_isolines(cfg.output_dir / "isolines_total.png", grid, dose, results, cfg.input.crs, cfg.dose.smoothing_sigma_m)

    top = _finite_max(dose)
    summary: dict[str, Any] = {
        "tool_version": __version__,
        **props,
        "max_uSv_h": _round(top),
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
    top_text = "n/a" if top is None else f"{top:.3g} uSv/h"
    ctx.log(f"isolines: written {out.name} and isolines_total.png (source {ctx.dose_source}, max {top_text})")
    ctx.done.add("isolines")


def step_overview(ctx: Context) -> None:
    cfg = ctx.config
    out = cfg.output_dir / "rough.png"
    drawn = plot_overview(
        out,
        ctx.grid,
        ctx.dose,
        cfg.input.crs,
        cfg.overview.basemap,
        ctx.log,
        source_label=SOURCE_LABELS.get(ctx.dose_source, ctx.dose_source),
    )
    ctx.log(f"overview: written {out.name} ({'with' if drawn else 'without'} basemap)")
    if cfg.overview.geotiff and cfg.input.geotiff is not None and ctx.raster is not None:
        raster = ctx.raster.values_usv_h
        plot_overview(
            cfg.output_dir / "overview_geotiff.png",
            ctx.grid,
            raster,
            cfg.input.crs,
            cfg.overview.basemap,
            ctx.log,
            source_label="provided GeoTIFF (Sv/h converted to µSv/h)",
        )
        write_geotiff(
            cfg.output_dir / "overview_geotiff_uSv_h.tif", raster, ctx.grid.easting, ctx.grid.northing, cfg.input.crs
        )
        ctx.done.add("overview_geotiff")
        ctx.log("overview: written overview_geotiff.png and overview_geotiff_uSv_h.tif")
    ctx.done.add("overview")


def step_spectra(ctx: Context) -> None:
    """L2: summary spectra, identified peaks and the verdict of every configured nuclide."""
    cfg = ctx.config
    grid = ctx.grid
    out = cfg.output_dir
    verdicts = ctx.verdicts
    rates = {n.name: ctx.net_rate(n.name) for n in cfg.nuclides}
    dose = ctx.dose
    reference = spectral_reference(grid, cfg.spectra, cfg.spectrum, cfg.nuclides, dose_usv_h=dose)
    summary = summary_spectra(grid, cfg, reference, dose_usv_h=dose)
    peaks = identify_peaks(summary, cfg, verdicts)
    anomaly = dose_anomaly(grid, cfg, rates, dose_usv_h=dose)
    present = {name for name, v in verdicts.items() if v.present}
    features = find_features(grid, cfg, ctx.stripping, present)

    render_summary(out / "summary_spectrum.png", summary, peaks, cfg, verdicts)
    render_hot_cold(out / "hot_vs_cold_spectra.png", summary, cfg)
    if cfg.nuclides:
        render_fits(out / "nuclide_fits.png", fit_plots(grid, cfg, reference, verdicts))
    write_json(out / "nuclides.json", nuclides_document(cfg, verdicts, peaks, summary, anomaly, __version__, features))
    markdown = nuclides_markdown(cfg, verdicts, peaks, summary, anomaly, grid, features)
    (out / "nuclides.md").write_text(markdown, encoding="utf-8")

    for v in verdicts.values():
        score = "n/a" if v.score is None else f"{v.score:.1f}"
        ctx.log(f"spectra: {v.name}: {'present' if v.present else 'absent'} ({v.method}, score {score})")
    if anomaly and anomaly["anomalous"]:
        ctx.log("spectra: point-like dose maximum without a matching count rate increase (see nuclides.md)")
    for f in features:
        shape = "linear" if f.linear else "compact"
        ctx.log(f"spectra: unexplained local peak at {f.energy_kev:.0f} keV ({shape}, {f.peak_z:.1f} sigma)")
    ctx.log(f"spectra: written nuclides.md, nuclides.json and figures ({len(peaks)} identified peaks)")
    ctx.done.add("spectra")


def nuclide_maps(ctx: Context) -> list[NuclideMap]:
    """Maps of every configured nuclide (see :mod:`hotspots.maps`), computed once per run."""
    if "maps" not in ctx.summary:
        cfg = ctx.config
        reference = spectral_reference(ctx.grid, cfg.spectra, cfg.spectrum, cfg.nuclides, dose_usv_h=ctx.dose)
        sigma_m = cfg.spectra.detection_smoothing_sigma_m

        rows, cols = ctx.grid.shape

        def confirmer(nuclide: NuclideConfig) -> Callable[[tuple[int, int]], float]:
            """Best spectral significance at a map maximum and its 8 neighbours: the maximum of a map smoothed
            less than the spectral weights is a noisy point, and neighbouring tests overlap strongly."""

            def best(node: tuple[int, int]) -> float:
                zs = [
                    spectral_test(ctx.grid, nuclide, reference, (r, c), sigma_m)[0]
                    for r in range(max(node[0] - 1, 0), min(node[0] + 2, rows))
                    for c in range(max(node[1] - 1, 0), min(node[1] + 2, cols))
                    if ctx.grid.valid[r, c]
                ]
                finite = [z for z in zs if math.isfinite(z)]
                return max(finite) if finite else math.nan

            return best

        ctx.summary["maps"] = [
            compute_nuclide_map(ctx.grid, cfg, n, ctx.net_rate(n.name), ctx.verdicts[n.name], i, confirmer(n))
            for i, n in enumerate(cfg.nuclides)
        ]
    return ctx.summary["maps"]


def step_maps(ctx: Context) -> None:
    cfg = ctx.config
    grid = ctx.grid
    folder = cfg.output_dir / "maps"
    maps = nuclide_maps(ctx)
    for nmap in maps:
        write_geotiff(folder / f"{nmap.name}_cps.tif", nmap.raw_cps, grid.easting, grid.northing, cfg.input.crs)
        write_json(folder / f"{nmap.name}_cps.geojson", nuclide_geojson(nmap, cfg.input.crs))
        if cfg.outputs.png_overlays:
            write_overlay_png(folder / f"{nmap.name}_cps.png", nmap.contoured_cps, nmap.scale)
        reached = ", ".join(f"{lv:g}" for lv in nmap.levels_reached) or "none"
        ctx.log(
            f"maps: {nmap.name} ({'present' if nmap.verdict.present else 'not present'}): baseline "
            f"{nmap.baseline_cps:.3g} cps, noise {nmap.noise_cps:.2g} cps, levels reached [cps]: {reached}"
        )
    if maps:
        plot_nuclide_maps(folder / "nuclide_maps.png", grid, maps)
    ctx.log(f"maps: written {len(maps)} nuclide map(s) to {folder.name}/")
    ctx.done.add("maps")


def step_view3d(ctx: Context) -> None:
    ctx.summary["view3d"] = build_viewer(ctx.config, ctx.grid, ctx.dose, nuclide_maps(ctx), ctx.log)
    ctx.done.add("view3d")


def link_in_manifest(ctx: Context, step: str) -> bool:
    """Add the documents of ``step`` to an existing ``manifest.json`` of the same grid (the step ran on its own).

    The export step rebuilds the manifest from scratch, so this only matters when ``export`` does not run after
    ``step``. A manifest of another grid (a reused output directory) is left alone.
    """
    path = ctx.config.output_dir / "manifest.json"
    if not path.is_file():
        return False
    manifest = read_geojson(path)
    bounds = manifest.get("grid", {}).get("bounds_projected", {})
    area = grid_area(ctx.grid)
    if any(abs(float(bounds.get(k, np.nan)) - getattr(area, k)) > 1e-3 for k in ("west", "south", "east", "north")):
        ctx.log(f"warning: {step}: manifest.json belongs to another grid; not linked")
        return False
    documents = manifest.setdefault("documents", {})
    for key, document in DOCUMENTS.items():
        if DOCUMENT_STEPS[key] == step:
            documents.pop(key, None)
            if (ctx.config.output_dir / document).is_file():
                documents[key] = document
    if step == "controlpoints":
        for key in ("site", "control_points"):
            manifest.pop(key, None)
        manifest.update(control_point_links(ctx.config.output_dir))
    write_json(path, manifest)
    return True


def remove_stale_control_points(ctx: Context) -> bool:
    """Remove the control point outputs of an earlier run that do not fit this run; True when removed.

    The app reads a ``site.json`` next to ``manifest.json`` even when the manifest does not link it, and its
    ``relocation: null`` would replace the relocation of the manifest. Outputs are stale with a relocation (the
    control points stay at the surveyed site) or when ``site.json`` belongs to another grid. Only a ``site.json``
    next to ``control_points.geojson`` was written by this step; a hand-made ``site.json`` alone is kept.
    """
    out = ctx.config.output_dir
    site = out / "site.json"
    if not (out / "control_points.geojson").is_file():
        return False
    stale = ctx.config.relocation is not None
    if not stale and site.is_file():
        east, north = grid_area(ctx.grid).centre
        try:
            origin = read_geojson(site)["origin"]
            stale = abs(float(origin["easting"]) - east) > 1e-3 or abs(float(origin["northing"]) - north) > 1e-3
        except (OSError, ValueError, KeyError, TypeError):
            stale = True
    if not stale:
        return False
    site.unlink(missing_ok=True)
    (out / "control_points.geojson").unlink()
    for crop in (out / "control_points").glob("*.png"):
        crop.unlink()
    ctx.log(
        "warning: controlpoints: removed site.json and control points of an earlier run (relocation or another grid)"
    )
    return True


def step_controlpoints(ctx: Context) -> None:
    summary = build_control_points(ctx.config, ctx.grid, ctx.dose, ctx.log)
    if summary is None:
        if remove_stale_control_points(ctx) and link_in_manifest(ctx, "controlpoints"):
            ctx.log("controlpoints: removed the links from manifest.json")
        return
    ctx.summary["controlpoints"] = summary
    ctx.done.add("controlpoints")
    if link_in_manifest(ctx, "controlpoints"):
        ctx.log("controlpoints: linked in manifest.json")


def step_export(ctx: Context) -> None:
    """Dose raster, KMZ and manifest. Runs the isolines, spectra and maps steps first when not already run; the
    overview is not run implicitly (it may download basemap tiles), so it is listed only when it ran too."""
    cfg = ctx.config
    grid = ctx.grid
    out = cfg.output_dir
    png = cfg.outputs.png_overlays
    write_geotiff(out / "dose_uSv_h.tif", ctx.dose, grid.easting, grid.northing, cfg.input.crs)
    if png:
        write_overlay_png(out / "dose_uSv_h.png", ctx.dose, DOSE_SCALE)
    if "isolines" not in ctx.done:
        step_isolines(ctx)
    if "spectra" not in ctx.done:
        step_spectra(ctx)  # the manifest verdicts must match nuclides.json of the same run
    if "maps" not in ctx.done:
        step_maps(ctx)

    layers: list = list(
        dose_layers(
            read_geojson(out / "isolines_total.geojson"), cfg.isolines.levels_usv_h, ctx.dose, png, ctx.dose_source
        )
    )
    for nmap in nuclide_maps(ctx):
        document = read_geojson(out / "maps" / f"{nmap.name}_cps.geojson")
        layers.extend(nuclide_layers(nmap, document, png))
    if cfg.outputs.kmz:
        write_kmz(out / "results.kmz", out, layers, quad_lonlat(grid, cfg.input.crs))
    write_json(out / "manifest.json", build_manifest(cfg, grid, layers, ctx.verdicts, out, ctx.done | {"export"}))
    ctx.log(f"export: written dose_uSv_h.tif{', results.kmz' if cfg.outputs.kmz else ''} and manifest.json")
    ctx.done.add("export")


STEPS: dict[str, Callable[[Context], None]] = {
    "overview": step_overview,
    "isolines": step_isolines,
    "spectra": step_spectra,
    "maps": step_maps,
    "view3d": step_view3d,
    "controlpoints": step_controlpoints,
    "export": step_export,  # must stay last: the manifest lists the files of the other steps
}


def run(config: Config, steps: list[str] | None = None, log: Callable[[str], None] = print) -> Context:
    """Run ``steps`` (default: all) in the :data:`STEPS` order, each once."""
    if steps and any(name not in STEPS for name in steps):
        raise ValueError(f"unknown pipeline step; choose from: {', '.join(STEPS)}")
    ctx = Context(config=config, log=log)
    for name in [s for s in STEPS if s in steps] if steps else list(STEPS):
        STEPS[name](ctx)
        ctx.done.add(name)
    return ctx
