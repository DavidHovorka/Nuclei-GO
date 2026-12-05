"""Minimal GeoTIFF reading and writing for single-band dose rasters."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import tifffile

from synthgen.errors import SynthgenError

EPSG_ETRS89_UTM33N = 3045

# GeoKeyDirectory copied from the reference dataset: projected model, PixelIsArea,
# EPSG:3045, metre units, with citations stored in GeoAsciiParams.
# fmt: off
_GEOKEYS = (
    1, 1, 0, 7,
    1024, 0, 1, 1,
    1025, 0, 1, 1,
    1026, 34737, 28, 0,
    2049, 34737, 7, 28,
    2054, 0, 1, 9102,
    3072, 0, 1, EPSG_ETRS89_UTM33N,
    3076, 0, 1, 9001,
)
# fmt: on
_GEOASCII = "ETRS89 / UTM zone 33N (N-E)|ETRS89|"
_TAG_MODEL_TRANSFORMATION = 34264
_TAG_GEOKEY_DIRECTORY = 34735
_TAG_GEOASCII_PARAMS = 34737
_EPSG_USER_DEFINED = 32767
_NOT_FINITE = "GeoTIFF georeferencing must be finite with non-zero pixel size."


@dataclass(frozen=True)
class RasterTransform:
    """Affine mapping from pixel corner indices to projected coordinates.

    x = x0 + step_x * col, y = y0 + step_y * row. A positive step_y means row 0
    is the southern edge, as in the reference dataset.
    """

    x0: float
    y0: float
    step_x: float
    step_y: float

    def pixel_of(self, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        col = np.rint((np.asarray(x) - self.x0) / self.step_x).astype(np.int64)
        row = np.rint((np.asarray(y) - self.y0) / self.step_y).astype(np.int64)
        return col, row


@dataclass(frozen=True)
class Raster:
    values: np.ndarray
    transform: RasterTransform
    epsg: int | None


def read_raster(source) -> Raster:
    """Read a single-band GeoTIFF from a path or a binary file object."""
    try:
        with tifffile.TiffFile(source) as tif:
            values = tif.pages[0].asarray()
            meta = tif.geotiff_metadata or {}
    except SynthgenError:
        raise
    except Exception:  # tifffile raises many types; their messages may contain file metadata.
        raise SynthgenError("GeoTIFF could not be read.") from None
    if values.ndim != 2:
        raise SynthgenError("GeoTIFF must have a single band.")
    try:
        epsg = meta.get("ProjectedCSTypeGeoKey")
        epsg = int(epsg) if epsg is not None else None
        if "ModelTransformation" in meta:
            m = np.asarray(meta["ModelTransformation"], dtype=float).reshape(4, 4)
            if abs(m[0][1]) > 1e-12 or abs(m[1][0]) > 1e-12:
                raise SynthgenError("Rotated GeoTIFF rasters are not supported.")
            transform = RasterTransform(x0=m[0][3], y0=m[1][3], step_x=m[0][0], step_y=m[1][1])
        elif "ModelPixelScale" in meta and "ModelTiepoint" in meta:
            scale = np.asarray(meta["ModelPixelScale"], dtype=float).ravel()
            tie = np.asarray(meta["ModelTiepoint"], dtype=float).ravel()  # Several tiepoints come nested.
            if scale.size < 2 or tie.size < 6:
                raise SynthgenError("GeoTIFF georeferencing tags are incomplete.")
            if not (np.isfinite(scale[:2]).all() and np.isfinite(tie[:6]).all()):
                raise SynthgenError(_NOT_FINITE)
            transform = RasterTransform(
                x0=tie[3] - tie[0] * scale[0], y0=tie[4] + tie[1] * scale[1], step_x=scale[0], step_y=-scale[1]
            )
        else:
            raise SynthgenError("GeoTIFF has no supported georeferencing tags.")
    except SynthgenError:
        raise
    except (TypeError, ValueError, AttributeError, OverflowError):  # Tag values are not echoed.
        raise SynthgenError("GeoTIFF georeferencing tags are malformed.") from None
    parts = (transform.x0, transform.y0, transform.step_x, transform.step_y)
    if not all(np.isfinite(v) for v in parts) or transform.step_x == 0 or transform.step_y == 0:
        raise SynthgenError(_NOT_FINITE)
    transform = RasterTransform(*(float(v) for v in parts))
    if epsg in (0, _EPSG_USER_DEFINED):
        epsg = None  # Undefined and user-defined codes name no EPSG system.
    return Raster(values=values, transform=transform, epsg=epsg)


def write_raster(path: Path, values: np.ndarray, transform: RasterTransform) -> None:
    """Write a float32 raster with the same tag layout as the reference dataset.

    `values[row, col]` must follow `transform`; with a positive step_y the first
    row is the southern edge.
    """
    # fmt: off
    matrix = (
        transform.step_x, 0.0, 0.0, transform.x0,
        0.0, transform.step_y, 0.0, transform.y0,
        0.0, 0.0, 0.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
    )
    # fmt: on
    tifffile.imwrite(
        path,
        np.asarray(values, dtype=np.float32),
        photometric="minisblack",
        rowsperstrip=20,
        extratags=[
            (_TAG_MODEL_TRANSFORMATION, "d", 16, matrix, True),
            (_TAG_GEOKEY_DIRECTORY, "H", len(_GEOKEYS), _GEOKEYS, True),
            (_TAG_GEOASCII_PARAMS, "s", 0, _GEOASCII, True),
        ],
    )
