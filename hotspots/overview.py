"""Level 0: selected-source ``rough.png`` and independent ``overview_geotiff.png`` dose maps.

The figure is drawn in the projected CRS of the survey (``input.crs``), so the raster needs no resampling; basemap
tiles (``overview.basemap``: the built-in ``CUZK.Ortofoto`` or a contextily/xyzservices provider name) are warped
into that CRS by contextily. Colours follow the fixed dose scale of :mod:`hotspots.colors`, so zero or negative dose
values need no special handling (a logarithmic norm would fail on them).

The basemap needs network access. When ``overview.basemap`` is ``null``, the provider is unknown or needs an API
key, or the download fails, the figure is still written, without a basemap, and a warning is logged.
"""

from __future__ import annotations

import io
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from .colors import DOSE_SCALE, ColorScale
from .dataset import SurveyGrid
from .geo import to_lonlat_transformer

PADDING = 0.35  # fraction of the survey size shown around it for context
TILE_TIMEOUT_S = 20.0
DPI = 120

# Ortofoto ČR of ČÚZK in Web Mercator: open data under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/).
# The figure reprojects the tiles and draws the dose raster over them, so the attribution names that change.
CUZK_ORTOFOTO = "CUZK.Ortofoto"
BUILTIN_PROVIDERS = {
    CUZK_ORTOFOTO: {
        "name": CUZK_ORTOFOTO,
        "url": "https://ags.cuzk.gov.cz/arcgis1/rest/services/ORTOFOTO_WM/MapServer/tile/{z}/{y}/{x}",
        "max_zoom": 20,
        "attribution": "Ortofoto © ČÚZK, CC BY 4.0 (reprojected, dose overlay added)",
        "html_attribution": "Ortofoto &copy; ČÚZK, CC BY 4.0",
    },
}


def _axis_step(coords: np.ndarray) -> float | None:
    if len(coords) < 2:
        return None
    step = float(np.diff(coords).mean())
    return step if math.isfinite(step) and step > 0 else None


def grid_extent(grid: SurveyGrid) -> tuple[float, float, float, float]:
    """Raster extent ``(west, east, south, north)``: half a grid step beyond the outermost nodes."""
    east = _axis_step(grid.easting)
    north = _axis_step(grid.northing)
    if east is None:
        east = north if north is not None else 1.0
    if north is None:
        north = east
    return (
        float(grid.easting[0] - east / 2),
        float(grid.easting[-1] + east / 2),
        float(grid.northing[0] - north / 2),
        float(grid.northing[-1] + north / 2),
    )


def nice_length(target: float) -> float:
    """Largest 1-2-5 value not above ``target`` (for scale bars)."""
    if not (math.isfinite(target) and target > 0):
        raise ValueError(f"target must be a finite positive number, got {target!r}")
    exponent = math.floor(math.log10(target))
    best = 10.0**exponent
    for m in (1, 2, 5):
        if m * 10.0**exponent <= target:
            best = m * 10.0**exponent
    return best


def add_basemap(ax, provider_name: str, crs: str, log: Callable[[str], None]) -> bool:
    """Draw basemap tiles under the axes; ``False`` (and a warning) when that is not possible."""
    try:
        import contextily
        import xyzservices

        if provider_name in BUILTIN_PROVIDERS:
            provider = xyzservices.TileProvider(BUILTIN_PROVIDERS[provider_name])
        else:
            provider = contextily.providers.query_name(provider_name)
    except Exception:  # unknown provider or missing optional dependency
        log("warning: overview: basemap provider not found; overview is drawn without a basemap")
        return False
    if provider.requires_token():
        log("warning: overview: basemap provider needs an API key; overview is drawn without a basemap")
        return False
    try:
        contextily.add_basemap(ax, crs=crs, source=provider, attribution_size=6, zorder=0, timeout=TILE_TIMEOUT_S)
    except Exception as exc:  # no network, blocked tiles, server errors: never fatal
        log(f"warning: overview: basemap download failed ({type(exc).__name__}); overview has no basemap")
        return False
    return True


def stepped_colorbar(fig: Figure, ax, scale: ColorScale, label: str) -> None:
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import BoundaryNorm, ListedColormap

    cmap, norm = scale.mpl()
    if len(scale.bins) >= 3 and scale.bins[0].low is None and scale.bins[-1].high is None:
        colors = list(cmap.colors)
        inner = colors[1:-1]
        cmap = ListedColormap(inner).with_extremes(under=colors[0], over=colors[-1])
        norm = BoundaryNorm(np.arange(len(inner) + 1), len(inner))
        bar = fig.colorbar(
            ScalarMappable(norm=norm, cmap=cmap),
            ax=ax,
            shrink=0.8,
            pad=0.02,
            extend="both",
            ticks=np.arange(len(scale.breaks)),
        )
        bar.set_ticklabels([f"{b:g}" for b in scale.breaks])
    else:
        bar = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), ax=ax, shrink=0.8, pad=0.02)
        bar.set_ticks(np.arange(len(scale.breaks)) + 0.5, labels=[f"{b:g}" for b in scale.breaks])
    bar.set_label(label)


