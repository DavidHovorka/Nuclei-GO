"""Comparison figures of the provided dataset and synthetic datasets for the documentation.

Usage: python -m synthgen.figures [--out docs/img]

The implementation lives in synthgen._figures. This module stays light so that the
command can catch an interrupt even while the heavy imports are still loading.
"""

import sys

__all__ = ["main", "make_figures"]  # noqa: F822 - provided lazily by __getattr__ below.


def __getattr__(name: str):
    if name not in __all__:
        raise AttributeError(f"module 'synthgen.figures' has no attribute {name!r}")
    from synthgen import _figures

    return getattr(_figures, name)


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))


def _run() -> int:
    try:
        from synthgen._figures import main

        return main()
    except KeyboardInterrupt:  # Also during imports and argument parsing; no traceback with paths.
        print("error: interrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(_run())
