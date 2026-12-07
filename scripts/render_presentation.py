"""Render the editable presentation's embedded JSON configuration with FFmpeg."""

import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def load_config(html_path: Path) -> dict:
    html = html_path.read_text(encoding="utf-8")
    match = re.search(r'<script\b[^>]*\bid="film-config"[^>]*>(.*?)</script>', html, re.DOTALL)
    if not match:
        raise ValueError("Missing film-config JSON block")
    config = json.loads(match.group(1))
    validate_config(config)
    return config


def validate_config(config: dict) -> None:
    if config.get("version") != 1 or (config.get("width"), config.get("height")) != (1920, 1080):
        raise ValueError("Unsupported film format")
    fps = config["fps"]
    transition = config["transition"]
    if isinstance(fps, bool) or not isinstance(fps, int) or not 24 <= fps <= 60:
        raise ValueError("Invalid frame rate")
    if not isinstance(transition, (int, float)) or not math.isfinite(transition) or not 0 < transition <= 2:
        raise ValueError("Invalid transition duration")
    scenes = config["scenes"]
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= 30:
        raise ValueError("Expected one to thirty scenes")
    identifiers = set()
    for scene in scenes:
        if not re.fullmatch(r"[a-z][a-z0-9-]*", scene["id"]) or scene["id"] in identifiers:
            raise ValueError("Scene IDs must be unique")
        identifiers.add(scene["id"])
        if scene["kind"] not in ("video", "image"):
            raise ValueError("Invalid scene media type")
        if scene.get("transition", "fade") not in ("cut", "fade", "fadeblack"):
            raise ValueError("Invalid scene transition")
        overlap = scene.get("transitionDuration", transition)
        if (
            isinstance(overlap, bool)
            or not isinstance(overlap, (int, float))
            or not math.isfinite(overlap)
            or not 0 < overlap <= 2
            or abs(overlap * fps - round(overlap * fps)) > 1e-6
        ):
            raise ValueError("Invalid scene transition duration")
        suffix = ".mp4" if scene["kind"] == "video" else (".jpg", ".png")
        if not scene["source"].endswith(suffix):
            raise ValueError("Media type does not match extension")
        duration = scene["duration"]
        if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 2 * transition:
            raise ValueError("Scene duration must exceed two transitions")
        for key in ("title", "description"):
            lines = scene[key]
            if not isinstance(lines, list) or not 1 <= len(lines) <= 3:
                raise ValueError("Expected one to three text lines")
            if any(not isinstance(line, str) or not line.strip() for line in lines):
                raise ValueError("Empty scene text")
        for key in ("label", "detail"):
            if not isinstance(scene[key], str) or not scene[key].strip():
                raise ValueError("Missing scene labels")
    for index, scene in enumerate(scenes):
        incoming = transition_duration(config, scene) if index else 0
        outgoing = transition_duration(config, scenes[index + 1]) if index + 1 < len(scenes) else 0
        if scene["duration"] <= incoming + outgoing:
            raise ValueError("Scene transitions must not overlap each other")
    fade = config["fadeOut"]
    if not isinstance(fade, (int, float)) or not math.isfinite(fade) or not 0 <= fade <= scenes[-1]["duration"]:
        raise ValueError("Invalid final fade")
    for value in (transition, fade, *(scene["duration"] for scene in scenes)):
        if abs(value * fps - round(value * fps)) > 1e-6:
            raise ValueError("Timing must align to video frames")
    if total_duration(config) > 600:
        raise ValueError("Film duration exceeds ten minutes")
    audio_fade = config.get("audioFadeOut", min(2, total_duration(config)))
    if (
        isinstance(audio_fade, bool)
        or not isinstance(audio_fade, (int, float))
        or not math.isfinite(audio_fade)
        or not 0 <= audio_fade <= total_duration(config)
    ):
        raise ValueError("Invalid audio fade")
    for key in ("background", "foreground", "muted", "accent", "secondary", "panel", "border"):
        if not re.fullmatch(r"#[a-fA-F0-9]{6}", config["theme"][key]):
            raise ValueError("Theme colors must be six-digit hex values")
    branding = config["branding"]
    if len(branding["dataBadge"]) != 2 or any(not text.strip() for text in branding["dataBadge"]):
        raise ValueError("Missing simulated-data badge")
    for key in ("title", "team", "disclaimer", "dateLabel", "footer", "credits"):
        if not isinstance(branding[key], str) or not branding[key].strip():
            raise ValueError("Missing branding text")


def transition_duration(config: dict, scene: dict) -> float:
    return 0 if scene.get("transition") == "cut" else scene.get("transitionDuration", config["transition"])


def total_duration(config: dict) -> float:
    return round(
        sum(scene["duration"] for scene in config["scenes"])
        - sum(transition_duration(config, scene) for scene in config["scenes"][1:]),
        6,
    )


