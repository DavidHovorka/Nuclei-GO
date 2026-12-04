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
