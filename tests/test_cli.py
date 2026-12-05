import json
import os
import subprocess
import sys

import numpy as np
import pytest
from conftest import REPO_ROOT

from synthgen.cli import main


def _scene(tmp_path, name="tiny", **overrides):
    raw = {
        "seed": 1,
        "origin": {"e": 458128.0275, "n": 5549483.632},
        "size_m": 10,
        "sources": [{"nuclide": "Cs-137", "x_m": 5, "y_m": 5}],
    }
    raw.update(overrides)
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(raw))
    return path


def test_make_single_and_multiple_scenes(toy_model, tmp_path, capsys):
    model = tmp_path / "model.npz"
    toy_model.save(model)
    one, two = _scene(tmp_path, "one"), _scene(tmp_path, "two", seed=2)
    assert main(["make", str(one), "--model", str(model), "--out", str(tmp_path / "single")]) == 0
    assert (tmp_path / "single" / "Hackathon_data.csv").exists()
    assert main(["make", str(one), str(two), "--model", str(model), "--out", str(tmp_path / "many"), "--zip"]) == 0
    assert (tmp_path / "many" / "one" / "Dataset.zip").exists()
    assert (tmp_path / "many" / "two" / "truth" / "truth.json").exists()
    assert "one: 11 x 11 points" in capsys.readouterr().out


