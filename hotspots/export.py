"""Exports for viewers: ``manifest.json`` (the contract for the AR viewer) and ``results.kmz`` (Google Earth).

All paths in the manifest are relative to the results directory and use ``/``. Every raster layer covers the
survey grid: one pixel per grid node, north-up, extent half a grid step beyond the outermost nodes. Its position
is given as a quad of WGS 84 corners (``quad_lonlat``: south-west, south-east, north-east, north-west, the order of
KML ``gx:LatLonQuad``); in a projected CRS the grid is a rectangle, in lon/lat it is a slightly rotated
quadrilateral, so a viewer should map the image onto the quad rather than onto a lon/lat bounding box.

Colours are explicit RGBA bins (:class:`hotspots.colors.ColorScale`), never colormap names. The manifest has no
timestamps, so the same input gives the same file. Results stay in the original coordinates; ``relocation``
tells the viewer how to move them for a demonstration elsewhere.

Manifest schema (``schema_version`` 1)::

    schema, schema_version, tool_version
    crs:        {source, source_epsg, geographic: "EPSG:4326"}
    grid:       {ncols, nrows, step_m: [east, north], measured_nodes, missing_nodes, first_node_projected,
                 bounds_projected: {west, south, east, north}, quad_lonlat,
                 quad_lonlat_order: ["SW", "SE", "NE", "NW"], raster_orientation: "north-up", centre_lonlat}
    survey:     {live_time_s, detector_height_m}
    relocation: null | {anchor_source: {easting, northing}, anchor_source_lonlat, anchor_target: {lat, lon},
                 rotation_deg, rotation_sense: "clockwise", rotation_frame: "local_enu_true_north",
                 rotation_pivot: "anchor_target"}
    verdicts:   [{nuclide, present, method, score}]
    layers:     [raster | polygons], each with id, kind, title, quantity, unit
                (per-nuclide layers also carry nuclide, present, verdict_method, baseline_cps;
                 per-nuclide polygon layers also carry noise_cps)
        raster:   geotiff {path, value_range: {min, max}, nodata: "NaN"},
                  overlay {path, quantity, color_scale} | null, quad_lonlat
        polygons: geojson {path, level_property}, levels, levels_reached, styles [{level, rgba}]
    documents:  {name: path} of the other result files that exist (figures, reports)
"""

from __future__ import annotations

import io
import json
import math
import zipfile
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import numpy as np

from . import __version__
from .colors import DOSE_SCALE, ColorScale, kml_color
from .config import Config
from .dataset import DatasetError, SurveyGrid
from .geo import to_lonlat_transformer, write_atomic
from .maps import NuclideMap
from .overview import grid_extent
from .raster import crs_epsg
from .verdicts import NuclideVerdict

SCHEMA = "hotspots-results-manifest"
SCHEMA_VERSION = 1
LONLAT_DECIMALS = 8
MM = 4  # decimals of projected coordinates (0.1 mm)
DOCUMENTS = {
    "view3d": "view3d/index.html",
    "view3d_scene": "view3d/scene.json",
    "overview": "rough.png",
    "overview_geotiff": "overview_geotiff.png",
    "overview_geotiff_raster": "overview_geotiff_uSv_h.tif",
    "isolines_figure": "isolines_total.png",
    "isolines_summary": "isolines_total_summary.json",
    "summary_spectrum": "summary_spectrum.png",
    "hot_vs_cold_spectra": "hot_vs_cold_spectra.png",
    "nuclide_fits": "nuclide_fits.png",
    "nuclides_report": "nuclides.md",
    "nuclides_verdicts": "nuclides.json",
    "nuclide_maps_figure": "maps/nuclide_maps.png",
    "kmz": "results.kmz",
    "control_points": "control_points.geojson",
    "site": "site.json",
}
# Pipeline step that writes each document; the manifest lists only documents written in the current run, so a
# reused output directory never links reports of an earlier dataset or configuration.
DOCUMENT_STEPS = {
    "view3d": "view3d",
    "view3d_scene": "view3d",
    "overview": "overview",
    "overview_geotiff": "overview_geotiff",
    "overview_geotiff_raster": "overview_geotiff",
    "isolines_figure": "isolines",
    "isolines_summary": "isolines",
    "summary_spectrum": "spectra",
    "hot_vs_cold_spectra": "spectra",
    "nuclide_fits": "spectra",
    "nuclides_report": "spectra",
    "nuclides_verdicts": "spectra",
    "nuclide_maps_figure": "maps",
    "kmz": "export",
    "control_points": "controlpoints",
    "site": "controlpoints",
}
KML_FILL_ALPHA = 0x60


