import io
import struct
from urllib.parse import unquote
from xml.etree import ElementTree

import numpy as np
import pytest
from matplotlib.colors import to_rgb
from matplotlib.image import imread

from meteogram import favicon
from meteogram.models import PALETTE

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SVG = "{http://www.w3.org/2000/svg}"


def elements(tag: str) -> list[ElementTree.Element]:
    return list(ElementTree.fromstring(favicon.svg()).iter(SVG + tag))


def test_svg_is_a_square_cloud_of_dots_in_the_default_family_colours_with_blue_rain():
    assert ElementTree.fromstring(favicon.svg()).get("viewBox") == "0 0 32 32"
    dot_colours = [dot.get("fill") for dot in elements("circle")]
    assert set(dot_colours) == set(PALETTE[:3])
    counts = [dot_colours.count(colour) for colour in PALETTE[:3]]
    assert max(counts) - min(counts) <= 1
    assert [line.get("stroke") for line in elements("line")] == [PALETTE[0]] * 3
    assert max(float(dot.get("cy")) for dot in elements("circle")) < min(
        float(line.get("y1")) for line in elements("line")
    )


def test_svg_blurs_everything_it_draws_in_srgb():
    (blur,) = elements("filter")
    assert blur.get("color-interpolation-filters") == "sRGB"
    assert float(blur.find(SVG + "feGaussianBlur").get("stdDeviation")) == favicon.BLUR
    (group,) = elements("g")
    assert group.get("filter") == f"url(#{blur.get('id')})"
    assert len(group) == len(elements("circle")) + len(elements("line"))


@pytest.mark.parametrize("size", [32, 256])
def test_png_has_each_dot_of_the_svg_in_its_colour(size):
    image = imread(io.BytesIO(favicon.png(size)))
    palette = np.array([to_rgb(colour) for colour in PALETTE[:3]])
    for dot in elements("circle"):
        column, row = (int(float(dot.get(key)) * size / 32) for key in ("cx", "cy"))
        red_green_blue, opacity = image[row, column, :3], image[row, column, 3]
        nearest = np.abs(palette - red_green_blue).sum(axis=1).argmin()
        assert PALETTE[nearest] == dot.get("fill")
        assert opacity > 0.9


def test_png_has_the_asked_size_and_is_transparent_unless_given_a_background():
    data = favicon.png(48)
    assert data.startswith(PNG_SIGNATURE)
    assert struct.unpack(">II", data[16:24]) == (48, 48)
    assert imread(io.BytesIO(data))[0, 0, 3] == 0
    on_white = imread(io.BytesIO(favicon.png(48, background="#ffffff", margin=4)))
    assert on_white[0, 0].tolist() == [1, 1, 1, 1]
    assert on_white[..., 3].min() == 1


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


@pytest.mark.parametrize("links", [favicon.FILE_LINKS, favicon.INLINE_LINK])
def test_links_are_well_formed_xml_for_a_chart_svg(links):
    assert {link.tag for link in ElementTree.fromstring(f"<head>{links}</head>")} == {"link"}


def test_write_icons_writes_every_file_the_links_name(tmp_path):
    favicon.write_icons(tmp_path)
    names = {path.name for path in tmp_path.iterdir()}
    assert names == {"favicon.ico", "favicon.svg", "apple-touch-icon.png"}
    assert all(f'href="{name}"' in favicon.FILE_LINKS for name in names)
    touch = (tmp_path / "apple-touch-icon.png").read_bytes()
    assert struct.unpack(">II", touch[16:24]) == (180, 180)
