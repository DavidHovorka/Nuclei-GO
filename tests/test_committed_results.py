"""The committed results package must not reference files that a fresh clone does not contain."""

import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def _tracked(paths: list[str]) -> set[str]:
    try:
        output = subprocess.run(
            ["git", "ls-files", "--", *paths], cwd=RESULTS, capture_output=True, text=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git metadata is not available")
    return set(output.splitlines())


def _referenced(manifest: dict) -> list[str]:
    paths = list(manifest.get("documents", {}).values())
    for layer in manifest.get("layers", []):
        for key in ("geojson", "overlay", "geotiff"):
            entry = layer.get(key)
            if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                paths.append(entry["path"])
    return paths


def test_committed_manifest_references_only_tracked_files():
    manifest = json.loads((RESULTS / "manifest.json").read_text(encoding="utf-8"))
    paths = _referenced(manifest)
    assert paths
    missing = sorted(set(paths) - _tracked(paths))
    assert not missing, f"manifest references files that are not committed: {missing}"
