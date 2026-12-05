"""Portable tabletop scene with embedded textures and projected, terrain-draped layers.

``build_viewer`` writes ``view3d/index.html``: one self-contained HTML file (scene contract ``schema_version`` 2,
viewer JavaScript and, in ``library: inline`` mode, the vendored Three.js) plus the small ``view3d/scene.json``.

Row order is explicit in the scene because two conventions meet here: ``heights`` keeps the version 1 layout
(row 0 = SOUTH, ``heights_row_order: "south-to-north"``), while every value grid in ``grids`` is stored like the
PNG overlays and GeoTIFFs (row 0 = NORTH, ``row_order: "north-to-south"``). The local frame is x = east,
y = up, z = -north, with its origin at the centre of ``bounds_projected`` (survey extent plus the margin).
"""

from __future__ import annotations

import base64
import io
import json
import re
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import rasterio
from PIL import Image
from rasterio.enums import Resampling
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
from rasterio.warp import reproject, transform_bounds
from scipy.ndimage import (
    binary_dilation,
    binary_opening,
    gaussian_filter,
    label,
    maximum_filter,
    median_filter,
    zoom,
)

from . import __version__
from .colors import DOSE_BREAKS_USV_H, DOSE_SCALE
from .config import Config
from .dataset import SurveyGrid
from .geo import to_lonlat_transformer, write_json
from .isolines import compute_isolines
from .maps import NuclideMap
from .overview import grid_extent
from .smoothing import smooth

# Annual effective dose limit for members of the public (ICRP 103; Czech decree 422/2016 Coll.), in uSv. The viewer
# turns a dose rate into the time needed to reach it, which reads better than a bare uSv/h value.
PUBLIC_ANNUAL_LIMIT_USV = 1000.0


def download(url: str, params: dict, timeout: float) -> bytes:
    separator = "&" if "?" in url else "?"
    request = Request(url + separator + urlencode(params), headers={"User-Agent": f"hotspots/{__version__}"})
    with urlopen(request, timeout=timeout) as response:
        data = response.read(32 * 1024 * 1024 + 1)
    if len(data) > 32 * 1024 * 1024:
        raise ValueError("map response exceeds size limit")
    return data


def _format_location(data: dict) -> str | None:
    if not isinstance(data, dict):
        return None
    address = data.get("address") if isinstance(data.get("address"), dict) else {}
    primary = (
        data.get("name")
        or address.get("suburb")
        or address.get("quarter")
        or address.get("neighbourhood")
        or address.get("village")
    )
    locality = address.get("city") or address.get("town") or address.get("municipality")
    parts: list[str] = []
    for candidate in (primary, locality):
        if isinstance(candidate, str):
            text = candidate.strip()
            if text and text not in parts:
                parts.append(text)
    if not parts and isinstance(data.get("display_name"), str):
        parts = [part.strip() for part in data["display_name"].split(",")[:2] if part.strip()]
    return ", ".join(parts) if parts else None


def reverse_geocode(config: Config, lon: float, lat: float, log: Callable[[str], None]) -> str | None:
    url = config.view3d.geocode_url
    if not url or not (np.isfinite(lon) and np.isfinite(lat)):
        return None
    params = {"lat": f"{lat:.6f}", "lon": f"{lon:.6f}", "format": "jsonv2", "zoom": 17, "accept-language": "en,cs"}
    try:
        payload = json.loads(download(url, params, config.view3d.timeout_s).decode("utf-8"))
        return _format_location(payload)
    except Exception as exc:
        log(f"warning: view3d: reverse geocoding unavailable ({type(exc).__name__}); showing coordinates only")
        return None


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


def _terrain_grid(dataset, bounds, config, size=None):
    if dataset.crs is None or dataset.count != 1:
        raise ValueError("DEM must be a single band georeferenced elevation raster")
    values = dataset.read(1, masked=True).astype(float).filled(np.nan)
    heights = resample(
        values, dataset.transform, dataset.crs, bounds, config.input.crs, size or config.view3d.resolution
    )
    if not np.isfinite(heights).all():
        raise ValueError("DEM does not cover the full survey extent and margin")
    return heights[::-1].astype(float)


