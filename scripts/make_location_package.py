"""Build synthetic AR and tabletop demo packages for Czech presentation locations."""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import itertools
import json
import math
import re
import shutil
import sys
from pathlib import Path

# Support both documented forms: python -m scripts.make_location_package and python scripts/make_location_package.py.
ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402
from matplotlib.path import Path as PolygonPath  # noqa: E402
from pyproj import Transformer  # noqa: E402

from hotspots import __version__  # noqa: E402
from hotspots import controlpoints as cp  # noqa: E402
from hotspots.config import InputConfig, load_config  # noqa: E402
from hotspots.geo import write_json  # noqa: E402
from hotspots.pipeline import run  # noqa: E402
from scripts import make_ntk_package as ntk  # noqa: E402
from scripts.compare_ntk_sites import CandidateArea, query_osm_ground  # noqa: E402
from scripts.package_common import _sha256, flag_synthetic, grid_centre, test_marker, write_zip  # noqa: E402
from synthgen.cli import DEFAULT_REFERENCE, _learn  # noqa: E402
from synthgen.generation import generate  # noqa: E402
from synthgen.scene import Scene, load_scene, parse_scene  # noqa: E402

OUTPUT_ROOT = ROOT / "synthetic/output"
CATALOG = ROOT / "locations.yaml"
NOTICE = (
    "SYNTHETIC / NOT MEASURED: radiation values generated for software and AR testing. "
    "These values say nothing about radiation at this location. Control points retain their real coordinates."
)
TO_SITE = Transformer.from_crs(4326, 3045, always_xy=True)
TO_WGS = Transformer.from_crs(3045, 4326, always_xy=True)


def validate_centre(centre: tuple[float, float]) -> tuple[float, float]:
    """Reject foreign locations offline using a frozen public-domain Natural Earth country outline."""
    lon, lat = TO_WGS.transform(*centre)
    geometry = json.loads((ROOT / "synthetic/czech_coverage.geojson").read_text())["geometry"]
    polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    # The map boundary is cartographic. A small tolerance avoids rejecting points precisely on its line.
    inside = any(
        PolygonPath(rings[0]).contains_point((lon, lat), radius=0.002)
        and not any(PolygonPath(hole).contains_point((lon, lat)) for hole in rings[1:])
        for rings in polygons
    )
    if not all(math.isfinite(v) for v in (*centre, lon, lat)) or not inside:
        raise ValueError("the centre is outside Czech coverage; choose a location in the Czech Republic")
    return centre


def parse_centre(text: str) -> tuple[float, float]:
    """Accept latitude,longitude in degrees or easting,northing in EPSG:3045 metres."""
    try:
        first, second = (float(v.strip()) for v in text.split(","))
        if not all(math.isfinite(v) for v in (first, second)):
            raise ValueError("the centre must be finite")
        centre = TO_SITE.transform(second, first) if abs(first) <= 90 and abs(second) <= 180 else (first, second)
        return validate_centre(centre)
    except ValueError as exc:
        message = str(exc) if "coverage" in str(exc) or "finite" in str(exc) else "expected lat,lon or E,N (EPSG:3045)"
        raise argparse.ArgumentTypeError(message) from None


def scaled_scene(template: Scene, centre: tuple[float, float], size: float) -> Scene:
    """Scale grid and relative source positions uniformly, preserving strengths and background."""
    validate_centre(centre)
    if not math.isfinite(size) or not 1 <= size <= 500:
        raise ValueError("size must be between 1 and 500 metres")
    scale = size / template.grid.width_m
    width, height = size, template.grid.height_m * scale
    intervals = max(1, round(width / template.grid.step_m))
    step = width / intervals
    raw = {
        "description": NOTICE,
        "seed": template.seed,
        "origin": {"e": round(centre[0] - width / 2, 3), "n": round(centre[1] - height / 2, 3)},
        "size_m": [width, height],
        "step_m": step,
        "row_order": template.row_order,
        "background_scale": template.background_scale,
        "sources": [
            {
                "nuclide": s.nuclide,
                "x_m": (s.e - template.grid.x0) * scale,
                "y_m": (s.n - template.grid.y0) * scale,
                "strength": s.strength,
            }
            for s in template.sources
        ],
    }
    return parse_scene(raw, name="synthetic-location")