def video_filter(config: dict) -> str:
    fps = config["fps"]
    graph = [
        f"[{index}:v]fps={fps},settb=AVTB,setpts=PTS-STARTPTS[scene{index}]" for index in range(len(config["scenes"]))
    ]
    previous = "scene0"
    elapsed = config["scenes"][0]["duration"]
    for index, scene in enumerate(config["scenes"][1:], 1):
        style = scene.get("transition", "fade")
        label = f"cut{index}"
        if style == "cut":
            graph.append(f"[{previous}][scene{index}]concat=n=2:v=1:a=0,fps={fps},settb=AVTB[{label}]")
        else:
            overlap = transition_duration(config, scene)
            offset = round(elapsed - overlap, 6)
            effect = style
            if style == "fadeblack":
                # Dip each 8-bit YUV scene to black without blending the two views.
                black = "if(eq(PLANE,0),16,128)"
                expression = f"{black}+(if(gte(P,0.5),A,B)-{black})*abs(2*P-1)"
                effect = f"custom:expr='{expression}'"
            graph.append(
                f"[{previous}][scene{index}]xfade=transition={effect}:duration={overlap}:offset={offset}[{label}]"
            )
            elapsed -= overlap
        previous = label
        elapsed += scene["duration"]
    duration = total_duration(config)
    fade = f"fade=t=out:st={duration - config['fadeOut']}:d={config['fadeOut']}," if config["fadeOut"] else ""
    graph.append(f"[{previous}]{fade}format=yuv420p[video]")
    return ";".join(graph)


def audio_filter(config: dict) -> str:
    duration = total_duration(config)
    fade = config.get("audioFadeOut", min(2, duration))
    ending = f"afade=t=out:st={duration - fade}:d={fade}," if fade else ""
    return f"apad,atrim=duration={duration},{ending}aresample=48000"


def asset_path(root: Path, relative: str) -> Path:
    if not re.fullmatch(r"assets/[a-zA-Z0-9][a-zA-Z0-9._-]*\.(mp4|jpg|png|m4a)", relative):
        raise ValueError("Expected a portable relative asset path")
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("Missing or out-of-bundle media")
    return path


def probe(path: Path) -> dict:
    command = ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)]
    return json.loads(subprocess.check_output(command, text=True))


def validate_media(config: dict, root: Path) -> None:
    for scene in config["scenes"]:
        path = asset_path(root, scene["source"])
        if scene["kind"] == "image":
            with Image.open(path) as image:
                image.verify()
            continue
        metadata = probe(path)
        if not any(stream["codec_type"] == "video" for stream in metadata["streams"]):
            raise ValueError("Scene has no video stream")
        if any(stream["codec_type"] == "audio" for stream in metadata["streams"]):
            raise ValueError("Clean scene must not contain source audio")
        if float(metadata["format"]["duration"]) + 1 / config["fps"] < scene["duration"]:
            raise ValueError("Scene is longer than its clean media")
    soundtrack = asset_path(root, config["soundtrack"])
    if not config["soundtrack"].endswith(".m4a"):
        raise ValueError("Invalid soundtrack extension")
    if not any(stream["codec_type"] == "audio" for stream in probe(soundtrack)["streams"]):
        raise ValueError("Soundtrack has no audio stream")


def discover_font(bold: bool) -> Path:
    candidates = (
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    )
    for candidate in candidates:
        if Path(candidate).is_file():
            return Path(candidate)
    raise ValueError("No suitable font found; pass --font and --bold-font")


def make_overlay(config: dict, scene: dict, index: int, regular: Path, bold: Path) -> Image.Image:
    theme, branding = config["theme"], config["branding"]
    image = Image.new("RGBA", (1920, 1080), theme["background"])
    draw = ImageDraw.Draw(image)

    def text(position, value, size, color, heavy=False, max_width=None):
        face = ImageFont.truetype(str(bold if heavy else regular), size)
        while max_width and draw.textlength(value, font=face) > max_width and size > 12:
            size -= 1
            face = ImageFont.truetype(str(bold if heavy else regular), size)
        draw.text(position, value, font=face, fill=color)

    for radius in (58, 84, 112):
        draw.arc((180 - radius, 770 - radius, 180 + radius, 770 + radius), 196, 501, fill=theme["border"], width=2)
    draw.line((55, 74, 81, 74), fill=theme["accent"], width=4)
    text((94, 55), branding["title"], 28, theme["foreground"], True)
    text((55, 116), branding["team"], 14, theme["muted"])
    text((55, 179), f"{index + 1:02d}", 24, theme["accent"], True)
    draw.line((108, 197, 308, 197), fill=theme["border"], width=1)
    for line_index, line in enumerate(scene["title"]):
        text((51, 238 + line_index * 64), line, 50, theme["foreground"], True, 286)
    description_top = 286 + len(scene["title"]) * 64
    for line_index, line in enumerate(scene["description"]):
        text((55, description_top + line_index * 34), line, 23, theme["muted"], max_width=286)
    draw.rounded_rectangle((54, 842, 328, 917), radius=9, fill=theme["panel"], outline=theme["border"])
    draw.ellipse((70, 862, 78, 870), fill=theme["accent"])
    for line_index, line in enumerate(branding["dataBadge"]):
        text((90, 854 + line_index * 28), line, 19, theme["accent"], True)
    text((55, 944), branding["disclaimer"], 18, theme["muted"])
    text((55, 976), branding["dateLabel"], 14, theme["muted"])
    text((376, 57), scene["label"], 20, theme["foreground"], True)
    detail_font = ImageFont.truetype(str(regular), 17)
    text((1880 - draw.textlength(scene["detail"], font=detail_font), 61), scene["detail"], 17, theme["secondary"])
    draw.rounded_rectangle((371, 98, 1885, 1031), radius=12, fill=theme["panel"], outline=theme["border"], width=2)
    draw.rectangle((376, 103, 1879, 1026), fill=(0, 0, 0, 0))
    draw.line((54, 1047, 1885, 1047), fill=theme["accent"], width=3)
    text((55, 1057), branding["footer"], 13, theme["muted"])
    credits_font = ImageFont.truetype(str(regular), 13)
    text(
        (1884 - draw.textlength(branding["credits"], font=credits_font), 1057), branding["credits"], 13, theme["muted"]
    )
    return image


