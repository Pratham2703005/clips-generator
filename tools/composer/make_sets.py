"""
Draws the fix format's sets (2026-12-13): 55 plain, flat places in the same style as make_room.py's interview room,
1080x1920 each, for compose's [background] image. The user liked the room set and asked for at least 50 more in place
of the Minecraft parkour, with two reels in a row on the same set, so a set comes back only after ~50 days (49 days of scripts use 49 of them).

The layout of every set follows the room: the top ~600 px stay calm (the hook card), the wall from ~600 to ~1380 holds
the things that say where we are, mid-tone so white captions and red/green stamps read on it, and the floor below sits
behind the characters. A soft blur and a vignette push the set behind the cast.

    python tools/composer/make_sets.py              # writes public/backgrounds/sets/NN-<name>.png, all 55
    python tools/composer/make_sets.py 7 12         # only sets 7 and 12
    python tools/composer/make_sets.py --sheet      # also a contact sheet (sets-sheet.jpg) to look them over
"""

from __future__ import annotations

import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
OUT = Path(__file__).resolve().parents[2] / "public" / "backgrounds" / "sets"

WHITE = (250, 248, 243)
INK = (44, 46, 52)
PAPER = (246, 242, 232)


# ---------------------------------------------------------------------------------------------------------- pieces

def vgrad(d, box, top, bottom):
    x0, y0, x1, y1 = box
    for y in range(int(y0), int(y1)):
        f = (y - y0) / max(1, y1 - y0 - 1)
        d.line([(x0, y), (x1, y)], fill=tuple(round(a + (b - a) * f) for a, b in zip(top, bottom)))


def shade(c, k):
    """k < 1 darker, k > 1 lighter."""
    return tuple(max(0, min(255, round(v * k if k <= 1 else v + (255 - v) * (k - 1)))) for v in c)


def wall(d, top, bottom, y1=1380):
    vgrad(d, (0, 0, W, y1), top, bottom)


def floor(d, top, bottom, y0=1380, planks=0, tiles=0, line=None):
    vgrad(d, (0, y0, W, H), top, bottom)
    line = line or shade(bottom, 0.85)
    if planks:
        for k in range(1, planks):
            y = y0 + (H - y0) * (k / planks) ** 1.4
            d.line([(0, y), (W, y)], fill=line, width=3)
    if tiles:
        for k in range(-tiles, tiles * 2):
            x = W / 2 + (k - tiles / 2) * (W / tiles)
            d.line([(W / 2 + (x - W / 2) * 0.35, y0), (x, H)], fill=line, width=3)
        for k in range(1, 6):
            y = y0 + (H - y0) * (k / 6) ** 1.5
            d.line([(0, y), (W, y)], fill=line, width=3)


