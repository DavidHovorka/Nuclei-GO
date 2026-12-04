"""Reading datasets in the task 4 format (a ZIP archive, a directory or a CSV file)."""

from __future__ import annotations

import hashlib
import io
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from synthgen.errors import SynthgenError
from synthgen.geotiff import Raster, read_raster

CSV_NAME = "Hackathon_data.csv"
TIF_NAME = "Complete_dose_map.tif"
GRID_TOLERANCE_M = 1e-3  # Absolute floor; the tolerance also scales with the step (1 %).


@dataclass(frozen=True)
class Grid:
    """Regular grid reconstructed from point coordinates."""

    x0: float
    y0: float
    step_x: float
    step_y: float
    nx: int
    ny: int
    ix: np.ndarray
    iy: np.ndarray


@dataclass
class Dataset:
    e: np.ndarray
    n: np.ndarray
    z: np.ndarray
    h10_sv_h: np.ndarray
    spectra: np.ndarray
    raster: Raster | None
    sha256: str

    @property
    def n_points(self) -> int:
        return len(self.e)

    @property
    def n_channels(self) -> int:
        return self.spectra.shape[1]

    def grid(self) -> Grid:
        return derive_grid(self.e, self.n)

    def raster_at_points(self) -> np.ndarray | None:
        """Raster values at the CSV points, or None when there is no raster.

        Follows the reference convention that the raster origin coincides with
        the first grid point, so every CSV point maps onto one pixel index.
        """
        if self.raster is None:
            return None
        col, row = self.raster.transform.pixel_of(self.e, self.n)
        rows, cols = self.raster.values.shape
        if col.min() < 0 or row.min() < 0 or col.max() >= cols or row.max() >= rows:
            raise SynthgenError("GeoTIFF does not cover all CSV points.")
        return self.raster.values[row, col].astype(float)


def infer_axis(values: np.ndarray, name: str) -> tuple[float, float, int]:
    """Start, step and count of a regular axis; raises SynthgenError otherwise."""
    unique = np.unique(np.round(values, 6))
    if len(unique) == 1:
        return float(unique[0]), 1.0, 1
    # The step comes from the whole span, not from neighbouring points: coordinates
    # rounded to 10 significant digits make individual gaps uneven (for example
    # 0.333 and 0.334 m), and a step taken from one gap drifts along the axis.
    step = float((unique[-1] - unique[0]) / (len(unique) - 1))
    index = np.rint((unique - unique[0]) / step)
    tolerance = max(GRID_TOLERANCE_M, 0.01 * step)
    if np.abs(unique - (unique[0] + index * step)).max() > tolerance or len(unique) != index[-1] + 1:
        raise SynthgenError(f"Coordinate {name} does not form a regular grid.")
    return float(unique[0]), step, len(unique)


def derive_grid(e: np.ndarray, n: np.ndarray) -> Grid:
    """Reconstruct a regular grid from coordinates, independent of row order."""
    x0, step_x, nx = infer_axis(e, "X")
    y0, step_y, ny = infer_axis(n, "Y")
    ix = np.rint((e - x0) / step_x).astype(np.int64)
    iy = np.rint((n - y0) / step_y).astype(np.int64)
    if len(np.unique(ix * ny + iy)) != len(e):
        raise SynthgenError("Dataset contains duplicate grid points.")
    return Grid(x0=x0, y0=y0, step_x=step_x, step_y=step_y, nx=nx, ny=ny, ix=ix, iy=iy)


def _parse_csv(data: bytes) -> tuple[np.ndarray, ...]:
    try:
        frame = pd.read_csv(io.BytesIO(data))
    except (ValueError, pd.errors.ParserError, UnicodeDecodeError, MemoryError):
        raise SynthgenError("CSV could not be parsed.") from None
    missing = [c for c in ("X", "Y", "Z", "H10", "ch_0") if c not in frame.columns]
    if missing:
        raise SynthgenError(f"CSV is missing required columns: {', '.join(missing)}.")
    channels = [c for c in frame.columns if c.startswith("ch_")]
    expected = [f"ch_{k}" for k in range(len(channels))]
    if channels != expected:
        raise SynthgenError("Spectrum columns must be ch_0 to ch_N in order.")
    spectra = frame[channels].to_numpy()
    if not np.issubdtype(spectra.dtype, np.integer):
        raise SynthgenError("Spectrum columns must contain integer counts.")
    return (
        frame["X"].to_numpy(float),
        frame["Y"].to_numpy(float),
        frame["Z"].to_numpy(float),
        frame["H10"].to_numpy(float),
        spectra.astype(np.int64),
    )


def load_dataset(path: str | Path) -> Dataset:
    """Load a dataset from a ZIP archive, a directory or a bare CSV file."""
    path = Path(path)
    tif_bytes = None
    if path.is_dir():
        csv_bytes = (path / CSV_NAME).read_bytes()
        if (path / TIF_NAME).exists():
            tif_bytes = (path / TIF_NAME).read_bytes()
    elif zipfile.is_zipfile(path):
        try:
            with zipfile.ZipFile(path) as archive:
                names = {Path(name).name: name for name in archive.namelist()}
                if CSV_NAME not in names:
                    raise SynthgenError(f"Archive does not contain {CSV_NAME}.")
                csv_bytes = archive.read(names[CSV_NAME])
                if TIF_NAME in names:
                    tif_bytes = archive.read(names[TIF_NAME])
        except (zipfile.BadZipFile, EOFError, NotImplementedError, RuntimeError):
            # Messages from zipfile name archive members, so they are not passed on.
            raise SynthgenError("Dataset archive is damaged or unsupported.") from None
    else:
        csv_bytes = path.read_bytes()
    digest = hashlib.sha256(csv_bytes).hexdigest()
    e, n, z, h10, spectra = _parse_csv(csv_bytes)
    raster = read_raster(io.BytesIO(tif_bytes)) if tif_bytes is not None else None
    return Dataset(e=e, n=n, z=z, h10_sv_h=h10, spectra=spectra, raster=raster, sha256=digest)