def control_point_links(output_dir: Path) -> dict[str, Any]:
    """Top-level ``site`` and ``control_points`` manifest keys that the iPad app reads (``app/HotspotAR/README.md``).

    The app rejects the whole import when a linked file is missing, so only files present in ``output_dir`` are
    linked, including the orthophoto crops named by the ``image`` property of ``control_points.geojson``.
    """
    links: dict[str, Any] = {}
    if (output_dir / "site.json").is_file():
        links["site"] = "site.json"
    path = output_dir / "control_points.geojson"
    if path.is_file():
        images: dict[str, str] = {}
        for feature in read_geojson(path).get("features", []):
            properties = feature.get("properties") or {}
            ident, image = properties.get("id"), properties.get("image")
            if isinstance(ident, str) and isinstance(image, str) and (output_dir / image).is_file():
                images[ident] = image
        links["control_points"] = {"geojson": path.name, "images": images}
    return links


KMZ_DATE = (1980, 1, 1, 0, 0, 0)  # fixed, so the archive is byte-identical for the same results


def _r(value: float | None, digits: int = 6) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return float(f"{value:.{digits}g}")


def _check_lonlat(lon: Any, lat: Any) -> None:
    # A point the projection cannot map comes back as inf, which is not valid JSON and would fail at export.
    if not (np.isfinite(lon).all() and np.isfinite(lat).all()):
        raise DatasetError("survey grid is outside the valid domain of 'input.crs'")


def quad_lonlat(grid: SurveyGrid, crs: str) -> list[list[float]]:
    """Raster corners in WGS 84: south-west, south-east, north-east, north-west."""
    west, east, south, north = grid_extent(grid)
    lon, lat = to_lonlat_transformer(crs).transform([west, east, east, west], [south, south, north, north])
    _check_lonlat(lon, lat)
    return [[round(float(a), LONLAT_DECIMALS), round(float(b), LONLAT_DECIMALS)] for a, b in zip(lon, lat, strict=True)]


def value_range(values: np.ndarray) -> dict[str, float | None]:
    finite = values[np.isfinite(values)]
    if not finite.size:
        return {"min": None, "max": None}
    return {"min": _r(float(finite.min())), "max": _r(float(finite.max()))}


@dataclass
class RasterLayer:
    id: str
    title: str
    quantity: str
    unit: str
    geotiff: str
    values: np.ndarray
    overlay: str | None
    overlay_quantity: str
    scale: ColorScale
    nuclide: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class PolygonLayer:
    id: str
    title: str
    quantity: str
    unit: str
    geojson: str
    level_property: str
    levels: list[float]
    document: dict[str, Any]  # the GeoJSON FeatureCollection (for the KMZ)
    scale: ColorScale
    nuclide: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def levels_reached(self) -> list[float]:
        return sorted({f["properties"][self.level_property] for f in self.document["features"]})


def dose_layers(isolines: dict[str, Any], levels: tuple[float, ...], dose: np.ndarray, png: bool, source: str):
    raster = RasterLayer(
        id="dose",
        title="H*(10) dose rate",
        quantity=f"ambient dose equivalent rate H*(10), unsmoothed ({source})",
        unit="uSv/h",
        geotiff="dose_uSv_h.tif",
        values=dose,
        overlay="dose_uSv_h.png" if png else None,
        overlay_quantity="same values as the GeoTIFF",
        scale=DOSE_SCALE,
    )
    polygons = PolygonLayer(
        id="isolines_total",
        title="H*(10) dose rate isolines",
        quantity="area where H*(10) is at or above the level",
        unit="uSv/h",
        geojson="isolines_total.geojson",
        level_property="level_uSv_h",
        levels=list(levels),
        document=isolines,
        scale=DOSE_SCALE,
    )
    return raster, polygons


def nuclide_layers(nmap: NuclideMap, document: dict[str, Any], png: bool):
    common = {"present": nmap.verdict.present, "verdict_method": nmap.verdict.method}
    raster = RasterLayer(
        id=f"{nmap.name}_cps",
        title=f"{nmap.name} net count rate",
        quantity="net count rate in the photopeak window(s), continuum subtracted, unsmoothed",
        unit="counts/s",
        geotiff=f"maps/{nmap.name}_cps.tif",
        values=nmap.raw_cps,
        overlay=f"maps/{nmap.name}_cps.png" if png else None,
        overlay_quantity=(
            f"net count rate smoothed with sigma {nmap.smoothing_sigma_m:g} m, minus the far-field baseline "
            f"{_r(nmap.baseline_cps, 4)} counts/s; transparent below the lowest contour level"
        ),
        scale=nmap.scale,
        nuclide=nmap.name,
        extra={**common, "baseline_cps": _r(nmap.baseline_cps, 4)},
    )
    polygons = PolygonLayer(
        id=f"{nmap.name}_cps_contours",
        title=f"{nmap.name} net count rate contours",
        quantity="area where the smoothed net count rate above the far-field baseline is at or above the level",
        unit="counts/s",
        geojson=f"maps/{nmap.name}_cps.geojson",
        level_property="level_cps",
        levels=list(nmap.levels),
        document=document,
        scale=nmap.scale,
        nuclide=nmap.name,
        extra={**common, "baseline_cps": _r(nmap.baseline_cps, 4), "noise_cps": _r(nmap.noise_cps, 4)},
    )
    return raster, polygons


