import json
import os
import subprocess
import sys

import numpy as np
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
