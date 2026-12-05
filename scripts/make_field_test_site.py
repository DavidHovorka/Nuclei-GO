"""Write a ``site.json`` for testing the iPad app on a taped triangle away from the surveyed site.

The ground points A, B and C form an equilateral triangle with side ``--side`` metres in the coordinates of the
analysis results: A lies ``--south`` metres south of the grid centre, B east of A, and C north of AB, towards the
centre. In the field, tape the same triangle anywhere, stand on A, aim at B and press "Place site here"; the app
moves the whole site there. Usage::

    python -m scripts.make_field_test_site --manifest results/manifest.json --side 5 --out site-field-5m.json
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

APP_EPSG = 3045  # the iPad app works in UTM zone 33N (ETRS89)


def field_test_site(manifest: dict, side_m: float, south_m: float) -> dict:
    if manifest.get("crs", {}).get("source_epsg") != APP_EPSG:
        raise ValueError(f"the iPad app needs results in EPSG:{APP_EPSG}")
    if not (math.isfinite(side_m) and side_m > 0 and math.isfinite(south_m)):
        raise ValueError("side must be positive and south finite")
    bounds = manifest["grid"]["bounds_projected"]
    centre_e = (bounds["west"] + bounds["east"]) / 2
    centre_n = (bounds["south"] + bounds["north"]) / 2
    a = (centre_e, centre_n - south_m)
    points = {
        "A": (a, "Tape point A. Stand here, aim the camera at B, press Place site here, then sample A."),
        "B": ((a[0] + side_m, a[1]), f"Tape point B, {side_m:g} m from A. Sample second."),
        "C": (
            (a[0] + side_m / 2, a[1] + side_m * math.sqrt(3) / 2),
            f"Check point C, {side_m:g} m from both A and B, left of the line A to B. "
            "Do not sample; compare it with the orange marker.",
        ),
    }
    return {
        "schemaVersion": 1,
        "origin": {"easting": round(centre_e, 4), "northing": round(centre_n, 4)},
        "controlPoints": [
            {
                "id": name,
                "utm": {"easting": round(xy[0], 4), "northing": round(xy[1], 4)},
                "sigma": 0.03,
                "kind": "ground",
                "note": note,
            }
            for name, (xy, note) in points.items()
        ],
        "relocation": None,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, default=Path("results/manifest.json"))
    parser.add_argument("--side", type=float, default=5.0, help="triangle side in metres (tape length)")
    parser.add_argument("--south", type=float, default=25.0, help="distance of A south of the grid centre in metres")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    site = field_test_site(manifest, args.side, args.south)
    args.out.write_text(json.dumps(site, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
