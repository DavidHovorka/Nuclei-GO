import json
import zipfile

import numpy as np
import pandas as pd
import pytest
import tifffile

from synthgen.dataset import load_dataset
from synthgen.errors import SynthgenError
from synthgen.generation import generate
from synthgen.geotiff import read_raster
from synthgen.scene import parse_scene


def _read_bytes(out):
    return {name: (out / name).read_bytes() for name in ("Hackathon_data.csv", "Complete_dose_map.tif")}


def test_csv_matches_reference_format(toy_model, small_scene, tmp_path):
    summary = generate(small_scene, toy_model, tmp_path)
    assert (summary.nx, summary.ny, summary.n_points) == (21, 13, 273)
    raw = (tmp_path / "Hackathon_data.csv").read_bytes()
    assert b"\r" not in raw and raw.endswith(b"\n")
    lines = raw.decode("ascii").splitlines()
    header = lines[0].split(",")
    assert header[:4] == ["X", "Y", "Z", "H10"] and header[4:] == [f"ch_{k}" for k in range(1024)]
    assert len(lines) == 1 + 273
    first = lines[1].split(",")
    assert first[:3] == ["458128.0275", "5549483.632", "1.05"]
    assert len(first[3].replace("-", "").split("e")[0].replace(".", "")) <= 10  # %.10g
    frame = pd.read_csv(tmp_path / "Hackathon_data.csv")
    spectra = frame.filter(like="ch_").to_numpy()
    assert np.issubdtype(spectra.dtype, np.integer)
    assert (spectra % 6 == 0).all() and (spectra >= 0).all()
    assert (frame["Z"] == 1.05).all()
    # x_major: X is the outer loop, Y the inner one, as in the reference.
    assert frame["X"].iloc[0] == frame["X"].iloc[12] != frame["X"].iloc[13]


def test_empty_channels_stay_empty(toy_model, small_scene, tmp_path):
    generate(small_scene, toy_model, tmp_path)
    spectra = load_dataset(tmp_path).spectra
    high = 3 * np.arange(1024) + 1.5 > 1700
    assert (spectra[:, high] == 0).all()


@pytest.mark.parametrize("row_order", ["x_major", "y_major", "shuffled"])
def test_row_orders_describe_the_same_grid(toy_model, small_scene_raw, tmp_path, row_order):
    small_scene_raw["row_order"] = row_order
    generate(parse_scene(small_scene_raw), toy_model, tmp_path)
    data = load_dataset(tmp_path)
    grid = data.grid()
    assert (grid.nx, grid.ny, grid.step_x, grid.step_y) == (21, 13, 1.0, 1.0)
    assert grid.x0 == pytest.approx(458128.0275) and grid.y0 == pytest.approx(5549483.632)
    if row_order == "y_major":
        assert data.n[0] == data.n[20] != data.n[21]


def test_same_seed_is_reproducible_and_independent_of_chunking(toy_model, small_scene, small_scene_raw, tmp_path):
    a, b, c = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    generate(small_scene, toy_model, a)
    generate(small_scene, toy_model, b, chunk_points=7)
    assert _read_bytes(a) == _read_bytes(b)
    small_scene_raw["seed"] = 12
    generate(parse_scene(small_scene_raw), toy_model, c)
    assert _read_bytes(a)["Hackathon_data.csv"] != _read_bytes(c)["Hackathon_data.csv"]


def test_geotiff_is_south_up_and_matches_csv(toy_model, small_scene, tmp_path):
    generate(small_scene, toy_model, tmp_path)
    with tifffile.TiffFile(tmp_path / "Complete_dose_map.tif") as tif:
        meta = tif.geotiff_metadata
        assert tif.pages[0].dtype == np.float32
    assert meta["ProjectedCSTypeGeoKey"] == 3045
    assert meta["ModelTransformation"][1][1] == 1.0  # Positive y step: row 0 is the southern edge.
    data = load_dataset(tmp_path)
    raster = data.raster_at_points()
    rel = raster / data.h10_sv_h - 1
    assert abs(np.median(rel)) < 0.02
    assert 0.03 < np.std(rel) < 0.09  # Two independent 4 % realisations.
    # The hottest pixel sits on the hotter source (Co-60, x_m=15, y_m=4), so the south rows hold it.
    row, col = np.unravel_index(np.argmax(data.raster.values), data.raster.values.shape)
    assert (col, row) == (15, 4)


