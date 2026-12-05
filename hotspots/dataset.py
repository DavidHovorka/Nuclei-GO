"""Reading the survey CSV and the dose GeoTIFF into a regular grid.

The grid is always rebuilt from the coordinates, never from the row order or from fixed dimensions, so a dataset
with a different size, step, origin or row order works without code changes. Row 0 of every array is the
southernmost row and column 0 the westernmost column.

Missing measurements are allowed: grid nodes without a CSV row are marked invalid (see :class:`SurveyGrid`), and
whole grid lines may be missing as long as the remaining lines are whole multiples of the step apart.
"""

from __future__ import annotations

import io
import logging
import lzma
import re
import warnings
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import reduce
from math import gcd
from typing import IO

import numpy as np
import pandas as pd
import tifffile
from pyproj import CRS
from pyproj.exceptions import CRSError

from .config import InputConfig
from .geo import scale_error, to_lonlat_transformer

SV_TO_USV = 1e6
COORD_TOLERANCE_M = 1e-3  # coordinates closer than this are the same grid line
REQUIRED_COLUMNS = ("X", "Y", "Z", "H10")
CHANNEL_PATTERN = re.compile(r"^ch_(\d+)$")
MAX_GRID_FILL = 2  # at most this many grid nodes per measured point (the rest are missing nodes)
# Largest scale distortion of input.crs at the survey site: coordinate differences are used as ground metres
# (grid step, smoothing in metres, areas in square metres). Local systems stay far below (UTM 0.04 %).
MAX_SCALE_ERROR = 0.02

# GeoTIFF tags and GeoKeys used below (GeoTIFF 1.1, OGC 19-008r4).
TAG_PIXEL_SCALE = 33550
TAG_TIEPOINT = 33922
TAG_TRANSFORMATION = 34264
TAG_GEOKEYS = 34735
TAG_GDAL_NODATA = 42113
KEY_RASTER_TYPE = 1025
KEY_PROJECTED_CRS = 3072
RASTER_PIXEL_IS_POINT = 2
EPSG_USER_DEFINED = 32767  # GeoKey value for "user-defined"; 0 means undefined


class DatasetError(ValueError):
    """Raised when input data cannot be interpreted. Messages contain no data values or paths."""


@dataclass
class SurveyGrid:
    """Survey measurements on a regular grid.

    Grid nodes without a measurement (rows missing from the CSV) are allowed: ``valid`` is False there,
    ``dose_usv_h`` and ``height_m`` are NaN and ``counts`` are 0. Consumers must use ``valid`` (or the NaNs) and
    never treat the zero counts of a missing node as a measurement.
    """

    easting: np.ndarray  # (ncols,) ascending, metres
    northing: np.ndarray  # (nrows,) ascending, metres
    height_m: np.ndarray  # (nrows, ncols) detector height above ground, NaN where missing
    dose_usv_h: np.ndarray  # (nrows, ncols) H*(10) rate in uSv/h, NaN where missing
    counts: np.ndarray  # (nrows, ncols, nchannels) counts per channel, 0 where missing
    valid: np.ndarray = None  # type: ignore[assignment]  # (nrows, ncols) bool; all True when not given
    _count_quantum: int | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.valid is None:
            self.valid = np.ones(self.dose_usv_h.shape, dtype=bool)

    @property
    def shape(self) -> tuple[int, int]:
        return self.dose_usv_h.shape

    @property
    def n_channels(self) -> int:
        return int(self.counts.shape[2])

    @property
    def missing_nodes(self) -> int:
        return int((~self.valid).sum())

    @property
    def step_m(self) -> tuple[float, float]:
        """Grid step as (east, north) in metres."""
        return float(np.diff(self.easting).mean()), float(np.diff(self.northing).mean())

    def count_scale_factor(self) -> int:
        """Greatest common divisor of all counts.

        The provided spectra are integer multiples of 6, so their variance is about 6 times the counts instead of
        the Poisson value. Uncertainties should use ``sqrt(factor * counts)``.
        """
        if self._count_quantum is None:
            values = np.unique(self.counts[self.counts > 0]).astype(np.int64)
            self._count_quantum = int(reduce(gcd, values.tolist())) if values.size else 1
        return self._count_quantum


