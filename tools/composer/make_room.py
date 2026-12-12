"""
Draws the fix format's set (2026-12-12): a calm office interview room, 1080x1920, for compose's [background] image.
Plain shapes on purpose: the characters, captions and stamps carry the reel; the set only says "interview room" at a
glance and stays quiet behind the text (the top 600 px hold the hook card, the middle the stamps and captions).

    python tools/composer/make_room.py            # writes public/backgrounds/interview-room.png
"""

from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
OUT = Path(__file__).resolve().parents[2] / "public" / "backgrounds" / "interview-room.png"


def vgrad(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], top: tuple, bottom: tuple) -> None:
    x0, y0, x1, y1 = box
    for y in range(y0, y1):
        f = (y - y0) / max(1, y1 - y0 - 1)
        draw.line([(x0, y), (x1, y)], fill=tuple(round(a + (b - a) * f) for a, b in zip(top, bottom)))


def main() -> None:
    rng = random.Random(7)
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    vgrad(d, (0, 0, W, 1380), (118, 142, 164), (98, 122, 146))           # dusty blue wall: white captions read on it
    vgrad(d, (0, 1380, W, H), (64, 84, 104), (50, 66, 84))               # darker lower panel
    d.rectangle([0, 1372, W, 1388], fill=(250, 246, 238))                 # chair rail
    for x in range(60, W, 240):                                           # panel lines
        d.rectangle([x, 1420, x + 180, 1880], outline=(74, 96, 118), width=4)

    # window, upper right: sky and a soft skyline
    wx0, wy0, wx1, wy1 = 600, 640, 1010, 1150
    d.rectangle([wx0 - 18, wy0 - 18, wx1 + 18, wy1 + 18], fill=(250, 248, 243))
    vgrad(d, (wx0, wy0, wx1, wy1), (150, 200, 236), (214, 234, 246))
    x = wx0
    while x < wx1:
        bw, bh = rng.randint(40, 90), rng.randint(90, 300)
        d.rectangle([x, wy1 - bh, min(wx1, x + bw), wy1], fill=(170, 186, 204))
        for yy in range(wy1 - bh + 14, wy1 - 10, 26):
            for xx in range(x + 10, min(wx1, x + bw) - 8, 18):
                d.rectangle([xx, yy, xx + 7, yy + 10], fill=(214, 224, 236))
        x += bw + rng.randint(4, 14)
    d.rectangle([(wx0 + wx1) // 2 - 6, wy0, (wx0 + wx1) // 2 + 6, wy1], fill=(250, 248, 243))
    d.rectangle([wx0, (wy0 + wy1) // 2 - 6, wx1, (wy0 + wy1) // 2 + 6], fill=(250, 248, 243))

    # framed certificates, upper left
    for fx, fy in ((90, 660), (300, 700)):
        d.rectangle([fx, fy, fx + 170, fy + 220], fill=(120, 84, 52))
        d.rectangle([fx + 14, fy + 14, fx + 156, fy + 206], fill=(252, 250, 244))
        for k in range(5):
            d.rectangle([fx + 34, fy + 50 + k * 26, fx + 136 - (k % 2) * 30, fy + 58 + k * 26], fill=(200, 192, 178))
        d.ellipse([fx + 66, fy + 170, fx + 104, fy + 196], fill=(214, 168, 70))

    # wall clock between them and the window
    cx, cy, r = 470, 1040, 62
    d.ellipse([cx - r - 8, cy - r - 8, cx + r + 8, cy + r + 8], fill=(60, 60, 64))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(252, 252, 250))
    d.line([(cx, cy), (cx, cy - 44)], fill=(40, 40, 44), width=7)
    d.line([(cx, cy), (cx + 32, cy + 10)], fill=(40, 40, 44), width=6)

    # desk behind the characters, and a plant on the left
    d.rectangle([0, 1500, W, 1540], fill=(150, 104, 66))
    d.rectangle([0, 1540, W, H], fill=(124, 84, 52))
    d.rectangle([60, 1400, 180, 1500], fill=(196, 110, 70))
    for k in range(9):
        a = -70 + k * 17
        d.ellipse([90 + a, 1240 + abs(a), 160 + a, 1400], fill=(64, 140, 84) if k % 2 else (82, 160, 98))
    d.rectangle([840, 1440, 990, 1500], fill=(70, 70, 76))                # laptop on the desk, right
    d.rectangle([852, 1450, 978, 1494], fill=(110, 150, 196))

    im = im.filter(ImageFilter.GaussianBlur(3))                          # depth: the set sits behind the cast
    # vignette
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse([-260, -160, W + 260, H + 160], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(160))
    dark = Image.new("RGB", (W, H), (40, 32, 26))
    im = Image.composite(im, dark, mask)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    im.save(OUT, optimize=True)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