def select_points(
    candidates: list[cp.Candidate], centre: tuple[float, float]
) -> tuple[list[cp.Candidate], cp.Candidate | None]:
    """Prefer surveyed marks, then a long calibration baseline, reserving a separate check where possible."""
    nearby = [
        c
        for c in cp.dedupe(candidates)
        if c.kind == "ground"
        and math.dist((c.easting, c.northing), centre) <= 150
        and math.isfinite(c.sigma_m)
        and c.sigma_m > 0
    ]
    surveyed = [c for c in nearby if c.source != "OSM"]
    pool = surveyed if len(surveyed) >= 2 else nearby
    pairs = [
        (a, b)
        for a, b in itertools.combinations(pool, 2)
        if math.dist((a.easting, a.northing), (b.easting, b.northing)) >= 20
    ]
    if not pairs:
        raise ValueError("no usable calibration pair within 150 m; check network services or choose a nearby centre")
    pair = max(
        pairs,
        key=lambda p: (
            sum(c.source != "OSM" for c in p),
            math.dist((p[0].easting, p[0].northing), (p[1].easting, p[1].northing))
            / math.hypot(p[0].sigma_m, p[1].sigma_m),
        ),
    )
    rest = [
        c
        for c in nearby
        if c not in pair and all(math.dist((c.easting, c.northing), (p.easting, p.northing)) >= 20 for p in pair)
    ]
    check = min(rest, key=lambda c: (c.source == "OSM", math.dist((c.easting, c.northing), centre)), default=None)
    return list(pair), check


def fetch_points(centre, options, log=print):
    """Query ČÚZK first; use explicitly labelled OSM ground features only if a usable pair is unavailable."""
    transform = cp.sjtsk_transform(True, log)
    east, north = centre
    area = cp.Area(east - 150, north - 150, east + 150, north + 150)
    messages = []
    candidates = cp.query_bodova_pole(options, cp._sjtsk_envelope(area), transform, messages.append)
    try:
        select_points(candidates, centre)
    except ValueError:
        candidates += cp.query_cadastre(options, cp._sjtsk_envelope(area), transform, messages.append)
    try:
        select_points(candidates, centre)
    except ValueError:
        log("warning: insufficient ČÚZK marks; trying OSM fallback (sigma 3 m, approximate volunteer coordinates)")
        lon, lat = TO_WGS.transform(*centre)
        records, snapshot = query_osm_ground(options, CandidateArea("site", "site", lon, lat, ""), TO_SITE, log)
        candidates += [
            cp.Candidate(
                id=r["id"],
                kind="ground",
                source="OSM",
                easting=r["easting"],
                northing=r["northing"],
                sigma_m=3,
                quality=None,
                note=f"OSM FALLBACK: {r['kind']}; volunteer coordinates, sigma 3 m; verify on site.",
                description_url=r["url"],
                extra={"snapshot": snapshot},
            )
            for r in records or []
        ]
    for message in messages:
        log(message)
    pair, check = select_points(candidates, centre)
    return (
        pair,
        check,
        {
            "queried_at": dt.datetime.now(dt.UTC).isoformat(),
            "messages": messages,
            "transformation": transform.description,
            "licence": cp.LICENCE,
        },
    )


