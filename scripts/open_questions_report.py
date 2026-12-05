"""Build an HTML report that visualizes the open questions about the task 4 dataset.

The report is a diagnostic aid for the team and the mentors, not a pipeline output.
It covers four questions:

1. Central hotspot: high dose rate but almost no extra counts in the spectra.
2. A diagonal band around 375 keV in the north-west corner.
3. The CSV ``H10`` column and the GeoTIFF disagree point by point.
4. The GeoTIFF ``PixelIsArea`` convention implies a half-pixel shift.

Usage::

    python scripts/open_questions_report.py --csv <Hackathon_data.csv> --tif <Complete_dose_map.tif> \
        --out build/open_questions.html

The grid is rebuilt from the coordinates, so the row order of the CSV does not matter. The report is a
diagnostic for the provided dataset: some parts (the north-west band, the row through the Cs-137 hotspots) assume
its layout and are not meant for other datasets.
"""

from __future__ import annotations

import argparse
import html
import json
import logging
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import tifffile

SV_TO_USV = 1e6
CHANNEL_WIDTH_KEV = 3.0
LIVE_TIME_S = 180.0
ISOLINE_LEVELS = [0.5, 1, 2, 5, 10, 100]

CATEGORY = {"central": "var(--series-1)", "cs": "var(--series-2)", "other": "var(--neutral)"}


@dataclass
class Grid:
    """Measurements arranged on a regular grid. Row 0 is the southernmost row."""

    easting: np.ndarray  # (ncols,)
    northing: np.ndarray  # (nrows,)
    dose: np.ndarray  # (nrows, ncols) H*(10) in uSv/h
    spectra: np.ndarray  # (nrows, ncols, nchannels) counts

    @property
    def energy(self) -> np.ndarray:
        return (np.arange(self.spectra.shape[2]) + 0.5) * CHANNEL_WIDTH_KEV

    def window(self, lo_kev: float, hi_kev: float) -> np.ndarray:
        mask = (self.energy >= lo_kev) & (self.energy < hi_kev)
        return self.spectra[:, :, mask].sum(axis=2)


def load_grid(csv_path: Path) -> Grid:
    frame = pd.read_csv(csv_path)
    easting, northing = np.unique(frame["X"]), np.unique(frame["Y"])
    cols, rows = np.searchsorted(easting, frame["X"]), np.searchsorted(northing, frame["Y"])
    channels = frame.filter(regex=r"^ch_\d+$")
    channels = channels[sorted(channels.columns, key=lambda name: int(name[3:]))]  # ch_10 after ch_9
    dose = np.full((len(northing), len(easting)), np.nan)
    dose[rows, cols] = frame["H10"].to_numpy() * SV_TO_USV
    spectra = np.zeros((len(northing), len(easting), channels.shape[1]))
    spectra[rows, cols] = channels.to_numpy()
    if np.isnan(dose).any():
        raise ValueError("CSV does not form a complete regular grid")
    return Grid(easting, northing, dose, spectra)


def load_geotiff(tif_path: Path, grid: Grid) -> tuple[np.ndarray, list[float]]:
    """Return the GeoTIFF on the CSV grid (row 0 south) and its 4x4 model transformation."""
    with tifffile.TiffFile(tif_path) as tif:
        page = tif.pages[0]
        values = page.asarray().astype(float) * SV_TO_USV
        if "ModelTransformationTag" in page.tags:
            transform = [float(v) for v in page.tags["ModelTransformationTag"].value]
        else:
            # Scale plus tiepoint describe a north-up raster: Y decreases with the row index.
            sx, sy = (float(v) for v in page.tags["ModelPixelScaleTag"].value[:2])
            i, j, _, x, y, _ = (float(v) for v in page.tags["ModelTiepointTag"].value[:6])
            transform = [sx, 0, 0, x - i * sx, 0, -sy, 0, y + j * sy, 0, 0, 0, 0, 0, 0, 0, 1]
    scale_x, origin_x, scale_y, origin_y = transform[0], transform[3], transform[5], transform[7]
    rows = np.arange(values.shape[0])
    cols = np.arange(values.shape[1])
    pixel_northing = origin_y + scale_y * rows
    pixel_easting = origin_x + scale_x * cols
    # Reorder so that the raster matches the CSV grid regardless of its storage direction.
    row_order = np.argsort(pixel_northing)
    col_order = np.argsort(pixel_easting)
    aligned = values[row_order][:, col_order]
    if aligned.shape != grid.dose.shape:
        raise ValueError("GeoTIFF and CSV grids differ in size")
    return aligned, transform


def box_mean(values: np.ndarray, size: int) -> np.ndarray:
    pad = size // 2
    padded = np.pad(values, pad, mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded, (size, size))
    return windows.mean(axis=(2, 3))


def radial_profile(values: np.ndarray, center: tuple[int, int], max_r: int, north_only: bool = False) -> np.ndarray:
    """Mean of ``values`` in 1 m rings. ``north_only`` keeps the half-ring away from the southern hotspots."""
    rows, cols = np.indices(values.shape)
    dist = np.hypot(rows - center[0], cols - center[1])
    keep = rows >= center[0] if north_only else np.ones_like(dist, dtype=bool)
    return np.array([values[keep & (dist >= r - 0.5) & (dist < r + 0.5)].mean() for r in range(max_r + 1)])


def iou(a: np.ndarray, b: np.ndarray) -> float:
    union = (a | b).sum()
    return float((a & b).sum() / union) if union else float("nan")


