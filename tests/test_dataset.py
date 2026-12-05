import zipfile

import numpy as np
import pytest
import tifffile

from synthgen.dataset import infer_axis, load_dataset
from synthgen.errors import SynthgenError
from synthgen.generation import generate
from synthgen.geotiff import read_raster


def test_damaged_archive_fails_without_member_names(toy_model, small_scene, tmp_path):
    generate(small_scene, toy_model, tmp_path / "data")
    archive = tmp_path / "Dataset.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.write(tmp_path / "data" / "Hackathon_data.csv", arcname="SECRET_FOLDER/Hackathon_data.csv")
    raw = bytearray(archive.read_bytes())
    raw[200] ^= 0xFF  # Corrupt the stored CSV payload so the CRC check fails.
    archive.write_bytes(bytes(raw))
    with pytest.raises(SynthgenError, match="archive is damaged") as info:
        load_dataset(archive)
    assert "SECRET" not in str(info.value)


def test_tiff_without_pages_fails_cleanly(tmp_path):
    path = tmp_path / "empty.tif"
    path.write_bytes(b"II*\x00\x00\x00\x00\x00")  # Valid header, first IFD offset 0: no pages.
    with pytest.raises(SynthgenError, match="GeoTIFF"):
        read_raster(path)


def test_unparsable_csv_fails_cleanly(tmp_path):
    path = tmp_path / "Hackathon_data.csv"
    path.write_bytes(b'X,Y\n"unterminated')
    with pytest.raises(SynthgenError):
        load_dataset(path)


def _write_csv(path, rows, header="X,Y,Z,H10,ch_0,ch_1"):
    path.write_text(header + "\n" + "\n".join(rows) + "\n")
    return path


def test_irregular_axis_is_rejected():
    # Regression: 0, 0.01 and 3 m all lie within tolerance of some multiple of the 1.5 m span step.
    with pytest.raises(SynthgenError, match="regular grid"):
        infer_axis(np.array([0.0, 0.01, 3.0]), "X")
    assert infer_axis(np.array([2.0, 0.0, 1.0, 1.0]), "X") == (0.0, 1.0, 3)


@pytest.mark.parametrize("values", [np.array([]), np.array([0.0, np.nan, 1.0]), np.array([0.0, np.inf])])
def test_empty_or_non_finite_axis_is_rejected(values):
    with pytest.raises(SynthgenError, match="finite"):
        infer_axis(values, "X")


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        (["0,0,1,1e-7,1,2", "1,0,1,secret_cell,1,2"], "must contain numbers"),
        (["0,0,1,1e-7,1,2", "1,0,1,,1,2"], "finite"),
        (["0,0,1,inf,1,2", "1,0,1,1e-7,1,2"], "finite"),
        (["0,0,1,1e-7,1,-2", "1,0,1,1e-7,1,2"], "negative"),
        ([], "no data rows"),
    ],
)
def test_invalid_csv_values_fail_cleanly(tmp_path, rows, message):
    path = _write_csv(tmp_path / "Hackathon_data.csv", rows)
    with pytest.raises(SynthgenError, match=message) as info:
        load_dataset(path)
    assert "secret" not in str(info.value)


def test_counts_beyond_int64_do_not_wrap_around(tmp_path):
    # pandas reads 2**64 - 1 as uint64; casting it to int64 used to give -1.
    rows = ["0,0,1,1e-7,18446744073709551615", "1,0,1,1e-7,2"]
    path = _write_csv(tmp_path / "Hackathon_data.csv", rows, header="X,Y,Z,H10,ch_0")
    with pytest.raises(SynthgenError, match="too large"):
        load_dataset(path)


def test_zip_with_two_dataset_csvs_is_rejected(toy_model, small_scene, tmp_path):
    generate(small_scene, toy_model, tmp_path / "data")
    archive = tmp_path / "Dataset.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.write(tmp_path / "data" / "Hackathon_data.csv", arcname="a/Hackathon_data.csv")
        zf.write(tmp_path / "data" / "Hackathon_data.csv", arcname="b/Hackathon_data.csv")
    with pytest.raises(SynthgenError, match="more than one copy"):
        load_dataset(archive)


