import os
import subprocess
import sys

from conftest import REPO_ROOT


def test_package_import_is_light_and_exports_resolve():
    code = (
        "import sys, synthgen; "
        "assert 'numpy' not in sys.modules and 'pandas' not in sys.modules; "
        "assert all(getattr(synthgen, name) for name in synthgen.__all__); "
        "print('ok')"
    )
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert result.returncode == 0 and result.stdout.strip() == "ok"


def test_public_exports_are_the_documented_objects():
    # Regression: lazy loading let the submodule replace the exported generate function,
    # and star imports from synthgen.figures exported nothing useful.
    code = (
        "import inspect, synthgen\n"
        "from synthgen import generate\n"
        "assert inspect.isfunction(generate)\n"
        "assert inspect.isfunction(synthgen.generate) and inspect.isfunction(synthgen.generate)\n"
        "import synthgen.generation, synthgen.cli\n"
        "assert inspect.isfunction(synthgen.generate)\n"
        "namespace = {}\n"
        "exec('from synthgen import *', namespace)\n"
        "assert inspect.isfunction(namespace['generate']) and inspect.isclass(namespace['KernelModel'])\n"
        "assert set(synthgen.__all__) <= set(dir(synthgen))\n"
        "figures = {}\n"
        "exec('from synthgen.figures import *', figures)\n"
        "assert callable(figures['make_figures']) and callable(figures['main'])\n"
        "import synthgen.figures\n"
        "assert {'main', 'make_figures'} <= set(dir(synthgen.figures))\n"
        "print('ok')\n"
    )
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert result.returncode == 0 and result.stdout.strip() == "ok", result.stderr
