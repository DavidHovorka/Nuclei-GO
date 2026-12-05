import zipfile

import numpy as np
import pandas as pd
import pytest
import tifffile
from pyproj import CRS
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
        (lambda f: pd.concat([f, f.iloc[:1]], ignore_index=True), "duplicate"),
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


@pytest.mark.parametrize("epsg", [3044, 32000])  # another UTM zone, an unassigned code
def test_geotiff_in_another_crs_is_rejected(tmp_path, epsg):
    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    write_geotiff(tmp_path / "dose.tif", dose[::-1], ORIGIN, 1.0, epsg=epsg)
    cfg = _config(tmp_path).input
    with pytest.raises(DatasetError, match="coordinate system") as info:
        load_dose_raster(cfg, load_survey(cfg))
    assert str(epsg) not in str(info.value)


def test_geotiff_epsg_matching_a_crs_definition_is_accepted(tmp_path):
    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    write_geotiff(tmp_path / "dose.tif", dose[::-1], ORIGIN, 1.0, epsg=3045)
    cfg = _config(tmp_path, crs=CRS.from_epsg(3045).to_wkt()).input
    raster = load_dose_raster(cfg, load_survey(cfg))
    np.testing.assert_allclose(raster.values_usv_h, dose * 1e6, rtol=1e-6)


@pytest.mark.parametrize("step, origin", [(0.1, (458128.0005, 5549483.0005)), (0.5, (458128.12345, 5549483.98765))])
def test_fractional_steps_and_origins_are_accepted(step, origin):
    frame, dose = survey_frame(ncols=11, nrows=3, step=step, origin=origin)
    grid = grid_from_frame(frame)
    assert grid.shape == (3, 11)
    assert grid.step_m == pytest.approx((step, step))
    np.testing.assert_allclose(grid.dose_usv_h, dose * 1e6)


def test_sub_tolerance_rounding_in_opposite_directions_is_accepted():
    frame, dose = survey_frame(ncols=5, nrows=3, step=1.0, shuffle=False)
    jitter = {0: 0.0, 1: 0.0004, 2: -0.0004, 3: 0.0004, 4: -0.0004}
    column = np.rint(frame["X"] - ORIGIN[0]).astype(int)
    frame["X"] = frame["X"] + column.map(jitter)
    grid = grid_from_frame(frame)
    assert grid.shape == (3, 5)
    assert grid.step_m[0] == pytest.approx(1.0, abs=1e-3)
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


def test_missing_points_become_invalid_nodes():
    frame, dose = survey_frame(ncols=6, nrows=4, step=2.0, shuffle=False)
    dropped = frame.drop(index=[3, 14])  # row 0 col 3, row 2 col 2 (x-major order: index = row * 6 + col)
    grid = grid_from_frame(dropped.sample(frac=1, random_state=1))
    assert grid.shape == (4, 6) and grid.missing_nodes == 2
    assert not grid.valid[0, 3] and not grid.valid[2, 2] and grid.valid.sum() == 22
    assert np.isnan(grid.dose_usv_h[0, 3]) and np.isnan(grid.height_m[2, 2])
    assert (grid.counts[0, 3] == 0).all()
    np.testing.assert_allclose(grid.dose_usv_h[grid.valid], (dose * 1e6)[grid.valid])


def test_missing_grid_lines_are_filled_in():
    frame, _ = survey_frame(ncols=6, nrows=5, step=2.0, shuffle=False)
    x_line = frame["X"].unique()[2]
    y_line = frame["Y"].unique()[3]
    grid = grid_from_frame(frame[(frame["X"] != x_line) & (frame["Y"] != y_line)])
    assert grid.shape == (5, 6) and grid.step_m == pytest.approx((2.0, 2.0))
    assert not grid.valid[:, 2].any() and not grid.valid[3, :].any()
    assert grid.missing_nodes == 5 + 6 - 1


def test_too_sparse_points_are_rejected():
    frame, _ = survey_frame(ncols=6, nrows=4, step=2.0, shuffle=False)
    stray = frame.iloc[:1].assign(X=frame["X"].max() + 0.002)  # 2 mm off: a 2 mm "step" would need 6000 lines
    with pytest.raises(DatasetError, match="sparse"):
        grid_from_frame(pd.concat([frame, stray], ignore_index=True))


def test_fractional_counts_are_rejected_and_whole_floats_accepted():
    frame, _ = survey_frame(shuffle=False)
    as_float = frame.assign(ch_2=frame["ch_2"].astype(float))
    assert grid_from_frame(as_float).counts.dtype == np.int64
    frame = frame.astype({"ch_2": float})
    frame.loc[5, "ch_2"] = 12.5
    with pytest.raises(DatasetError, match="whole numbers") as info:
        grid_from_frame(frame)
    assert "12.5" not in str(info.value)


def test_unreadable_geotiff_gives_a_generic_dataset_error(tmp_path):
    frame, _ = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    (tmp_path / "dose.tif").write_bytes(b"II*\x00garbage-private-bytes")
    cfg = _config(tmp_path).input
    with pytest.raises(DatasetError, match="could not be read") as info:
        load_dose_raster(cfg, load_survey(cfg))
    assert "private" not in str(info.value)