def test_truth_files_describe_the_scene(toy_model, small_scene, tmp_path):
    generate(small_scene, toy_model, tmp_path)
    truth = json.loads((tmp_path / "truth" / "truth.json").read_text())
    assert truth["synthetic"] is True and truth["seed"] == 11 and truth["crs"] == "EPSG:3045"
    assert truth["nuclides_present"] == ["Co-60", "Cs-137"] and truth["nuclides_absent"] == []
    assert [s["nuclide"] for s in truth["sources"]] == ["Cs-137", "Co-60"]
    assert truth["sources"][1]["x_m"] == 15 and truth["sources"][1]["strength"] == 2.0
    dose = read_raster(tmp_path / "truth" / "dose_Sv_h.tif").values.astype(float) * 1e6
    e = small_scene.grid.x0 + np.arange(21)
    n = np.full(21, small_scene.grid.y0 + 4)
    _, expected, cps = toy_model.expected(e, n, list(small_scene.sources))
    np.testing.assert_allclose(dose[4], expected, rtol=1e-6)
    co = read_raster(tmp_path / "truth" / "Co-60_cps.tif").values
    np.testing.assert_allclose(co[4], cps["Co-60"], rtol=1e-6)
    assert truth["max_noise_free_dose_uSv_h"] == pytest.approx(dose.max(), rel=1e-5)


def test_absent_nuclides_are_listed(toy_model, small_scene_raw, tmp_path):
    small_scene_raw["sources"] = small_scene_raw["sources"][:1]
    generate(parse_scene(small_scene_raw), toy_model, tmp_path)
    truth = json.loads((tmp_path / "truth" / "truth.json").read_text())
    assert truth["nuclides_present"] == ["Cs-137"] and truth["nuclides_absent"] == ["Co-60"]


def test_zip_contains_dataset_files_and_loads(toy_model, small_scene, tmp_path):
    generate(small_scene, toy_model, tmp_path, make_zip=True)
    with zipfile.ZipFile(tmp_path / "Dataset.zip") as archive:
        assert sorted(archive.namelist()) == ["Complete_dose_map.tif", "Hackathon_data.csv", "readme.txt"]
    assert load_dataset(tmp_path / "Dataset.zip").n_points == 273
    assert "SYNTHETIC" in (tmp_path / "readme.txt").read_text()


def test_zip_does_not_depend_on_when_it_was_made(toy_model, small_scene, tmp_path):
    generate(small_scene, toy_model, tmp_path, make_zip=True)
    with zipfile.ZipFile(tmp_path / "Dataset.zip") as archive:
        infos = archive.infolist()
    # File times and permissions would make the archive differ between otherwise identical runs.
    assert {info.date_time for info in infos} == {(1980, 1, 1, 0, 0, 0)}
    assert {info.external_attr for info in infos} == {0o644 << 16}


def test_overwrite_without_zip_removes_the_stale_archive(toy_model, small_scene, small_scene_raw, tmp_path):
    generate(small_scene, toy_model, tmp_path, make_zip=True)
    small_scene_raw["seed"] = 12
    generate(parse_scene(small_scene_raw), toy_model, tmp_path, overwrite=True)
    # A Dataset.zip left from the previous scene would no longer match the CSV and truth.
    assert not (tmp_path / "Dataset.zip").exists()


def test_refuses_non_empty_directory_without_overwrite(toy_model, small_scene, tmp_path):
    (tmp_path / "notes.txt").write_text("keep me")
    with pytest.raises(ValueError, match="not empty"):
        generate(small_scene, toy_model, tmp_path)
    generate(small_scene, toy_model, tmp_path, overwrite=True)
    assert (tmp_path / "notes.txt").read_text() == "keep me"


def test_unsupported_nuclide_fails_before_writing(toy_model, small_scene_raw, tmp_path):
    small_scene_raw["sources"].append({"nuclide": "Ir-192", "x_m": 1, "y_m": 1})
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="source 3: unsupported nuclide"):
        generate(parse_scene(small_scene_raw), toy_model, out)
    assert not out.exists()


def test_counts_follow_scaled_poisson_statistics(toy_model, tmp_path):
    scene = parse_scene({"seed": 3, "origin": {"e": 0, "n": 0}, "size_m": 60, "step_m": 1})
    generate(scene, toy_model, tmp_path)
    spectra = load_dataset(tmp_path).spectra
    window = (3 * np.arange(1024) + 1.5 > 1400) & (3 * np.arange(1024) + 1.5 < 1520)
    totals = spectra[:, window].sum(axis=1)
    assert totals.var() / totals.mean() == pytest.approx(6, rel=0.1)


def test_fine_step_grid_survives_csv_rounding(toy_model, tmp_path):
    # Regression: a 1/3 m step written with 10 significant digits failed to load as a grid.
    scene = parse_scene(
        {"seed": 1, "origin": {"e": 458128.0275, "n": 5549483.632}, "size_m": 2, "step_m": 0.3333333333333333}
    )
    generate(scene, toy_model, tmp_path)
    grid = load_dataset(tmp_path).grid()
    assert (grid.nx, grid.ny) == (7, 7)
    assert grid.step_y == pytest.approx(1 / 3, abs=1e-4)


