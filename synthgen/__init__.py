"""Synthetic gamma survey datasets in the HackFJFI 2026 task 4 format.

The generator learns empirical radial kernels (mean spectrum and dose rate as a
function of horizontal distance from a source) from a reference dataset and
composes new scenes from them. Counting statistics and dose noise follow the
properties measured on the reference dataset.
"""

from synthgen.dataset import Dataset, load_dataset
from synthgen.generate import GenerationSummary, generate
from synthgen.model import KernelModel, learn_model
from synthgen.scene import Scene, load_scene, parse_scene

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
