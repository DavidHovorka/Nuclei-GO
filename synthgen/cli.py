"""Command-line interface: `python -m synthgen {learn,make,validate}`."""

from __future__ import annotations

import argparse
import json
import logging
import math
import sys
import time
import warnings
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from typing import NoReturn

from synthgen.dataset import CSV_NAME, TIF_NAME, load_dataset
from synthgen.errors import SynthgenError, describe_nuclides, is_nuclide_name
from synthgen.generation import DEFAULT_CHUNK_POINTS, README_NAME, TRUTH_DIR, ZIP_NAME, generate
from synthgen.model import KernelModel, PlacedSource, learn_model
from synthgen.scene import LocationWarning, Scene, load_scene

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REFERENCE = REPO_ROOT / "synthetic" / "reference.json"


def _finite_number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError
    result = float(value)
    if not math.isfinite(result):
        raise ValueError
    return result


def load_reference_config(path: Path) -> tuple[Path, list[PlacedSource]]:
    """Read the reference config: dataset path (relative to the config) and known sources."""
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
        dataset = (path.parent / config["dataset"]).resolve()
        sources = [
            PlacedSource(nuclide=s["nuclide"], e=_finite_number(s["e"]), n=_finite_number(s["n"]))
            for s in config["sources"]
        ]
    except (json.JSONDecodeError, UnicodeDecodeError, KeyError, TypeError, ValueError, OverflowError):
        raise SynthgenError(
            "Reference config must contain 'dataset' and 'sources' with nuclide and finite numeric e and n."
        ) from None
    if not sources or not all(is_nuclide_name(s.nuclide) for s in sources):
        raise SynthgenError("Reference config needs sources with nuclide names such as Cs-137.")
    return dataset, sources


def _learn(reference: Path) -> KernelModel:
    dataset_path, sources = load_reference_config(reference)
    return learn_model(load_dataset(dataset_path), sources)


def _load_scenes(paths: list[Path]) -> list[Scene]:
    scenes = []
    for i, path in enumerate(paths):
        try:
            scenes.append(load_scene(path))
        except SynthgenError as exc:
            raise SynthgenError(f"scene file {i + 1} of {len(paths)}: {exc}") from None
        except OSError as exc:
            raise SynthgenError(f"scene file {i + 1} of {len(paths)}: cannot be read ({exc.strerror}).") from None
    return scenes


def _cmd_learn(args: argparse.Namespace) -> int:
    if args.out.is_symlink() or args.out.is_dir():
        raise SynthgenError("The output path must not be a directory or symbolic link.")
    model = _learn(args.reference)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    model.save(args.out)
    d = model.diagnostics
    print(f"Learned model for {describe_nuclides(model.nuclides)} from {d['n_points']} points.")
    print(
        f"  count scale {model.count_scale}, dose noise {model.dose_noise * 100:.2f} %, "
        f"spectrum chi2/dof {d['spectrum_chi2_per_dof']:.3f}"
    )
    print(f"  saved to {args.out}")
    return 0


def _output_dirs(args: argparse.Namespace) -> list[Path]:
    if len(args.scenes) == 1 and not args.per_scene_dirs:
        return [args.out]
    outs = [args.out / path.stem for path in args.scenes]
    if len({out.resolve() for out in outs}) != len(outs):
        raise SynthgenError("Two scene files have the same name, so their output directories would collide.")
    return outs


def _check_outputs(base: Path, outs: list[Path], overwrite: bool, make_zip: bool) -> None:
    """Fail before any scene is written if an output target cannot be used."""
    if base.is_symlink() and not base.exists():
        raise SynthgenError("The output path is a broken symbolic link.")
    if base.exists() and not base.is_dir():
        raise SynthgenError("The output path exists and is not a directory.")
    for i, out in enumerate(outs):
        where = f"Output for scene file {i + 1} of {len(outs)}"
        if out.is_symlink() and not out.exists():
            raise SynthgenError(f"{where} is a broken symbolic link.")
        if out.exists() and not out.is_dir():
            raise SynthgenError(f"{where} exists and is not a directory.")
        if not overwrite and out.is_dir() and any(out.iterdir()):
            raise SynthgenError(f"{where} is not an empty directory; use --overwrite.")
        if not out.is_dir():
            continue
        # Output files are never written through symbolic links or over directories.
        for name in (CSV_NAME, TIF_NAME, README_NAME) + ((ZIP_NAME,) if make_zip else ()):
            if (out / name).is_symlink() or (out / name).is_dir():
                raise SynthgenError(f"{where} has a directory or symbolic link where an output file belongs.")
        truth = out / TRUTH_DIR
        if truth.is_symlink() or (truth.exists() and not truth.is_dir()):
            raise SynthgenError(f"{where} contains a truth entry that is not a plain directory.")
        if truth.is_dir() and any(entry.is_symlink() or entry.is_dir() for entry in truth.iterdir()):
            raise SynthgenError(f"{where} has a directory or symbolic link inside its truth directory.")


