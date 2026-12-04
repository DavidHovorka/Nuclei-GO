"""Writing single-band GeoTIFFs of grid fields (used for dose and per-nuclide maps).

Layout written by :func:`write_geotiff`:

* north-up (first row is the northernmost grid row), ``float32``, deflate-compressed;
* ``PixelIsArea`` with ModelPixelScale + ModelTiepoint so that pixel centres fall exactly on the grid nodes
  (the raster extends half a step beyond the outermost nodes);
* GeoKeys: projected model, ``ProjectedCSTypeGeoKey`` with the EPSG code of the CRS (omitted when the CRS has
  no EPSG code);
* missing values (NaN) stay NaN and the GDAL_NODATA tag says ``nan``, or a numeric ``nodata`` value replaces
  them. No timestamps are written, so the same input gives a byte-identical file.

:func:`hotspots.dataset.read_dose_raster` reads these files back onto the same grid.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import tifffile
from pyproj import CRS

from .dataset import (
    KEY_PROJECTED_CRS,
    KEY_RASTER_TYPE,
    TAG_GDAL_NODATA,
    TAG_GEOKEYS,
    TAG_PIXEL_SCALE,
    TAG_TIEPOINT,
)

KEY_MODEL_TYPE = 1024
KEY_LINEAR_UNITS = 3076
MODEL_TYPE_PROJECTED = 1
RASTER_PIXEL_IS_AREA = 1
LINEAR_UNIT_METRE = 9001


def crs_epsg(crs: str) -> int | None:
    """EPSG code of a CRS definition, or ``None`` when it has none."""
    return CRS.from_user_input(crs).to_epsg()


def _geokeys(epsg: int | None) -> list[int]:
    keys = [(KEY_MODEL_TYPE, MODEL_TYPE_PROJECTED), (KEY_RASTER_TYPE, RASTER_PIXEL_IS_AREA)]
    if epsg is not None:
        keys.append((KEY_PROJECTED_CRS, epsg))
    keys.append((KEY_LINEAR_UNITS, LINEAR_UNIT_METRE))
    header = [1, 1, 0, len(keys)]  # GeoTIFF 1.0, key revision 1.0
    return header + [v for key, value in keys for v in (key, 0, 1, value)]


def write_geotiff(
    path: Path,
    values: np.ndarray,
    easting: np.ndarray,
    northing: np.ndarray,
    crs: str,
    nodata: float = math.nan,
) -> None:
    """Write ``values`` (``(nrows, ncols)``, row 0 south, NaN = missing) on the grid ``easting`` x ``northing``."""
    values = np.asarray(values, dtype=float)
    if values.shape != (northing.size, easting.size):
        raise ValueError("values do not match the grid shape")
    step_e = float(np.diff(easting).mean()) if easting.size > 1 else 1.0
    step_n = float(np.diff(northing).mean()) if northing.size > 1 else 1.0
    data = values[::-1].astype(np.float32)  # north-up
    if not math.isnan(nodata):
        data[~np.isfinite(data)] = nodata
    west = float(easting[0]) - step_e / 2
    north = float(northing[-1]) + step_n / 2
    geokeys = _geokeys(crs_epsg(crs))
    extratags = [
        (TAG_PIXEL_SCALE, "d", 3, (step_e, step_n, 0.0), True),
        (TAG_TIEPOINT, "d", 6, (0.0, 0.0, 0.0, west, north, 0.0), True),
        (TAG_GEOKEYS, "H", len(geokeys), geokeys, True),
        (TAG_GDAL_NODATA, "s", 0, "nan" if math.isnan(nodata) else repr(float(nodata)), True),
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    tifffile.imwrite(
        path,
        data,
        compression="zlib",
        photometric="minisblack",
        metadata=None,
        software="hotspots",
        extratags=extratags,
    )
