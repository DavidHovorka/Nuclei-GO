"""Level 2 outputs: summary spectra, identified peaks, nuclide verdict figures and reports.

Written by the ``spectra`` pipeline step:

``summary_spectrum.png``     sum of all spectra (log scale) with identified peaks and the nuclide windows
``hot_vs_cold_spectra.png``  mean spectrum per point of the highest- and lowest-dose points
``nuclide_fits.png``         difference spectrum and peak fit behind each verdict (see :mod:`hotspots.verdicts`)
``nuclides.json``            machine-readable verdicts, numbers and windows
``nuclides.md``              verdicts with comments on the method (Czech text from ``text/nuclides_cs.yaml``)

Figures use matplotlib's object API (``Figure`` + Agg canvas, no pyplot global state) and contain no dates, so the
outputs are byte-for-byte reproducible for the same input and library versions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from .anomalies import MAP_Z as FEATURE_MAP_Z
from .anomalies import PEAK_Z as FEATURE_PEAK_Z
from .anomalies import SCAN_MAX_KEV, SCAN_MIN_KEV, SpectralFeature
from .config import Config, NuclideConfig
from .dataset import SurveyGrid
from .peakfit import NATURAL_LINES_KEV, LineGroup, PeakFit, fit_group, line_groups
from .spectra import fwhm_kev
from .verdicts import (
    CONTINUUM_SYSTEMATIC,
    CROSSTALK_FRACTION,
    DETECTOR,
    MAX_CANDIDATES,
    NuclideVerdict,
    SpectralReference,
    difference_spectrum,
    spectral_test,
)

TEXT_FILE = Path(__file__).with_name("text") / "nuclides_cs.yaml"
PEAK_MIN_Z = 5.0  # a line counts as identified in the summary spectrum from this significance on
SUMMARY_RANGE_FWHM = 2.5  # fit range around a line of the summary spectrum, in FWHM
SUMMARY_SEPARATION_FWHM = 1.0  # known lines at least this far from the fitted one get their own peak
ANOMALY_RING_M = 3.0  # the dose maximum is compared with the nodes at about this distance
ANOMALY_DOSE_RATIO = 3.0  # dose falling by this factor within the ring while ...
ANOMALY_CPS_CHANGE = 0.2  # ... the total count rate changes by less than this fraction ...
ANOMALY_MAX_NET_RATIO = 1.8  # ... and the strongest nuclide's net rate does not peak by at least this factor
ANOMALY_MIN_NET_CPS = 1.0  # (a net rate at or below this many cps at the maximum is too weak to explain it)

# Categorical colours in fixed order (validated palette of the dataviz guidelines), one per configured nuclide.
PALETTE = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
BACKGROUND_COLOR = "#8c8c8c"
TEXT_COLOR = "#191919"
MUTED_COLOR = "#666666"
GRID_COLOR = "#e5e5e5"
DPI = 100


def nuclide_color(index: int) -> str:
    return PALETTE[index % len(PALETTE)]


@dataclass(frozen=True)
class SummarySpectra:
    edges_kev: np.ndarray
    total: np.ndarray  # counts summed over all measured nodes
    n_points: int
    hot: np.ndarray  # mean counts per node of the nodes at or above the hot dose quantile
    n_hot: int
    cold: np.ndarray  # mean counts per node of the cold reference nodes
    n_cold: int
    count_quantum: int


def summary_spectra(
    grid: SurveyGrid, config: Config, reference: SpectralReference, dose_usv_h: np.ndarray | None = None
) -> SummarySpectra:
    dose_field = grid.dose_usv_h if dose_usv_h is None else dose_usv_h
    valid = grid.valid & np.isfinite(dose_field)
    total = grid.counts[grid.valid].sum(axis=0).astype(float)
    hot_mask = np.zeros(grid.shape, dtype=bool)
    if valid.any():
        hot_mask = valid & (dose_field >= np.quantile(dose_field[valid], config.spectra.hot_quantile))
    n_hot, n_cold = int(hot_mask.sum()), int(reference.cold.sum())
    hot = grid.counts[hot_mask].sum(axis=0) / max(n_hot, 1)
    cold = grid.counts[reference.cold].sum(axis=0) / max(n_cold, 1)
    return SummarySpectra(
        edges_kev=reference.edges_kev,
        total=total,
        n_points=int(grid.valid.sum()),
        hot=hot.astype(float),
        n_hot=n_hot,
        cold=cold.astype(float),
        n_cold=n_cold,
        count_quantum=reference.count_quantum,
    )


@dataclass(frozen=True)
class IdentifiedPeak:
    label: str  # nuclide name(s)
    lines_kev: tuple[float, ...]
    fitted_kev: float
    z: float
    kind: str  # "background" or "candidate"
    nuclide_index: int | None = None  # position in config.nuclides for candidates


def _natural_groups(fwhm_662_rel: float) -> list[tuple[str, tuple[float, ...]]]:
    """Natural lines closer than one FWHM merged into one group, labelled by all their nuclides."""
    lines = sorted((energy, name) for name, energies in NATURAL_LINES_KEV.items() for energy in energies)
    groups: list[list[tuple[float, str]]] = []
    for energy, name in lines:
        if groups and energy - groups[-1][-1][0] < fwhm_kev(energy, fwhm_662_rel):
            groups[-1].append((energy, name))
        else:
            groups.append([(energy, name)])
    out = []
    for group in groups:
        names = list(dict.fromkeys(name for _, name in group))
        out.append(("/".join(names), tuple(energy for energy, _ in group)))
    return out


def identify_peaks(
    summary: SummarySpectra, config: Config, verdicts: dict[str, NuclideVerdict] | None = None
) -> list[IdentifiedPeak]:
    """Known lines that form a significant peak (``PEAK_MIN_Z``), for labelling the summary spectrum.

    Natural background lines are searched in the summed spectrum of the cold points, where the natural background
    dominates; in the sum of all points they hide under the Compton continuum of strong sources. Candidate lines
    are searched in the sum of all points; a candidate found present by its verdict is always listed (its
    ``z`` is then the significance in the summary spectrum, which may be low for a local source).
    """
    rel = config.spectrum.fwhm_662_rel
    edges = summary.edges_kev
    known = sorted(
        {e for lines in NATURAL_LINES_KEV.values() for e in lines} | {e for n in config.nuclides for e in n.lines_kev}
    )
    cold_sum = summary.cold * summary.n_cold
    peaks: list[IdentifiedPeak] = []

    def fit(spectrum: np.ndarray, lines: tuple[float, ...], fit_range: tuple[float, float]) -> PeakFit | None:
        nonzero = np.nonzero(spectrum)[0]
        if not nonzero.size:
            return None
        top = float(edges[nonzero.max() + 1])
        fit_range = (fit_range[0], min(fit_range[1], top))
        if max(lines) >= top or fit_range[1] <= fit_range[0]:
            return None
        variance = summary.count_quantum * np.clip(spectrum, 1.0, None)
        group = LineGroup(lines, fit_range)
        others = [e for e in known if e not in lines]
        return fit_group(spectrum, variance, edges, group, rel, others, SUMMARY_SEPARATION_FWHM)

    for label, lines in _natural_groups(rel):
        low = max(lines[0] - SUMMARY_RANGE_FWHM * fwhm_kev(lines[0], rel), 0.0)
        high = lines[-1] + SUMMARY_RANGE_FWHM * fwhm_kev(lines[-1], rel)
        result = fit(cold_sum, lines, (low, high))
        if result is not None and result.z >= PEAK_MIN_Z:
            peaks.append(IdentifiedPeak(label, lines, result.energy_kev, result.z, "background"))
    for index, nuclide in enumerate(config.nuclides):
        present = verdicts is not None and nuclide.name in verdicts and verdicts[nuclide.name].present
        for group in line_groups(nuclide, rel):
            result = fit(summary.total, group.lines_kev, group.fit_range_kev)
            significant = result is not None and result.z >= PEAK_MIN_Z
            if significant or present:
                energy = result.energy_kev if result is not None else group.energy_kev
                z = result.z if result is not None else math.nan
                peaks.append(IdentifiedPeak(nuclide.name, group.lines_kev, energy, z, "candidate", index))
    return sorted(peaks, key=lambda p: (p.fitted_kev, p.label))


# ---------------------------------------------------------------------------------------------------------- figures


def _save(fig: Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    FigureCanvasAgg(fig)
    # No metadata: matplotlib would otherwise embed its version string, which is harmless, but keep files minimal.
    fig.savefig(path, dpi=DPI, metadata={"Software": None})


def _style(ax: Any) -> None:
    ax.grid(True, which="major", color=GRID_COLOR, linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED_COLOR)
    ax.tick_params(colors=MUTED_COLOR, labelcolor=TEXT_COLOR, labelsize=9)


def _energy_limit(summary: SummarySpectra) -> float:
    nonzero = np.nonzero(summary.total)[0]
    if not nonzero.size:
        return float(summary.edges_kev[-1])
    return float(min(summary.edges_kev[-1], math.ceil((summary.edges_kev[nonzero.max() + 1] + 50) / 100) * 100))


def _verdict_label(nuclide: NuclideConfig, verdict: NuclideVerdict | None) -> str:
    if verdict is None:
        return nuclide.name
    state = "present" if verdict.present else "absent"
    how = "auto" if verdict.method == "auto" else "set in config"
    score = f", score {verdict.score:.1f}" if verdict.score is not None else ""
    return f"{nuclide.name}: {state} ({how}{score})"


def _shade_windows(ax: Any, config: Config) -> None:
    for index, nuclide in enumerate(config.nuclides):
        color = nuclide_color(index)
        for window in nuclide.windows:
            ax.axvspan(*window.peak, color=color, alpha=0.18, linewidth=0)
            for band in (window.left, window.right):
                ax.axvspan(*band, color=color, alpha=0.07, linewidth=0)


def render_summary(
    path: Path,
    summary: SummarySpectra,
    peaks: list[IdentifiedPeak],
    config: Config,
    verdicts: dict[str, NuclideVerdict],
) -> None:
    fig = Figure(figsize=(12, 6))
    ax = fig.add_subplot()
    _style(ax)
    centres = 0.5 * (summary.edges_kev[:-1] + summary.edges_kev[1:])
    limit = _energy_limit(summary)
    shown = centres <= limit
    counts = np.where(summary.total > 0, summary.total, np.nan)
    _shade_windows(ax, config)
    ax.plot(centres[shown], counts[shown], color=TEXT_COLOR, linewidth=0.8)
    positive = summary.total[shown & (summary.total > 0)]
    if positive.size:
        ax.set_yscale("log")
        ax.set_ylim(max(positive.min() * 0.5, 0.5), positive.max() * 30)
    ax.set_xlim(0, limit)
    ax.set_xlabel("Energy (keV)", color=TEXT_COLOR)
    ax.set_ylabel(f"Counts per {config.spectrum.channel_width_kev:g} keV channel, all points")
    ax.set_title(
        f"Summary spectrum: {summary.n_points} points x {config.spectrum.live_time_s:g} s",
        color=TEXT_COLOR,
        loc="left",
        fontsize=12,
    )
    for peak in peaks:
        channel = int(np.clip(np.searchsorted(summary.edges_kev, peak.fitted_kev) - 1, 0, summary.total.size - 1))
        lo, hi = max(channel - 3, 0), min(channel + 4, summary.total.size)
        height = float(np.nanmax(counts[lo:hi])) if np.isfinite(counts[lo:hi]).any() else 1.0
        if peak.kind == "background":
            text, color = f"{peak.label} {peak.fitted_kev:.0f}", MUTED_COLOR
        else:
            text, color = f"{peak.label} {peak.fitted_kev:.0f}", TEXT_COLOR
        marker_color = BACKGROUND_COLOR if peak.kind == "background" else nuclide_color(peak.nuclide_index or 0)
        ax.plot([peak.fitted_kev] * 2, [height * 1.3, height * 2.2], color=marker_color, linewidth=2)
        ax.annotate(
            text,
            (peak.fitted_kev, height * 2.4),
            rotation=90,
            ha="center",
            va="bottom",
            fontsize=8,
            color=color,
            fontweight="bold" if peak.kind == "candidate" else "normal",
        )
    handles = [
        Patch(color=nuclide_color(i), alpha=0.5, label=_verdict_label(n, verdicts.get(n.name)))
        for i, n in enumerate(config.nuclides)
    ]
    handles.append(Patch(color=BACKGROUND_COLOR, label="natural background line (not evaluated)"))
    legend = ax.legend(handles=handles, loc="upper right", fontsize=8, frameon=False, title="Windows (peak, bands)")
    legend.get_title().set_fontsize(8)
    fig.tight_layout()
    _save(fig, path)


def render_hot_cold(path: Path, summary: SummarySpectra, config: Config) -> None:
    fig = Figure(figsize=(12, 5))
    ax = fig.add_subplot()
    _style(ax)
    centres = 0.5 * (summary.edges_kev[:-1] + summary.edges_kev[1:])
    limit = _energy_limit(summary)
    shown = centres <= limit
    rate = 1.0 / config.spectrum.live_time_s
    _shade_windows(ax, config)
    hot_q = round(100 * (1 - config.spectra.hot_quantile))
    cold_q = round(100 * config.spectra.cold_quantile)
    series = (
        (summary.hot, f"hot: highest {hot_q} % of dose rate ({summary.n_hot} points)", PALETTE[7]),
        (summary.cold, f"cold: lowest {cold_q} % of dose rate ({summary.n_cold} points)", PALETTE[0]),
    )
    has_positive = False
    for values, label, color in series:
        plotted = np.where(values > 0, values * rate, np.nan)[shown]
        if np.isfinite(plotted).any():
            has_positive = True
        ax.plot(centres[shown], plotted, color=color, lw=0.9, label=label)
    for index, nuclide in enumerate(config.nuclides):
        for line in nuclide.lines_kev:
            if line <= limit:
                ax.axvline(line, color=nuclide_color(index), linewidth=0.8, linestyle=":")
    if has_positive:
        ax.set_yscale("log")
    ax.set_xlim(0, limit)
    ax.set_xlabel("Energy (keV)")
    ax.set_ylabel("Mean count rate per channel and point (cps)")
    ax.set_title("Mean spectrum of hot and cold points", color=TEXT_COLOR, loc="left", fontsize=12)
    handles, _ = ax.get_legend_handles_labels()
    handles += [Patch(color=nuclide_color(i), alpha=0.5, label=n.name) for i, n in enumerate(config.nuclides)]
    handles.append(Line2D([], [], color=MUTED_COLOR, linewidth=0.9, linestyle=":", label="candidate reference lines"))
    ax.legend(handles=handles, loc="upper right", fontsize=8, frameon=False)
    fig.tight_layout()
    _save(fig, path)


@dataclass(frozen=True)
class FitPlot:
    name: str
    color: str
    title: str
    centres: np.ndarray
    difference: np.ndarray  # cps per channel (weighted mean per point)
    error: np.ndarray
    fits: list[tuple[np.ndarray, np.ndarray, np.ndarray]]  # (centres, model, continuum) per fitted group
    note: str


def _fmt_sigma(value: Any) -> str:
    if isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value):
        return f"{value:.1f} σ"
    return "–"


def fit_plots(
    grid: SurveyGrid, config: Config, reference: SpectralReference, verdicts: dict[str, NuclideVerdict]
) -> list[FitPlot]:
    """Data for the fit figure: the difference spectrum at each nuclide's best candidate and its peak fits."""
    if not reference.cold.any():
        return []
    plots = []
    sigma_m = config.spectra.detection_smoothing_sigma_m
    centres_all = 0.5 * (reference.edges_kev[:-1] + reference.edges_kev[1:])
    for index, nuclide in enumerate(config.nuclides):
        verdict = verdicts.get(nuclide.name)
        details = verdict.details if verdict else {}
        if details.get("easting") is None or details.get("northing") is None:
            continue
        node = (
            int(np.argmin(np.abs(grid.northing - details["northing"]))),
            int(np.argmin(np.abs(grid.easting - details["easting"]))),
        )
        diff, variance, weight_sum = difference_spectrum(grid, reference, node, sigma_m)
        if weight_sum <= 0:
            continue
        _, fits, _ = spectral_test(grid, nuclide, reference, node, sigma_m)
        scale = 1.0 / (weight_sum * reference.live_time_s)
        groups = line_groups(nuclide, reference.fwhm_662_rel)
        low = min(g.fit_range_kev[0] for g in groups)
        high = max(g.fit_range_kev[1] for g in groups)
        shown = (centres_all >= low) & (centres_all <= high)
        valid_fits = sorted(
            (
                (group, fit)
                for group, fit in zip(groups, fits, strict=True)
                if fit is not None and fit.model is not None and fit.continuum is not None
            ),
            key=lambda pair: pair[0].energy_kev,
        )
        curves = []
        for idx, (group, fit) in enumerate(valid_fits):
            channels = np.arange(fit.first_channel, fit.first_channel + fit.model.size)
            centres = centres_all[channels]
            lo_clip = 0.5 * (valid_fits[idx - 1][0].energy_kev + group.energy_kev) if idx > 0 else -math.inf
            hi_clip = (
                0.5 * (group.energy_kev + valid_fits[idx + 1][0].energy_kev) if idx + 1 < len(valid_fits) else math.inf
            )
            keep = (centres >= lo_clip) & (centres <= hi_clip)
            if keep.any():
                curves.append((centres[keep], fit.model[keep] * scale, fit.continuum[keep] * scale))
        state = "present" if verdict and verdict.present else "absent"
        title = f"{nuclide.name}: {state}" + (
            f", score {verdict.score:.1f}" if verdict and verdict.score is not None else ""
        )
        note = f"map {_fmt_sigma(details.get('map_z'))}, spectrum {_fmt_sigma(details.get('spectral_z'))}"
        plots.append(
            FitPlot(
                name=nuclide.name,
                color=nuclide_color(index),
                title=title,
                centres=centres_all[shown],
                difference=diff[shown] * scale,
                error=np.sqrt(np.clip(variance[shown], 0, None)) * scale,
                fits=curves,
                note=note,
            )
        )
    return plots


