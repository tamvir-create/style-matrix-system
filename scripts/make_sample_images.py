"""Generate the demo style images in data/sample_assets/ (run once; the output ships in the project)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "data" / "sample_assets"
SIZE = 600


def gradient(c1, c2):
    img = Image.new("RGB", (SIZE, SIZE))
    px = img.load()
    for y in range(SIZE):
        for x in range(SIZE):
            t = (x + y) / (2 * SIZE)
            px[x, y] = tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))
    return img


def tee(d, c, long_sleeve=False, collar=None, hood=False):
    body = [(190, 150), (250, 130), (350, 130), (410, 150), (480, 210), (440, 255), (405, 235),
            (405, 470), (195, 470), (195, 235), (160, 255), (120, 210)]
    if long_sleeve:
        body = [(190, 150), (250, 130), (350, 130), (410, 150), (500, 330), (455, 350), (405, 250),
                (405, 470), (195, 470), (195, 250), (145, 350), (100, 330)]
    d.polygon(body, fill=c)
    if hood:
        d.ellipse((235, 90, 365, 190), fill=tuple(max(0, v - 25) for v in c))
        d.ellipse((265, 120, 335, 190), fill=(20, 16, 50))
        d.rounded_rectangle((250, 360, 350, 430), 18, fill=tuple(max(0, v - 30) for v in c))
    elif collar:
        d.polygon([(250, 130), (300, 175), (350, 130), (335, 118), (300, 150), (265, 118)], fill=collar)
        d.rectangle((292, 150, 308, 215), fill=collar)
    else:
        d.pieslice((255, 100, 345, 190), 0, 180, fill=(20, 16, 50))


def pants(d, c, short=False):
    bottom = 330 if short else 500
    d.polygon([(205, 110), (395, 110), (415, bottom), (320, bottom), (300, 220), (280, bottom), (185, bottom)], fill=c)
    d.rectangle((205, 110, 395, 142), fill=tuple(max(0, v - 30) for v in c))
    d.line((300, 142, 300, 220), fill=tuple(max(0, v - 45) for v in c), width=4)


def jacket(d, c):
    d.polygon([(185, 140), (255, 118), (345, 118), (415, 140), (495, 360), (445, 380), (405, 270),
               (405, 480), (195, 480), (195, 270), (155, 380), (105, 360)], fill=c)
    d.rectangle((292, 118, 308, 480), fill=(236, 220, 255))
    d.rectangle((255, 108, 345, 135), fill=tuple(max(0, v - 30) for v in c))


def make(name, painter, c1, c2, garment):
    img = gradient(c1, c2).convert("RGBA")
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    painter(ImageDraw.Draw(shadow), (0, 0, 0, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    img.alpha_composite(shadow, (10, 16))
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    painter(ImageDraw.Draw(layer), garment)
    img.alpha_composite(layer)
    img.convert("RGB").resize((420, 420), Image.LANCZOS).save(OUT / f"{name}.png", optimize=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    make("polo-2041", lambda d, c: tee(d, c, collar=(240, 240, 255) if c[3:] != (120,) else c), (40, 20, 110), (150, 40, 150), (170, 120, 245, 255))
    make("tee-1187", lambda d, c: tee(d, c), (30, 24, 100), (120, 36, 140), (232, 100, 190, 255))
    make("hood-3302", lambda d, c: tee(d, c, long_sleeve=True, hood=True), (50, 20, 100), (170, 40, 130), (120, 80, 220, 255))
    make("jog-5510", lambda d, c: pants(d, c), (24, 30, 90), (90, 40, 150), (190, 140, 250, 255))
    make("dnm-7720", lambda d, c: pants(d, c), (30, 20, 80), (110, 30, 120), (95, 90, 200, 255))
    make("shrt-4408", lambda d, c: pants(d, c, short=True), (60, 24, 100), (160, 40, 120), (240, 110, 180, 255))
    make("jkt-9015", lambda d, c: jacket(d, c), (24, 24, 84), (100, 36, 140), (150, 100, 235, 255))
    print("Sample images written to", OUT)


if __name__ == "__main__":
    main()
