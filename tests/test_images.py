import pytest
from PIL import Image

from monetlib.images import crop, fit, load, pad, save_png, shrink, shrink_pixels, unpad


def test_load_turns_phone_photo_upright(tmp_path):
    img = Image.new("RGB", (40, 20), "red")
    exif = Image.Exif()
    exif[0x0112] = 6
    img.save(tmp_path / "phone.jpg", exif=exif)
    assert load(tmp_path / "phone.jpg").size == (20, 40)


def test_load_puts_transparency_on_white(tmp_path):
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(tmp_path / "clear.png")
    assert load(tmp_path / "clear.png").getpixel((0, 0)) == (255, 255, 255)


def test_load_puts_transparent_palette_on_white(tmp_path):
    img = Image.new("P", (10, 10), 0)
    img.putpalette([0, 0, 0, 255, 0, 0])
    img.save(tmp_path / "palette.png", transparency=0)
    assert load(tmp_path / "palette.png").getpixel((0, 0)) == (255, 255, 255)


def test_umlauts_and_spaces_in_path(tmp_path, house):
    p = tmp_path / "Büro Süd" / "Ansicht 1.png"
    p.parent.mkdir()
    save_png(house(), p)
    assert load(p).size == (800, 600)
    assert [f.name for f in p.parent.iterdir()] == ["Ansicht 1.png"]


def test_fit_keeps_supported_ratio():
    f = fit((1500, 2000))
    assert f.ratio == "3:4" and f.size == (1500, 2000)


def test_fit_pads_when_more_than_one_percent_off(house):
    f = fit((1000, 700))
    assert f.ratio == "3:2" and f.size == (1050, 700)
    assert unpad(pad(house((1000, 700)), f).resize((2496, 1664)), f).size == (2377, 1664)


def test_fit_pads_top_and_bottom_too():
    f = fit((700, 1000))
    assert f.ratio == "2:3" and f.size == (700, 1050)


def test_padding_repeats_the_edge():
    img = Image.new("RGB", (1000, 700), (10, 20, 30))
    assert pad(img, fit(img.size)).getpixel((0, 350)) == (10, 20, 30)


def test_shrink_never_enlarges(house):
    assert shrink(house((800, 600)), 2048).size == (800, 600)
    assert shrink(house((4000, 3000)), 2048).size == (2048, 1536)


def test_shrink_pixels(house):
    w, h = shrink_pixels(house((4000, 3000)), 2048 * 2048).size
    assert w * h <= 2048 * 2048 and w / h == pytest.approx(4 / 3, abs=0.01)
    assert shrink_pixels(house((800, 600)), 2048 * 2048).size == (800, 600)


def test_crop_uses_fractions(house):
    assert crop(house((1000, 1000)), (0.1, 0.5, 0.4, 0.2)).size == (400, 200)