@dataclass
class DoseRaster:
    """A single-band GeoTIFF resampled onto the survey grid orientation (row 0 south)."""

    values_usv_h: np.ndarray  # NaN where the raster has no data
    missing_pixels: int  # pixels tagged as no-data (GDAL_NODATA) or not finite
    easting: np.ndarray  # sample position of each column
    northing: np.ndarray  # sample position of each row
    epsg: int | None
    pixel_is_point: bool
    samples_at_pixel_centres: bool  # False: the corner origin is the first sample


# Errors a corrupt, truncated, encrypted or unsupported ZIP member can raise while it is decompressed.
_ZIP_ERRORS = (zipfile.BadZipFile, zlib.error, lzma.LZMAError, EOFError, RuntimeError, NotImplementedError)


def _norm_member(path: str) -> str:
    """Archive member name with ``/`` separators, without a leading ``/`` or ``./`` prefixes (``.data.csv`` stays as
    it is). Some Windows tools store ``\\`` as the separator."""
    path = path.replace("\\", "/").lstrip("/")
    while path.startswith("./"):
        path = path[2:].lstrip("/")
    return path


@contextmanager
def open_member(cfg: InputConfig, name: str) -> Iterator[IO[bytes]]:
    """Open an input file either from the configured ZIP archive or from disk."""
    if cfg.archive is not None:
        if not cfg.archive.is_file():
            raise DatasetError("input archive not found (input.archive)")
        try:
            with zipfile.ZipFile(cfg.archive) as archive:
                infos = [info for info in archive.infolist() if not info.is_dir()]
                target = _norm_member(name)
                exact = [info.filename for info in infos if _norm_member(info.filename) == target]
                if exact:
                    member = exact[0]
                else:
                    by_base = [
                        info.filename for info in infos if _norm_member(info.filename).rsplit("/", 1)[-1] == target
                    ]
                    if len(by_base) != 1:
                        raise DatasetError("input file is not in the archive (input.csv or input.geotiff)")
                    member = by_base[0]
                with archive.open(member) as handle:
                    data = handle.read()
        except _ZIP_ERRORS as exc:
            raise DatasetError("input archive is not a valid ZIP file (input.archive)") from exc
        yield io.BytesIO(data)
    else:
        path = cfg.resolve(name)
        if not path.is_file():
            raise DatasetError("input file not found (input.csv or input.geotiff)")
        with path.open("rb") as handle:
            yield handle


def _axis(values: np.ndarray, label: str) -> tuple[np.ndarray, np.ndarray]:
    """Return the evenly spaced grid lines of ``values`` and the line index of every value.

    Coordinates closer than ``COORD_TOLERANCE_M`` belong to the same grid line. The step is the smallest gap
    between lines; larger gaps must be whole multiples of it (lines without any measurement are filled in, so a
    missing row or column becomes invalid nodes). Positions are checked on the original values, so floating-point
    noise or an origin with many decimals does not break a regular grid.
    """
    if values.size == 0:
        raise DatasetError(f"grid needs at least two distinct {label} coordinates")
    order = np.argsort(values, kind="stable")
    ordered = values[order]
    line = np.cumsum(np.concatenate([[True], np.diff(ordered) > COORD_TOLERANCE_M])) - 1
    present = np.bincount(line, weights=ordered) / np.bincount(line)
    if present.size < 2:
        raise DatasetError(f"grid needs at least two distinct {label} coordinates")
    gaps = np.diff(present)
    # The smallest gap only seeds the slot count: rounding can shrink it by up to twice the tolerance, so the
    # common step comes from the whole span before the gaps are checked against it.
    multiples = np.rint(gaps / gaps.min())
    step_estimate = (present[-1] - present[0]) / multiples.sum()
    multiples = np.rint(gaps / step_estimate)
    if np.any(multiples < 1) or np.any(np.abs(gaps - multiples * step_estimate) > 2 * COORD_TOLERANCE_M * multiples):
        raise DatasetError(f"{label} coordinates are not evenly spaced")
    slot = np.concatenate([[0], np.cumsum(multiples)]).astype(np.int64)
    if slot[-1] + 1 > MAX_GRID_FILL * present.size:
        raise DatasetError("CSV points are too sparse to form a regular grid")
    # Least-squares origin and step through the lines that are present.
    step, origin = np.polyfit(slot, present, 1) if slot.size > 2 else (present[1] - present[0], present[0])
    if not np.allclose(origin + step * slot, present, rtol=0, atol=COORD_TOLERANCE_M):
        raise DatasetError(f"{label} coordinates are not evenly spaced")
    axis = origin + step * np.arange(slot[-1] + 1)
    axis[slot] = present  # keep measured line positions exactly
    index = np.empty(values.size, dtype=np.int64)
    index[order] = slot[line]
    if np.any(np.abs(values - axis[index]) > COORD_TOLERANCE_M):
        raise DatasetError(f"{label} coordinates do not lie on straight grid lines")
    return axis, index


