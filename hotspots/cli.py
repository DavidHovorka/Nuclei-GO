"""Command line entry point: ``python -m hotspots --config config.yaml``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .config import ConfigError, load_config
from .dataset import DatasetError
from .pipeline import STEPS, run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hotspots", description="Analyse a gamma survey dataset.")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"), help="YAML configuration file")
    parser.add_argument("--steps", nargs="+", choices=list(STEPS), help="run only these steps (default: all)")
    parser.add_argument("--version", action="version", version=f"hotspots {__version__}")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        run(config, args.steps)
    except (ConfigError, DatasetError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0