SCHEMA_VERSION = 2
THREE_VERSION = "0.160.1"
VENDOR = Path(__file__).with_name("vendor") / "three"
# Import-map specifier -> vendored file. The addons import only the bare specifier "three".
THREE_MODULES = {
    "three": "three.module.min.js",
    "three/addons/controls/OrbitControls.js": "addons/OrbitControls.js",
    "three/addons/renderers/CSS2DRenderer.js": "addons/CSS2DRenderer.js",
    "three/addons/geometries/RoundedBoxGeometry.js": "addons/RoundedBoxGeometry.js",
    "three/addons/environments/RoomEnvironment.js": "addons/RoomEnvironment.js",
}
CDN = f"https://cdn.jsdelivr.net/npm/three@{THREE_VERSION}"
JPEG_QUALITY = 85
PEAK_RADIUS_M = 5.0  # local maxima closer than this to a higher one are the same hotspot
PEAK_SMOOTHING_M = 1.0  # minimum Gaussian smoothing of the dose before peaks are searched
PEAK_WINDOW_M = 2.0  # measured maximum and nuclide significance are read within this distance of a peak
SIZE_TARGET_BYTES = 4 * 1024 * 1024
SIZE_WARNING_BYTES = 8 * 1024 * 1024
HEIGHTS_ROW_ORDER = "south-to-north"
GRID_ROW_ORDER = "north-to-south"
GRID_ENCODING = "f32-le-b64"


def png_uri(rgba: np.ndarray) -> str:
    buffer = io.BytesIO()
    Image.fromarray(rgba.astype(np.uint8)).save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def jpeg_uri(rgb: np.ndarray, quality: int = JPEG_QUALITY) -> str:
    buffer = io.BytesIO()
    Image.fromarray(np.clip(np.nan_to_num(rgb), 0, 255).astype(np.uint8)).save(buffer, format="JPEG", quality=quality)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def _decode_rgb_uri(uri: str) -> np.ndarray | None:
    if not uri or "," not in uri:
        return None
    try:
        return np.asarray(Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))).convert("RGB"))
    except Exception:
        return None


