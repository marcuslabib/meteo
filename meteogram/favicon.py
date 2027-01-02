"""The pages' icon: a cloud of blurred dots in the default model colours, with rain below.

Sharp dots this small would blur at browser-tab size anyway, and differently in every
renderer. The icon therefore blurs them itself, by about one pixel of a 16 px rendering,
so that it looks the same at every size.
"""

from __future__ import annotations

import io
import math
import struct
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import numpy as np
from matplotlib.colors import to_rgb
from matplotlib.image import imsave

from meteogram.models import PALETTE

CANVAS = 32
DOT_SPACING = 3
DOT_RADIUS = 1.35
BLUR = 0.9
"""Standard deviation of the Gaussian blur, in canvas units."""
OPACITY_GAIN = 1.5
"""Blurring thins the dots out; this factor on the opacity, capped at 1, fills them again."""

# One letter per dot (blue, orange, aqua) on a hexagonal grid: a character is half a dot
# spacing wide, and every other row starts half a spacing further right.
_CLOUD = (
    ". . . . . b a . .",
    " . o b . o b o . .",
    ". a a o b a a b .",
    " . b o a b o o a .",
    "b o a b o a a b o",
    " a b a o b b o a .",
    "b o o b a o a b o",
)
_CLOUD_LEFT, _CLOUD_TOP = 4, 3.2
_COLOURS = dict(zip("boa", PALETTE, strict=False))
_RAIN_WIDTH = 2.2
_RAIN = (((10.5, 22.4), (7.5, 29.6)), ((17.5, 22.4), (14.5, 29.6)), ((24.5, 22.4), (21.5, 29.6)))


@dataclass(frozen=True)
class _Stroke:
    """A line with round ends; a dot is one without length."""

    start: tuple[float, float]
    end: tuple[float, float]
    width: float
    colour: str


def _strokes() -> list[_Stroke]:
    row_height = DOT_SPACING * math.sin(math.radians(60))
    dots = [
        (_CLOUD_LEFT + column * DOT_SPACING / 2, _CLOUD_TOP + row * row_height, _COLOURS[letter])
        for row, letters in enumerate(_CLOUD)
        for column, letter in enumerate(letters)
        if letter in _COLOURS
    ]
    strokes = [_Stroke((x, y), (x, y), 2 * DOT_RADIUS, colour) for x, y, colour in dots]
    return strokes + [_Stroke(start, end, _RAIN_WIDTH, PALETTE[0]) for start, end in _RAIN]


def svg() -> str:
    elements = "".join(
        f'<circle cx="{s.start[0]:.4g}" cy="{s.start[1]:.4g}" r="{s.width / 2:g}"'
        f' fill="{s.colour}"/>'
        if s.start == s.end
        else f'<line x1="{s.start[0]:g}" y1="{s.start[1]:g}" x2="{s.end[0]:g}" y2="{s.end[1]:g}"'
        f' stroke="{s.colour}" stroke-width="{s.width:g}" stroke-linecap="round"/>'
        for s in _strokes()
    )
    # Filters work in linear RGB unless told otherwise; png() blurs the sRGB values.
    blur = (
        f'<filter id="blur" filterUnits="userSpaceOnUse" x="0" y="0" width="{CANVAS}"'
        f' height="{CANVAS}" color-interpolation-filters="sRGB">'
        f'<feGaussianBlur stdDeviation="{BLUR:g}"/><feComponentTransfer>'
        f'<feFuncA type="linear" slope="{OPACITY_GAIN:g}"/></feComponentTransfer></filter>'
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CANVAS} {CANVAS}">{blur}'
        f'<g filter="url(#blur)">{elements}</g></svg>\n'
    )


def png(size: int, background: str | None = None, margin: float = 0) -> bytes:
    """A ``size`` px square, drawn like the SVG; transparent without ``background``.

    ``margin`` is the empty space around the canvas, in canvas units.
    """
    # As a browser does it: draw the shapes into pixels, then filter the pixels. Small
    # sizes are drawn finer and averaged, since a dot is smaller than one of their pixels.
    fine = max(1, round(128 / size))
    unit = (CANVAS + 2 * margin) / (size * fine)
    centres = (np.arange(size * fine) + 0.5) * unit - margin
    x, y = np.meshgrid(centres, centres)
    image = np.zeros((size * fine, size * fine, 4))
    for s in _strokes():
        (x1, y1), (x2, y2) = s.start, s.end
        dx, dy = x2 - x1, y2 - y1
        along = ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)
        along = np.clip(along, 0, 1)
        distance = np.hypot(x - x1 - along * dx, y - y1 - along * dy)
        coverage = np.clip(0.5 + (s.width / 2 - distance) / unit, 0, 1)
        image += coverage[..., np.newaxis] * (*to_rgb(s.colour), 1)

    image = image.reshape(size, fine, size, fine, 4).mean(axis=(1, 3))
    image = _blur(image, BLUR / (unit * fine))
    image *= np.minimum(OPACITY_GAIN, 1 / np.maximum(image[..., 3:], 1e-9))
    alpha = image[..., 3:]
    if background is None:
        colour = np.divide(image[..., :3], alpha, out=np.zeros((size, size, 3)), where=alpha > 0)
    else:
        colour, alpha = image[..., :3] + (1 - alpha) * to_rgb(background), np.ones_like(alpha)
    pixels = np.round(255 * np.clip(np.concatenate([colour, alpha], axis=2), 0, 1))
    buffer = io.BytesIO()
    imsave(buffer, pixels.astype(np.uint8), format="png")
    return buffer.getvalue()


def _blur(image: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur of an image whose colours are multiplied by their opacity."""
    reach = math.ceil(3 * sigma)
    kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    for axis in (0, 1):
        image = np.apply_along_axis(np.convolve, axis, image, kernel, mode="same")
    return image


def ico(size: int = 32) -> bytes:
    """An .ico file holding one PNG, for clients that only ask for ``/favicon.ico``."""
    image = png(size)
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(image), len(header) + 16)
    return header + entry + image


# The size on the .ico keeps Chrome from preferring it to the SVG.
FILE_LINKS = """<link rel="icon" href="favicon.ico" sizes="32x32"/>
<link rel="icon" href="favicon.svg" type="image/svg+xml"/>
<link rel="apple-touch-icon" href="apple-touch-icon.png"/>"""
"""For pages and charts that have the files of ``write_icons`` next to them.

Like ``INLINE_LINK``, the links are closed: a chart SVG takes them too, and is XML.
"""

INLINE_LINK = f'<link rel="icon" href="data:image/svg+xml,{quote(svg().strip())}"/>'
"""For a page or chart that must work as a single file."""


def write_icons(out: Path) -> None:
    (out / "favicon.svg").write_text(svg(), encoding="utf-8")
    (out / "favicon.ico").write_bytes(ico())
    # iOS paints a transparent home-screen icon black and rounds its corners.
    (out / "apple-touch-icon.png").write_bytes(png(180, background="#ffffff", margin=5))
