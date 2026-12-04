import pytest

from hotspots.config import ConfigError, load_config, parse_config


def test_defaults_and_relative_paths(tmp_path):
    cfg = parse_config({"input": {"csv": "a.csv"}}, tmp_path)
    assert cfg.input.resolve("a.csv") == tmp_path / "a.csv"
    assert cfg.output_dir == tmp_path / "results"
    assert cfg.input.crs == "EPSG:3045"
    assert cfg.isolines.levels_usv_h == (1.0, 10.0, 100.0)
    assert cfg.dose.source == "csv" and cfg.dose.smoothing_sigma_m == 0


def test_levels_are_sorted_and_deduplicated(tmp_path):
    cfg = parse_config({"input": {"csv": "a.csv"}, "isolines": {"levels_uSv_h": [10, 1, 10, 2.5]}}, tmp_path)
    assert cfg.isolines.levels_usv_h == (1.0, 2.5, 10.0)


@pytest.mark.parametrize(
    "raw, message",
    [
        ({}, "missing section 'input'"),
        ({"input": {"csv": "a.csv"}, "extra": 1}, "unknown top-level"),
        ({"input": {"csv": "a.csv", "typo": 1}}, "unknown key in 'input'"),
        ({"input": {"csv": "a.csv", "crs": "EPSG:999999"}}, "not a valid"),
        ({"input": {"csv": "a.csv", "crs": "EPSG:4326"}}, "projected"),
        ({"input": {"csv": ""}}, "input.csv"),
        ({"input": {"csv": "a.csv"}, "dose": {"source": "grid"}}, "dose.source"),
        ({"input": {"csv": "a.csv"}, "dose": {"source": "geotiff"}}, "input.geotiff"),
        ({"input": {"csv": "a.csv"}, "dose": {"smoothing_sigma_m": -1}}, "non-negative"),
        ({"input": {"csv": "a.csv"}, "isolines": {"levels_uSv_h": []}}, "non-empty list"),
        ({"input": {"csv": "a.csv"}, "isolines": {"levels_uSv_h": [0]}}, "positive"),
        ({"input": {"csv": "a.csv"}, "spectrum": {"live_time_s": True}}, "number"),
        ({"input": {"csv": "a.csv"}, "isolines": {"levels_uSv_h": [1, float("nan")]}}, "finite"),
        ({"input": {"csv": "a.csv"}, "isolines": {"levels_uSv_h": [float("inf")]}}, "finite"),
        ({"input": {"csv": "a.csv"}, "dose": {"smoothing_sigma_m": float("inf")}}, "finite"),
        ({"input": {"csv": "a.csv"}, "spectrum": {"channel_width_kev": float("nan")}}, "finite"),
    ],
)
def test_invalid_configs_are_rejected(tmp_path, raw, message):
    with pytest.raises(ConfigError, match=message):
        parse_config(raw, tmp_path)


def test_missing_file_message_has_no_path(tmp_path):
    with pytest.raises(ConfigError) as info:
        load_config(tmp_path / "private-name.yaml")
    assert "private-name" not in str(info.value)


def test_repository_config_is_valid():
    from pathlib import Path

    cfg = load_config(Path(__file__).resolve().parents[1] / "config.yaml")
    assert cfg.input.archive is not None and cfg.input.archive.is_file()
    assert {1.0, 10.0, 100.0} <= set(cfg.isolines.levels_usv_h)


def test_yaml_nan_and_inf_are_rejected(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("input: {csv: a.csv}\nisolines: {levels_uSv_h: [1, .nan]}\ndose: {smoothing_sigma_m: .inf}\n")
    with pytest.raises(ConfigError, match="finite"):
        load_config(path)


def test_unknown_keys_and_crs_values_are_not_echoed(tmp_path):
    for raw in ({"input": {"csv": "a.csv", "private-key-name": 1}}, {"input": {"csv": "a.csv", "crs": "secret-crs"}}):
        with pytest.raises(ConfigError) as info:
            parse_config(raw, tmp_path)
        assert "private" not in str(info.value) and "secret" not in str(info.value)
