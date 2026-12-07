"""Check continuity and prevent overlapping shots at cut boundaries."""

import copy
import json
import re
import shutil
import subprocess
from array import array

import pytest
from conftest import REPO_ROOT

from scripts.render_presentation import audio_filter, load_config, total_duration, validate_config, video_filter

HTML = REPO_ROOT / "docs/presentation-source/index.html"


def transition_config(style):
    config = load_config(HTML)
    scenes = [copy.deepcopy(config["scenes"][0]) for _ in range(3)]
    for index, scene in enumerate(scenes):
        scene["id"] = f"test-scene-{index}"
        scene["duration"] = 1.2
        scene.pop("transition", None)
        scene.pop("transitionDuration", None)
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
@pytest.mark.parametrize("overlap", [0.4, 0.8])
def test_browser_and_export_agree_on_timing_and_opacity(style, overlap):
    if not shutil.which("node"):
        pytest.skip("Node.js is unavailable")
    config = transition_config(style)
    config["scenes"][2]["transitionDuration"] = overlap
    start = 2.4 - overlap
    times = [1.2, start + overlap / 4, start + overlap / 2, start + 3 * overlap / 4]
    core = re.search(r'<script id="timeline-core">(.*?)</script>', HTML.read_text(), re.DOTALL).group(1)
    script = (
        core
        + "\nconst timeline = buildTimeline("
        + json.dumps(config)
        + ");\nconsole.log(JSON.stringify({duration:timeline.duration, samples:"
        + json.dumps(times)
        + ".map(time=>sampleTimeline(timeline,time).active)}));"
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


@pytest.mark.parametrize("overlap", [0.4, 0.8])
def test_rendered_cut_has_no_blended_frames_and_dip_has_no_ghost_image(overlap):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg is unavailable")
    config = transition_config("fadeblack")
    config["scenes"][2]["transitionDuration"] = overlap
    frames = round(total_duration(config) * config["fps"])
    command = [ffmpeg, "-v", "error", "-filter_complex_threads", "1"]
    for color in ("red", "lime", "blue"):
        command += ["-f", "lavfi", "-i", f"color=c={color}:s=16x16:r=30:d=1.2"]
    command += [
        "-filter_complex",
        video_filter(config),
        "-map",
        "[video]",
        "-frames:v",
        str(frames),
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    pixels = subprocess.check_output(command)
    frame_bytes = 16 * 16 * 3
    assert len(pixels) == frames * frame_bytes

    def pixel(frame):
        return tuple(pixels[frame * frame_bytes : frame * frame_bytes + 3])

    midpoint = round((2.4 - overlap / 2) * config["fps"])
    red, green, black, blue = (pixel(frame) for frame in (35, 36, midpoint, 72))
    assert red[0] > 240 and max(red[1:]) < 10
    assert green[1] > 240 and green[0] < 10 and green[2] < 10
    assert max(black) < 10
    assert blue[2] > 240 and max(blue[:2]) < 10


@pytest.mark.parametrize("overlap", [True, None, 0.45, 3])
def test_invalid_transition_durations_are_rejected(overlap):
    config = transition_config("fadeblack")
    config["scenes"][2]["transitionDuration"] = overlap
    with pytest.raises(ValueError, match="Invalid scene transition duration"):
        validate_config(config)


def test_long_transitions_cannot_overlap_inside_a_short_scene():
    config = transition_config("fadeblack")
    config["scenes"][1]["transition"] = "fade"
    config["scenes"][2]["transitionDuration"] = 0.8
    with pytest.raises(ValueError, match="Scene transitions must not overlap"):
        validate_config(config)


@pytest.mark.parametrize("fade", [True, -0.1, float("nan"), 99])
def test_invalid_audio_fades_are_rejected(fade):
    config = transition_config("fade")
    config["audioFadeOut"] = fade
    with pytest.raises(ValueError, match="Invalid audio fade"):
        validate_config(config)


def test_mastered_score_ending_is_preserved_and_legacy_fade_still_works():
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg is unavailable")
    config = transition_config("fade")
    config["audioFadeOut"] = 0
    validate_config(config)
    master = "afade=t=out:st=2.2:d=1"

    def render(filters):
        return subprocess.check_output(
            [
                ffmpeg,
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:sample_rate=48000:duration=3.2",
                "-af",
                filters,
                "-ac",
                "1",
                "-f",
                "f32le",
                "pipe:1",
            ]
        )

    baseline = render(master)
    assert render(master + "," + audio_filter(config)) == baseline
    config.pop("audioFadeOut")
    old_ending = array("f", render(master + "," + audio_filter(config)))
    reference = array("f", baseline)
    assert sum(x * x for x in old_ending[-24000:]) < 0.1 * sum(x * x for x in reference[-24000:])
