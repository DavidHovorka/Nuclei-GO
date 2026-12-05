import json
import socket
import sys
import tempfile
from pathlib import Path

import matplotlib
import pytest

matplotlib.use("Agg")

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "analysis_walkthrough.ipynb"


def test_notebook_is_clean():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    for cell in notebook["cells"]:
        assert not cell.get("outputs")
        assert cell.get("execution_count") is None
        if cell["cell_type"] == "code":
            assert cell["outputs"] == []
            assert cell["execution_count"] is None


@pytest.mark.skipif(not (ROOT / "assignments/4/Dataset.zip").is_file(), reason="Provided dataset is not available")
def test_notebook_runs_offline(tmp_path, monkeypatch):
    import matplotlib.pyplot as plt
    from matplotlib.figure import Figure

    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    monkeypatch.chdir(NOTEBOOK.parent)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(tempfile, "mkdtemp", lambda **kwargs: str(tmp_path))

    def forbid_network(*args, **kwargs):
        raise AssertionError("Notebook must run offline")

    monkeypatch.setattr(socket.socket, "connect", forbid_network)
    monkeypatch.setattr(socket, "create_connection", forbid_network)
    original_savefig = Figure.savefig

    def savefig_in_output(self, path, *args, **kwargs):
        assert Path(path).resolve().is_relative_to(tmp_path)
        return original_savefig(self, path, *args, **kwargs)

    monkeypatch.setattr(Figure, "savefig", savefig_in_output)
    rendered = []

    def render_figures():
        for number in plt.get_fignums():
            figure = plt.figure(number)
            figure.canvas.draw()
            rendered.append(number)
        plt.close("all")

    monkeypatch.setattr(plt, "show", render_figures)
    namespace = {"__name__": "__main__"}
    try:
        for index, cell in enumerate(notebook["cells"]):
            if cell["cell_type"] == "code":
                code = compile("".join(cell["source"]), f"{NOTEBOOK.name}:cell-{index}", "exec")
                exec(code, namespace)
        assert namespace["ctx"].config.output_dir == tmp_path
        assert namespace["ctx"].config.overview.basemap is None
        assert len(rendered) == 4
        assert (tmp_path / "rough.png").stat().st_size > 1000
        assert set(namespace["verdict_table"]["nuclide"]) == set(namespace["ctx"].verdicts)
        assert len(namespace["maps"]) == len(namespace["ctx"].config.nuclides)
    finally:
        plt.close("all")
