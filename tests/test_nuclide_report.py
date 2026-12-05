"""Tests for level 2 outputs: summary spectra, figures, anomaly check, JSON and Markdown reports."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import numpy as np
import pytest

from hotspots.config import EnergyWindow, NuclideConfig, parse_config
from hotspots.dataset import SurveyGrid
from hotspots.nuclide_report import (
    IdentifiedPeak,
    dose_anomaly,
    fit_plots,
    identify_peaks,
    nuclides_document,
    nuclides_markdown,
    render_fits,
    render_hot_cold,
    render_summary,
    summary_spectra,
)
from hotspots.peakfit import gaussian_counts
from hotspots.pipeline import run
from hotspots.spectra import NetRate, channel_edges_kev, fwhm_kev, nuclide_net_rate
from hotspots.verdicts import compute_verdicts, spectral_reference

BASE_CFG = parse_config({"input": {"csv": "a.csv"}}, Path("."))
SPECTRUM = BASE_CFG.spectrum
EDGES = channel_edges_kev(600, SPECTRUM)
CENTRES = 0.5 * (EDGES[:-1] + EDGES[1:])

CS = NuclideConfig(
    name="Cs-137",
    present=None,
    lines_kev=(661.7,),
    windows=(EnergyWindow(peak=(615, 711), left=(510, 546), right=(729, 765)),),
    note="Dominant photopeak",
)
CO60 = NuclideConfig(
    name="Co-60",
    present=False,
    lines_kev=(1173.2, 1332.5),
    windows=(
        EnergyWindow(peak=(1110, 1236), left=(1059, 1110), right=(1239, 1269)),
        EnergyWindow(peak=(1269, 1395), left=(1239, 1269), right=(1527, 1587)),
    ),
)


def _toy_grid(anomalous_dose: bool = False) -> SurveyGrid:
    rng = np.random.default_rng(42)
    shape = (20, 20)
    rows, cols = np.indices(shape)
    bg = 30.0 * np.exp(-CENTRES / 450.0) + 10.0
    # Add natural K-40 line everywhere so background peak identification has something to find.
    bg += 250.0 * gaussian_counts(EDGES, 1460.8, fwhm_kev(1460.8, SPECTRUM.fwhm_662_rel))
    cs_line = gaussian_counts(EDGES, 661.7, fwhm_kev(661.7, SPECTRUM.fwhm_662_rel))
    falloff = 1.0 / (1.0 + ((rows - 10) ** 2 + (cols - 10) ** 2) / 5.0)
    expected = bg[None, None, :] + np.multiply.outer(falloff * 40.0 * SPECTRUM.live_time_s, cs_line)
    counts = 6 * rng.poisson(expected / 6.0)
    dose = 0.1 + 4.0 * falloff
    if anomalous_dose:
        # Sharp point-like dose spike at (5, 5) with no matching count rate rise.
        dose[5, 5] = 50.0
    return SurveyGrid(
        easting=458100.0 + np.arange(float(shape[1])),
        northing=5549500.0 + np.arange(float(shape[0])),
        height_m=np.ones(shape),
        dose_usv_h=dose,
        counts=counts.astype(np.int64),
    )


def test_dose_anomaly_flags_point_spike_and_not_correlated_source():
    cfg = dataclasses.replace(BASE_CFG, nuclides=(CS, CO60))
    normal = _toy_grid(anomalous_dose=False)
    rates_normal = {n.name: nuclide_net_rate(normal, n, cfg.spectrum) for n in cfg.nuclides}
    assert not dose_anomaly(normal, cfg, rates_normal)["anomalous"]

    spiked = _toy_grid(anomalous_dose=True)
    rates_spiked = {n.name: nuclide_net_rate(spiked, n, cfg.spectrum) for n in cfg.nuclides}
    info = dose_anomaly(spiked, cfg, rates_spiked)
    assert info["anomalous"]
    assert info["dose_max_uSv_h"] == 50.0
    assert info["dose_ratio"] > 10.0


def test_dose_anomaly_ignores_moderate_point_source_on_high_background():
    """A moderate real point source on ~280 cps background (dose ~3.5x, total cps ~10%, net cps ~2.5x)
    must not be flagged as a dose anomaly."""
    shape = (20, 20)
    rows, cols = np.indices(shape)
    dist2 = (rows - 10) ** 2 + (cols - 10) ** 2
    falloff = 1.0 / (1.0 + dist2 / 4.0)

    # Flat ~280 cps natural background spread across all channels.
    bg_per_channel = (280.0 * SPECTRUM.live_time_s) / (EDGES.size - 1)
    cs_line = gaussian_counts(EDGES, 661.7, fwhm_kev(661.7, SPECTRUM.fwhm_662_rel))
    # Peak source adds ~42 cps at centre (~10% total cps rise over 3 m ring) and ~2.5x net-rate peak.
    expected = bg_per_channel + np.multiply.outer(falloff * 42.0 * SPECTRUM.live_time_s, cs_line)
    # Dose rises ~3.5x between the 3 m ring and the centre.
    dose = 0.26 + 1.0 * (falloff**2)
    grid = SurveyGrid(
        easting=458100.0 + np.arange(float(shape[1])),
        northing=5549500.0 + np.arange(float(shape[0])),
        height_m=np.ones(shape),
        dose_usv_h=dose,
        counts=np.rint(expected).astype(np.int64),
    )
    cfg = dataclasses.replace(BASE_CFG, nuclides=(CS, CO60))
    rates = {n.name: nuclide_net_rate(grid, n, cfg.spectrum) for n in cfg.nuclides}
    info = dose_anomaly(grid, cfg, rates)

    assert info is not None
    assert info["dose_ratio"] >= 3.0
    assert 0.05 <= info["total_cps_change"] < 0.2
    assert info["strongest_nuclide"] == "Cs-137"
    assert info["net_cps_max"] / info["net_cps_ring"] >= 2.0
    assert info["anomalous"] is False


def test_fit_plots_clips_overlapping_groups_and_formats_sigma():
    cfg = dataclasses.replace(BASE_CFG, nuclides=(CS, CO60))
    grid = _toy_grid(anomalous_dose=False)
    rates = {n.name: nuclide_net_rate(grid, n, cfg.spectrum) for n in cfg.nuclides}
    verdicts = compute_verdicts(grid, cfg, rates)
    ref = spectral_reference(grid, cfg.spectra, cfg.spectrum, cfg.nuclides)
    plots = fit_plots(grid, cfg, ref, verdicts)

    by_name = {p.name: p for p in plots}
    assert "σ" in by_name["Cs-137"].note
    assert "sd" not in by_name["Cs-137"].note
    co_fits = by_name["Co-60"].fits
    assert len(co_fits) == 2
    midpoint = 0.5 * (1173.2 + 1332.5)
    assert float(co_fits[0][0].max()) <= midpoint
    assert float(co_fits[1][0].min()) >= midpoint


def test_reports_and_figures_are_valid_and_deterministic(tmp_path):
    cfg = dataclasses.replace(BASE_CFG, nuclides=(CS, CO60), output_dir=tmp_path)
    grid = _toy_grid(anomalous_dose=True)
    rates = {n.name: nuclide_net_rate(grid, n, cfg.spectrum) for n in cfg.nuclides}
    verdicts = compute_verdicts(grid, cfg, rates)
    ref = spectral_reference(grid, cfg.spectra, cfg.spectrum, cfg.nuclides)
    summary = summary_spectra(grid, cfg, ref)
    peaks = identify_peaks(summary, cfg, verdicts)
    anomaly = dose_anomaly(grid, cfg, rates)

    labels = {p.label for p in peaks}
    assert "Cs-137" in labels
    assert "K-40" in labels

    doc = nuclides_document(cfg, verdicts, peaks, summary, anomaly, "0.1.0")
    encoded = json.dumps(doc, allow_nan=False)
    assert json.loads(encoded)["nuclides"][0]["name"] == "Cs-137"

    md = nuclides_markdown(cfg, verdicts, peaks, summary, anomaly, grid)
    assert "615–711" in md
    assert "1110–1236; 1269–1395" in md
    assert "present: false" in md
    assert "Dominant photopeak" in md
    assert "anomálie" in md

    # Figures are valid PNGs and byte-identical across two renders.
    plots = fit_plots(grid, cfg, ref, verdicts)
    for name, fn in [
        ("summary", lambda p: render_summary(p, summary, peaks, cfg, verdicts)),
        ("hot_cold", lambda p: render_hot_cold(p, summary, cfg)),
        ("fits", lambda p: render_fits(p, plots)),
    ]:
        p1, p2 = tmp_path / f"{name}_1.png", tmp_path / f"{name}_2.png"
        fn(p1)
        fn(p2)
        b1, b2 = p1.read_bytes(), p2.read_bytes()
        assert b1.startswith(b"\x89PNG\r\n\x1a\n")
        assert b1 == b2


def test_nuclides_markdown_formats_anisotropic_grid_step():
    cfg = dataclasses.replace(BASE_CFG, nuclides=(CS,))
    square = _toy_grid()
    aniso = dataclasses.replace(
        square,
        easting=458100.0 + np.arange(float(square.shape[1])) * 1.0,
        northing=5549500.0 + np.arange(float(square.shape[0])) * 2.0,
    )
    for grid, expected in ((square, "s krokem 1 m."), (aniso, "s krokem 1 × 2 m.")):
        rates = {n.name: nuclide_net_rate(grid, n, cfg.spectrum) for n in cfg.nuclides}
        verdicts = compute_verdicts(grid, cfg, rates)
        ref = spectral_reference(grid, cfg.spectra, cfg.spectrum, cfg.nuclides)
        summary = summary_spectra(grid, cfg, ref)
        peaks = identify_peaks(summary, cfg, verdicts)
        anomaly = dose_anomaly(grid, cfg, rates)
        md = nuclides_markdown(cfg, verdicts, peaks, summary, anomaly, grid)
        assert expected in md


def test_spectra_step_runs_end_to_end_on_provided_dataset(tmp_path):
    from hotspots.config import load_config

    root = Path(__file__).resolve().parents[1]
    cfg = dataclasses.replace(load_config(root / "config.yaml"), output_dir=tmp_path)
    run(cfg, ["spectra"], log=lambda _: None)

    for filename in (
        "summary_spectrum.png",
        "hot_vs_cold_spectra.png",
        "nuclide_fits.png",
        "nuclides.json",
        "nuclides.md",
    ):
        assert (tmp_path / filename).is_file()
    doc = json.loads((tmp_path / "nuclides.json").read_text(encoding="utf-8"))
    verdicts = {n["name"]: n["present"] for n in doc["nuclides"]}
    assert verdicts == {"Cs-137": True, "Co-60": True, "Co-57": False, "Ir-192": False}
    assert doc["dose_anomaly"]["anomalous"] is True


def test_all_zero_spectra_and_zero_dose_do_not_crash_or_flag_anomaly(tmp_path):
    shape = (10, 10)
    grid = SurveyGrid(
        easting=458100.0 + np.arange(float(shape[1])),
        northing=5549500.0 + np.arange(float(shape[0])),
        height_m=np.ones(shape),
        dose_usv_h=np.zeros(shape),
        counts=np.zeros((*shape, EDGES.size - 1), dtype=np.int64),
    )
    cfg = dataclasses.replace(BASE_CFG, nuclides=(CS, CO60), output_dir=tmp_path)
    rates = {n.name: nuclide_net_rate(grid, n, cfg.spectrum) for n in cfg.nuclides}
    verdicts = compute_verdicts(grid, cfg, rates)
    ref = spectral_reference(grid, cfg.spectra, cfg.spectrum, cfg.nuclides)
    summary = summary_spectra(grid, cfg, ref)
    peaks = identify_peaks(summary, cfg, verdicts)
    anomaly = dose_anomaly(grid, cfg, rates)
    assert anomaly is not None and not anomaly["anomalous"] and anomaly["dose_ratio"] is None

    render_summary(tmp_path / "summary.png", summary, peaks, cfg, verdicts)
    render_hot_cold(tmp_path / "hot_cold.png", summary, cfg)
    assert (tmp_path / "summary.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert (tmp_path / "hot_cold.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    md = nuclides_markdown(cfg, verdicts, peaks, summary, anomaly, grid)
    assert "0,5 h" not in md or "h měření" in md


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_dose_anomaly_ignores_non_finite_dose_values(bad):
    cfg = dataclasses.replace(BASE_CFG, nuclides=(CS, CO60))
    grid = _toy_grid(anomalous_dose=True)
    dose = grid.dose_usv_h.copy()
    dose[15, 15] = bad  # elsewhere on the grid: +inf must not become the maximum
    dose[5, 8] = bad  # on the 3 m ring around the spike at (5, 5)
    grid = dataclasses.replace(grid, dose_usv_h=dose)
    rates = {n.name: nuclide_net_rate(grid, n, cfg.spectrum) for n in cfg.nuclides}
    info = dose_anomaly(grid, cfg, rates)
    assert info["dose_max_uSv_h"] == 50.0
    assert info["anomalous"]
    json.dumps(info, allow_nan=False)


@pytest.mark.parametrize("step_m", [8.0, 10.0])
def test_dose_anomaly_never_compares_the_maximum_with_itself_on_a_coarse_grid(step_m):
    # Regression: with a grid step above ~7 m the ring tolerance reached distance 0, so the "ring" was the maximum
    # itself and the report claimed the dose 3 m away equals the maximum.
    cfg = dataclasses.replace(BASE_CFG, nuclides=(CS, CO60))
    grid = _toy_grid(anomalous_dose=True)
    n = grid.easting.size
    grid = dataclasses.replace(
        grid, easting=458100.0 + step_m * np.arange(float(n)), northing=5549500.0 + step_m * np.arange(float(n))
    )
    rates = {nuc.name: nuclide_net_rate(grid, nuc, cfg.spectrum) for nuc in cfg.nuclides}
    assert dose_anomaly(grid, cfg, rates) is None


def test_dose_anomaly_skips_nuclides_without_finite_rates():
    cfg = dataclasses.replace(BASE_CFG, nuclides=(CS, CO60))
    grid = _toy_grid()
    rates = {n.name: nuclide_net_rate(grid, n, cfg.spectrum) for n in cfg.nuclides}
    nan = np.full(grid.shape, np.nan)
    rates["Co-60"] = NetRate(cps=nan, sigma_cps=nan)
    cs = rates["Cs-137"]
    rates["Cs-137"] = NetRate(cps=cs.cps, sigma_cps=np.zeros(grid.shape))  # zero noise falls back to 1
    info = dose_anomaly(grid, cfg, rates)
    assert info["strongest_nuclide"] == "Cs-137"
    json.dumps(info, allow_nan=False)
    only_nan = dose_anomaly(grid, cfg, {"Co-60": NetRate(cps=nan, sigma_cps=nan)})
    assert only_nan["strongest_nuclide"] is None
    json.dumps(only_nan, allow_nan=False)


def test_fit_plots_without_cold_reference_returns_no_plots():
    cfg = dataclasses.replace(BASE_CFG, nuclides=(CS, CO60))
    grid = _toy_grid()
    rates = {n.name: nuclide_net_rate(grid, n, cfg.spectrum) for n in cfg.nuclides}
    verdicts = compute_verdicts(grid, cfg, rates)
    ref = spectral_reference(grid, cfg.spectra, cfg.spectrum, cfg.nuclides)
    assert fit_plots(grid, cfg, ref, verdicts)
    no_cold = dataclasses.replace(ref, cold=np.zeros(grid.shape, dtype=bool))
    assert fit_plots(grid, cfg, no_cold, verdicts) == []


def test_markdown_and_document_survive_missing_verdicts_and_non_finite_numbers():
    cfg = dataclasses.replace(BASE_CFG, nuclides=(CS, CO60))
    grid = _toy_grid()
    rates = {n.name: nuclide_net_rate(grid, n, cfg.spectrum) for n in cfg.nuclides}
    verdicts = compute_verdicts(grid, cfg, rates)
    verdicts["Cs-137"] = dataclasses.replace(
        verdicts["Cs-137"],
        score=float("nan"),
        details={**verdicts["Cs-137"].details, "map_z": np.inf, "lines": [{"lines_keV": [661.7], "z": -np.inf}]},
    )
    ref = spectral_reference(grid, cfg.spectra, cfg.spectrum, cfg.nuclides)
    summary = summary_spectra(grid, cfg, ref)
    peaks = [*identify_peaks(summary, cfg, verdicts), IdentifiedPeak("Xx-1", (500.0,), 500.0, 9.0, "candidate", None)]
    anomaly = {**dose_anomaly(grid, cfg, rates), "dose_ratio": np.float64(np.nan)}

    md = nuclides_markdown(cfg, verdicts, peaks, summary, anomaly, grid)
    assert "- Xx-1: 500 keV" in md and "kandidát, –" in md

    doc = json.loads(json.dumps(nuclides_document(cfg, verdicts, peaks, summary, anomaly, "0.1.0"), allow_nan=False))
    cs = doc["nuclides"][0]
    assert (
        cs["score"] is None
        and cs["details"]["map_z"] is None
        and cs["details"]["lines"] == [{"lines_keV": [661.7], "z": None}]
    )
    assert doc["dose_anomaly"]["dose_ratio"] is None


def _anomaly_markdown(cfg, grid, rates):
    verdicts = compute_verdicts(grid, cfg, rates)
    ref = spectral_reference(grid, cfg.spectra, cfg.spectrum, cfg.nuclides)
    summary = summary_spectra(grid, cfg, ref)
    anomaly = dose_anomaly(grid, cfg, rates)
    assert anomaly["anomalous"]
    md = nuclides_markdown(cfg, verdicts, identify_peaks(summary, cfg, verdicts), summary, anomaly, grid)
    return md.split("## Pozorování", 1)[1]


def test_anomaly_text_without_configured_nuclides_names_no_nuclide():
    # Regression: with no candidate nuclides the report said the strongest signal was "–" with 0,0 cps and called
    # it spatially broad.
    cfg = dataclasses.replace(BASE_CFG, nuclides=())
    text = _anomaly_markdown(cfg, _toy_grid(anomalous_dose=True), {})
    assert "nejsilnější –" not in text and "široký" not in text
    assert "neobsahuje žádný kandidátní radionuklid" in text
    assert "{" not in text and "}" not in text


def test_anomaly_text_calls_a_weak_signal_weak_not_broad():
    # Regression: a strongest nuclide with almost no net rate at the maximum was described as spatially broad.
    cfg = dataclasses.replace(BASE_CFG, nuclides=(CS,))
    grid = _toy_grid(anomalous_dose=True)
    flat = NetRate(cps=np.zeros(grid.shape), sigma_cps=np.ones(grid.shape))
    text = _anomaly_markdown(cfg, grid, {"Cs-137": flat})
    assert "široký" not in text
    assert "nejsilnější Cs-137, ale má čistou četnost jen 0,0 cps" in text
    assert "{" not in text and "}" not in text
