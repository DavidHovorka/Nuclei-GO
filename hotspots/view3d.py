"""Portable tabletop scene with embedded textures and projected, terrain-draped layers."""

from __future__ import annotations

import base64
import io
import json
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import rasterio
from PIL import Image
from rasterio.enums import Resampling
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
from rasterio.warp import reproject, transform_bounds

from .colors import DOSE_SCALE
from .config import Config
from .dataset import SurveyGrid
from .geo import write_json
from .isolines import compute_isolines
from .maps import NuclideMap
from .overview import grid_extent
from .smoothing import smooth


def download(url: str, params: dict, timeout: float) -> bytes:
    separator = "&" if "?" in url else "?"
    with urlopen(url + separator + urlencode(params), timeout=timeout) as response:
        data = response.read(32 * 1024 * 1024 + 1)
    if len(data) > 32 * 1024 * 1024:
        raise ValueError("map response exceeds size limit")
    return data


def resample(values, source_transform, source_crs, bounds, crs, size, method=Resampling.bilinear):
    output = np.full((size, size), np.nan, dtype=np.float32)
    reproject(
        source=values,
        destination=output,
        src_transform=source_transform,
        src_crs=source_crs,
        src_nodata=np.nan,
        dst_transform=from_bounds(*bounds, size, size),
        dst_crs=crs,
        dst_nodata=np.nan,
        resampling=method,
    )
    return output


def terrain(config: Config, bounds: tuple, log: Callable) -> tuple[np.ndarray, dict]:
    options = config.view3d
    size = options.resolution
    if options.dem_path is None and options.dem_url is None:
        log("view3d: DEM disabled; using a flat plane at 0 m")
        return np.zeros((size, size)), {"source": "flat fallback", "flat": True}
    west, south, east, north = bounds
    step_e, step_n = (east - west) / (size - 1), (north - south) / (size - 1)
    sample_bounds = (west - step_e / 2, south - step_n / 2, east + step_e / 2, north + step_n / 2)
    try:
        if options.dem_path is not None:
            source = rasterio.open(options.dem_path)
            provenance = "local GeoTIFF"
        elif options.dem_url:
            remote_bounds = transform_bounds(config.input.crs, "EPSG:3857", *sample_bounds)
            data = download(
                options.dem_url.rstrip("/") + "/exportImage",
                {
                    "f": "image",
                    "bbox": ",".join(map(str, remote_bounds)),
                    "bboxSR": 3857,
                    "imageSR": 3857,
                    "size": f"{size},{size}",
                    "format": "tiff",
                    "pixelType": "F32",
                    "noData": -9999,
                    "renderingRule": json.dumps({"rasterFunction": "None"}),
                    "interpolation": "RSP_BilinearInterpolation",
                },
                options.timeout_s,
            )
            with MemoryFile(data) as memory:
                with memory.open() as dataset:
                    return _terrain_grid(dataset, sample_bounds, config), {
                        "source": "ArcGIS ImageServer",
                        "flat": False,
                    }
        else:
            raise ValueError("DEM source disabled")
        with source:
            heights = _terrain_grid(source, sample_bounds, config)
        return heights, {"source": provenance, "flat": False}
    except Exception as exc:
        log(f"warning: view3d: DEM unavailable ({type(exc).__name__}); using a flat plane at 0 m")
        return np.zeros((size, size)), {"source": "flat fallback", "flat": True}


def _terrain_grid(dataset, bounds, config):
    if dataset.crs is None or dataset.count != 1:
        raise ValueError("DEM must be a single band georeferenced elevation raster")
    values = dataset.read(1, masked=True).astype(float).filled(np.nan)
    heights = resample(values, dataset.transform, dataset.crs, bounds, config.input.crs, config.view3d.resolution)
    if not np.isfinite(heights).all():
        raise ValueError("DEM does not cover the full survey extent and margin")
    return heights[::-1].astype(float)


def png_uri(rgba: np.ndarray) -> str:
    buffer = io.BytesIO()
    Image.fromarray(rgba.astype(np.uint8)).save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def texture(config: Config, bounds: tuple, fallback: str, log: Callable) -> tuple[str, dict]:
    options = config.view3d
    if options.orthophoto_url is None:
        log("view3d: orthophoto disabled; using dose raster colours")
        return fallback, {"source": "dose raster fallback", "fallback": True}
    try:
        if not options.orthophoto_url:
            raise ValueError("orthophoto source disabled")
        remote_bounds = transform_bounds(config.input.crs, "EPSG:3857", *bounds)
        size = options.texture_size
        data = download(
            options.orthophoto_url,
            {
                "service": "WMS",
                "version": "1.1.1",
                "request": "GetMap",
                "layers": options.orthophoto_layer,
                "styles": "",
                "srs": "EPSG:3857",
                "bbox": ",".join(map(str, remote_bounds)),
                "width": size,
                "height": size,
                "format": "image/png",
            },
            options.timeout_s,
        )
        with Image.open(io.BytesIO(data)) as image:
            if image.size != (size, size):
                raise ValueError("unexpected WMS image dimensions")
            pixels = np.asarray(image.convert("RGB"))
        projected = [
            resample(
                pixels[:, :, channel].astype(float),
                from_bounds(*remote_bounds, size, size),
                "EPSG:3857",
                bounds,
                config.input.crs,
                size,
            )
            for channel in range(3)
        ]
        if not np.isfinite(projected).all():
            raise ValueError("orthophoto does not cover the survey")
        return png_uri(np.stack(projected, axis=-1)), {"source": "WMS orthophoto", "fallback": False}
    except Exception as exc:
        log(f"warning: view3d: orthophoto unavailable ({type(exc).__name__}); using dose raster colours")
        return fallback, {"source": "dose raster fallback", "fallback": True}