def grid_from_frame(frame: pd.DataFrame) -> SurveyGrid:
    """Build a :class:`SurveyGrid` from a table with X, Y, Z, H10 and ch_N columns in any row order."""
    missing = [c for c in REQUIRED_COLUMNS if c not in frame.columns]
    if missing:
        raise DatasetError(f"CSV is missing columns: {', '.join(missing)}")
    channels = sorted((int(m.group(1)), col) for col in frame.columns if (m := CHANNEL_PATTERN.match(col)))
    if not channels or [i for i, _ in channels] != list(range(len(channels))):
        raise DatasetError("CSV spectrum columns must be ch_0 to ch_N without gaps")
    columns = list(REQUIRED_COLUMNS) + [col for _, col in channels]
    data = frame[columns]
    if data.empty:
        raise DatasetError("CSV contains no data rows")
    if not all(
        pd.api.types.is_numeric_dtype(data[c])
        and not pd.api.types.is_bool_dtype(data[c])
        and not pd.api.types.is_complex_dtype(data[c])
        for c in columns
    ):
        raise DatasetError("CSV contains non-numeric values")
    if not np.isfinite(data.to_numpy(dtype=float)).all():
        raise DatasetError("CSV contains missing or non-finite values")

    x = data["X"].to_numpy(dtype=float)
    y = data["Y"].to_numpy(dtype=float)
    (easting, cols), (northing, rows) = _axis(x, "X"), _axis(y, "Y")
    shape = (northing.size, easting.size)
    if np.unique(rows * shape[1] + cols).size != len(data):
        raise DatasetError("CSV contains duplicate grid points")
    if shape[0] * shape[1] > MAX_GRID_FILL * len(data):
        # Also guards memory: one stray coordinate a millimetre off would otherwise define a tiny step.
        raise DatasetError("CSV points are too sparse to form a regular grid")

    counts_flat = data[[col for _, col in channels]].to_numpy()
    if (counts_flat < 0).any():
        raise DatasetError("CSV contains negative counts")
    if np.issubdtype(counts_flat.dtype, np.floating):
        if np.any(counts_flat != np.round(counts_flat)):
            raise DatasetError("CSV spectrum counts must be whole numbers")
    # int() of the maximum: a uint64 column would otherwise wrap to negative numbers in the int64 conversion.
    if counts_flat.size and int(counts_flat.max()) >= 2**62:
        raise DatasetError("CSV spectrum counts are too large")
    valid = np.zeros(shape, dtype=bool)
    valid[rows, cols] = True
    counts = np.zeros((*shape, counts_flat.shape[1]), dtype=np.int64)
    counts[rows, cols] = counts_flat.astype(np.int64)
    with np.errstate(over="ignore"):
        dose_usv_h = data["H10"].to_numpy(dtype=float) * SV_TO_USV
    if not np.isfinite(dose_usv_h).all():
        raise DatasetError("CSV dose rates are too large")
    dose = np.full(shape, np.nan)
    dose[rows, cols] = dose_usv_h
    height = np.full(shape, np.nan)
    height[rows, cols] = data["Z"].to_numpy(dtype=float)
    return SurveyGrid(easting, northing, height, dose, counts, valid)


