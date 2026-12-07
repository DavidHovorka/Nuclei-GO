"""Check continuity and prevent overlapping shots at cut boundaries."""

import json
import re
import shutil
import subprocess

import pytest
from conftest import REPO_ROOT

from scripts.render_presentation import load_config, total_duration, validate_config, video_filter

HTML = REPO_ROOT / "docs/presentation-source/index.html"


def transition_config(style):
    config = load_config(HTML)
    scenes = config["scenes"][:3]
    for scene in scenes:
        scene["duration"] = 1.2
        scene.pop("transition", None)
    scenes[1]["transition"] = "cut"
    scenes[2]["transition"] = style
    config.update(scenes=scenes, transition=0.4, fadeOut=0)
    return config


def test_cuts_preserve_shot_duration_and_default_fades_overlap():
    config = transition_config("fade")
    assert total_duration(config) == 3.2
    config["scenes"][1].pop("transition")
    assert total_duration(config) == 2.8


@pytest.mark.parametrize("style", ["unknown", None, True])
def test_unsupported_transitions_are_rejected(style):
    with pytest.raises(ValueError, match="Invalid scene transition"):
        validate_config(transition_config(style))


@pytest.mark.parametrize("style", ["fade", "fadeblack"])
def test_browser_and_export_agree_on_timing_and_opacity(style):
    if not shutil.which("node"):
        pytest.skip("Node.js is unavailable")
    config = transition_config(style)
    core = re.search(r'<script id="timeline-core">(.*?)</script>', HTML.read_text(), re.DOTALL).group(1)
    script = (
        core
        + "\nconst timeline = buildTimeline("
        + json.dumps(config)
        + ");\nconsole.log(JSON.stringify({duration:timeline.duration, samples:"
        + "[1.2,2.1,2.2,2.3].map(time=>sampleTimeline(timeline,time).active)}));"
    )
    result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    output = json.loads(result.stdout)
    assert output["duration"] == total_duration(config)
    cut, quarter, midpoint, three_quarters = output["samples"]
    assert [(entry["index"], entry["opacity"]) for entry in cut] == [(1, 1)]
    if style == "fadeblack":
        assert [entry["opacity"] for entry in quarter] == pytest.approx([0.5, 0])
        assert [entry["opacity"] for entry in midpoint] == pytest.approx([0, 0])
        assert [entry["opacity"] for entry in three_quarters] == pytest.approx([0, 0.5])
    else:
        assert [entry["opacity"] for entry in midpoint] == pytest.approx([1, 0.5])


def test_rendered_cut_has_no_blended_frames_and_dip_has_no_ghost_image():
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg is unavailable")
    config = transition_config("fadeblack")
    command = [ffmpeg, "-v", "error", "-filter_complex_threads", "1"]
    for color in ("red", "lime", "blue"):
        command += ["-f", "lavfi", "-i", f"color=c={color}:s=16x16:r=30:d=1.2"]
    command += [
        "-filter_complex",
        video_filter(config),
        "-map",
        "[video]",
        "-frames:v",
        "96",
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    pixels = subprocess.check_output(command)
    frame_bytes = 16 * 16 * 3
    assert len(pixels) == 96 * frame_bytes

    def pixel(frame):
        return tuple(pixels[frame * frame_bytes : frame * frame_bytes + 3])

    red, green, black, blue = (pixel(frame) for frame in (35, 36, 66, 72))
    assert red[0] > 240 and max(red[1:]) < 10
    assert green[1] > 240 and green[0] < 10 and green[2] < 10
    assert max(black) < 10
    assert blue[2] > 240 and max(blue[:2]) < 10
