import numpy as np
import pytest
from matplotlib.image import imread

from hotspots.colors import DOSE_SCALE, kml_color, level_scale, write_overlay_png


def test_dose_scale_is_fixed_and_contiguous():
    assert DOSE_SCALE.breaks == [0.2, 1.0, 2.0, 5.0, 10.0, 100.0]
    bins = DOSE_SCALE.bins
    assert bins[0].low is None and bins[-1].high is None
    for a, b in zip(bins[:-1], bins[1:], strict=True):
        assert a.high == b.low
    alphas = [b.rgba[3] for b in bins]
    assert alphas == sorted(alphas)  # background is the faintest


def test_dose_scale_bins_by_value_including_zero_negative_and_nan():
    values = np.array([-1.0, 0.0, 0.19, 0.2, 1.0, 9.99, 10.0, 1000.0, np.nan])
    index = DOSE_SCALE.index(values[:-1])
    assert index.tolist() == [0, 0, 0, 1, 2, 4, 5, 6]
    rgba = DOSE_SCALE.rgba(values)
    assert rgba.dtype == np.uint8 and rgba.shape == (9, 4)
    assert rgba[-1].tolist() == [0, 0, 0, 0]
    assert tuple(rgba[6]) == DOSE_SCALE.color_of(10.0)


def test_scale_json_has_explicit_colours():
    doc = DOSE_SCALE.to_json()
    assert doc["type"] == "stepped" and doc["unit"] == "uSv/h"
    assert doc["bins"][0] == {"low": None, "high": 0.2, "rgba": list(DOSE_SCALE.bins[0].rgba), "label": "< 0.2 uSv/h"}
    assert all(len(b["rgba"]) == 4 and all(0 <= c <= 255 for c in b["rgba"]) for b in doc["bins"])


def test_level_scale_is_transparent_below_the_lowest_level():
    scale = level_scale([2.0, 5.0, 10.0], "counts/s", 0)
    assert scale.bins[0].rgba[3] == 0
    assert scale.color_of(1.9)[3] == 0 and scale.color_of(2.0)[3] > 0
    shades = [sum(scale.color_of(v)[:3]) for v in (2.0, 5.0, 10.0)]
    assert shades == sorted(shades, reverse=True)  # light to dark
    assert level_scale([], "counts/s", 0).bins[0].rgba[3] == 0


def test_mpl_colormap_has_one_colour_per_bin():
    cmap, norm = DOSE_SCALE.mpl()
    assert cmap.N == len(DOSE_SCALE.bins) and norm.Ncmap == len(DOSE_SCALE.bins)


def test_overlay_png_is_north_up_with_one_pixel_per_node(tmp_path):
    values = np.full((3, 4), 0.1)
    values[0, 0] = 50.0  # south-west node
    values[2, 3] = np.nan  # north-east node
    write_overlay_png(tmp_path / "o.png", values, DOSE_SCALE)
    image = np.round(imread(tmp_path / "o.png") * 255).astype(int)
    assert image.shape == (3, 4, 4)
    assert tuple(image[2, 0]) == DOSE_SCALE.color_of(50.0)  # last image row is the south
    assert image[0, 3, 3] == 0  # missing node is transparent
    write_overlay_png(tmp_path / "p.png", values, DOSE_SCALE)
    assert (tmp_path / "o.png").read_bytes() == (tmp_path / "p.png").read_bytes()


@pytest.mark.parametrize(("rgba", "kml"), [((255, 0, 0, 255), "ff0000ff"), ((1, 2, 3, 16), "10030201")])
def test_kml_color_is_aabbggrr(rgba, kml):
    assert kml_color(rgba) == kml
    assert kml_color(rgba, 0x60)[:2] == "60"
