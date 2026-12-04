import pytest

pytest.importorskip("matplotlib")

from synthgen.figures import make_figures  # noqa: E402


def test_comparison_figures_are_written(reference, reference_model, tmp_path):
    paths = make_figures(tmp_path, model=reference_model)
    assert [p.name for p in paths] == [
        "synthetic-maps.png",
        "synthetic-spectra.png",
        "synthetic-profiles.png",
        "synthetic-scenarios.png",
    ]
    for path in paths:
        assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        assert 20_000 < path.stat().st_size < 2_000_000