def drape(points: np.ndarray, heights: np.ndarray, bounds: tuple, offset: float = 0) -> np.ndarray:
    """Interpolate the same SW-SE-NW / SE-NE-NW triangles used by the viewer."""
    west, south, east, north = bounds
    rows, cols = heights.shape
    positions = np.asarray(points, dtype=float)
    col = np.clip((positions[:, 0] - west) / (east - west) * (cols - 1), 0, cols - 1)
    row = np.clip((positions[:, 1] - south) / (north - south) * (rows - 1), 0, rows - 1)
    left = np.minimum(col.astype(int), cols - 2)
    bottom = np.minimum(row.astype(int), rows - 2)
    frac_e, frac_n = col - left, row - bottom
    sw, se = heights[bottom, left], heights[bottom, left + 1]
    nw, ne = heights[bottom + 1, left], heights[bottom + 1, left + 1]
    altitude = np.where(
        frac_e + frac_n <= 1,
        sw + frac_e * (se - sw) + frac_n * (nw - sw),
        ne + (1 - frac_e) * (nw - ne) + (1 - frac_n) * (se - ne),
    )
    return np.column_stack(
        (positions[:, 0] - (west + east) / 2, altitude - heights.min() + offset, (south + north) / 2 - positions[:, 1])
    )


def draped_ring(ring: np.ndarray, heights: np.ndarray, bounds: tuple) -> list:
    """Split lines at every terrain grid/triangle edge so no chord cuts through the mesh."""
    size = heights.shape[0]
    west, south, east, north = bounds
    scale = np.array([(size - 1) / (east - west), (size - 1) / (north - south)])
    grid_points = (ring - [west, south]) * scale
    points = []
    for start, end in zip(grid_points[:-1], grid_points[1:], strict=True):
        params = [0.0]
        for origin, delta in zip(
            (start[0], start[1], start.sum()), (end[0] - start[0], end[1] - start[1], (end - start).sum()), strict=True
        ):
            if abs(delta) > 1e-12:
                low, high = sorted((origin, origin + delta))
                crossings = (np.arange(np.floor(low) + 1, np.ceil(high)) - origin) / delta
                params.extend(crossings[(crossings > 0) & (crossings < 1)].tolist())
        points.extend((start + value * (end - start)) / scale + [west, south] for value in sorted(set(params)))
    points.append(ring[-1])
    return drape(np.array(points), heights, bounds, 0.08).round(5).tolist()


def build_viewer(config: Config, grid: SurveyGrid, dose: np.ndarray, maps: list[NuclideMap], log=print) -> dict:
    west, east, south, north = grid_extent(grid)
    margin = config.view3d.margin_m
    bounds = (west - margin, south - margin, east + margin, north + margin)
    heights, dem_info = terrain(config, bounds, log)
    size = config.view3d.texture_size
    survey_transform = from_bounds(west, south, east, north, grid.easting.size, grid.northing.size)

    def overlay(values, scale):
        colors = scale.rgba(values)[::-1]
        channels = [
            resample(
                colors[:, :, channel].astype(float),
                survey_transform,
                config.input.crs,
                bounds,
                config.input.crs,
                size,
                Resampling.nearest,
            )
            for channel in range(4)
        ]
        return png_uri(np.nan_to_num(np.stack(channels, axis=-1)))

    dose_image = overlay(dose, DOSE_SCALE)
    ortho, ortho_info = texture(config, bounds, dose_image, log)
    results = compute_isolines(
        grid.easting,
        grid.northing,
        smooth(dose, config.dose.smoothing_sigma_m, grid.step_m),
        config.isolines.levels_usv_h,
    )
    contours = [
        {
            "level": result.level_usv_h,
            "reached": result.reached,
            "color": list(DOSE_SCALE.color_of(result.level_usv_h)),
            "rings": [draped_ring(ring, heights, bounds) for polygon in result.polygons for ring in polygon],
        }
        for result in results
    ]
    east_grid, north_grid = np.meshgrid(grid.easting, grid.northing)
    measured = np.column_stack((east_grid[grid.valid], north_grid[grid.valid]))
    stride = max(1, int(np.ceil(len(measured) / 10000)))
    layers = [{"name": "Dose rate", "unit": "µSv/h", "image": dose_image, "scale": DOSE_SCALE.to_json()}]
    layers.extend(
        {
            "name": nmap.name,
            "unit": "counts/s above baseline",
            "image": overlay(nmap.excess_cps, nmap.scale),
            "scale": nmap.scale.to_json(),
            "baseline_cps": nmap.baseline_cps,
            "present": nmap.verdict.present,
        }
        for nmap in maps
    )
    metadata = {
        "schema_version": 1,
        "crs": config.input.crs,
        "bounds_projected": list(bounds),
        "terrain": dem_info | {"height_range_m": [float(heights.min()), float(heights.max())]},
        "texture": ortho_info,
        "attribution": config.view3d.attribution,
        "point_stride": stride,
        "isoline_levels_uSv_h": list(config.isolines.levels_usv_h),
    }
    payload = metadata | {
        "width": bounds[2] - bounds[0],
        "depth": bounds[3] - bounds[1],
        "heights": (heights - heights.min()).round(5).tolist(),
        "orthophoto": ortho,
        "layers": layers,
        "contours": contours,
        "points": drape(measured[::stride], heights, bounds, 0.15).round(5).tolist(),
    }
    template = Path(__file__).with_name("view3d.html").read_text(encoding="utf-8")
    serialized = json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    folder = config.output_dir / "view3d"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text(template.replace("__SCENE_DATA__", serialized), encoding="utf-8")
    write_json(folder / "scene.json", metadata)
    log("view3d: written view3d/index.html and view3d/scene.json")
    return metadata
