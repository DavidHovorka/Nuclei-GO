"""Refresh the orthophoto crops of already selected control points without selecting the points again.

The ``controlpoints`` step queries the registries again and may pick other points when OpenStreetMap or the cadastre
changed. This script keeps ``site.json`` and the selection as they are and only fetches the crops:

* ``--results results`` (default): crops of the selected ground points in ``results/control_points.geojson``
  into ``results/control_points/``, the ``image`` properties and the ``control_points.images`` key of
  ``results/manifest.json``. The crops are committed with the results, so ``scripts/ipad_install.sh
  --with-results`` (a clean checkout) and an import of the folder from Git bring them to the iPad.
* ``--ntk``: crops of the frozen NTK points (``synthetic/ntk_control_points.json``) into
  ``synthetic/ntk_crops/control_points/``, from where ``scripts/make_ntk_package.py`` copies them into the package
  offline.

Needs the network (ČÚZK orthophoto WMS from ``controlpoints.orthophoto_url`` in ``config.yaml``). Usage::

    python -m scripts.refresh_control_point_crops
    python -m scripts.refresh_control_point_crops --ntk
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from pathlib import Path

from hotspots.config import ControlPointsConfig, load_config
from hotspots.controlpoints import Candidate, write_crops
from hotspots.export import control_point_links, read_geojson
from hotspots.geo import write_json

ROOT = Path(__file__).resolve().parents[1]
NTK_POINTS = ROOT / "synthetic/ntk_control_points.json"
NTK_CROPS = ROOT / "synthetic/ntk_crops"


def selected_ground(document: dict) -> list[Candidate]:
    """Selected ground points of a ``control_points.geojson`` (distant targets have no crop)."""
    points = []
    for feature in document.get("features", []):
        p = feature.get("properties") or {}
        if p.get("kind") == "ground" and p.get("selected"):
            points.append(
                Candidate(
                    id=p["id"],
                    kind="ground",
                    source=p.get("source") or "",
                    easting=float(p["easting"]),
                    northing=float(p["northing"]),
                    sigma_m=float(p["sigma_m"]),
                    quality=p.get("quality"),
                    note=p.get("note") or "",
                    description_url=p.get("description_url"),
                )
            )
    return points


def refresh_results(folder: Path, options: ControlPointsConfig, log: Callable[[str], None] = print) -> dict[str, str]:
    """Fetch the crops of a results folder and link them in its GeoJSON and manifest; returns the linked crops."""
    geojson_path = folder / "control_points.geojson"
    document = read_geojson(geojson_path)
    images = write_crops(options, selected_ground(document), folder, log, preserve_existing=True)
    for feature in document.get("features", []):
        properties = feature.get("properties") or {}
        properties["image"] = images.get(properties.get("id"))
    write_json(geojson_path, document)
    manifest_path = folder / "manifest.json"
    if manifest_path.is_file():
        manifest = read_geojson(manifest_path)
        for key in ("site", "control_points"):
            manifest.pop(key, None)
        manifest.update(control_point_links(folder))
        write_json(manifest_path, manifest)
    log(f"crops: {len(images)} crop(s) in {folder / 'control_points'}")
    return images


def ntk_candidates(path: Path) -> list[Candidate]:
    document = json.loads(path.read_text(encoding="utf-8"))
    return [
        Candidate(
            id=point["id"],
            kind="ground",
            source="",
            easting=float(point["utm"]["easting"]),
            northing=float(point["utm"]["northing"]),
            sigma_m=float(point["sigma"]),
            quality=None,
            note=point.get("note") or "",
        )
        for point in [*document["calibration"], document["independent_check"]]
    ]


def refresh_ntk(
    options: ControlPointsConfig,
    points: Path = NTK_POINTS,
    target: Path = NTK_CROPS,
    log: Callable[[str], None] = print,
) -> dict[str, str]:
    """Fetch the crops of the frozen NTK points into ``target/control_points``; returns ``{id: relative path}``."""
    images = write_crops(options, ntk_candidates(points), target, log, preserve_existing=True)
    log(f"crops: {len(images)} NTK crop(s) in {target / 'control_points'}")
    return images


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    parser.add_argument("--ntk", action="store_true", help="refresh the crops of the frozen NTK points instead")
    args = parser.parse_args(argv)
    options = load_config(args.config).controlpoints
    if not options.orthophoto_url:
        parser.error("controlpoints.orthophoto_url is not set")
    if args.ntk:
        refresh_ntk(options)
    else:
        refresh_results(args.results, options)


if __name__ == "__main__":
    main()
