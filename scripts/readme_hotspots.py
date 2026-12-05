"""Render the README hotspot overview from the configured survey, without network access.

Usage: python scripts/readme_hotspots.py [--config config.yaml] [--out docs/img/hotspots.png]

Only the requested PNG is written. Analysis, stripping, spectral confirmation and colours use the pipeline
implementations; the submitted results and input data are never overwritten.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib as mpl
import numpy as np
from matplotlib.cm import ScalarMappable
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hotspots.colors import DOSE_SCALE  # noqa: E402
from hotspots.config import load_config  # noqa: E402
from hotspots.isolines import compute_isolines  # noqa: E402
from hotspots.overview import grid_extent, save_figure, stepped_colorbar  # noqa: E402
from hotspots.pipeline import Context, nuclide_maps  # noqa: E402
from hotspots.smoothing import smooth  # noqa: E402


def render(config_path: Path, out: Path) -> None:
    """Render current dose and all detected nuclides using shared analysis and contour masks."""
    ctx = Context(load_config(config_path), log=lambda _: None)
    cfg, grid = ctx.config, ctx.grid
    dose = smooth(ctx.dose, cfg.dose.smoothing_sigma_m, grid.step_m)
    levels = compute_isolines(grid.easting, grid.northing, dose, cfg.isolines.levels_usv_h)
    maps = nuclide_maps(ctx)
    detected = [nmap for nmap in maps if nmap.verdict.present]
    x0, y0 = float(grid.easting[0]), float(grid.northing[0])
    west, east, south, north = grid_extent(grid)
    extent = (west - x0, east - x0, south - y0, north - y0)
    with mpl.rc_context({"font.family": "DejaVu Sans", "font.size": 9, "axes.titlesize": 12}):
        fig = Figure(figsize=(5.2 * (1 + len(detected)), 6.0), layout="constrained")
        axes = fig.subplots(1, 1 + len(detected), squeeze=False)[0]
        for ax in axes:
            ax.set_facecolor("#f2f2f2")
            ax.set_xlim(extent[:2])
            ax.set_ylim(extent[2:])
            ax.set_aspect("equal")
            ax.set_xlabel("east of SW survey node [m]")
            ax.set_ylabel("north of SW survey node [m]")
            ax.tick_params(labelsize=8)

        axes[0].imshow(DOSE_SCALE.rgba(dose), origin="lower", extent=extent, interpolation="nearest")
        handles = []
        for level in levels:
            if not level.polygons:
                continue
            width = 1.4 if level.level_usv_h >= 10 else 0.6
            for polygon in level.polygons:
                for ring in polygon:
                    axes[0].plot(ring[:, 0] - x0, ring[:, 1] - y0, color="black", linewidth=width)
            handles.append(Line2D([0], [0], color="black", linewidth=width, label=f"≥ {level.level_usv_h:g} µSv/h"))
        if handles:
            axes[0].legend(handles=handles, loc="upper right", fontsize=8, framealpha=0.95)
        smoothing = f"smoothing σ = {cfg.dose.smoothing_sigma_m:g} m" if cfg.dose.smoothing_sigma_m else "unsmoothed"
        axes[0].set_title(f"Dose rate H*(10)\nmaximum {np.nanmax(dose):.2f} µSv/h; {smoothing}")
        stepped_colorbar(fig, axes[0], DOSE_SCALE, "dose rate [µSv/h]")

        for ax, nmap in zip(axes[1:], detected, strict=True):
            ax.imshow(nmap.scale.rgba(nmap.contoured_cps), origin="lower", extent=extent, interpolation="nearest")
            for result in nmap.results:
                for polygon in result.polygons:
                    for ring in polygon:
                        ax.plot(ring[:, 0] - x0, ring[:, 1] - y0, color="black", linewidth=0.5)
            ax.set_title(f"{nmap.name}: detected\nnet rate, smoothing σ = {nmap.smoothing_sigma_m:g} m")
            cmap, norm = nmap.scale.mpl()
            bar = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), ax=ax, shrink=0.8, pad=0.02)
            bar.set_ticks(np.arange(len(nmap.levels)) + 0.5, labels=[f"{level:g}" for level in nmap.levels])
            bar.set_label("net rate above far-field baseline [cps]")

        absent = ", ".join(nmap.name for nmap in maps if not nmap.verdict.present) or "none"
        unreached = ", ".join(f"{level.level_usv_h:g}" for level in levels if not level.reached)
        dose_note = f"; {unreached} µSv/h not reached" if unreached else ""
        fig.suptitle(
            f"Survey hotspots | dose source: {ctx.dose_source}{dose_note}\n"
            f"Not detected: {absent} | stripping and spectral confirmation per config.yaml",
            fontsize=12,
        )
        fig.supxlabel(
            f"SW origin ({cfg.input.crs}): E {x0:.2f} m, N {y0:.2f} m | "
            "No basemap | survey data and derived figure: CC BY-SA 4.0",
            fontsize=8,
        )
        save_figure(fig, out, 110)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "img" / "hotspots.png")
    args = parser.parse_args(argv)
    try:
        render(args.config, args.out)
    except Exception as exc:
        print(f"error: could not render hotspot overview ({type(exc).__name__})", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