def rail(d, y, color=WHITE, h=16):
    d.rectangle([0, y - h // 2, W, y + h // 2], fill=color)


def panels(d, y0, y1, color, step=240, inset=60):
    for x in range(inset, W, step):
        d.rectangle([x, y0, x + step - inset, y1], outline=color, width=4)


def skyline(d, box, rng, bld=(170, 186, 204), win=(214, 224, 236), night=False):
    x0, y0, x1, y1 = box
    x = x0
    while x < x1:
        bw, bh = rng.randint(40, 90), rng.randint(int((y1 - y0) * 0.18), int((y1 - y0) * 0.62))
        d.rectangle([x, y1 - bh, min(x1, x + bw), y1], fill=bld)
        for yy in range(y1 - bh + 14, y1 - 10, 26):
            for xx in range(x + 10, min(x1, x + bw) - 8, 18):
                if not night or rng.random() < 0.45:
                    d.rectangle([xx, yy, xx + 7, yy + 10], fill=win)
        x += bw + rng.randint(4, 14)


def trees(d, box, rng, greens=((72, 140, 86), (92, 160, 98), (60, 120, 76))):
    x0, y0, x1, y1 = box
    for _ in range(14):
        cx, r = rng.randint(x0, x1), rng.randint(40, 90)
        cy = rng.randint(y1 - (y1 - y0) // 2, y1)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=rng.choice(greens))


def window(d, box, sky=((150, 200, 236), (214, 234, 246)), view="city", rng=None, frame=WHITE, cross=True,
           night=False, blinds=None):
    x0, y0, x1, y1 = box
    rng = rng or random.Random(1)
    d.rectangle([x0 - 18, y0 - 18, x1 + 18, y1 + 18], fill=frame)
    vgrad(d, box, *sky)
    if view == "city":
        skyline(d, box, rng, night=night,
                bld=(60, 70, 96) if night else (170, 186, 204), win=(250, 214, 120) if night else (214, 224, 236))
    elif view == "trees":
        trees(d, box, rng)
    elif view == "sunset":
        r = (x1 - x0) // 5
        cx, cy = (x0 + x1) // 2, y1 - (y1 - y0) // 3
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(252, 196, 110))
        skyline(d, box, rng, bld=(96, 72, 92), win=(240, 170, 110))
    elif view == "moon":
        d.ellipse([x1 - 130, y0 + 50, x1 - 60, y0 + 120], fill=(244, 240, 214))
        for _ in range(16):
            sx, sy = rng.randint(x0 + 10, x1 - 10), rng.randint(y0 + 10, (y0 + y1) // 2)
            d.rectangle([sx, sy, sx + 3, sy + 3], fill=(230, 230, 240))
        skyline(d, box, rng, bld=(36, 44, 70), win=(240, 206, 120), night=True)
    if blinds:
        for y in range(y0, int(y0 + (y1 - y0) * blinds), 22):
            d.rectangle([x0, y, x1, y + 14], fill=shade(frame, 0.92))
    if cross:
        d.rectangle([(x0 + x1) // 2 - 6, y0, (x0 + x1) // 2 + 6, y1], fill=frame)
        d.rectangle([x0, (y0 + y1) // 2 - 6, x1, (y0 + y1) // 2 + 6], fill=frame)


def curtains(d, box, color):
    x0, y0, x1, y1 = box
    for side in (0, 1):
        xa = x0 - 60 if side == 0 else x1 - 40
        for k in range(4):
            d.rectangle([xa + k * 26, y0 - 40, xa + k * 26 + 22, y1 + 60], fill=shade(color, 0.85 if k % 2 else 1.0))
    d.rectangle([x0 - 90, y0 - 52, x1 + 90, y0 - 38], fill=shade(color, 0.6))


def frame_pic(d, x, y, w, h, frame=(120, 84, 52), inner=PAPER, kind="cert", rng=None):
    d.rectangle([x, y, x + w, y + h], fill=frame)
    d.rectangle([x + 14, y + 14, x + w - 14, y + h - 14], fill=inner)
    if kind == "cert":
        for k in range(5):
            d.rectangle([x + 34, y + 50 + k * 26, x + w - 34 - (k % 2) * 30, y + 58 + k * 26], fill=(200, 192, 178))
        d.ellipse([x + w // 2 - 19, y + h - 50, x + w // 2 + 19, y + h - 24], fill=(214, 168, 70))
    elif kind == "art":
        rng = rng or random.Random(3)
        for _ in range(3):
            cx, cy, r = rng.randint(x + 30, x + w - 30), rng.randint(y + 30, y + h - 30), rng.randint(16, 40)
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=rng.choice([(222, 120, 90), (90, 150, 190), (230, 190, 90)]))
    elif kind == "hills":
        d.polygon([(x + 14, y + h - 14), (x + w * 0.4, y + h * 0.4), (x + w * 0.7, y + h - 14)], fill=(110, 160, 120))
        d.polygon([(x + w * 0.45, y + h - 14), (x + w * 0.75, y + h * 0.5), (x + w - 14, y + h - 14)], fill=(80, 130, 100))
        d.ellipse([x + w * 0.65, y + 30, x + w * 0.65 + 40, y + 70], fill=(240, 196, 100))
    elif kind == "family":
        for k in range(3):
            cx = x + w * (0.28 + 0.22 * k)
            d.ellipse([cx - 18, y + h * 0.35, cx + 18, y + h * 0.35 + 36], fill=(150, 110, 84))
            d.rectangle([cx - 24, y + h * 0.35 + 40, cx + 24, y + h - 20], fill=[(200, 80, 80), (80, 120, 190), (230, 170, 70)][k])


def clock(d, cx, cy, r=60, rim=(60, 60, 64), face=(252, 252, 250), h=(0, -44), m=(32, 10)):
    d.ellipse([cx - r - 8, cy - r - 8, cx + r + 8, cy + r + 8], fill=rim)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=face)
    d.line([(cx, cy), (cx + h[0], cy + h[1] * r / 60)], fill=INK, width=7)
    d.line([(cx, cy), (cx + m[0] * r / 60, cy + m[1] * r / 60)], fill=INK, width=6)


def shelf(d, x, y, w, h, wood=(130, 90, 56), rng=None, rows=3, things="books"):
    rng = rng or random.Random(5)
    d.rectangle([x, y, x + w, y + h], fill=wood)
    d.rectangle([x + 12, y + 12, x + w - 12, y + h - 12], fill=shade(wood, 0.6))
    rh = (h - 24) / rows
    for r in range(rows):
        by = y + 12 + rh * (r + 1)
        d.rectangle([x + 12, by - 10, x + w - 12, by], fill=wood)
        bx = x + 22
        while bx < x + w - 40:
            if things == "books" or rng.random() < 0.6:
                bw, bh = rng.randint(14, 28), rng.randint(int(rh * 0.5), int(rh * 0.85))
                d.rectangle([bx, by - 10 - bh, bx + bw, by - 10], fill=rng.choice(
                    [(196, 80, 70), (70, 110, 170), (220, 180, 80), (90, 150, 110), (150, 100, 160), (230, 226, 214)]))
                bx += bw + rng.randint(2, 6)
            else:
                bw = rng.randint(30, 50)
                d.ellipse([bx, by - 10 - bw, bx + bw, by - 10], fill=rng.choice([(214, 168, 70), (200, 200, 210), (180, 120, 90)]))
                bx += bw + 10


def plant(d, x, y, s=1.0, pot=(196, 110, 70), greens=((64, 140, 84), (82, 160, 98))):
    """x = left of the pot, y = top of the pot."""
    pw, ph = 120 * s, 100 * s
    d.rectangle([x, y, x + pw, y + ph], fill=pot)
    for k in range(9):
        a = (-70 + k * 17) * s
        d.ellipse([x + 30 * s + a, y - 160 * s + abs(a), x + 100 * s + a, y], fill=greens[k % 2])


def desk(d, y, color=(150, 104, 66), x0=0, x1=W, legs=False, depth=40):
    d.rectangle([x0, y, x1, y + depth], fill=color)
    if legs:
        for lx in (x0 + 30, x1 - 60):
            d.rectangle([lx, y + depth, lx + 30, min(H, y + 380)], fill=shade(color, 0.7))
    else:
        d.rectangle([x0, y + depth, x1, H], fill=shade(color, 0.82))


def monitor(d, x, y, w=170, h=110, screen=(110, 150, 196), body=(60, 60, 66), stand=True):
    d.rectangle([x, y, x + w, y + h], fill=body)
    d.rectangle([x + 10, y + 10, x + w - 10, y + h - 10], fill=screen)
    if stand:
        d.rectangle([x + w // 2 - 10, y + h, x + w // 2 + 10, y + h + 30], fill=body)
        d.rectangle([x + w // 2 - 40, y + h + 30, x + w // 2 + 40, y + h + 40], fill=body)


def laptop(d, x, y, w=150, screen=(110, 150, 196)):
    d.rectangle([x, y, x + w, y + int(w * 0.4)], fill=(70, 70, 76))
    d.rectangle([x + 12, y + 10, x + w - 12, y + int(w * 0.4) - 6], fill=screen)
    d.rectangle([x - 14, y + int(w * 0.4), x + w + 14, y + int(w * 0.4) + 12], fill=(90, 90, 96))


def whiteboard(d, box, rng, frame=(190, 194, 200), ink=((60, 90, 170), (190, 60, 60), (60, 60, 64))):
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=frame)
    d.rectangle([x0 + 12, y0 + 12, x1 - 12, y1 - 12], fill=(244, 246, 248))
    y = y0 + 50
    while y < y1 - 50:
        x = x0 + 40
        while x < x1 - 80:
            l = rng.randint(30, 110)
            d.line([(x, y), (min(x1 - 40, x + l), y + rng.randint(-4, 4))], fill=rng.choice(ink), width=5)
            x += l + rng.randint(14, 30)
        y += rng.randint(40, 60)
    d.rectangle([x0 + 40, y1 - 12, x1 - 40, y1 + 6], fill=frame)


def blackboard(d, box, rng, color=(48, 78, 62)):
    x0, y0, x1, y1 = box
    d.rectangle([x0 - 16, y0 - 16, x1 + 16, y1 + 16], fill=(130, 96, 60))
    d.rectangle(box, fill=color)
    for _ in range(9):
        x, y = rng.randint(x0 + 30, x1 - 160), rng.randint(y0 + 30, y1 - 40)
        d.line([(x, y), (x + rng.randint(60, 150), y + rng.randint(-3, 3))], fill=(220, 226, 220), width=4)
    d.rectangle([x0, y1 + 16, x1, y1 + 26], fill=(150, 116, 80))


def door(d, box, color=(150, 104, 66), knob=(220, 190, 110), glass=False):
    x0, y0, x1, y1 = box
    d.rectangle([x0 - 14, y0 - 14, x1 + 14, y1], fill=WHITE)
    d.rectangle(box, fill=color)
    if glass:
        d.rectangle([x0 + 30, y0 + 30, x1 - 30, y0 + (y1 - y0) // 2], fill=(180, 206, 222))
    else:
        d.rectangle([x0 + 30, y0 + 30, x1 - 30, y0 + (y1 - y0) // 2 - 20], outline=shade(color, 0.8), width=5)
        d.rectangle([x0 + 30, y0 + (y1 - y0) // 2 + 20, x1 - 30, y1 - 40], outline=shade(color, 0.8), width=5)
    d.ellipse([x1 - 50, (y0 + y1) // 2 - 14, x1 - 22, (y0 + y1) // 2 + 14], fill=knob)


def poster(d, box, bg, rng, title=(200, 70, 60), lines=4):
    x0, y0, x1, y1 = box
    d.rectangle([x0 + 6, y0 + 6, x1 + 6, y1 + 6], fill=(0, 0, 0, 0) if False else shade(bg, 0.6))
    d.rectangle(box, fill=bg)
    d.rectangle([x0 + 20, y0 + 22, x1 - 20, y0 + 52], fill=title)
    for k in range(lines):
        yy = y0 + 76 + k * 24
        if yy > y1 - 24:
            break
        d.rectangle([x0 + 20, yy, x1 - 20 - rng.randint(0, (x1 - x0) // 3), yy + 9], fill=shade(bg, 0.7))


def sofa(d, box, color):
    x0, y0, x1, y1 = box
    d.rounded_rectangle([x0, y0, x1, y0 + (y1 - y0) // 2 + 20], 30, fill=shade(color, 0.9))
    d.rounded_rectangle([x0 - 30, y0 + (y1 - y0) // 3, x0 + 60, y1], 24, fill=color)
    d.rounded_rectangle([x1 - 60, y0 + (y1 - y0) // 3, x1 + 30, y1], 24, fill=color)
    d.rounded_rectangle([x0 + 40, y0 + (y1 - y0) // 2, x1 - 40, y1 - 20], 20, fill=shade(color, 1.08))
    for k in range(1, 3):
        x = x0 + (x1 - x0) * k / 3
        d.line([(x, y0 + (y1 - y0) // 2 + 10), (x, y1 - 30)], fill=shade(color, 0.8), width=4)


def lamp(d, x, y, shade_c=(242, 222, 170), pole=(70, 66, 60), h=260):
    d.polygon([(x - 50, y + 70), (x + 50, y + 70), (x + 30, y), (x - 30, y)], fill=shade_c)
    d.rectangle([x - 5, y + 70, x + 5, y + h], fill=pole)
    d.rectangle([x - 40, y + h, x + 40, y + h + 12], fill=pole)


def glow(im, cx, cy, r, color, strength=90):
    layer = Image.new("RGB", im.size, color)
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).ellipse([cx - r, cy - r, cx + r, cy + r], fill=strength)
    mask = mask.filter(ImageFilter.GaussianBlur(r // 3))
    return Image.composite(layer, im, mask)


def tube_lights(d, y, color=(250, 250, 240), n=3):
    for k in range(n):
        x = W * (k + 0.5) / n
        d.rectangle([x - 110, y, x + 110, y + 14], fill=color)


def chair_back(d, x, y, color=(60, 64, 76), w=110, h=150):
    d.rounded_rectangle([x, y, x + w, y + h], 18, fill=color)
    d.rectangle([x + w // 2 - 8, y + h, x + w // 2 + 8, y + h + 60], fill=shade(color, 0.7))


def string_lights(d, y, rng, colors=((250, 210, 110), (250, 140, 120), (140, 200, 250), (160, 230, 150))):
    pts = [(x, y + 30 * math.sin(x / 90)) for x in range(0, W + 20, 20)]
    d.line(pts, fill=(60, 60, 60), width=3)
    for x in range(10, W, 46):
        yy = y + 30 * math.sin(x / 90)
        d.ellipse([x - 9, yy + 2, x + 9, yy + 22], fill=rng.choice(colors))


def finish(im, blur=3, vignette=(40, 32, 26)):
    im = im.filter(ImageFilter.GaussianBlur(blur))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse([-260, -160, W + 260, H + 160], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(160))
    return Image.composite(im, Image.new("RGB", (W, H), vignette), mask)


# ------------------------------------------------------------------------------------------------------------- sets
# Each set draws on a fresh 1080x1920 canvas and may return a new image (for glows); the name is the file's.

SETS: list[tuple[str, callable]] = []


def scene(name):
    def add(fn):
        SETS.append((name, fn))
        return fn
    return add


@scene("hr-cabin")
def _(im, d, rng):
    wall(d, (176, 150, 120), (150, 126, 100))
    floor(d, (110, 82, 60), (86, 62, 44), planks=6)
    rail(d, 1380, (232, 220, 200))
    shelf(d, 70, 640, 300, 560, rng=rng)
    window(d, (640, 660, 990, 1120), rng=rng, blinds=0.35, frame=(236, 230, 220))
    frame_pic(d, 430, 760, 150, 190)
    desk(d, 1500, (120, 84, 52))
    laptop(d, 820, 1438)
    lamp(d, 160, 1240, h=250)
    return glow(im, 160, 1270, 220, (255, 230, 170), 70)


@scene("glass-conference")
def _(im, d, rng):
    wall(d, (70, 96, 120), (58, 80, 104))
    window(d, (40, 600, 1040, 1330), sky=((120, 176, 222), (196, 222, 240)), rng=rng, frame=(200, 210, 220), cross=False)
    for x in range(40, 1040, 250):
        d.rectangle([x - 4, 600, x + 4, 1330], fill=(200, 210, 220))
    floor(d, (90, 96, 104), (70, 74, 82), tiles=8)
    desk(d, 1460, (60, 62, 70), legs=False)
    for x in (120, 360, 600, 840):
        chair_back(d, x, 1330, (40, 44, 54))
    return im


@scene("reception-lobby")
def _(im, d, rng):
    wall(d, (196, 186, 170), (170, 160, 146))
    floor(d, (150, 140, 128), (120, 112, 102), tiles=6)
    d.rectangle([260, 640, 820, 900], fill=(70, 80, 96))
    d.ellipse([310, 690, 470, 850], fill=(232, 184, 80))
    d.rectangle([500, 720, 780, 760], fill=(236, 232, 224))
    d.rectangle([500, 790, 720, 820], fill=(180, 186, 196))
    d.rounded_rectangle([200, 1240, 880, 1420], 40, fill=(236, 232, 224))
    d.rectangle([200, 1300, 880, 1316], fill=(70, 80, 96))
    plant(d, 40, 1260, 1.2)
    plant(d, 900, 1260, 1.2, pot=(70, 80, 96))
    return im


@scene("open-office")
def _(im, d, rng):
    wall(d, (200, 206, 212), (176, 184, 192))
    tube_lights(d, 560)
    window(d, (60, 640, 1020, 1000), rng=rng, cross=False, frame=(220, 224, 228))
    for x in range(60, 1020, 240):
        d.rectangle([x - 5, 640, x + 5, 1000], fill=(220, 224, 228))
    floor(d, (120, 128, 140), (96, 104, 116))
    for row, y in enumerate((1120, 1300)):
        d.rectangle([0, y + 90, W, y + 110], fill=(214, 206, 192))
        for x in range(40 + row * 90, W, 260):
            monitor(d, x, y, 150, 96, screen=(80, 120, 170))
    return im


@scene("startup-brick")
def _(im, d, rng):
    wall(d, (156, 86, 66), (130, 70, 54))
    for y in range(0, 1380, 44):
        off = 0 if (y // 44) % 2 else 50
        for x in range(-off, W, 100):
            d.rectangle([x + 3, y + 3, x + 96, y + 40], outline=(118, 62, 48), width=3)
    d.rounded_rectangle([220, 680, 860, 860], 30, outline=(255, 120, 190), width=14)
    d.rounded_rectangle([290, 735, 790, 805], 20, fill=(255, 150, 210))
    floor(d, (92, 92, 96), (70, 70, 74))
    for x, c in ((80, (240, 180, 60)), (760, (80, 160, 200))):
        d.ellipse([x, 1380, x + 260, 1600], fill=c)
    plant(d, 470, 1270, 1.1, pot=(240, 240, 236))
    return im


@scene("manager-cabin")
def _(im, d, rng):
    wall(d, (90, 70, 58), (72, 56, 46))
    panels(d, 620, 1340, (104, 82, 66), step=180, inset=40)
    for i, x in enumerate((100, 300, 500)):
        frame_pic(d, x, 700, 160, 200, frame=(170, 140, 70))
    window(d, (700, 640, 1000, 1150), rng=rng, frame=(150, 120, 96), sky=((120, 170, 210), (190, 214, 232)))
    floor(d, (70, 52, 42), (54, 40, 32), planks=5)
    desk(d, 1480, (66, 46, 34))
    d.rectangle([140, 1420, 420, 1480], fill=(200, 196, 188))
    d.rectangle([700, 1410, 780, 1480], fill=(220, 210, 190))
    return im


@scene("gd-room")
def _(im, d, rng):
    wall(d, (140, 170, 160), (118, 148, 138))
    whiteboard(d, (180, 640, 900, 1060), rng)
    clock(d, 980, 720, 50)
    floor(d, (100, 110, 108), (80, 88, 86), tiles=6)
    d.ellipse([140, 1360, 940, 1560], fill=(196, 170, 130))
    d.ellipse([170, 1380, 910, 1540], fill=(214, 190, 150))
    for x in (100, 330, 600, 850):
        chair_back(d, x, 1240, (210, 110, 80), 100, 120)
    return im


@scene("video-call-home")
def _(im, d, rng):
    wall(d, (214, 190, 166), (190, 166, 142))
    curtains(d, (640, 700, 980, 1180), (120, 150, 180))
    window(d, (640, 700, 980, 1180), rng=rng, view="trees", sky=((170, 210, 236), (220, 236, 246)))
    shelf(d, 80, 760, 260, 360, rows=2, rng=rng, things="mixed")
    d.ellipse([400, 760, 580, 940], outline=(250, 250, 250), width=22)
    d.rectangle([484, 940, 496, 1240], fill=(60, 60, 64))
    desk(d, 1460, (176, 140, 100))
    laptop(d, 400, 1398, 200)
    return glow(im, 490, 850, 200, (255, 255, 240), 70)


@scene("bedroom-night")
def _(im, d, rng):
    wall(d, (70, 74, 110), (56, 60, 92))
    window(d, (620, 650, 990, 1130), sky=((28, 34, 64), (46, 52, 88)), view="moon", rng=rng, frame=(90, 96, 130))
    poster(d, (100, 680, 330, 980), (230, 200, 120), rng)
    poster(d, (360, 720, 540, 960), (150, 200, 220), rng, title=(60, 90, 150))
    floor(d, (80, 66, 70), (60, 50, 54), planks=5)
    desk(d, 1450, (110, 86, 72))
    lamp(d, 860, 1200, h=250)
    laptop(d, 380, 1390, 180, screen=(150, 190, 240))
    im = glow(im, 860, 1240, 240, (255, 220, 150), 90)
    return glow(im, 470, 1420, 200, (160, 200, 255), 60)


@scene("living-room")
def _(im, d, rng):
    wall(d, (222, 196, 150), (200, 174, 130))
    frame_pic(d, 120, 660, 240, 180, kind="family")
    frame_pic(d, 720, 640, 220, 280, frame=(160, 120, 60), kind="hills")
    clock(d, 520, 760, 60, rim=(160, 120, 60))
    d.rectangle([380, 900, 700, 1080], fill=(36, 36, 40))
    d.rectangle([392, 912, 688, 1068], fill=(70, 110, 150))
    floor(d, (176, 150, 116), (150, 126, 96), tiles=5)
    sofa(d, (140, 1260, 940, 1520), (170, 70, 70))
    return im


@scene("kitchen-morning")
def _(im, d, rng):
    wall(d, (236, 216, 170), (214, 194, 150))
    for y in range(900, 1300, 60):
        for x in range(0, W, 60):
            d.rectangle([x + 2, y + 2, x + 58, y + 58], outline=(210, 200, 180), width=3)
    d.rectangle([0, 640, W, 880], fill=(200, 150, 100))
    for x in range(30, W, 270):
        d.rectangle([x, 660, x + 240, 860], outline=(170, 120, 76), width=5)
        d.ellipse([x + 110, 750, x + 130, 770], fill=(230, 200, 140))
    window(d, (380, 940, 700, 1200), rng=rng, view="trees", sky=((180, 220, 240), (230, 240, 246)))
    desk(d, 1300, (120, 130, 140))
    for x, c in ((140, (180, 180, 190)), (300, (220, 90, 70)), (820, (200, 200, 210))):
        d.rounded_rectangle([x, 1220, x + 110, 1300], 16, fill=c)
    return im


@scene("college-class")
def _(im, d, rng):
    wall(d, (214, 200, 160), (190, 176, 140))
    blackboard(d, (140, 640, 940, 1050), rng)
    tube_lights(d, 560)
    floor(d, (150, 130, 110), (124, 106, 88))
    for y in (1360, 1560):
        d.rectangle([0, y, W, y + 40], fill=(130, 90, 56))
        d.rectangle([0, y + 40, W, y + 70], fill=(100, 70, 44))
    return im


@scene("placement-cell")
def _(im, d, rng):
    wall(d, (176, 196, 210), (150, 172, 188))
    d.rectangle([80, 640, 1000, 1140], fill=(170, 120, 80))
    d.rectangle([100, 660, 980, 1120], fill=(196, 160, 116))
    for k in range(8):
        x, y = 120 + (k % 4) * 215, 690 + (k // 4) * 220
        poster(d, (x, y, x + 180, y + 190), rng.choice([PAPER, (250, 236, 170), (214, 236, 220)]), rng,
               title=rng.choice([(200, 70, 60), (60, 110, 170), (60, 140, 90)]))
        d.ellipse([x + 82, y - 6, x + 98, y + 10], fill=(200, 60, 60))
    floor(d, (130, 130, 136), (104, 104, 110), tiles=6)
    desk(d, 1480, (150, 104, 66))
    return im


@scene("college-canteen")
def _(im, d, rng):
    wall(d, (230, 180, 110), (206, 156, 90))
    d.rectangle([140, 640, 940, 980], fill=(40, 60, 50))
    d.rectangle([170, 670, 910, 710], fill=(240, 200, 90))
    for k in range(5):
        d.rectangle([180, 740 + k * 46, 600 - rng.randint(0, 160), 756 + k * 46], fill=(230, 230, 220))
        d.rectangle([780, 740 + k * 46, 880, 756 + k * 46], fill=(240, 200, 90))
    d.rectangle([0, 1080, W, 1110], fill=(180, 60, 50))
    floor(d, (190, 170, 140), (160, 140, 112), tiles=6)
    for x in (80, 620):
        d.rectangle([x, 1420, x + 380, 1450], fill=(220, 80, 60))
        d.rectangle([x + 20, 1450, x + 40, 1640], fill=(120, 120, 126))
        d.rectangle([x + 340, 1450, x + 360, 1640], fill=(120, 120, 126))
    return im


@scene("library")
def _(im, d, rng):
    wall(d, (120, 96, 76), (100, 80, 62))
    for x in (40, 390, 740):
        shelf(d, x, 620, 300, 760, rng=rng, rows=5)
    floor(d, (130, 70, 60), (104, 56, 48))
    desk(d, 1480, (150, 110, 70))
    lamp(d, 540, 1240, shade_c=(90, 150, 100), h=240)
    return glow(im, 540, 1300, 260, (255, 230, 170), 70)


@scene("hostel-room")
def _(im, d, rng):
    wall(d, (160, 190, 170), (138, 168, 148))
    for k, c in enumerate(((230, 120, 90), (90, 140, 200), (240, 200, 90), (150, 110, 170))):
        x = 80 + k * 150
        poster(d, (x, 660 + (k % 2) * 40, x + 130, 840 + (k % 2) * 40), c, rng, title=shade(c, 0.6), lines=3)
    window(d, (740, 660, 1000, 980), rng=rng, view="trees", frame=(220, 226, 220))
    d.rectangle([60, 1000, 640, 1030], fill=(90, 90, 100))
    d.rectangle([60, 1030, 640, 1080], fill=(220, 220, 230))
    for x in (60, 620):
        d.rectangle([x, 900, x + 20, 1500], fill=(90, 90, 100))
    d.rectangle([60, 1340, 640, 1370], fill=(90, 90, 100))
    d.rectangle([60, 1370, 640, 1430], fill=(200, 90, 80))
    floor(d, (150, 140, 130), (126, 116, 106), tiles=5)
    return im


@scene("cyber-cafe")
def _(im, d, rng):
    wall(d, (60, 70, 96), (48, 56, 80))
    d.rectangle([260, 640, 820, 760], fill=(30, 34, 48))
    d.rounded_rectangle([300, 670, 780, 730], 16, outline=(90, 220, 240), width=8)
    floor(d, (70, 70, 80), (52, 52, 60), tiles=6)
    for row, y in enumerate((960, 1180)):
        d.rectangle([0, y + 110, W, y + 130], fill=(140, 110, 80))
        for x in range(30 + row * 70, W, 210):
            monitor(d, x, y, 150, 100, screen=(70, 150, 200), body=(30, 30, 36))
            d.rectangle([x + 40, y + 200, x + 110, y + 220], fill=(30, 30, 36))
    return glow(im, 540, 1100, 520, (90, 180, 230), 40)


@scene("metro-coach")
def _(im, d, rng):
    wall(d, (214, 220, 226), (196, 202, 210))
    d.rectangle([0, 560, W, 600], fill=(170, 180, 190))
    for x in (40, 560):
        window(d, (x, 680, x + 480, 980), sky=((150, 190, 220), (200, 220, 236)), rng=rng, cross=False,
               frame=(150, 160, 170))
    d.rectangle([0, 1040, W, 1080], fill=(210, 60, 120))
    for x in (250, 830):
        d.rectangle([x, 560, x + 16, H], fill=(190, 196, 204))
    d.rectangle([0, 1200, W, 1260], fill=(150, 160, 170))
    d.rectangle([0, 1260, W, 1400], fill=(170, 180, 192))
    floor(d, (110, 116, 124), (90, 96, 104), y0=1400)
    return im


@scene("bus-stop")
def _(im, d, rng):
    vgrad(d, (0, 0, W, 1250), (156, 200, 232), (214, 230, 240))
    skyline(d, (0, 700, W, 1250), rng, bld=(176, 186, 200))
    trees(d, (0, 1000, W, 1250), rng)
    d.rectangle([0, 1250, W, 1300], fill=(170, 170, 170))
    vgrad(d, (0, 1300, W, H), (86, 86, 92), (64, 64, 70))
    for x in range(40, W, 260):
        d.rectangle([x, 1580, x + 140, 1600], fill=(230, 230, 220))
    d.rectangle([140, 700, 940, 740], fill=(60, 110, 90))
    for x in (160, 900):
        d.rectangle([x, 740, x + 20, 1300], fill=(60, 110, 90))
    d.rectangle([200, 820, 520, 1060], fill=(244, 226, 140))
    d.rectangle([220, 840, 500, 880], fill=(200, 70, 60))
    d.rectangle([180, 1180, 900, 1210], fill=(60, 110, 90))
    return im


@scene("street-evening")
def _(im, d, rng):
    vgrad(d, (0, 0, W, 1250), (236, 150, 110), (250, 206, 150))
    skyline(d, (0, 640, W, 1250), rng, bld=(110, 86, 100), win=(250, 210, 140))
    d.rectangle([0, 1250, W, 1290], fill=(150, 140, 130))
    vgrad(d, (0, 1290, W, H), (80, 74, 78), (58, 54, 58))
    d.rectangle([520, 1500, 560, 1620], fill=(240, 230, 200))
    for x in (100, 900):
        d.rectangle([x, 760, x + 14, 1290], fill=(60, 60, 66))
        d.ellipse([x - 30, 740, x + 44, 780], fill=(250, 230, 160))
    d.rounded_rectangle([640, 1060, 940, 1260], 40, fill=(60, 140, 90))
    d.rounded_rectangle([680, 1000, 900, 1100], 30, fill=(250, 210, 60))
    for x in (680, 880):
        d.ellipse([x - 36, 1220, x + 36, 1292], fill=(30, 30, 34))
    return glow(im, 540, 900, 500, (255, 200, 140), 40)


@scene("office-pantry")
def _(im, d, rng):
    wall(d, (150, 196, 186), (128, 174, 164))
    d.rectangle([0, 640, W, 860], fill=(236, 232, 224))
    for x in range(20, W, 270):
        d.rectangle([x, 656, x + 250, 846], outline=(200, 196, 188), width=4)
    d.rectangle([0, 1100, W, 1140], fill=(236, 232, 224))
    d.rectangle([140, 940, 340, 1100], fill=(50, 50, 56))
    d.rectangle([170, 970, 310, 1010], fill=(110, 200, 160))
    d.rectangle([220, 1040, 260, 1100], fill=(200, 200, 206))
    for x in (560, 640, 720):
        d.rounded_rectangle([x, 1040, x + 50, 1100], 8, fill=rng.choice([(230, 110, 80), (250, 250, 246), (80, 130, 200)]))
    d.rectangle([840, 900, 990, 1100], fill=(220, 226, 230))
    d.rectangle([840, 1140, 990, 1400], fill=(220, 226, 230))
    floor(d, (170, 170, 176), (146, 146, 152), tiles=6)
    d.ellipse([300, 1440, 780, 1560], fill=(236, 232, 224))
    d.rectangle([530, 1500, 550, 1760], fill=(120, 120, 126))
    return im


@scene("lift-lobby")
def _(im, d, rng):
    wall(d, (200, 196, 190), (176, 172, 166))
    for x in (90, 600):
        d.rectangle([x - 20, 640, x + 410, 1400], fill=(120, 116, 110))
        d.rectangle([x, 680, x + 190, 1400], fill=(190, 196, 204))
        d.rectangle([x + 200, 680, x + 390, 1400], fill=(180, 186, 194))
        d.rectangle([x + 140, 600, x + 250, 640], fill=(30, 30, 34))
        d.rectangle([x + 160, 608, x + 230, 632], fill=(250, 120, 80))
    d.rectangle([515, 960, 555, 1060], fill=(150, 146, 140))
    d.ellipse([522, 975, 548, 1001], fill=(250, 250, 246))
    d.ellipse([522, 1015, 548, 1041], fill=(250, 250, 246))
    floor(d, (150, 146, 142), (120, 116, 112), y0=1400, tiles=6)
    return im


@scene("call-center")
def _(im, d, rng):
    wall(d, (110, 130, 170), (92, 110, 150))
    tube_lights(d, 560, n=4)
    d.rectangle([300, 660, 780, 800], fill=(30, 34, 48))
    d.text((340, 700), "", fill=(0, 0, 0))
    for k in range(6):
        d.rectangle([330 + k * 72, 700, 380 + k * 72, 760], fill=(90, 220, 140) if k % 3 else (250, 120, 90))
    floor(d, (90, 96, 116), (70, 74, 92))
    for row, y in enumerate((980, 1200)):
        for x in range(0 + row * 60, W, 270):
            d.rectangle([x, y, x + 240, y + 180], fill=(176, 184, 200))
            d.rectangle([x + 14, y + 14, x + 226, y + 180], fill=(150, 160, 180))
            monitor(d, x + 50, y + 60, 130, 84, stand=False)
    return im


@scene("bank-branch")
def _(im, d, rng):
    wall(d, (214, 220, 230), (190, 198, 210))
    d.rectangle([0, 620, W, 700], fill=(30, 70, 140))
    d.rectangle([60, 640, 420, 680], fill=(250, 250, 250))
    d.rectangle([0, 1100, W, 1180], fill=(230, 226, 214))
    for x in range(60, W, 340):
        d.rectangle([x, 760, x + 280, 1100], fill=(170, 200, 220))
        d.rectangle([x + 100, 1060, x + 180, 1100], fill=(250, 250, 250))
    d.rectangle([0, 1180, W, 1400], fill=(150, 120, 90))
    floor(d, (176, 170, 160), (150, 144, 134), tiles=6)
    d.rectangle([800, 1460, 1000, 1500], fill=(30, 70, 140))
    return im


@scene("coworking")
def _(im, d, rng):
    wall(d, (236, 228, 210), (214, 206, 188))
    for k in range(6):
        plant(d, 40 + k * 175, 600, 0.7, pot=(60, 60, 64))
    d.rectangle([0, 700, W, 716], fill=(60, 60, 64))
    for x in (120, 620):
        frame_pic(d, x, 800, 340, 240, frame=(60, 60, 64), inner=(240, 236, 226), kind="art", rng=rng)
    floor(d, (150, 120, 90), (120, 94, 70), planks=6)
    d.rectangle([0, 1380, W, 1420], fill=(214, 180, 130))
    for x in (80, 420, 760):
        laptop(d, x, 1330, 160, screen=(120, 170, 200))
    plant(d, 900, 1180, 1.2, pot=(240, 240, 236))
    return im


@scene("rooftop-sunset")
def _(im, d, rng):
    vgrad(d, (0, 0, W, 1240), (240, 140, 110), (252, 214, 150))
    r = 120
    d.ellipse([540 - r, 1000 - r, 540 + r, 1000 + r], fill=(252, 200, 110))
    skyline(d, (0, 800, W, 1240), rng, bld=(110, 80, 100), win=(250, 190, 130))
    d.rectangle([0, 1240, W, 1300], fill=(170, 150, 140))
    for x in range(0, W, 90):
        d.rectangle([x, 1150, x + 12, 1240], fill=(140, 120, 110))
    d.rectangle([0, 1150, W, 1166], fill=(140, 120, 110))
    vgrad(d, (0, 1300, W, H), (150, 120, 110), (120, 96, 88))
    d.rectangle([100, 1000, 300, 1240], fill=(90, 90, 110))
    d.ellipse([90, 960, 310, 1040], fill=(110, 110, 130))
    return im


@scene("tea-stall")
def _(im, d, rng):
    vgrad(d, (0, 0, W, 1300), (190, 210, 220), (226, 230, 224))
    skyline(d, (0, 760, W, 1300), rng, bld=(190, 180, 170), win=(230, 226, 214))
    d.polygon([(80, 760), (1000, 760), (940, 640), (140, 640)], fill=(60, 120, 170))
    for x in range(140, 940, 80):
        d.polygon([(x, 640), (x + 40, 640), (x + 30, 760), (x - 10, 760)], fill=(240, 240, 236))
    d.rectangle([140, 760, 940, 1300], fill=(150, 110, 70))
    d.rectangle([160, 780, 920, 1000], fill=(120, 84, 52))
    for k in range(6):
        d.rectangle([190 + k * 120, 810, 260 + k * 120, 970], fill=rng.choice([(240, 200, 60), (220, 80, 60), (90, 170, 90)]))
    d.rectangle([100, 1060, 980, 1100], fill=(110, 76, 48))
    for x in (300, 420, 540):
        d.rounded_rectangle([x, 1000, x + 50, 1060], 8, fill=(240, 236, 226))
    d.ellipse([700, 980, 840, 1060], fill=(170, 170, 176))
    vgrad(d, (0, 1300, W, H), (170, 160, 146), (140, 130, 118))
    return im


@scene("coaching-class")
def _(im, d, rng):
    wall(d, (240, 226, 190), (220, 206, 170))
    whiteboard(d, (120, 640, 960, 1100), rng)
    d.rectangle([0, 1140, W, 1180], fill=(220, 70, 60))
    d.rectangle([380, 1144, 700, 1176], fill=(250, 240, 200))
    floor(d, (150, 140, 130), (126, 116, 106), tiles=6)
    for y in (1340, 1540):
        for x in range(30, W, 270):
            d.rectangle([x, y, x + 230, y + 30], fill=(90, 110, 160))
    return im


@scene("exam-hall")
def _(im, d, rng):
    wall(d, (196, 200, 196), (172, 176, 172))
    clock(d, 540, 760, 90, rim=(40, 40, 44), h=(0, -50), m=(0, 40))
    tube_lights(d, 560, n=2)
    for x in (100, 800):
        window(d, (x, 680, x + 180, 1060), rng=rng, view="trees", frame=(220, 222, 220))
    floor(d, (150, 150, 146), (124, 124, 120), tiles=6)
    for y in (1300, 1480, 1680):
        for x in range(40, W, 260):
            d.rectangle([x, y, x + 200, y + 26], fill=(130, 100, 70))
            d.rectangle([x + 40, y - 10, x + 120, y + 4], fill=(250, 250, 246))
    return im


@scene("server-room")
def _(im, d, rng):
    wall(d, (40, 50, 66), (30, 38, 52))
    for x in range(40, W, 210):
        d.rectangle([x, 620, x + 180, 1400], fill=(24, 28, 36))
        for y in range(650, 1380, 40):
            d.rectangle([x + 14, y, x + 166, y + 28], fill=(50, 56, 70))
            for k in range(3):
                if rng.random() < 0.7:
                    d.ellipse([x + 120 + k * 14, y + 10, x + 128 + k * 14, y + 18],
                              fill=rng.choice([(90, 230, 140), (90, 180, 250), (250, 180, 80)]))
    floor(d, (60, 66, 80), (44, 48, 60), y0=1400, tiles=8)
    return glow(im, 540, 1000, 600, (80, 160, 255), 35)


@scene("warehouse")
def _(im, d, rng):
    wall(d, (176, 180, 176), (150, 154, 150))
    for x in (30, 560):
        d.rectangle([x, 620, x + 20, 1400], fill=(240, 140, 40))
        d.rectangle([x + 470, 620, x + 490, 1400], fill=(240, 140, 40))
        for y in (860, 1120, 1380):
            d.rectangle([x, y, x + 490, y + 20], fill=(60, 110, 180))
            bx = x + 30
            while bx < x + 440:
                bw, bh = rng.randint(70, 130), rng.randint(90, 200)
                d.rectangle([bx, y - bh, bx + bw, y], fill=rng.choice([(196, 150, 100), (210, 170, 120), (180, 136, 90)]))
                d.rectangle([bx + bw // 2 - 8, y - bh, bx + bw // 2 + 8, y], fill=(220, 200, 160))
                bx += bw + 12
    floor(d, (150, 150, 150), (124, 124, 124), y0=1400)
    d.rectangle([0, 1520, W, 1540], fill=(240, 200, 40))
    return im


@scene("retail-store")
def _(im, d, rng):
    wall(d, (240, 210, 220), (220, 188, 200))
    d.rectangle([0, 600, W, 680], fill=(200, 60, 100))
    d.rectangle([380, 620, 700, 660], fill=(250, 250, 250))
    for y in (800, 1040, 1280):
        d.rectangle([40, y, W - 40, y + 16], fill=(240, 240, 240))
        for x in range(70, W - 100, 90):
            c = rng.choice([(90, 150, 220), (240, 180, 60), (100, 180, 120), (230, 100, 90), (160, 110, 190)])
            h = rng.randint(80, 150)
            d.rounded_rectangle([x, y - h, x + 60, y], 10, fill=c)
    floor(d, (220, 214, 210), (190, 184, 180), y0=1380, tiles=6)
    d.rectangle([640, 1420, 1040, 1560], fill=(60, 60, 64))
    return im


@scene("cafe")
def _(im, d, rng):
    wall(d, (120, 84, 64), (100, 70, 54))
    d.rectangle([160, 640, 920, 1000], fill=(40, 40, 38))
    d.rectangle([190, 670, 890, 710], fill=(250, 240, 220))
    for k in range(5):
        d.rectangle([200, 740 + k * 48, 560 - rng.randint(0, 140), 756 + k * 48], fill=(220, 214, 200))
        d.rectangle([780, 740 + k * 48, 870, 756 + k * 48], fill=(250, 200, 110))
    for x in (120, 360, 600, 840):
        d.line([(x, 0), (x, 1080)], fill=(30, 30, 30), width=3)
        d.polygon([(x - 40, 1120), (x + 40, 1120), (x + 24, 1080), (x - 24, 1080)], fill=(30, 30, 30))
        d.ellipse([x - 16, 1112, x + 16, 1140], fill=(255, 220, 140))
    floor(d, (110, 76, 56), (86, 58, 42), planks=6)
    d.ellipse([340, 1420, 740, 1500], fill=(60, 44, 34))
    d.rounded_rectangle([420, 1380, 480, 1440], 10, fill=(250, 250, 246))
    d.rounded_rectangle([600, 1380, 660, 1440], 10, fill=(250, 250, 246))
    for x in (120, 360, 600, 840):
        im = glow(im, x, 1140, 120, (255, 220, 150), 80)
    return im


@scene("office-gate")
def _(im, d, rng):
    vgrad(d, (0, 0, W, 1260), (150, 196, 230), (210, 228, 240))
    d.rectangle([180, 560, 900, 1260], fill=(176, 196, 214))
    for y in range(600, 1240, 70):
        for x in range(210, 880, 90):
            d.rectangle([x, y, x + 60, y + 46], fill=(120, 170, 210))
    d.rectangle([380, 600, 700, 660], fill=(30, 50, 90))
    trees(d, (0, 1000, 180, 1260), rng)
    trees(d, (900, 1000, W, 1260), rng)
    d.rectangle([0, 1180, W, 1260], fill=(120, 120, 126))
    d.rectangle([60, 960, 280, 1260], fill=(240, 236, 226))
    d.rectangle([90, 1000, 250, 1090], fill=(150, 200, 230))
    d.rectangle([280, 1120, 1000, 1150], fill=(240, 60, 60))
    for x in range(330, 1000, 120):
        d.rectangle([x, 1120, x + 60, 1150], fill=(250, 250, 250))
    vgrad(d, (0, 1260, W, H), (120, 120, 124), (96, 96, 100))
    return im


@scene("railway-platform")
def _(im, d, rng):
    vgrad(d, (0, 0, W, 1200), (190, 214, 230), (226, 232, 230))
    d.polygon([(0, 640), (W, 640), (W, 600), (0, 560)], fill=(120, 60, 50))
    for x in range(60, W, 300):
        d.rectangle([x, 640, x + 24, 1300], fill=(80, 90, 100))
    d.rectangle([300, 720, 780, 840], fill=(250, 210, 60))
    d.rectangle([330, 750, 750, 780], fill=(30, 30, 30))
    d.rectangle([330, 796, 600, 818], fill=(30, 30, 30))
    d.rectangle([0, 900, W, 1200], fill=(60, 100, 170))
    for x in range(30, W, 200):
        d.rectangle([x, 950, x + 140, 1060], fill=(180, 210, 230))
    d.rectangle([0, 1100, W, 1120], fill=(240, 200, 60))
    d.rectangle([0, 1200, W, 1300], fill=(140, 130, 120))
    d.rectangle([0, 1300, W, 1330], fill=(240, 200, 60))
    vgrad(d, (0, 1330, W, H), (170, 160, 150), (144, 134, 124))
    return im


@scene("waiting-area")
def _(im, d, rng):
    wall(d, (210, 214, 220), (186, 190, 198))
    d.rectangle([380, 620, 700, 760], fill=(20, 24, 30))
    d.rectangle([410, 650, 670, 730], fill=(200, 40, 40))
    d.rectangle([440, 668, 640, 712], fill=(250, 120, 110))
    frame_pic(d, 100, 820, 220, 160, frame=(60, 60, 64), kind="art", rng=rng)
    frame_pic(d, 760, 820, 220, 160, frame=(60, 60, 64), kind="art", rng=rng)
    plant(d, 480, 1100, 1.0, pot=(60, 60, 64))
    floor(d, (160, 160, 166), (134, 134, 140), tiles=6)
    for x in range(20, W, 180):
        chair_back(d, x, 1230, (60, 110, 170), 150, 130)
        d.rectangle([x, 1380, x + 150, 1410], fill=(40, 80, 140))
    return im


@scene("boardroom-night")
def _(im, d, rng):
    wall(d, (40, 44, 60), (32, 36, 50))
    window(d, (40, 600, 1040, 1300), sky=((20, 26, 50), (40, 46, 80)), view="moon", rng=rng, frame=(70, 76, 96),
           cross=False)
    for x in range(40, 1040, 250):
        d.rectangle([x - 4, 600, x + 4, 1300], fill=(70, 76, 96))
    floor(d, (50, 50, 60), (36, 36, 44))
    desk(d, 1440, (60, 46, 40))
    for x in (100, 340, 600, 840):
        chair_back(d, x, 1310, (24, 24, 30))
    return glow(im, 540, 1440, 360, (255, 220, 160), 40)


@scene("balcony-clothes")
def _(im, d, rng):
    vgrad(d, (0, 0, W, 1200), (170, 210, 236), (226, 236, 240))
    skyline(d, (0, 760, W, 1200), rng, bld=(220, 200, 180), win=(190, 180, 170))
    d.line([(0, 700), (W, 720)], fill=(80, 80, 80), width=4)
    for k, x in enumerate(range(80, W - 80, 170)):
        c = [(220, 80, 80), (80, 130, 200), (240, 200, 70), (120, 180, 120), (200, 120, 200), (240, 240, 236)][k % 6]
        d.rectangle([x, 706 + x // 50, x + 120, 900 + (k % 2) * 60], fill=c)
    d.rectangle([0, 1200, W, 1240], fill=(200, 196, 190))
    for x in range(10, W, 60):
        d.rectangle([x, 1240, x + 14, 1440], fill=(110, 110, 116))
    d.rectangle([0, 1430, W, 1450], fill=(110, 110, 116))
    vgrad(d, (0, 1450, W, H), (180, 150, 130), (150, 124, 106))
    plant(d, 60, 1330, 1.0)
    plant(d, 880, 1330, 0.9, pot=(90, 140, 180))
    return im


@scene("park-bench")
def _(im, d, rng):
    vgrad(d, (0, 0, W, 1250), (150, 200, 236), (214, 234, 246))
    trees(d, (0, 700, W, 1250), rng)
    for x in (120, 860):
        d.rectangle([x, 1000, x + 40, 1300], fill=(110, 80, 56))
        d.ellipse([x - 120, 740, x + 160, 1060], fill=(70, 140, 80))
    vgrad(d, (0, 1250, W, H), (110, 170, 100), (90, 146, 82))
    d.polygon([(420, 1250), (660, 1250), (900, H), (180, H)], fill=(210, 190, 150))
    d.rectangle([260, 1180, 820, 1210], fill=(150, 100, 60))
    d.rectangle([260, 1250, 820, 1280], fill=(150, 100, 60))
    for x in (290, 770):
        d.rectangle([x, 1280, x + 20, 1360], fill=(60, 60, 64))
    return im


@scene("office-corridor")
def _(im, d, rng):
    wall(d, (190, 196, 206), (166, 172, 184))
    tube_lights(d, 560, n=2)
    for x in (80, 420, 760):
        door(d, (x, 760, x + 240, 1380), color=(100, 120, 150), glass=True)
        d.rectangle([x + 60, 700, x + 180, 736], fill=(30, 40, 60))
    floor(d, (150, 150, 156), (124, 124, 130), tiles=6)
    d.rectangle([360, 1180, 400, 1380], fill=(220, 226, 230))
    d.rounded_rectangle([350, 1080, 410, 1180], 16, fill=(150, 200, 240))
    return im


@scene("print-shop")
def _(im, d, rng):
    wall(d, (230, 200, 120), (210, 180, 100))
    d.rectangle([0, 600, W, 700], fill=(30, 80, 160))
    d.rectangle([60, 624, 600, 676], fill=(250, 250, 250))
    for k in range(4):
        x = 80 + k * 240
        poster(d, (x, 760, x + 200, 1020), PAPER, rng, title=rng.choice([(200, 70, 60), (60, 110, 170)]), lines=6)
    d.rectangle([60, 1080, 520, 1360], fill=(200, 200, 206))
    d.rectangle([80, 1100, 500, 1160], fill=(240, 240, 240))
    d.rectangle([380, 1180, 480, 1210], fill=(90, 220, 140))
    d.rectangle([600, 1160, 1020, 1360], fill=(60, 60, 66))
    d.rectangle([620, 1120, 1000, 1160], fill=(240, 240, 236))
    floor(d, (150, 140, 130), (126, 116, 106), tiles=5)
    d.rectangle([0, 1380, W, 1440], fill=(130, 90, 56))
    return im


@scene("job-fair")
def _(im, d, rng):
    wall(d, (90, 110, 150), (72, 90, 130))
    string_lights(d, 600, rng)
    for k, c in enumerate(((220, 80, 70), (60, 140, 90), (240, 170, 50))):
        x = 40 + k * 340
        d.rectangle([x, 700, x + 320, 800], fill=c)
        d.rectangle([x + 30, 730, x + 290, 770], fill=(250, 250, 246))
        d.rectangle([x, 800, x + 320, 1200], fill=(236, 232, 224))
        poster(d, (x + 60, 860, x + 260, 1100), (250, 250, 246), rng, title=c)
        d.rectangle([x, 1200, x + 320, 1360], fill=shade(c, 0.8))
    floor(d, (130, 120, 120), (104, 96, 96), tiles=6)
    return im


@scene("garage-startup")
def _(im, d, rng):
    wall(d, (120, 126, 130), (100, 106, 110))
    for y in range(620, 1100, 60):
        d.rectangle([0, y, W, y + 50], fill=(140, 146, 150))
    whiteboard(d, (140, 1120, 600, 1380), rng, ink=((60, 60, 64), (60, 140, 90)))
    shelf(d, 680, 1080, 340, 300, wood=(90, 90, 96), rows=2, rng=rng, things="mixed")
    d.line([(540, 560), (540, 720)], fill=(30, 30, 30), width=3)
    d.ellipse([510, 720, 570, 780], fill=(255, 230, 150))
    floor(d, (110, 110, 112), (86, 86, 90))
    return glow(im, 540, 750, 300, (255, 230, 160), 80)


@scene("drawing-room")
def _(im, d, rng):
    wall(d, (200, 150, 170), (176, 128, 148))
    d.rectangle([160, 640, 920, 1200], fill=(120, 80, 50))
    d.rectangle([180, 660, 900, 1180], fill=(70, 46, 30))
    for r in range(3):
        y = 660 + (r + 1) * 173
        d.rectangle([180, y - 10, 900, y], fill=(120, 80, 50))
        for k in range(5):
            x = 220 + k * 135
            if (r + k) % 2:
                d.polygon([(x + 20, y - 10), (x + 80, y - 10), (x + 70, y - 70), (x + 30, y - 70)], fill=(230, 190, 70))
                d.ellipse([x + 20, y - 130, x + 80, y - 70], fill=(240, 200, 80))
            else:
                d.rounded_rectangle([x + 20, y - 110, x + 80, y - 10], 10, fill=rng.choice([(200, 220, 230), (240, 236, 226), (200, 90, 90)]))
    floor(d, (170, 110, 90), (140, 90, 72), tiles=5)
    sofa(d, (120, 1300, 960, 1540), (200, 160, 80))
    return im


@scene("wedding-function")
def _(im, d, rng):
    wall(d, (150, 40, 60), (120, 30, 48))
    for x in range(0, W, 60):
        d.line([(x, 560), (x + 30, 1300)], fill=(250, 200, 90), width=3)
    for k in range(4):
        string_lights(d, 620 + k * 160, rng, colors=((255, 214, 110), (255, 160, 90), (255, 240, 180)))
    for k in range(6):
        x = 40 + k * 180
        d.ellipse([x, 1180, x + 60, 1240], fill=(250, 150, 40))
        d.ellipse([x + 10, 1210, x + 50, 1260], fill=(250, 200, 60))
    floor(d, (170, 40, 50), (140, 30, 40))
    d.rectangle([0, 1380, W, 1400], fill=(250, 200, 90))
    return glow(im, 540, 900, 520, (255, 200, 120), 50)


@scene("food-court")
def _(im, d, rng):
    wall(d, (230, 230, 226), (206, 206, 202))
    for k, c in enumerate(((230, 80, 60), (250, 180, 40), (60, 150, 90), (80, 120, 200))):
        x = 20 + k * 265
        d.rectangle([x, 620, x + 245, 720], fill=c)
        d.rectangle([x + 30, 650, x + 215, 690], fill=(250, 250, 246))
        d.rectangle([x, 720, x + 245, 1100], fill=(60, 60, 64))
        d.rectangle([x + 20, 740, x + 225, 900], fill=shade(c, 1.3))
    floor(d, (190, 186, 180), (164, 160, 154), y0=1100, tiles=8)
    for x in (100, 640):
        d.ellipse([x, 1380, x + 340, 1440], fill=(240, 240, 236))
        d.rectangle([x + 160, 1430, x + 180, 1620], fill=(120, 120, 126))
    return im


@scene("presentation-room")
def _(im, d, rng):
    wall(d, (60, 66, 80), (48, 52, 64))
    d.rectangle([140, 620, 940, 1080], fill=(236, 240, 244))
    d.rectangle([180, 660, 600, 700], fill=(40, 90, 160))
    for k in range(5):
        h = rng.randint(80, 300)
        d.rectangle([220 + k * 110, 1040 - h, 290 + k * 110, 1040], fill=(60, 140, 200) if k != 3 else (240, 130, 60))
    floor(d, (70, 70, 80), (52, 52, 60))
    desk(d, 1460, (80, 64, 56))
    for x in (100, 340, 600, 840):
        chair_back(d, x, 1330, (40, 40, 48))
    return glow(im, 540, 850, 500, (220, 230, 255), 40)


@scene("office-late-night")
def _(im, d, rng):
    wall(d, (46, 52, 70), (36, 40, 56))
    window(d, (60, 640, 1020, 1060), sky=((22, 28, 52), (40, 46, 80)), view="moon", rng=rng, frame=(70, 76, 96),
           cross=False)
    floor(d, (56, 56, 66), (40, 40, 48))
    for x in range(40, W, 260):
        d.rectangle([x, 1260, x + 220, 1290], fill=(90, 80, 74))
        monitor(d, x + 40, 1150, 140, 90, screen=(40, 50, 70) if x != 560 else (150, 200, 250), body=(30, 30, 36), stand=False)
    lamp(d, 700, 1000, h=250)
    im = glow(im, 700, 1040, 220, (255, 220, 150), 90)
    return glow(im, 630, 1190, 160, (150, 200, 255), 70)


@scene("break-terrace")
def _(im, d, rng):
    vgrad(d, (0, 0, W, 1200), (140, 190, 230), (210, 230, 244))
    skyline(d, (0, 720, W, 1200), rng)
    d.rectangle([0, 1100, W, 1200], fill=(230, 226, 220))
    for x in range(0, W, 120):
        d.rectangle([x, 1060, x + 20, 1200], fill=(200, 196, 190))
    d.polygon([(200, 900), (880, 900), (760, 820), (320, 820)], fill=(240, 120, 70))
    d.rectangle([530, 900, 550, 1380], fill=(110, 110, 116))
    vgrad(d, (0, 1200, W, H), (170, 166, 158), (140, 136, 130))
    plant(d, 60, 1100, 1.1, pot=(90, 140, 180))
    plant(d, 900, 1100, 1.0)
    return im


@scene("onboarding-desk")
def _(im, d, rng):
    wall(d, (176, 210, 200), (152, 188, 178))
    d.rectangle([200, 620, 880, 720], fill=(30, 60, 100))
    d.rectangle([260, 645, 820, 695], fill=(250, 250, 246))
    for k in range(3):
        x = 110 + k * 300
        frame_pic(d, x, 800, 240, 300, frame=(250, 250, 246), inner=(60, 120, 160), kind="art", rng=rng)
    floor(d, (150, 160, 160), (124, 134, 134), tiles=6)
    desk(d, 1470, (236, 232, 224))
    laptop(d, 160, 1405, 170)
    d.rounded_rectangle([560, 1410, 660, 1470], 10, fill=(30, 60, 100))
    d.rectangle([590, 1380, 630, 1412], fill=(230, 60, 60))
    d.rectangle([760, 1420, 920, 1470], fill=(250, 250, 246))
    return im


@scene("diwali-office")
def _(im, d, rng):
    wall(d, (230, 170, 80), (206, 146, 60))
    for k in range(3):
        string_lights(d, 620 + k * 180, rng, colors=((255, 230, 120), (255, 120, 80), (255, 200, 60)))
    cx, cy = 540, 1150
    for r, c in ((210, (220, 50, 90)), (160, (250, 190, 40)), (110, (60, 150, 90)), (60, (250, 250, 246))):
        d.ellipse([cx - r, cy - r * 0.6, cx + r, cy + r * 0.6], fill=c)
    floor(d, (170, 110, 60), (140, 90, 50))
    for x in range(60, W, 140):
        d.ellipse([x, 1400, x + 60, 1430], fill=(180, 90, 40))
        d.ellipse([x + 22, 1376, x + 38, 1404], fill=(255, 210, 80))
    return glow(im, 540, 1150, 400, (255, 210, 120), 60)


@scene("salary-accounts")
def _(im, d, rng):
    wall(d, (200, 210, 190), (176, 188, 166))
    for x in (60, 360, 660):
        d.rectangle([x, 640, x + 260, 1380], fill=(120, 130, 136))
        for y in range(670, 1360, 140):
            d.rectangle([x + 20, y, x + 240, y + 120], fill=(150, 160, 166))
            d.rectangle([x + 100, y + 50, x + 160, y + 66], fill=(220, 220, 224))
    d.rectangle([960, 640, 1060, 760], fill=PAPER)
    for k in range(5):
        d.rectangle([972, 660 + k * 18, 1048, 668 + k * 18], fill=(200, 60, 60) if k == 0 else (120, 120, 120))
    floor(d, (140, 140, 136), (116, 116, 112), tiles=6)
    desk(d, 1480, (150, 104, 66))
    d.rectangle([700, 1410, 860, 1480], fill=(60, 60, 66))
    d.rectangle([150, 1420, 330, 1480], fill=(240, 236, 226))
    return im


@scene("home-study-day")
def _(im, d, rng):
    wall(d, (210, 220, 180), (188, 200, 160))
    window(d, (80, 660, 460, 1120), rng=rng, view="trees", frame=(240, 236, 226))
    curtains(d, (80, 660, 460, 1120), (230, 140, 90))
    d.rectangle([560, 700, 1000, 1000], fill=(250, 246, 236))
    for k in range(5):
        x, y = 580 + (k % 3) * 140, 720 + (k // 3) * 140
        d.rectangle([x, y, x + 120, y + 120], fill=rng.choice([(250, 230, 120), (250, 180, 180), (170, 220, 250)]))
    floor(d, (170, 140, 110), (146, 118, 92), planks=5)
    desk(d, 1450, (176, 130, 86))
    d.rectangle([600, 1360, 760, 1450], fill=(240, 236, 226))
    d.rectangle([200, 1380, 420, 1450], fill=(200, 80, 70))
    return im


@scene("interview-hall-panel")
def _(im, d, rng):
    wall(d, (170, 150, 196), (148, 128, 176))
    d.rectangle([140, 620, 940, 720], fill=(60, 40, 90))
    d.rectangle([220, 645, 860, 695], fill=(250, 246, 236))
    for k in range(3):
        x = 120 + k * 300
        chair_back(d, x + 60, 1100, (60, 40, 90), 160, 220)
    floor(d, (130, 116, 140), (106, 94, 116), tiles=6)
    desk(d, 1380, (110, 80, 60))
    for x in (200, 500, 800):
        d.rectangle([x, 1330, x + 80, 1380], fill=PAPER)
        d.rounded_rectangle([x + 120, 1320, x + 150, 1380], 6, fill=(150, 200, 240))
    return im


@scene("scooter-parking")
def _(im, d, rng):
    wall(d, (196, 190, 176), (172, 166, 152))
    for x in range(0, W, 180):
        d.rectangle([x, 600, x + 20, 1300], fill=(150, 146, 136))
    d.rectangle([0, 600, W, 640], fill=(150, 146, 136))
    d.rectangle([300, 700, 780, 800], fill=(30, 90, 160))
    d.rectangle([340, 730, 740, 770], fill=(250, 250, 246))
    vgrad(d, (0, 1300, W, H), (130, 130, 134), (104, 104, 108))
    for k, x in enumerate(range(20, W, 210)):
        c = [(220, 60, 60), (60, 110, 200), (240, 240, 236), (40, 40, 44), (240, 180, 40)][k % 5]
        d.ellipse([x, 1300, x + 70, 1370], fill=(30, 30, 34))
        d.ellipse([x + 120, 1300, x + 190, 1370], fill=(30, 30, 34))
        d.rounded_rectangle([x + 10, 1180, x + 180, 1320], 40, fill=c)
        d.rectangle([x + 140, 1090, x + 156, 1190], fill=(60, 60, 64))
    for x in range(40, W, 210):
        d.rectangle([x, 1460, x + 10, 1700], fill=(240, 240, 236))
    return im


SETS_BY_NAME = dict(SETS)


def draw(i: int) -> Path:
    name, fn = SETS[i]
    rng = random.Random(1000 + i)
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    out = fn(im, d, rng) or im
    out = finish(out)
    path = OUT / f"{i + 1:02d}-{name}.png"
    OUT.mkdir(parents=True, exist_ok=True)
    out.save(path, optimize=True)
    return path


def sheet(paths: list[Path]) -> Path:
    cols, tw = 10, 216
    th = tw * H // W
    rows = math.ceil(len(paths) / cols)
    s = Image.new("RGB", (cols * tw, rows * th), (20, 20, 20))
    for k, p in enumerate(paths):
        s.paste(Image.open(p).resize((tw, th)), ((k % cols) * tw, (k // cols) * th))
    out = OUT.parent / "sets-sheet.jpg"
    s.save(out, quality=85)
    return out


def main(argv: list[str]) -> None:
    want = [int(a) - 1 for a in argv if a.isdigit()] or range(len(SETS))
    paths = [draw(i) for i in want]
    for p in paths:
        print(f"wrote {p}")
    if "--sheet" in argv:
        print(f"wrote {sheet(sorted(OUT.glob('*.png')))}")


if __name__ == "__main__":
    main(sys.argv[1:])