def detect_trees(
    config: Config,
    bounds: tuple,
    dem_heights: np.ndarray,
    dem_info: dict,
    ortho_uri: str | None,
    ortho_info: dict,
    log: Callable,
) -> list[list]:
    """Detect individual trees (x, z, height_m, radius_m, [r, g, b]) from a Digital Surface Model above bare earth."""
    url = config.view3d.dsm_url
    if not url or dem_info.get("flat"):
        return []
    size = min(200, max(config.view3d.resolution, 160))
    west, south, east, north = bounds
    step_e, step_n = (east - west) / (size - 1), (north - south) / (size - 1)
    sample_bounds = (west - step_e / 2, south - step_n / 2, east + step_e / 2, north + step_n / 2)
    try:
        remote_bounds = transform_bounds(config.input.crs, "EPSG:3857", *sample_bounds)
        data = download(
            url.rstrip("/") + "/exportImage",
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
            config.view3d.timeout_s,
        )
        with MemoryFile(data) as memory:
            with memory.open() as dataset:
                dsm = _terrain_grid(dataset, sample_bounds, config, size=size)
    except Exception as exc:
        log(f"warning: view3d: DSM unavailable ({type(exc).__name__}); skipping 3D trees")
        return []
    dem_resized = (
        dem_heights
        if dem_heights.shape == (size, size)
        else zoom(dem_heights, (size / dem_heights.shape[0], size / dem_heights.shape[1]), order=1)
    )
    rel = np.clip(dsm - dem_resized, 0.0, 45.0)
    smooth_h = gaussian_filter(rel, sigma=0.75)
    width_m, depth_m = east - west, north - south
    step_m = 0.5 * (step_e + step_n)
    ortho_rgb = None if ortho_info.get("fallback") else _decode_rgb_uri(ortho_uri or "")
    rem = smooth_h.copy()
    trees: list[list] = []
    max_trees = 240
    while len(trees) < max_trees:
        idx = int(np.argmax(rem))
        row, col = divmod(idx, size)
        h_s = float(rem[row, col])
        if h_s < 3.2:
            break
        # Keep tree crowns inside the diorama edges.
        if row <= 2 or row >= size - 3 or col <= 2 or col >= size - 3:
            rem[row, col] = 0.0
            continue
        height_m = float(max(rel[row, col], h_s))
        w_rad = max(2, int(round(6.5 / step_m)))
        sub = rel[max(0, row - w_rad) : min(size, row + w_rad + 1), max(0, col - w_rad) : min(size, col + w_rad + 1)]
        area_m2 = float(np.sum(sub >= max(2.2, height_m * 0.45))) * (step_m * step_m)
        radius_m = float(np.clip(np.sqrt(area_m2 / np.pi) * 0.7, 1.9, min(5.2, height_m * 0.44)))
        mask_px = max(2, int(round((radius_m * 1.08) / step_m)))
        r0, r1 = max(0, row - mask_px), min(size, row + mask_px + 1)
        c0, c1 = max(0, col - mask_px), min(size, col + mask_px + 1)
        yy, xx = np.ogrid[r0:r1, c0:c1]
        rem[r0:r1, c0:c1][(yy - row) ** 2 + (xx - col) ** 2 <= mask_px**2] = 0.0
        rgb = [92, 114, 78]
        if ortho_rgb is not None:
            oh, ow = ortho_rgb.shape[:2]
            orow = int(np.clip(round((1.0 - row / (size - 1)) * (oh - 1)), 0, oh - 1))
            ocol = int(np.clip(round((col / (size - 1)) * (ow - 1)), 0, ow - 1))
            patch = ortho_rgb[max(0, orow - 5) : min(oh, orow + 6), max(0, ocol - 5) : min(ow, ocol + 6)].astype(float)
            mean_rgb = patch.mean(axis=(0, 1))
            # Reject non-green built structures (walls, roofs, monuments) using excess greenness.
            exg = 2.0 * mean_rgb[1] - mean_rgb[0] - mean_rgb[2]
            if exg < -6.0 or mean_rgb[1] < mean_rgb[2] + 1.0:
                continue
            # Keep natural orthophoto hue while bounding brightness so sunlit/shaded crowns read realistically.
            lum = 0.299 * mean_rgb[0] + 0.587 * mean_rgb[1] + 0.114 * mean_rgb[2]
            scale = float(np.clip(98.0 / max(lum, 1.0), 0.72, 1.38))
            rgb = [int(np.clip(round(v * scale), 42, 165)) for v in mean_rgb]
        x = (col / (size - 1) - 0.5) * width_m
        z = (0.5 - row / (size - 1)) * depth_m
        trees.append([round(x, 2), round(z, 2), round(height_m, 2), round(radius_m, 2), rgb])
    return trees


SURFACE_MAX_SIZE = 320  # DSM samples per side; about 1 m per sample on a 261 m tabletop, the source resolution
SURFACE_MIN_OBJECT_M = 1.2  # lower above-ground objects (benches, cars, noise) stay flat
SURFACE_MIN_FOOTPRINT_M2 = 20.0  # smaller raised patches are leftovers of tree crowns, not structures
SURFACE_GREEN_EXG = 12.0  # excess green 2G-R-B above this marks vegetation in the orthophoto


