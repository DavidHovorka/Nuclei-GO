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
        ({"input": {"csv": "a.csv", "crs": "EPSG:2227"}}, "metres"),
        ({"input": {"csv": "a.csv", "crs": "EPSG:2992"}}, "metres"),
        ({"input": {"csv": "a.csv", "crs": "+proj=utm +zone=33 +units=km"}}, "metres"),
        (
            {
                "input": {
                    "csv": "a.csv",
                    "crs": "+proj=tmerc +lat_0=0 +lon_0=15 +k=1 +x_0=0 +y_0=0 +datum=WGS84 +units=m",
                }
            },
            "EPSG code",
        ),
        # S-JTSK with south/west axes: pyproj keeps that order even with always_xy, so maps would be mirrored.
        ({"input": {"csv": "a.csv", "crs": "EPSG:5513"}}, "east and north"),
        ({"input": {"csv": "a.csv", "crs": "EPSG:2065"}}, "east and north"),
        ({"input": {"csv": ""}}, "input.csv"),
        ({"input": {"csv": "a.csv"}, "output_dir": ""}, r"^'output_dir' must be a non-empty string$"),
        ({"input": {"csv": "a.csv"}, "output_dir": None}, r"^'output_dir' must be a non-empty string$"),
        ({"input": {"csv": "a.csv"}, "output_dir": 123}, r"^'output_dir' must be a non-empty string$"),
        ({"input": {"csv": "a.csv"}, "dose": {"source": "grid"}}, "dose.source"),
        ({"input": {"csv": "a.csv"}, "dose": {"source": "geotiff"}}, "input.geotiff"),
        ({"input": {"csv": "a.csv"}, "dose": {"source": "mean"}}, "input.geotiff"),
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


@pytest.mark.parametrize("crs", ["EPSG:3045", "EPSG:5514", "EPSG:32633", "EPSG:2193"])
def test_east_north_systems_in_either_axis_order_are_accepted(tmp_path, crs):
    assert parse_config({"input": {"csv": "a.csv", "crs": crs}}, tmp_path).input.crs == crs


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


BASE = {"input": {"csv": "a.csv"}}
CS = {"lines_keV": [661.7], "windows": [{"peak": [615, 711], "left": [510, 546], "right": [729, 765]}]}


def _with(**sections):
    return {**BASE, **sections}


def test_defaults_of_the_newer_sections(tmp_path):
    cfg = parse_config(BASE, tmp_path)
    assert cfg.spectrum.offset_kev == 0 and cfg.spectrum.fwhm_662_rel == 0.07
    assert cfg.overview.basemap == "Esri.WorldImagery"
    assert cfg.spectra.hot_quantile == 0.95 and cfg.spectra.detection_z == 5
    assert cfg.nuclides == ()
    assert cfg.maps.levels_cps == "auto" and cfg.maps.smoothing_sigma_m == 1 and cfg.maps.confirm_islands
    assert cfg.stripping.enabled and cfg.stripping.min_source_z == 10
    assert cfg.relocation is None
    assert cfg.outputs.kmz and cfg.outputs.png_overlays


def test_nuclides_keep_order_and_parse_present(tmp_path):
    raw = _with(
        nuclides={
            "Cs-137": CS,
            "Co-60": {**CS, "present": True, "smoothing_sigma_m": 2, "note": " text \n"},
            "Tc-99m": {**CS, "present": False},
        }
    )
    cfg = parse_config(raw, tmp_path)
    assert [n.name for n in cfg.nuclides] == ["Cs-137", "Co-60", "Tc-99m"]
    cs, co, tc = cfg.nuclides
    assert cs.present is None and co.present is True and tc.present is False
    assert cs.windows[0].peak == (615.0, 711.0) and cs.windows[0].left == (510.0, 546.0)
    assert co.note == "text"
    assert cfg.map_smoothing_sigma_m(co) == 2 and cfg.map_smoothing_sigma_m(cs) == 1
    assert cfg.nuclide("Co-60") is co