def load_survey(cfg: InputConfig) -> SurveyGrid:
    with open_member(cfg, cfg.csv) as handle:
        try:
            frame = pd.read_csv(handle)
        except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as exc:
            raise DatasetError("CSV could not be parsed") from exc
    grid = grid_from_frame(frame)
    west, east, south, north = grid.easting[0], grid.easting[-1], grid.northing[0], grid.northing[-1]
    # Outputs are also written in WGS 84. A grid the projection cannot map (e.g. coordinates in millimetres) would
    # only fail at export after every earlier step had silently dropped its polygons.
    lon, lat = to_lonlat_transformer(cfg.crs).transform([west, east, east, west], [south, south, north, north])
    if not (np.isfinite(lon).all() and np.isfinite(lat).all()):
        raise DatasetError("survey grid is outside the valid domain of 'input.crs'")
    centre = 0.5 * (west + east), 0.5 * (south + north)
    if scale_error(cfg.crs, *centre) > MAX_SCALE_ERROR:  # NaN (factors not available) is not checked here
        raise DatasetError(
            f"'input.crs' distorts distances at the survey site by more than {MAX_SCALE_ERROR:.0%}; use a local "
            "projected system such as UTM"
        )
    return grid


def _geokeys(page: tifffile.TiffPage) -> dict[int, int]:
    tag = page.tags.get(TAG_GEOKEYS)
    if tag is None:
        return {}
    raw = list(tag.value)
    keys = {}
    for i in range(4, 4 + 4 * raw[3], 4):
        key, location, _count, value = raw[i : i + 4]
        if location == 0:  # value stored inline
            keys[key] = value
    return keys


@contextmanager
def _quiet_tifffile() -> Iterator[None]:
    """Silence tifffile diagnostics, which can quote raw tag values, while a file is being read."""
    logger = logging.getLogger("tifffile")
    was_disabled = logger.disabled
    logger.disabled = True
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            yield
    finally:
        logger.disabled = was_disabled


def _missing_pixels(raw: np.ndarray, nodata_tag: object) -> np.ndarray:
    """Pixels that are not finite or equal the GDAL_NODATA value.

    The comparison happens in the raster's own data type: a float32 raster tagged ``9999.99`` stores
    ``9999.990234375``, which a float64 comparison would miss.
    """
    missing = ~np.isfinite(raw) if np.issubdtype(raw.dtype, np.floating) else np.zeros(raw.shape, dtype=bool)
    if nodata_tag is None:
        return missing
    text = str(nodata_tag).strip("\x00 ")
    try:
        nodata = float(text)  # a value too large for a float becomes inf and matches no finite pixel
    except ValueError as exc:
        raise DatasetError("GeoTIFF no-data tag is not a number") from exc
    if np.issubdtype(raw.dtype, np.floating):
        if np.isnan(nodata):
            return missing
        return missing | (raw == raw.dtype.type(nodata))
    try:
        # Integers are compared exactly: float() rounds INT64_MAX or UINT64_MAX past the end of the data type.
        exact = int(text)
    except ValueError:
        if not nodata.is_integer():
            return missing
        exact = int(nodata)
    info = np.iinfo(raw.dtype)
    if info.min <= exact <= info.max:
        missing |= raw == raw.dtype.type(exact)
    return missing


