"""Generate original, watermark-free placeholder property photos (illustrations).

Run from the project root:  python scripts/make_demo_images.py
Output: demo_images/generated/<kind>_<n>.jpg  (used by `manage.py seed_demo`).
Replace these with real photos once real listings are uploaded.
"""
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

W, H, SS = 1200, 800, 2           # final size, supersampling factor
OUT = Path(__file__).resolve().parent.parent / "demo_images" / "generated"

WALLS = [(244, 240, 232), (233, 224, 206), (214, 226, 220), (236, 214, 196), (226, 232, 240), (250, 246, 238)]
ROOFS = [(176, 84, 52), (140, 70, 50), (84, 92, 104), (120, 60, 44), (62, 72, 84)]
ACCENTS = [(27, 127, 76), (245, 179, 1), (52, 110, 160), (196, 90, 60), (90, 70, 120)]


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


class Canvas:
    def __init__(self):
        self.im = Image.new("RGB", (W * SS, H * SS), "white")
        self.d = ImageDraw.Draw(self.im)

    def rect(self, x0, y0, x1, y1, fill, outline=None, r=0):
        box = [x0 * SS, y0 * SS, x1 * SS, y1 * SS]
        if r:
            self.d.rounded_rectangle(box, r * SS, fill=fill, outline=outline)
        else:
            self.d.rectangle(box, fill=fill, outline=outline)

    def poly(self, pts, fill):
        self.d.polygon([(x * SS, y * SS) for x, y in pts], fill=fill)

    def ellipse(self, x0, y0, x1, y1, fill):
        self.d.ellipse([x0 * SS, y0 * SS, x1 * SS, y1 * SS], fill=fill)

    def gradient(self, x0, y0, x1, y1, top, bottom):
        for y in range(int(y0), int(y1)):
            self.rect(x0, y, x1, y + 1.2, lerp(top, bottom, (y - y0) / max(1, y1 - y0)))

    def save(self, path):
        img = self.im.resize((W, H), Image.LANCZOS)
        img.save(path, "JPEG", quality=84, optimize=True)


def sky(c, rnd, dusk):
    top, bot = ((86, 150, 214), (200, 228, 245)) if not dusk else ((52, 62, 120), (246, 170, 120))
    c.gradient(0, 0, W, 520, top, bot)
    for _ in range(rnd.randint(3, 5)):
        x, y = rnd.randint(0, W), rnd.randint(40, 280)
        for dx, dy, r in ((0, 0, 46), (44, 8, 36), (-42, 10, 32), (14, -14, 34)):
            c.ellipse(x + dx - r, y + dy - r * .55, x + dx + r, y + dy + r * .55,
                      (255, 255, 255) if not dusk else (255, 214, 190))


def hills(c, rnd, horizon=470):
    for i, col in enumerate([(120, 160, 120), (88, 135, 98), (62, 112, 78)]):
        pts, base = [(0, H)], horizon - 60 + i * 38
        for x in range(0, W + 60, 60):
            pts.append((x, base - rnd.randint(0, 46) - 30 * (i == 0)))
        pts.append((W, H))
        c.poly(pts, col)


def tree(c, x, y, s, rnd):
    c.rect(x - 5 * s, y - 70 * s, x + 5 * s, y, (96, 70, 48))
    g = rnd.choice([(46, 120, 66), (60, 140, 76), (34, 100, 58)])
    for dx, dy, r in ((0, -100, 44), (-28, -78, 34), (28, -80, 34), (0, -64, 30)):
        c.ellipse(x + (dx - r) * s, y + (dy - r) * s, x + (dx + r) * s, y + (dy + r) * s, g)


def palm(c, x, y, s):
    c.poly([(x - 4 * s, y), (x + 4 * s, y), (x + 2 * s, y - 90 * s), (x - 2 * s, y - 90 * s)], (110, 86, 60))
    for ang in range(-3, 4):
        c.poly([(x, y - 90 * s), (x + ang * 34 * s, y - 118 * s + abs(ang) * 12 * s),
                (x + ang * 40 * s, y - 100 * s + abs(ang) * 14 * s)], (52, 128, 70))


def window(c, x, y, w, h, dusk, frame=(60, 66, 74)):
    c.rect(x - 4, y - 4, x + w + 4, y + h + 4, frame)
    glass = (255, 214, 140) if dusk else (170, 208, 232)
    c.gradient(x, y, x + w, y + h, glass, shade(glass, .86))
    c.rect(x + w / 2 - 2, y, x + w / 2 + 2, y + h, frame)