def test_shared_side_band_between_two_windows_is_allowed(tmp_path):
    windows = [
        {"peak": [1110, 1236], "left": [1059, 1110], "right": [1239, 1269]},
        {"peak": [1269, 1395], "left": [1239, 1269], "right": [1527, 1587]},
    ]
    cfg = parse_config(_with(nuclides={"Co-60": {"lines_keV": [1173.2, 1332.5], "windows": windows}}), tmp_path)
    assert len(cfg.nuclides[0].windows) == 2


def test_levels_cps_list_and_relocation(tmp_path):
    raw = _with(
        maps={"levels_cps": [5, 1, 5]},
        relocation={
            "anchor_source": {"easting": 458178.03, "northing": 5549533.63},
            "anchor_target": {"lat": 50.0, "lon": 14.0},
            "rotation_deg": 30,
        },
        overview={"basemap": None},
        outputs={"kmz": False},
    )
    cfg = parse_config(raw, tmp_path)
    assert cfg.maps.levels_cps == (1.0, 5.0)
    assert cfg.relocation.anchor_source.northing == 5549533.63
    assert cfg.relocation.anchor_target.lon == 14.0 and cfg.relocation.rotation_deg == 30
    assert cfg.overview.basemap is None and not cfg.outputs.kmz and cfg.outputs.png_overlays


def _window(**parts):
    return {"lines_keV": [661.7], "windows": [{"peak": [615, 711], "left": [510, 546], "right": [729, 765], **parts}]}


@pytest.mark.parametrize(
    "raw, message",
    [
        (_with(spectrum={"offset_kev": "x"}), "spectrum.offset_kev"),
        (_with(spectrum={"fwhm_662_rel": 1.5}), "spectrum.fwhm_662_rel"),
        (_with(spectrum={"gain": 3}), "unknown key in 'spectrum'"),
        (_with(overview={"basemap": "http://tiles/{z}"}), "overview.basemap"),
        (_with(spectra={"hot_quantile": 0.2, "cold_quantile": 0.3}), "cold_quantile"),
        (_with(spectra={"hot_quantile": 1}), "spectra.hot_quantile"),
        (_with(spectra={"detection_z": 0}), "spectra.detection_z"),
        (_with(nuclides=[CS]), "nuclides"),
        (_with(nuclides={"cesium": CS}), "symbol-mass number"),
        (_with(nuclides={"Cs-137": {**CS, "present": "maybe"}}), r"nuclides.Cs-137.present"),
        (_with(nuclides={"Cs-137": {**CS, "typo": 1}}), r"unknown key in 'nuclides.Cs-137'"),
        (_with(nuclides={"Cs-137": {"lines_keV": [661.7]}}), "needs keys"),
        (_with(nuclides={"Cs-137": {**CS, "lines_keV": []}}), "lines_keV"),
        (_with(nuclides={"Cs-137": {**CS, "windows": []}}), "windows"),
        (_with(nuclides={"Cs-137": _window(peak=[711, 615])}), r"windows\[0\].peak"),
        (_with(nuclides={"Cs-137": _window(left=[600, 650])}), r"windows\[0\].left"),
        (_with(nuclides={"Cs-137": _window(right=[700, 760])}), r"windows\[0\].right"),
        (_with(nuclides={"Cs-137": _window(peak=[615])}), r"\[low, high\]"),
        (_with(nuclides={"Cs-137": {**CS, "windows": [{"peak": [1, 2]}]}}), "needs keys"),
        (
            _with(nuclides={"Cs-137": {**CS, "windows": CS["windows"] * 2}}),
            "peak ranges must not overlap",
        ),
        (
            _with(
                nuclides={
                    "Cs-137": {
                        **CS,
                        "windows": CS["windows"] + [{"peak": [520, 540], "left": [500, 510], "right": [550, 560]}],
                    }
                }
            ),
            "side bands",
        ),
        (_with(nuclides={"Cs-137": {**CS, "smoothing_sigma_m": -1}}), "smoothing_sigma_m"),
        (_with(maps={"levels_cps": "some"}), "maps.levels_cps"),
        (_with(maps={"levels_cps": [0]}), "maps.levels_cps"),
        (_with(maps={"confirm_islands": 1}), "maps.confirm_islands"),
        (_with(maps={"min_polygon_area_m2": -1}), "maps.min_polygon_area_m2"),
        (_with(relocation={"anchor_source": {"easting": 1, "northing": 2}}), "anchor_target"),
        (
            _with(relocation={"anchor_source": {"easting": 1, "northing": 2}, "anchor_target": {"lat": 91, "lon": 0}}),
            "lat",
        ),
        (
            _with(relocation={"anchor_source": {"easting": 1}, "anchor_target": {"lat": 50, "lon": 14}}),
            "anchor_source",
        ),
        (_with(outputs={"kmz": "yes please"}), "outputs.kmz"),
        (_with(outputs={"geojson": True}), "unknown key in 'outputs'"),
    ],
)
def test_invalid_sections_are_rejected(tmp_path, raw, message):
    with pytest.raises(ConfigError, match=message):
        parse_config(raw, tmp_path)