# ---------------------------------------------------------------------------
# Small SVG toolkit
# ---------------------------------------------------------------------------


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def fmt(value: float, digits: int = 3) -> str:
    if not math.isfinite(value):
        return "n/a"
    if value == 0:
        return "0"
    if float(value).is_integer() and abs(value) >= 1:
        return f"{int(value):,}".replace(",", " ")
    magnitude = math.floor(math.log10(abs(value)))
    decimals = max(0, digits - 1 - magnitude)
    return f"{value:,.{decimals}f}".replace(",", " ")


class Axes:
    """A plot area with linear or log scales on both axes."""

    def __init__(self, width, height, xdom, ydom, xlog=False, ylog=False, margin=(16, 16, 44, 64)):
        self.width, self.height = width, height
        self.top, self.right, self.bottom, self.left = margin
        self.xdom, self.ydom, self.xlog, self.ylog = xdom, ydom, xlog, ylog
        self.parts: list[str] = []

    def _t(self, value, dom, log):
        if log:
            # Non-positive values have no place on a log axis; they are drawn at its lower edge.
            lo, hi = (math.log10(d) for d in dom)
            v = math.log10(value) if value > 0 else lo
        else:
            (lo, hi), v = dom, value
        return (v - lo) / (hi - lo) if hi != lo else 0.5

    def x(self, value):
        return self.left + self._t(value, self.xdom, self.xlog) * (self.width - self.left - self.right)

    def y(self, value):
        return self.height - self.bottom - self._t(value, self.ydom, self.ylog) * (self.height - self.top - self.bottom)

    def frame(self, xticks, yticks, xlabel, ylabel, xfmt=fmt, yfmt=fmt):
        x0, x1 = self.left, self.width - self.right
        y0, y1 = self.height - self.bottom, self.top
        out = []
        yticks = [t for t in yticks if min(self.ydom) <= t <= max(self.ydom)]
        xticks = [t for t in xticks if min(self.xdom) <= t <= max(self.xdom)]
        for t in yticks:
            yy = self.y(t)
            out.append(f'<line class="grid" x1="{x0}" x2="{x1}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
            out.append(f'<text class="tick" x="{x0 - 6}" y="{yy + 4:.1f}" text-anchor="end">{yfmt(t)}</text>')
        for t in xticks:
            xx = self.x(t)
            out.append(f'<line class="grid" x1="{xx:.1f}" x2="{xx:.1f}" y1="{y0}" y2="{y1}"/>')
            out.append(f'<text class="tick" x="{xx:.1f}" y="{y0 + 16}" text-anchor="middle">{xfmt(t)}</text>')
        out.append(f'<line class="axis" x1="{x0}" x2="{x1}" y1="{y0}" y2="{y0}"/>')
        out.append(
            f'<text class="axis-title" x="{(x0 + x1) / 2}" y="{self.height - 8}" text-anchor="middle">'
            f"{esc(xlabel)}</text>"
        )
        out.append(
            f'<text class="axis-title" transform="translate(14 {(y0 + y1) / 2}) rotate(-90)" '
            f'text-anchor="middle">{esc(ylabel)}</text>'
        )
        self.parts[:0] = out

    def line(self, xs, ys, color, dashed=False, tips=None):
        pts = " ".join(f"{self.x(a):.1f},{self.y(b):.1f}" for a, b in zip(xs, ys, strict=True))
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        self.parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="2"{dash} points="{pts}"/>')
        if tips:
            for a, b, tip in zip(xs, ys, tips, strict=True):
                self.parts.append(
                    f'<circle class="hit" cx="{self.x(a):.1f}" cy="{self.y(b):.1f}" r="7">'
                    f"<title>{esc(tip)}</title></circle>"
                )

    def svg(self, label: str) -> str:
        body = "".join(self.parts)
        return (
            f'<svg viewBox="0 0 {self.width} {self.height}" role="img" aria-label="{esc(label)}" '
            f'class="chart">{body}</svg>'
        )


def legend(items: list[tuple[str, str]], dashed: set[str] | None = None) -> str:
    dashed = dashed or set()
    spans = []
    for name, color in items:
        style = "border-top-style:dashed;" if name in dashed else ""
        spans.append(f'<span class="key"><i style="border-color:{color};{style}"></i>{esc(name)}</span>')
    return f'<div class="legend">{"".join(spans)}</div>'


def heatmap(grid_id: str, values: np.ndarray, bins: list[float], palette: str, label: str, cell: int = 3) -> str:
    """Quantized heatmap. Row 0 (south) is drawn at the bottom; hover is handled by page script."""
    nrows, ncols = values.shape
    classes = np.digitize(values, bins)
    rects = []
    for r in range(nrows):
        y = (nrows - 1 - r) * cell
        c = 0
        while c < ncols:
            k = classes[r, c]
            run = 1
            while c + run < ncols and classes[r, c + run] == k:
                run += 1
            rects.append(f'<rect class="{palette}{k}" x="{c * cell}" y="{y}" width="{run * cell}" height="{cell}"/>')
            c += run
    w, h = ncols * cell, nrows * cell
    return (
        f'<svg viewBox="0 0 {w} {h}" class="heat" data-grid="{grid_id}" data-cell="{cell}" '
        f'role="img" aria-label="{esc(label)}" shape-rendering="crispEdges">{"".join(rects)}'
        f'<rect class="heat-cursor" width="{cell}" height="{cell}" visibility="hidden"/></svg>'
    )


def bin_legend(bins: list[float], palette: str, unit: str) -> str:
    labels = [f"< {fmt(bins[0])}"]
    labels += [f"{fmt(a)} to {fmt(b)}" for a, b in zip(bins[:-1], bins[1:], strict=True)]
    labels += [f"≥ {fmt(bins[-1])}"]
    swatches = "".join(
        f'<span class="bin"><i class="sw {palette}{k}"></i>{esc(t)}</span>' for k, t in enumerate(labels)
    )
    return f'<div class="bins"><span class="unit">{esc(unit)}</span>{swatches}</div>'


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------


def section_central(grid: Grid, data: dict) -> str:
    dose = grid.dose
    rate = grid.spectra.sum(axis=2) / LIVE_TIME_S
    center = np.unravel_index(np.argmax(dose), dose.shape)
    data["dose"] = np.round(dose, 3).tolist()
    data["rate"] = np.round(rate, 1).tolist()

    # Two maps side by side with the same layout but their own scales.
    dose_bins = [0.2, 0.3, 0.5, 1, 2, 5, 10, 20]
    rate_bins = [300, 350, 400, 600, 1000, 2000, 5000, 10000]
    maps = (
        '<div class="pair">'
        f"<figure><figcaption>Dose rate H*(10)</figcaption>"
        f"{heatmap('dose', dose, dose_bins, 's', 'Dose rate map')}{bin_legend(dose_bins, 's', 'µSv/h')}</figure>"
        f"<figure><figcaption>Total count rate, all channels</figcaption>"
        f"{heatmap('rate', rate, rate_bins, 's', 'Count rate map')}{bin_legend(rate_bins, 's', 'cps')}</figure>"
        "</div>"
    )

    # Scatter: count rate against dose rate for every grid point.
    rows, cols = np.indices(dose.shape)
    cs_sites = find_cs_hotspots(grid)
    dist_central = np.hypot(rows - center[0], cols - center[1])
    dist_cs = np.min([np.hypot(rows - r, cols - c) for r, c in cs_sites], axis=0)
    category = np.where(dist_central <= 6, "central", np.where(dist_cs <= 8, "cs", "other"))
    ax = Axes(640, 360, (0.1, 60), (250, 30000), xlog=True, ylog=True)
    ax.frame(
        [0.1, 0.3, 1, 3, 10, 30],
        [300, 1000, 3000, 10000, 30000],
        "Dose rate H*(10) [µSv/h], log scale",
        "Count rate [cps], log scale",
    )
    # Background points carry no tooltip, so draw them as one path of round dots to keep the page small.
    dots = "".join(
        f"M{ax.x(dose[r, c]):.1f} {ax.y(rate[r, c]):.1f}h0"
        for r, c in zip(*np.nonzero(category == "other"), strict=True)
    )
    ax.parts.append(f'<path d="{dots}" stroke="{CATEGORY["other"]}" stroke-width="5" stroke-linecap="round"/>')
    for cat in ("cs", "central"):
        for r, c in zip(*np.nonzero(category == cat), strict=True):
            tip = f"E {grid.easting[c]:.1f}, N {grid.northing[r]:.1f}: {fmt(dose[r, c])} µSv/h, {fmt(rate[r, c])} cps"
            ax.parts.append(
                f'<circle class="dot" cx="{ax.x(dose[r, c]):.1f}" cy="{ax.y(rate[r, c]):.1f}" r="2.6" '
                f'fill="{CATEGORY[cat]}"><title>{esc(tip)}</title></circle>'
            )
    ax.parts.append(
        f'<text class="note" x="{ax.x(0.12):.0f}" y="{ax.y(15000):.0f}">Cs-137 hotspots: '
        "count rate grows with dose</text>"
    )
    ax.parts.append(
        f'<text class="note" x="{ax.width - ax.right}" y="{ax.y(470):.0f}" text-anchor="end">'
        "Central hotspot: dose grows, "
        "count rate stays flat</text>"
    )
    scatter = ax.svg("Count rate against dose rate") + legend(
        [
            ("Central hotspot, within 6 m", CATEGORY["central"]),
            ("Cs-137 hotspots, within 8 m", CATEGORY["cs"]),
            ("Rest of the site", CATEGORY["other"]),
        ]
    )

    # Radial profiles indexed to a common base: excess over the site background, 1 at the centre.
    quiet = dose <= np.quantile(dose, 0.2)
    background = {"dose": float(np.median(dose[quiet])), "rate": float(np.median(rate[quiet]))}

    def indexed(values, key, site, north_only):
        prof = radial_profile(values, site, 15, north_only)
        peak = prof[0] - background[key]
        return ((prof - background[key]) / peak if peak else np.zeros_like(prof)), prof

    multiples = []
    sites = (("Central hotspot (north half-ring)", center, True), ("South-west Cs-137 hotspot", cs_sites[0], False))
    for title, site, north_only in sites:
        dose_idx, dose_raw = indexed(dose, "dose", site, north_only)
        rate_idx, rate_raw = indexed(rate, "rate", site, north_only)
        radii = list(range(16))
        sub = Axes(320, 240, (0, 15), (-0.1, 1.05), margin=(12, 12, 44, 48))
        sub.frame([0, 5, 10, 15], [0, 0.5, 1], "Distance from the hotspot [m]", "Excess, 1 = centre")
        sub.line(
            radii,
            dose_idx,
            "var(--series-1)",
            tips=[f"{r} m: {fmt(v)} µSv/h" for r, v in zip(radii, dose_raw, strict=True)],
        )
        sub.line(
            radii,
            rate_idx,
            "var(--series-2)",
            tips=[f"{r} m: {fmt(v)} cps" for r, v in zip(radii, rate_raw, strict=True)],
        )
        ratio = (dose_raw[0] - background["dose"], rate_raw[0] - background["rate"])
        multiples.append(
            f"<figure><figcaption>{esc(title)}</figcaption>{sub.svg(title + ' radial profile')}"
            f'<p class="caption">Excess at the centre: {fmt(ratio[0])} µSv/h and {fmt(ratio[1])} cps, '
            f"so {fmt(ratio[1] / ratio[0]) if ratio[0] else 'n/a'} cps per µSv/h.</p></figure>"
        )
    profiles = (
        '<div class="pair">'
        + "".join(multiples)
        + "</div>"
        + legend([("Dose rate", "var(--series-1)"), ("Count rate", "var(--series-2)")])
    )

    return f"""
<section id="q1">
  <h2><span class="num">1</span>Central hotspot: high dose, almost no extra counts</h2>
  <p>Everywhere else on the site, more dose means proportionally more detected photons. The central
  hotspot breaks that rule: it is the strongest dose peak, yet the count rate barely rises above
  background. In the count rate map it is nearly invisible.</p>
  {maps}
  <h3>Every grid point: count rate against dose rate</h3>
  {scatter}
  <h3>How fast each signal falls off with distance</h3>
  <p>Both curves show the excess over the site background (median of the quietest 20 % of points), scaled to
  1 at the centre. The central profile uses only the northern half-ring so the Cs-137 hotspots to the south do
  not leak in. Around the Cs-137
  hotspot dose and count rate fall together. Around the central hotspot the dose collapses within a few
  metres while the small count rate excess decays slowly. That is not what a single physical source does.</p>
  {profiles}
  <p class="why"><b>Why it matters:</b> the Level 3 Co-60 map is built from counts, so it will show a weak,
  noisy blob where the dose map shows the dominant hotspot. We need to know whether this is intended
  (for example a heavily shielded source or a deliberate test) or a simulation artifact.</p>
</section>"""


def find_cs_hotspots(grid: Grid) -> list[tuple[int, int]]:
    """Return the two strongest local maxima of the Cs-137 window, strongest first."""
    cs = box_mean(grid.window(610, 720), 3)
    found = []
    work = cs.copy()
    rows, cols = np.indices(cs.shape)
    for _ in range(2):
        r, c = np.unravel_index(np.argmax(work), work.shape)
        found.append((int(r), int(c)))
        work[np.hypot(rows - r, cols - c) < 10] = -np.inf
    found.sort(key=lambda rc: rc[1])  # west first
    return found


def section_band(grid: Grid, data: dict) -> str:
    band = grid.window(340, 440)
    lower = grid.window(250, 330)
    upper = grid.window(450, 560)
    total = grid.spectra.sum(axis=2)
    # Predict the band from its neighbouring windows; what is left over is local excess.
    design = np.stack([np.ones(band.size), lower.ravel(), upper.ravel(), total.ravel()], axis=1)
    coef, *_ = np.linalg.lstsq(design, band.ravel(), rcond=None)
    residual = band - (design @ coef).reshape(band.shape)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.where(band > 0, residual / np.sqrt(6 * band), 0.0)  # counts are 6 x Poisson, see docs/dataset.md
    z_smooth = box_mean(z, 3) * 3  # mean of 9 independent z-scores, rescaled to unit variance
    data["band"] = np.round(z_smooth, 2).tolist()
    zbins = [-6, -4.5, -3, -1.5, 1.5, 3, 4.5, 6]
    heat = (
        f"<figure><figcaption>Unexplained counts in the 340 to 440 keV window, 3 × 3 m average</figcaption>"
        f"{heatmap('band', z_smooth, zbins, 'd', 'Band excess map', cell=4)}"
        f"{bin_legend(zbins, 'd', 'excess in σ')}</figure>"
    )

    diag = np.add.outer(np.arange(band.shape[0]), np.arange(band.shape[1]))
    rows, cols = np.indices(band.shape)
    north_west = (cols <= 35) & (rows >= 60)
    with np.errstate(divide="ignore", invalid="ignore"):
        fraction = np.where(total > 0, band / total * 100, np.nan)
    steps = list(range(84, 113))
    means = [fraction[north_west & (diag == s)].mean() for s in steps]
    ax = Axes(640, 260, (84, 112), (5.4, 6.2), margin=(12, 16, 44, 56))
    ax.frame(
        [85, 90, 95, 100, 105, 110],
        [5.4, 5.6, 5.8, 6.0, 6.2],
        "Diagonal index (column + row), north-west corner only",
        "340 to 440 keV share [%]",
    )
    x0, x1 = ax.x(96.5), ax.x(99.5)
    ax.parts.append(
        f'<rect class="band-hl" x="{x0:.1f}" y="{ax.top}" width="{x1 - x0:.1f}" '
        f'height="{ax.height - ax.top - ax.bottom}"/>'
    )
    ax.line(steps, means, "var(--series-1)", tips=[f"index {s}: {fmt(m)} %" for s, m in zip(steps, means, strict=True)])
    profile = ax.svg("Band share across the diagonal")

    on = north_west & (diag >= 97) & (diag <= 99)
    off = north_west & (((diag >= 90) & (diag <= 94)) | ((diag >= 102) & (diag <= 106)))
    excess = grid.spectra[on].mean(axis=0) - grid.spectra[off].mean(axis=0)
    energy = grid.energy
    width = 5  # channels per bin, 15 keV
    keep = np.nonzero((energy >= 99) & (energy < 714))[0]
    keep = keep[: len(keep) // width * width]  # whole 15 keV bins, also for spectra that end early
    e_bins = energy[keep].reshape(-1, width).mean(axis=1)
    c_bins = excess[keep].reshape(-1, width).sum(axis=1)
    sp = Axes(640, 280, (100, 720), (-40, 100), margin=(26, 16, 44, 56))
    sp.frame([100, 200, 300, 400, 500, 600, 700], [-40, 0, 40, 80], "Energy [keV]", "Excess counts per 15 keV")
    markers = [
        (122.1, "Co-57"),
        (136.5, ""),
        (296.0, "Ir-192"),
        (308.5, ""),
        (316.5, ""),
        (468.1, "Ir-192"),
        (661.7, "Cs-137"),
    ]
    for e, name in markers:
        sp.parts.append(
            f'<line class="marker" x1="{sp.x(e):.1f}" x2="{sp.x(e):.1f}" y1="{sp.top}" y2="{sp.height - sp.bottom}"/>'
        )
        if name:
            sp.parts.append(f'<text class="marker-label" x="{sp.x(e) + 3:.1f}" y="{sp.top - 8}">{name}</text>')
    zero = sp.y(0)
    bw = sp.x(115) - sp.x(100) - 2
    for e, c in zip(e_bins, c_bins, strict=True):
        top = sp.y(max(c, 0))
        hgt = abs(sp.y(c) - zero)
        sp.parts.append(
            f'<rect fill="var(--series-1)" x="{sp.x(e) - bw / 2:.1f}" y="{top:.1f}" width="{bw:.1f}" '
            f'height="{max(hgt, 0.5):.1f}" rx="1.5"><title>{fmt(e)} keV: {fmt(c)} counts</title></rect>'
        )
    sp.parts.append(f'<line class="axis" x1="{sp.left}" x2="{sp.width - sp.right}" y1="{zero:.1f}" y2="{zero:.1f}"/>')
    spectrum = sp.svg("Excess spectrum of the band")

    return f"""
<section id="q2">
  <h2><span class="num">2</span>A diagonal band around 375 keV in the north-west corner</h2>
  <p>Each grid point's 340 to 440 keV counts were predicted from its neighbouring energy windows. The map
  shows what is left over, in standard deviations. The broad pattern (blue around the central hotspot, red
  in the north) is only this simple model not fitting every source spectrum equally well. The sharp feature is
  the straight red line running about 35 m into the site from the north-west corner.</p>
  {heat}
  <h3>Across the line: share of counts in 340 to 440 keV</h3>
  <p>Grid points are grouped by column + row, which runs perpendicular to the line. The shaded strip
  (97 to 99) is the line itself.</p>
  {profile}
  <h3>What the line adds to the spectrum</h3>
  <p>Mean spectrum on the line minus the mean of strips 3 to 7 m to either side. Grey lines mark the
  candidate peaks.</p>
  {spectrum}
  <p class="why"><b>Why it matters:</b> the excess peaks near 375 keV, between the Ir-192 lines, and there is
  nothing at 296 to 317 keV or at 468 keV. No candidate nuclide explains it, and it does not show in the dose
  rate. If we ignore it we must say why; if it is a real source the hidden dataset may contain more of
  them.</p>
</section>"""


def section_sources(grid: Grid, tif: np.ndarray, data: dict) -> str:
    csv = grid.dose
    with np.errstate(divide="ignore", invalid="ignore"):
        rel = np.where(csv != 0, (tif / csv - 1) * 100, np.nan)
    finite = rel[np.isfinite(rel)]
    # 3 % bins aligned to -21 %, widened so no point (such as a +30.5 % outlier) falls outside.
    lo = -21 + 3 * math.floor((finite.min(initial=-21) + 21) / 3)
    hi = -21 + 3 * math.ceil((finite.max(initial=30) + 21) / 3)
    edges = np.arange(lo, hi + 1, 3)
    counts, _ = np.histogram(finite, bins=edges)
    ax = Axes(640, 260, (edges[0], edges[-1]), (0, max(counts.max(), 1) * 1.1), margin=(12, 16, 44, 56))
    ax.frame(list(range(-20, 31, 10)), [0, 1000, 2000, 3000], "GeoTIFF relative to CSV [%]", "Grid points")
    bw = ax.x(edges[1]) - ax.x(edges[0]) - 2
    for lo, n in zip(edges[:-1], counts, strict=True):
        ax.parts.append(
            f'<rect fill="var(--series-1)" x="{ax.x(lo) + 1:.1f}" y="{ax.y(n):.1f}" width="{bw:.1f}" '
            f'height="{ax.y(0) - ax.y(n):.1f}" rx="2"><title>{lo} to {lo + 3} %: {n} points'
            "</title></rect>"
        )
    hist = ax.svg("Relative difference histogram")

    cs_sites = find_cs_hotspots(grid)
    row = int(round(np.mean([r for r, _ in cs_sites])))
    cols = list(range(20, 81))
    pr = Axes(640, 280, (cols[0], cols[-1]), (0, 12), margin=(12, 16, 44, 56))
    pr.frame(
        [20, 30, 40, 50, 60, 70, 80],
        [0, 2, 4, 6, 8, 10, 12],
        f"Grid column along the row through both Cs-137 hotspots (row {row})",
        "H*(10) [µSv/h]",
    )
    pr.parts.append(
        f'<line class="threshold" x1="{pr.left}" x2="{pr.width - pr.right}" '
        f'y1="{pr.y(10):.1f}" y2="{pr.y(10):.1f}"/>'
        f'<text class="note" x="{pr.left + 6}" y="{pr.y(10) - 6:.1f}">10 µSv/h isoline</text>'
    )
    pr.line(
        cols,
        [csv[row, c] for c in cols],
        "var(--series-1)",
        tips=[f"col {c}: CSV {fmt(csv[row, c])} µSv/h" for c in cols],
    )
    pr.line(
        cols,
        [tif[row, c] for c in cols],
        "var(--series-2)",
        tips=[f"col {c}: GeoTIFF {fmt(tif[row, c])} µSv/h" for c in cols],
    )
    profile = pr.svg("Dose profile through Cs-137 hotspots") + legend(
        [("CSV H10", "var(--series-1)"), ("GeoTIFF", "var(--series-2)")]
    )

    peaks = []
    rows_i, cols_i = np.indices(csv.shape)
    for r, c in cs_sites:
        near = np.hypot(rows_i - r, cols_i - c) <= 6
        peaks.append((csv[near].max(), tif[near].max()))

    body = []
    for level in ISOLINE_LEVELS:
        a, b = csv >= level, tif >= level
        score = iou(a, b)
        body.append(
            f"<tr><td>{fmt(level)}</td><td>{a.sum()}</td><td>{b.sum()}</td>"
            f"<td>{'n/a' if math.isnan(score) else f'{score:.3f}'}</td></tr>"
        )
    table = (
        "<table><thead><tr><th>Level [µSv/h]</th><th>Points, CSV</th><th>Points, GeoTIFF</th>"
        f"<th>IoU CSV vs GeoTIFF</th></tr></thead><tbody>{''.join(body)}</tbody></table>"
    )

    spread, low, high = (fmt(f(finite)) if finite.size else "n/a" for f in (np.std, np.min, np.max))
    peak_text = "; ".join(f"{fmt(a)} (CSV) vs {fmt(b)} (GeoTIFF)" for a, b in peaks)
    return f"""
<section id="q3">
  <h2><span class="num">3</span>CSV and GeoTIFF are two noisy copies of the same field</h2>
  <p>Both files describe the same dose rate, but each carries its own random noise. Point by point they differ
  by about {spread} % (one standard deviation), and by up to {low} % and +{high} %.
  Neither is a smoothed version of the other.</p>
  {hist}
  <h3>Where the choice changes the answer: the 10 µSv/h level</h3>
  <p>Both Cs-137 hotspots peak just below 10 µSv/h: {peak_text}. A different noise draw, or a hidden dataset
  with slightly stronger sources, can add or remove two whole isoline islands.</p>
  {profile}
  <h3>Isoline areas from each source</h3>
  <div class="table-wrap">{table}</div>
  <p class="why"><b>Why it matters:</b> Level 1 is scored by IoU against the true isolines. Even our two inputs,
  which share the same underlying field, only reach an IoU of 0.91 to 0.96 with each other purely because of
  noise. We should ask which field the
  reference isolines come from (CSV, GeoTIFF, or the noise-free model) and whether light smoothing is
  expected.</p>
</section>"""


def section_pixels(grid: Grid, tif: np.ndarray, transform: list[float]) -> str:
    # Shift every mask half a pixel diagonally by upsampling 2x and moving one subpixel.
    rows = []
    for level in ISOLINE_LEVELS[:-1]:
        # One spare row and column on the north and east edges keep pixels that move off the grid.
        mask = np.pad(np.kron(tif >= level, np.ones((2, 2), dtype=bool)), ((0, 1), (0, 1)))
        shifted = np.zeros_like(mask)
        shifted[1:, 1:] = mask[:-1, :-1]
        score = iou(mask, shifted)
        rows.append(
            f"<tr><td>{fmt(level)}</td><td>{int((tif >= level).sum())}</td>"
            f"<td>{'n/a' if math.isnan(score) else f'{score:.3f}'}</td></tr>"
        )
    table = (
        "<table><thead><tr><th>Level [µSv/h]</th><th>Pixels</th><th>IoU after a 0.5 m diagonal shift</th>"
        f"</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )

    # Schematic: 3 x 3 pixels. Dots are CSV points; crosses are pixel centres under PixelIsArea.
    s, pad = 80, 50
    parts = []
    for r in range(3):
        for c in range(3):
            parts.append(f'<rect class="px" x="{pad + c * s}" y="{pad + (2 - r) * s}" width="{s}" height="{s}"/>')
    for r in range(3):
        for c in range(3):
            cx, cy = pad + c * s, pad + (3 - r) * s
            parts.append(f'<circle cx="{cx}" cy="{cy}" r="6" fill="var(--series-1)" class="dot"/>')
            mx, my = cx + s / 2, cy - s / 2
            parts.append(
                f'<path d="M{mx - 6} {my - 6}L{mx + 6} {my + 6}M{mx - 6} {my + 6}L{mx + 6} {my - 6}" '
                'stroke="var(--series-2)" stroke-width="2.5"/>'
            )
    ox, oy = pad, pad + 3 * s
    parts.append(f'<path class="arrow" d="M{ox} {oy}L{ox + s / 2 - 8} {oy - s / 2 + 8}"/>')
    parts.append(
        f'<text class="note" x="{ox + 8}" y="{oy + 22}">origin from ModelTransformationTag = first CSV point</text>'
    )
    parts.append(f'<text class="tick" x="{pad + 3 * s + 10}" y="{pad + 3 * s}">south</text>')
    parts.append(f'<text class="tick" x="{pad + 3 * s + 10}" y="{pad + 12}">north</text>')
    schematic = (
        f'<svg viewBox="0 0 {pad * 2 + 3 * s + 300} {pad * 2 + 3 * s}" class="chart" role="img" '
        f'aria-label="Pixel convention schematic">{"".join(parts)}</svg>'
        + legend(
            [
                ("CSV measurement point", "var(--series-1)"),
                ("Pixel centre if PixelIsArea is taken literally", "var(--series-2)"),
            ]
        )
    )

    origin = f"E {transform[3]:.4f}, N {transform[7]:.4f}"
    if transform[5] > 0:
        orientation = "south-up (positive Y scale), so tools that ignore the transformation draw it upside down"
    else:
        orientation = "north-up (negative Y scale), the usual GeoTIFF layout"
    first = f"E {grid.easting[0]:.4f}, N {grid.northing[0]:.4f}"
    return f"""
<section id="q4">
  <h2><span class="num">4</span>Half-pixel ambiguity in the GeoTIFF</h2>
  <p>The GeoTIFF says <code>PixelIsArea</code>: each value covers a 1 × 1 m square, and the transformation origin
  is that square's corner. But the origin ({origin}) is exactly the first CSV point ({first}). Read literally,
  every pixel centre sits 0.5 m east and 0.5 m north of the point it was measured at. The raster is also stored
  {orientation}.</p>
  {schematic}
  <h3>How much a 0.5 m shift costs in IoU</h3>
  <div class="table-wrap">{table}</div>
  <p class="why"><b>Why it matters:</b> the loss is small for the large 1 µSv/h region but grows for the small
  high-dose islands. Since the CSV gives point coordinates, our plan is to treat values as point samples at the
  CSV coordinates and write our own outputs with a consistent convention. We should confirm that the reference
  isolines use the same convention.</p>
</section>"""


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

STYLE = """
:root{color-scheme:light;--bg:#f9f9f9;--surface:#fff;--ink:#191919;--ink2:#666;--grid:#e7e7e7;--axis:#c2c2c2;
--border:rgba(11,11,11,.10);--series-1:#257de0;--series-2:#f47230;--neutral:#c9c9c9;--hl:rgba(37,125,224,.10);
--s0:#cce3fd;--s1:#b6d5f8;--s2:#9dc8f7;--s3:#6aabf1;--s4:#338ced;--s5:#2370cd;--s6:#1757ac;--s7:#0f4a96;--s8:#0e3d7e;
--d0:#0e3d7e;--d1:#2370cd;--d2:#6aabf1;--d3:#b6d5f8;--d4:#efefef;--d5:#f6b3b3;--d6:#ee7f80;--d7:#ec4647;--d8:#a92a2b}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;--bg:#0b0b0b;--surface:#191919;
--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--axis:#474747;--border:rgba(255,255,255,.10);--series-1:#338ced;
--series-2:#e76624;--neutral:#4a4a4a;--hl:rgba(51,140,237,.16);
--s0:#13243b;--s1:#16335a;--s2:#1a4479;--s3:#1d5698;--s4:#2370cd;--s5:#338ced;--s6:#6aabf1;--s7:#9dc8f7;--s8:#cce3fd;
--d0:#9dc8f7;--d1:#519ced;--d2:#2370cd;--d3:#1b4a85;--d4:#383838;--d5:#7a2a2b;--d6:#b93a3b;--d7:#eb6263;--d8:#f6a5a5}}
:root[data-theme="dark"]{color-scheme:dark;--bg:#0b0b0b;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;
--grid:#303030;--axis:#474747;--border:rgba(255,255,255,.10);--series-1:#338ced;--series-2:#e76624;--neutral:#4a4a4a;
--hl:rgba(51,140,237,.16);
--s0:#13243b;--s1:#16335a;--s2:#1a4479;--s3:#1d5698;--s4:#2370cd;--s5:#338ced;--s6:#6aabf1;--s7:#9dc8f7;--s8:#cce3fd;
--d0:#9dc8f7;--d1:#519ced;--d2:#2370cd;--d3:#1b4a85;--d4:#383838;--d5:#7a2a2b;--d6:#b93a3b;--d7:#eb6263;--d8:#f6a5a5}
body{background:var(--bg);color:var(--ink);font:14px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;margin:0}
main{max-width:980px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:18px;margin:0 0 8px;display:flex;gap:10px;align-items:center}
h3{font-size:14px;margin:20px 0 6px;color:var(--ink)}
.num{display:inline-grid;place-items:center;width:26px;height:26px;border-radius:50%;background:var(--series-1);
color:#fff;font-size:13px;flex:none}
.lede{color:var(--ink2);margin:0 0 20px}
nav{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:20px}
nav a{color:var(--ink);text-decoration:none;border:1px solid var(--border);border-radius:999px;padding:4px 12px;
background:var(--surface)}
section{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:20px;margin:0 0 20px}
p{margin:6px 0;max-width:72ch}.why{border-left:3px solid var(--series-1);padding-left:10px;margin-top:16px}
.caption{color:var(--ink2);font-size:12px}
figure{margin:0}figcaption{font-weight:600;margin-bottom:6px}
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:20px;margin:12px 0}
svg.chart{width:100%;height:auto;display:block;overflow:visible}
svg.heat{width:100%;max-width:404px;height:auto;display:block;border:1px solid var(--border);cursor:crosshair}
.grid{stroke:var(--grid);stroke-width:1}.axis{stroke:var(--axis);stroke-width:1}
.tick{fill:var(--ink2);font-size:11px;font-variant-numeric:tabular-nums}
.axis-title{fill:var(--ink2);font-size:12px}.note{fill:var(--ink2);font-size:11px}
.dot{stroke:var(--surface);stroke-width:1}
.hit{fill:transparent}.hit:hover{fill:var(--hl)}
.band-hl{fill:var(--hl)}.marker{stroke:var(--axis);stroke-dasharray:3 3}
.marker-label{fill:var(--ink2);font-size:11px}
.threshold{stroke:var(--ink2);stroke-width:1.5;stroke-dasharray:6 4}
.px{fill:none;stroke:var(--axis);stroke-width:1.5}.arrow{stroke:var(--ink2);stroke-width:1.5;fill:none}
.heat-cursor{fill:none;stroke:var(--ink);stroke-width:1}
.legend,.bins{display:flex;flex-wrap:wrap;gap:6px 16px;margin:8px 0;color:var(--ink2);font-size:12px}
.key{display:inline-flex;align-items:center;gap:6px}.key i{display:inline-block;width:16px;border-top:3px solid}
.bin{display:inline-flex;align-items:center;gap:4px}.unit{font-weight:600}
.sw{display:inline-block;width:12px;height:12px;border-radius:3px}
.table-wrap{overflow-x:auto}table{border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:13px}
th,td{padding:4px 12px;border-bottom:1px solid var(--grid);text-align:right}th{color:var(--ink2);font-weight:600}
code{font-size:12px;background:var(--bg);padding:1px 4px;border-radius:4px}
#tip{position:fixed;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--border);
border-radius:8px;padding:6px 8px;font-size:12px;box-shadow:0 4px 16px rgba(0,0,0,.15)}
"""

SCRIPT = """
const tip = document.getElementById('tip');
const units = {dose: ['Dose rate', 'µSv/h'], rate: ['Count rate', 'cps'], band: ['Band excess', 'σ']};
document.querySelectorAll('svg.heat').forEach(svg => {
  const key = svg.dataset.grid, cell = +svg.dataset.cell, grid = DATA[key];
  const nrows = grid.length, ncols = nrows ? grid[0].length : 0, cursor = svg.querySelector('.heat-cursor');
  svg.addEventListener('mousemove', ev => {
    const box = svg.getBoundingClientRect(), scale = box.width / (ncols * cell);
    const col = Math.floor((ev.clientX - box.left) / scale / cell);
    const top = Math.floor((ev.clientY - box.top) / scale / cell);
    if (col < 0 || col >= ncols || top < 0 || top >= nrows) return;
    const row = nrows - 1 - top;
    cursor.setAttribute('x', col * cell); cursor.setAttribute('y', top * cell);
    cursor.setAttribute('visibility', 'visible');
    const [name, unit] = units[key];
    tip.textContent = `${name}: ${grid[row][col]} ${unit} (column ${col}, row ${row} from south)`;
    tip.hidden = false;
    tip.style.left = Math.min(ev.clientX + 14, innerWidth - tip.offsetWidth - 8) + 'px';
    tip.style.top = (ev.clientY + 14) + 'px';
  });
  svg.addEventListener('mouseleave', () => { tip.hidden = true; cursor.setAttribute('visibility', 'hidden'); });
});
"""

SEQ_CLASSES = "".join(f".s{k}{{fill:var(--s{k});background:var(--s{k})}}" for k in range(9))
DIV_CLASSES = "".join(f".d{k}{{fill:var(--d{k});background:var(--d{k})}}" for k in range(9))


def build_report(csv_path: Path, tif_path: Path) -> str:
    grid = load_grid(csv_path)
    tif, transform = load_geotiff(tif_path, grid)
    data: dict = {}
    sections = [
        section_central(grid, data),
        section_band(grid, data),
        section_sources(grid, tif, data),
        section_pixels(grid, tif, transform),
    ]
    nav = "".join(
        f'<a href="#q{i}">{i}. {t}</a>'
        for i, t in enumerate(["Central hotspot", "375 keV band", "CSV vs GeoTIFF", "Half-pixel shift"], start=1)
    )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Dataset Open Questions</title>
<style>{STYLE}{SEQ_CLASSES}{DIV_CLASSES}</style></head><body><main>
<h1>Task 4 dataset: open questions</h1>
<p class="lede">{grid.dose.shape[1]} × {grid.dose.shape[0]} grid points, EPSG:3045. Maps are drawn north up,
one cell per grid point; hover a map or a mark for values.</p>
<nav>{nav}</nav>{"".join(sections)}</main><div id="tip" hidden></div>
<script>const DATA = {json.dumps(data, separators=(",", ":"))};{SCRIPT}</script></body></html>"""


class SafeArgumentParser(argparse.ArgumentParser):
    """Reports invalid arguments without echoing them, because an argument can be a path or other personal data."""

    def error(self, message: str) -> None:
        # argparse messages quote the offending argument, so only a generic message is shown.
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: invalid command line arguments; run with --help for usage\n")


def main(argv: list[str] | None = None) -> int:
    parser = SafeArgumentParser(description=(__doc__ or "").split("\n", 1)[0])  # __doc__ is None under -OO
    parser.add_argument("--csv", type=Path, required=True, help="Hackathon_data.csv")
    parser.add_argument("--tif", type=Path, required=True, help="Complete_dose_map.tif")
    parser.add_argument("--out", type=Path, default=Path("build/open_questions.html"))
    parser.add_argument("--debug", action="store_true", help="show full tracebacks (may include paths and values)")
    args = parser.parse_args(argv)
    # Paths and library messages can contain personal data, so by default only exception types are reported and
    # tifffile, which logs raw tag values, is silenced.
    logging.getLogger("tifffile").disabled = not args.debug
    try:
        report = build_report(args.csv, args.tif)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report, encoding="utf-8")
    except Exception as exc:
        if args.debug:
            raise
        print(f"error: {type(exc).__name__}; run with --debug for details", file=sys.stderr)
        return 1
    print(f"Report written ({len(report.encode('utf-8')) // 1024} KiB).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