def _scale_bar(ax, west: float, south: float, width: float, height: float) -> None:
    length = nice_length(width / 5)
    x0, y0 = west + 0.05 * width, south + 0.05 * height
    ax.add_patch(Rectangle((x0, y0), length, 0.012 * height, facecolor="black", edgecolor="white", zorder=5))
    ax.text(
        x0 + length / 2,
        y0 + 0.025 * height,
        f"{length:g} m",
        ha="center",
        va="bottom",
        fontsize=8,
        zorder=5,
        bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.8, "pad": 1.5},
    )


def _north_arrow(ax) -> None:
    ax.annotate(
        "N",
        xy=(0.95, 0.95),
        xytext=(0.95, 0.85),
        xycoords="axes fraction",
        ha="center",
        va="center",
        fontsize=10,
        fontweight="bold",
        arrowprops={"facecolor": "black", "edgecolor": "white", "width": 3, "headwidth": 9},
        bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.8, "pad": 1.5},
        zorder=6,
    )


SOURCE_LABELS = {
    "csv": "raw survey values",
    "geotiff": "raw GeoTIFF values",
    "mean": "mean of CSV and GeoTIFF, unsmoothed",
}


def plot_overview(
    path: Path,
    grid: SurveyGrid,
    dose_usv_h: np.ndarray,
    crs: str,
    basemap: str | None,
    log: Callable[[str], None] = print,
    *,
    source_label: str = "raw survey values",
) -> bool:
    """Write a geographic dose overview; returns whether a basemap was drawn."""
    west, east, south, north = grid_extent(grid)
    width, height = east - west, north - south
    pad = PADDING * max(width, height)
    view = (west - pad, east + pad, south - pad, north + pad)

    fig = Figure(figsize=(8.5, 7.5), layout="constrained")
    ax = fig.add_subplot()
    ax.set_xlim(view[0], view[1])
    ax.set_ylim(view[2], view[3])
    ax.set_aspect("equal")
    drawn = False
    if basemap is None:
        log("overview: no basemap configured; overview is drawn without one")
    else:
        drawn = add_basemap(ax, basemap, crs, log)
    if not drawn:
        ax.set_facecolor("#e8e8e8")

    ax.imshow(DOSE_SCALE.rgba(dose_usv_h), origin="lower", extent=(west, east, south, north), zorder=2)
    ax.add_patch(Rectangle((west, south), width, height, fill=False, edgecolor="white", linewidth=1.6, zorder=3))
    ax.add_patch(Rectangle((west, south), width, height, fill=False, edgecolor="black", linewidth=0.6, zorder=3))
    stepped_colorbar(fig, ax, DOSE_SCALE, "H*(10) dose rate [µSv/h]")
    _scale_bar(ax, view[0], view[2], view[1] - view[0], view[3] - view[2])
    _north_arrow(ax)

    lon, lat = to_lonlat_transformer(crs).transform((west + east) / 2, (south + north) / 2)
    ns = "N" if lat >= 0 else "S"
    ew = "E" if lon >= 0 else "W"
    basemap_label = f"basemap {basemap}" if drawn else "no basemap"
    top = float(np.nanmax(dose_usv_h)) if np.isfinite(dose_usv_h).any() else math.nan
    ax.set_title(
        f"H*(10) dose rate, {source_label} (max {top:.3g} µSv/h)\n"
        f"centre {abs(lat):.5f}° {ns}, {abs(lon):.5f}° {ew}; {crs}; {basemap_label}",
        fontsize=10,
    )
    ax.set_xlabel(f"Easting [m] ({crs})")
    ax.set_ylabel(f"Northing [m] ({crs})")
    ax.ticklabel_format(useOffset=False, style="plain")
    ax.tick_params(labelsize=7)
    save_figure(fig, path, DPI, photo=True)
    return drawn


def save_figure(fig: Figure, path: Path, dpi: int, *, photo: bool = False) -> None:
    """Save as an 8-bit palette PNG: about a quarter of the size of a true-colour PNG of a photo basemap.

    ``photo`` selects maximum-coverage quantization for figures over an aerial photo: median cut spends the palette
    on the large flat areas and maps thin light features (paths) under the dose raster to saturated dose colours.
    """
    from PIL import Image

    method = Image.Quantize.MAXCOVERAGE if photo else Image.Quantize.MEDIANCUT
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=dpi)
    buffer.seek(0)
    with Image.open(buffer) as image:
        quantized = image.convert("RGB").quantize(colors=256, method=method, dither=Image.Dither.NONE)
    path.parent.mkdir(parents=True, exist_ok=True)
    quantized.save(path, format="png", optimize=True)