def test_invalid_nuclide_names_are_not_echoed(tmp_path):
    with pytest.raises(ConfigError) as info:
        parse_config(_with(nuclides={"private-name": CS}), tmp_path)
    assert "private" not in str(info.value)


def test_repository_config_lists_all_candidates_with_auto_verdicts():
    from pathlib import Path

    cfg = load_config(Path(__file__).resolve().parents[1] / "config.yaml")
    assert [n.name for n in cfg.nuclides] == ["Cs-137", "Co-60", "Co-57", "Ir-192"]
    assert all(n.present is None for n in cfg.nuclides)
    assert cfg.relocation is None


@pytest.mark.parametrize("name", ["Cs-137\n", "Cs-١٣٧", "Cs-137 "])
def test_nuclide_names_with_trailing_newline_or_unicode_digits_are_rejected(tmp_path, name):
    with pytest.raises(ConfigError, match="look like"):
        parse_config(_with(nuclides={name: CS}), tmp_path)


def test_basemap_with_trailing_newline_is_rejected(tmp_path):
    with pytest.raises(ConfigError, match="overview.basemap"):
        parse_config(_with(overview={"basemap": "Esri.WorldImagery\n"}), tmp_path)


def test_huge_integer_is_a_config_error(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("input: {csv: a.csv}\nspectrum: {live_time_s: 1" + "0" * 400 + "}\n")
    with pytest.raises(ConfigError, match="spectrum.live_time_s"):
        load_config(path)


def test_non_utf8_file_is_a_config_error(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_bytes(b"input: {csv: \xff\xfe.csv}\n")
    with pytest.raises(ConfigError, match="not valid YAML"):
        load_config(path)


def test_anchor_source_outside_the_projection_domain_is_rejected(tmp_path):
    raw = _with(
        relocation={"anchor_source": {"easting": 1e10, "northing": 5e6}, "anchor_target": {"lat": 50, "lon": 14}}
    )
    with pytest.raises(ConfigError, match="outside the valid domain"):
        parse_config(raw, tmp_path)


def test_line_on_the_boundary_of_two_touching_peak_ranges_is_rejected(tmp_path):
    # 308.5 keV would belong to both line groups and its fitted area would be counted twice.
    windows = [
        {"peak": [285, 308.5], "left": [255, 282], "right": [336, 363]},
        {"peak": [308.5, 333], "left": [255, 282], "right": [336, 363]},
    ]
    raw = _with(nuclides={"Ir-192": {"lines_keV": [296.0, 308.5, 316.5], "windows": windows}})
    with pytest.raises(ConfigError, match="boundary shared by two peak ranges") as info:
        parse_config(raw, tmp_path)
    assert "308" not in str(info.value)
    windows[1]["peak"] = [310, 333]
    windows[0]["right"] = windows[1]["right"]
    cfg = parse_config(_with(nuclides={"Ir-192": {"lines_keV": [296.0, 308.5, 316.5], "windows": windows}}), tmp_path)
    assert len(cfg.nuclides[0].windows) == 2
