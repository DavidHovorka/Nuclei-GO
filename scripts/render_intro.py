"""Render a deterministic nuclei-collision title sequence with Pillow and FFmpeg."""

import argparse
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WIDTH, HEIGHT, FPS = 1920, 1080, 30
DURATION = 3.6


def ease(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return value * value * (3 - 2 * value)


def tracked_text(draw, center, value, font, fill, tracking=4):
    advances = [draw.textlength(letter, font=font) for letter in value]
    x = center[0] - (sum(advances) + tracking * (len(value) - 1)) / 2
    for letter, advance in zip(value, advances, strict=True):
        draw.text((x, center[1]), letter, font=font, fill=fill, anchor="lt")
        x += advance + tracking


def render_frame(time, config, regular, bold):
    theme = config["theme"]
    background = tuple(bytes.fromhex(theme["background"][1:]))
    lime = tuple(bytes.fromhex(theme["accent"][1:]))
    violet = tuple(bytes.fromhex(theme["secondary"][1:]))
    foreground = tuple(bytes.fromhex(theme["foreground"][1:]))
    image = Image.new("RGB", (WIDTH, HEIGHT), background)
    glow = Image.new("RGB", (480, 270))
    glow_draw = ImageDraw.Draw(glow)
    approach = ease(time / 1.05)
    settle = ease((time - 1.05) / 0.75)
    nuclei = []
    for group, color in enumerate((lime, violet)):
        side = -1 if group == 0 else 1
        cx = 960 + side * (620 * (1 - approach) + 36 * settle)
        cy = 420 + side * 85 * (1 - approach)
        strength = 1 - settle * 0.88
        glow_draw.ellipse(
            (cx / 4 - 36, cy / 4 - 36, cx / 4 + 36, cy / 4 + 36), fill=tuple(int(c * 0.19 * strength) for c in color)
        )
        for index in range(19):
            z = 1 - 2 * (index + 0.5) / 19
            angle = index * math.pi * (3 - math.sqrt(5)) + side * time * 1.1
            radius = math.sqrt(1 - z * z)
            x = radius * math.cos(angle)
            y = radius * math.sin(angle)
            ry = y * math.cos(0.55) - z * math.sin(0.55)
            rz = y * math.sin(0.55) + z * math.cos(0.55)
            spread = 82 * (1 - 0.4 * settle)
            nuclei.append((rz, cx + x * spread, cy + ry * spread, (22 + rz * 4) * (1 - settle * 0.55), color, strength))
    image = Image.fromarray(
        np.minimum(
            np.asarray(image, dtype=np.uint16)
            + np.asarray(glow.filter(ImageFilter.GaussianBlur(16)).resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)),
            255,
        ).astype(np.uint8)
    )
    layer = Image.new("RGBA", image.size)
    draw = ImageDraw.Draw(layer)
    for side, color in ((-1, lime), (1, violet)):
        points = []
        for index in range(80):
            t = max(0, time - index * 0.006)
            p = ease(t / 1.05)
            points.append((960 + side * (620 * (1 - p)), 420 + side * 85 * (1 - p) + 26 * math.sin(index / 30)))
        if time < 1.45:
            draw.line(points, fill=(*color, round(75 * (1 - ease((time - 1.0) / 0.45)))), width=2)
    for _z, x, y, radius, color, strength in sorted(nuclei):
        alpha = round(255 * strength)
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(*(int(c * 0.36) for c in color), alpha))
        for step in range(12, 0, -1):
            r = radius * step / 13
            light = 0.55 + 0.45 * (1 - step / 13)
            draw.ellipse(
                (x - radius * 0.18 - r, y - radius * 0.22 - r, x - radius * 0.18 + r, y - radius * 0.22 + r),
                fill=(*(int(c * light) for c in color), alpha),
            )
    # Seeded particles follow the same path in every render.
    rng = np.random.default_rng(2718)
    burst = max(0, time - 1.03)
    for index in range(76):
        angle = rng.uniform(0, math.tau)
        speed = rng.uniform(140, 430)
        progress = 1 - math.exp(-burst * 1.9)
        radius = 24 + speed * progress
        x = 960 + math.cos(angle) * radius * 1.6
        y = 420 + math.sin(angle) * radius * 0.65
        alpha = round(160 * ease(burst / 0.18) * (1 - ease(burst / 1.8)))
        color = lime if index % 2 else violet
        dot = 1.5 + index % 3
        draw.ellipse((x - dot, y - dot, x + dot, y + dot), fill=(*color, alpha))
    # Elliptical trails carry the collision into a quieter orbital motion.
    orbit_alpha = round(90 * ease((time - 1.1) / 0.5))
    for index, color in enumerate((lime, violet)):
        points = []
        for sample in range(150):
            angle = sample / 149 * math.tau + time * 0.45 + index * math.pi
            x, y = 200 * math.cos(angle), 58 * math.sin(angle)
            tilt = -0.28 if index else 0.28
            points.append(
                (960 + x * math.cos(tilt) - y * math.sin(tilt), 420 + x * math.sin(tilt) + y * math.cos(tilt))
            )
        draw.line(points, fill=(*color, orbit_alpha), width=2)
        head = points[round((time * 0.35 + index * 0.5) % 1 * 149)]
        draw.ellipse((head[0] - 5, head[1] - 5, head[0] + 5, head[1] + 5), fill=(*color, orbit_alpha * 2))
    title_alpha = ease((time - 1.12) / 0.6)
    title_layer = Image.new("RGBA", image.size)
    title_draw = ImageDraw.Draw(title_layer)
    title_font = ImageFont.truetype(str(bold), 138)
    tracked_text(
        title_draw,
        (960, 615 + (1 - title_alpha) * 22),
        config["branding"]["title"],
        title_font,
        (*foreground, round(255 * title_alpha)),
        8,
    )
    if title_alpha < 1:
        title_layer = title_layer.filter(ImageFilter.GaussianBlur((1 - title_alpha) * 7))
    layer = Image.alpha_composite(layer, title_layer)
    draw = ImageDraw.Draw(layer)
    subtitle_alpha = round(220 * ease((time - 1.65) / 0.45))
    subtitles = config["scenes"][0]["description"]
    for index, value in enumerate(subtitles):
        font = ImageFont.truetype(str(regular), 25 if index == 0 else 20)
        tracked_text(draw, (960, 785 + index * 45), value, font, (*foreground, subtitle_alpha), 2)
    image = Image.alpha_composite(image.convert("RGBA"), layer).convert("RGB")
    # Start on a visible dark image, without a white flash at impact.
    if time < 0.2:
        image = Image.blend(Image.new("RGB", image.size, background), image, ease(time / 0.2))
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--font", type=Path, required=True)
    parser.add_argument("--bold-font", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    match = re.search(r'<script id="film-config"[^>]*>(.*?)</script>', args.html.read_text(), re.DOTALL)
    if not match:
        parser.error("Missing film configuration")
    config = json.loads(match.group(1))
    if args.output.exists():
        parser.error("Output already exists")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        parser.error("FFmpeg is unavailable")
    command = [
        ffmpeg,
        "-v",
        "error",
        "-n",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "1920x1080",
        "-r",
        str(FPS),
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "17",
        "-threads",
        "4",
        "-pix_fmt",
        "yuv420p",
        "-map_metadata",
        "-1",
        str(args.output),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    try:
        for frame in range(round(DURATION * FPS)):
            process.stdin.write(render_frame(frame / FPS, config, args.font, args.bold_font).tobytes())
    finally:
        process.stdin.close()
    if process.wait():
        raise SystemExit("Intro encoding failed")
    print(f"Rendered {round(DURATION * FPS)} intro frames")


if __name__ == "__main__":
    main()