def test_every_accepted_grid_survives_the_csv_round_trip(toy_model, tmp_path):
    # Regression: grids accepted by validation could fail to load again after the
    # 10-digit CSV rounding (for example a 0.1 m step at a 0.5 mm origin offset).
    rng = np.random.default_rng(3)
    cases = [((458128.0275, 5549483.6325), [10, 0.2], 0.1), ((10000000004.99, 0.0), [9.95, 9.95], 9.95)]
    for _ in range(10):
        step = float(rng.choice([0.5, 1.0, 9.95]))
        cases.append(((float(rng.uniform(1e9, 1e11)), float(rng.uniform(-1e3, 1e3))), [step, step], step))
    for _ in range(40):
        step = float(rng.choice([0.01, 0.05, 0.1, 0.25, 1 / 3, 0.5, 1.0, 2.0]))
        origin = (float(rng.uniform(4e5, 7e5)), float(rng.uniform(5.4e6, 5.7e6)))
        cases.append((origin, [step * int(rng.integers(1, 4)), step * int(rng.integers(1, 4))], step))
    accepted = 0
    for i, (origin, size, step) in enumerate(cases):
        raw = {"seed": i, "origin": {"e": origin[0], "n": origin[1]}, "size_m": size, "step_m": step}
        try:
            scene = parse_scene(raw)
        except SynthgenError:
            continue
        accepted += 1
        generate(scene, toy_model, tmp_path / str(i))
        data = load_dataset(tmp_path / str(i))
        grid = data.grid()
        assert (grid.nx, grid.ny) == (scene.grid.nx, scene.grid.ny)
        assert data.raster_at_points().shape == (data.n_points,)  # CSV and GeoTIFF stay aligned.
    assert accepted >= 30


def test_oversized_source_strength_fails_cleanly(toy_model, small_scene_raw, tmp_path):
    # Regression: the Poisson sampler raised a bare ValueError (or counts overflowed int64).
    small_scene_raw["sources"][0]["strength"] = 1e20
    with pytest.raises(SynthgenError, match="too large"):
        generate(parse_scene(small_scene_raw), toy_model, tmp_path)


def test_large_dose_noise_never_gives_negative_doses(toy_model, small_scene, tmp_path):
    import dataclasses

    noisy_model = dataclasses.replace(toy_model, dose_noise=0.99)
    generate(small_scene, noisy_model, tmp_path)
    data = load_dataset(tmp_path)
    assert (data.h10_sv_h > 0).all()
    assert (data.raster.values > 0).all()


def test_unprojectable_source_gets_null_coordinates(toy_model, small_scene_raw, tmp_path):
    small_scene_raw["sources"].append({"nuclide": "Cs-137", "e": 1e9, "n": 1e9})
    generate(parse_scene(small_scene_raw), toy_model, tmp_path)
    text = (tmp_path / "truth" / "truth.json").read_text()
    assert "Infinity" not in text and "NaN" not in text
    far = json.loads(text)["sources"][2]
    assert far["lon"] is None and far["lat"] is None
    assert json.loads(text)["sources"][0]["lon"] is not None


def test_large_origin_coordinates_keep_millimetres(toy_model, tmp_path):
    # Regression: 10 significant digits wrote 10000001.333 as 10000001.33, which
    # hotspots.dataset (1 mm grid tolerance) rejected as an uneven grid.
    from hotspots.dataset import grid_from_frame

    scene = parse_scene({"seed": 2, "origin": {"e": 1e7, "n": 1e7}, "size_m": 13.33, "step_m": 1.333})
    generate(scene, toy_model, tmp_path)
    frame = pd.read_csv(tmp_path / "Hackathon_data.csv")
    np.testing.assert_allclose(np.unique(frame["X"]), 1e7 + 1.333 * np.arange(11), rtol=0, atol=1e-6)
    grid = grid_from_frame(frame)
    assert grid.valid.shape == (11, 11) and grid.valid.all()


def test_fine_step_at_large_origin_is_accepted_and_round_trips(toy_model, tmp_path):
    # Regression: scene validation still checked the old 10-digit coordinate format and
    # rejected grids that the 15-digit CSV coordinates represent exactly.
    from hotspots.dataset import grid_from_frame

    scene = parse_scene({"seed": 4, "origin": {"e": 1e7, "n": 10000001.333}, "size_m": 1, "step_m": 0.1})
    generate(scene, toy_model, tmp_path)
    assert load_dataset(tmp_path).grid().ny == 11
    frame = pd.read_csv(tmp_path / "Hackathon_data.csv")
    np.testing.assert_allclose(np.unique(frame["Y"]), 10000001.333 + 0.1 * np.arange(11), rtol=0, atol=1e-6)
    grid = grid_from_frame(frame)
    assert grid.valid.shape == (11, 11) and grid.valid.all()