def _layer_json(layer: RasterLayer | PolygonLayer, quad: list[list[float]]) -> dict[str, Any]:
    head: dict[str, Any] = {"id": layer.id}
    if isinstance(layer, RasterLayer):
        head["kind"] = "raster"
    else:
        head["kind"] = "polygons"
    head |= {"title": layer.title, "quantity": layer.quantity, "unit": layer.unit}
    if layer.nuclide is not None:
        head["nuclide"] = layer.nuclide
    head |= layer.extra
    if isinstance(layer, RasterLayer):
        overlay = None
        if layer.overlay is not None:
            overlay = {"path": layer.overlay, "quantity": layer.overlay_quantity, "color_scale": layer.scale.to_json()}
        return head | {
            "geotiff": {"path": layer.geotiff, "value_range": value_range(layer.values), "nodata": "NaN"},
            "overlay": overlay,
            "quad_lonlat": quad,
        }
    return head | {
        "geojson": {"path": layer.geojson, "level_property": layer.level_property},
        "levels": layer.levels,
        "levels_reached": layer.levels_reached,
        "styles": [{"level": lv, "rgba": list(layer.scale.color_of(lv))} for lv in layer.levels],
    }


def build_manifest(
    config: Config,
    grid: SurveyGrid,
    layers: list[RasterLayer | PolygonLayer],
    verdicts: dict[str, NuclideVerdict],
    output_dir: Path,
    steps_run: Collection[str],
) -> dict[str, Any]:
    """Manifest for the AR viewer; ``steps_run`` are the pipeline steps that wrote their outputs in this run."""
    crs = config.input.crs
    west, east, south, north = grid_extent(grid)
    quad = quad_lonlat(grid, crs)
    transformer = to_lonlat_transformer(crs)
    clon, clat = transformer.transform((west + east) / 2, (south + north) / 2)
    _check_lonlat(clon, clat)
    heights = grid.height_m[np.isfinite(grid.height_m)]
    relocation = None
    if config.relocation is not None:
        reloc = config.relocation
        slon, slat = transformer.transform(reloc.anchor_source.easting, reloc.anchor_source.northing)
        relocation = {
            "anchor_source": {"easting": reloc.anchor_source.easting, "northing": reloc.anchor_source.northing},
            "anchor_source_lonlat": [round(float(slon), LONLAT_DECIMALS), round(float(slat), LONLAT_DECIMALS)],
            "anchor_target": {"lat": reloc.anchor_target.lat, "lon": reloc.anchor_target.lon},
            "rotation_deg": reloc.rotation_deg,
            "rotation_sense": "clockwise",
            "rotation_frame": "local_enu_true_north",
            "rotation_pivot": "anchor_target",
        }
    manifest = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool_version": __version__,
        "crs": {"source": crs, "source_epsg": crs_epsg(crs), "geographic": "EPSG:4326"},
        "grid": {
            "ncols": int(grid.easting.size),
            "nrows": int(grid.northing.size),
            "step_m": [_r(grid.step_m[0]), _r(grid.step_m[1])],
            "measured_nodes": int(grid.valid.sum()),
            "missing_nodes": grid.missing_nodes,
            "first_node_projected": [round(float(grid.easting[0]), MM), round(float(grid.northing[0]), MM)],
            "bounds_projected": {
                "west": round(west, MM),
                "south": round(south, MM),
                "east": round(east, MM),
                "north": round(north, MM),
            },
            "quad_lonlat": quad,
            "quad_lonlat_order": ["SW", "SE", "NE", "NW"],
            "raster_orientation": "north-up",
            "centre_lonlat": [round(float(clon), LONLAT_DECIMALS), round(float(clat), LONLAT_DECIMALS)],
        },
        "survey": {
            "live_time_s": config.spectrum.live_time_s,
            "detector_height_m": _r(float(np.median(heights)), 4) if heights.size else None,
        },
        "relocation": relocation,
        "verdicts": [
            {"nuclide": v.name, "present": v.present, "method": v.method, "score": _r(v.score, 4)}
            for v in verdicts.values()
        ],
        "layers": [_layer_json(layer, quad) for layer in layers],
        "documents": {
            key: path
            for key, path in DOCUMENTS.items()
            if DOCUMENT_STEPS[key] in steps_run
            and (output_dir / path).is_file()
            and (key != "kmz" or config.outputs.kmz)
            and (key not in ("nuclide_fits", "nuclide_maps_figure") or bool(config.nuclides))
        },
    }
    if "controlpoints" in steps_run:
        manifest.update(control_point_links(output_dir))
    return manifest


