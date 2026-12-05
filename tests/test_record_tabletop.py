import io
from pathlib import Path

import pytest
from PIL import Image

from scripts.record_tabletop import Box, ease, ffmpeg_command, layer_selector, main, mean_luma, slider_x


def test_ffmpeg_command_encodes_web_friendly_h264(tmp_path):
    out = tmp_path / "tabletop.mp4"
    command = ffmpeg_command(out, fps=25, crf=28)
    assert command[0] == "ffmpeg"
    assert command[command.index("-framerate") + 1] == "25"
    assert command[command.index("-c:v", command.index("-i")) + 1] == "libx264"
    assert command[command.index("-crf") + 1] == "28"
    assert command[command.index("-pix_fmt") + 1] == "yuv420p"
    assert "+faststart" in command
    assert command[-1] == str(out)


def test_slider_x_maps_value_inside_the_track():
    box = Box(100, 0, 216, 20)
    assert slider_x(0.1, 0.1, 10, box) == pytest.approx(108)
    assert slider_x(10, 0.1, 10, box) == pytest.approx(308)
    assert slider_x(5.05, 0.1, 10, box) == pytest.approx(208)
    assert slider_x(99, 0.1, 10, box) == pytest.approx(308)
    with pytest.raises(ValueError):
        slider_x(1, 2, 2, box)


def test_ease_is_clamped_monotonic_smoothstep():
    assert ease(-1) == 0
    assert ease(0.5) == pytest.approx(0.5)
    assert ease(2) == 1
    samples = [ease(step / 10) for step in range(11)]
    assert samples == sorted(samples)


def test_mean_luma_measures_only_the_box():
    image = Image.new("RGB", (40, 20), "black")
    image.paste((255, 255, 255), (20, 0, 40, 20))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=100)
    jpeg = buffer.getvalue()
    assert mean_luma(jpeg, Box(0, 0, 20, 20)) < 5
    assert mean_luma(jpeg, Box(20, 0, 20, 20)) > 250


def test_layer_selector_is_one_based():
    assert layer_selector(0) == "#layers label:nth-of-type(1) input"


def test_main_requires_generated_viewer(tmp_path):
    with pytest.raises(SystemExit):
        main(["--html", str(tmp_path / "missing.html"), "--out", str(Path(tmp_path) / "out.mp4")])
