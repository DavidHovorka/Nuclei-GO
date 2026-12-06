"""Loading and validation of the analysis configuration file.

Every section is optional except ``input``; missing keys take the defaults of the dataclasses below. Unknown keys
are rejected so that a typo never silently falls back to a default. Error messages name the offending key (and,
for nuclides, the validated nuclide name) but never file paths or other values.

Sections and the pipeline level that uses them:

``input``, ``output_dir``  where the data is and where results go
``spectrum``               energy calibration and detector resolution (L2, L3)
``dose``, ``isolines``     dose rate source and isodose levels (L1)
``overview``               basemap of the rough overview figure (L0)
``spectra``                summary spectra and automatic nuclide verdicts (L2)
``nuclides``               candidate nuclides, their energy windows and manual verdicts (L2, L3)
``maps``                   per-nuclide net count rate maps (L3)
``stripping``              removal of Compton cross-talk between nuclide windows (L2, L3)
``view3d``                 DEM, orthophoto and embedded tabletop scene (L4)
``controlpoints``          public control points around the survey area for the AR calibration (L5)
``relocation``             optional rigid move of all layers for the AR demonstration (L4, L5)
``outputs``                optional export formats
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pyproj import CRS
from pyproj.exceptions import CRSError

from .geo import to_lonlat_transformer

DOSE_SOURCES = ("csv", "geotiff", "mean")
# Element symbol, mass number, optional metastable flag: "Cs-137", "Tc-99m". Names are used in output file
# names (maps/<name>_cps.tif), so nothing else is allowed.
NUCLIDE_NAME = re.compile(r"\A[A-Z][a-z]?-[0-9]{1,3}m?\Z")
# Dotted basemap provider name: the built-in "CUZK.Ortofoto" or a contextily/xyzservices name such as
# "OpenStreetMap.Mapnik".
PROVIDER_NAME = re.compile(r"\A[A-Za-z0-9_]+(\.[A-Za-z0-9_]+)*\Z")


class ConfigError(ValueError):
    """Raised when the configuration file is missing values or has invalid ones.

    Messages name the offending key only, never file paths or values, so they are safe to show and log.
    """


@dataclass(frozen=True)
class InputConfig:
    csv: str
    geotiff: str | None
    archive: Path | None
    base_dir: Path
    crs: str

    def resolve(self, name: str) -> Path:
        return self.base_dir / name


@dataclass(frozen=True)
class SpectrumConfig:
    """Energy calibration: channel k covers ``[offset + k * width, offset + (k + 1) * width)`` keV."""

    live_time_s: float = 180.0
    channel_width_kev: float = 3.0
    offset_kev: float = 0.0
    # Relative FWHM at 662 keV; FWHM(E) = fwhm_662_rel * 662 keV * sqrt(E / 662 keV).
    fwhm_662_rel: float = 0.07


@dataclass(frozen=True)
class DoseConfig:
    source: str = "csv"
    smoothing_sigma_m: float = 0.0


@dataclass(frozen=True)
class IsolineConfig:
    levels_usv_h: tuple[float, ...] = (1.0, 10.0, 100.0)


@dataclass(frozen=True)
class OverviewConfig:
    """Level 0. ``basemap`` is a provider name (default: ČÚZK orthophoto); ``None`` draws no basemap (offline)."""

    basemap: str | None = "CUZK.Ortofoto"
    geotiff: bool = True


@dataclass(frozen=True)
class View3DConfig:
    """Level 4 sources and bounded scene sizes; omitted URLs keep generation offline."""

    dem_path: Path | None = None
    dem_url: str | None = None
    dsm_url: str | None = None
    orthophoto_url: str | None = None
    geocode_url: str | None = None
    orthophoto_layer: str = "0"
    # Shown in the Czech viewer as is, so the default is Czech too.
    attribution: str = "Terén a ortofoto: podle nastavených poskytovatelů; data měření: CC BY-SA 4.0"
    margin_m: float = 80.0
    resolution: int = 128
    texture_size: int = 768
    timeout_s: float = 10.0
    # "inline" embeds the vendored Three.js in the HTML (works offline); "cdn" loads it from jsDelivr.
    library: str = "inline"
    # Value grids above this many nodes are pooled by an integer stride (dose: max, nuclides: mean).
    max_grid_nodes: int = 65536
    # At most this many dose peaks are labelled in the viewer.
    max_peaks: int = 6
    # Orthophoto encoding inside the HTML: "jpeg" (small) or "png" (lossless).
    texture_format: str = "jpeg"


VIEW3D_LIBRARIES = ("inline", "cdn")
VIEW3D_TEXTURE_FORMATS = ("jpeg", "png")


def _view3d(raw: dict[str, Any], base_dir: Path) -> View3DConfig:
    defaults = View3DConfig()
    allowed = set(defaults.__dataclass_fields__)
    values = _section(raw, "view3d", allowed)
    options: dict[str, Any] = {}
    for key in ("dem_url", "dsm_url", "orthophoto_url", "geocode_url"):
        value = values.get(key)
        if value is not None and (not isinstance(value, str) or not value.startswith("https://")):
            raise ConfigError(f"'view3d.{key}' must be an HTTPS URL or null")
        options[key] = value
    path = _name("view3d", "dem_path", values.get("dem_path"), required=False)
    options["dem_path"] = base_dir / path if path else None
    for key, upper in (("resolution", 512), ("texture_size", 2048)):
        value = values.get(key, getattr(defaults, key))
        if isinstance(value, bool) or not isinstance(value, int) or not 8 <= value <= upper:
            raise ConfigError(f"'view3d.{key}' must be an integer between 8 and {upper}")
        options[key] = value
    options["orthophoto_layer"] = _name(
        "view3d", "orthophoto_layer", values.get("orthophoto_layer", defaults.orthophoto_layer), required=True
    )
    options["attribution"] = _name(
        "view3d", "attribution", values.get("attribution", defaults.attribution), required=True
    )
    options["margin_m"] = _positive("view3d", "margin_m", values.get("margin_m", defaults.margin_m), True)
    options["timeout_s"] = _positive("view3d", "timeout_s", values.get("timeout_s", defaults.timeout_s))
    for key, choices in (("library", VIEW3D_LIBRARIES), ("texture_format", VIEW3D_TEXTURE_FORMATS)):
        value = values.get(key, getattr(defaults, key))
        if value not in choices:
            raise ConfigError(f"'view3d.{key}' must be one of: {', '.join(choices)}")
        options[key] = value
    for key, lower, upper in (("max_grid_nodes", 1024, 4_194_304), ("max_peaks", 0, 50)):
        value = values.get(key, getattr(defaults, key))
        if isinstance(value, bool) or not isinstance(value, int) or not lower <= value <= upper:
            raise ConfigError(f"'view3d.{key}' must be an integer between {lower} and {upper}")
        options[key] = value
    return View3DConfig(**options)


@dataclass(frozen=True)
class ControlPointsConfig:
    """Public control points with known coordinates around the survey area (see :mod:`hotspots.controlpoints`).

    Offline by default (``network: false`` skips the step, like the null URLs of ``view3d``); ``config.yaml`` turns
    it on. A null URL disables that one source. Distances are in metres: ground points
    are searched ``band_m`` beyond the area edge (up to ``fallback_max_m`` when the band has too few points) and
    distant targets ``target_range_m`` from the area centre.
    """

    network: bool = False
    bodova_pole_url: str | None = "https://ags.cuzk.gov.cz/arcgis/rest/services/BodovaPole/MapServer"
    cadastral_areas_url: str | None = "https://ags.cuzk.gov.cz/arcgis/rest/services/RUIAN/MapServer/7"
    vfk_url: str | None = "https://services.cuzk.gov.cz/vfk/stavy"
    overpass_urls: tuple[str, ...] = (
        "https://overpass-api.de/api/interpreter",
        "https://overpass.private.coffee/api/interpreter",
        "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    )
    orthophoto_url: str | None = "https://ags.cuzk.gov.cz/arcgis1/services/ORTOFOTO/MapServer/WMSServer"
    orthophoto_layer: str = "0"
    band_m: tuple[float, float] = (5.0, 40.0)
    fallback_max_m: float = 100.0
    target_range_m: tuple[float, float] = (500.0, 5000.0)
    hotspot_uSv_h: float = 1.0
    hotspot_clearance_m: float = 5.0
    cadastre_quality_codes: tuple[int, ...] = (3, 4)
    max_ground_points: int = 6
    max_targets: int = 2
    osm_sigma_m: float = 2.0
    crop_size_m: float = 30.0
    crop_pixels: int = 512
    timeout_s: float = 30.0


def _https(key: str, value: Any) -> str | None:
    if value is not None and (not isinstance(value, str) or not value.startswith("https://")):
        raise ConfigError(f"'{key}' must be an HTTPS URL or null")
    return value


def _band(key: str, value: Any) -> tuple[float, float]:
    if not isinstance(value, list) or len(value) != 2:
        raise ConfigError(f"'{key}' must be a list [near, far] in metres")
    near, far = (_number(key, v) for v in value)
    if near < 0 or far <= near:
        raise ConfigError(f"'{key}' must satisfy 0 <= near < far")
    return near, far


def _controlpoints(raw: dict[str, Any]) -> ControlPointsConfig:
    defaults = ControlPointsConfig()
    values = _section(raw, "controlpoints", set(defaults.__dataclass_fields__))
    key = "controlpoints"
    options: dict[str, Any] = {}
    options["network"] = _bool(f"{key}.network", values.get("network", defaults.network))
    for name in ("bodova_pole_url", "cadastral_areas_url", "vfk_url", "orthophoto_url"):
        options[name] = _https(f"{key}.{name}", values.get(name, getattr(defaults, name)))
    urls = values.get("overpass_urls", list(defaults.overpass_urls))
    if urls is None:
        urls = []
    if not isinstance(urls, list):
        raise ConfigError(f"'{key}.overpass_urls' must be a list of HTTPS URLs")
    options["overpass_urls"] = tuple(_https(f"{key}.overpass_urls", url) or "" for url in urls)
    if not all(options["overpass_urls"]):
        raise ConfigError(f"'{key}.overpass_urls' must be a list of HTTPS URLs")
    options["orthophoto_layer"] = _name(
        key, "orthophoto_layer", values.get("orthophoto_layer", defaults.orthophoto_layer), required=True
    )
    options["band_m"] = _band(f"{key}.band_m", values.get("band_m", list(defaults.band_m)))
    options["target_range_m"] = _band(
        f"{key}.target_range_m", values.get("target_range_m", list(defaults.target_range_m))
    )
    options["fallback_max_m"] = _positive(key, "fallback_max_m", values.get("fallback_max_m", defaults.fallback_max_m))
    if options["fallback_max_m"] < options["band_m"][1]:
        raise ConfigError(f"'{key}.fallback_max_m' must not be below the far edge of '{key}.band_m'")
    for name in ("hotspot_uSv_h", "osm_sigma_m", "crop_size_m", "timeout_s"):
        options[name] = _positive(key, name, values.get(name, getattr(defaults, name)))
    options["hotspot_clearance_m"] = _positive(
        key, "hotspot_clearance_m", values.get("hotspot_clearance_m", defaults.hotspot_clearance_m), True
    )
    codes = values.get("cadastre_quality_codes", list(defaults.cadastre_quality_codes))
    if not isinstance(codes, list) or not all(
        isinstance(c, int) and not isinstance(c, bool) and 3 <= c <= 8 for c in codes
    ):
        raise ConfigError(f"'{key}.cadastre_quality_codes' must be a list of quality codes between 3 and 8")
    options["cadastre_quality_codes"] = tuple(sorted(set(codes)))
    for name, low, high in (("max_ground_points", 0, 50), ("max_targets", 0, 5), ("crop_pixels", 64, 2048)):
        value = values.get(name, getattr(defaults, name))
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ConfigError(f"'{key}.{name}' must be an integer between {low} and {high}")
        options[name] = value
    return ControlPointsConfig(**options)


@dataclass(frozen=True)
class SpectraConfig:
    """Level 2: summary spectra and the automatic verdict.

    Grid points are ranked by dose rate; the top ``1 - hot_quantile`` fraction forms the "hot" summed spectrum and
    the bottom ``cold_quantile`` fraction the "cold" one. A nuclide with ``present: auto`` is reported present when
    its detection statistic (a significance in standard deviations, after Gaussian smoothing of the net count rate
    map with ``detection_smoothing_sigma_m``) reaches ``detection_z``.
    """

    hot_quantile: float = 0.95
    cold_quantile: float = 0.30
    detection_z: float = 5.0
    detection_smoothing_sigma_m: float = 2.0


@dataclass(frozen=True)
class EnergyWindow:
    """A photopeak window with a continuum side band on each side, all ``(low, high)`` in keV.

    The continuum under the peak is interpolated linearly between the band centres. Only channels lying wholly
    inside a range are used.
    """

    peak: tuple[float, float]
    left: tuple[float, float]
    right: tuple[float, float]


@dataclass(frozen=True)
class NuclideConfig:
    name: str
    present: bool | None  # None: decided automatically (``present: auto``)
    lines_kev: tuple[float, ...]  # reference lines, used for labelling; windows need not cover all of them
    windows: tuple[EnergyWindow, ...]  # net counts of the nuclide are the sum over its windows
    smoothing_sigma_m: float | None = None  # overrides maps.smoothing_sigma_m for this nuclide
    note: str | None = None  # free text for nuclides.md


@dataclass(frozen=True)
class MapsConfig:
    """Level 3: contours of the net count rate of every configured nuclide.

    ``levels_cps`` is a tuple of levels in counts per second or ``"auto"``; with ``"auto"`` the lowest level is at
    least ``auto_min_sigma`` standard deviations of the smoothed far-field noise. Contour polygons smaller than
    ``min_polygon_area_m2`` (noise islands) are dropped; 0 keeps all.
    """

    smoothing_sigma_m: float = 1.0
    levels_cps: tuple[float, ...] | str = "auto"
    auto_min_sigma: float = 5.0
    min_polygon_area_m2: float = 5.0
    confirm_islands: bool = True  # drop contour islands whose spectrum does not show the nuclide's peaks


@dataclass(frozen=True)
class StrippingConfig:
    """Cross-talk removal between nuclide windows (:mod:`hotspots.stripping`).

    With ``enabled``, the net count rate of every window is corrected for the Compton continuum of each
    higher-energy nuclide whose map reaches ``min_source_z`` standard deviations; the coefficients are fitted on
    the survey itself.
    """

    enabled: bool = True
    min_source_z: float = 10.0


@dataclass(frozen=True)
class EastNorth:
    easting: float
    northing: float


@dataclass(frozen=True)
class LatLon:
    lat: float
    lon: float


@dataclass(frozen=True)
class RelocationConfig:
    """Rigid move for the AR demonstration: ``anchor_source`` (in ``input.crs``) is shown at ``anchor_target``
    (WGS 84) and the layers are rotated clockwise by ``rotation_deg`` about it. No scaling. Results stay in the
    original coordinates; the viewer applies the transform.
    """

    anchor_source: EastNorth
    anchor_target: LatLon
    rotation_deg: float = 0.0


@dataclass(frozen=True)
class OutputsConfig:
    kmz: bool = True  # results.kmz with all layers for Google Earth
    png_overlays: bool = True  # transparent PNG overlays next to the GeoTIFFs (for KMZ and the AR viewer)


@dataclass(frozen=True)
class Config:
    input: InputConfig
    output_dir: Path
    spectrum: SpectrumConfig
    dose: DoseConfig
    isolines: IsolineConfig
    overview: OverviewConfig = OverviewConfig()
    spectra: SpectraConfig = SpectraConfig()
    nuclides: tuple[NuclideConfig, ...] = ()
    maps: MapsConfig = MapsConfig()
    stripping: StrippingConfig = StrippingConfig()
    relocation: RelocationConfig | None = None
    outputs: OutputsConfig = OutputsConfig()
    view3d: View3DConfig = View3DConfig()
    controlpoints: ControlPointsConfig = ControlPointsConfig()

    def nuclide(self, name: str) -> NuclideConfig:
        for nuclide in self.nuclides:
            if nuclide.name == name:
                return nuclide
        raise KeyError(name)

    def map_smoothing_sigma_m(self, nuclide: NuclideConfig) -> float:
        """Smoothing for the maps of ``nuclide``: its own override or ``maps.smoothing_sigma_m``."""
        if nuclide.smoothing_sigma_m is not None:
            return nuclide.smoothing_sigma_m
        return self.maps.smoothing_sigma_m


def _mapping(value: Any, key: str, allowed: set[str], required: bool = False) -> dict[str, Any]:
    if value is None:
        if required:
            raise ConfigError(f"missing section '{key}'")
        return {}
    if not isinstance(value, dict):
        raise ConfigError(f"'{key}' must be a mapping")
    if set(value) - allowed:
        raise ConfigError(f"unknown key in '{key}'; allowed keys: {', '.join(sorted(allowed))}")
    return value


def _section(raw: dict[str, Any], key: str, allowed: set[str], required: bool = False) -> dict[str, Any]:
    value = raw.get(key)
    if value is None and required:
        raise ConfigError(f"missing section '{key}'")
    if value is not None and not isinstance(value, dict):
        raise ConfigError(f"section '{key}' must be a mapping")
    return _mapping(value, key, allowed)


def _number(key: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ConfigError(f"'{key}' must be a finite number")
    try:
        number = float(value)
    except OverflowError:  # an integer literal too large for a float
        raise ConfigError(f"'{key}' must be a finite number") from None
    if not math.isfinite(number):
        raise ConfigError(f"'{key}' must be a finite number")
    return number


def _positive(section: str, key: str, value: Any, allow_zero: bool = False) -> float:
    number = _number(f"{section}.{key}", value)
    if number < 0 or (number == 0 and not allow_zero):
        raise ConfigError(f"'{section}.{key}' must be {'non-negative' if allow_zero else 'positive'}")
    return number


def _fraction(key: str, value: Any) -> float:
    number = _number(key, value)
    if not 0 < number < 1:
        raise ConfigError(f"'{key}' must be between 0 and 1 (exclusive)")
    return number


def _bool(key: str, value: Any) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(f"'{key}' must be true or false")
    return value


def _name(section: str, key: str, value: Any, required: bool) -> str | None:
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip():
        full = f"{section}.{key}" if section else key
        raise ConfigError(f"'{full}' must be a non-empty string")
    return value


def _crs(value: Any) -> str:
    name = _name("input", "crs", value, required=True)
    try:
        crs = CRS.from_user_input(name)
    except CRSError as exc:
        raise ConfigError("'input.crs' is not a valid coordinate reference system") from exc
    if not crs.is_projected:
        raise ConfigError("'input.crs' must be a projected system with coordinates in metres")
    if not crs.axis_info or not all(a.unit_conversion_factor == 1.0 for a in crs.axis_info):
        raise ConfigError("'input.crs' must use coordinates in metres")
    # The grid, the north-up rasters and the overlays assume X grows east and Y grows north. always_xy swaps a
    # north/east system into that order, but keeps a south/west one (EPSG:5513, S-JTSK), which would be mirrored.
    if sorted(a.direction.lower() for a in crs.axis_info[:2]) != ["east", "north"]:
        raise ConfigError("'input.crs' must have east and north axes (for S-JTSK use EPSG:5514, not EPSG:5513)")
    # Exported GeoTIFFs store the CRS by its EPSG code; a custom definition would leave them without a usable CRS.
    if crs.to_epsg() is None:
        raise ConfigError("'input.crs' must be a coordinate reference system with an EPSG code")
    return name


def _levels(key: str, value: Any) -> tuple[float, ...]:
    if not isinstance(value, list) or not value:
        raise ConfigError(f"'{key}' must be a non-empty list")
    section, _, name = key.rpartition(".")
    return tuple(sorted({_positive(section, name, v) for v in value}))


def _range(key: str, value: Any) -> tuple[float, float]:
    if not isinstance(value, list) or len(value) != 2:
        raise ConfigError(f"'{key}' must be a list [low, high] in keV")
    low, high = (_number(key, v) for v in value)
    if low < 0 or high <= low:
        raise ConfigError(f"'{key}' must satisfy 0 <= low < high")
    return low, high


def _overlaps(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def _windows(key: str, value: Any) -> tuple[EnergyWindow, ...]:
    if not isinstance(value, list) or not value:
        raise ConfigError(f"'{key}' must be a non-empty list")
    windows = []
    for i, item in enumerate(value):
        wkey = f"{key}[{i}]"
        raw = _mapping(item, wkey, {"peak", "left", "right"})
        missing = {"peak", "left", "right"} - set(raw)
        if missing:
            raise ConfigError(f"'{wkey}' needs keys: {', '.join(sorted(missing))}")
        peak, left, right = (_range(f"{wkey}.{k}", raw[k]) for k in ("peak", "left", "right"))
        if left[1] > peak[0]:
            raise ConfigError(f"'{wkey}.left' must end at or below the start of the peak range")
        if right[0] < peak[1]:
            raise ConfigError(f"'{wkey}.right' must start at or above the end of the peak range")
        windows.append(EnergyWindow(peak, left, right))
    # Side bands may be shared (a valley between two lines); peaks must not be counted twice or used as continuum.
    for i, a in enumerate(windows):
        for j, b in enumerate(windows):
            if i < j and _overlaps(a.peak, b.peak):
                raise ConfigError(f"'{key}' peak ranges must not overlap")
            if i != j and (_overlaps(a.peak, b.left) or _overlaps(a.peak, b.right)):
                raise ConfigError(f"'{key}' peak ranges must not overlap side bands of other windows")
    return tuple(windows)


def _nuclides(value: Any) -> tuple[NuclideConfig, ...]:
    if value is None:
        return ()
    if not isinstance(value, dict):
        raise ConfigError("section 'nuclides' must be a mapping of nuclide names")
    allowed = {"present", "lines_keV", "windows", "smoothing_sigma_m", "note"}
    nuclides = []
    for name, raw in value.items():
        if not isinstance(name, str) or not NUCLIDE_NAME.match(name):
            raise ConfigError("nuclide names in 'nuclides' must look like 'Cs-137' (symbol-mass number)")
        key = f"nuclides.{name}"
        body = _mapping(raw, key, allowed, required=True)
        present = body.get("present", "auto")
        if present == "auto":
            present = None
        elif not isinstance(present, bool):
            raise ConfigError(f"'{key}.present' must be auto, true or false")
        if "lines_keV" not in body or "windows" not in body:
            raise ConfigError(f"'{key}' needs keys: lines_keV, windows")
        lines = body["lines_keV"]
        if not isinstance(lines, list) or not lines:
            raise ConfigError(f"'{key}.lines_keV' must be a non-empty list")
        sigma = body.get("smoothing_sigma_m")
        note = body.get("note")
        if note is not None and not isinstance(note, str):
            raise ConfigError(f"'{key}.note' must be a string")
        lines_kev = tuple(_positive(key, "lines_keV", v) for v in lines)
        windows = _windows(f"{key}.windows", body["windows"])
        # A line belongs to the peak range that contains it (peakfit.line_groups). On the boundary of two touching
        # ranges it would be fitted in both groups and its area counted twice in the spectral significance.
        if any(sum(w.peak[0] <= line <= w.peak[1] for w in windows) > 1 for line in lines_kev):
            raise ConfigError(f"'{key}.lines_keV' must not lie on the boundary shared by two peak ranges")
        nuclides.append(
            NuclideConfig(
                name=name,
                present=present,
                lines_kev=lines_kev,
                windows=windows,
                smoothing_sigma_m=None if sigma is None else _positive(key, "smoothing_sigma_m", sigma, True),
                note=note.strip() if note else None,
            )
        )
    return tuple(nuclides)


def _relocation(value: Any, crs: str) -> RelocationConfig | None:
    if value is None:
        return None
    raw = _mapping(value, "relocation", {"anchor_source", "anchor_target", "rotation_deg"})
    if "anchor_source" not in raw or "anchor_target" not in raw:
        raise ConfigError("'relocation' needs keys: anchor_source, anchor_target (or set relocation: null)")
    src = _mapping(raw["anchor_source"], "relocation.anchor_source", {"easting", "northing"}, required=True)
    dst = _mapping(raw["anchor_target"], "relocation.anchor_target", {"lat", "lon"}, required=True)
    for key, body, names in (("anchor_source", src, ("easting", "northing")), ("anchor_target", dst, ("lat", "lon"))):
        if set(names) - set(body):
            raise ConfigError(f"'relocation.{key}' needs keys: {', '.join(names)}")
    lat = _number("relocation.anchor_target.lat", dst["lat"])
    lon = _number("relocation.anchor_target.lon", dst["lon"])
    if not -90 <= lat <= 90:
        raise ConfigError("'relocation.anchor_target.lat' must be between -90 and 90")
    if not -180 <= lon <= 180:
        raise ConfigError("'relocation.anchor_target.lon' must be between -180 and 180")
    source = EastNorth(
        _number("relocation.anchor_source.easting", src["easting"]),
        _number("relocation.anchor_source.northing", src["northing"]),
    )
    # The anchor is exported in WGS 84 too; a point the projection cannot map (inf) would only fail at export.
    if not all(math.isfinite(v) for v in to_lonlat_transformer(crs).transform(source.easting, source.northing)):
        raise ConfigError("'relocation.anchor_source' is outside the valid domain of 'input.crs'")
    return RelocationConfig(
        anchor_source=source,
        anchor_target=LatLon(lat, lon),
        rotation_deg=_number("relocation.rotation_deg", raw.get("rotation_deg", 0.0)),
    )


TOP_LEVEL = {
    "controlpoints",
    "view3d",
    "input",
    "output_dir",
    "spectrum",
    "dose",
    "isolines",
    "overview",
    "spectra",
    "nuclides",
    "maps",
    "stripping",
    "relocation",
    "outputs",
}


def parse_config(raw: Any, base_dir: Path) -> Config:
    """Validate a parsed YAML document. Relative paths are resolved against ``base_dir``."""
    if not isinstance(raw, dict):
        raise ConfigError("configuration must be a mapping")
    if set(raw) - TOP_LEVEL:
        raise ConfigError(f"unknown top-level key; allowed keys: {', '.join(sorted(TOP_LEVEL))}")

    inp = _section(raw, "input", {"archive", "csv", "geotiff", "crs"}, required=True)
    archive = _name("input", "archive", inp.get("archive"), required=False)
    input_cfg = InputConfig(
        csv=_name("input", "csv", inp.get("csv"), required=True),
        geotiff=_name("input", "geotiff", inp.get("geotiff"), required=False),
        archive=base_dir / archive if archive else None,
        base_dir=base_dir,
        crs=_crs(inp.get("crs", "EPSG:3045")),
    )

    output_dir = _name("", "output_dir", raw.get("output_dir", "results"), required=True)

    spec = _section(raw, "spectrum", {"live_time_s", "channel_width_kev", "offset_kev", "fwhm_662_rel"})
    defaults = SpectrumConfig()
    spectrum = SpectrumConfig(
        live_time_s=_positive("spectrum", "live_time_s", spec.get("live_time_s", defaults.live_time_s)),
        channel_width_kev=_positive(
            "spectrum", "channel_width_kev", spec.get("channel_width_kev", defaults.channel_width_kev)
        ),
        offset_kev=_number("spectrum.offset_kev", spec.get("offset_kev", defaults.offset_kev)),
        fwhm_662_rel=_fraction("spectrum.fwhm_662_rel", spec.get("fwhm_662_rel", defaults.fwhm_662_rel)),
    )

    dose_raw = _section(raw, "dose", {"source", "smoothing_sigma_m"})
    source = dose_raw.get("source", "csv")
    if source not in DOSE_SOURCES:
        raise ConfigError(f"'dose.source' must be one of: {', '.join(DOSE_SOURCES)}")
    if source in ("geotiff", "mean") and input_cfg.geotiff is None:
        raise ConfigError(f"'dose.source' is {source} but 'input.geotiff' is not set")
    dose = DoseConfig(
        source=source,
        smoothing_sigma_m=_positive("dose", "smoothing_sigma_m", dose_raw.get("smoothing_sigma_m", 0), True),
    )

    iso = _section(raw, "isolines", {"levels_uSv_h"})
    isolines = IsolineConfig(levels_usv_h=_levels("isolines.levels_uSv_h", iso.get("levels_uSv_h", [1, 10, 100])))

    ov = _section(raw, "overview", {"basemap", "geotiff"})
    basemap = ov.get("basemap", OverviewConfig.basemap)
    if basemap is not None and (not isinstance(basemap, str) or not PROVIDER_NAME.match(basemap)):
        raise ConfigError("'overview.basemap' must be a provider name such as CUZK.Ortofoto, or null")

    sp = _section(raw, "spectra", {"hot_quantile", "cold_quantile", "detection_z", "detection_smoothing_sigma_m"})
    sdef = SpectraConfig()
    spectra = SpectraConfig(
        hot_quantile=_fraction("spectra.hot_quantile", sp.get("hot_quantile", sdef.hot_quantile)),
        cold_quantile=_fraction("spectra.cold_quantile", sp.get("cold_quantile", sdef.cold_quantile)),
        detection_z=_positive("spectra", "detection_z", sp.get("detection_z", sdef.detection_z)),
        detection_smoothing_sigma_m=_positive(
            "spectra",
            "detection_smoothing_sigma_m",
            sp.get("detection_smoothing_sigma_m", sdef.detection_smoothing_sigma_m),
            allow_zero=True,
        ),
    )
    if spectra.cold_quantile >= spectra.hot_quantile:
        raise ConfigError("'spectra.cold_quantile' must be below 'spectra.hot_quantile'")

    mp = _section(
        raw, "maps", {"smoothing_sigma_m", "levels_cps", "auto_min_sigma", "min_polygon_area_m2", "confirm_islands"}
    )
    mdef = MapsConfig()
    levels_cps = mp.get("levels_cps", mdef.levels_cps)
    if levels_cps != "auto":
        if not isinstance(levels_cps, list):
            raise ConfigError("'maps.levels_cps' must be a non-empty list or auto")
        levels_cps = _levels("maps.levels_cps", levels_cps)
    maps = MapsConfig(
        smoothing_sigma_m=_positive(
            "maps", "smoothing_sigma_m", mp.get("smoothing_sigma_m", mdef.smoothing_sigma_m), True
        ),
        levels_cps=levels_cps,
        auto_min_sigma=_positive("maps", "auto_min_sigma", mp.get("auto_min_sigma", mdef.auto_min_sigma)),
        min_polygon_area_m2=_positive(
            "maps", "min_polygon_area_m2", mp.get("min_polygon_area_m2", mdef.min_polygon_area_m2), True
        ),
        confirm_islands=_bool("maps.confirm_islands", mp.get("confirm_islands", mdef.confirm_islands)),
    )

    st = _section(raw, "stripping", {"enabled", "min_source_z"})
    stdef = StrippingConfig()
    stripping = StrippingConfig(
        enabled=_bool("stripping.enabled", st.get("enabled", stdef.enabled)),
        min_source_z=_positive("stripping", "min_source_z", st.get("min_source_z", stdef.min_source_z)),
    )

    out = _section(raw, "outputs", {"kmz", "png_overlays"})
    odef = OutputsConfig()
    outputs = OutputsConfig(
        kmz=_bool("outputs.kmz", out.get("kmz", odef.kmz)),
        png_overlays=_bool("outputs.png_overlays", out.get("png_overlays", odef.png_overlays)),
    )

    return Config(
        input=input_cfg,
        output_dir=base_dir / output_dir,
        spectrum=spectrum,
        dose=dose,
        isolines=isolines,
        overview=OverviewConfig(basemap=basemap, geotiff=_bool("overview.geotiff", ov.get("geotiff", True))),
        spectra=spectra,
        nuclides=_nuclides(raw.get("nuclides")),
        maps=maps,
        stripping=stripping,
        relocation=_relocation(raw.get("relocation"), input_cfg.crs),
        outputs=outputs,
        view3d=_view3d(raw, base_dir),
        controlpoints=_controlpoints(raw),
    )


def load_config(path: Path) -> Config:
    if not path.is_file():
        raise ConfigError("configuration file not found")
    with path.open(encoding="utf-8") as handle:
        try:
            raw = yaml.safe_load(handle)
        except (yaml.YAMLError, UnicodeDecodeError) as exc:
            raise ConfigError("configuration file is not valid YAML") from exc
    return parse_config(raw, path.resolve().parent)
