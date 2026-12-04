import math

import numpy as np
import pytest
import tifffile
from survey_helpers import survey_frame

from hotspots.config import parse_config
from hotspots.dataset import KEY_PROJECTED_CRS, TAG_GDAL_NODATA, _geokeys, load_dose_raster, load_survey
from hotspots.raster import crs_epsg, write_geotiff


def _setup(tmp_path, step=2.0):
    frame, dose = survey_frame(ncols=7, nrows=5, step=step)
    frame.to_csv(tmp_path / "data.csv", index=False)
    cfg = parse_config({"input": {"csv": "data.csv", "geotiff": "out.tif"}}, tmp_path).input
    return cfg, load_survey(cfg), dose * 1e6


def test_round_trip_through_the_dose_reader(tmp_path):
    cfg, grid, dose = _setup(tmp_path)
    values = dose.copy()
    values[1, 4] = np.nan
    write_geotiff(tmp_path / "out.tif", values / 1e6, grid.easting, grid.northing, cfg.crs)
    raster = load_dose_raster(cfg, grid)
    assert raster.samples_at_pixel_centres  # pixel centres on the grid nodes
    assert raster.epsg == 3045 and not raster.pixel_is_point
    assert raster.missing_pixels == 1 and np.isnan(raster.values_usv_h[1, 4])
    np.testing.assert_allclose(raster.values_usv_h, values, rtol=1e-6)
    np.testing.assert_allclose(raster.easting, grid.easting)
    np.testing.assert_allclose(raster.northing, grid.northing)


def test_layout_tags_and_determinism(tmp_path):
    cfg, grid, dose = _setup(tmp_path, step=1.0)
    write_geotiff(tmp_path / "a.tif", dose, grid.easting, grid.northing, cfg.crs)
    write_geotiff(tmp_path / "b.tif", dose, grid.easting, grid.northing, cfg.crs)
    assert (tmp_path / "a.tif").read_bytes() == (tmp_path / "b.tif").read_bytes()
    with tifffile.TiffFile(tmp_path / "a.tif") as tif:
        page = tif.pages[0]
        data = page.asarray()
        assert data.dtype == np.float32
        np.testing.assert_allclose(data[0], dose[-1], rtol=1e-6)  # first row is the northernmost
        assert _geokeys(page)[KEY_PROJECTED_CRS] == 3045
        assert page.tags[TAG_GDAL_NODATA].value == "nan"
        tiepoint = page.tags[33922].value
        assert tiepoint[3] == pytest.approx(grid.easting[0] - 0.5)
        assert tiepoint[4] == pytest.approx(grid.northing[-1] + 0.5)


def test_numeric_nodata_replaces_nan(tmp_path):
    cfg, grid, dose = _setup(tmp_path)
    values = dose.copy()
    values[0, 0] = np.nan
    write_geotiff(tmp_path / "out.tif", values, grid.easting, grid.northing, cfg.crs, nodata=-9999.0)
    with tifffile.TiffFile(tmp_path / "out.tif") as tif:
        assert tif.pages[0].asarray()[-1, 0] == -9999.0
    raster = load_dose_raster(cfg, grid)
    assert raster.missing_pixels == 1 and math.isnan(raster.values_usv_h[0, 0])


def test_shape_mismatch_and_epsg_lookup(tmp_path):
    cfg, grid, dose = _setup(tmp_path)
    with pytest.raises(ValueError):
        write_geotiff(tmp_path / "x.tif", dose[:-1], grid.easting, grid.northing, cfg.crs)
    assert crs_epsg("EPSG:3045") == 3045
