"""Command-line interface: `python -m synthgen {learn,make,validate}`."""

from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path

from synthgen.dataset import load_dataset
from synthgen.generate import DEFAULT_CHUNK_POINTS, generate
from synthgen.model import KernelModel, PlacedSource, learn_model
from synthgen.scene import load_scene

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REFERENCE = REPO_ROOT / "synthetic" / "reference.json"


def load_reference_config(path: Path) -> tuple[Path, list[PlacedSource]]:
    """Read the reference config: dataset path (relative to the config) and known sources."""
    config = json.loads(path.read_text(encoding="utf-8"))
    dataset = (path.parent / config["dataset"]).resolve()
    sources = [PlacedSource(nuclide=s["nuclide"], e=float(s["e"]), n=float(s["n"])) for s in config["sources"]]
    return dataset, sources


def _learn(reference: Path) -> KernelModel:
    dataset_path, sources = load_reference_config(reference)
    return learn_model(load_dataset(dataset_path), sources)


def _cmd_learn(args: argparse.Namespace) -> int:
    model = _learn(args.reference)
    model.save(args.out)
    d = model.diagnostics
    print(f"Learned model for {', '.join(model.nuclides)} from {d['n_points']} points.")
    print(
        f"  count scale {model.count_scale}, dose noise {model.dose_noise * 100:.2f} %, "
        f"spectrum chi2/dof {d['spectrum_chi2_per_dof']:.3f}"
    )
    print(f"  saved to {args.out}")
    return 0


def _cmd_make(args: argparse.Namespace) -> int:
    scenes = [load_scene(p) for p in args.scenes]  # Validate everything before any work.
    model = KernelModel.load(args.model) if args.model else _learn(args.reference)
    for path, scene in zip(args.scenes, scenes, strict=True):
        out = args.out / path.stem if len(scenes) > 1 or args.per_scene_dirs else args.out
        started = time.perf_counter()
        summary = generate(
            scene, model, out, chunk_points=args.chunk_points, overwrite=args.overwrite, make_zip=args.zip
        )
        print(
            f"{path.stem}: {summary.nx} x {summary.ny} points, {summary.n_sources} sources, "
            f"max noise-free dose {summary.max_dose_usv_h:.3g} uSv/h, "
            f"{time.perf_counter() - started:.1f} s -> {summary.out_dir}"
        )
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    for path in args.scenes:
        scene = load_scene(path)
        g = scene.grid
        print(f"{path.stem}: ok, {g.nx} x {g.ny} points, step {g.step_m:g} m, {len(scene.sources)} sources")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m synthgen", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    learn = sub.add_parser("learn", help="learn a kernel model from the reference dataset")
    learn.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE, help="reference config JSON")
    learn.add_argument("--out", type=Path, required=True, help="model file to write (.npz)")
    learn.set_defaults(func=_cmd_learn)

    make = sub.add_parser("make", help="generate datasets for one or more scenes")
    make.add_argument("scenes", type=Path, nargs="+", help="scene JSON files")
    make.add_argument(
        "--out", type=Path, required=True, help="output directory; with several scenes, one subdirectory per scene"
    )
    make.add_argument("--model", type=Path, help="model from `learn`; learned from --reference when omitted")
    make.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE, help="reference config JSON")
    make.add_argument("--chunk-points", type=int, default=DEFAULT_CHUNK_POINTS, help="points per processing block")
    make.add_argument("--per-scene-dirs", action="store_true", help="use a subdirectory even for a single scene")
    make.add_argument("--zip", action="store_true", help="also package the dataset as Dataset.zip")
    make.add_argument("--overwrite", action="store_true", help="allow writing into a non-empty directory")
    make.set_defaults(func=_cmd_make)

    validate = sub.add_parser("validate", help="check scene files without generating")
    validate.add_argument("scenes", type=Path, nargs="+")
    validate.set_defaults(func=_cmd_validate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.showwarning = lambda message, *_args, **_kwargs: print(f"warning: {message}", file=sys.stderr)
        try:
            return args.func(args)
        except (ValueError, OSError, KeyError) as exc:
            # Messages are written by this package and do not echo input values.
            detail = f"missing key {exc}" if isinstance(exc, KeyError) else str(exc)
            if isinstance(exc, OSError):
                detail = f"{exc.strerror or 'I/O error'} ({Path(exc.filename).name if exc.filename else 'file'})"
            print(f"error: {detail}", file=sys.stderr)
            return 2