def surface_model(
    config: Config,
    bounds: tuple,
    dem_heights: np.ndarray,
    dem_info: dict,
    ortho_uri: str | None,
    ortho_info: dict,
    log: Callable,
) -> dict | None:
    """Built structures (buildings, walls, shelters) from the surface model, as u16 heights above the DEM minimum.

    Vegetation is cut back to the ground (green in the orthophoto): trees are drawn as tree models from
    :func:`detect_trees`, which a 1 m surface cannot show. Heights share the datum and origin of ``scene.heights``
    and never dip below the bare-earth DEM.
    """
    url = config.view3d.dsm_url
    if not url or dem_info.get("flat"):
        return None
    west, south, east, north = bounds
    size = int(np.clip(round(max(east - west, north - south)) + 1, config.view3d.resolution, SURFACE_MAX_SIZE))
    step_e, step_n = (east - west) / (size - 1), (north - south) / (size - 1)
    sample_bounds = (west - step_e / 2, south - step_n / 2, east + step_e / 2, north + step_n / 2)
    try:
        remote_bounds = transform_bounds(config.input.crs, "EPSG:3857", *sample_bounds)
        data = download(
            url.rstrip("/") + "/exportImage",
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
            config.view3d.timeout_s,
        )
        with MemoryFile(data) as memory:
            with memory.open() as dataset:
                dsm = _terrain_grid(dataset, sample_bounds, config, size=size)
    except Exception as exc:
        log(f"warning: view3d: DSM unavailable ({type(exc).__name__}); showing bare terrain only")
        return None
    ground = zoom(dem_heights, (size / dem_heights.shape[0], size / dem_heights.shape[1]), order=1)
    above = np.clip(median_filter(dsm, size=3) - ground, 0.0, None)
    ortho_rgb = None if ortho_info.get("fallback") else _decode_rgb_uri(ortho_uri or "")
    if ortho_rgb is None:
        vegetation = np.zeros_like(above, dtype=bool)
    else:
        # orthophoto is north-up and covers the same bounds; the surface grid is south-to-north
        rgb = np.asarray(Image.fromarray(ortho_rgb).resize((size, size), Image.Resampling.BOX), dtype=float)[::-1]
        r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
        vegetation = (2 * g - r - b > SURFACE_GREEN_EXG) | ((g >= r) & (g >= b) & (g < 90))  # sunlit or shaded crowns
    # Crown edges and shaded crowns are not always green: grow the vegetation mask over them, then keep only
    # compact structures with a real footprint, so no leftover spikes remain where the tree models stand.
    vegetation = binary_dilation(vegetation, iterations=2)
    built = binary_opening((above >= SURFACE_MIN_OBJECT_M) & ~vegetation, iterations=2)
    labels, count = label(built)
    if count:
        cell_m2 = step_e * step_n
        areas = np.bincount(labels.ravel(), minlength=count + 1) * cell_m2
        built = (areas >= SURFACE_MIN_FOOTPRINT_M2)[labels] & built
    above = np.where(built, above, 0.0)
    relative = ground + above - float(dem_heights.min())
    top = max(float(relative.max()), 1e-3)
    quantized = np.clip(np.rint(relative / top * 65535), 0, 65535).astype("<u2")
    return {
        "shape": [size, size],
        "row_order": HEIGHTS_ROW_ORDER,
        "encoding": "u16-le-b64",
        "max_m": round(top, 4),
        "data": base64.b64encode(quantized.tobytes()).decode("ascii"),
    }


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
        image = np.stack(projected, axis=-1)
        uri = jpeg_uri(image) if options.texture_format == "jpeg" else png_uri(image)
        return uri, {"source": "WMS orthophoto", "fallback": False, "format": options.texture_format}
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


def encode_grid(values: np.ndarray, north_up: bool = False) -> str:
    """Base64 of a float32 little-endian grid with row 0 = north (NaN = no data).

    ``values`` uses the pipeline convention (row 0 = south) and is flipped, unless ``north_up`` is set.
    """
    rows = np.asarray(values, dtype=float)
    if not north_up:
        rows = rows[::-1]
    return base64.b64encode(np.ascontiguousarray(rows, dtype="<f4").tobytes()).decode("ascii")


def decode_grid(data: str, shape: tuple[int, int]) -> np.ndarray:
    """Inverse of :func:`encode_grid` (rows stay north-first)."""
    return np.frombuffer(base64.b64decode(data), dtype="<f4").astype(float).reshape(shape)


