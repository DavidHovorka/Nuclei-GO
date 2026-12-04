"""Shared fixtures: small synthetic surveys written in the same format as the provided dataset."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import tifffile

ORIGIN = (458128.0275, 5549483.632)


def survey_frame(ncols=6, nrows=4, step=2.0, origin=ORIGIN, channels=8, seed=0, shuffle=True):
    """Return (frame, dose_grid) with dose_grid[row, col] in Sv/h, row 0 south."""
    rng = np.random.default_rng(seed)
    dose = rng.uniform(1e-7, 5e-6, size=(nrows, ncols))
    rows, cols = np.indices((nrows, ncols))
    frame = pd.DataFrame(
        {
            "X": (origin[0] + cols * step).ravel(),
            "Y": (origin[1] + rows * step).ravel(),
            "Z": 1.05,
            "H10": dose.ravel(),
        }
    )
    counts = rng.integers(0, 50, size=(nrows * ncols, channels)) * 6
    for k in range(channels):
        frame[f"ch_{k}"] = counts[:, k]
    if shuffle:
        frame = frame.sample(frac=1, random_state=seed).reset_index(drop=True)
    return frame, dose


def write_geotiff(path, values_north_up, origin_xy, step, south_up=True, raster_type=1, epsg=3045, nodata=None):
    """Write a GeoTIFF like the provided one: ModelTransformationTag, origin on a corner."""
    data = values_north_up[::-1] if south_up else values_north_up
    scale_y = step if south_up else -step
    transform = [step, 0, 0, origin_xy[0], 0, scale_y, 0, origin_xy[1], 0, 0, 0, 0, 0, 0, 0, 1]
    geokeys = [1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, raster_type, 3072, 0, 1, epsg]
    extratags = [(34264, "d", 16, transform, True), (34735, "H", len(geokeys), geokeys, True)]
    if nodata is not None:
        extratags.append((42113, "s", 0, str(nodata), True))
    tifffile.imwrite(path, data.astype(np.float32), extratags=extratags)


@pytest.fixture
def survey():
    return survey_frame()