# ---------------------------------------------------------------------------------------------------- KMZ


def _coords(ring: list[list[float]]) -> str:
    return " ".join(f"{lon:.{LONLAT_DECIMALS}f},{lat:.{LONLAT_DECIMALS}f}" for lon, lat in ring)


def _polygon_kml(rings: list[list[list[float]]]) -> str:
    inner = "".join(
        f"<innerBoundaryIs><LinearRing><coordinates>{_coords(r)}</coordinates></LinearRing></innerBoundaryIs>"
        for r in rings[1:]
    )
    return (
        "<Polygon><tessellate>1</tessellate>"
        f"<outerBoundaryIs><LinearRing><coordinates>{_coords(rings[0])}</coordinates></LinearRing></outerBoundaryIs>"
        f"{inner}</Polygon>"
    )


def _style_id(layer_id: str, index: int) -> str:
    return f"{layer_id}-{index}".replace(" ", "_")


def _visibility(visible: bool) -> str:
    return f"<visibility>{int(visible)}</visibility>"


def kml_document(layers: list[RasterLayer | PolygonLayer], quad: list[list[float]], title: str) -> str:
    styles: list[str] = []
    folders: dict[str, list[str]] = {}
    visible: dict[str, bool] = {}
    for layer in layers:
        key = layer.nuclide or "dose"
        is_visible = layer.nuclide is None
        visible[key] = is_visible
        parts = folders.setdefault(key, [])
        if isinstance(layer, RasterLayer):
            if layer.overlay is None:
                continue
            parts.append(
                f"<GroundOverlay><name>{escape(layer.title)} [{escape(layer.unit)}]</name>{_visibility(is_visible)}"
                f"<Icon><href>{escape(layer.overlay)}</href></Icon>"
                f"<gx:LatLonQuad><coordinates>{_coords(quad)}</coordinates></gx:LatLonQuad></GroundOverlay>"
            )
            continue
        placemarks = []
        for feature in layer.document["features"]:
            level = feature["properties"][layer.level_property]
            index = layer.levels.index(level) if level in layer.levels else 0
            style = _style_id(layer.id, index)
            geometry = "".join(_polygon_kml(rings) for rings in feature["geometry"]["coordinates"])
            placemarks.append(
                f"<Placemark><name>&gt;= {level:g} {escape(layer.unit)}</name>{_visibility(is_visible)}"
                f"<styleUrl>#{style}</styleUrl><MultiGeometry>{geometry}</MultiGeometry></Placemark>"
            )
        for index, level in enumerate(layer.levels):
            rgba = layer.scale.color_of(level)
            styles.append(
                f'<Style id="{_style_id(layer.id, index)}">'
                f"<LineStyle><color>{kml_color(rgba, 0xFF)}</color><width>2</width></LineStyle>"
                f"<PolyStyle><color>{kml_color(rgba, KML_FILL_ALPHA)}</color></PolyStyle></Style>"
            )
        parts.append(
            f"<Folder><name>{escape(layer.title)}</name>{_visibility(is_visible)}{''.join(placemarks)}</Folder>"
        )
    body = "".join(
        f"<Folder><name>{escape('H*(10) dose rate' if key == 'dose' else key)}</name>"
        f"{_visibility(visible[key])}{''.join(parts)}</Folder>"
        for key, parts in folders.items()
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2" xmlns:gx="http://www.google.com/kml/ext/2.2">'
        f"<Document><name>{escape(title)}</name>{''.join(styles)}{body}</Document></kml>\n"
    )


def write_kmz(path: Path, output_dir: Path, layers: list[RasterLayer | PolygonLayer], quad: list[list[float]]) -> None:
    """KMZ with ``doc.kml`` and every overlay PNG stored under its path relative to ``output_dir``, so each
    ``<href>`` resolves both inside the archive and next to the extracted results."""
    kml = kml_document(layers, quad, "Gamma survey hotspots")
    overlays = [layer.overlay for layer in layers if isinstance(layer, RasterLayer) and layer.overlay is not None]
    # Read and pack everything first, then replace the file atomically: a missing overlay or a failed write never
    # leaves a truncated archive (or destroys the previous one).
    entries = [("doc.kml", kml.encode("utf-8"))]
    entries += [(name, (output_dir / name).read_bytes()) for name in overlays]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            info = zipfile.ZipInfo(name, date_time=KMZ_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    write_atomic(path, buffer.getvalue())


def read_geojson(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))
