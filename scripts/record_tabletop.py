"""Record the level 4 tabletop viewer (``results/view3d/index.html``) as an H.264 MP4 for the jury.

The script drives the generated page in headless Chromium with software WebGL (SwiftShader): it orbits the model,
switches the dose, isoline and nuclide layers and raises the vertical exaggeration. Every video frame is a page
screenshot piped to ``ffmpeg``, so the result does not depend on how fast the machine renders. Usage::

    python -m hotspots --steps view3d
    python -m playwright install chromium
    python -m scripts.record_tabletop --html results/view3d/index.html --out results/tabletop.mp4

Requirements: Playwright from ``requirements-dev.txt``, its Chromium build, ``ffmpeg`` on ``PATH`` and network
access to the pinned Three.js CDN that the viewer loads.
"""

from __future__ import annotations

import argparse
import io
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

CHROMIUM_ARGS = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
MIN_CANVAS_BRIGHTNESS = 20  # mean 0-255 luma; a failed WebGL context renders the dark page background only

OVERLAY_JS = """
() => {
  const style = document.createElement("style");
  style.textContent = `
    #rec-caption { position:fixed;left:calc(50% + 170px);top:20px;transform:translateX(-50%);max-width:52%;
      padding:12px 20px;border-radius:16px;background:#122239ed;border:1px solid #38506b;color:#ecf4ff;
      font:600 19px/1.35 system-ui,sans-serif;text-align:center;pointer-events:none;z-index:10 }
    #rec-caption:empty { display:none }
    #rec-cursor { position:fixed;left:0;top:0;width:22px;height:22px;margin:-3px 0 0 -3px;pointer-events:none;
      z-index:11;transition:none }`;
  document.head.append(style);
  const caption = document.createElement("div");
  caption.id = "rec-caption";
  const cursor = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  cursor.id = "rec-cursor";
  cursor.setAttribute("viewBox", "0 0 22 22");
  cursor.innerHTML = '<path d="M3 3 L3 19 L8 14 L12 21 L15 19.5 L11 13 L18 13 Z" '
    + 'fill="#fff" stroke="#000" stroke-width="1.5"/>';
  document.body.append(caption, cursor);
}
"""


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    width: float
    height: float

    @property
    def centre(self) -> tuple[float, float]:
        return self.x + self.width / 2, self.y + self.height / 2


def ffmpeg_command(out: Path, fps: int, crf: int) -> list[str]:
    """Return the ffmpeg command that encodes JPEG frames from stdin to a web-friendly H.264 MP4."""
    return [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "image2pipe",
        "-framerate",
        str(fps),
        "-c:v",
        "mjpeg",
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-vf",
        "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-movflags",
        "+faststart",
        str(out),
    ]


def slider_x(value: float, minimum: float, maximum: float, box: Box, thumb_px: float = 16) -> float:
    """Return the horizontal page coordinate of a range input thumb at ``value``."""
    if maximum <= minimum:
        raise ValueError("slider maximum must exceed minimum")
    fraction = min(1.0, max(0.0, (value - minimum) / (maximum - minimum)))
    return box.x + thumb_px / 2 + fraction * (box.width - thumb_px)


def ease(fraction: float) -> float:
    """Smoothstep easing for camera and cursor moves."""
    fraction = min(1.0, max(0.0, fraction))
    return fraction * fraction * (3 - 2 * fraction)


def mean_luma(jpeg: bytes, box: Box) -> float:
    """Mean brightness (0-255) of ``box`` in a JPEG screenshot."""
    from PIL import Image

    with Image.open(io.BytesIO(jpeg)) as image:
        crop = image.convert("L").crop((int(box.x), int(box.y), int(box.x + box.width), int(box.y + box.height)))
        histogram = crop.histogram()
    pixels = sum(histogram)
    return sum(level * count for level, count in enumerate(histogram)) / pixels if pixels else 0.0