def test_zip_with_windows_separators_is_read(toy_model, small_scene, tmp_path):
    # Same archives as hotspots.dataset accepts: some Windows tools store "\\" in member names.
    generate(small_scene, toy_model, tmp_path / "data")
    archive = tmp_path / "Dataset.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for name in ("Hackathon_data.csv", "Complete_dose_map.tif"):
            zf.write(tmp_path / "data" / name, arcname=f"Dataset\\{name}")
    data = load_dataset(archive)
    assert data.n_points == 273 and data.raster is not None


def test_zip_directory_entries_are_ignored(toy_model, small_scene, tmp_path):
    generate(small_scene, toy_model, tmp_path / "data")
    archive = tmp_path / "Dataset.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("Complete_dose_map.tif/", b"")  # A directory named like the raster.
        zf.write(tmp_path / "data" / "Hackathon_data.csv", arcname="Hackathon_data.csv")
    data = load_dataset(archive)
    assert data.raster is None and data.n_points == 273


def test_corrupt_deflate_stream_fails_cleanly(toy_model, small_scene, tmp_path):
    generate(small_scene, toy_model, tmp_path / "data")
    archive = tmp_path / "Dataset.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(tmp_path / "data" / "Hackathon_data.csv", arcname="SECRET/Hackathon_data.csv")
    raw = bytearray(archive.read_bytes())
    start = raw.index(b"Hackathon_data.csv") + len("Hackathon_data.csv")
    raw[start : start + 64] = b"\xff" * 64  # Garbage at the start of the deflate stream (zlib.error).
    archive.write_bytes(bytes(raw))
    with pytest.raises(SynthgenError, match="archive is damaged") as info:
        load_dataset(archive)
    assert "SECRET" not in str(info.value)


def _geotiff(path, values, tags):
    tifffile.imwrite(
        path, np.asarray(values, dtype=np.float32), photometric="minisblack", planarconfig="contig", extratags=tags
    )
    return path


_SCALE = (33550, "d", 3, (1.0, 1.0, 0.0), True)
_TIE = (33922, "d", 6, (0.0, 0.0, 0.0, 100.0, 200.0, 0.0), True)
_KEYS = (34735, "H", 8, (1, 1, 0, 1, 3072, 0, 1, 3045), True)


def test_multi_band_geotiff_is_rejected(tmp_path):
    path = _geotiff(tmp_path / "rgb.tif", np.zeros((4, 5, 3)), [_SCALE, _TIE, _KEYS])
    with pytest.raises(SynthgenError, match="single band"):
        read_raster(path)


def test_several_tiepoints_are_read_from_the_first(tmp_path):
    tie = (33922, "d", 12, (0.0, 0.0, 0.0, 100.0, 200.0, 0.0) * 2, True)
    raster = read_raster(_geotiff(tmp_path / "a.tif", np.zeros((4, 5)), [_SCALE, tie, _KEYS]))
    assert (raster.transform.x0, raster.transform.y0, raster.transform.step_y) == (100.0, 200.0, -1.0)


@pytest.mark.parametrize(
    "tags",
    [
        [_SCALE, (33922, "d", 3, (0.0, 0.0, 0.0), True)],  # Truncated tiepoint.
        [(33550, "d", 3, (0.0, 1.0, 0.0), True), _TIE],  # Zero pixel size.
        [(33550, "d", 3, (np.inf, 1.0, 0.0), True), _TIE],
    ],
)
def test_malformed_georeferencing_fails_cleanly(tmp_path, tags):
    with pytest.raises(SynthgenError, match="GeoTIFF"):
        read_raster(_geotiff(tmp_path / "a.tif", np.zeros((4, 5)), [*tags, _KEYS]))


@pytest.mark.parametrize("code", [0, 32767])
def test_undefined_epsg_codes_map_to_none(tmp_path, code):
    keys = (34735, "H", 8, (1, 1, 0, 1, 3072, 0, 1, code), True)
    assert read_raster(_geotiff(tmp_path / "a.tif", np.zeros((4, 5)), [_SCALE, _TIE, keys])).epsg is None