def grid_stride(shape: tuple[int, int], max_nodes: int) -> int:
    """Smallest integer stride whose pooled grid has at most ``max_nodes`` nodes."""
    rows, cols = shape
    stride = 1
    while -(-rows // stride) * -(-cols // stride) > max_nodes:
        stride += 1
    return stride


def pool_grid(north_up: np.ndarray, stride: int, how: str) -> np.ndarray:
    """Block ``max`` or ``mean`` over ``stride`` x ``stride`` nodes, ignoring NaN; padded at the south/east edge."""
    if stride == 1:
        return np.asarray(north_up, dtype=float)
    rows, cols = north_up.shape
    padded = np.full((-(-rows // stride) * stride, -(-cols // stride) * stride), np.nan)
    padded[:rows, :cols] = north_up
    blocks = padded.reshape(padded.shape[0] // stride, stride, padded.shape[1] // stride, stride).swapaxes(1, 2)
    blocks = blocks.reshape(*blocks.shape[:2], -1)
    finite = np.isfinite(blocks)
    count = finite.sum(axis=2)
    if how == "max":
        pooled = np.where(finite, blocks, -np.inf).max(axis=2)
    else:
        pooled = np.where(finite, blocks, 0.0).sum(axis=2) / np.maximum(count, 1)
    return np.where(count > 0, pooled, np.nan)


def _stats(values: np.ndarray) -> dict:
    finite = values[np.isfinite(values)]
    if not finite.size:
        return {"min": None, "max": None, "p99": None}
    return {
        "min": round(float(finite.min()), 6),
        "max": round(float(finite.max()), 6),
        "p99": round(float(np.percentile(finite, 99)), 6),
    }


def _finite(value: float | None, digits: int = 4) -> float | None:
    if value is None or not np.isfinite(value):
        return None
    return round(float(value), digits)


def find_peaks(
    values: np.ndarray, step_m: tuple[float, float], threshold: float, max_peaks: int, smoothing_m: float = 0.0
) -> list[tuple[int, int, float]]:
    """Hotspots as ``(row, col, measured value)``, highest first; rows use the pipeline order (row 0 south).

    Local maxima of the field smoothed with ``smoothing_m`` (the same ``maximum_filter`` approach as the
    verdict candidates) that reach ``threshold``; maxima within :data:`PEAK_RADIUS_M` of a higher one are dropped.
    Each peak is then moved to the highest *measured* node within :data:`PEAK_WINDOW_M`, whose value it reports;
    peaks are ranked by that measured value.
    """
    values = np.asarray(values, dtype=float)
    if max_peaks <= 0 or not np.isfinite(values).any():
        return []
    field = smooth(values, smoothing_m, step_m) if smoothing_m > 0 else values
    filled = np.where(np.isfinite(field), field, -np.inf)
    radius = [max(1, round(PEAK_RADIUS_M / step)) for step in (step_m[1], step_m[0])]
    window = [max(1, round(PEAK_WINDOW_M / step)) for step in (step_m[1], step_m[0])]
    size = (2 * radius[0] + 1, 2 * radius[1] + 1)
    local = filled == maximum_filter(filled, size=size, mode="constant", cval=-np.inf)
    rows, cols = np.nonzero(local & (filled >= threshold))
    order = np.argsort(-filled[rows, cols], kind="stable")
    measured = np.where(np.isfinite(values), values, -np.inf)
    peaks: list[tuple[int, int, float]] = []
    for row, col in zip(rows[order], cols[order], strict=True):
        if any(abs(row - r) <= radius[0] and abs(col - c) <= radius[1] for r, c, _ in peaks):
            continue
        r0, c0 = max(0, row - window[0]), max(0, col - window[1])
        block = measured[r0 : row + window[0] + 1, c0 : col + window[1] + 1]
        dr, dc = np.unravel_index(int(np.argmax(block)), block.shape)
        peaks.append((int(r0 + dr), int(c0 + dc), float(block[dr, dc])))
    peaks.sort(key=lambda peak: -peak[2])
    return peaks[:max_peaks]


def _window_max(values: np.ndarray, row: int, col: int, step_m: tuple[float, float]) -> float:
    rows, cols = (max(1, round(PEAK_WINDOW_M / step)) for step in (step_m[1], step_m[0]))
    block = values[max(0, row - rows) : row + rows + 1, max(0, col - cols) : col + cols + 1]
    finite = block[np.isfinite(block)]
    return float(finite.max()) if finite.size else float("nan")


def peak_entries(
    peaks: list[tuple[int, int, float]], grid: SurveyGrid, heights: np.ndarray, bounds: tuple, unit: str
) -> list[dict]:
    entries = []
    for row, col, value in peaks:
        east, north = float(grid.easting[col]), float(grid.northing[row])
        local = drape(np.array([[east, north]]), heights, bounds)[0]
        entries.append(
            {
                "rank": len(entries) + 1,
                "easting": round(east, 3),
                "northing": round(north, 3),
                "row": int(grid.shape[0] - 1 - row),  # north-first row in ``grids``
                "col": int(col),
                "local": [round(float(v), 4) for v in local],
                "value": round(value, 6),
                "unit": unit,
            }
        )
    return entries


def dose_peaks(
    config: Config, grid: SurveyGrid, dose: np.ndarray, maps: list[NuclideMap], heights: np.ndarray, bounds: tuple
) -> list[dict]:
    """Dose peaks with the detected nuclides that are significant there (``z >= spectra.detection_z``)."""
    step = _grid_step(grid)
    levels = [level for level in config.isolines.levels_usv_h if level > 0]
    if levels:
        threshold = min(levels)
    else:  # no isoline levels: only the global maximum counts
        threshold = float(np.nanmax(dose)) if np.isfinite(dose).any() else 0.0
    sigma = max(config.dose.smoothing_sigma_m, PEAK_SMOOTHING_M)
    found = find_peaks(dose, step, threshold, config.view3d.max_peaks, sigma)
    entries = peak_entries(found, grid, heights, bounds, "uSv/h")
    for entry, (row, col, _) in zip(entries, found, strict=True):
        nuclides = []
        for nmap in maps:
            if not nmap.verdict.present or not nmap.noise_cps > 0:
                continue
            excess = _window_max(nmap.excess_cps, row, col, step)
            z = excess / nmap.noise_cps
            if np.isfinite(z) and z >= config.spectra.detection_z:
                peak = nmap.max_excess_cps
                share = excess / peak if peak and peak > 0 else None
                nuclides.append(
                    {
                        "name": nmap.name,
                        "excess_cps": round(excess, 4),
                        "z": round(float(z), 2),
                        "share_of_map_max": _finite(share, 4),
                    }
                )
        entry["nuclides"] = sorted(nuclides, key=lambda n: -(n["share_of_map_max"] or 0))
    return entries


def _grid_step(grid: SurveyGrid) -> tuple[float, float]:
    west, east, south, north = grid_extent(grid)
    rows, cols = grid.shape
    return (east - west) / cols, (north - south) / rows


def scene_grids(
    config: Config, grid: SurveyGrid, dose: np.ndarray, maps: list[NuclideMap], heights: np.ndarray, bounds: tuple
) -> tuple[list[dict], int]:
    """Value grids of the scene contract (north-first, pooled to ``view3d.max_grid_nodes``) and the stride used."""
    west, east, south, north = grid_extent(grid)
    step_e, step_n = _grid_step(grid)
    stride = grid_stride(grid.shape, config.view3d.max_grid_nodes)
    lines = {n.name: list(n.lines_kev) for n in config.nuclides}

    def entry(values, how, **fields):
        pooled = pool_grid(np.asarray(values, dtype=float)[::-1], stride, how)
        rows, cols = pooled.shape
        return (
            fields
            | {
                "encoding": GRID_ENCODING,
                "row_order": GRID_ROW_ORDER,
                "shape": [rows, cols],
                "stride": stride,
                "pooling": how if stride > 1 else "none",
                "bounds_projected": [west, north - rows * stride * step_n, west + cols * stride * step_e, north],
                "data": encode_grid(pooled, north_up=True),
            }
            | _stats(pooled)
        )

    grids = [
        entry(
            dose,
            "max",
            id="dose",
            name="Dose rate",
            kind="dose",
            layer=0,
            quantity="ambient dose equivalent rate H*(10)",
            unit="uSv/h",
            smoothing_sigma_m=config.dose.smoothing_sigma_m,
            scale=DOSE_SCALE.to_json(),
        )
    ]
    for index, nmap in enumerate(maps):
        verdict = nmap.verdict
        nuclide_peaks = []
        if verdict.present and nmap.levels:
            found = find_peaks(nmap.excess_cps, (step_e, step_n), nmap.levels[0], config.view3d.max_peaks)
            nuclide_peaks = peak_entries(found, grid, heights, bounds, "counts/s")
        grids.append(
            entry(
                nmap.excess_cps,
                "mean",
                id=f"nuclide-{index}",
                name=nmap.name,
                kind="nuclide",
                layer=index + 1,
                quantity="net count rate above the far-field baseline (smoothed)",
                unit="counts/s",
                smoothing_sigma_m=nmap.smoothing_sigma_m,
                scale=nmap.scale.to_json(),
                verdict={
                    "present": bool(verdict.present),
                    "method": verdict.method,
                    "score": _finite(verdict.score, 3),
                    "threshold_z": config.spectra.detection_z,
                    "lines_keV": lines.get(nmap.name, []),
                    "baseline_cps": _finite(nmap.baseline_cps),
                    "noise_cps": _finite(nmap.noise_cps),
                    "levels": [float(level) for level in nmap.levels],
                    "levels_reached": [float(level) for level in nmap.levels_reached],
                    "levels_source": nmap.levels_source,
                },
                peaks=nuclide_peaks,
            )
        )
    return grids, stride


def dose_thresholds(config: Config) -> list[dict]:
    """Reference dose levels with their meaning, for legends and captions."""
    references = [
        {
            "value": DOSE_BREAKS_USV_H[0],
            "unit": "uSv/h",
            "kind": "background",
            "meaning": "natural background is typically below this level",
        }
    ]
    references += [
        {"value": float(level), "unit": "uSv/h", "kind": "isoline", "meaning": "configured isoline level"}
        for level in config.isolines.levels_usv_h
    ]
    references.append(
        {
            "value": PUBLIC_ANNUAL_LIMIT_USV,
            "unit": "uSv",
            "kind": "public_annual_limit",
            "meaning": "annual effective dose limit for members of the public (ICRP 103)",
        }
    )
    return references


def library_imports(mode: str) -> dict[str, str]:
    """Import map for the viewer: vendored modules as ``data:`` URLs (inline) or pinned jsDelivr URLs (cdn)."""
    if mode == "cdn":
        return {"three": f"{CDN}/build/three.module.min.js", "three/addons/": f"{CDN}/examples/jsm/"}
    return {
        specifier: "data:text/javascript;base64," + base64.b64encode((VENDOR / file).read_bytes()).decode("ascii")
        for specifier, file in THREE_MODULES.items()
    }


def library_notice(mode: str) -> str:
    license_text = (VENDOR / "LICENSE").read_text(encoding="utf-8").strip()
    where = "embedded below as data: URLs" if mode == "inline" else f"loaded from {CDN}"
    return (
        f"Three.js {THREE_VERSION} (https://threejs.org), {where}.\n"
        f"{license_text}\n\n"
        "Viewer code: MIT License, see LICENSE in the hotspots repository. Embedded survey results: CC BY-SA 4.0. "
        "Terrain and imagery: see the attribution in the scene data."
    ).replace("--", "-")


def render_html(payload: dict, mode: str) -> str:
    """Fill the template; every placeholder is replaced exactly once and inserted text is never re-scanned."""
    folder = Path(__file__).parent
    template = (folder / "view3d.html").read_text(encoding="utf-8")
    script = (folder / "view3d.js").read_text(encoding="utf-8")
    if "</script" in script.lower():
        raise ValueError("viewer script must not contain a closing script tag")
    serialized = json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    import_map = json.dumps({"imports": library_imports(mode)}, separators=(",", ":"))
    values = {
        "__LIBRARY_NOTICE__": library_notice(mode),
        "__IMPORT_MAP__": import_map,
        "__VIEWER_JS__": script,
        "__SCENE_DATA__": serialized,
        "__APP_VERSION__": __version__,
    }
    pattern = re.compile("|".join(map(re.escape, values)))
    return pattern.sub(lambda match: values[match.group(0)], template)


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
    surface = surface_model(config, bounds, heights, dem_info, ortho, ortho_info, log)
    tree_list = detect_trees(config, bounds, heights, dem_info, ortho, ortho_info, log)
    results = compute_isolines(
        grid.easting,
        grid.northing,
        smooth(dose, config.dose.smoothing_sigma_m, grid.step_m),
        config.isolines.levels_usv_h,
    )
    contours = [
        {
            "grid": "dose",
            "level": result.level_usv_h,
            "reached": result.reached,
            "color": list(DOSE_SCALE.color_of(result.level_usv_h)),
            "rings": [draped_ring(ring, heights, bounds) for polygon in result.polygons for ring in polygon],
        }
        for result in results
    ]
    east_grid, north_grid = np.meshgrid(grid.easting, grid.northing)
    measured = np.column_stack((east_grid[grid.valid], north_grid[grid.valid]))
    stride_points = max(1, int(np.ceil(len(measured) / 10000)))
    layers = [{"id": "dose", "name": "Dose rate", "unit": "µSv/h", "image": dose_image, "scale": DOSE_SCALE.to_json()}]
    layers.extend(
        {
            "id": f"nuclide-{index}",
            "name": nmap.name,
            "unit": "counts/s above baseline",
            "image": overlay(nmap.excess_cps, nmap.scale),
            "scale": nmap.scale.to_json(),
            "baseline_cps": nmap.baseline_cps,
            "present": nmap.verdict.present,
        }
        for index, nmap in enumerate(maps)
    )
    grids, stride = scene_grids(config, grid, dose, maps, heights, bounds)
    rows, cols = grid.shape
    step_e, step_n = _grid_step(grid)
    centre_e, centre_n = (bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2
    survey_lon, survey_lat = to_lonlat_transformer(config.input.crs).transform((west + east) / 2, (south + north) / 2)
    centre_lonlat = (
        [round(float(survey_lon), 6), round(float(survey_lat), 6)]
        if np.isfinite(survey_lon) and np.isfinite(survey_lat)
        else None
    )
    location_name = (
        reverse_geocode(config, centre_lonlat[0], centre_lonlat[1], log) if centre_lonlat is not None else None
    )
    detector = grid.height_m[np.isfinite(grid.height_m)]
    survey = {
        "bounds_projected": [west, south, east, north],
        "local_rect": [west - centre_e, centre_n - north, east - centre_e, centre_n - south],
        "centre_lonlat": centre_lonlat,
        "location_name": location_name,
        "shape": [rows, cols],
        "step_m": [step_e, step_n],
        "measured_nodes": int(grid.valid.sum()),
        "detector_height_m": _finite(float(np.median(detector)) if detector.size else None, 3),
        "row_order": GRID_ROW_ORDER,
        "margin_m": margin,
    }
    metadata = {
        "schema_version": SCHEMA_VERSION,
        "app_version": __version__,
        "crs": config.input.crs,
        "bounds_projected": list(bounds),
        "terrain": dem_info | {"height_range_m": [float(heights.min()), float(heights.max())]},
        "texture": ortho_info,
        "surface": {"shape": surface["shape"], "max_m": surface["max_m"]} if surface else None,
        "attribution": config.view3d.attribution,
        "point_stride": stride_points,
        "grid_stride": stride,
        "isoline_levels_uSv_h": list(config.isolines.levels_usv_h),
        "library": {"mode": config.view3d.library, "name": "three", "version": THREE_VERSION, "license": "MIT"},
        "frame": {"x": "east", "y": "up", "z": "-north", "origin": "centre of bounds_projected", "unit": "m"},
        "heights_row_order": HEIGHTS_ROW_ORDER,
        "survey": survey,
    }
    payload = metadata | {
        "width": bounds[2] - bounds[0],
        "depth": bounds[3] - bounds[1],
        "heights": (heights - heights.min()).round(5).tolist(),
        "surface": surface,
        "trees": tree_list,
        "orthophoto": ortho,
        "layers": layers,
        "contours": contours,
        "points": drape(measured[::stride_points], heights, bounds, 0.15).round(5).tolist(),
        "grids": grids,
        "peaks": dose_peaks(config, grid, dose, maps, heights, bounds),
        "thresholds": dose_thresholds(config),
    }
    html = render_html(payload, config.view3d.library)
    folder = config.output_dir / "view3d"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text(html, encoding="utf-8")
    size = len(html.encode("utf-8"))
    grid_bytes = sum(len(entry["data"]) for entry in grids)
    metadata["sizes"] = {"html_bytes": size, "grids_bytes": grid_bytes, "orthophoto_bytes": len(ortho)}
    metadata["peaks"] = len(payload["peaks"])
    write_json(folder / "scene.json", metadata)
    log(
        f"view3d: written view3d/index.html ({size / 1e6:.2f} MB; grids {grid_bytes / 1e6:.2f} MB, "
        f"stride {stride}; library {config.view3d.library}) and view3d/scene.json"
    )
    if size > SIZE_WARNING_BYTES:
        log(f"warning: view3d: index.html is larger than {SIZE_WARNING_BYTES // 2**20} MiB; lower texture_size")
    return metadata