def ground(c, rnd, y=560, grass=True):
    c.gradient(0, y, W, H, (102, 160, 92) if grass else (196, 186, 168), (74, 130, 72) if grass else (170, 160, 142))


def driveway(c, y0=640):
    c.poly([(380, y0), (820, y0), (1010, H), (190, H)], (188, 184, 176))


def exterior_house(rnd, dusk):
    c = Canvas(); sky(c, rnd, dusk); hills(c, rnd); ground(c, rnd, 540)
    wall, roof, acc = rnd.choice(WALLS), rnd.choice(ROOFS), rnd.choice(ACCENTS)
    driveway(c)
    c.rect(250, 330, 950, 640, wall); c.rect(250, 600, 950, 640, shade(wall, .86))
    c.poly([(210, 340), (600, 190), (990, 340)], roof); c.poly([(210, 340), (600, 190), (600, 205), (232, 346)], shade(roof, 1.18))
    c.rect(210, 336, 990, 352, shade(roof, .8))
    window(c, 300, 400, 150, 120, dusk); window(c, 750, 400, 150, 120, dusk)
    c.rect(535, 440, 665, 640, acc, r=6); c.ellipse(640, 540, 654, 554, (240, 230, 200))
    c.rect(500, 424, 700, 438, shade(wall, .78)); 
    for x in (514, 686): c.rect(x - 6, 438, x + 6, 640, shade(wall, .9))
    for x in range(180, 360, 24): c.rect(x, 600, x + 8, 668, (236, 232, 224))
    for x in range(840, 1030, 24): c.rect(x, 600, x + 8, 668, (236, 232, 224))
    tree(c, 130, 640, 1.2, rnd); tree(c, 1090, 620, 1.0, rnd); palm(c, 220, 700, 1.1)
    return c


def exterior_modern(rnd, dusk):
    c = Canvas(); sky(c, rnd, dusk); hills(c, rnd); ground(c, rnd, 560)
    wall, acc = rnd.choice(WALLS), rnd.choice(ACCENTS)
    driveway(c, 660)
    c.rect(220, 380, 700, 650, wall); c.rect(480, 230, 980, 650, shade(wall, .94))
    c.rect(200, 366, 720, 392, (58, 62, 70)); c.rect(460, 216, 1000, 244, (58, 62, 70))
    glass = (255, 206, 120) if dusk else (150, 196, 226)
    c.gradient(520, 280, 940, 440, glass, shade(glass, .8)); c.gradient(260, 430, 640, 620, glass, shade(glass, .8))
    for x in range(520, 940, 70): c.rect(x, 280, x + 4, 440, (58, 62, 70))
    c.rect(500, 450, 960, 462, (58, 62, 70))
    for x in range(500, 960, 28): c.rect(x, 462, x + 4, 520, (58, 62, 70))
    c.rect(500, 520, 960, 528, (58, 62, 70)); c.gradient(560, 540, 900, 650, glass, shade(glass, .8))
    c.rect(720, 560, 840, 650, acc)
    c.rect(220, 640, 980, 660, (90, 90, 94)); tree(c, 1090, 640, 1.2, rnd); palm(c, 120, 700, 1.3)
    c.ellipse(60, 640, 330, 700, (74, 130, 72))
    return c


def exterior_apartment(rnd, dusk):
    c = Canvas(); sky(c, rnd, dusk); hills(c, rnd, 430); ground(c, rnd, 640, grass=False)
    wall, acc = rnd.choice(WALLS), rnd.choice(ACCENTS)
    c.rect(150, 120, 1050, 660, wall); c.rect(130, 100, 1070, 128, (58, 62, 70))
    floors, cols = 4, 5
    for f in range(floors):
        y = 160 + f * 112
        for k in range(cols):
            x = 190 + k * 170
            window(c, x, y, 70, 74, dusk)
            c.rect(x - 24, y + 70, x + 96, y + 78, shade(wall, .7))
            for bx in range(int(x - 24), int(x + 96), 16): c.rect(bx, y + 46, bx + 3, y + 70, (90, 94, 100))
            c.rect(x - 24, y + 44, x + 96, y + 48, (90, 94, 100))
    c.rect(150, 560, 1050, 660, shade(wall, .8)); c.rect(150, 552, 1050, 566, acc)
    c.rect(520, 580, 680, 660, (70, 100, 120)); c.rect(596, 580, 604, 660, (200, 210, 214))
    c.rect(190, 590, 460, 650, (190, 220, 235)); c.rect(740, 590, 1010, 650, (190, 220, 235))
    c.rect(330, 120, 870, 158, acc); 
    for sx in (0, 1060): tree(c, sx + 70, 690, 1.0, rnd)
    c.rect(0, 690, W, H, (150, 146, 138))
    for x in range(0, W, 120): c.rect(x, 748, x + 60, 756, (240, 240, 236))
    return c