class Recorder:
    """Drive the page and stream every captured frame to ffmpeg."""

    def __init__(self, page, encoder: subprocess.Popen, fps: int, canvas: Box) -> None:
        self.page = page
        self.encoder = encoder
        self.fps = fps
        self.canvas = canvas
        self.cursor = canvas.centre
        self.frames = 0
        self.last = b""

    def frame(self) -> bytes:
        self.last = self.page.screenshot(type="jpeg", quality=92)
        self.encoder.stdin.write(self.last)
        self._count()
        return self.last

    def _count(self) -> None:
        self.frames += 1
        if self.frames % (10 * self.fps) == 0:
            print(f"recorded {self.frames / self.fps:.0f} s", file=sys.stderr, flush=True)

    def hold(self, seconds: float) -> None:
        """Repeat the current frame; the scene is static while nothing moves."""
        self.frame()
        for _ in range(max(0, round(seconds * self.fps) - 1)):
            self.encoder.stdin.write(self.last)
            self._count()

    def caption(self, text: str) -> None:
        self.page.evaluate("text => { document.getElementById('rec-caption').textContent = text; }", text)

    def _place_cursor(self, x: float, y: float) -> None:
        self.cursor = (x, y)
        self.page.evaluate(
            "([x, y]) => { const c = document.getElementById('rec-cursor'); c.style.left = `${x}px`; "
            "c.style.top = `${y}px`; }",
            [x, y],
        )
        self.page.mouse.move(x, y)

    def move(self, x: float, y: float, seconds: float) -> None:
        """Move the pointer to ``(x, y)``; with a pressed button this drags the camera or a slider."""
        start = self.cursor
        steps = max(1, round(seconds * self.fps))
        for step in range(1, steps + 1):
            fraction = ease(step / steps)
            self._place_cursor(start[0] + (x - start[0]) * fraction, start[1] + (y - start[1]) * fraction)
            self.frame()

    def drag(self, points: list[tuple[float, float]], seconds_per_leg: float) -> None:
        self.move(*points[0], 0.4)
        self.page.mouse.down()
        for point in points[1:]:
            self.move(*point, seconds_per_leg)
        self.page.mouse.up()

    def box(self, selector: str) -> Box:
        locator = self.page.locator(selector)
        locator.scroll_into_view_if_needed()
        found = locator.bounding_box()
        if found is None:
            raise RuntimeError(f"element {selector!r} is not visible")
        return Box(found["x"], found["y"], found["width"], found["height"])

    def click(self, selector: str, settle: float = 0.3) -> None:
        self.move(*self.box(selector).centre, 0.6)
        self.page.mouse.click(*self.cursor)
        self.hold(settle)

    def set_slider(self, selector: str, value: float, seconds: float) -> None:
        attributes = self.page.eval_on_selector(selector, "e => [Number(e.min), Number(e.max), Number(e.value)]")
        minimum, maximum, current = attributes
        box = self.box(selector)
        y = box.centre[1]
        self.move(slider_x(current, minimum, maximum, box), y, 0.6)
        self.page.mouse.down()
        self.move(slider_x(value, minimum, maximum, box), y, seconds)
        self.page.mouse.up()
        self.hold(0.2)

    def wheel(self, delta_y: float, seconds: float) -> None:
        steps = max(1, round(seconds * self.fps))
        for _ in range(steps):
            self.page.mouse.wheel(0, delta_y / steps)
            self.frame()


def layer_selector(index: int) -> str:
    return f"#layers label:nth-of-type({index + 1}) input"


