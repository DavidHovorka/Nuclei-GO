"""Keep the tiny AR contract fixtures aligned with the real pipeline exporter."""

import json
from pathlib import Path

from hotspots.export import SCHEMA, SCHEMA_VERSION


def test_ar_fixtures_match_current_export_contract():
    root = Path(__file__).resolve().parents[1] / "app/HotspotCore/Tests/HotspotCoreTests/Fixtures"
    for name in ("tiny-survey", "other-grid"):
        folder = root / name
        manifest = json.loads((folder / "manifest.json").read_text())
        assert manifest["schema"] == SCHEMA
        assert manifest["schema_version"] == SCHEMA_VERSION
        assert manifest["grid"]["raster_orientation"] == "north-up"
        for layer in manifest["layers"]:
            if layer["kind"] == "polygons":
                document = json.loads((folder / layer["geojson"]["path"]).read_text())
                key = layer["geojson"]["level_property"]
                assert key == ("level_cps" if layer["unit"] == "counts/s" else "level_uSv_h")
                assert all(key in feature["properties"] for feature in document["features"])
            elif layer["overlay"]:
                assert (folder / layer["overlay"]["path"]).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