def test_corrupt_zip_archive_raises_dataset_error_without_leaking_details(tmp_path):
    base = tmp_path / "private-dir"
    base.mkdir()
    (base / "bad.zip").write_bytes(b"not-a-zip-secret-payload")
    cfg = _config(base, archive="bad.zip").input
    with pytest.raises(DatasetError, match="ZIP") as info:
        load_survey(cfg)
    assert "private" not in str(info.value) and "secret" not in str(info.value)


def test_empty_csv_raises_dataset_error(tmp_path):
    (tmp_path / "data.csv").write_text("")
    cfg = _config(tmp_path).input
    with pytest.raises(DatasetError, match="parsed"):
        load_survey(cfg)


def test_header_only_csv_raises_dataset_error(tmp_path):
    (tmp_path / "data.csv").write_text("X,Y,Z,H10,ch_0\n")
    cfg = _config(tmp_path).input
    with pytest.raises(DatasetError, match="no data rows"):
        load_survey(cfg)


def _write_zip(path, members, compression=zipfile.ZIP_STORED):
    with zipfile.ZipFile(path, "w", compression=compression) as archive:
        for name, text in members:
            archive.writestr(name, text)


def test_archive_member_names_keep_leading_dots(tmp_path):
    frame, dose = survey_frame()
    other, _ = survey_frame(seed=5)
    _write_zip(
        tmp_path / "set.zip", [("data.csv", other.to_csv(index=False)), (".data.csv", frame.to_csv(index=False))]
    )
    grid = load_survey(_config(tmp_path, archive="set.zip", csv=".data.csv").input)
    np.testing.assert_allclose(np.sort(grid.dose_usv_h.ravel()), np.sort(dose.ravel() * 1e6))


def test_archive_member_with_dot_slash_prefix_is_found(tmp_path):
    frame, dose = survey_frame()
    _write_zip(tmp_path / "set.zip", [("./data.csv", frame.to_csv(index=False))])
    grid = load_survey(_config(tmp_path, archive="set.zip", csv="./data.csv").input)
    np.testing.assert_allclose(np.sort(grid.dose_usv_h.ravel()), np.sort(dose.ravel() * 1e6))


def test_archive_written_with_backslash_separators_is_found(tmp_path):
    # Some Windows tools (e.g. Compress-Archive of Windows PowerShell 5.1) store "Dataset\\data.csv".
    frame, dose = survey_frame()
    _write_zip(tmp_path / "set.zip", [("Dataset\\data.csv", frame.to_csv(index=False))])
    for csv in ("data.csv", "Dataset/data.csv"):
        grid = load_survey(_config(tmp_path, archive="set.zip", csv=csv).input)
        np.testing.assert_allclose(np.sort(grid.dose_usv_h.ravel()), np.sort(dose.ravel() * 1e6))


