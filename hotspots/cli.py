"""Command line entry point: ``python -m hotspots --config config.yaml``."""

from __future__ import annotations

import argparse
import errno
import sys
from pathlib import Path

from . import __version__
from .config import ConfigError, load_config
from .dataset import DatasetError
from .pipeline import STEPS, run


class SafeArgumentParser(argparse.ArgumentParser):
    """Reports invalid arguments without echoing them, because an argument can be a path or other personal data."""

    def error(self, message: str) -> None:
        # argparse messages quote the offending argument, so only a generic message is shown.
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: invalid command line arguments; run with --help for usage\n")


def main(argv: list[str] | None = None) -> int:
    parser = SafeArgumentParser(prog="hotspots", description="Analyse a gamma survey dataset.")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"), help="YAML configuration file")
    parser.add_argument(
        "--steps", nargs="+", action="extend", choices=list(STEPS), help="run only these steps (default: all)"
    )
    parser.add_argument("--debug", action="store_true", help="show full tracebacks (may include paths and values)")
    parser.add_argument("--version", action="version", version=f"hotspots {__version__}")
    args = parser.parse_args(argv)
    steps = [s for s in STEPS if s in args.steps] if args.steps is not None else None
    try:
        config = load_config(args.config)
        run(config, steps)
    except KeyboardInterrupt:
        if args.debug:
            raise
        print("error: interrupted", file=sys.stderr)
        return 130
    except (ConfigError, DatasetError) as exc:
        if args.debug:
            raise
        # These messages are written to name keys and columns only, never paths or data values.
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        if args.debug:
            raise
        reason = errno.errorcode.get(exc.errno, "unknown") if exc.errno else "unknown"
        print(f"error: could not read or write a file ({type(exc).__name__}, {reason})", file=sys.stderr)
        return 2
    except Exception as exc:
        # Library messages can quote paths or raw values, so only the exception type is shown by default.
        if args.debug:
            raise
        print(f"error: unexpected {type(exc).__name__}; run with --debug for details", file=sys.stderr)
        return 1
    return 0