def render(config: dict, root: Path, output: Path, regular: Path, bold: Path) -> None:
    fps = config["fps"]
    duration = total_duration(config)
    with tempfile.TemporaryDirectory(prefix="hotspot-film-") as temporary:
        work = Path(temporary)
        for index, scene in enumerate(config["scenes"]):
            print(f"Rendering scene {index + 1}/{len(config['scenes'])}", flush=True)
            overlay = work / f"overlay-{index:02d}.png"
            make_overlay(config, scene, index, regular, bold).save(overlay)
            command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
            if scene["kind"] == "image":
                command += ["-loop", "1", "-framerate", str(fps)]
            command += ["-i", str(asset_path(root, scene["source"]))]
            command += ["-loop", "1", "-framerate", str(fps), "-i", str(overlay)]
            graph = (
                f"[0:v]fps={fps},scale=1504:924:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                f"pad=1504:924:(ow-iw)/2:(oh-ih)/2:color={config['theme']['panel']},setsar=1[screen];"
                f"color=c={config['theme']['background']}:s=1920x1080:r={fps}[bg];"
                "[bg][screen]overlay=376:103:shortest=1[framed];"
                "[framed][1:v]overlay=0:0:shortest=1,format=yuv420p[out]"
            )
            command += [
                "-filter_complex_threads",
                "2",
                "-filter_complex",
                graph,
                "-map",
                "[out]",
                "-an",
                "-t",
                str(scene["duration"]),
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "18",
                "-threads",
                "4",
                "-pix_fmt",
                "yuv420p",
                "-map_metadata",
                "-1",
                str(work / f"scene-{index:02d}.mp4"),
            ]
            subprocess.run(command, check=True)
        command = ["ffmpeg", "-n", "-hide_banner", "-loglevel", "error"]
        for index in range(len(config["scenes"])):
            command += ["-i", str(work / f"scene-{index:02d}.mp4")]
        command += ["-i", str(asset_path(root, config["soundtrack"]))]
        graph = video_filter(config)
        graph += f";[{len(config['scenes'])}:a]{audio_filter(config)}[audio]"
        command += [
            "-filter_complex_threads",
            "2",
            "-filter_complex",
            graph,
            "-map",
            "[video]",
            "-map",
            "[audio]",
            "-t",
            str(duration),
            "-r",
            str(fps),
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            "20",
            "-threads",
            "6",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-pix_fmt",
            "yuv420p",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
            "-map_metadata",
            "-1",
            "-movflags",
            "+faststart",
            str(output),
        ]
        subprocess.run(command, check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    default_html = Path(__file__).with_name("index.html")
    if not default_html.is_file():
        default_html = Path(__file__).resolve().parents[1] / "docs/presentation-source/index.html"
    parser.add_argument("--html", type=Path, default=default_html)
    parser.add_argument("--output", type=Path, default=Path("hotspot-ar-edited.mp4"))
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--font", type=Path)
    parser.add_argument("--bold-font", type=Path)
    arguments = parser.parse_args(argv)
    try:
        for program in ("ffmpeg", "ffprobe"):
            if not shutil.which(program):
                raise ValueError(f"Required executable not found: {program}")
        config = load_config(arguments.html)
        validate_media(config, arguments.html.parent)
        if arguments.check:
            print(f"Validated {len(config['scenes'])} scenes; duration {total_duration(config):.3f} seconds")
            return 0
        if arguments.output.exists():
            raise ValueError("Output exists; choose a different output filename")
        regular = arguments.font or discover_font(False)
        bold = arguments.bold_font or discover_font(True)
        render(config, arguments.html.parent, arguments.output, regular, bold)
        print("MP4 export completed")
        return 0
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Export failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