def read_dose_raster(handle: IO[bytes], grid: SurveyGrid) -> DoseRaster:
    """Read a north-up or south-up GeoTIFF in Sv/h and align it to the survey grid.

    Raster samples are matched to grid nodes. A ``PixelIsArea`` raster whose corner origin sits exactly on the
    first grid node (as in the provided data) is interpreted as point samples at the grid nodes; the alternative,
    pixel centres shifted by half a pixel, is used only when it is the one that lands on the grid.
    """
    try:
        with _quiet_tifffile(), tifffile.TiffFile(handle) as tif:
            page = tif.pages[0]
            raw = page.asarray()
            if raw.ndim != 2:
                raise DatasetError("GeoTIFF must have a single band")
            if raw.dtype == bool or not (np.issubdtype(raw.dtype, np.floating) or np.issubdtype(raw.dtype, np.integer)):
                raise DatasetError("GeoTIFF must contain real numbers")
            tags = page.tags
            missing = _missing_pixels(raw, tags[TAG_GDAL_NODATA].value if TAG_GDAL_NODATA in tags else None)
            with np.errstate(over="ignore"):
                values = raw.astype(float) * SV_TO_USV
            missing |= ~np.isfinite(values)  # values too large for a float in uSv/h
            values[missing] = np.nan
            if TAG_TRANSFORMATION in tags:
                m = list(tags[TAG_TRANSFORMATION].value)
                if not (abs(m[1]) <= 1e-9 and abs(m[4]) <= 1e-9):  # also rejects NaN terms
                    raise DatasetError("rotated GeoTIFFs are not supported")
                scale_x, origin_x, scale_y, origin_y = m[0], m[3], m[5], m[7]
            elif TAG_PIXEL_SCALE in tags and TAG_TIEPOINT in tags:
                sx, sy, _ = tags[TAG_PIXEL_SCALE].value
                i, j, _, tx, ty, _ = list(tags[TAG_TIEPOINT].value)[:6]
                scale_x, scale_y = sx, -sy  # tiepoint convention: rows go south
                origin_x, origin_y = tx - i * scale_x, ty - j * scale_y
            else:
                raise DatasetError("GeoTIFF has no georeferencing")
            geokeys = _geokeys(page)
    except DatasetError:
        raise
    except (
        tifffile.TiffFileError,
        ValueError,
        IndexError,
        KeyError,
        TypeError,
        zlib.error,
        EOFError,
        RuntimeError,
        NotImplementedError,
    ) as exc:
        # tifffile messages can quote raw tag values, so only a generic message is raised.
        raise DatasetError("GeoTIFF could not be read") from exc

    pixel_is_point = geokeys.get(KEY_RASTER_TYPE) == RASTER_PIXEL_IS_POINT
    epsg = geokeys.get(KEY_PROJECTED_CRS)
    col_pos = origin_x + scale_x * np.arange(values.shape[1])
    row_pos = origin_y + scale_y * np.arange(values.shape[0])

    def lands_on_grid(cols: np.ndarray, rows: np.ndarray) -> bool:
        tol = 0.05 * min(grid.step_m)
        return (
            cols.size == grid.easting.size
            and rows.size == grid.northing.size
            and np.allclose(np.sort(cols), grid.easting, rtol=0, atol=tol)
            and np.allclose(np.sort(rows), grid.northing, rtol=0, atol=tol)
        )

    shifted = False
    if not lands_on_grid(col_pos, row_pos):
        centre_cols, centre_rows = col_pos + scale_x / 2, row_pos + scale_y / 2
        if pixel_is_point or not lands_on_grid(centre_cols, centre_rows):
            raise DatasetError("GeoTIFF pixels do not line up with the CSV grid")
        col_pos, row_pos, shifted = centre_cols, centre_rows, True

    aligned = values[np.argsort(row_pos)][:, np.argsort(col_pos)]
    return DoseRaster(
        values_usv_h=aligned,
        missing_pixels=int(missing.sum()),
        easting=np.sort(col_pos),
        northing=np.sort(row_pos),
        epsg=epsg if epsg not in (0, EPSG_USER_DEFINED) else None,
        pixel_is_point=pixel_is_point,
        samples_at_pixel_centres=shifted,
    )


def load_dose_raster(cfg: InputConfig, grid: SurveyGrid) -> DoseRaster:
    if cfg.geotiff is None:
        raise DatasetError("no GeoTIFF configured (input.geotiff)")
    with open_member(cfg, cfg.geotiff) as handle:
        raster = read_dose_raster(handle, grid)
    if raster.epsg is not None and not _same_crs(raster.epsg, cfg.crs):
        raise DatasetError("GeoTIFF coordinate system does not match 'input.crs'")
    return raster


def _same_crs(epsg: int, configured: str) -> bool:
    """Whether the GeoTIFF's EPSG code names the configured CRS (an unknown code never matches)."""
    try:
        return CRS.from_epsg(epsg).equals(CRS.from_user_input(configured), ignore_axis_order=True)
    except CRSError:
        return False
