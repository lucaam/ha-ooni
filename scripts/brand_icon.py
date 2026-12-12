#!/usr/bin/env python3
"""Render the brand icons of the integration (Home Assistant 2026.3+).

custom_components/ooni_connect/brand/icon.png (256x256) and icon@2x.png
(512x512): a pizza oven with its fire and a thermometer, on a dark rounded
panel (a generic drawing, not the logo of Ooni). A light rim keeps it
visible on dark themes.

    python scripts/brand_icon.py

Needs Pillow (installed with Home Assistant: requirements-test.txt).
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "custom_components" / "ooni_connect" / "brand"
SIZES = {"icon.png": 256, "icon@2x.png": 512}
#: Rendered this many times larger, then scaled down (anti-aliasing).
SUPERSAMPLE = 4

PANEL = (28, 28, 30, 255)
RIM = (96, 96, 96, 255)
OVEN = (226, 226, 222, 255)
MOUTH = (40, 26, 20, 255)
FLAME_OUTER = (255, 112, 32, 255)
FLAME_INNER = (255, 206, 84, 255)
THERMOMETER = (245, 245, 245, 255)
MERCURY = (230, 57, 70, 255)


def render(size: int) -> Image.Image:
    """The icon, ``size`` pixels square, transparent around the panel."""
    big = size * SUPERSAMPLE

    def px(fraction: float) -> int:
        return round(big * fraction)

    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = px(0.02)
    rim = max(1, px(0.018))
    box = (margin, margin, big - margin - 1, big - margin - 1)
    draw.rounded_rectangle(box, radius=px(0.16), fill=PANEL, outline=RIM, width=rim)

    # The oven: a dome on a base, with the arched mouth and the fire inside.
    base_top, base_bottom = px(0.74), px(0.80)
    draw.rounded_rectangle(
        (px(0.12), base_top, px(0.72), base_bottom), radius=px(0.02), fill=OVEN
    )
    draw.pieslice(
        (px(0.14), px(0.30), px(0.70), px(0.30) + (base_top - px(0.30)) * 2),
        180,
        360,
        fill=OVEN,
    )
    mouth_top = px(0.52)
    draw.pieslice(
        (px(0.27), mouth_top, px(0.57), mouth_top + (base_top - mouth_top) * 2),
        180,
        360,
        fill=MOUTH,
    )
    draw.polygon(
        [
            (px(0.31), base_top),
            (px(0.35), px(0.62)),
            (px(0.39), px(0.67)),
            (px(0.42), px(0.57)),
            (px(0.46), px(0.66)),
            (px(0.50), px(0.61)),
            (px(0.53), base_top),
        ],
        fill=FLAME_OUTER,
    )
    draw.polygon(
        [
            (px(0.37), base_top),
            (px(0.40), px(0.67)),
            (px(0.42), px(0.63)),
            (px(0.45), px(0.69)),
            (px(0.47), base_top),
        ],
        fill=FLAME_INNER,
    )

    # The thermometer, to the right of the oven.
    stem = (px(0.775), px(0.20), px(0.855), px(0.66))
    draw.rounded_rectangle(stem, radius=px(0.04), fill=THERMOMETER)
    draw.ellipse((px(0.745), px(0.60), px(0.885), px(0.74)), fill=THERMOMETER)
    draw.rounded_rectangle(
        (px(0.80), px(0.34), px(0.83), px(0.66)), radius=px(0.015), fill=MERCURY
    )
    draw.ellipse((px(0.77), px(0.625), px(0.86), px(0.715)), fill=MERCURY)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def png(image: Image.Image) -> bytes:
    """PNG bytes, without metadata."""
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def main(argv: list[str] | None = None) -> int:
    """Write the icons."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.parse_args(argv)
    BRAND.mkdir(parents=True, exist_ok=True)
    for name, size in SIZES.items():
        path = BRAND / name
        path.write_bytes(png(render(size)))
        print(f"wrote {path.relative_to(ROOT)} ({size}x{size})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
