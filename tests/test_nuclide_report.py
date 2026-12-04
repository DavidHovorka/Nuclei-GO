"""Tests for level 2 outputs: summary spectra, figures, anomaly check, JSON and Markdown reports."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import numpy as np

from hotspots.config import EnergyWindow, NuclideConfig, parse_config
from hotspots.dataset import SurveyGrid
from hotspots.nuclide_report import (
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
from hotspots.spectra import channel_edges_kev, fwhm_kev, nuclide_net_rate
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
