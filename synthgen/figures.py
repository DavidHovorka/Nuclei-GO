"""Comparison figures of the provided dataset and synthetic datasets for the documentation.

Usage: python -m synthgen.figures [--out docs/img]

The implementation lives in synthgen._figures. This module stays light so that the
command can catch an interrupt even while the heavy imports are still loading.
"""

import sys


def __getattr__(name: str):
    from synthgen import _figures

    return getattr(_figures, name)


def _run() -> int:
    try:
        from synthgen._figures import main

        return main()
    except KeyboardInterrupt:  # Also during imports and argument parsing; no traceback with paths.
        print("error: interrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(_run())