def exterior_commercial(rnd, dusk):
    c = Canvas(); sky(c, rnd, dusk); hills(c, rnd, 430); ground(c, rnd, 640, grass=False)
    wall, acc = rnd.choice(WALLS), rnd.choice(ACCENTS)
    c.rect(100, 240, 1100, 660, wall); c.rect(80, 220, 1120, 250, (58, 62, 70))
    c.rect(100, 252, 1100, 330, acc)
    for i in range(3):
        x = 140 + i * 320
        c.gradient(x, 380, x + 280, 640, (255, 226, 160) if dusk else (170, 208, 232), (230, 200, 150) if dusk else (120, 170, 205))
        c.rect(x + 138, 380, x + 142, 640, (58, 62, 70)); c.rect(x, 560, x + 280, 568, shade(wall, .6))
        c.poly([(x - 10, 360), (x + 290, 360), (x + 310, 392), (x - 30, 392)], shade(acc, .9 if i % 2 else 1.1))
    c.rect(0, 660, W, H, (150, 146, 138)); 
    for x in range(0, W, 120): c.rect(x, 748, x + 60, 756, (240, 240, 236))
    tree(c, 60, 700, 1.0, rnd); tree(c, 1150, 700, 1.0, rnd)
    return c


def interior_base(rnd, dusk):
    c = Canvas(); wall = rnd.choice(WALLS)
    c.gradient(0, 0, W, 560, shade(wall, 1.02), shade(wall, .9))
    c.gradient(0, 560, W, H, (214, 190, 156), (176, 150, 118))
    for i in range(0, W, 140): c.rect(i, 560, i + 2, H, (160, 136, 104))
    c.rect(0, 552, W, 568, shade(wall, .78))
    wx = rnd.choice([120, 760])
    glass = (255, 214, 150) if dusk else (176, 214, 236)
    c.rect(wx - 12, 120, wx + 352, 452, (70, 74, 82)); c.gradient(wx, 132, wx + 340, 440, glass, shade(glass, .86))
    c.ellipse(wx + 60, 360, wx + 300, 480, (110, 160, 110)); c.rect(wx + 166, 132, wx + 174, 440, (70, 74, 82))
    curtain = rnd.choice(ACCENTS)
    c.poly([(wx - 20, 100), (wx + 40, 100), (wx + 70, 470), (wx - 20, 470)], shade(curtain, 1.25))
    return c, wall, wx


def interior_bedroom(rnd, dusk):
    c, wall, wx = interior_base(rnd, dusk); acc = rnd.choice(ACCENTS)
    bx = 700 if wx < 400 else 160
    c.rect(bx, 330, bx + 380, 380, (150, 112, 80), r=10); c.rect(bx + 10, 440, bx + 370, 600, (118, 86, 60), r=10)
    c.rect(bx + 10, 400, bx + 370, 500, (248, 246, 240), r=16); c.rect(bx + 10, 470, bx + 370, 560, acc, r=14)
    for px in (bx + 30, bx + 220): c.rect(px, 396, px + 120, 450, (255, 255, 255), r=14)
    for px in (bx - 70, bx + 400):
        c.rect(px, 470, px + 56, 600, (124, 92, 64), r=4); c.rect(px + 14, 420, px + 42, 470, (250, 232, 180), r=8)
    c.rect(bx + 40, 160, bx + 340, 290, (240, 236, 226)); c.rect(bx + 52, 172, bx + 328, 278, shade(acc, 1.1))
    c.ellipse(bx - 40, 690, bx + 420, 780, (200, 190, 176))
    return c


def interior_living(rnd, dusk):
    c, wall, wx = interior_base(rnd, dusk); acc = rnd.choice(ACCENTS); sofa = rnd.choice([(96, 120, 100), (180, 100, 70), (80, 96, 130), (150, 140, 128)])
    sx = 620 if wx < 400 else 90
    c.rect(sx, 440, sx + 480, 580, sofa, r=24); c.rect(sx, 400, sx + 480, 470, shade(sofa, .9), r=24)
    c.rect(sx - 30, 450, sx + 20, 590, shade(sofa, .8), r=14); c.rect(sx + 460, 450, sx + 510, 590, shade(sofa, .8), r=14)
    for i, col in enumerate((acc, (236, 190, 120), (250, 246, 238))): c.rect(sx + 50 + i * 120, 430, sx + 130 + i * 120, 500, col, r=12)
    c.ellipse(sx + 40, 640, sx + 440, 740, (226, 220, 208)); c.ellipse(sx + 130, 640, sx + 350, 700, (180, 150, 110))
    tvx = 140 if wx > 400 else 820
    c.rect(tvx, 200, tvx + 260, 340, (24, 26, 30)); c.rect(tvx - 10, 440, tvx + 270, 500, (170, 130, 96), r=6)
    c.rect(tvx - 10, 500, tvx + 270, 580, (150, 112, 80))
    c.rect(wx + 200, 460, wx + 214, 560, (80, 80, 84)); c.ellipse(wx + 160, 410, wx + 254, 470, (250, 232, 180))
    return c


