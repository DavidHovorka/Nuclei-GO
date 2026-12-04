import zipfile

import numpy as np
import pytest
from survey_helpers import ORIGIN, survey_frame, write_geotiff

from hotspots.config import parse_config
from hotspots.dataset import DatasetError, grid_from_frame, load_dose_raster, load_survey


def test_grid_is_rebuilt_from_coordinates_in_any_row_order():
    frame, dose = survey_frame(ncols=7, nrows=3, step=2.0, shuffle=True)
    grid = grid_from_frame(frame)
    assert grid.shape == (3, 7)
    assert grid.step_m == (2.0, 2.0)
    np.testing.assert_allclose(grid.dose_usv_h, dose * 1e6)
    assert grid.easting[0] == pytest.approx(ORIGIN[0])
    assert grid.northing[0] == pytest.approx(ORIGIN[1])


def test_count_scale_factor_detects_multiples():
    frame, _ = survey_frame()
    assert grid_from_frame(frame).count_scale_factor() % 6 == 0


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda f: f.drop(index=0), "complete grid"),
        (lambda f: f.drop(columns=["H10"]), "missing columns"),
        (lambda f: f.drop(columns=["ch_3"]), "without gaps"),
        (lambda f: f.assign(X=f["X"].where(f["X"] != f["X"].max(), f["X"].max() + 0.7)), "evenly spaced"),
    ],
)
def test_invalid_grids_are_rejected(mutate, message):
    frame, _ = survey_frame(shuffle=False)
    with pytest.raises(DatasetError, match=message):
        grid_from_frame(mutate(frame))


def test_error_messages_do_not_leak_values():
    frame, _ = survey_frame(shuffle=False)
    frame.loc[0, "H10"] = np.nan
    with pytest.raises(DatasetError) as info:
        grid_from_frame(frame)
    assert "nan" not in str(info.value).lower()


def _config(tmp_path, **inp):
    return parse_config({"input": {"csv": "data.csv", "geotiff": "dose.tif", **inp}}, tmp_path)


def test_reads_plain_files_and_zip_archives(tmp_path):
    frame, dose = survey_frame()
    frame.to_csv(tmp_path / "data.csv", index=False)
    plain = load_survey(_config(tmp_path).input)
    with zipfile.ZipFile(tmp_path / "set.zip", "w") as archive:
        archive.writestr("nested/data.csv", (tmp_path / "data.csv").read_text())
    zipped = load_survey(_config(tmp_path, archive="set.zip").input)
    np.testing.assert_allclose(plain.dose_usv_h, zipped.dose_usv_h)


@pytest.mark.parametrize("south_up", [True, False])
def test_geotiff_is_aligned_regardless_of_storage_direction(tmp_path, south_up):
    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    north_up = dose[::-1]
    top = ORIGIN[1] + 3.0
    origin = ORIGIN if south_up else (ORIGIN[0], top)
    write_geotiff(tmp_path / "dose.tif", north_up, origin, 1.0, south_up=south_up)
    cfg = _config(tmp_path).input
    raster = load_dose_raster(cfg, load_survey(cfg))
    np.testing.assert_allclose(raster.values_usv_h, dose * 1e6, rtol=1e-6)
    assert raster.epsg == 3045
    assert not raster.samples_at_pixel_centres


def test_geotiff_with_pixel_centres_on_grid_nodes(tmp_path):
    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    write_geotiff(tmp_path / "dose.tif", dose[::-1], (ORIGIN[0] - 0.5, ORIGIN[1] - 0.5), 1.0)
    cfg = _config(tmp_path).input
    raster = load_dose_raster(cfg, load_survey(cfg))
    assert raster.samples_at_pixel_centres
    np.testing.assert_allclose(raster.values_usv_h, dose * 1e6, rtol=1e-6)


def test_misplaced_geotiff_is_rejected(tmp_path):
    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    write_geotiff(tmp_path / "dose.tif", dose[::-1], (ORIGIN[0] + 10, ORIGIN[1]), 1.0)
    cfg = _config(tmp_path).input
    with pytest.raises(DatasetError, match="line up"):
        load_dose_raster(cfg, load_survey(cfg))


@pytest.mark.parametrize("step, origin", [(0.1, (458128.0005, 5549483.0005)), (0.5, (458128.12345, 5549483.98765))])
def test_fractional_steps_and_origins_are_accepted(step, origin):
    frame, dose = survey_frame(ncols=11, nrows=3, step=step, origin=origin)
    grid = grid_from_frame(frame)
    assert grid.shape == (3, 11)
    assert grid.step_m == pytest.approx((step, step))
    np.testing.assert_allclose(grid.dose_usv_h, dose * 1e6)


def test_non_numeric_values_are_rejected_without_echoing_them():
    frame, _ = survey_frame(shuffle=False)
    frame["X"] = frame["X"].astype(object)
    frame.loc[0, "X"] = "secret-value"
    with pytest.raises(DatasetError) as info:
        grid_from_frame(frame)
    assert "secret" not in str(info.value)


@pytest.mark.parametrize(
    "fill, nodata",
    [
        (9999.0, 9999),
        (np.nan, None),
        (-1.0, -1),
        (9999.99, "9999.99"),
        (-3.4028234663852886e38, "-3.4028234663852886e+38"),
    ],
)
def test_geotiff_no_data_pixels_are_masked(tmp_path, fill, nodata):
    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    north_up = dose[::-1].copy()
    north_up[0, 2] = fill  # north row, middle column
    write_geotiff(tmp_path / "dose.tif", north_up, ORIGIN, 1.0, nodata=nodata)
    cfg = _config(tmp_path).input
    raster = load_dose_raster(cfg, load_survey(cfg))
    assert raster.missing_pixels == 1
    assert np.isnan(raster.values_usv_h[3, 2])
    assert np.isfinite(np.delete(raster.values_usv_h.ravel(), 3 * 5 + 2)).all()


def test_invalid_no_data_tag_is_not_logged(tmp_path, capfd, caplog):
    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    write_geotiff(tmp_path / "dose.tif", dose[::-1], ORIGIN, 1.0, nodata="private-secret-value")
    cfg = _config(tmp_path).input
    with pytest.raises(DatasetError) as info:
        load_dose_raster(cfg, load_survey(cfg))
    captured = capfd.readouterr()
    for text in (str(info.value), captured.out, captured.err, caplog.text):
        assert "secret" not in text
