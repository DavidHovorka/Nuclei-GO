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