def _cmd_make(args: argparse.Namespace) -> int:
    # Validate every scene and output directory before writing anything.
    if args.chunk_points < 1:
        raise SynthgenError("--chunk-points must be positive.")
    scenes = _load_scenes(args.scenes)
    outs = _output_dirs(args)
    _check_outputs(args.out, outs, args.overwrite, args.zip)
    model = KernelModel.load(args.model) if args.model else _learn(args.reference)
    for i, scene in enumerate(scenes):
        for j, source in enumerate(scene.sources):
            model.check_nuclide(source.nuclide, where=f"scene file {i + 1} of {len(scenes)}: source {j + 1}")
    for i, (scene, out) in enumerate(zip(scenes, outs, strict=True)):
        started = time.perf_counter()
        try:
            summary = generate(
                scene, model, out, chunk_points=args.chunk_points, overwrite=args.overwrite, make_zip=args.zip
            )
        except SynthgenError as exc:
            raise SynthgenError(f"scene file {i + 1} of {len(outs)}: {exc}") from None
        print(
            f"{scene.name}: {summary.nx} x {summary.ny} points, {summary.n_sources} sources, "
            f"max noise-free dose {summary.max_dose_usv_h:.3g} uSv/h, "
            f"{time.perf_counter() - started:.1f} s -> {summary.out_dir}"
        )
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    for scene in _load_scenes(args.scenes):
        g = scene.grid
        print(f"{scene.name}: ok, {g.nx} x {g.ny} points, step {g.step_m:g} m, {len(scene.sources)} sources")
    return 0


class SafeArgumentParser(argparse.ArgumentParser):
    """Argument parser whose errors do not repeat the offending arguments, which may be paths."""

    def error(self, message: str) -> NoReturn:
        self.exit(2, f"error: invalid command-line arguments; see {self.prog} --help.\n")


def build_parser() -> argparse.ArgumentParser:
    parser = SafeArgumentParser(prog="python -m synthgen", description=__doc__)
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


class _LibraryLogHandler(logging.Handler):
    """Reports library log records without their messages, which may contain file metadata."""

    def emit(self, record: logging.LogRecord) -> None:
        library = record.name.split(".")[0] or "a library"
        print(f"warning: {library} reported a problem while reading input.", file=sys.stderr)


def _show_warning(message, category, *_args, **_kwargs) -> None:
    if issubclass(category, LocationWarning):
        print(f"warning: {message}", file=sys.stderr)  # Written by this package; contains no input values.
    elif not issubclass(category, ResourceWarning):
        print(f"warning: a library reported a problem ({category.__name__}).", file=sys.stderr)


def run_safely(command: Callable[[], int]) -> int:
    """Run a command-line action with diagnostics that never echo input values.

    SynthgenError messages and LocationWarning are written to be safe; library
    warnings, log records and other exceptions are reduced to their type or source,
    because their text may contain file names, paths or file contents.
    """
    with _sanitized_logging(), warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.showwarning = _show_warning
        try:
            return command()
        except KeyboardInterrupt:
            print("error: interrupted.", file=sys.stderr)
            return 130
        except SynthgenError as exc:
            print(f"error: {exc}", file=sys.stderr)
        except OSError as exc:
            print(f"error: a file could not be read or written ({exc.strerror or 'I/O error'}).", file=sys.stderr)
        except Exception as exc:
            print(f"error: input data could not be processed ({type(exc).__name__}).", file=sys.stderr)
        return 2


@contextmanager
def _sanitized_logging():
    """Send every log record to _LibraryLogHandler while a command runs.

    Libraries may attach their own handlers (also while the command runs), disable
    propagation, or fall back to logging.lastResort; any of these would print raw
    messages that can contain file names or file contents. Logger.callHandlers is
    the single dispatch point for all of them, so it is replaced for the duration
    of the command and restored afterwards. Logger levels and handler lists are
    left untouched. The replacement is process-wide, which suits the single-threaded
    command-line use this is for.
    """
    handler = _LibraryLogHandler(logging.WARNING)
    original = logging.Logger.callHandlers

    def call_handlers(self: logging.Logger, record: logging.LogRecord) -> None:
        if record.levelno >= handler.level:
            handler.handle(record)

    logging.Logger.callHandlers = call_handlers
    try:
        yield
    finally:
        logging.Logger.callHandlers = original


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return run_safely(lambda: args.func(args))