def render_fits(path: Path, plots: list[FitPlot]) -> None:
    columns = 2 if len(plots) > 1 else 1
    rows = max(1, math.ceil(len(plots) / columns))
    fig = Figure(figsize=(6 * columns, 3.6 * rows))
    for i, plot in enumerate(plots):
        ax = fig.add_subplot(rows, columns, i + 1)
        _style(ax)
        ax.fill_between(
            plot.centres, plot.difference - plot.error, plot.difference + plot.error, color=GRID_COLOR, step="mid"
        )
        ax.step(plot.centres, plot.difference, where="mid", color=TEXT_COLOR, linewidth=0.7, label="difference")
        for j, (centres, model, continuum) in enumerate(plot.fits):
            ax.plot(
                centres,
                continuum,
                color=MUTED_COLOR,
                linewidth=1.2,
                linestyle="--",
                label=None if j else "continuum",
            )
            ax.plot(centres, model, color=plot.color, linewidth=2, label=None if j else "peak fit")
        ax.set_title(plot.title, loc="left", fontsize=10, color=TEXT_COLOR)
        ax.text(0.99, 0.97, plot.note, transform=ax.transAxes, ha="right", va="top", fontsize=8, color=MUTED_COLOR)
        ax.set_xlabel("Energy (keV)", fontsize=9)
        ax.set_ylabel("Net cps per channel", fontsize=9)
        if i == 0:
            handles, _ = ax.get_legend_handles_labels()
            handles.append(Patch(color=GRID_COLOR, label="±1 σ"))
            ax.legend(handles=handles, loc="upper left", fontsize=7, frameon=False)
    fig.suptitle("Spectrum around the strongest candidate minus the cold reference", x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    _save(fig, path)


# ---------------------------------------------------------------------------------------------------- anomaly check


def dose_anomaly(
    grid: SurveyGrid, config: Config, rates: dict[str, Any], dose_usv_h: np.ndarray | None = None
) -> dict[str, Any] | None:
    """Compare the dose maximum with its surroundings: a point-like dose peak without a matching rise of the total
    count rate is reported, with the strongest net signal at that place and how broad that signal is."""
    dose_field = grid.dose_usv_h if dose_usv_h is None else dose_usv_h
    dose = np.where(grid.valid & np.isfinite(dose_field), dose_field, np.nan)
    if not np.isfinite(dose).any():
        return None
    row, col = np.unravel_index(int(np.nanargmax(dose)), dose.shape)
    rows, cols = np.indices(grid.shape)
    east, north = grid.step_m
    dist = np.hypot((rows - row) * north, (cols - col) * east)
    # On a grid coarser than about twice the ring radius the tolerance would reach the maximum itself; it is never
    # part of its own surroundings (no ring at all then means no comparison).
    ring = np.isfinite(dose) & (dist > 0) & (np.abs(dist - ANOMALY_RING_M) <= 0.5 * max(east, north))
    if not ring.any():
        return None
    total = grid.counts.sum(axis=2) / config.spectrum.live_time_s
    dose_ring = float(np.nanmedian(dose[ring]))
    cps_max, cps_ring = float(total[row, col]), float(np.median(total[ring]))
    strongest, best_rise, net_max, net_ring = None, -math.inf, 0.0, 0.0
    for name, rate in rates.items():
        patch = rate.cps[max(row - 1, 0) : row + 2, max(col - 1, 0) : col + 2]
        centre = float(np.nanmean(patch)) if np.isfinite(patch).any() else math.nan
        baseline = float(np.nanmedian(rate.cps)) if np.isfinite(rate.cps).any() else math.nan
        around = float(np.nanmedian(rate.cps[ring])) if np.isfinite(rate.cps[ring]).any() else math.nan
        if not all(math.isfinite(x) for x in (centre, baseline, around)):
            continue
        # The nuclide whose signal rises most from the ring to the maximum, in units of its noise.
        raw_noise = float(np.nanmedian(rate.sigma_cps[ring])) if np.isfinite(rate.sigma_cps[ring]).any() else math.nan
        noise = raw_noise if (math.isfinite(raw_noise) and raw_noise > 0) else 1.0
        rise = (centre - around) / noise
        if strongest is None or rise > best_rise:
            strongest, best_rise, net_max, net_ring = name, rise, centre - baseline, around - baseline
    dose_max = float(dose[row, col])
    dose_ratio = dose_max / dose_ring if (dose_max > 0 and dose_ring > 0) else math.nan
    cps_change = abs(cps_max / cps_ring - 1) if cps_ring > 0 else math.nan
    net_ratio = net_max / net_ring if (net_max > 0 and net_ring > 0) else math.nan
    spectral_peak = net_max > ANOMALY_MIN_NET_CPS and (net_ring <= 0 or net_ratio >= ANOMALY_MAX_NET_RATIO)
    anomalous = bool(
        math.isfinite(dose_ratio)
        and math.isfinite(cps_change)
        and dose_ratio >= ANOMALY_DOSE_RATIO
        and cps_change < ANOMALY_CPS_CHANGE
        and not spectral_peak
    )
    return {
        "dose_max_uSv_h": round(dose_max, 3),
        "easting": round(float(grid.easting[col]), 2),
        "northing": round(float(grid.northing[row]), 2),
        "ring_m": ANOMALY_RING_M,
        "dose_ring_uSv_h": round(dose_ring, 3),
        "dose_ratio": round(dose_ratio, 2) if math.isfinite(dose_ratio) else None,
        "total_cps_max": round(cps_max, 1),
        "total_cps_ring": round(cps_ring, 1),
        "total_cps_change": round(cps_change, 4) if math.isfinite(cps_change) else None,
        "strongest_nuclide": strongest,
        "net_cps_max": round(net_max, 3),
        "net_cps_ring": round(net_ring, 3),
        "anomalous": anomalous,
    }


# ---------------------------------------------------------------------------------------------------------- reports


def _num(value: float | None, digits: int = 2) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(float(value), digits)


def _sanitize(obj: Any) -> Any:
    if isinstance(obj, float | np.floating):
        return float(obj) if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    if isinstance(obj, tuple):
        return tuple(_sanitize(v) for v in obj)
    return obj


def nuclides_document(
    config: Config,
    verdicts: dict[str, NuclideVerdict],
    peaks: list[IdentifiedPeak],
    summary: SummarySpectra,
    anomaly: dict[str, Any] | None,
    tool_version: str,
    features: list[SpectralFeature] | None = None,
) -> dict[str, Any]:
    return {
        "tool_version": tool_version,
        "detector": DETECTOR,
        "threshold_z": config.spectra.detection_z,
        "detection_smoothing_sigma_m": config.spectra.detection_smoothing_sigma_m,
        "crosstalk_fraction": CROSSTALK_FRACTION,
        "continuum_systematic": CONTINUUM_SYSTEMATIC,
        "coordinates_crs": config.input.crs,
        "summary_spectrum": {
            "points": summary.n_points,
            "live_time_s_per_point": config.spectrum.live_time_s,
            "hot_points": summary.n_hot,
            "cold_points": summary.n_cold,
            "count_quantum": summary.count_quantum,
            "identified_peaks": [
                {
                    "label": p.label,
                    "kind": p.kind,
                    "lines_keV": list(p.lines_kev),
                    "fitted_keV": _num(p.fitted_kev, 1),
                    "z": _num(p.z, 1),
                }
                for p in peaks
            ],
        },
        "nuclides": [
            {
                "name": n.name,
                "present": verdicts[n.name].present,
                "method": verdicts[n.name].method,
                "score": _sanitize(verdicts[n.name].score),
                "lines_keV": list(n.lines_kev),
                "windows_keV": [
                    {"peak": list(w.peak), "left": list(w.left), "right": list(w.right)} for w in n.windows
                ],
                "note": n.note,
                "details": _sanitize(verdicts[n.name].details),
            }
            for n in config.nuclides
        ],
        "dose_anomaly": _sanitize(anomaly),
        "unexplained_features": None if features is None else [_sanitize(f.as_dict()) for f in features],
    }


def _load_text() -> dict[str, str]:
    with TEXT_FILE.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def _fmt(value: Any, digits: int = 1, unit: str = "") -> str:
    """Number in Czech notation (decimal comma); missing values as a dash. Large values lose their decimals."""
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "–"
    if isinstance(value, int | float) and not isinstance(value, bool):
        if abs(value) >= 100:
            digits = 0
        text = f"{value:.{digits}f}".replace(".", ",").replace("-", "−")
        return text + unit
    return str(value)


def _lines(values: Any) -> str:
    return "; ".join(_fmt(float(v), 1).removesuffix(",0") for v in values)


def nuclides_markdown(
    config: Config,
    verdicts: dict[str, NuclideVerdict],
    peaks: list[IdentifiedPeak],
    summary: SummarySpectra,
    anomaly: dict[str, Any] | None,
    grid: SurveyGrid,
    features: list[SpectralFeature] | None = None,
) -> str:
    t = _load_text()
    threshold = _fmt(config.spectra.detection_z, 1).removesuffix(",0")
    rows_n, cols_n = grid.shape
    sx = _fmt(grid.step_m[0], 2).removesuffix(",00")
    sy = _fmt(grid.step_m[1], 2).removesuffix(",00")
    step = f"{sx} × {sy}" if abs(grid.step_m[0] - grid.step_m[1]) > 1e-6 else sx
    hours_val = summary.n_points * config.spectrum.live_time_s / 3600
    hours = _fmt(hours_val, 1).removesuffix(",0") if hours_val < 10 else _fmt(hours_val, 0)
    out = [t["title"], "", t["intro"], ""]
    out += [
        t["dataset"].format(
            points=summary.n_points,
            live_time=_fmt(config.spectrum.live_time_s, 0),
            hours=hours,
            cols=cols_n,
            rows=rows_n,
            step=step,
            quantum=summary.count_quantum,
        ),
        "",
        t["table_header"],
    ]
    for nuclide in config.nuclides:
        v = verdicts[nuclide.name]
        d = v.details
        where = "–"
        if d.get("easting") is not None:
            where = f"{_fmt(d['easting'], 0)}, {_fmt(d['northing'], 0)}"
        out.append(
            t["table_row"].format(
                name=nuclide.name,
                verdict=t["present"] if v.present else t["absent"],
                method=t["method_auto"] if v.method == "auto" else t["method_config"],
                score=_fmt(v.score),
                map_z=_fmt(d.get("map_z")),
                spectral_z=_fmt(d.get("spectral_z")),
                where=where,
                net=_fmt(d.get("excess_cps"), 2, " cps"),
            )
        )
    out += ["", t["method_heading"], ""]
    out.append(
        t["method"].format(
            fwhm_pct=_fmt(100 * config.spectrum.fwhm_662_rel, 0),
            sigma=_fmt(config.spectra.detection_smoothing_sigma_m, 1).removesuffix(",0"),
            crosstalk=_fmt(CROSSTALK_FRACTION * 1e4, 0) + " × 10⁻⁴",
            candidates=MAX_CANDIDATES,
            cold_pct=_fmt(100 * config.spectra.cold_quantile, 0),
            threshold=threshold,
            systematic=_fmt(100 * CONTINUUM_SYSTEMATIC, 0),
        )
    )
    out += ["", t["validation"], "", t["per_nuclide_heading"]]
    for nuclide in config.nuclides:
        v = verdicts[nuclide.name]
        d = v.details
        windows = "; ".join(_lines(w.peak).replace("; ", "–") for w in nuclide.windows)
        out += ["", t["nuclide_heading"].format(name=nuclide.name), ""]
        out.append(t["lines_and_windows"].format(lines=_lines(nuclide.lines_kev), windows=windows))
        out.append("")
        values = {
            "easting": _fmt(d.get("easting"), 0),
            "northing": _fmt(d.get("northing"), 0),
            "excess": _fmt(d.get("excess_cps"), 2),
            "map_z": _fmt(d.get("map_z")),
            "spectral_z": _fmt(d.get("spectral_z")),
            "threshold": threshold,
            "crs": config.input.crs,
        }
        if v.score is None:
            text = t["not_computed"]
        elif d.get("auto_present"):
            text = t["auto_present"].format(**values)
        elif (d.get("map_z") or 0) < config.spectra.detection_z:
            spectrum_ok = (d.get("spectral_z") or 0) >= config.spectra.detection_z
            text = t["auto_absent_map" if spectrum_ok else "auto_absent_both"].format(**values)
        else:
            text = t["auto_absent_spectrum"].format(**values)
        if v.method == "config":
            auto = t["present"] if d.get("auto_present") else t["absent"]
            override = t["config_override"].format(
                value="true" if v.present else "false", auto=auto, score=_fmt(v.score)
            )
            text = f"{override} {text}"
        out.append(text)
        groups = [
            t["group_line"].format(
                lines=_lines(g["lines_keV"]),
                fitted=_fmt(g.get("fitted_keV"), 1),
                net=_fmt(g.get("net_cps"), 2),
                z=_fmt(g.get("z")),
                chi2=_fmt(g.get("chi2_dof"), 2),
            )
            for g in d.get("lines", [])
        ]
        if groups:
            out += [""] + groups
        if nuclide.note:
            out += ["", t["note"].format(note=nuclide.note)]
    out += ["", t["peaks_heading"], "", t["peaks_intro"].format(threshold=_fmt(PEAK_MIN_Z, 0)), ""]
    for p in peaks:
        values = {"label": p.label, "lines": _lines(p.lines_kev), "fitted": _fmt(p.fitted_kev, 1), "z": _fmt(p.z, 0)}
        if p.kind == "candidate" and not (p.z >= PEAK_MIN_Z):
            values["z"] = _fmt(p.z, 1)
        if p.kind == "background":
            out.append(t["peak_background"].format(**values))
        else:
            verdict = verdicts.get(p.label)
            verdict_text = (t["present"] if verdict.present else t["absent"]) if verdict is not None else t["missing"]
            out.append(t["peak_candidate"].format(verdict=verdict_text, **values))
    if anomaly is not None:
        out += ["", t["anomaly_heading"], ""]
        values = {
            "dose_max": _fmt(anomaly["dose_max_uSv_h"], 1),
            "easting": _fmt(anomaly["easting"], 0),
            "northing": _fmt(anomaly["northing"], 0),
            "ring": _fmt(anomaly["ring_m"], 0),
            "dose_ring": _fmt(anomaly["dose_ring_uSv_h"], 1),
            "dose_ratio": _fmt(anomaly["dose_ratio"], 0),
            "cps_change": _fmt(100 * (anomaly["total_cps_change"] or 0), 0),
            "cps_max": _fmt(anomaly["total_cps_max"], 0),
            "cps_ring": _fmt(anomaly["total_cps_ring"], 0),
            "nuclide": anomaly["strongest_nuclide"] or "–",
            "net_max": _fmt(anomaly["net_cps_max"], 1),
            "net_ring": _fmt(anomaly["net_cps_ring"], 1),
        }
        # Why the spectra do not explain the maximum: no nuclide to compare, a weak signal, or a broad one.
        if anomaly["strongest_nuclide"] is None:
            signal = t["anomaly_signal_none"]
        elif anomaly["net_cps_max"] <= ANOMALY_MIN_NET_CPS:
            signal = t["anomaly_signal_weak"]
        else:
            signal = t["anomaly_signal_broad"]
        values["signal"] = signal.format(**values)
        out.append((t["anomaly"] if anomaly["anomalous"] else t["no_anomaly"]).format(**values))
    if features is not None:
        out += ["", t["features_heading"], ""]
        out.append(
            t["features_intro"].format(
                low=_fmt(SCAN_MIN_KEV, 0),
                high=_fmt(SCAN_MAX_KEV, 0),
                map_z=_fmt(FEATURE_MAP_Z, 0),
                peak_z=_fmt(FEATURE_PEAK_Z, 0),
            )
        )
        out.append("")
        for f in features:
            shape = (
                t["feature_linear"].format(length=_fmt(f.length_m, 0), width=_fmt(f.width_m, 0))
                if f.linear
                else t["feature_compact"].format(area=_fmt(f.area_m2, 0))
            )
            known = t["feature_known"].format(line=f.known_line) if f.known_line else t["feature_unknown"]
            out.append(
                t["feature"].format(
                    energy=_fmt(f.energy_kev, 0),
                    easting=_fmt(f.easting, 0),
                    northing=_fmt(f.northing, 0),
                    crs=config.input.crs,
                    peak_z=_fmt(f.peak_z),
                    excess=_fmt(f.excess_cps, 2),
                    map_z=_fmt(f.map_z),
                    shape=shape,
                    known=known,
                )
            )
        out += ["", t["features_advice"] if features else t["no_features"]]
    return "\n".join(out) + "\n"