def test_errors_are_reported_without_traceback_or_input_values(toy_model, tmp_path, capsys):
    model = tmp_path / "model.npz"
    toy_model.save(model)
    bad = _scene(tmp_path, sources=[{"nuclide": "Ir-192", "x_m": 1, "y_m": 1}])
    assert main(["make", str(bad), "--model", str(model), "--out", str(tmp_path / "out")]) == 2
    err = capsys.readouterr().err
    assert "error: scene file 1 of 1: source 1: unsupported nuclide" in err and "Ir-192" not in err
    assert main(["validate", str(tmp_path / "private_name.json")]) == 2
    err = capsys.readouterr().err
    assert "error: scene file 1 of 1: cannot be read (No such file or directory)." in err
    assert "private_name" not in err
    secret = _scene(tmp_path, "secret", secret_key_name=1, origin=None)
    assert main(["validate", str(secret)]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: scene file 1 of 1:") and "secret" not in err.split("of 1:")[1]
    assert "Traceback" not in err


def test_unsafe_nuclide_in_model_file_is_rejected(toy_model, tmp_path, capsys):
    model = tmp_path / "model.npz"
    toy_model.save(model)
    with np.load(model) as data:
        arrays = {k: data[k] for k in data.files}
    meta = json.loads(str(arrays.pop("meta")))
    meta["nuclides"] = ["../../unrelated", "Cs-137"]
    np.savez(model, meta=np.array(json.dumps(meta)), **arrays)
    (tmp_path / "unrelated_cps.tif").write_text("keep me")
    scene = _scene(tmp_path, sources=[])
    assert main(["make", str(scene), "--model", str(model), "--out", str(tmp_path / "out" / "a" / "b")]) == 2
    assert "invalid nuclide name" in capsys.readouterr().err
    assert (tmp_path / "unrelated_cps.tif").read_text() == "keep me"


def test_colliding_scene_names_are_rejected_before_writing(toy_model, tmp_path, capsys):
    model = tmp_path / "model.npz"
    toy_model.save(model)
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    first, second = _scene(tmp_path / "a", "scene"), _scene(tmp_path / "b", "scene", seed=2)
    out = tmp_path / "out"
    assert main(["make", str(first), str(second), "--model", str(model), "--out", str(out), "--overwrite"]) == 2
    assert "would collide" in capsys.readouterr().err
    assert not out.exists()


def test_non_empty_output_is_detected_before_any_scene_is_written(toy_model, tmp_path, capsys):
    model = tmp_path / "model.npz"
    toy_model.save(model)
    one, two = _scene(tmp_path, "one"), _scene(tmp_path, "two")
    (tmp_path / "out" / "two").mkdir(parents=True)
    (tmp_path / "out" / "two" / "notes.txt").write_text("keep me")
    assert main(["make", str(one), str(two), "--model", str(model), "--out", str(tmp_path / "out")]) == 2
    assert "scene file 2 of 2 is not an empty directory" in capsys.readouterr().err
    assert not (tmp_path / "out" / "one").exists()


def test_invalid_scene_stops_before_any_output(toy_model, tmp_path):
    model = tmp_path / "model.npz"
    toy_model.save(model)
    good, bad = _scene(tmp_path, "good"), _scene(tmp_path, "bad", size_m=-1)
    assert main(["make", str(good), str(bad), "--model", str(model), "--out", str(tmp_path / "out")]) == 2
    assert not (tmp_path / "out").exists()


def test_location_warning_is_printed(tmp_path, capsys):
    path = _scene(tmp_path, location={"lat": 49.8, "lon": 18.5})
    raw = json.loads(path.read_text())
    del raw["origin"]
    path.write_text(json.dumps(raw))
    assert main(["validate", str(path)]) == 0
    assert "warning: Location lies outside the area of use of EPSG:3045" in capsys.readouterr().err


def test_learn_then_make_as_module(tmp_path):
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    model = tmp_path / "model.npz"
    learned = subprocess.run(
        [sys.executable, "-m", "synthgen", "learn", "--out", str(model)],
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path,
        check=True,
    )
    assert "count scale 6" in learned.stdout
    made = subprocess.run(
        [
            sys.executable,
            "-m",
            "synthgen",
            "make",
            str(_scene(tmp_path)),
            "--model",
            str(model),
            "--out",
            str(tmp_path / "out"),
        ],
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path,
        check=True,
    )
    assert "tiny: 11 x 11 points" in made.stdout


def test_library_diagnostics_do_not_leak_names_or_contents(tmp_path):
    # Regression: an unclosed-file ResourceWarning printed the model path.
    model = tmp_path / "private_model_name.npz"
    model.write_bytes(b"PK\x03\x04")
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    result = subprocess.run(
        [sys.executable, "-m", "synthgen", "make", str(_scene(tmp_path)), "--model", str(model), "--out",
         str(tmp_path / "out")],
        capture_output=True, text=True, env=env, cwd=tmp_path,
    )  # fmt: skip
    assert result.returncode == 2
    assert "private_model_name" not in result.stderr and "Traceback" not in result.stderr
    assert "not a valid synthgen model" in result.stderr


def _reference_with_private_tiff_tag(toy_model, small_scene, tmp_path):
    import tifffile

    from synthgen.generation import generate

    data = tmp_path / "data"
    generate(small_scene, toy_model, data)
    tif = data / "Complete_dose_map.tif"
    with tifffile.TiffFile(tif) as src:
        values = src.pages[0].asarray()
        tags = [(t.code, t.dtype, t.count, t.value, True) for t in src.pages[0].tags.values() if t.code > 32767]
    tifffile.imwrite(tif, values, extratags=tags + [(42113, "s", 0, "PRIVATE_METADATA_CONTENT", True)])
    config = tmp_path / "reference.json"
    sources = [{"nuclide": s.nuclide, "e": s.e, "n": s.n} for s in small_scene.sources]
    config.write_text(json.dumps({"dataset": "data", "sources": sources}))
    return config


def test_library_log_records_are_reported_without_content(toy_model, small_scene, tmp_path, capsys):
    # Regression: tifffile logged a conversion error containing raw tag content.
    config = _reference_with_private_tiff_tag(toy_model, small_scene, tmp_path)
    main(["learn", "--reference", str(config), "--out", str(tmp_path / "model.npz")])
    err = capsys.readouterr().err
    assert "warning: tifffile reported a problem while reading input." in err
    assert "PRIVATE" not in err and "Traceback" not in err


@pytest.mark.parametrize("own_handler", [True, False])
def test_library_loggers_with_own_routes_are_sanitized(toy_model, small_scene, tmp_path, capsys, own_handler):
    # Regression: a library logger with its own handler, or without propagation
    # (falling back to logging.lastResort), printed raw messages.
    import logging

    config = _reference_with_private_tiff_tag(toy_model, small_scene, tmp_path)
    lib = logging.getLogger("tifffile")
    saved = (lib.handlers[:], lib.propagate)
    own = [logging.StreamHandler(sys.stderr)] if own_handler else []
    lib.handlers, lib.propagate = own, False
    try:
        main(["learn", "--reference", str(config), "--out", str(tmp_path / "model.npz")])
        err = capsys.readouterr().err
        assert "PRIVATE" not in err
        assert lib.handlers == own and lib.propagate is False  # Configuration restored.
    finally:
        lib.handlers, lib.propagate = saved


def test_logging_levels_are_restored_without_stale_caches(toy_model, small_scene, tmp_path):
    # Regression: restoring the root level by assignment left cached level checks enabled.
    import logging

    config = _reference_with_private_tiff_tag(toy_model, small_scene, tmp_path)
    root = logging.getLogger()
    saved = root.level
    root.setLevel(logging.ERROR)
    try:
        main(["learn", "--reference", str(config), "--out", str(tmp_path / "model.npz")])
        assert root.level == logging.ERROR
        assert not logging.getLogger("tifffile").isEnabledFor(logging.WARNING)
    finally:
        root.setLevel(saved)


def test_learn_refuses_to_save_a_model_with_invalid_noise(toy_model, small_scene, tmp_path, capsys):
    # Regression: learn saved a model whose dose noise the loader rejects.
    import tifffile

    from synthgen.generation import generate

    data = tmp_path / "data"
    generate(small_scene, toy_model, data)
    tif = data / "Complete_dose_map.tif"
    with tifffile.TiffFile(tif) as src:
        values = src.pages[0].asarray()
        tags = [(t.code, t.dtype, t.count, t.value, True) for t in src.pages[0].tags.values() if t.code > 32767]
    factors = np.random.default_rng(0).uniform(0.01, 100, size=values.shape).astype(np.float32)
    tifffile.imwrite(tif, values * factors, extratags=tags)
    config = tmp_path / "reference.json"
    sources = [{"nuclide": s.nuclide, "e": s.e, "n": s.n} for s in small_scene.sources]
    config.write_text(json.dumps({"dataset": "data", "sources": sources}))
    model = tmp_path / "model.npz"
    assert main(["learn", "--reference", str(config), "--out", str(model)]) == 2
    assert "dose noise" in capsys.readouterr().err
    assert not model.exists()


def test_blocked_truth_path_is_detected_before_writing(toy_model, tmp_path, capsys):
    model = tmp_path / "model.npz"
    toy_model.save(model)
    one, two = _scene(tmp_path, "one"), _scene(tmp_path, "two")
    out = tmp_path / "out"
    (out / "two").mkdir(parents=True)
    (out / "two" / "truth").write_text("a file where the truth directory belongs")
    assert main(["make", str(one), str(two), "--model", str(model), "--out", str(out), "--overwrite"]) == 2
    assert "truth entry that is not a plain directory" in capsys.readouterr().err
    assert not (out / "one").exists()


def test_output_targets_are_checked_even_with_overwrite(toy_model, tmp_path, capsys):
    model = tmp_path / "model.npz"
    toy_model.save(model)
    one, two = _scene(tmp_path, "one"), _scene(tmp_path, "two")
    out = tmp_path / "out"
    out.mkdir()
    (out / "two").write_text("a file, not a directory")
    assert main(["make", str(one), str(two), "--model", str(model), "--out", str(out), "--overwrite"]) == 2
    assert "scene file 2 of 2 exists and is not a directory" in capsys.readouterr().err
    assert not (out / "one").exists()
    (out / "two").unlink()
    (out / "two").symlink_to(tmp_path / "missing-target")
    assert main(["make", str(one), str(two), "--model", str(model), "--out", str(out)]) == 2
    assert "broken symbolic link" in capsys.readouterr().err
    assert not (out / "one").exists()


def test_handlers_installed_during_a_command_are_sanitized(toy_model, small_scene, tmp_path, capsys, monkeypatch):
    # Regression: a library handler attached while the command ran printed raw messages.
    import logging

    import synthgen.cli as cli

    config = _reference_with_private_tiff_tag(toy_model, small_scene, tmp_path)
    lib = logging.getLogger("tifffile")
    original_learn = cli._learn
    late = logging.StreamHandler(sys.stderr)

    def learn_with_late_handler(reference):
        lib.addHandler(late)
        return original_learn(reference)

    monkeypatch.setattr(cli, "_learn", learn_with_late_handler)
    try:
        main(["learn", "--reference", str(config), "--out", str(tmp_path / "model.npz")])
    finally:
        lib.removeHandler(late)
    err = capsys.readouterr().err
    assert "PRIVATE" not in err
    assert "warning: tifffile reported a problem while reading input." in err


def test_zip_destination_is_checked_only_with_zip(toy_model, tmp_path, capsys):
    # Regression: a directory named Dataset.zip blocked generation even without --zip.
    model = tmp_path / "model.npz"
    toy_model.save(model)
    out = tmp_path / "out"
    (out / "Dataset.zip").mkdir(parents=True)
    scene = _scene(tmp_path)
    assert main(["make", str(scene), "--model", str(model), "--out", str(out), "--overwrite"]) == 0
    capsys.readouterr()
    assert main(["make", str(scene), "--model", str(model), "--out", str(out), "--overwrite", "--zip"]) == 2
    assert "where an output file belongs" in capsys.readouterr().err


@pytest.mark.parametrize("blocker", ["truth_json_dir", "truth_symlink", "csv_dangling_symlink"])
def test_unsafe_paths_inside_outputs_are_rejected_before_writing(toy_model, tmp_path, capsys, blocker):
    model = tmp_path / "model.npz"
    toy_model.save(model)
    one, two = _scene(tmp_path, "one"), _scene(tmp_path, "two")
    out = tmp_path / "out"
    target = out / "two"
    (target / "truth").mkdir(parents=True)
    if blocker == "truth_json_dir":
        (target / "truth" / "truth.json").mkdir()
    elif blocker == "truth_symlink":
        (target / "truth").rmdir()
        (tmp_path / "elsewhere").mkdir()
        (target / "truth").symlink_to(tmp_path / "elsewhere")
    else:
        (target / "Hackathon_data.csv").symlink_to(tmp_path / "missing.csv")
    assert main(["make", str(one), str(two), "--model", str(model), "--out", str(out), "--overwrite"]) == 2
    assert "scene file 2 of 2" in capsys.readouterr().err
    assert not (out / "one").exists()


@pytest.mark.parametrize("module", ["synthgen", "synthgen.figures"])
def test_argument_errors_do_not_echo_arguments(module):
    # Regression: argparse repeated the offending argument, which may be a private path.
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    result = subprocess.run(
        [sys.executable, "-m", module, "--bogus", "/home/private_user_name/secret.json"],
        capture_output=True, text=True, env=env,
    )  # fmt: skip
    assert result.returncode == 2
    assert "invalid command-line arguments" in result.stderr
    assert "private_user_name" not in result.stderr


def test_interrupt_is_reported_without_traceback(capsys):
    from synthgen.cli import run_safely

    def interrupted() -> int:
        raise KeyboardInterrupt

    assert run_safely(interrupted) == 130
    err = capsys.readouterr().err
    assert err == "error: interrupted.\n"


_INTERRUPT_DURING_STARTUP = """
import argparse, builtins, runpy, sys
mode, module = sys.argv[1], sys.argv[2]
if mode == "import":
    real_import = builtins.__import__

    def interrupting_import(name, *args, **kwargs):
        if name == "numpy":
            raise KeyboardInterrupt
        return real_import(name, *args, **kwargs)

    builtins.__import__ = interrupting_import
else:
    def interrupting_parse(self, *args, **kwargs):
        raise KeyboardInterrupt

    argparse.ArgumentParser.parse_args = interrupting_parse
sys.argv = [module]
runpy.run_module(module, run_name="__main__", alter_sys=True)
"""


@pytest.mark.parametrize("mode", ["import", "parse"])
@pytest.mark.parametrize("module", ["synthgen", "synthgen.figures"])
def test_interrupt_during_startup_has_no_traceback(module, mode):
    # Regression: an interrupt while imports or argument parsing ran printed a
    # traceback with absolute source paths.
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    result = subprocess.run(
        [sys.executable, "-c", _INTERRUPT_DURING_STARTUP, mode, module], capture_output=True, text=True, env=env
    )
    assert result.returncode == 130
    assert result.stderr == "error: interrupted.\n"


def test_non_positive_chunk_points_is_rejected_before_learning(tmp_path, capsys, monkeypatch):
    import synthgen.cli as cli

    def _never(_reference):
        raise AssertionError("must not learn a model")

    monkeypatch.setattr(cli, "_learn", _never)
    scene = _scene(tmp_path)
    out = tmp_path / "out"
    assert main(["make", str(scene), "--chunk-points", "0", "--out", str(out)]) == 2
    assert "--chunk-points must be positive" in capsys.readouterr().err
    assert not out.exists()


def test_unsupported_nuclide_in_later_scene_stops_before_any_output(toy_model, tmp_path, capsys):
    model = tmp_path / "model.npz"
    toy_model.save(model)
    good = _scene(tmp_path, "good")
    bad = _scene(tmp_path, "bad", sources=[{"nuclide": "Ir-192", "x_m": 1, "y_m": 1}])
    out = tmp_path / "out"
    assert main(["make", str(good), str(bad), "--model", str(model), "--out", str(out)]) == 2
    assert "scene file 2 of 2: source 1: unsupported nuclide" in capsys.readouterr().err
    assert not (out / "good").exists()


def _reference_config(tmp_path, small_scene, toy_model, **source_overrides):
    from synthgen.generation import generate

    data = tmp_path / "data"
    if not data.exists():
        generate(small_scene, toy_model, data)
    sources = [{"nuclide": s.nuclide, "e": s.e, "n": s.n} | source_overrides for s in small_scene.sources]
    config = tmp_path / "reference.json"
    config.write_text(json.dumps({"dataset": "data", "sources": sources}))
    return config


def test_learn_creates_missing_output_directory(toy_model, small_scene, tmp_path):
    config = _reference_config(tmp_path, small_scene, toy_model)
    out = tmp_path / "fresh" / "nested" / "model.npz"
    assert main(["learn", "--reference", str(config), "--out", str(out)]) == 0
    assert out.is_file()


@pytest.mark.parametrize("kind", ["dir", "symlink"])
def test_learn_rejects_directory_or_symlink_output(toy_model, small_scene, tmp_path, capsys, kind):
    config = _reference_config(tmp_path, small_scene, toy_model)
    out = tmp_path / "model.npz"
    target = tmp_path / "elsewhere.npz"
    if kind == "dir":
        out.mkdir()
    else:
        target.write_text("keep me")
        out.symlink_to(target)
    assert main(["learn", "--reference", str(config), "--out", str(out)]) == 2
    assert "must not be a directory or symbolic link" in capsys.readouterr().err
    if kind == "symlink":
        assert target.read_text() == "keep me"


@pytest.mark.parametrize("value", [True, "NaN", float("inf"), "12"])
def test_reference_config_rejects_non_finite_or_non_numeric_positions(toy_model, small_scene, tmp_path, capsys, value):
    config = _reference_config(tmp_path, small_scene, toy_model)
    raw = config.read_text().replace('"e": ', '"e": "__X__", "_old_e": ', 1)
    if value == "NaN":
        raw = raw.replace('"__X__"', "NaN")
    elif isinstance(value, float):
        raw = raw.replace('"__X__"', "Infinity")
    else:
        raw = raw.replace('"__X__"', json.dumps(value))
    config.write_text(raw)
    assert main(["learn", "--reference", str(config), "--out", str(tmp_path / "m.npz")]) == 2
    assert "finite numeric e and n" in capsys.readouterr().err


def test_broken_symlink_output_is_rejected(toy_model, tmp_path, capsys):
    model = tmp_path / "model.npz"
    toy_model.save(model)
    out = tmp_path / "out"
    out.symlink_to(tmp_path / "missing-target")
    assert main(["make", str(_scene(tmp_path)), "--model", str(model), "--out", str(out)]) == 2
    assert "broken symbolic link" in capsys.readouterr().err
    assert not (tmp_path / "missing-target").exists()


def test_describe_nuclides_accepts_single_pass_iterators():
    from synthgen.errors import describe_nuclides

    assert describe_nuclides(iter(["Cs-137", "Xx-1"])) == "Cs-137, 1 other nuclide(s)"
    assert describe_nuclides(n for n in ["Cs-137"]) == "Cs-137"


def test_finite_number_check_is_shared_by_scene_model_and_reference():
    from synthgen.errors import is_finite_number

    assert all(is_finite_number(v) for v in (0, 2.5, np.int64(3), np.float32(1.5), 10**300))
    assert not any(
        is_finite_number(v) for v in (True, np.bool_(True), 1j, "1", None, float("nan"), float("inf"), 10**400)
    )
