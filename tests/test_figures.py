import numpy as np
import pytest

mpl = pytest.importorskip("matplotlib")

from synthgen.figures import main, make_figures  # noqa: E402


def test_comparison_figures_are_written_without_changing_caller_settings(reference, reference_model, tmp_path):
    backend = mpl.get_backend()
    with mpl.rc_context({"font.size": 17}):
        paths = make_figures(tmp_path, model=reference_model)
        # Regression: styling used to be applied to the global rcParams and the backend switched.
        assert mpl.rcParams["font.size"] == 17
    assert mpl.get_backend() == backend
    assert [p.name for p in paths] == [
        "synthetic-maps.png",
        "synthetic-spectra.png",
        "synthetic-profiles.png",
        "synthetic-scenarios.png",
    ]
    for path in paths:
        assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        assert 20_000 < path.stat().st_size < 2_000_000


def test_figures_cli_errors_do_not_reveal_paths(tmp_path, capsys):
    # Regression: an unusable --out printed a traceback with the full path.
    target = tmp_path / "sentinel_private_name"
    target.write_text("a file, not a directory")
    assert main(["--out", str(target)]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "sentinel_private_name" not in err and "Traceback" not in err


def _dataset(nx=4, ny=3, step_x=1.0, step_y=2.0, dose=None):
    from synthgen.dataset import Dataset

    ix, iy = np.meshgrid(np.arange(nx), np.arange(ny), indexing="ij")
    e, n = 100 + step_x * ix.ravel(), 200 + step_y * iy.ravel()
    dose = np.full(e.size, 1e-7) if dose is None else dose
    spectra = np.ones((e.size, 1024), dtype=np.int64)
    return Dataset(e=e, n=n, z=np.ones(e.size), h10_sv_h=dose, spectra=spectra, raster=None, sha256="")


def test_grid_image_extent_uses_the_step_of_each_axis():
    from synthgen._figures import _grid_image

    _, extent = _grid_image(_dataset(step_x=1.0, step_y=2.0), np.zeros(12))
    assert extent == [-0.5, 3.5, -1.0, 5.0]


def test_log_colour_scale_ignores_non_positive_values():
    from matplotlib.colors import LogNorm, Normalize

    from synthgen._figures import _norm

    norm = _norm([np.array([[0.0, -1.0], [2.0, np.nan]]), np.array([[4.0]])], True, LogNorm, Normalize)
    assert isinstance(norm, LogNorm) and norm.vmin > 0 and norm.vmax == 4.0
    fallback = _norm([np.array([[0.0, -1.0]])], True, LogNorm, Normalize)
    assert type(fallback) is Normalize and fallback.vmax == 0.0


def test_figures_need_both_reference_nuclides(tmp_path):
    from synthgen._figures import _spectra
    from synthgen.errors import SynthgenError
    from synthgen.model import PlacedSource

    data = _dataset()
    with pytest.raises(SynthgenError, match="Cs-137 and a Co-60"):
        _spectra(data, data, [PlacedSource("Cs-137", 100.0, 200.0)], tmp_path / "s.png")


def test_gallery_accepts_any_number_of_scenes(tmp_path):
    from synthgen._figures import _colormap, _gallery

    out = tmp_path / "g.png"
    _gallery(_dataset(), {f"scene {k}": _dataset() for k in range(3)}, _colormap(), out)
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
