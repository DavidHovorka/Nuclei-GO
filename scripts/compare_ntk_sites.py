"""Compare public calibration points on the two candidate test areas in front of NTK (Prague 6 - Dejvice).

Both areas are searched with the same radius. ČÚZK geodetic control points (BodovaPole PPBP/ZPBP/ZhB) and cadastral
points come from the same queries as the ``controlpoints`` pipeline step (with the ČÚZK correction grid when PROJ can
download it). OpenStreetMap features use the same tag filter as the iPad's nearby control point lookup
(``NearbyRegistries.overpassQuery`` in ``app/HotspotCore``): small ground-level objects such as street lamps,
hydrants and manhole covers. A failed source is reported as ``null`` with its error, never as an empty list.

Usage (needs network; writes into the ignored ``synthetic/output/``)::

    python -m scripts.compare_ntk_sites --out synthetic/output/ntk-inventory.json
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import itertools
import json
import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pyproj import Transformer

from hotspots import controlpoints as cp
from hotspots.config import ControlPointsConfig

RADIUS_M = 120.0
APP_RADIUS_M = 50.0  # NearbySelection.displayRadius on the iPad
OSM_SIGMA_M = 3.0  # NearbyRegistries.osmSigma on the iPad
SITE_CRS = "EPSG:3045"
OVERPASS_PAUSE_S = 20.0


@dataclass(frozen=True)
class CandidateArea:
    key: str
    label: str
    lon: float
    lat: float
    description: str


# Centres of a 36 x 36 m test grid on each side. "Park" is the paved pedestrian zone of Technická at entrance NTK 1
# (south-west facade, lawns towards Park Jaroslava Meda); "universities" is Studentská at entrance NTK 4 (south-east
# facade, facing the ČVUT Faculty of Mechanical Engineering building).
CANDIDATES = (
    CandidateArea(
        "park",
        "park side (NTK 1, Technická pedestrian zone)",
        14.390100045,
        50.103529639,
        "paved forecourt at entrance NTK 1 (OSM node 2904943991) with lawns towards Park Jaroslava Meda",
    ),
    CandidateArea(
        "universities",
        "university side (NTK 4, Studentská)",
        14.39115,
        50.10350,
        "Studentská street at entrance NTK 4 (OSM node 9565724286) facing the ČVUT Faculty of Mechanical Engineering",
    ),
)

# Same filters as NearbyRegistries.overpassQuery (app/HotspotCore/Sources/HotspotCore/NearbyControlPoints.swift).
OSM_FILTERS = (
    '["man_made"="survey_point"]',
    '["manhole"]',
    '["emergency"="fire_hydrant"]',
    '["highway"="street_lamp"]',
    '["power"~"^(pole|tower)$"]',
    '["historic"~"^(boundary_stone|wayside_cross)$"]',
)


def overpass_query(lon: float, lat: float, radius_m: float) -> str:
    around = f"(around:{radius_m:.0f},{lat:.6f},{lon:.6f})"
    return "[out:json][timeout:25];(" + "".join(f"node{f}{around};" for f in OSM_FILTERS) + ");out body 200;"


def osm_kind(tags: dict[str, str]) -> str | None:
    """Mirror of NearbyRegistries.osmKind."""
    if tags.get("man_made") == "survey_point":
        return "survey point"
    if "manhole" in tags:
        return "manhole cover"
    if tags.get("emergency") == "fire_hydrant":
        return "underground hydrant cover" if tags.get("fire_hydrant:type") == "underground" else "fire hydrant"
    if tags.get("historic") == "boundary_stone":
        return "boundary stone"
    if tags.get("historic") == "wayside_cross":
        return "wayside cross"
    if tags.get("power") == "tower":
        return "power pylon"
    if tags.get("power") == "pole":
        return "power pole"
    if tags.get("highway") == "street_lamp":
        return "street lamp"
    return None


def parse_overpass(document: dict[str, Any], to_site: Transformer) -> list[dict[str, Any]]:
    if not isinstance(document.get("elements"), list) or "remark" in document:
        raise cp.ControlPointsError("incomplete Overpass response")
    found = []
    for element in document["elements"]:
        tags = element.get("tags") or {}
        lat, lon, ident = element.get("lat"), element.get("lon"), element.get("id")
        kind = osm_kind(tags)
        if element.get("type") != "node" or kind is None or not isinstance(ident, int):
            continue
        if not isinstance(lat, int | float) or not isinstance(lon, int | float):
            continue
        easting, northing = to_site.transform(float(lon), float(lat))
        if not (math.isfinite(easting) and math.isfinite(northing)):
            continue
        found.append(
            {
                "id": f"OSM-{ident}",
                "kind": kind,
                "ref": tags.get("ref"),
                "easting": round(float(easting), 3),
                "northing": round(float(northing), 3),
                "sigma_m": OSM_SIGMA_M,
                "url": f"https://www.openstreetmap.org/node/{ident}",
            }
        )
    return found


def _error(exc: Exception) -> str:
    code = getattr(exc, "code", None)
    return f"{type(exc).__name__} {code}" if isinstance(code, int) else type(exc).__name__


def query_osm_ground(
    options: ControlPointsConfig,
    area: CandidateArea,
    to_site: Transformer,
    log: Callable[[str], None],
    rounds: int = 3,
    pause: Callable[[float], None] = time.sleep,
) -> tuple[list[dict[str, Any]] | None, str | None]:
    """Public Overpass servers are often at capacity, so every server is tried in several rounds."""
    query = overpass_query(area.lon, area.lat, RADIUS_M)
    for round_index in range(rounds):
        if round_index:
            pause(OVERPASS_PAUSE_S)
        for url in options.overpass_urls:
            try:
                document = json.loads(cp.fetch(url, None, options.timeout_s * 2, {"data": query}))
                found = parse_overpass(document, to_site)
                snapshot = (document.get("osm3s") or {}).get("timestamp_osm_base")
                log(f"OpenStreetMap ({url}): {len(found)} ground feature(s)")
                return found, snapshot
            except Exception as exc:  # network, HTTP and parse errors are all reported the same way
                log(f"warning: OpenStreetMap ({url}) unavailable ({_error(exc)})")
    return None, None


def _candidate_dict(candidate: cp.Candidate) -> dict[str, Any]:
    keep = ("id", "kind", "source", "sigma_m", "quality", "description_url")
    record = {key: value for key, value in dataclasses.asdict(candidate).items() if key in keep}
    record.update(easting=round(candidate.easting, 3), northing=round(candidate.northing, 3))
    return record


def circular(points: list[dict[str, Any]], centre: tuple[float, float]) -> list[dict[str, Any]]:
    """Points within RADIUS_M of ``centre``, sorted by identifier, with their distance."""
    kept = []
    for point in sorted(points, key=lambda p: p["id"]):
        distance = math.hypot(point["easting"] - centre[0], point["northing"] - centre[1])
        if distance <= RADIUS_M:
            kept.append({**point, "distance_m": round(distance, 1)})
    return kept


def distribution(points: list[dict[str, Any]], centre: tuple[float, float]) -> dict[str, Any]:
    """How well points surround the centre: 90 degree quadrants occupied and the longest baseline."""
    quadrants = sorted(
        {
            int((math.degrees(math.atan2(p["easting"] - centre[0], p["northing"] - centre[1])) % 360) // 90)
            for p in points
        }
    )
    baseline = max(
        (
            math.dist((a["easting"], a["northing"]), (b["easting"], b["northing"]))
            for a, b in itertools.combinations(points, 2)
        ),
        default=0.0,
    )
    return {"quadrants": [("NE", "SE", "SW", "NW")[q] for q in quadrants], "max_baseline_m": round(baseline, 1)}


def summarise(site: dict[str, Any]) -> dict[str, Any]:
    centre = tuple(site["centre_utm"])
    geodetic = site["geodetic"] or []
    cadastral = site["cadastral"] or []
    osm = site["osm_ground"] or []

    def near(points: list[dict[str, Any]], radius: float) -> int:
        return sum(p["distance_m"] <= radius for p in points)

    return {
        "geodetic": len(geodetic) if site["geodetic"] is not None else None,
        "geodetic_within_app_radius": near(geodetic, APP_RADIUS_M),
        "cadastral": len(cadastral) if site["cadastral"] is not None else None,
        "cadastral_within_app_radius": near(cadastral, APP_RADIUS_M),
        "osm_ground": len(osm) if site["osm_ground"] is not None else None,
        "osm_ground_within_app_radius": near(osm, APP_RADIUS_M),
        "osm_with_ref": sum(1 for p in osm if p.get("ref")),
        "geodetic_distribution": distribution(geodetic, centre),
        "nearest_geodetic_m": min((p["distance_m"] for p in geodetic), default=None),
    }


def score(summary: dict[str, Any]) -> tuple:
    """Ranking key: surveyed marks (σ ≈ 0.14 m) before OSM features (σ ≈ 3 m).

    Marks within the iPad lookup radius count first: the app lists only those, and a short walk keeps the AR tracking
    drift small. Then all surveyed marks in the search radius, how many sides of the area they cover, the longest
    baseline between them and finally the OSM ground features.
    """
    dist = summary["geodetic_distribution"]
    return (
        summary["geodetic_within_app_radius"] + summary["cadastral_within_app_radius"],
        (summary["geodetic"] or 0) + (summary["cadastral"] or 0),
        len(dist["quadrants"]),
        dist["max_baseline_m"],
        summary["osm_ground_within_app_radius"],
        summary["osm_ground"] or 0,
    )


def choose(sites: dict[str, dict[str, Any]]) -> str | None:
    """The best area, or None when the ČÚZK sources failed for any area (counts would not be comparable).

    Missing OpenStreetMap data does not block the choice; it is listed in ``incomplete_sources``.
    """
    if any(site[key] is None for site in sites.values() for key in ("geodetic", "cadastral")):
        return None
    ranked = sorted(sites, key=lambda key: score(sites[key]["summary"]), reverse=True)
    if len(ranked) > 1 and score(sites[ranked[0]]["summary"]) == score(sites[ranked[1]]["summary"]):
        return None
    return ranked[0]


def compare_sites(
    options: ControlPointsConfig | None = None,
    transform: cp.SjtskTransform | None = None,
    now: dt.datetime | None = None,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    options = options or ControlPointsConfig(network=True, timeout_s=30)
    to_site = Transformer.from_crs("EPSG:4326", SITE_CRS, always_xy=True)
    report: dict[str, Any] = {
        "queried_at": (now or dt.datetime.now(dt.UTC)).isoformat(timespec="seconds"),
        "radius_m": RADIUS_M,
        "app_radius_m": APP_RADIUS_M,
        "licence": cp.LICENCE,
        "osm_filter": "same as NearbyRegistries.overpassQuery on the iPad",
        "sites": {},
    }
    transform_messages: list[str] = []
    transform = transform or cp.sjtsk_transform(True, transform_messages.append)
    report.update(
        transformation=transform.description,
        transformation_accuracy_m=transform.accuracy_m,
        transformation_messages=transform_messages,
    )
    for area in CANDIDATES:
        east, north = to_site.transform(area.lon, area.lat)
        box = cp.Area(east - RADIUS_M, north - RADIUS_M, east + RADIUS_M, north + RADIUS_M)
        envelope = cp._sjtsk_envelope(box)
        messages: list[str] = []
        geodetic = cp.query_bodova_pole(options, envelope, transform, messages.append)
        cadastral = cp.query_cadastre(options, envelope, transform, messages.append, (now or dt.datetime.now()).date())
        osm, snapshot = query_osm_ground(options, area, to_site, messages.append)

        bodova_failed = any(f"BodovaPole {kind} unavailable" in m for kind in cp.BODOVA_POLE_LAYERS for m in messages)
        cadastre_failed = any("cadastral areas unavailable" in m or "VFK of cadastral area" in m for m in messages)
        site = {
            "label": area.label,
            "description": area.description,
            "centre_lonlat": [area.lon, area.lat],
            "centre_utm": [round(east, 3), round(north, 3)],
            "geodetic": None if bodova_failed else circular([_candidate_dict(c) for c in geodetic], (east, north)),
            "cadastral": None if cadastre_failed else circular([_candidate_dict(c) for c in cadastral], (east, north)),
            "osm_ground": None if osm is None else circular(osm, (east, north)),
            "osm_snapshot": snapshot,
            "messages": messages,
        }
        site["summary"] = summarise(site)
        report["sites"][area.key] = site
        log(f"{area.key}: {json.dumps(site['summary'], ensure_ascii=False)}")
    keys = list(report["sites"])
    shared = set.intersection(*({p["id"] for p in report["sites"][k]["geodetic"] or []} for k in keys))
    report["shared_geodetic_ids"] = sorted(shared)
    report["chosen"] = choose(report["sites"])
    report["incomplete_sources"] = sorted(
        f"{key}:{source}"
        for key, site in report["sites"].items()
        for source in ("geodetic", "cadastral", "osm_ground")
        if site[source] is None
    )
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("synthetic/output/ntk-inventory.json"))
    args = parser.parse_args(argv)
    report = compare_sites()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"chosen: {report['chosen']}; report written to {args.out}")


if __name__ == "__main__":
    main()
