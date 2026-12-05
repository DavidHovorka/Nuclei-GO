"""Render the documentation figures of the stripping, the unexplained local peaks and the synthgen templates.

Usage::

    python scripts/analysis_figures.py              # writes docs/img/analysis-*.png
    python scripts/analysis_figures.py --out DIR

The figures use the repository ``config.yaml`` and the provided dataset; nothing else is written.

* ``analysis-stripping.png``: Ir-192 and Co-57 window maps of the provided data before and after stripping
  (smoothed excess over the map median, the same quantity the verdict map test uses).
* ``analysis-unexplained-peaks.png``: for every unexplained local peak, the significance of the residual excess in
  its energy band and the local difference spectrum that confirms the photopeak.
* ``analysis-templates.png``: the analytical Co-57 and Ir-192 kernels of synthgen next to the learned Cs-137 one.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hotspots import anomalies  # noqa: E402
from hotspots.config import load_config  # noqa: E402
from hotspots.pipeline import Context  # noqa: E402
from hotspots.smoothing import smooth, smooth_variance  # noqa: E402
from hotspots.spectra import NetRate, channel_edges_kev, fwhm_kev  # noqa: E402
from hotspots.verdicts import excess_map, overdispersion  # noqa: E402

DPI = 90


def _extent(ctx: Context) -> tuple[float, float, float, float]:
    x = ctx.grid.easting - ctx.grid.easting[0]
    y = ctx.grid.northing - ctx.grid.northing[0]
    return (float(x[0]) - 0.5, float(x[-1]) + 0.5, float(y[0]) - 0.5, float(y[-1]) + 0.5)


def stripping_figure(ctx: Context, out: Path) -> None:
    sigma = ctx.config.spectra.detection_smoothing_sigma_m
    fig, axes = plt.subplots(2, 2, figsize=(10, 9), layout="constrained")
    for row, name in enumerate(("Ir-192", "Co-57")):
        for col, (label, rate) in enumerate(
            (("window only", ctx.raw_net_rate(name)), ("after stripping", ctx.net_rate(name)))
        ):
            excess, _, _ = excess_map(ctx.grid, rate, sigma)
            ax = axes[row, col]
            image = ax.imshow(excess, origin="lower", extent=_extent(ctx), cmap="RdBu_r", vmin=-2, vmax=2)
            ax.set_title(f"{name}, {label}", fontsize=10)
            ax.set_xlabel("east of the SW node [m]", fontsize=8)
            ax.set_ylabel("north of the SW node [m]", fontsize=8)
            ax.tick_params(labelsize=7)
        fig.colorbar(image, ax=axes[row, :], shrink=0.85, label="smoothed net rate minus median [cps]")
    fig.suptitle(
        "Stripping on the provided data: Cs-137 cross-talk in the Ir-192 and Co-57 windows "
        "(two Cs-137 hot spots in the south)",
        fontsize=10,
    )
    fig.savefig(out, dpi=DPI)
    plt.close(fig)


def features_figure(ctx: Context, out: Path) -> None:
    config, grid, stripping = ctx.config, ctx.grid, ctx.stripping
    present = {name for name, verdict in ctx.verdicts.items() if verdict.present}
    features = anomalies.find_features(grid, config, stripping, present)
    if not features:
        return
    edges = channel_edges_kev(grid.n_channels, config.spectrum)
    centres = 0.5 * (edges[:-1] + edges[1:])
    quantum = grid.count_scale_factor()
    live = config.spectrum.live_time_s
    sigma = config.spectra.detection_smoothing_sigma_m
    columns = []
    for name in stripping.strong_sources:
        rate = stripping.rates[name].cps
        columns += list(anomalies._basis(rate, float(np.nanmax(np.abs(rate)))))
    regressors = np.stack(columns, axis=-1) if columns else np.zeros((*grid.shape, 0))
    usable = grid.valid & np.isfinite(regressors).all(axis=-1)
    fig, axes = plt.subplots(2, len(features), figsize=(5.2 * len(features), 9), layout="constrained", squeeze=False)
    for k, feature in enumerate(features):
        width = float(fwhm_kev(feature.energy_kev, config.spectrum.fwhm_662_rel))
        band = (centres >= feature.energy_kev - width) & (centres < feature.energy_kev + width)
        counts = grid.counts[..., band].sum(axis=-1).astype(float)
        rate = counts / live
        rate_sd = np.sqrt(quantum * np.clip(counts, 1.0, None)) / live
        beta = anomalies.robust_fit(rate[usable], rate_sd[usable], regressors[usable])[0]
        residual = rate - (beta[0] + (regressors @ beta[1:] if regressors.shape[-1] else 0.0))
        smoothed = smooth(residual, sigma, grid.step_m)
        sd = np.sqrt(smooth_variance(rate_sd**2, sigma, grid.step_m)) * overdispersion(NetRate(residual, rate_sd))
        ax = axes[0, k]
        image = ax.imshow(smoothed / sd, origin="lower", extent=_extent(ctx), cmap="RdBu_r", vmin=-8, vmax=8)
        x0, y0 = grid.easting[0], grid.northing[0]
        ax.plot(feature.easting - x0, feature.northing - y0, "k+", markersize=12)
        ax.set_title(f"{feature.energy_kev:.0f} keV band: residual excess [sigma]", fontsize=10)
        ax.tick_params(labelsize=7)
        fig.colorbar(image, ax=ax, shrink=0.8)
        diff, _ = anomalies._local_difference(grid, (feature.row, feature.col), sigma, quantum, regressors)
        ax = axes[1, k]
        view = (centres > 100) & (centres < 800)
        ax.plot(centres[view], diff[view], linewidth=0.8)
        ax.axvline(feature.energy_kev, color="tab:red", linewidth=0.8)
        ax.axhline(0, color="grey", linewidth=0.5)
        shape = "linear" if feature.linear else "compact"
        ax.set_title(f"local difference spectrum, {shape}, peak {feature.peak_z:.1f} sigma", fontsize=10)
        ax.set_xlabel("energy [keV]", fontsize=8)
        ax.set_ylabel("counts per channel (weighted)", fontsize=8)
        ax.tick_params(labelsize=7)
    fig.suptitle("Unexplained local photopeaks in the provided data (+ = strongest node)", fontsize=11)
    fig.savefig(out, dpi=DPI)
    plt.close(fig)


def templates_figure(out: Path) -> None:
    from synthgen.cli import DEFAULT_REFERENCE, load_reference_config
    from synthgen.dataset import load_dataset
    from synthgen.model import LIVE_TIME_S, NODES_M, learn_model

    dataset, sources = load_reference_config(DEFAULT_REFERENCE)
    model = learn_model(load_dataset(dataset), sources)
    energy = 3.0 * np.arange(model.n_channels) + 1.5
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), layout="constrained")
    for nuclide, color in (("Cs-137", "tab:blue"), ("Ir-192", "tab:orange"), ("Co-57", "tab:green")):
        kernel = model.spectrum_kernels[nuclide]
        axes[0].semilogy(energy, kernel[0] / LIVE_TIME_S / 3.0 + 1e-4, color=color, linewidth=0.9, label=nuclide)
        axes[1].plot(NODES_M, kernel.sum(axis=1) / kernel.sum(axis=1)[0], color=color, marker=".", label=nuclide)
    axes[0].set(xlim=(0, 900), ylim=(1e-2, None), xlabel="energy [keV]", ylabel="counts/s per keV above the source")
    axes[0].set_title("Spectrum at strength 1 (Cs-137 learned, Ir-192 and Co-57 analytical)", fontsize=10)
    axes[1].set(xlabel="horizontal distance from the source [m]", ylabel="total count rate, relative")
    axes[1].set_title("Radial profile of the kernels", fontsize=10)
    for ax in axes:
        ax.legend(fontsize=8)
        ax.tick_params(labelsize=7)
    fig.savefig(out, dpi=DPI)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "img")
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    ctx = Context(load_config(ROOT / "config.yaml"), log=lambda _: None)
    stripping_figure(ctx, args.out / "analysis-stripping.png")
    features_figure(ctx, args.out / "analysis-unexplained-peaks.png")
    templates_figure(args.out / "analysis-templates.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
