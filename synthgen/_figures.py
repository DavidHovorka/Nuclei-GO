"""Implementation of the comparison figures; run it as `python -m synthgen.figures [--out docs/img]`.

Needs matplotlib (requirements-dev.txt). Figure text is Czech because it is shown
in the Czech project documentation.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np

from synthgen.cli import DEFAULT_REFERENCE, REPO_ROOT, SafeArgumentParser, load_reference_config, run_safely
from synthgen.dataset import Dataset, load_dataset
from synthgen.errors import SynthgenError
from synthgen.generation import generate
from synthgen.model import KernelModel, learn_model
from synthgen.scene import load_scene

SCENARIOS = REPO_ROOT / "synthetic" / "scenarios"
ENERGY_KEV = 3 * np.arange(1024) + 1.5
CS_WINDOW = (635, 695)
CO_WINDOW = (1110, 1400)

# Reference data-viz palette: categorical slots 1 and 2, sequential blue ramp, chart chrome.
ORIGINAL = "#257de0"
SYNTHETIC = "#f47230"
SEQUENTIAL = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
INK = "#191919"
INK_SECONDARY = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
LABEL_ORIGINAL = "Poskytnutá data"
LABEL_SYNTHETIC = "Syntetická replika"


_RC = {
        "font.family": "sans-serif",
        "font.size": 9,
        "text.color": INK,
        "axes.labelcolor": INK_SECONDARY,
        "axes.edgecolor": AXIS,
        "axes.titlecolor": INK,
        "axes.titlesize": 10,
        "axes.grid": False,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "xtick.color": INK_SECONDARY,
        "ytick.color": INK_SECONDARY,
        "legend.frameon": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
}  # fmt: skip


def _colormap():
    from matplotlib.colors import LinearSegmentedColormap

    return LinearSegmentedColormap.from_list("sequential_blue", SEQUENTIAL)


def _grid_image(dataset: Dataset, values: np.ndarray) -> tuple[np.ndarray, list[float]]:
    g = dataset.grid()
    image = np.full((g.ny, g.nx), np.nan)
    image[g.iy, g.ix] = values
    half_x, half_y = g.step_x / 2, g.step_y / 2
    extent = [-half_x, (g.nx - 1) * g.step_x + half_x, -half_y, (g.ny - 1) * g.step_y + half_y]
    return image, extent


def _window_cps(dataset: Dataset, window: tuple[float, float]) -> np.ndarray:
    mask = (ENERGY_KEV >= window[0]) & (ENERGY_KEV < window[1])
    return dataset.spectra[:, mask].sum(axis=1) / 180.0


def _smooth3(image: np.ndarray) -> np.ndarray:
    padded = np.pad(image, 1, mode="edge")
    return sum(padded[1 + dy : 1 + dy + image.shape[0], 1 + dx : 1 + dx + image.shape[1]]
               for dy in (-1, 0, 1) for dx in (-1, 0, 1)) / 9.0  # fmt: skip


def _maps(original: Dataset, replica: Dataset, cmap, out: Path) -> None:
    from matplotlib.colors import LogNorm, Normalize
    from matplotlib.figure import Figure

    columns = [
        ("Dávkový příkon H*(10) [µSv/h]", lambda d: d.h10_sv_h * 1e6, "log", False),
        ("Celková četnost [imp./s]", lambda d: d.spectra.sum(axis=1) / 180.0, "log", False),
        ("Okno Cs-137, 635 až 695 keV [imp./s]", lambda d: _window_cps(d, CS_WINDOW), "lin", True),
        ("Okno Co-60, 1110 až 1400 keV [imp./s]", lambda d: _window_cps(d, CO_WINDOW), "lin", True),
    ]
    fig = Figure(figsize=(15, 7.6), layout="constrained")
    axes = fig.subplots(2, 4)
    for col, (title, quantity, scale, smooth) in enumerate(columns):
        images = []
        for dataset in (original, replica):
            image, extent = _grid_image(dataset, quantity(dataset))
            images.append((_smooth3(image) if smooth else image, extent))
        norm = _norm([img for img, _ in images], scale == "log", LogNorm, Normalize)
        for row, (image, extent) in enumerate(images):
            ax = axes[row, col]
            mappable = ax.imshow(image, origin="lower", extent=extent, cmap=cmap, norm=norm)
            ax.set_title(title if row == 0 else "", loc="left")
            ax.set_xlabel("Východ od počátku [m]")
            if col == 0:
                ax.set_ylabel(f"{LABEL_ORIGINAL if row == 0 else LABEL_SYNTHETIC}\n\nSever od počátku [m]")
        fig.colorbar(mappable, ax=axes[:, col], shrink=0.8, aspect=30)
    fig.suptitle(
        "Mapy poskytnutých dat (nahoře) a syntetické repliky (dole), stejná barevná škála ve sloupci; "
        "okna radionuklidů vyhlazena průměrem 3 × 3 body",
        x=0.01, ha="left", fontsize=10, color=INK_SECONDARY,
    )  # fmt: skip
    fig.savefig(out, dpi=90)


def _norm(images: list[np.ndarray], log: bool, log_norm, linear_norm):
    """Shared colour scale over finite values; a log scale uses only positive values.

    Without any positive value a log scale falls back to a linear one.
    """
    finite = [img[np.isfinite(img)] for img in images]
    if log:
        positive = [v[v > 0] for v in finite if (v > 0).any()]
        if positive:
            low = min(np.percentile(v, 0.5) for v in positive)
            high = max(v.max() for v in positive)
            return log_norm(low, high if high > low else low * 10)
    finite = [v for v in finite if v.size]
    if not finite:
        return linear_norm(0, 1)
    return linear_norm(min(np.percentile(v, 0.5) for v in finite), max(v.max() for v in finite))


def _source(sources, nuclide: str):
    """The first reference source of `nuclide`; the figures need one Cs-137 and one Co-60 source."""
    for s in sources:
        if s.nuclide == nuclide:
            return s
    raise SynthgenError("The comparison figures need a Cs-137 and a Co-60 source in the reference config.")


def _near(dataset: Dataset, e: float, n: float, radius: float) -> np.ndarray:
    return np.hypot(dataset.e - e, dataset.n - n) <= radius


def _spectra(original: Dataset, replica: Dataset, sources, out: Path) -> None:
    from matplotlib.figure import Figure

    cs, co = _source(sources, "Cs-137"), _source(sources, "Co-60")
    panels = [
        ("Součet všech 10 201 spekter", lambda d: d.spectra.sum(axis=0), (0, 3072)),
        ("Průměrné spektrum do 2 m od zdroje Cs-137", lambda d: d.spectra[_near(d, cs.e, cs.n, 2)].mean(axis=0),
         (0, 1500)),
        ("Průměrné spektrum do 2 m od zdroje Co-60", lambda d: d.spectra[_near(d, co.e, co.n, 2)].mean(axis=0),
         (0, 1600)),
    ]  # fmt: skip
    fig = Figure(figsize=(11, 10), layout="constrained")
    axes = fig.subplots(3, 1)
    for ax, (title, quantity, xlim) in zip(axes, panels, strict=True):
        # The original is drawn wider underneath so it stays visible where the two coincide.
        for dataset, color, label, width in (
            (original, ORIGINAL, LABEL_ORIGINAL, 2.6),
            (replica, SYNTHETIC, LABEL_SYNTHETIC, 0.9),
        ):
            spectrum = quantity(dataset).astype(float)
            ax.step(ENERGY_KEV, np.where(spectrum > 0, spectrum, np.nan), where="mid", color=color, lw=width,
                    label=label)  # fmt: skip
        ax.set_yscale("log")
        ax.set_xlim(*xlim)
        ax.set_title(title, loc="left")
        ax.set_xlabel("Energie [keV]")
        ax.set_ylabel("Impulzy na kanál")
        ax.grid(True, which="major", axis="y")
        for energy, name in ((661.7, "Cs-137"), (1173.2, "Co-60"), (1332.5, "Co-60"), (1460.8, "K-40")):
            if energy < xlim[1]:
                ax.axvline(energy, color=AXIS, lw=0.8, ls=":", zorder=0)
                ax.text(energy, 1.0, f" {name}", transform=ax.get_xaxis_transform(), va="top", fontsize=8,
                        color=INK_SECONDARY)  # fmt: skip
        ax.legend(loc="lower left")
    fig.savefig(out, dpi=90)


def _binned(r: np.ndarray, values: np.ndarray, edges: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    centres, means = [], []
    for low, high in zip(edges[:-1], edges[1:], strict=True):
        mask = (r >= low) & (r < high)
        if mask.any():
            centres.append(r[mask].mean())
            means.append(values[mask].mean())
    return np.array(centres), np.array(means)


def _profiles(original: Dataset, replica: Dataset, sources, out: Path) -> None:
    from matplotlib.figure import Figure

    cs, co = _source(sources, "Cs-137"), _source(sources, "Co-60")
    panels = [
        ("H*(10) kolem zdroje Co-60", co, lambda d: d.h10_sv_h * 1e6, "Dávkový příkon [µSv/h]", "log"),
        ("Okno Cs-137 kolem zdroje Cs-137", cs, lambda d: _window_cps(d, CS_WINDOW), "Četnost v okně [imp./s]",
         "log"),
        ("Okno Co-60 kolem zdroje Co-60", co, lambda d: _window_cps(d, CO_WINDOW), "Četnost v okně [imp./s]", "lin"),
    ]  # fmt: skip
    edges = np.concatenate([np.arange(0, 10, 1.0), np.arange(10, 41, 2.5)])
    fig = Figure(figsize=(15, 4.6), layout="constrained")
    axes = fig.subplots(1, 3)
    for ax, (title, source, quantity, ylabel, scale) in zip(axes, panels, strict=True):
        for dataset, color, label in ((original, ORIGINAL, LABEL_ORIGINAL), (replica, SYNTHETIC, LABEL_SYNTHETIC)):
            r = np.hypot(dataset.e - source.e, dataset.n - source.n)
            values = quantity(dataset)
            near = r <= 40
            ax.scatter(r[near], values[near], s=4, color=color, alpha=0.18, linewidths=0, rasterized=True)
            centres, means = _binned(r[near], values[near], edges)
            ax.plot(centres, means, color=color, lw=2, marker="o", ms=4, label=f"{label}, průměr v pásmu")
        ax.set_yscale(scale if scale == "log" else "linear")
        ax.set_xlim(0, 40)
        ax.set_title(title, loc="left")
        ax.set_xlabel("Vodorovná vzdálenost od zdroje [m]")
        ax.set_ylabel(ylabel)
        ax.grid(True, axis="y")
        ax.legend(loc="upper right")
    fig.suptitle("Radiální profily: body mřížky (tečky) a průměry v pásmech vzdálenosti (čáry)", x=0.01, ha="left",
                 fontsize=10, color=INK_SECONDARY)  # fmt: skip
    fig.savefig(out, dpi=90)


def _gallery(original: Dataset, scenes: dict[str, Dataset], cmap, out: Path) -> None:
    from matplotlib.colors import LogNorm
    from matplotlib.figure import Figure

    panels = [(LABEL_ORIGINAL, original)] + list(scenes.items())
    norm = LogNorm(0.1, 100)
    ncols = 3
    nrows = -(-len(panels) // ncols)
    fig = Figure(figsize=(13, 4.3 * nrows), layout="constrained")
    axes = fig.subplots(nrows, ncols, squeeze=False)
    for ax in axes.ravel()[len(panels) :]:
        ax.set_visible(False)
    for ax, (title, dataset) in zip(axes.ravel()[: len(panels)], panels, strict=True):
        image, extent = _grid_image(dataset, dataset.h10_sv_h * 1e6)
        mappable = ax.imshow(image, origin="lower", extent=extent, cmap=cmap, norm=norm)
        ax.set_title(title, loc="left")
        ax.set_xlabel("Východ od počátku [m]")
        ax.set_ylabel("Sever od počátku [m]")
    fig.colorbar(mappable, ax=axes, shrink=0.7, aspect=40, label="Dávkový příkon H*(10) [µSv/h]")
    fig.suptitle("Dávkový příkon v poskytnutých datech a ve vybraných syntetických scénářích", x=0.01, ha="left",
                 fontsize=10, color=INK_SECONDARY)  # fmt: skip
    fig.savefig(out, dpi=90)


GALLERY = {
    "replica": "Syntetická replika",
    "moved": "Přesunuté zdroje (moved)",
    "cs_only": "Jen Cs-137 (cs_only)",
    "close_pair": "Zdroje 6 m od sebe (close_pair)",
    "other_grid": "Brno, 160 × 240 m, krok 2 m (other_grid)",
    "edge_sources": "Zdroje na okraji plochy (edge_sources)",
}


def make_figures(out_dir: Path, model: KernelModel | None = None) -> list[Path]:
    """Write the comparison figures into out_dir and return their paths.

    Figures are built with the object-oriented API (no pyplot, no backend) and styling is
    scoped with rc_context, so the caller's matplotlib settings are left unchanged.
    """
    import matplotlib as mpl

    with mpl.rc_context(_RC):
        return _make_figures(out_dir, model, _colormap())


def _make_figures(out_dir: Path, model: KernelModel | None, cmap) -> list[Path]:
    dataset_path, sources = load_reference_config(DEFAULT_REFERENCE)
    original = load_dataset(dataset_path)
    model = model or learn_model(original, sources)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        scenes = {}
        for name, title in GALLERY.items():
            generate(load_scene(SCENARIOS / f"{name}.json"), model, Path(tmp) / name)
            scenes[title] = load_dataset(Path(tmp) / name)
        replica = scenes[GALLERY["replica"]]
        paths = [out_dir / f"synthetic-{name}.png" for name in ("maps", "spectra", "profiles", "scenarios")]
        _maps(original, replica, cmap, paths[0])
        _spectra(original, replica, sources, paths[1])
        _profiles(original, replica, sources, paths[2])
        _gallery(original, {t: d for t, d in scenes.items() if t != GALLERY["replica"]}, cmap, paths[3])
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = SafeArgumentParser(prog="python -m synthgen.figures", description=__doc__)
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "docs" / "img", help="output directory")
    args = parser.parse_args(argv)

    def run() -> int:
        for path in make_figures(args.out):
            print(path)
        return 0

    return run_safely(run)


if __name__ == "__main__":
    raise SystemExit(main())
