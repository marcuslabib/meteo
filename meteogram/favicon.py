"""The pages' icon: a cloud holding five dots in the colours of the default model families.

It is drawn on a 32-unit canvas whose dots sit on the pixel grid of a 16 px rendering
(3 px wide, 1 px apart), so they stay separate dots at browser-tab size.
"""

from __future__ import annotations

import io
import struct
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from matplotlib.figure import Figure
from matplotlib.patches import Circle, Rectangle

from meteogram.models import PALETTE
from meteogram.theme import INK_SECONDARY

CANVAS = 32
OUTLINE = 2
DOT_RADIUS = 3
# The cloud is the union of four discs (x, y, radius) and a box (left, top, right, bottom).
_CLOUD_DISCS = ((9, 20, 6.5), (25, 20, 6.5), (13, 13.5, 6), (21, 12, 7.5))
_CLOUD_BOX = (9, 13.5, 25, 26.5)
_BLUE, _ORANGE, _AQUA = PALETTE[:3]
_DOTS = ((9, 21, _BLUE), (17, 21, _ORANGE), (25, 21, _AQUA), (13, 13, _AQUA), (21, 13, _BLUE))


@dataclass(frozen=True)
class _Disc:
    x: float
    y: float
    radius: float
    colour: str


@dataclass(frozen=True)
class _Box:
    x: float
    y: float
    width: float
    height: float
    colour: str


def _shapes() -> list[_Disc | _Box]:
    """In painting order: the cloud in the outline colour, a smaller white one, the dots."""
    shapes: list[_Disc | _Box] = []
    left, top, right, bottom = _CLOUD_BOX
    for colour, inset in ((INK_SECONDARY, 0), ("#ffffff", OUTLINE)):
        shapes += [_Disc(x, y, radius - inset, colour) for x, y, radius in _CLOUD_DISCS]
        # Only the box's bottom edge is part of the cloud's edge; the discs cover the others.
        shapes.append(_Box(left, top, right - left, bottom - top - inset, colour))
    return shapes + [_Disc(x, y, DOT_RADIUS, colour) for x, y, colour in _DOTS]


def svg() -> str:
    elements = "".join(
        f'<circle cx="{s.x:g}" cy="{s.y:g}" r="{s.radius:g}" fill="{s.colour}"/>'
        if isinstance(s, _Disc)
        else f'<rect x="{s.x:g}" y="{s.y:g}" width="{s.width:g}" height="{s.height:g}"'
        f' fill="{s.colour}"/>'
        for s in _shapes()
    )
    box = f"0 0 {CANVAS} {CANVAS}"
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">{elements}</svg>\n'


def png(size: int, background: str | None = None, margin: float = 0) -> bytes:
    """A ``size`` px square; transparent without ``background``.

    ``margin`` is the empty space around the canvas, in canvas units.
    """
    fig = Figure(figsize=(1, 1), dpi=size, facecolor=background or "none")
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_axis_off()
    ax.set_xlim(-margin, CANVAS + margin)
    ax.set_ylim(CANVAS + margin, -margin)
    for s in _shapes():
        if isinstance(s, _Disc):
            patch = Circle((s.x, s.y), s.radius, facecolor=s.colour, linewidth=0)
        else:
            patch = Rectangle((s.x, s.y), s.width, s.height, facecolor=s.colour, linewidth=0)
        ax.add_patch(patch)
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png")
    return buffer.getvalue()


def ico(size: int = 32) -> bytes:
    """An .ico file holding one PNG, for clients that only ask for ``/favicon.ico``."""
    image = png(size)
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(image), len(header) + 16)
    return header + entry + image


# The size on the .ico keeps Chrome from preferring it to the SVG.
FILE_LINKS = """<link rel="icon" href="favicon.ico" sizes="32x32">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="apple-touch-icon.png">"""
"""For pages that have the files of ``write_icons`` next to them."""

INLINE_LINK = f'<link rel="icon" href="data:image/svg+xml,{quote(svg().strip())}">'
"""For a page that must work as a single file."""


def write_icons(out: Path) -> None:
    (out / "favicon.svg").write_text(svg(), encoding="utf-8")
    (out / "favicon.ico").write_bytes(ico())
    # iOS paints a transparent home-screen icon black and rounds its corners.
    (out / "apple-touch-icon.png").write_bytes(png(180, background="#ffffff", margin=5))
