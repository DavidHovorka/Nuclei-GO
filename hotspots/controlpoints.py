"""Public control points with known coordinates around the survey area, prepared for the iPad AR calibration.

GPS gives metres and the compass 10-20 degrees, so the app aligns the radiation map by tapping points whose
coordinates are known from public sources (see ``docs/research/notes/orientace-bez-vstupu/body-dostupne-vsude.md``):

1. ČÚZK geodetic control (``BodovaPole`` ArcGIS REST): detailed points PPBP, trigonometric points ZPBP and
   densification points ZhB, each with a link to its description sheet (místopis).
2. Cadastral boundary points from the VFK exchange file of every cadastral area (k.ú.) touching the search area,
   table ``SOBR`` with the quality code KK. Only the codes in ``controlpoints.cadastre_quality_codes`` are kept;
   points with an empty code are dropped, because an empty code does not reliably mean KK 3.
3. Distant targets from OpenStreetMap (towers, chimneys, masts, high-voltage pylons) 0.5-5 km away; they fix the
   heading, not the position, and are written with ``kind: distantTarget``.

ČÚZK coordinates are in S-JTSK (EPSG:5514). They are converted to EPSG:3045 with the ČÚZK correction grid
(S-JTSK -> S-JTSK/05 table, about 3.5 cm), which PROJ downloads from cdn.proj.org when the network is enabled. Without
the grid the 1 m Helmert transformation is used and its accuracy is added to every point's sigma, with a warning.

Ground points are selected in a band beyond the area edge (default 5-40 m, so they can be reached without entering
the area), away from hotspots, on at least two sides of the area where possible, ranked by sigma and spread.

Outputs (in ``output_dir``): ``control_points.geojson`` (all candidates, WGS 84 geometry plus EPSG:3045 easting and
northing), ``site.json`` for the app (selected points, schema of ``app/HotspotAR/README.md``) and
``control_points/<id>.png`` orthophoto crops with a crosshair at each selected ground point.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import math
import re
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from time import sleep
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import pyproj
from PIL import Image, ImageDraw, ImageFont
from pyproj import Transformer
from pyproj.enums import TransformDirection
from pyproj.transformer import AreaOfInterest, TransformerGroup

from . import __version__
from .config import Config, ControlPointsConfig
from .dataset import SurveyGrid
from .geo import LONLAT_DECIMALS, feature_collection, to_lonlat_transformer, write_atomic, write_json
from .overview import grid_extent

SITE_CRS = "EPSG:3045"
SJTSK = "EPSG:5514"
USER_AGENT = f"hotspots-controlpoints/{__version__}"
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
MM = 3
OVERPASS_RETRY_S = 10.0

# Standard coordinate error of a cadastral point by quality code (Decree 357/2013 Coll., annex, 13.9 and 15.6).
CADASTRE_SIGMA_M = {3: 0.14, 4: 0.26, 5: 0.50, 6: 0.21, 7: 0.50, 8: 1.00}
# ČÚZK geodetic control layers of BodovaPole/MapServer. PPBP with an empty PRESNOST is taken as accuracy class 3.
BODOVA_POLE_LAYERS = {"PPBP": 42, "ZPBP": 18, "ZhB": 38}
BODOVA_POLE_SIGMA_M = {"PPBP": 0.14, "ZPBP": 0.02, "ZhB": 0.02}
BODOVA_POLE_NAMES = {
    "PPBP": "detailed horizontal control point (PPBP)",
    "ZPBP": "trigonometric point (ZPBP)",
    "ZhB": "densification point (ZhB)",
}
LICENCE = "ČÚZK data: CC BY 4.0; OpenStreetMap data: © OpenStreetMap contributors, ODbL 1.0"
SIDES = ("north", "east", "south", "west")


class ControlPointsError(RuntimeError):
    """A source could not be used; messages never contain URLs with coordinates or response bodies."""


@dataclass(frozen=True)
class Area:
    """Axis-aligned survey area in EPSG:3045."""

    west: float
    south: float
    east: float
    north: float

    @property
    def centre(self) -> tuple[float, float]:
        return (self.west + self.east) / 2, (self.south + self.north) / 2

    def offsets(self, easting: float, northing: float) -> tuple[float, float]:
        """Distance beyond the area edge along each axis (0 inside the area's extent on that axis)."""
        dx = max(self.west - easting, 0.0, easting - self.east)
        dy = max(self.south - northing, 0.0, northing - self.north)
        return dx, dy

    def edge_distance(self, easting: float, northing: float) -> float:
        """Distance to the area outline; negative inside the area."""
        dx, dy = self.offsets(easting, northing)
        if dx == 0 and dy == 0:
            return -min(easting - self.west, self.east - easting, northing - self.south, self.north - northing)
        return math.hypot(dx, dy)

    def side(self, easting: float, northing: float) -> str | None:
        """The side of the area a point outside it faces (the larger offset decides at corners)."""
        dx, dy = self.offsets(easting, northing)
        if dx == 0 and dy == 0:
            return None
        if dx > dy:
            return "east" if easting > self.east else "west"
        return "north" if northing > self.north else "south"

    def expanded(self, margin: float) -> Area:
        return Area(self.west - margin, self.south - margin, self.east + margin, self.north + margin)


@dataclass(frozen=True)
class Candidate:
    """A control point candidate in EPSG:3045. ``sigma_m`` includes the coordinate transformation error."""

    id: str
    kind: str  # "ground" or "distantTarget"
    source: str
    easting: float
    northing: float
    sigma_m: float
    quality: str | None
    note: str
    description_url: str | None = None
    prominence: int = 0  # distant targets only: higher is easier to see and identify
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SjtskTransform:
    """S-JTSK (EPSG:5514) to EPSG:3045 conversion with its stated accuracy in metres."""

    convert: Callable[[np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]]
    description: str
    accuracy_m: float
    grid_based: bool


# ------------------------------------------------------------------------------------------------- network


def fetch(url: str, params: dict[str, Any] | None, timeout: float, data: dict[str, Any] | None = None) -> bytes:
    """GET (or POST form ``data``) ``url`` with a generic User-Agent; responses are capped in size."""
    if params:
        url = url + ("&" if "?" in url else "?") + urlencode(params)
    body = urlencode(data).encode("ascii") if data is not None else None
    request = Request(url, data=body, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        payload = response.read(MAX_RESPONSE_BYTES + 1)
    if len(payload) > MAX_RESPONSE_BYTES:
        raise ControlPointsError("response exceeds size limit")
    return payload


def _json(payload: bytes) -> dict[str, Any]:
    try:
        document = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ControlPointsError("response is not JSON") from exc
    if not isinstance(document, dict):
        raise ControlPointsError("response is not a JSON object")
    if "error" in document:
        raise ControlPointsError("service returned an error")
    return document


# ------------------------------------------------------------------------------------------ transformation


CZECH_AREA = AreaOfInterest(12.09, 48.55, 18.86, 51.06)


def sjtsk_transform(network: bool, log: Callable[[str], None] = print) -> SjtskTransform:
    """The most accurate available S-JTSK -> EPSG:3045 transformation.

    PROJ knows the grid-based ČÚZK operation only in the direction EPSG:3045 -> EPSG:5514 (UTM -> ETRS89 -> S-JTSK/05
    -> correction table -> S-JTSK), so its inverse is used. The grid comes from cdn.proj.org with the PROJ network
    enabled; when it is unavailable the 1 m Helmert transformation is returned instead.
    """
    if network:
        previous = pyproj.network.is_network_enabled()
        pyproj.network.set_network_enabled(True)
        try:
            group = TransformerGroup(SITE_CRS, SJTSK, always_xy=True, area_of_interest=CZECH_AREA)
            for transformer in group.transformers:
                if "gridshift" not in transformer.definition or transformer.accuracy is None:
                    continue
                if not 0 < transformer.accuracy < 0.5:
                    continue
                # A grid that cannot be downloaded turns the result into inf; probe a point in Prague.
                probe = transformer.transform(-743100.0, -1041950.0, direction=TransformDirection.INVERSE)
                if not all(math.isfinite(v) for v in probe):
                    continue

                def convert(x: np.ndarray, y: np.ndarray, t: Transformer = transformer) -> tuple[np.ndarray, ...]:
                    previous_inner = pyproj.network.is_network_enabled()
                    pyproj.network.set_network_enabled(True)
                    try:
                        return t.transform(x, y, direction=TransformDirection.INVERSE)
                    finally:
                        pyproj.network.set_network_enabled(previous_inner)

                return SjtskTransform(convert, "S-JTSK/05 correction grid (ČÚZK)", float(transformer.accuracy), True)
        except Exception as exc:  # PROJ raises several types for network and grid problems
            log(f"warning: controlpoints: grid transformation unavailable ({type(exc).__name__})")
        finally:
            pyproj.network.set_network_enabled(previous)
    transformer = Transformer.from_crs(SJTSK, SITE_CRS, always_xy=True)
    accuracy = transformer.accuracy if transformer.accuracy and transformer.accuracy > 0 else 1.0
    log(
        "warning: controlpoints: S-JTSK converted without the ČÚZK correction grid "
        f"(accuracy {accuracy:g} m, added to every ČÚZK point)"
    )
    return SjtskTransform(
        lambda x, y: transformer.transform(x, y), "Helmert S-JTSK to ETRS89 (no grid)", float(accuracy), False
    )


def _sjtsk_envelope(area: Area) -> tuple[float, float, float, float]:
    """EPSG:5514 envelope (xmin, ymin, xmax, ymax) enclosing ``area`` (a Helmert conversion is accurate enough)."""
    to_sjtsk = Transformer.from_crs(SITE_CRS, SJTSK, always_xy=True)
    eastings = np.linspace(area.west, area.east, 5)
    northings = np.linspace(area.south, area.north, 5)
    e, n = np.meshgrid(eastings, northings)
    x, y = to_sjtsk.transform(e.ravel(), n.ravel())
    pad = 5.0  # covers the difference to the grid-based transformation
    return float(x.min()) - pad, float(y.min()) - pad, float(x.max()) + pad, float(y.max()) + pad


def _combined_sigma(sigma: float, transform: SjtskTransform) -> float:
    return round(math.hypot(sigma, transform.accuracy_m), MM)


# ------------------------------------------------------------------------------------------ ČÚZK BodovaPole


def _number_text(value: Any) -> str:
    text = str(value).strip()
    return text[:-2] if text.endswith(".0") else text


def parse_bodova_pole(kind: str, document: dict[str, Any], transform: SjtskTransform) -> list[Candidate]:
    """Candidates from one ArcGIS REST ``query`` response (geometry in EPSG:5514)."""
    features = document.get("features")
    if not isinstance(features, list):
        raise ControlPointsError("unexpected BodovaPole response")
    rows = []
    for feature in features:
        attributes = feature.get("attributes") or {}
        geometry = feature.get("geometry") or {}
        x, y = geometry.get("x"), geometry.get("y")
        if not isinstance(x, int | float) or not isinstance(y, int | float):
            continue
        rows.append((attributes, float(x), float(y)))
    if not rows:
        return []
    eastings, northings = transform.convert(np.array([r[1] for r in rows]), np.array([r[2] for r in rows]))
    candidates = []
    for (attributes, _, _), easting, northing in zip(rows, eastings, northings, strict=True):
        if not (math.isfinite(easting) and math.isfinite(northing)):
            continue
        number = _number_text(attributes.get("CISLO", ""))
        prefix = attributes.get("CISLO_KU") if kind == "PPBP" else attributes.get("ZTLTL")
        ident = f"{kind}-{_number_text(prefix)}-{number}" if prefix not in (None, "") else f"{kind}-{number}"
        sigma = BODOVA_POLE_SIGMA_M[kind]
        quality = None
        precision = attributes.get("PRESNOST")
        if kind == "PPBP":
            if isinstance(precision, int) and precision in CADASTRE_SIGMA_M:
                sigma = CADASTRE_SIGMA_M[precision]
                quality = f"PRESNOST {precision}"
            else:
                quality = "PRESNOST empty (taken as 3)"
        url = attributes.get("GEODETICKE_UDAJE")
        url = url if isinstance(url, str) and url.startswith("https://") else None
        area_name = attributes.get("NAZEV_KU")
        where = f" in {area_name}" if isinstance(area_name, str) and area_name.strip() else ""
        note = f"{BODOVA_POLE_NAMES[kind]} {ident.split('-', 1)[1]}{where}; find the mark using its description sheet"
        candidates.append(
            Candidate(
                id=ident,
                kind="ground",
                source=f"CUZK BodovaPole {kind}",
                easting=float(easting),
                northing=float(northing),
                sigma_m=_combined_sigma(sigma, transform),
                quality=quality,
                note=note,
                description_url=url,
            )
        )
    return candidates


def query_bodova_pole(
    options: ControlPointsConfig, envelope: tuple[float, ...], transform: SjtskTransform, log: Callable[[str], None]
) -> list[Candidate]:
    candidates: list[Candidate] = []
    for kind, layer in BODOVA_POLE_LAYERS.items():
        try:
            document = _json(
                fetch(
                    f"{options.bodova_pole_url.rstrip('/')}/{layer}/query",
                    {
                        "geometry": ",".join(f"{v:.2f}" for v in envelope),
                        "geometryType": "esriGeometryEnvelope",
                        "inSR": 5514,
                        "spatialRel": "esriSpatialRelIntersects",
                        "outFields": "*",
                        "returnGeometry": "true",
                        "outSR": 5514,
                        "f": "json",
                    },
                    options.timeout_s,
                )
            )
            found = parse_bodova_pole(kind, document, transform)
            if document.get("exceededTransferLimit"):
                log(f"warning: controlpoints: BodovaPole {kind}: result truncated by the service")
            log(f"controlpoints: BodovaPole {kind}: {len(found)} point(s)")
            candidates.extend(found)
        except Exception as exc:
            log(f"warning: controlpoints: BodovaPole {kind} unavailable ({type(exc).__name__})")
    return candidates


# ---------------------------------------------------------------------------------------------- cadastre


def parse_cadastral_areas(document: dict[str, Any]) -> list[int]:
    codes = []
    for feature in document.get("features") or []:
        code = (feature.get("attributes") or {}).get("kod")
        if isinstance(code, int) and not isinstance(code, bool) and 100000 <= code <= 999999:
            codes.append(code)
    return sorted(set(codes))


def _vfk_members(payload: bytes) -> Iterable[bytes]:
    """Lines of the ``.vfk`` member of a VFK ZIP archive (or of a plain VFK file)."""
    if payload[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            names = [n for n in archive.namelist() if n.lower().endswith(".vfk")]
            if not names:
                raise ControlPointsError("VFK archive has no .vfk member")
            info = archive.getinfo(names[0])
            if info.file_size > 8 * MAX_RESPONSE_BYTES:
                raise ControlPointsError("VFK member exceeds size limit")
            with archive.open(info) as member:
                yield from member
    else:
        yield from io.BytesIO(payload)


def parse_vfk_points(
    payload: bytes,
    envelope: tuple[float, ...],
    transform: SjtskTransform,
    quality_codes: Iterable[int],
) -> tuple[list[Candidate], dict[str, int]]:
    """Boundary points of table ``SOBR`` inside the EPSG:5514 ``envelope``.

    VFK stores S-JTSK as positive Y (west) and X (south); EPSG:5514 is (-Y, -X). Only rows of the current state
    (``STAV_DAT`` 0) with a quality code in ``quality_codes`` are returned; the counts by quality code of all rows
    in the envelope are returned too, so a missing code shows up in the log.
    """
    xmin, ymin, xmax, ymax = envelope
    accepted = set(quality_codes)
    columns: list[str] | None = None
    rows: list[tuple[str, str, str, int, float, float]] = []
    counts: dict[str, int] = {}
    for raw in _vfk_members(payload):
        if raw.startswith(b"&BSOBR;"):
            # Header: &BSOBR;ID N30;STAV_DAT N2;... -> column names without types.
            columns = [part.split(b" ")[0].decode("ascii", "replace") for part in raw.rstrip(b"\r\n").split(b";")[1:]]
            continue
        if not raw.startswith(b"&DSOBR;") or columns is None:
            continue
        values = dict(zip(columns, raw.rstrip(b"\r\n").decode("ascii", "replace").split(";")[1:], strict=False))
        try:
            x = -float(values["SOURADNICE_Y"])
            y = -float(values["SOURADNICE_X"])
        except (KeyError, ValueError):
            continue
        if not (xmin <= x <= xmax and ymin <= y <= ymax) or values.get("STAV_DAT", "0").strip() not in ("0", ""):
            continue
        code_text = values.get("KODCHB_KOD", "").strip()
        counts[code_text or "empty"] = counts.get(code_text or "empty", 0) + 1
        if not code_text.isdigit() or int(code_text) not in accepted or int(code_text) not in CADASTRE_SIGMA_M:
            continue
        rows.append(
            (
                values.get("KATUZE_KOD", "").strip(),
                values.get("CISLO_ZPMZ", "").strip(),
                values.get("CISLO_BODU", "").strip(),
                int(code_text),
                x,
                y,
            )
        )
    if columns is None:
        raise ControlPointsError("VFK file has no SOBR table")
    if not rows:
        return [], counts
    eastings, northings = transform.convert(np.array([r[4] for r in rows]), np.array([r[5] for r in rows]))
    candidates = []
    for (area_code, zpmz, number, code, _, _), easting, northing in zip(rows, eastings, northings, strict=True):
        label = f"{zpmz}-{number}" if zpmz else number
        candidates.append(
            Candidate(
                id=f"KN-{area_code}-{label}",
                kind="ground",
                source="CUZK cadastre VFK SOBR",
                easting=float(easting),
                northing=float(northing),
                sigma_m=_combined_sigma(CADASTRE_SIGMA_M[code], transform),
                quality=f"KK {code}",
                note=(
                    f"cadastral boundary point {label} (quality code {code}); a building, wall or fence corner at "
                    "ground level, check on the orthophoto crop"
                ),
            )
        )
    return candidates, counts


def _today() -> dt.date:
    return dt.date.today()


def _vfk_months(today: dt.date, count: int = 4) -> list[str]:
    """VFK states are published per month (``YYYYMM01``); the newest may not be out yet."""
    months = []
    year, month = today.year, today.month
    for _ in range(count):
        months.append(f"{year:04d}{month:02d}01")
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return months


def query_cadastre(
    options: ControlPointsConfig,
    envelope: tuple[float, ...],
    transform: SjtskTransform,
    log: Callable[[str], None],
    today: dt.date | None = None,
) -> list[Candidate]:
    try:
        areas = parse_cadastral_areas(
            _json(
                fetch(
                    f"{options.cadastral_areas_url.rstrip('/')}/query",
                    {
                        "geometry": ",".join(f"{v:.2f}" for v in envelope),
                        "geometryType": "esriGeometryEnvelope",
                        "inSR": 5514,
                        "spatialRel": "esriSpatialRelIntersects",
                        "outFields": "kod",
                        "returnGeometry": "false",
                        "f": "json",
                    },
                    options.timeout_s,
                )
            )
        )
    except Exception as exc:
        log(f"warning: controlpoints: cadastral areas unavailable ({type(exc).__name__})")
        return []
    if len(areas) > 6:
        log(f"warning: controlpoints: {len(areas)} cadastral areas, only the first 6 are read")
        areas = areas[:6]
    candidates: list[Candidate] = []
    for code in areas:
        payload = None
        for month in _vfk_months(today or _today()):
            try:
                payload = fetch(f"{options.vfk_url.rstrip('/')}/{month}/{code}.zip", None, options.timeout_s * 4)
                break
            except Exception:
                continue
        if payload is None:
            log(f"warning: controlpoints: VFK of cadastral area {code} unavailable")
            continue
        try:
            found, counts = parse_vfk_points(payload, envelope, transform, options.cadastre_quality_codes)
        except Exception as exc:
            log(f"warning: controlpoints: VFK of cadastral area {code} unreadable ({type(exc).__name__})")
            continue
        summary = ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) or "none"
        log(f"controlpoints: cadastre {code}: {len(found)} usable point(s); quality codes near the area: {summary}")
        candidates.extend(found)
    return candidates


# --------------------------------------------------------------------------------------------------- OSM


def overpass_query(lon: float, lat: float, radius_m: float) -> str:
    around = f"(around:{radius_m:.0f},{lat:.6f},{lon:.6f})"
    return (
        "[out:json][timeout:60];("
        f'nwr["man_made"~"^(tower|chimney|mast)$"]{around};'
        f'nwr["power"="tower"]{around};'
        ");out center tags;"
    )


def _height(tags: dict[str, str]) -> float | None:
    match = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(m)?\s*$", tags.get("height", ""))
    return float(match.group(1)) if match else None


def osm_prominence(tags: dict[str, str]) -> int:
    """How well a feature can be seen and identified from afar: 0 (not used) to 5."""
    height = _height(tags)
    kind = tags.get("man_made") or ("pylon" if tags.get("power") == "tower" else "")
    tower_type = tags.get("tower:type", "")
    if tower_type in ("lighting", "ventilation") or (kind == "chimney" and (height is None or height < 15)):
        return 0  # floodlight masts, vents and rooftop chimneys are everywhere and easy to confuse
    score = 1
    if height is not None:
        score += 2 if height >= 30 else 1 if height >= 15 else 0
    if tower_type in ("communication", "bell_tower", "observation") or kind == "pylon":
        score += 1
    if tags.get("name"):
        score += 1  # a named landmark is easier to identify in the field
    return score


def parse_osm(
    document: dict[str, Any], to_site: Transformer, centre: tuple[float, float], sigma_m: float
) -> list[Candidate]:
    candidates = []
    for element in document.get("elements") or []:
        tags = element.get("tags") or {}
        position = element.get("center") or element
        lat, lon = position.get("lat"), position.get("lon")
        if not isinstance(lat, int | float) or not isinstance(lon, int | float):
            continue
        easting, northing = to_site.transform(float(lon), float(lat))
        if not (math.isfinite(easting) and math.isfinite(northing)):
            continue
        kind = tags.get("man_made") or ("high-voltage pylon" if tags.get("power") == "tower" else "structure")
        tower_type = tags.get("tower:type", "").replace("_", " ")
        label = f"{tower_type} {kind}" if tower_type and not tower_type.endswith(kind) else tower_type or kind
        name = tags.get("name")
        height = _height(tags)
        distance = math.hypot(easting - centre[0], northing - centre[1])
        bearing = math.degrees(math.atan2(easting - centre[0], northing - centre[1])) % 360
        details = [f"'{name}'" if name else None, f"{height:g} m tall" if height else None]
        note = (
            f"{label} {' '.join(d for d in details if d)}".strip()
            + f", {distance / 1000:.1f} km at grid bearing {bearing:.0f} deg from the area centre;"
            " confirm in the camera that it is visible and aim at its axis"
        )
        osm_type, osm_id = element.get("type", "node"), element.get("id")
        candidates.append(
            Candidate(
                id=f"OSM-{osm_type[0].upper()}{osm_id}",
                kind="distantTarget",
                source="OpenStreetMap",
                easting=float(easting),
                northing=float(northing),
                sigma_m=sigma_m,
                quality=", ".join(f"{k}={tags[k]}" for k in ("man_made", "power", "tower:type", "height") if k in tags),
                note=note,
                description_url=f"https://www.openstreetmap.org/{osm_type}/{osm_id}" if osm_id is not None else None,
                prominence=osm_prominence(tags),
            )
        )
    return candidates


def query_osm(options: ControlPointsConfig, area: Area, log: Callable[[str], None]) -> list[Candidate]:
    centre = area.centre
    lon, lat = to_lonlat_transformer(SITE_CRS).transform(*centre)
    query = overpass_query(lon, lat, options.target_range_m[1])
    to_site = Transformer.from_crs("EPSG:4326", SITE_CRS, always_xy=True)
    # Public Overpass servers are often at capacity (HTTP 429/502/504), so every server is tried twice.
    for attempt in range(2):
        for url in options.overpass_urls:
            try:
                document = _json(fetch(url, None, options.timeout_s * 3, data={"data": query}))
                found = parse_osm(document, to_site, centre, options.osm_sigma_m)
                log(f"controlpoints: OpenStreetMap: {len(found)} tower(s), chimney(s), mast(s) and pylon(s)")
                return found
            except Exception as exc:
                log(f"warning: controlpoints: Overpass server unavailable ({type(exc).__name__})")
        if attempt == 0 and options.overpass_urls:
            sleep(OVERPASS_RETRY_S)
    log("warning: controlpoints: no distant targets (OpenStreetMap unavailable)")
    return []


# ------------------------------------------------------------------------------------------------ selection


@dataclass(frozen=True)
class Assessment:
    """Where a candidate lies relative to the area and whether it may be used."""

    edge_distance_m: float
    side: str | None
    distance_m: float  # from the area centre
    bearing_deg: float  # grid bearing from the area centre, clockwise from grid north
    hotspot_distance_m: float | None  # to the nearest grid node above the hotspot threshold
    band: str | None  # "preferred", "fallback" or None (ground points outside both bands)
    eligible: bool
    reason: str | None  # why an ineligible candidate is not used


def hotspot_nodes(grid: SurveyGrid, dose: np.ndarray, threshold: float) -> np.ndarray:
    """EPSG:3045 coordinates (n, 2) of the grid nodes whose dose rate exceeds ``threshold`` uSv/h."""
    rows, cols = np.nonzero(np.nan_to_num(dose, nan=-np.inf) > threshold)
    return np.column_stack([grid.easting[cols], grid.northing[rows]]) if rows.size else np.empty((0, 2))


def assess(candidate: Candidate, area: Area, hot: np.ndarray, options: ControlPointsConfig) -> Assessment:
    centre = area.centre
    de, dn = candidate.easting - centre[0], candidate.northing - centre[1]
    distance = math.hypot(de, dn)
    bearing = math.degrees(math.atan2(de, dn)) % 360
    edge = area.edge_distance(candidate.easting, candidate.northing)
    side = area.side(candidate.easting, candidate.northing)
    hotspot = None
    if hot.size:
        hotspot = float(np.min(np.hypot(hot[:, 0] - candidate.easting, hot[:, 1] - candidate.northing)))
    if candidate.kind == "distantTarget":
        low, high = options.target_range_m
        if not low <= distance <= high:
            return Assessment(edge, side, distance, bearing, hotspot, None, False, "outside the target range")
        if candidate.prominence <= 0:
            return Assessment(edge, side, distance, bearing, hotspot, None, False, "not prominent enough")
        return Assessment(edge, side, distance, bearing, hotspot, None, True, None)
    near, far = options.band_m
    band = "preferred" if near <= edge <= far else "fallback" if near <= edge <= options.fallback_max_m else None
    if edge < 0:
        reason = "inside the survey area"
    elif band is None:
        reason = "outside the search band"
    elif hotspot is not None and hotspot < options.hotspot_clearance_m:
        reason = "too close to a hotspot"
    else:
        reason = None
    return Assessment(edge, side, distance, bearing, hotspot, band, reason is None, reason)


def select_ground(
    candidates: list[Candidate], assessments: dict[str, Assessment], options: ControlPointsConfig
) -> list[Candidate]:
    """Greedy choice: new sides first, then the lowest sigma, then the largest spread; preferred band first.

    The fallback band (up to ``fallback_max_m``) is used only while the preferred band covers fewer than two sides
    or holds fewer than two points.
    """
    eligible = [c for c in candidates if c.kind == "ground" and assessments[c.id].eligible]
    preferred = [c for c in eligible if assessments[c.id].band == "preferred"]
    pool = preferred
    if len(preferred) < 2 or len({assessments[c.id].side for c in preferred}) < 2:
        pool = eligible
    chosen: list[Candidate] = []
    sides: set[str | None] = set()
    min_separation = 5.0  # metres; closer points add little geometry
    while len(chosen) < options.max_ground_points:
        best_key, best = None, None
        for candidate in pool:
            if candidate in chosen:
                continue
            spread = min(
                (math.hypot(candidate.easting - c.easting, candidate.northing - c.northing) for c in chosen),
                default=math.inf,
            )
            if spread < min_separation:
                continue
            a = assessments[candidate.id]
            key = (
                a.side in sides,
                a.band != "preferred",
                candidate.sigma_m,
                -min(spread, 1e6),
                a.edge_distance_m,
                candidate.id,
            )
            if best_key is None or key < best_key:
                best_key, best = key, candidate
        if best is None:
            break
        chosen.append(best)
        sides.add(assessments[best.id].side)
    return chosen


def select_targets(
    candidates: list[Candidate], assessments: dict[str, Assessment], options: ControlPointsConfig
) -> list[Candidate]:
    """The most prominent distant targets near 2 km, at least 30 degrees apart in bearing."""
    eligible = [c for c in candidates if c.kind == "distantTarget" and assessments[c.id].eligible]
    ranked = sorted(eligible, key=lambda c: (-c.prominence, abs(assessments[c.id].distance_m - 2000), c.id))
    chosen: list[Candidate] = []
    for candidate in ranked:
        if len(chosen) >= options.max_targets:
            break
        bearing = assessments[candidate.id].bearing_deg
        if all(abs((bearing - assessments[c.id].bearing_deg + 180) % 360 - 180) >= 30 for c in chosen):
            chosen.append(candidate)
    return chosen


def dedupe(candidates: Iterable[Candidate]) -> list[Candidate]:
    seen: dict[str, int] = {}
    result = []
    for candidate in candidates:
        count = seen.get(candidate.id, 0)
        seen[candidate.id] = count + 1
        result.append(candidate if count == 0 else replace(candidate, id=f"{candidate.id}-{count + 1}"))
    return result


# --------------------------------------------------------------------------------------------------- outputs


def safe_file_name(ident: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", ident)


def candidates_geojson(
    candidates: list[Candidate],
    assessments: dict[str, Assessment],
    selected: list[Candidate],
    images: dict[str, str],
    transform: SjtskTransform,
) -> dict[str, Any]:
    to_lonlat = to_lonlat_transformer(SITE_CRS)
    rank = {c.id: i + 1 for i, c in enumerate(selected)}
    features = []
    for c in candidates:
        a = assessments[c.id]
        lon, lat = to_lonlat.transform(c.easting, c.northing)
        features.append(
            {
                "type": "Feature",
                "id": c.id,
                "properties": {
                    "id": c.id,
                    "kind": c.kind,
                    "source": c.source,
                    "sigma_m": c.sigma_m,
                    "quality": c.quality,
                    "note": c.note,
                    "description_url": c.description_url,
                    "easting": round(c.easting, MM),
                    "northing": round(c.northing, MM),
                    "edge_distance_m": round(a.edge_distance_m, 1),
                    "side": a.side,
                    "distance_m": round(a.distance_m, 1),
                    "bearing_deg": round(a.bearing_deg, 2),
                    "azimuth_sigma_deg": round(math.degrees(c.sigma_m / a.distance_m), 4) if a.distance_m else None,
                    "hotspot_distance_m": None if a.hotspot_distance_m is None else round(a.hotspot_distance_m, 1),
                    "band": a.band,
                    "prominence": c.prominence if c.kind == "distantTarget" else None,
                    "eligible": a.eligible,
                    "reason": a.reason,
                    "selected": c.id in rank,
                    "rank": rank.get(c.id),
                    "image": images.get(c.id),
                },
                "geometry": {
                    "type": "Point",
                    "coordinates": [round(float(lon), LONLAT_DECIMALS), round(float(lat), LONLAT_DECIMALS)],
                },
            }
        )
    return feature_collection(
        features,
        crs_projected=SITE_CRS,
        transformation={
            "description": transform.description,
            "accuracy_m": transform.accuracy_m,
            "grid_based": transform.grid_based,
        },
        licence=LICENCE,
        tool_version=__version__,
    )


def site_document(area: Area, selected: list[Candidate]) -> dict[str, Any]:
    """``site.json`` in the schema of ``app/HotspotAR/README.md`` (decoded by ``SitePackage.load``)."""
    east, north = area.centre
    return {
        "schemaVersion": 1,
        "origin": {"easting": round(east, MM), "northing": round(north, MM)},
        "controlPoints": [
            {
                "id": c.id,
                "utm": {"easting": round(c.easting, MM), "northing": round(c.northing, MM)},
                "sigma": c.sigma_m,
                "kind": c.kind,
                "note": c.note,
            }
            for c in selected
        ],
        "relocation": None,
    }


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """DejaVu Sans shipped with matplotlib (has Czech letters and arrows), else Pillow's default font."""
    try:
        from matplotlib import font_manager

        return ImageFont.truetype(font_manager.findfont("DejaVu Sans", fallback_to_default=True), size)
    except (ImportError, OSError, ValueError):
        return ImageFont.load_default(size)


CROP_DIR = "control_points"
# ČÚZK publishes Ortofoto ČR as open data under CC BY 4.0 (since 1 July 2023); the crop is an adapted work.
CROP_ATTRIBUTION = "© ČÚZK, CC BY 4.0"


def crop_path(ident: str) -> str:
    """Path of a control point crop relative to the results folder, as linked in the manifest."""
    return f"{CROP_DIR}/{safe_file_name(ident)}.png"


def render_crop(rgb: np.ndarray, label: str, crop_size_m: float) -> bytes:
    """PNG of an orthophoto crop with a two-tone crosshair (gap at the point), a 10 m bar and attribution."""
    image = Image.fromarray(rgb.astype(np.uint8), "RGB")
    draw = ImageDraw.Draw(image)
    size = image.width
    c = size / 2
    gap, arm = size * 0.02, size * 0.12
    for colour, width in (((0, 0, 0), 5), ((255, 220, 0), 2)):
        for sign in (-1, 1):
            draw.line([(c + sign * gap, c), (c + sign * (gap + arm), c)], fill=colour, width=width)
            draw.line([(c, c + sign * gap), (c, c + sign * (gap + arm))], fill=colour, width=width)
        draw.ellipse([c - gap * 2.5, c - gap * 2.5, c + gap * 2.5, c + gap * 2.5], outline=colour, width=width)
    font = _font(max(12, size // 32))
    bar = size * 10 / crop_size_m
    y = size - size * 0.06
    draw.rectangle([0, y - size * 0.05, size, size], fill=(0, 0, 0))
    draw.line([(size * 0.03, y), (size * 0.03 + bar, y)], fill=(255, 255, 255), width=3)
    draw.text((size * 0.03 + bar + 6, y - size * 0.03), "10 m   N ↑", fill=(255, 255, 255), font=font)
    draw.text((size * 0.03, size * 0.02), label, fill=(255, 220, 0), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
    draw.text((size * 0.6, y - size * 0.03), CROP_ATTRIBUTION, fill=(255, 255, 255), font=font)
    # A 256-colour palette keeps the committed crops at roughly 120-150 kB instead of 200-250 kB.
    paletted = image.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    buffer = io.BytesIO()
    paletted.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def fetch_crop(options: ControlPointsConfig, candidate: Candidate) -> np.ndarray:
    half = options.crop_size_m / 2
    size = options.crop_pixels
    payload = fetch(
        options.orthophoto_url,
        {
            "service": "WMS",
            "version": "1.1.1",  # 1.1.1 keeps easting, northing order in bbox for EPSG:3045
            "request": "GetMap",
            "layers": options.orthophoto_layer,
            "styles": "",
            "srs": SITE_CRS,
            "bbox": ",".join(
                f"{v:.3f}"
                for v in (
                    candidate.easting - half,
                    candidate.northing - half,
                    candidate.easting + half,
                    candidate.northing + half,
                )
            ),
            "width": size,
            "height": size,
            "format": "image/png",
        },
        options.timeout_s,
    )
    with Image.open(io.BytesIO(payload)) as image:
        if image.size != (size, size):
            raise ControlPointsError("unexpected WMS image dimensions")
        return np.asarray(image.convert("RGB"))


def write_crops(
    options: ControlPointsConfig,
    points: Iterable[Candidate],
    out: Path,
    log: Callable[[str], None] = print,
    *,
    preserve_existing: bool = False,
) -> dict[str, str]:
    """Replace the crops in ``out/control_points`` with fresh ones of ``points``; returns ``{id: relative path}``.

    With preserve_existing, a working crop and its link stay until an atomic replacement succeeds. Otherwise
    stale crops are cleared; a crop that cannot be fetched is left out, so links never reference missing files.
    """
    if not preserve_existing:
        for stale in (out / CROP_DIR).glob("*.png"):  # crops of an earlier run or another site
            stale.unlink()
    images: dict[str, str] = {}
    for candidate in points:
        path = crop_path(candidate.id)
        if preserve_existing and (out / path).is_file():
            images[candidate.id] = path
        if not options.orthophoto_url:
            continue
        try:
            rgb = fetch_crop(options, candidate)
            write_atomic(out / path, render_crop(rgb, candidate.id, options.crop_size_m))
            images[candidate.id] = path
        except Exception as exc:
            log(f"warning: controlpoints: orthophoto crop of {candidate.id} unavailable ({type(exc).__name__})")
    return images


def grid_area(grid: SurveyGrid) -> Area:
    """The survey area as in ``manifest.json`` ``grid.bounds_projected`` (half a step beyond the outer nodes)."""
    west, east, south, north = grid_extent(grid)
    return Area(west, south, east, north)


def build_control_points(
    config: Config,
    grid: SurveyGrid,
    dose: np.ndarray,
    log: Callable[[str], None] = print,
    transform: SjtskTransform | None = None,
    today: dt.date | None = None,
) -> dict[str, Any] | None:
    """Find, select and write the control points; returns a summary, or ``None`` when the step was skipped."""
    options = config.controlpoints
    if not options.network:
        log("controlpoints: network disabled (controlpoints.network: false); nothing written")
        return None
    if config.input.crs.upper() != SITE_CRS:
        log(f"warning: controlpoints: needs input.crs {SITE_CRS} (the site.json system); nothing written")
        return None
    if config.relocation is not None:
        # The points stay at the surveyed site, away from the moved layers, and the relocation: null of a site.json
        # next to the manifest would replace the manifest relocation in the app.
        log("controlpoints: skipped with a relocation; calibrate on points at the new place (site.json of your own)")
        return None
    area = grid_area(grid)
    out = config.output_dir
    transform = transform or sjtsk_transform(True, log)
    envelope = _sjtsk_envelope(area.expanded(options.fallback_max_m))

    candidates: list[Candidate] = []
    if options.bodova_pole_url:
        candidates += query_bodova_pole(options, envelope, transform, log)
    if options.cadastral_areas_url and options.vfk_url:
        candidates += query_cadastre(options, envelope, transform, log, today)
    if options.overpass_urls:
        candidates += query_osm(options, area, log)
    candidates = dedupe(candidates)

    hot = hotspot_nodes(grid, dose, options.hotspot_uSv_h)
    assessments = {c.id: assess(c, area, hot, options) for c in candidates}
    # Rooftop chimneys, floodlight masts and features out of range are not candidates; leave them out of the file.
    candidates = [c for c in candidates if c.kind == "ground" or assessments[c.id].eligible]
    ground = select_ground(candidates, assessments, options)
    targets = select_targets(candidates, assessments, options)
    selected = ground + targets

    images = write_crops(options, ground, out, log)

    write_json(out / "control_points.geojson", candidates_geojson(candidates, assessments, selected, images, transform))
    write_json(out / "site.json", site_document(area, selected))

    sides = sorted({assessments[c.id].side for c in ground if assessments[c.id].side})
    baseline = max(
        (math.hypot(a.easting - b.easting, a.northing - b.northing) for a in ground for b in ground), default=0.0
    )
    fallback = [c.id for c in ground if assessments[c.id].band == "fallback"]
    for c in selected:
        a = assessments[c.id]
        where = (
            f"{a.edge_distance_m:.0f} m {a.side} of the area"
            if c.kind == "ground"
            else f"{a.distance_m / 1000:.1f} km at {a.bearing_deg:.0f} deg"
        )
        log(f"controlpoints: selected {c.id} ({c.kind}, sigma {c.sigma_m:g} m, {where})")
    if len(ground) < 2:
        log(f"warning: controlpoints: only {len(ground)} ground point(s); the app needs two for a calibration")
    elif len(sides) < 2:
        log("warning: controlpoints: ground points on one side only; heading accuracy will be poor")
    if fallback:
        log(
            f"warning: controlpoints: {len(fallback)} point(s) lie beyond {options.band_m[1]:g} m from the area "
            "(fallback band)"
        )
    log(
        f"controlpoints: written control_points.geojson ({len(candidates)} candidates), site.json "
        f"({len(ground)} ground, {len(targets)} distant) and {len(images)} orthophoto crop(s)"
    )
    return {
        "candidates": len(candidates),
        "ground": [c.id for c in ground],
        "targets": [c.id for c in targets],
        "sides": sides,
        "baseline_m": round(baseline, 1),
        "fallback": fallback,
        "images": images,
        "transformation": transform.description,
    }
