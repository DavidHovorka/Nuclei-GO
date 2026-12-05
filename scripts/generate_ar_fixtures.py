"""Generate small, fully synthetic AR fixtures with the production pipeline."""

from __future__ import annotations

import dataclasses
import json
import shutil
from pathlib import Path

from hotspots.config import load_config
from hotspots.pipeline import run
from synthgen.cli import load_reference_config
from synthgen.dataset import load_dataset
from synthgen.generation import generate
from synthgen.model import learn_model
from synthgen.scene import parse_scene


def main():
    root = Path(__file__).resolve().parents[1]
    base = load_config(root / "config.yaml")
    dataset, sources = load_reference_config(root / "synthetic/reference.json")
    model = learn_model(load_dataset(dataset), sources)
    destination = root / "app/HotspotCore/Tests/HotspotCoreTests/Fixtures"
    for name, location in (
        ("tiny-survey", {"lat": 50.0, "lon": 15.0}),
        ("other-grid", {"lat": 49.1951, "lon": 16.6068}),
    ):
        work = root / "synthetic/output/ar-fixtures" / name
        scene = parse_scene(
            {
                "seed": 9,
                "location": location,
                "size_m": [12, 8],
                "step_m": 2,
                "row_order": "y_major",
                "sources": [{"nuclide": "Cs-137", "x_m": 4, "y_m": 4, "strength": 0.5}],
            }
        )
        generate(scene, model, work, overwrite=True)
        config = dataclasses.replace(
            base,
            input=dataclasses.replace(base.input, archive=None, base_dir=work),
            output_dir=work / "results",
            relocation=None,
        )
        run(config, ["export"])
        manifest_path = config.output_dir / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        paths = {"manifest.json"}
        for layer in manifest["layers"]:
            if layer["kind"] == "polygons":
                paths.add(layer["geojson"]["path"])
            elif layer["overlay"]:
                paths.add(layer["overlay"]["path"])
        for relative in paths:
            target = destination / name / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(config.output_dir / relative, target)


if __name__ == "__main__":
    main()
