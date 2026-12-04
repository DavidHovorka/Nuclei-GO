import zipfile

import pytest

from synthgen.dataset import load_dataset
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