def frozen_points(path: Path, centre):
    """Read either a previous generic snapshot or the established NTK snapshot."""
    document = json.loads(path.read_text())
    if "calibration" in document:
        calibration, check, provenance = ntk.load_control_points(path, centre)
        points = [
            cp.Candidate(
                id=p["id"],
                kind=p["kind"],
                source="ČÚZK",
                easting=p["utm"]["easting"],
                northing=p["utm"]["northing"],
                sigma_m=p["sigma"],
                quality=None,
                note=p.get("note", ""),
                description_url=ntk.description_url(p.get("note", "")),
            )
            for p in [*calibration, check]
        ]
        return points[:2], points[2], provenance
    points = [cp.Candidate(**p) for p in document["calibration_points"]]
    check = cp.Candidate(**document["check_point"]) if document.get("check_point") else None
    validate_centre(centre)
    if len(points) != 2 or any(
        math.dist((p.easting, p.northing), centre) > 150 for p in [*points, *([check] if check else [])]
    ):
        raise ValueError("frozen control points do not match this centre; fetch fresh points")
    select_points(points, centre)
    return points, check, document.get("provenance", {})


def build_package(
    output: Path,
    *,
    name: str,
    centre,
    size=36,
    scenario=ntk.SCENARIO,
    control_points=None,
    model=None,
    config=None,
    log=print,
) -> Path:
    """Generate one complete package without modifying source datasets or reusing stale output."""
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise ValueError("name must be a lowercase slug with letters, digits and single hyphens")
    scene = scaled_scene(load_scene(scenario), centre, size)
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("output must be absent or an empty directory; choose a new --out")
    base = config or load_config(ROOT / "config.yaml")
    pair, check, provenance = (
        frozen_points(control_points, centre) if control_points else fetch_points(centre, base.controlpoints, log)
    )
    if check is None:
        log("warning: no independent check point available; verify calibration on site before demonstration")
    if check and not check.id.startswith("CHECK-"):
        check = dataclasses.replace(
            check, id="CHECK-" + check.id, note="INDEPENDENT CHECK, do not sample. " + check.note
        )
    selected = [*pair, *([check] if check else [])]
    output.mkdir(parents=True, exist_ok=True)
    write_json(
        output / "control-points.json",
        {
            "calibration_points": [dataclasses.asdict(p) for p in pair],
            "check_point": dataclasses.asdict(check) if check else None,
            "provenance": provenance,
        },
    )
    model = model if model is not None else _learn(DEFAULT_REFERENCE)
    dataset, package = output / "dataset", output / "ipad" / f"{name.upper()}-SYNTHETIC-DATA"
    generate(scene, model, dataset)
    package.mkdir(parents=True)
    east, north = grid_centre(scene)
    site = cp.site_document(cp.Area(east, north, east, north), selected)
    site.update(synthetic=True, markers=[test_marker(scene)])
    write_json(package / "site.json", site)
    # Committed NTK crops remain available offline; other crops are downloaded opportunistically.
    images = {}
    for p in selected:
        source = ntk.CROPS / cp.crop_path(p.id)
        if source.is_file():
            (package / cp.CROP_DIR).mkdir(exist_ok=True)
            shutil.copyfile(source, package / cp.crop_path(p.id))
            images[p.id] = cp.crop_path(p.id)
    images.update(
        cp.write_crops(
            base.controlpoints, [p for p in selected if p.id not in images], package, log, preserve_existing=True
        )
    )
    features = []
    for p in selected:
        lon, lat = TO_WGS.transform(p.easting, p.northing)
        features.append(
            {
                "type": "Feature",
                "id": p.id,
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {
                    "id": p.id,
                    "kind": p.kind,
                    "source": p.source,
                    "sigma_m": p.sigma_m,
                    "note": p.note,
                    "description_url": p.description_url,
                    "selected": True,
                    "easting": p.easting,
                    "northing": p.northing,
                    "image": images.get(p.id),
                },
            }
        )
    write_json(
        package / "control_points.geojson", {"type": "FeatureCollection", "features": features, "licence": cp.LICENCE}
    )
    cfg = dataclasses.replace(
        base,
        input=InputConfig("Hackathon_data.csv", "Complete_dose_map.tif", None, dataset.resolve(), "EPSG:3045"),
        output_dir=package,
        overview=dataclasses.replace(base.overview, basemap=None),
        controlpoints=dataclasses.replace(base.controlpoints, network=False),
        relocation=None,
    )
    run(cfg, [*ntk.STEPS, "view3d"], log)
    flag_synthetic(package, NOTICE)
    truth = package / "synthetic_truth"
    shutil.copytree(dataset / "truth", truth)
    shutil.copyfile(scenario, truth / "template.json")
    (package / "README-SYNTHETIC-DATA.txt").write_text(NOTICE + "\n", encoding="utf-8")
    write_zip(package, package.parent / f"{package.name}.zip")
    write_json(
        output / "package-build.json",
        {
            "name": name,
            "synthetic": True,
            "notice": NOTICE,
            "tool_version": __version__,
            "grid_centre": {"easting": east, "northing": north},
            "size_m": size,
            "scenario_sha256": _sha256(scenario),
            "model_reference_sha256": model.reference_sha256,
            "calibration_ids": [p.id for p in pair],
            "independent_check_id": check.id if check else None,
            "registry_provenance": provenance,
            "files_sha256": {str(p.relative_to(output)): _sha256(p) for p in sorted(output.rglob("*")) if p.is_file()},
        },
    )
    log(f"AR: {package}; tabletop: {package / 'view3d/index.html'}")
    return package


