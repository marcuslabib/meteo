import io
import struct
from urllib.parse import unquote
from xml.etree import ElementTree

from matplotlib.image import imread

from meteogram import favicon
from meteogram.models import PALETTE

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def dots() -> list[tuple[float, float, float, str]]:
    root = ElementTree.fromstring(favicon.svg())
    return [
        (float(el.get("cx")), float(el.get("cy")), float(el.get("r")), el.get("fill"))
        for el in root
        if el.tag.endswith("circle") and el.get("fill") in PALETTE
    ]


def test_svg_is_a_square_with_five_dots_in_the_default_family_colours():
    root = ElementTree.fromstring(favicon.svg())
    assert root.get("viewBox") == "0 0 32 32"
    assert len(dots()) == 5
    assert {colour for *_, colour in dots()} == set(PALETTE[:3])


def test_dots_cover_whole_pixels_at_16_px_and_do_not_touch():
    scaled = [(x / 2, y / 2, radius / 2) for x, y, radius, _ in dots()]
    for x, y, radius in scaled:
        edges = (x - radius, x + radius, y - radius, y + radius)
        assert all(edge.is_integer() for edge in edges)
    for i, (x, y, radius) in enumerate(scaled):
        for other_x, other_y, _ in scaled[i + 1 :]:
            assert max(abs(x - other_x), abs(y - other_y)) >= 2 * radius + 1


def test_png_has_the_asked_size_and_is_transparent_unless_given_a_background():
    data = favicon.png(48)
    assert data.startswith(PNG_SIGNATURE)
    assert struct.unpack(">II", data[16:24]) == (48, 48)
    assert imread(io.BytesIO(data))[0, 0, 3] == 0
    corner = imread(io.BytesIO(favicon.png(48, background="#ffffff", margin=4)))[0, 0]
    assert corner.tolist() == [1, 1, 1, 1]


def test_ico_holds_one_32_px_png():
    data = favicon.ico()
    assert struct.unpack("<HHH", data[:6]) == (0, 1, 1)
    width, height, _, _, _, _, size, offset = struct.unpack("<BBBBHHII", data[6:22])
    assert (width, height) == (32, 32)
    assert data[offset:].startswith(PNG_SIGNATURE)
    assert len(data) == offset + size


def test_inline_link_carries_the_svg():
    href = favicon.INLINE_LINK.split('href="')[1].split('"')[0]
    assert unquote(href) == "data:image/svg+xml," + favicon.svg().strip()


def test_write_icons_writes_every_file_the_links_name(tmp_path):
    favicon.write_icons(tmp_path)
    names = {path.name for path in tmp_path.iterdir()}
    assert names == {"favicon.ico", "favicon.svg", "apple-touch-icon.png"}
    assert all(f'href="{name}"' in favicon.FILE_LINKS for name in names)
    touch = (tmp_path / "apple-touch-icon.png").read_bytes()
    assert struct.unpack(">II", touch[16:24]) == (180, 180)