def storyboard(rec: Recorder, layer_names: list[str]) -> None:
    """The recorded sequence: about 50 seconds at the default settings."""
    c = rec.canvas
    left, right = c.x + c.width * 0.2, c.x + c.width * 0.8
    middle_y = c.y + c.height * 0.55
    index = {name: number for number, name in enumerate(layer_names)}

    rec.caption("Tabletop model of the survey: DMR5G terrain and ČÚZK orthophoto with dose rate isolines")
    rec.hold(2.5)
    rec.caption("Drag to orbit the model")
    rec.drag([(left, middle_y), (right, middle_y - 40), (left + c.width * 0.3, middle_y)], 3.0)
    rec.caption("Scroll to zoom in")
    rec.move(c.x + c.width * 0.55, c.y + c.height * 0.5, 0.5)
    rec.wheel(-350, 1.5)

    if "Dose rate" in index:
        rec.caption("Dose rate layer in µSv/h with the configured isolines")
        rec.click(layer_selector(index["Dose rate"]))
        rec.hold(2.5)
    rec.caption("Isolines off and on again")
    rec.click("#isolines")
    rec.hold(1.2)
    rec.click("#isolines")
    rec.hold(1.0)
    if "Dose rate" in index:
        rec.click(layer_selector(index["Dose rate"]))

    for name in layer_names:
        if name == "Dose rate":
            continue
        rec.caption(f"{name} map: net counts per second in its photopeak window")
        rec.click(layer_selector(index[name]))
        rec.hold(2.0)
        rec.click(layer_selector(index[name]), settle=0.1)

    rec.caption("Raise the overlay opacity")
    rec.click(layer_selector(index.get("Dose rate", 0)))
    rec.set_slider("#opacity", 0.9, 1.2)
    rec.hold(0.8)

    rec.caption("Tilt the view, then raise the vertical exaggeration from 1× to 10×")
    rec.drag([(c.x + c.width * 0.6, middle_y), (c.x + c.width * 0.6, middle_y - 80)], 1.5)
    rec.set_slider("#exaggeration", 10, 3.0)
    rec.hold(1.0)
    rec.caption("Orbit around the exaggerated terrain")
    rec.drag([(right, middle_y), (left, middle_y - 30)], 4.0)
    rec.caption("Show the measurement points")
    rec.click("#points")
    rec.hold(2.0)
    rec.click("#points")

    rec.caption("Reset the camera")
    rec.set_slider("#exaggeration", 1, 1.2)
    rec.click("#reset")
    rec.caption("")
    rec.hold(2.0)


def record(html: Path, out: Path, width: int, height: int, fps: int, crf: int) -> int:
    from playwright.sync_api import sync_playwright

    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg was not found on PATH")
    out.parent.mkdir(parents=True, exist_ok=True)
    encoder = subprocess.Popen(ffmpeg_command(out, fps, crf), stdin=subprocess.PIPE)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chromium", args=CHROMIUM_ARGS)
            try:
                page = browser.new_page(viewport={"width": width, "height": height})
                page.goto(html.resolve().as_uri())
                page.wait_for_function("window.hotspotsViewer !== undefined", timeout=60_000)
                error = page.text_content("#error")
                if error:
                    raise RuntimeError(f"viewer reported an error: {error}")
                page.wait_for_timeout(1500)  # let the embedded textures decode
                page.evaluate(OVERLAY_JS)
                layers = page.eval_on_selector_all(
                    "#layers label", "labels => labels.map(l => l.textContent.trim().split(' (')[0])"
                )
                canvas_box = page.locator("canvas").bounding_box()
                aside_box = page.locator("aside").bounding_box()
                left = aside_box["x"] + aside_box["width"]
                canvas = Box(left, canvas_box["y"], canvas_box["width"] - left, canvas_box["height"])
                rec = Recorder(page, encoder, fps, canvas)
                brightness = mean_luma(rec.frame(), canvas)
                if brightness < MIN_CANVAS_BRIGHTNESS:
                    raise RuntimeError(f"the WebGL canvas looks black (mean luma {brightness:.1f}); check the flags")
                storyboard(rec, layers)
                frames = rec.frames
            finally:
                browser.close()
    finally:
        encoder.stdin.close()
        code = encoder.wait()
    if code != 0:
        raise RuntimeError(f"ffmpeg failed with exit code {code}")
    return frames


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--html", type=Path, default=Path("results/view3d/index.html"), help="generated viewer")
    parser.add_argument("--out", type=Path, default=Path("results/tabletop.mp4"), help="output MP4")
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--fps", type=int, default=25)
    parser.add_argument("--crf", type=int, default=28, help="x264 quality; higher means smaller files")
    args = parser.parse_args(argv)
    if not args.html.is_file():
        parser.error(f"{args.html} does not exist; run `python -m hotspots --steps view3d` first")
    frames = record(args.html, args.out, args.width, args.height, args.fps, args.crf)
    print(f"wrote {args.out}: {frames} frames, {frames / args.fps:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