def interior_office(rnd, dusk):
    c, wall, wx = interior_base(rnd, dusk); acc = rnd.choice(ACCENTS)
    dx = 540 if wx < 400 else 90
    c.rect(dx, 470, dx + 560, 500, (196, 160, 120)); c.rect(dx + 20, 500, dx + 40, 640, (120, 96, 72)); c.rect(dx + 520, 500, dx + 540, 640, (120, 96, 72))
    for mx in (dx + 80, dx + 320):
        c.rect(mx, 360, mx + 190, 462, (34, 38, 44), r=6); c.rect(mx + 8, 368, mx + 182, 454, (96, 150, 200)); c.rect(mx + 88, 462, mx + 102, 474, (60, 60, 64))
    for i in range(3): c.rect(dx + 70 + i * 160, 600, dx + 130 + i * 160, 700, acc if i != 1 else (60, 66, 74), r=12)
    c.rect(dx + 20, 130, dx + 500, 150, (150, 112, 80))
    for k, col in enumerate([acc, (240, 236, 226), (96, 120, 100), (236, 190, 120)]):
        c.rect(dx + 40 + k * 110, 90, dx + 120 + k * 110, 130, col)
    return c


def interior_kitchen(rnd, dusk):
    c, wall, wx = interior_base(rnd, dusk); acc = rnd.choice(ACCENTS)
    kx = 90 if wx > 400 else 560
    c.rect(kx, 170, kx + 500, 300, (236, 232, 222)); c.rect(kx, 440, kx + 500, 640, (236, 232, 222))
    c.rect(kx, 430, kx + 500, 452, (70, 74, 82))
    for i in range(1, 5): c.rect(kx + i * 100 - 2, 170, kx + i * 100 + 2, 300, (200, 196, 188)); c.rect(kx + i * 100 - 2, 452, kx + i * 100 + 2, 640, (200, 196, 188))
    c.rect(kx + 160, 340, kx + 340, 430, (190, 194, 198)); c.rect(kx + 180, 360, kx + 320, 372, (60, 60, 64))
    c.rect(kx + 350, 380, kx + 372, 430, (210, 100, 70), r=4); c.ellipse(kx + 60, 395, kx + 110, 430, acc)
    c.rect(kx + 40, 700 - 120, kx + 460, 700 - 100, (196, 160, 120))
    for i in range(3): c.rect(kx + 80 + i * 130, 610, kx + 130 + i * 130, 700 - 20, acc, r=8)
    return c


SCENES = {
    "house": [("exterior_house", 0), ("interior_living", 0), ("interior_bedroom", 0)],
    "villa": [("exterior_modern", 0), ("interior_living", 0), ("interior_kitchen", 0), ("interior_bedroom", 0)],
    "apartment": [("exterior_apartment", 0), ("interior_living", 0), ("interior_bedroom", 0)],
    "room": [("interior_bedroom", 0), ("interior_living", 0)],
    "office": [("exterior_commercial", 0), ("interior_office", 0)],
    "shop": [("exterior_commercial", 0), ("interior_office", 0)],
}
FUNCS = {k: v for k, v in globals().items() if k.startswith(("exterior_", "interior_"))}


def main(count_per_kind=6):
    OUT.mkdir(parents=True, exist_ok=True)
    for kind, scenes in SCENES.items():
        for n in range(1, count_per_kind + 1):
            for idx, (fn, _) in enumerate(scenes):
                rnd = random.Random(hash((kind, n, idx)) & 0xFFFF if False else f"{kind}-{n}-{idx}")
                dusk = (n % 3 == 0) and idx == 0
                FUNCS[fn](rnd, dusk).save(OUT / f"{kind}_{n}_{idx + 1}.jpg")
    print("Generated", len(list(OUT.glob('*.jpg'))), "images in", OUT)


if __name__ == "__main__":
    main()
