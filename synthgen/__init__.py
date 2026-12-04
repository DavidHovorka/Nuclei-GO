"""Synthetic gamma survey datasets in the HackFJFI 2026 task 4 format.

The generator learns empirical radial kernels (mean spectrum and dose rate as a
function of horizontal distance from a source) from a reference dataset and
composes new scenes from them. Counting statistics and dose noise follow the
properties measured on the reference dataset.
"""

from importlib import import_module

# Exports load lazily, so `python -m synthgen` reaches its entry point (which turns
# an interrupt into a plain message) before numpy, pandas and pyproj are imported.
_EXPORTS = {
    "Dataset": "synthgen.dataset",
    "load_dataset": "synthgen.dataset",
    "GenerationSummary": "synthgen.generate",
    "generate": "synthgen.generate",
    "KernelModel": "synthgen.model",
    "learn_model": "synthgen.model",
    "Scene": "synthgen.scene",
    "load_scene": "synthgen.scene",
    "parse_scene": "synthgen.scene",
}


def __getattr__(name: str):
    if name in _EXPORTS:
        return getattr(import_module(_EXPORTS[name]), name)
    raise AttributeError(f"module 'synthgen' has no attribute {name!r}")


__all__ = [
    "Dataset",
    "GenerationSummary",
    "KernelModel",
    "Scene",
    "generate",
    "learn_model",
    "load_dataset",
    "load_scene",
    "parse_scene",
]