def load_locations(path=CATALOG):
    records = yaml.safe_load(path.read_text(encoding="utf-8"))["locations"]
    if not isinstance(records, list) or len({r["name"] for r in records}) != len(records):
        raise ValueError("locations must be a list with unique names")
    return records


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name")
    parser.add_argument("--center", type=parse_centre, metavar="lat,lon|E,N")
    parser.add_argument("--size", type=float, default=None)
    parser.add_argument("--scenario", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--locations", type=Path, default=CATALOG)
    args = parser.parse_args(argv)
    if args.all and any((args.name, args.center, args.size is not None, args.scenario)):
        parser.error("--all cannot be combined with single-location options")
    if not args.all and not args.name:
        parser.error("provide --name or --all")
    try:
        catalog = load_locations(args.locations)
        records = catalog if args.all else [next((r for r in catalog if r["name"] == args.name), {"name": args.name})]
        for record in records:
            if record.get("pending"):
                print(f"pending location skipped: {record['name']}")
                continue
            if record.get("results"):
                if any((args.center, args.size is not None, args.scenario)):
                    raise ValueError("existing results cannot be recentered or regenerated")
                source = (ROOT / record["results"]).resolve()
                if not (source / "manifest.json").is_file():
                    raise ValueError("the existing results manifest is missing")
                print(f"existing results (unchanged): {source}; tabletop: {source / 'view3d/index.html'}")
                if not (source / "view3d/index.html").is_file():
                    print("warning: existing tabletop HTML is absent; see docs/lokality.md to prepare it separately")
                continue
            centre = args.center or parse_centre(str(record.get("center", "")))
            output = (args.out / record["name"] if args.all and args.out else args.out) or OUTPUT_ROOT / record["name"]
            output = output.resolve()
            if not output.is_relative_to(OUTPUT_ROOT.resolve()) or output == OUTPUT_ROOT.resolve():
                raise ValueError("output must be a subdirectory of synthetic/output/ (ignored by Git)")
            frozen = ROOT / record["control_points"] if record.get("control_points") and args.center is None else None
            build_package(
                output,
                name=record["name"],
                centre=centre,
                size=args.size if args.size is not None else record.get("size", 36),
                scenario=args.scenario or ntk.SCENARIO,
                control_points=frozen,
            )
    except (ValueError, argparse.ArgumentTypeError, OSError) as exc:
        # Source names, paths and raw parser values may contain private data.
        parser.error(
            str(exc) if isinstance(exc, ValueError) else "location build failed; check inputs and service availability"
        )


if __name__ == "__main__":
    main()
