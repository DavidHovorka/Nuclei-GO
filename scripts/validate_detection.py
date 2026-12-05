"""Validate the nuclide verdicts and maps of the pipeline on synthetic datasets with a known truth.

Every scenario is generated with ``synthgen`` into a temporary directory, analysed with the settings of the
repository ``config.yaml`` (only the input is replaced) and compared with the truth:

* verdict of every candidate against the nuclides placed in the scene, with the map and spectral significance;
* for every nuclide placed in the scene, the distance from the strongest map peak to the nearest true source;
* for every absent nuclide, the number of contour polygons on its map (false structures, e.g. cross-talk);
* the unexplained local photopeaks reported by :mod:`hotspots.anomalies` (synthetic data contain none, so every
  report there is a false alarm; a candidate placed in the scene but too weak for a verdict may appear labelled).

Scenarios: the provided dataset, every ``synthetic/scenarios/*.json``, stress variants of ``replica.json`` with
stronger or weaker sources (``cs3``, ``cs10``, ``cs30``, ``cs10co``, ``co10``) and, with ``--random N``, ``N``
background-only grids (``bgx<k>``) and ``N`` grids with random sources of all four candidates (``rndx<k>``).

With ``--limits N`` it instead measures detection limits: ``N`` realisations of a single Co-57 or Ir-192 point
source at several strengths, once on background at random places and once 8 m from the south-western Cs-137 hot
spot of ``replica.json``. The strength is reported as the noise-free net count rate in the nuclide's windows at
the source position.

Usage::

    python scripts/validate_detection.py                # about 30 s
    python scripts/validate_detection.py --random 50    # adds 100 random grids, a few minutes
    python scripts/validate_detection.py --limits 8     # detection limits, a few minutes
    python scripts/validate_detection.py --json out.json

The Markdown table on stdout is the one in ``docs/nuclides.md``. Nothing is written into the repository.
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import json
import math
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hotspots.anomalies import find_features  # noqa: E402
from hotspots.config import Config, InputConfig, load_config  # noqa: E402
from hotspots.pipeline import Context, nuclide_maps  # noqa: E402
from synthgen.cli import DEFAULT_REFERENCE, load_reference_config  # noqa: E402
from synthgen.dataset import CSV_NAME, TIF_NAME, load_dataset  # noqa: E402
from synthgen.generation import generate  # noqa: E402
from synthgen.model import KernelModel, learn_model  # noqa: E402
from synthgen.scene import parse_scene  # noqa: E402

SCENARIO_DIR = ROOT / "synthetic" / "scenarios"
CANDIDATES = ("Cs-137", "Co-60", "Co-57", "Ir-192")
ORIGIN = {"e": 458128.0275, "n": 5549483.632}
# Stress variants of replica.json: strength multipliers per nuclide (0 removes the nuclide).
STRESS = {
    "cs3": {"Cs-137": 3.0, "Co-60": 0.0},
    "cs10": {"Cs-137": 10.0, "Co-60": 0.0},
    "cs30": {"Cs-137": 30.0, "Co-60": 0.0},
    "cs10co": {"Cs-137": 10.0, "Co-60": 0.1},
    "co10": {"Cs-137": 0.0, "Co-60": 10.0},
}


def scenarios(random_count: int) -> list[tuple[str, dict[str, Any]]]:
    """Scene objects by name (the provided dataset is handled separately)."""
    found = [(p.stem, json.loads(p.read_text(encoding="utf-8"))) for p in sorted(SCENARIO_DIR.glob("*.json"))]
    replica = dict(found)["replica"]
    for name, factors in STRESS.items():
        raw = copy.deepcopy(replica)
        raw["description"] = f"replica with strengths {factors}"
        raw["sources"] = [
            {**s, "strength": s.get("strength", 1.0) * factors[s["nuclide"]]}
            for s in raw["sources"]
            if factors[s["nuclide"]] > 0
        ]
        found.append((name, raw))
    for k in range(random_count):
        found.append((f"bgx{k}", {"seed": 1000 + k, "origin": ORIGIN, "size_m": 100}))
    for k in range(random_count):
        found.append(
            (
                f"rndx{k}",
                {
                    "seed": 2000 + k,
                    "origin": ORIGIN,
                    "size_m": 100,
                    "random_sources": {"count": 3, "nuclides": list(CANDIDATES), "strength": [0.3, 1.5], "margin_m": 5},
                },
            )
        )
    return found


def _config(base: Config, folder: Path, geotiff: bool = True) -> Config:
    inp = InputConfig(
        csv=CSV_NAME, geotiff=TIF_NAME if geotiff else None, archive=None, base_dir=folder, crs=base.input.crs
    )
    return dataclasses.replace(base, input=inp, output_dir=folder / "results")


def evaluate(cfg: Config, truth: dict[str, list[tuple[float, float]]]) -> dict[str, Any]:
    """Verdicts and map checks of one dataset; ``truth`` maps each present nuclide to its source positions."""
    ctx = Context(cfg, log=lambda _: None)
    grid = ctx.grid
    maps = {m.name: m for m in nuclide_maps(ctx)}
    result: dict[str, Any] = {}
    for name, verdict in ctx.verdicts.items():
        nmap = maps[name]
        entry: dict[str, Any] = {
            "truth": name in truth,
            "present": verdict.present,
            "score": verdict.score,
            "map_z": verdict.details.get("map_z"),
            "spectral_z": verdict.details.get("spectral_z"),
            "polygons": sum(len(r.polygons) for r in nmap.results),
        }
        if name in truth and np.isfinite(nmap.contoured_cps).any():
            row, col = np.unravel_index(int(np.nanargmax(nmap.contoured_cps)), nmap.contoured_cps.shape)
            e, n = float(grid.easting[col]), float(grid.northing[row])
            entry["peak_offset_m"] = round(min(math.hypot(e - se, n - sn) for se, sn in truth[name]), 1)
        result[name] = entry
    present = {name for name, v in ctx.verdicts.items() if v.present}
    result["features"] = [f.as_dict() for f in find_features(grid, cfg, ctx.stripping, present)]
    return result


def run(random_count: int, model: KernelModel | None = None) -> dict[str, dict[str, Any]]:
    base = load_config(ROOT / "config.yaml")
    dataset_path, sources = load_reference_config(DEFAULT_REFERENCE)
    if model is None:
        model = learn_model(load_dataset(dataset_path), sources)
    reference_truth: dict[str, list[tuple[float, float]]] = {}
    for s in sources:  # the refined source positions of the provided dataset (synthetic/reference.json)
        reference_truth.setdefault(s.nuclide, []).append((s.e, s.n))
    results = {"provided": evaluate(base, reference_truth)}
    with tempfile.TemporaryDirectory(prefix="validate-detection-") as tmp:
        for name, raw in scenarios(random_count):
            scene = parse_scene(raw, name=name)
            folder = Path(tmp) / name
            generate(scene, model, folder)
            truth: dict[str, list[tuple[float, float]]] = {}
            for s in scene.sources:
                if s.strength > 0:
                    truth.setdefault(s.nuclide, []).append((s.e, s.n))
            results[name] = evaluate(_config(base, folder), truth)
            print(f"{name}: done", file=sys.stderr)
    return results


def _cell(entry: dict[str, Any]) -> str:
    def z(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.1f}".replace(".", ",")

    mark = "**P**" if entry["present"] else "−"
    wrong = "" if entry["present"] == entry["truth"] else " ✗"
    return f"{mark}{wrong} {z(entry['score'])} ({z(entry['map_z'])} / {z(entry['spectral_z'])})"


def markdown(results: dict[str, dict[str, Any]]) -> str:
    named = {k: v for k, v in results.items() if not k.startswith(("bgx", "rndx"))}
    lines = [
        "| Scénář | Pravda | "
        + " | ".join(CANDIDATES)
        + " | Odchylka píku mapy (m) | Polygony nepřítomných | Nevysvětlené píky |",
        "| --- | --- | " + " | ".join("---" for _ in CANDIDATES) + " | --- | ---: | --- |",
    ]
    for name, res in named.items():
        truth = ", ".join(n for n in CANDIDATES if res[n]["truth"]) or "nic"
        offsets = ", ".join(f"{n} {res[n]['peak_offset_m']:g}" for n in CANDIDATES if "peak_offset_m" in res[n])
        false_polygons = sum(res[n]["polygons"] for n in CANDIDATES if not res[n]["truth"])
        cells = " | ".join(_cell(res[n]) for n in CANDIDATES)
        features = ", ".join(f"{f['energy_keV']:.0f} keV" for f in res["features"]) or "0"
        lines.append(f"| `{name}` | {truth} | {cells} | {offsets or '−'} | {false_polygons} | {features} |")
    errors = sum(res[n]["present"] != res[n]["truth"] for res in results.values() for n in CANDIDATES)
    lines.append("")
    lines.append(f"Scenarios: {len(results)}, verdicts: {len(results) * len(CANDIDATES)}, wrong verdicts: {errors}.")
    for prefix in ("bgx", "rndx"):
        group = {k: v for k, v in results.items() if k.startswith(prefix)}
        if not group:
            continue
        false_pos = sum(v[n]["present"] and not v[n]["truth"] for v in group.values() for n in CANDIDATES)
        missed = sum(v[n]["truth"] and not v[n]["present"] for v in group.values() for n in CANDIDATES)
        top = {
            n: max((v[n]["score"] or -math.inf) for v in group.values() if not v[n]["truth"])
            for n in CANDIDATES
            if any(not v[n]["truth"] for v in group.values())
        }
        top_text = ", ".join(f"{n} {s:.2f}" for n, s in top.items())
        lines.append(
            f"{prefix}: {len(group)} grids, false positives {false_pos}, missed {missed}; "
            f"highest score of an absent nuclide: {top_text}; "
            f"unexplained peaks reported: {sum(len(v['features']) for v in group.values())}."
        )
    return "\n".join(lines)


LIMIT_STRENGTHS = {"Ir-192": (0.03, 0.05, 0.07, 0.1, 0.2, 0.3, 0.5), "Co-57": (0.05, 0.08, 0.12, 0.15, 0.25, 0.5)}


def source_net_cps(model: KernelModel, base: Config, nuclide: str, strength: float) -> float:
    """Noise-free net count rate in the configured windows of ``nuclide`` right above a point source."""
    from hotspots.spectra import channel_edges_kev, window_weights

    edges = channel_edges_kev(model.n_channels, base.spectrum)
    weights = window_weights(edges, base.nuclide(nuclide).windows)
    return float(model.spectrum_kernels[nuclide][0] @ weights) * strength / base.spectrum.live_time_s


def limits(count: int) -> list[tuple[str, str, float, float, int, int]]:
    """Detected / total realisations per nuclide, place and strength (with the net rate of that strength)."""
    base = load_config(ROOT / "config.yaml")
    dataset_path, sources = load_reference_config(DEFAULT_REFERENCE)
    model = learn_model(load_dataset(dataset_path), sources)
    replica = json.loads((SCENARIO_DIR / "replica.json").read_text(encoding="utf-8"))
    rows = []
    rng = np.random.default_rng(7)
    with tempfile.TemporaryDirectory(prefix="detection-limits-") as tmp:
        for nuclide, strengths in LIMIT_STRENGTHS.items():
            for place in ("background", "near Cs-137"):
                for strength in strengths:
                    found = 0
                    for k in range(count):
                        seed = int(rng.integers(0, 2**31))
                        if place == "background":
                            x, y = (float(v) for v in rng.uniform(10, 90, 2))
                            raw = {"seed": seed, "origin": ORIGIN, "size_m": 100, "sources": []}
                        else:
                            angle = float(rng.uniform(0, 2 * math.pi))
                            x, y = 36.23 + 8 * math.cos(angle), 30.62 + 8 * math.sin(angle)
                            raw = {**copy.deepcopy(replica), "seed": seed}
                        raw["sources"] = [
                            *raw["sources"],
                            {"nuclide": nuclide, "x_m": x, "y_m": y, "strength": strength},
                        ]
                        folder = Path(tmp) / f"{nuclide}-{place}-{strength}-{k}".replace(" ", "_")
                        generate(parse_scene(raw), model, folder)
                        ctx = Context(_config(base, folder), log=lambda _: None)
                        found += bool(ctx.verdicts[nuclide].present)
                    net = source_net_cps(model, base, nuclide, strength)
                    rows.append((nuclide, place, strength, net, found, count))
                    print(f"{nuclide} {place} {strength}: {found}/{count}", file=sys.stderr)
    return rows


def limits_markdown(rows: list[tuple[str, str, float, float, int, int]]) -> str:
    lines = ["| Nuklid | Místo | Síla | Čistá četnost nad zdrojem | Nalezeno |", "| --- | --- | ---: | ---: | ---: |"]
    for nuclide, place, strength, net, found, count in rows:
        where = "volný terén" if place == "background" else "8 m od hotspotu Cs-137"
        lines.append(f"| {nuclide} | {where} | {strength:g} | {net:.1f} cps | {found} / {count} |".replace(".", ","))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--random", type=int, default=0, help="number of random background and source grids each")
    parser.add_argument("--json", type=Path, help="also write the full results as JSON")
    parser.add_argument("--limits", type=int, default=0, help="measure detection limits with this many realisations")
    args = parser.parse_args(argv)
    if args.limits > 0:
        print(limits_markdown(limits(args.limits)))
        return 0
    results = run(max(args.random, 0))
    print(markdown(results))
    if args.json:
        args.json.write_text(json.dumps(results, indent=1, default=float), encoding="utf-8")
    errors = sum(res[n]["present"] != res[n]["truth"] for res in results.values() for n in CANDIDATES)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
