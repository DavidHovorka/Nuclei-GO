import json
import math
from pathlib import Path

import pytest

from scripts.make_field_test_site import field_test_site, main

ROOT = Path(__file__).resolve().parents[1]


def test_triangle_is_equilateral_with_c_left_of_ab():
    manifest = json.loads((ROOT / "results" / "manifest.json").read_text(encoding="utf-8"))
    site = field_test_site(manifest, 5, 25)
    p = {c["id"]: (c["utm"]["easting"], c["utm"]["northing"]) for c in site["controlPoints"]}
    for x, y in (("A", "B"), ("B", "C"), ("A", "C")):
        assert math.dist(p[x], p[y]) == pytest.approx(5, abs=1e-3)
    ab = (p["B"][0] - p["A"][0], p["B"][1] - p["A"][1])
    ac = (p["C"][0] - p["A"][0], p["C"][1] - p["A"][1])
    assert ab[0] * ac[1] - ab[1] * ac[0] > 0
    assert site["origin"]["northing"] - p["A"][1] == pytest.approx(25, abs=1e-3)
    assert site["relocation"] is None


def test_rejects_other_crs_and_bad_side():
    manifest = {"crs": {"source_epsg": 5514}, "grid": {}}
    with pytest.raises(ValueError):
        field_test_site(manifest, 5, 25)
    good = json.loads((ROOT / "results" / "manifest.json").read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        field_test_site(good, 0, 25)


def test_cli_writes_site(tmp_path):
    out = tmp_path / "site.json"
    main(["--manifest", str(ROOT / "results" / "manifest.json"), "--side", "10", "--out", str(out)])
    assert json.loads(out.read_text(encoding="utf-8"))["schemaVersion"] == 1