def test_corrupt_compressed_member_raises_dataset_error(tmp_path):
    frame, _ = survey_frame()
    path = tmp_path / "set.zip"
    _write_zip(path, [("data.csv", frame.to_csv(index=False))], zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo("data.csv")
    raw = bytearray(path.read_bytes())
    start = info.header_offset + 30 + len(info.filename.encode()) + len(info.extra)
    raw[start : start + 40] = b"\xff" * 40  # invalid deflate stream
    path.write_bytes(bytes(raw))
    with pytest.raises(DatasetError, match="ZIP"):
        load_survey(_config(tmp_path, archive="set.zip").input)


def test_encrypted_member_raises_dataset_error(tmp_path):
    path = tmp_path / "set.zip"
    _write_zip(path, [("data.csv", "X,Y\n")])
    raw = bytearray(path.read_bytes())
    for signature, flag_offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        raw[raw.index(signature) + flag_offset] |= 0x1  # mark as encrypted: zipfile needs a password
    path.write_bytes(bytes(raw))
    with pytest.raises(DatasetError, match="ZIP"):
        load_survey(_config(tmp_path, archive="set.zip").input)


@pytest.mark.parametrize("column, value", [("ch_0", True), ("H10", True), ("Z", 1 + 2j)])
def test_bool_and_complex_columns_are_rejected(column, value):
    frame, _ = survey_frame(shuffle=False)
    frame[column] = value
    with pytest.raises(DatasetError, match="non-numeric"):
        grid_from_frame(frame)


def test_uint64_counts_do_not_wrap_to_negative():
    frame, _ = survey_frame(shuffle=False)
    channels = [c for c in frame.columns if c.startswith("ch_")]
    frame = frame.astype(dict.fromkeys(channels, np.uint64))  # all uint64: no float common type
    frame.loc[0, "ch_1"] = np.uint64(2**63 + 6)
    with pytest.raises(DatasetError, match="too large"):
        grid_from_frame(frame)


def test_dose_overflowing_to_inf_is_rejected():
    frame, _ = survey_frame(shuffle=False)
    frame.loc[0, "H10"] = 1e305
    with pytest.raises(DatasetError, match="too large") as info:
        grid_from_frame(frame)
    assert "305" not in str(info.value)


def _write_raw_geotiff(path, data_south_up, transform=None, epsg=3045, nodata=None):
    """Like ``write_geotiff`` but keeps the data type and takes a raw ModelTransformationTag."""
    if transform is None:
        transform = [1.0, 0, 0, ORIGIN[0], 0, 1.0, 0, ORIGIN[1], 0, 0, 0, 0, 0, 0, 0, 1]
    geokeys = [1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, epsg]
    extratags = [(34264, "d", 16, transform, True), (34735, "H", len(geokeys), geokeys, True)]
    if nodata is not None:
        extratags.append((42113, "s", 0, str(nodata), True))
    tifffile.imwrite(path, data_south_up, extratags=extratags)


def _grid_and_config(tmp_path):
    frame, dose = survey_frame(ncols=5, nrows=4, step=1.0)
    frame.to_csv(tmp_path / "data.csv", index=False)
    cfg = _config(tmp_path).input
    return load_survey(cfg), cfg, dose


@pytest.mark.parametrize("dtype", [bool, np.complex64])
def test_geotiff_with_non_real_values_is_rejected(tmp_path, dtype):
    grid, cfg, dose = _grid_and_config(tmp_path)
    _write_raw_geotiff(tmp_path / "dose.tif", np.ones(dose.shape, dtype=dtype))
    with pytest.raises(DatasetError):
        load_dose_raster(cfg, grid)


@pytest.mark.parametrize("dtype", [np.uint64, np.int64])
def test_integer_no_data_at_the_end_of_the_type_range_is_masked(tmp_path, dtype):
    grid, cfg, dose = _grid_and_config(tmp_path)
    nodata = int(np.iinfo(dtype).max)
    data = np.ones(dose.shape, dtype=dtype)
    data[1, 2] = nodata
    _write_raw_geotiff(tmp_path / "dose.tif", data, nodata=nodata)
    raster = load_dose_raster(cfg, grid)
    assert raster.missing_pixels == 1 and np.isnan(raster.values_usv_h[1, 2])


def test_nan_rotation_term_is_rejected(tmp_path):
    grid, cfg, dose = _grid_and_config(tmp_path)
    transform = [1.0, float("nan"), 0, ORIGIN[0], 0, 1.0, 0, ORIGIN[1], 0, 0, 0, 0, 0, 0, 0, 1]
    _write_raw_geotiff(tmp_path / "dose.tif", dose.astype(np.float32), transform=transform)
    with pytest.raises(DatasetError, match="rotated"):
        load_dose_raster(cfg, grid)


@pytest.mark.parametrize("epsg", [0, 32767])
def test_undefined_and_user_defined_epsg_codes_are_none(tmp_path, epsg):
    grid, cfg, dose = _grid_and_config(tmp_path)
    _write_raw_geotiff(tmp_path / "dose.tif", dose.astype(np.float32), epsg=epsg)
    assert load_dose_raster(cfg, grid).epsg is None


def test_raster_values_overflowing_in_usv_h_are_missing(tmp_path):
    grid, cfg, dose = _grid_and_config(tmp_path)
    data = dose.astype(np.float64)
    data[2, 3] = 1e305
    _write_raw_geotiff(tmp_path / "dose.tif", data)
    raster = load_dose_raster(cfg, grid)
    assert raster.missing_pixels == 1 and np.isnan(raster.values_usv_h[2, 3])
    assert np.isinf(raster.values_usv_h).sum() == 0


def test_crs_with_distorted_metres_at_the_site_is_rejected(tmp_path):
    # Web Mercator coordinates of a site at 50 degrees north: 1 m on the grid is 0.64 m on the ground, so every
    # area would be 2.4 times too large.
    frame, _ = survey_frame(origin=(1605000.0, 6460000.0))
    frame.to_csv(tmp_path / "data.csv", index=False)
    with pytest.raises(DatasetError, match="distorts distances") as info:
        load_survey(_config(tmp_path, crs="EPSG:3857").input)
    assert "3857" not in str(info.value)
    frame, _ = survey_frame()
    frame.to_csv(tmp_path / "data.csv", index=False)
    assert load_survey(_config(tmp_path, crs="EPSG:3045").input).shape == (4, 6)


def test_grid_outside_the_crs_domain_is_rejected_at_load(tmp_path):
    # Coordinates in millimetres: EPSG:3045 maps them to inf. Without this check every step before the export
    # silently dropped its polygons (an empty isolines GeoJSON with exit code 0 for --steps isolines).
    frame, _ = survey_frame(origin=(4.58e8, 5.55e9))
    frame.to_csv(tmp_path / "data.csv", index=False)
    with pytest.raises(DatasetError, match="outside the valid domain of 'input.crs'") as info:
        load_survey(_config(tmp_path, crs="EPSG:3045").input)
    assert "458" not in str(info.value)
