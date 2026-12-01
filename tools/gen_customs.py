#!/usr/bin/env python3
"""
Parts and paintwork of the customs workshop: bumpers, skirts, spoilers, bonnet scoops, alloy wheels, big brakes,
exhausts and underglow tubes, with the texture atlas they share, and the overlays that give the paint its finishes
and liveries.

Writes models/entity/golf_customs.json and <vehicle>_customs.json in the format of the car meshes (CarMesh loads a
car's parts beside its own, named mod_<part>), textures/entity/golf_customs.png and golf_customs_paint.png, and the
customs_*.png and livery_*.png overlays. Coordinates are the car's: metres, +x left, +y up, +z forward, wheels in
their own frame with the axle along x and the outer face on +x.

The Golf's parts are drawn to its known dimensions and take the place of its standard bumpers. Those of the
Porsche 944 and the Mercedes-Benz 190 E are fitted to their meshes as tools/gen_fleet.py wrote them, and go on
beside what they have: run this after gen_fleet.py. The Dodge Ram gets an off-road set of its own: bull bars and a
winch bumper, steps, gear for the load bed, exhaust stacks and mud tyres.

Run from the repository root: python3 tools/gen_customs.py   (needs numpy and Pillow)
"""
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ASSETS = os.path.join("src", "main", "resources", "assets", "golfgti")
ENTITY_TEX = os.path.join(ASSETS, "textures", "entity")
MODEL = os.path.join(ASSETS, "models", "entity", "golf_customs.json")

ATLAS = 1024
CELL = 128
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
RNG = np.random.RandomState(1987)

# ------------------------------------------------------------------ the Golf, as gen_assets.py builds it
BUMPER_TOP = 0.654
BUMPER_SIDE = 1.004
FRONT_FROM = 1.87
FRONT_FACE = 2.390
REAR_FROM = -1.984
REAR_FACE = -2.388
SILL_FROM = -1.104
SILL_TO = 0.99
AXLE_FRONT = 1.428
AXLE_REAR = -1.542
WHEEL_Y = 0.348
TYRE_R = 0.348
TYRE_HALF = 0.111
ROOF_Y = 1.686
ROOF_END = -1.662
BONNET_REAR = (1.134, 1.14)
BONNET_FRONT = (0.967, 2.333)


# ------------------------------------------------------------------ texture atlas

def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default(size=size)


def noise(size, amount, blur=0.0):
    data = RNG.normal(0, amount, (size, size))
    if blur:
        data = np.asarray(Image.fromarray((data + 128).clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(blur)), dtype=float) - 128
    return data


def flat(size, rgb, amount=3.0, blur=0.0):
    out = np.zeros((size, size, 4), dtype=float)
    n = noise(size, amount, blur)
    for c in range(3):
        out[..., c] = rgb[c] + n
    out[..., 3] = 255
    return out


def brushed(size, rgb, amount=9.0, vertical=False):
    lines = RNG.normal(0, amount, size)
    lines = np.convolve(np.concatenate([lines, lines]), np.ones(3) / 3, mode="same")[:size]
    grain = np.tile(lines[:, None], (1, size)) + RNG.normal(0, amount * 0.25, (size, size))
    if vertical:
        grain = grain.T
    out = np.zeros((size, size, 4), dtype=float)
    for c in range(3):
        out[..., c] = rgb[c] + grain
    out[..., 3] = 255
    return out


def to_image(data):
    return Image.fromarray(np.clip(data, 0, 255).astype(np.uint8), "RGBA")


def radial(size):
    """Distance from the middle of a tile, 1 at its edge, and the angle round it."""
    y, x = np.mgrid[0:size, 0:size]
    c = (size - 1) / 2
    dx = (x - c) / (size / 2 - 1)
    dy = (y - c) / (size / 2 - 1)
    return np.hypot(dx, dy), np.arctan2(dy, dx)


def cover(r, edge, soft=0.012):
    """Alpha of a disc edge at radius `edge`, antialiased."""
    return np.clip((edge - r) / soft, 0, 1)


def t_plastic(size):
    return to_image(flat(size, (30, 30, 32), 5.0))


def t_satin(size):
    return to_image(flat(size, (17, 17, 19), 2.0))


def t_carbon(size):
    y, x = np.mgrid[0:size, 0:size]
    tow = 4
    cx = x // tow
    cy = y // tow
    warp = ((cx - cy) % 4) < 2
    fx = (x % tow) / (tow - 1)
    fy = (y % tow) / (tow - 1)
    # Each tow is a little barrel: bright along its middle, dark where it dives under the next
    shade = np.where(warp, np.sin(fx * math.pi) * 0.75 + 0.25, np.sin(fy * math.pi) * 0.6 + 0.2)
    sheen = 0.75 + 0.25 * np.sin((x + y) / size * math.pi * 2)
    v = 22 + 62 * shade * sheen + RNG.normal(0, 2.5, (size, size))
    out = np.zeros((size, size, 4))
    out[..., 0] = v
    out[..., 1] = v * 1.01
    out[..., 2] = v * 1.08
    out[..., 3] = 255
    return to_image(out)


def t_alloy(size):
    data = brushed(size, (226, 229, 233), 7.0)
    y = np.linspace(1.06, 0.9, size)[:, None, None]
    data[..., :3] *= y
    return to_image(data)


def t_alloy_dark(size):
    return to_image(brushed(size, (104, 107, 112), 6.0, vertical=True))


def t_steel(size):
    return to_image(brushed(size, (74, 77, 82), 7.0))


def t_chrome(size):
    y = np.linspace(0, 1, size)
    stops = [(0.0, (150, 185, 235)), (0.30, (235, 244, 255)), (0.46, (255, 255, 255)), (0.52, (52, 54, 62)), (0.60, (96, 92, 88)), (1.0, (196, 190, 182))]
    out = np.zeros((size, size, 4))
    for c in range(3):
        out[..., c] = np.interp(y, [s[0] for s in stops], [s[1][c] for s in stops])[:, None]
    out[..., :3] += noise(size, 2.0)[..., None]
    out[..., 3] = 255
    return to_image(out)


def t_titanium(size):
    y = np.linspace(0, 1, size)
    stops = [(0.0, (176, 180, 188)), (0.35, (196, 170, 96)), (0.55, (150, 86, 150)), (0.75, (64, 92, 190)), (1.0, (70, 150, 200))]
    out = np.zeros((size, size, 4))
    for c in range(3):
        out[..., c] = np.interp(y, [s[0] for s in stops], [s[1][c] for s in stops])[:, None]
    out[..., :3] += brushed(size, (0, 0, 0), 6.0, vertical=True)[..., :3]
    out[..., 3] = 255
    return to_image(out)


def t_rubber(size):
    return to_image(flat(size, (23, 23, 24), 2.5))


def t_tread(size):
    y, x = np.mgrid[0:size, 0:size]
    v = np.full((size, size), 30.0)
    # Two circumferential grooves and a chevron of sipes between the shoulder blocks
    for groove in (0.34, 0.66):
        v[np.abs(x / size - groove) < 0.035] = 8
    chevron = (y + np.abs(x - size / 2) * 0.8) % 16
    v[chevron < 3.2] = 10
    v += RNG.normal(0, 2.0, (size, size))
    out = np.zeros((size, size, 4))
    for c in range(3):
        out[..., c] = v
    out[..., 3] = 255
    return to_image(out)


def t_tread_mud(size):
    """Mud-terrain tread: big staggered blocks with deep gaps between them."""
    y, x = np.mgrid[0:size, 0:size]
    v = np.full((size, size), 36.0)
    col = np.clip((x * 3) // size, 0, 2)
    gap = ((y + col * (size // 6)) % (size // 3)) < size * 0.085
    v[gap] = 7
    for groove in (1 / 3, 2 / 3):
        v[np.abs(x / size - groove) < 0.05] = 7
    # Sipes across the blocks
    v[(((y + col * (size // 6)) % (size // 3)) - size // 5 == 0) & ~gap] = 20
    v += RNG.normal(0, 2.0, (size, size))
    out = np.zeros((size, size, 4))
    for c in range(3):
        out[..., c] = v
    out[..., 3] = 255
    return to_image(out)


def t_armour(size):
    """Plate welded up in a shed: mill scale, a weld bead across it, rust running down from the seams."""
    rng = np.random.RandomState(2004)
    y, x = np.mgrid[0:size, 0:size]
    scale = np.asarray(Image.fromarray((rng.rand(size, size) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(6)), dtype=float) - 128
    v = 92 + scale * 0.5 + rng.normal(0, 3.0, (size, size))
    out = np.zeros((size, size, 4))
    out[..., 0] = v
    out[..., 1] = v * 0.98
    out[..., 2] = v * 0.95
    for seam in (0.34, 0.69):
        row = int(seam * size)
        bead = np.exp(-((y - row) / 2.2) ** 2) * (0.75 + 0.25 * np.sin(x * 1.9 + seam * 40))
        out[..., :3] += bead[..., None] * 46
        out[..., :3] -= np.exp(-((y - row - 4) / 2.0) ** 2)[..., None] * 30
        # Rust in streaks below the bead
        streak = np.clip((y - row - 3) / (size * 0.22), 0, 1)
        runs = (np.sin(x * 0.55 + seam * 9) * 0.5 + 0.5) ** 3 * np.where(y > row + 3, 1 - streak, 0)
        out[..., 0] += runs * 46
        out[..., 1] += runs * 8
        out[..., 2] -= runs * 26
    seam_x = int(0.57 * size)
    out[..., :3] += (np.exp(-((x - seam_x) / 2.2) ** 2) * (y < int(0.34 * size)))[..., None] * 40
    out[..., 3] = 255
    return to_image(out)


def t_red(size):
    data = flat(size, (182, 28, 26), 4.0)
    data[..., :3] *= np.linspace(1.12, 0.8, size)[:, None, None]
    return to_image(data)


def t_mesh(size):
    y, x = np.mgrid[0:size, 0:size]
    period = 8.0
    a = (x + y) % period
    b = (x - y) % period
    wire = (np.minimum(a, period - a) < 0.9) | (np.minimum(b, period - b) < 0.9)
    v = np.where(wire, 86.0, 7.0)
    # The wire catches the light on one flank
    v += np.where(wire & (a < 1.2), 40, 0)
    out = np.zeros((size, size, 4))
    out[..., 0] = v
    out[..., 1] = v
    out[..., 2] = v * 1.05
    out[..., 3] = 255
    return to_image(out)


def t_louvre(size):
    y = np.arange(size) % 16
    v = np.interp(y, [0, 3, 9, 10, 15], [6, 10, 78, 120, 34])
    out = np.zeros((size, size, 4))
    for c in range(3):
        out[..., c] = v[:, None]
    out[..., :3] += noise(size, 2.0)[..., None]
    out[..., 3] = 255
    image = to_image(out)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, size - 1, size - 1), outline=(12, 12, 13, 255), width=5)
    draw.rectangle((5, 5, size - 6, size - 6), outline=(70, 70, 74, 255), width=1)
    return image


def t_caliper(rgb):
    def paint(size):
        data = flat(size, rgb, 4.0)
        y = np.linspace(1.15, 0.75, size)[:, None, None]
        data[..., :3] *= y
        image = to_image(data)
        draw = ImageDraw.Draw(image)
        draw.text((size / 2, size / 2), "GTI", font=font(size // 3), fill=(250, 250, 250, 255), anchor="mm")
        return image
    return paint


def t_disc(drilled, grooved):
    def paint(size):
        size *= 2
        r, a = radial(size)
        out = np.zeros((size, size, 4))
        lathe = 6 * np.sin(r * 260) + RNG.normal(0, 2.5, (size, size))
        sweep = 22 * np.cos(a * 2 + 0.6)
        face = 168 + lathe + sweep
        hat = 78 + 8 * np.cos(a * 2 + 0.6) + RNG.normal(0, 2, (size, size))
        v = np.where(r > 0.46, face, hat)
        v = np.where(np.abs(r - 0.46) < 0.012, 40, v)
        if grooved:
            for k in range(8):
                swirl = np.abs(((a + r * 1.6 + k * math.pi / 4 + math.pi) % (2 * math.pi)) - math.pi)
                v = np.where((r > 0.5) & (r < 0.96) & (swirl < 0.016 / np.maximum(r, 0.2)), 60, v)
        if drilled:
            for ring, count, shift in ((0.60, 12, 0.0), (0.74, 12, 0.26), (0.88, 12, 0.0)):
                for k in range(count):
                    ang = k * 2 * math.pi / count + shift
                    hole = np.hypot(r * np.cos(a) - ring * math.cos(ang), r * np.sin(a) - ring * math.sin(ang))
                    v = np.where(hole < 0.03, 22, v)
        for k in range(5):
            ang = k * 2 * math.pi / 5
            bolt = np.hypot(r * np.cos(a) - 0.27 * math.cos(ang), r * np.sin(a) - 0.27 * math.sin(ang))
            v = np.where(bolt < 0.05, 150, v)
        for c in range(3):
            out[..., c] = v
        out[..., 3] = 255 * cover(r, 0.985)
        return to_image(out).resize((size // 2, size // 2), Image.LANCZOS)
    return paint


def t_hub(size):
    size *= 2
    r, a = radial(size)
    v = 214 + 20 * np.cos(a - 2.2) * r + RNG.normal(0, 2, (size, size))
    v = np.where(r < 0.55, 232 + 18 * np.cos(a - 2.2), v)
    v = np.where(np.abs(r - 0.55) < 0.03, 120, v)
    v = np.where(r > 0.93, 150, v)
    for k in range(5):
        ang = k * 2 * math.pi / 5 + 0.3
        bolt = np.hypot(r * np.cos(a) - 0.75 * math.cos(ang), r * np.sin(a) - 0.75 * math.sin(ang))
        v = np.where(bolt < 0.11, 90, v)
        v = np.where(bolt < 0.07, 190, v)
    out = np.zeros((size, size, 4))
    for c in range(3):
        out[..., c] = v
    out[..., 3] = 255 * cover(r, 0.985)
    image = to_image(out)
    draw = ImageDraw.Draw(image)
    draw.text((size / 2, size / 2), "G", font=font(size // 4), fill=(70, 72, 78, 255), anchor="mm")
    return image.resize((size // 2, size // 2), Image.LANCZOS)


def t_lip(size):
    """The polished outer lip of a rim: a ring, clear inside."""
    size *= 2
    r, a = radial(size)
    v = 205 + 45 * np.cos(a * 2 - 1.0) + 14 * np.sin(r * 90)
    v = np.where(r > 0.95, v * 0.72, v)
    v = np.where(np.abs(r - 0.84) < 0.012, 110, v)
    out = np.zeros((size, size, 4))
    for c in range(3):
        out[..., c] = v
    out[..., 3] = 255 * cover(r, 0.99) * np.clip((r - 0.80) / 0.012, 0, 1)
    return to_image(out).resize((size // 2, size // 2), Image.LANCZOS)


def t_back(size):
    """What is seen between the spokes: the inside of the wheel, in shadow."""
    r, a = radial(size)
    v = 34 + 26 * r + RNG.normal(0, 2, (size, size))
    out = np.zeros((size, size, 4))
    for c in range(3):
        out[..., c] = v
    out[..., 3] = 255 * cover(r, 0.985)
    return to_image(out)


def t_sidewall(size):
    """A low-profile tyre from the side: rubber ring with moulded lettering, clear where the rim goes."""
    size *= 2
    r, a = radial(size)
    inner = 0.262 / TYRE_R
    v = 25 + 7 * np.sin(r * 150) * (r > 0.93) + RNG.normal(0, 1.6, (size, size))
    v = np.where(np.abs(r - 0.965) < 0.008, 44, v)
    v = np.where(np.abs(r - (inner + 0.02)) < 0.01, 46, v)
    out = np.zeros((size, size, 4))
    for c in range(3):
        out[..., c] = v
    out[..., 3] = 255 * cover(r, 0.99) * np.clip((r - inner) / 0.01, 0, 1)
    image = to_image(out)
    # Lettering set round the wall, a character at a time
    text = "GOLF CUSTOMS  \u2022  195/50 R15 82V  \u2022  SPORT RADIAL  \u2022  "
    radius = (inner + 0.985) / 2 * (size / 2)
    glyph = font(int(size * 0.04))
    for i, ch in enumerate(text):
        if ch == " ":
            continue
        ang = i / len(text) * 360
        stamp = Image.new("RGBA", (int(size * 0.09),) * 2, (0, 0, 0, 0))
        ImageDraw.Draw(stamp).text((stamp.width / 2, stamp.height / 2), ch, font=glyph, fill=(96, 96, 94, 255), anchor="mm")
        stamp = stamp.rotate(-ang, resample=Image.BICUBIC)
        px = size / 2 + radius * math.sin(math.radians(ang)) - stamp.width / 2
        py = size / 2 - radius * math.cos(math.radians(ang)) - stamp.height / 2
        image.alpha_composite(stamp, (int(px), int(py)))
    return image.resize((size // 2, size // 2), Image.LANCZOS)


def t_lens(rgb, lit=False):
    def paint(size):
        y, x = np.mgrid[0:size, 0:size]
        rib = 0.82 + 0.18 * np.cos(x / size * math.pi * 16)
        prism = 0.9 + 0.1 * np.cos(y / size * math.pi * 10)
        out = np.zeros((size, size, 4))
        for c in range(3):
            out[..., c] = rgb[c] * rib * prism * (1.25 if lit else 1.0)
        out[..., 3] = 255
        image = to_image(out)
        ImageDraw.Draw(image).rectangle((0, 0, size - 1, size - 1), outline=(16, 16, 18, 255), width=max(2, size // 22))
        return image
    return paint


def t_lamp(lit):
    """A round rally lamp, face on."""
    def paint(size):
        size *= 2
        r, a = radial(size)
        x = r * np.cos(a)
        y = r * np.sin(a)
        if lit:
            glass = 235 + 20 * np.cos(x * 40)
            col = np.stack([glass, glass * 0.98, glass * 0.86], axis=-1)
            col += (60 * np.exp(-(r * 2.2) ** 2))[..., None]
        else:
            flute = 0.84 + 0.16 * np.cos(x * 46)
            glass = (150 + 60 * (0.5 - y)) * flute
            col = np.stack([glass, glass * 1.01, glass * 1.04], axis=-1)
            col += (95 * np.exp(-((x + 0.3) ** 2 + (y + 0.34) ** 2) * 9))[..., None]
            col = np.where((r < 0.2)[..., None], col * 0.55 + 70, col)
        ring = (r > 0.84)
        chrome = 190 + 60 * np.cos(a * 2 - 0.9)
        col = np.where(ring[..., None], np.stack([chrome, chrome, chrome * 1.03], axis=-1), col)
        col = np.where((np.abs(r - 0.84) < 0.015)[..., None], 40, col)
        out = np.zeros((size, size, 4))
        out[..., :3] = col
        out[..., 3] = 255 * cover(r, 0.985)
        if lit:
            # Drawn with light added to what is behind it, which takes no notice of alpha
            out[..., :3] *= cover(r, 0.985)[..., None]
        return to_image(out).resize((size // 2, size // 2), Image.LANCZOS)
    return paint


def t_tip(size):
    """Down the bore of a tailpipe: a bright rolled edge round a sooty hole."""
    size *= 2
    r, a = radial(size)
    edge = 200 + 55 * np.cos(a * 2 - 1.1)
    bore = 10 + 26 * np.clip(r / 0.8, 0, 1) ** 3
    v = np.where(r > 0.8, edge, bore)
    v = np.where(np.abs(r - 0.8) < 0.02, 70, v)
    out = np.zeros((size, size, 4))
    for c in range(3):
        out[..., c] = v
    out[..., 3] = 255 * cover(r, 0.985)
    return to_image(out).resize((size // 2, size // 2), Image.LANCZOS)


def t_stripe(size):
    """Bumper plastic with the GTI's red coachline along it."""
    data = flat(size, (30, 30, 32), 5.0)
    image = to_image(data)
    ImageDraw.Draw(image).rectangle((0, int(size * 0.16), size, int(size * 0.16) + max(2, size // 22)), fill=(196, 22, 28, 255))
    return image


def t_neon(size):
    return to_image(flat(size, (255, 255, 255), 0.0))


def t_plate(size):
    """The Golf's own number plate, lifted from its atlas so that the two can never differ."""
    try:
        stock = Image.open(os.path.join(ENTITY_TEX, "golf_gti.png")).convert("RGBA").crop((2, 1297, 470, 1395))
        return stock.resize((size * 2, size // 2), Image.LANCZOS)
    except OSError:
        image = Image.new("RGBA", (size * 2, size // 2), (236, 236, 228, 255))
        ImageDraw.Draw(image).text((size, size // 4), "GTI 1987", font=font(size // 3), fill=(20, 20, 20, 255), anchor="mm")
        return image


class Atlas:
    def __init__(self):
        self.image = Image.new("RGBA", (ATLAS, ATLAS), (0, 0, 0, 0))
        self.rects = {}
        self.cursor = 0

    def add(self, name, painter, wide=False):
        if wide and self.cursor % (ATLAS // CELL) == ATLAS // CELL - 1:
            self.cursor += 1
        col = self.cursor % (ATLAS // CELL)
        row = self.cursor // (ATLAS // CELL)
        tile = painter(CELL)
        self.image.paste(tile, (col * CELL, row * CELL))
        self.rects[name] = (col * CELL, row * CELL, tile.width, tile.height)
        self.cursor += 2 if wide else 1


def build_atlas():
    atlas = Atlas()
    atlas.add("plastic", t_plastic)
    atlas.add("satin", t_satin)
    atlas.add("carbon", t_carbon)
    atlas.add("alloy", t_alloy)
    atlas.add("alloy_dark", t_alloy_dark)
    atlas.add("steel", t_steel)
    atlas.add("chrome", t_chrome)
    atlas.add("titanium", t_titanium)
    atlas.add("rubber", t_rubber)
    atlas.add("tread", t_tread)
    atlas.add("mesh", t_mesh)
    atlas.add("louvre", t_louvre)
    atlas.add("caliper_grey", t_caliper((92, 94, 100)))
    atlas.add("caliper_black", t_caliper((26, 26, 28)))
    atlas.add("caliper_red", t_caliper((200, 26, 30)))
    atlas.add("caliper_yellow", t_caliper((240, 196, 20)))
    atlas.add("disc", t_disc(False, False))
    atlas.add("disc_grooved", t_disc(False, True))
    atlas.add("disc_drilled", t_disc(True, True))
    atlas.add("hub", t_hub)
    atlas.add("lip", t_lip)
    atlas.add("back", t_back)
    atlas.add("sidewall", t_sidewall)
    atlas.add("amber", t_lens((236, 136, 22)))
    atlas.add("red_lens", t_lens((176, 20, 24)))
    atlas.add("fog", t_lens((236, 226, 150)))
    atlas.add("lamp", t_lamp(False))
    atlas.add("lamp_lit", t_lamp(True))
    atlas.add("tip", t_tip)
    atlas.add("stripe", t_stripe)
    atlas.add("neon", t_neon)
    atlas.add("plate", t_plate, wide=True)
    atlas.add("tread_mud", t_tread_mud)
    atlas.add("red", t_red)
    atlas.add("armour", t_armour)
    return atlas


# ------------------------------------------------------------------ mesh

def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def unit(a):
    length = math.sqrt(dot(a, a))
    return (a[0] / length, a[1] / length, a[2] / length) if length > 1e-9 else (0.0, 1.0, 0.0)


class Mesh:
    """Quads by part, each 4 x (x, y, z, u, v) and a normal, as CarMesh reads them."""

    def __init__(self, atlas):
        self.atlas = atlas
        self.parts = {}
        self.part = None
        self.inside = (0.0, 0.6, 0.0)
        self.paint_range = (0.0, 1.0)

    def begin(self, part, inside, paint_range=(0.0, 1.0)):
        """Starts a part. Faces are turned to look away from `inside`; paint is shaded between the two heights."""
        self.part = part
        self.inside = inside
        self.paint_range = paint_range
        self.parts.setdefault(part, [])

    def _uv_planar(self, pts, normal, material, density):
        x0, y0, w, h = self.atlas.rects[material]
        axis = max(range(3), key=lambda k: abs(normal[k]))
        a, b = [(2, 1), (0, 2), (0, 1)][axis]
        ca = [p[a] for p in pts]
        cb = [p[b] for p in pts]
        ext = max(max(ca) - min(ca), max(cb) - min(cb), 1e-6)
        scale = min(density, (min(w, h) - 6) / ext)
        return [((x0 + 3 + (p[a] - min(ca)) * scale) / ATLAS, (y0 + 3 + (max(cb) - p[b]) * scale) / ATLAS) for p in pts]

    def _uv_rect(self, material, turn=0):
        x0, y0, w, h = self.atlas.rects[material]
        inset = 0.6
        corners = [(x0 + inset, y0 + h - inset), (x0 + w - inset, y0 + h - inset), (x0 + w - inset, y0 + inset), (x0 + inset, y0 + inset)]
        corners = corners[turn:] + corners[:turn]
        return [(u / ATLAS, v / ATLAS) for u, v in corners]

    def _uv_paint(self, pts, normal):
        lo, hi = self.paint_range
        out = []
        for p in pts:
            t = min(1.0, max(0.0, (p[1] - lo) / max(hi - lo, 1e-6)))
            # Undersides sit in their own shadow
            v = 0.04 + 0.62 * (1 - t) + (0.3 if normal[1] < -0.5 else 0.0)
            out.append((0.5, min(0.97, v)))
        return out

    def quad(self, p0, p1, p2, p3, material, mode="planar", density=220.0, inside=None, turn=0, part=None, uvs=None):
        """
        Adds a face. `material` is an atlas tile, or "paint" for bodywork that takes the car's colour (it goes to
        <part>_paint). mode "rect" stretches the whole tile over the face: p0 gets its bottom left corner, and the
        rest follow round.
        """
        pts = [p0, p1, p2, p3]
        normal = unit(cross(sub(p1, p0), sub(p3, p0)))
        if normal == (0.0, 1.0, 0.0) and p0 == p1:
            normal = unit(cross(sub(p2, p1), sub(p3, p1)))
        centre = tuple(sum(p[k] for p in pts) / 4 for k in range(3))
        flip = dot(normal, sub(centre, inside or self.inside)) < 0
        if flip:
            normal = (-normal[0], -normal[1], -normal[2])
        name = part or self.part
        if material == "paint":
            uvs = self._uv_paint(pts, normal)
            name += "_paint"
        elif uvs is not None:
            x0, y0, w, h = self.atlas.rects[material]
            uvs = [((x0 + 1 + u * (w - 2)) / ATLAS, (y0 + 1 + v * (h - 2)) / ATLAS) for u, v in uvs]
        elif mode == "rect":
            uvs = self._uv_rect(material, turn)
        else:
            uvs = self._uv_planar(pts, normal, material, density)
        if flip:
            # Keep every face wound anticlockwise as seen from outside, for the layers that cull
            pts = pts[::-1]
            uvs = uvs[::-1]
        out = self.parts.setdefault(name, [])
        for p, uv in zip(pts, uvs):
            out.extend([round(p[0], 4), round(p[1], 4), round(p[2], 4), round(uv[0], 5), round(uv[1], 5)])
        out.extend([round(n, 3) for n in normal])

    def box(self, lo, hi, material, skip="", **kw):
        x0, y0, z0 = lo
        x1, y1, z1 = hi
        faces = {
            "u": ((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)),
            "d": ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)),
            "n": ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)),
            "s": ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)),
            "l": ((x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0)),
            "r": ((x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)),
        }
        centre = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
        for key, pts in faces.items():
            if key not in skip:
                self.quad(*pts, material, inside=centre, **kw)

    def loft(self, sections, materials, closed=False, caps=None, **kw):
        """Skins a row of sections, each a list of points; materials go by the strip between two points of a section."""
        count = len(sections[0])
        strips = count if closed else count - 1
        for a, b in zip(sections, sections[1:]):
            for i in range(strips):
                j = (i + 1) % count
                material = materials[i] if isinstance(materials, (list, tuple)) else materials
                if material is not None:
                    self.quad(a[i], b[i], b[j], a[j], material, **kw)
        if caps:
            for section in (sections[0], sections[-1]):
                centre = tuple(sum(p[k] for p in section) / count for k in range(3))
                for i in range(count if closed else count - 1):
                    j = (i + 1) % count
                    self.quad(section[i], section[j], centre, centre, caps, **dict({"inside": self.inside}, **kw))

    def tube(self, a, b, radius, material, segs=12, inward=False, radius_b=None, wrap=None, **kw):
        """
        A pipe from a to b. wrap "round" runs the tile's height round the pipe by which way each face looks, so a
        chrome tile reads as sky above and road below; "along" runs it from a to b.
        """
        kw.pop("inside", None)
        axis = unit(sub(b, a))
        side = unit(cross(axis, (0, 1, 0) if abs(axis[1]) < 0.9 else (1, 0, 0)))
        up = cross(side, axis)
        rb = radius if radius_b is None else radius_b
        ring_a = []
        ring_b = []
        for k in range(segs):
            ang = 2 * math.pi * k / segs
            c, s = math.cos(ang), math.sin(ang)
            ring_a.append(tuple(a[i] + (side[i] * c + up[i] * s) * radius for i in range(3)))
            ring_b.append(tuple(b[i] + (side[i] * c + up[i] * s) * rb for i in range(3)))
        for k in range(segs):
            j = (k + 1) % segs
            mid = tuple((a[i] + b[i]) / 2 for i in range(3))
            centre = tuple((ring_a[k][i] + ring_b[j][i]) / 2 for i in range(3))
            # Seen from inside, a barrel's faces look at its axis
            ref = tuple(2 * centre[i] - mid[i] for i in range(3)) if inward else mid
            uvs = None
            if wrap == "round":
                v0 = 0.5 - 0.5 * math.sin(2 * math.pi * k / segs)
                v1 = 0.5 - 0.5 * math.sin(2 * math.pi * (k + 1) / segs)
                uvs = [(0.1, v0), (0.1, v1), (0.9, v1), (0.9, v0)]
            elif wrap == "along":
                u0, u1 = k / segs, (k + 1) / segs
                uvs = [(u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)]
            self.quad(ring_a[k], ring_a[j], ring_b[j], ring_b[k], material, inside=ref, uvs=uvs, **kw)

    def disc(self, centre, normal, radius, material, up=(0, 1, 0), **kw):
        """A square carrying a round picture, facing along `normal`."""
        normal = unit(normal)
        side = unit(cross(up, normal))
        top = cross(normal, side)
        pts = []
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            pts.append(tuple(centre[i] + (side[i] * sx + top[i] * sy) * radius for i in range(3)))
        behind = tuple(centre[i] - normal[i] for i in range(3))
        self.quad(*pts, material, mode="rect", inside=behind, **kw)


# ------------------------------------------------------------------ bumpers

def bumper_path(front):
    """Plan of a bumper from the left wheel arch round the corner to the right one: (x, z, outward x, outward z)."""
    face = FRONT_FACE if front else REAR_FACE
    start = FRONT_FROM if front else REAR_FROM
    sign = 1 if front else -1
    half = [
        (BUMPER_SIDE, start, 1.0, 0.0),
        (BUMPER_SIDE, face - sign * 0.26, 1.0, 0.0),
        (0.985, face - sign * 0.12, 0.86, 0.5 * sign),
        (0.92, face - sign * 0.035, 0.42, 0.9 * sign),
        (0.80, face, 0.0, 1.0 * sign),
        (0.60, face, 0.0, 1.0 * sign),
        (0.30, face, 0.0, 1.0 * sign),
    ]
    path = half + [(0.0, face, 0.0, 1.0 * sign)] + [(-x, z, -nx, nz) for x, z, nx, nz in reversed(half)]
    return path


def bumper(mesh, part, front, profile, materials):
    """Sweeps a profile of (height, how far it stands out) round the bumper path."""
    mesh.begin(part, (0.0, 0.45, 1.6 if front else -1.7), (0.15, BUMPER_TOP))
    sections = []
    for x, z, nx, nz in bumper_path(front):
        sections.append([(x + nx * d, y, z + nz * d) for y, d in profile])
    mesh.loft(sections, materials)
    # Close the ends at the wheel arches
    for section in (sections[0], sections[-1]):
        inner = [(p[0] * 0.93, p[1], p[2]) for p in section]
        for i in range(len(section) - 1):
            if materials[i] is not None:
                mesh.quad(section[i], section[i + 1], inner[i + 1], inner[i], materials[i])


def face_rect(mesh, front, x0, x1, y0, y1, material, proud=0.006, mode="rect", **kw):
    """A flat fitting on the middle of a bumper's face."""
    z = (FRONT_FACE + proud) if front else (REAR_FACE - proud)
    x0, x1 = min(x0, x1), max(x0, x1)
    # Somebody facing the nose has the car's left on their right; behind it, the other way about
    pts = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)] if front else [(x1, y0, z), (x0, y0, z), (x0, y1, z), (x1, y1, z)]
    mesh.quad(*pts, material, mode=mode, inside=(0, 0.45, 0), **kw)


def front_bumpers(mesh):
    # 1: the standard bumper with a deeper valance and a chin spoiler under it
    bumper(mesh, "bumper_front_1", True,
           [(BUMPER_TOP, -0.12), (BUMPER_TOP, 0.0), (0.47, 0.0), (0.45, -0.025), (0.27, -0.03), (0.235, 0.03), (0.195, 0.055), (0.185, -0.08)],
           ["plastic", "stripe", "plastic", "paint", "satin", "satin", "satin"])
    for side in (1, -1):
        face_rect(mesh, True, side * 0.60, side * 0.78, 0.486, 0.558, "amber")
    face_rect(mesh, True, -0.245, 0.245, 0.50, 0.60, "plate")
    face_rect(mesh, True, -0.50, 0.50, 0.30, 0.42, "mesh", proud=-0.02, mode="planar")

    # 2: a one-piece sport bumper in body colour, with a big intake, brake ducts, fog lamps and a carbon splitter
    bumper(mesh, "bumper_front_2", True,
           [(BUMPER_TOP, -0.12), (BUMPER_TOP, -0.012), (0.60, 0.0), (0.42, 0.0), (0.30, -0.02), (0.21, 0.0), (0.168, 0.075), (0.15, 0.075), (0.15, -0.1)],
           ["paint", "paint", "paint", "paint", "paint", "carbon", "carbon", "carbon"])
    for side in (1, -1):
        face_rect(mesh, True, side * 0.60, side * 0.78, 0.486, 0.558, "amber")
        face_rect(mesh, True, side * 0.50, side * 0.78, 0.235, 0.40, "mesh", mode="planar")
        face_rect(mesh, True, side * 0.56, side * 0.72, 0.27, 0.365, "fog", proud=0.012)
    face_rect(mesh, True, -0.42, 0.42, 0.225, 0.415, "mesh", mode="planar")
    face_rect(mesh, True, -0.245, 0.245, 0.47, 0.57, "plate")

    # 3: rally trim: the standard bumper, an alloy sump guard, and four lamps on a bar across the grille
    bumper(mesh, "bumper_front_3", True,
           [(BUMPER_TOP, -0.12), (BUMPER_TOP, 0.0), (0.47, 0.0), (0.45, -0.025), (0.30, -0.03), (0.25, 0.01), (0.16, -0.06), (0.15, -0.3)],
           ["plastic", "stripe", "plastic", "paint", "alloy", "alloy", "alloy"])
    for side in (1, -1):
        face_rect(mesh, True, side * 0.60, side * 0.78, 0.486, 0.558, "amber")
    face_rect(mesh, True, -0.245, 0.245, 0.33, 0.43, "plate", proud=-0.018)
    mesh.begin("bumper_front_3", (0, 0.66, 2.3))
    mesh.box((-0.52, BUMPER_TOP - 0.004, 2.27), (0.52, BUMPER_TOP + 0.022, 2.385), "satin")
    for x in (-0.37, -0.13, 0.13, 0.37):
        centre = (x, 0.775, 2.385)
        mesh.box((x - 0.012, BUMPER_TOP + 0.02, 2.36), (x + 0.012, 0.70, 2.39), "steel")
        mesh.tube((x, 0.775, 2.345), (x, 0.775, 2.435), 0.098, "satin", segs=14, inside=centre)
        mesh.tube((x, 0.775, 2.345), (x, 0.775, 2.30), 0.098, "satin", segs=14, radius_b=0.04, inside=centre)
        mesh.disc((x, 0.775, 2.437), (0, 0, 1), 0.098, "lamp")
        mesh.disc((x, 0.775, 2.441), (0, 0, 1), 0.098, "lamp_lit", part="bumper_front_3_glow")


def rear_bumpers(mesh):
    # 1: sport valance: the standard bumper carried down to a painted apron
    bumper(mesh, "bumper_rear_1", False,
           [(BUMPER_TOP, -0.12), (BUMPER_TOP, 0.0), (0.47, 0.0), (0.45, -0.025), (0.24, -0.03), (0.19, 0.0), (0.18, -0.1)],
           ["plastic", "stripe", "plastic", "paint", "satin", "satin"])
    for side in (1, -1):
        face_rect(mesh, False, side * 0.52, side * 0.74, 0.27, 0.33, "red_lens")

    # 2: a smooth painted bumper over a carbon diffuser with fins
    bumper(mesh, "bumper_rear_2", False,
           [(BUMPER_TOP, -0.12), (BUMPER_TOP, -0.012), (0.60, 0.0), (0.40, 0.0), (0.36, -0.03), (0.20, -0.05), (0.15, -0.16), (0.15, -0.3)],
           ["paint", "paint", "paint", "paint", "carbon", "carbon", "carbon"])
    mesh.begin("bumper_rear_2", (0, 0.5, -2.2))
    for x in (-0.3, -0.1, 0.1, 0.3):
        mesh.box((x - 0.008, 0.13, REAR_FACE - 0.05), (x + 0.008, 0.335, REAR_FACE + 0.22), "carbon")
    for side in (1, -1):
        face_rect(mesh, False, side * 0.56, side * 0.80, 0.44, 0.50, "red_lens")
    face_rect(mesh, False, -0.07, 0.07, 0.385, 0.435, "red_lens")


# ------------------------------------------------------------------ skirts and arches

def skirt(mesh, part, depth, flare):
    for side in (1, -1):
        mesh.begin(part, (side * 0.7, 0.27, 0.0), (0.16, 0.36))
        profile = [(1.0, 0.345), (1.0 + flare, 0.325), (1.01 + flare, 0.26), (0.995 + flare, 0.24 - depth), (0.93, 0.235 - depth)]
        sections = []
        for z, squeeze in ((SILL_FROM - 0.012, 0.0), (SILL_FROM + 0.05, 1.0), (SILL_TO - 0.05, 1.0), (SILL_TO + 0.012, 0.0)):
            sections.append([(side * (0.955 + (x - 0.955) * (0.35 + 0.65 * squeeze)), y, z) for x, y in profile])
        mesh.loft(sections, ["paint", "paint", "paint", "satin"], caps="paint")


def arches(mesh, part):
    """Flared wheel arches, riveted on over the standard ones."""
    for side in (1, -1):
        for zc in (AXLE_FRONT, AXLE_REAR):
            mesh.begin(part, (side * 0.8, WHEEL_Y, zc), (0.3, 0.95))
            sections = []
            steps = 12
            for k in range(steps + 1):
                ang = math.radians(8 + 164 * k / steps)
                # The flare stands proudest over the top of the wheel and fades into the body at either end
                swell = math.sin(math.pi * k / steps) ** 0.6
                ring = []
                for radius, out in ((0.565, 0.0), (0.50, 0.05 + 0.035 * swell), (0.455, 0.055 + 0.035 * swell), (0.44, 0.0)):
                    ring.append((side * (1.0 + out), WHEEL_Y + radius * math.sin(ang), zc + radius * math.cos(ang)))
                sections.append(ring)
            mesh.loft(sections, ["paint", "paint", "satin"])


# ------------------------------------------------------------------ spoilers

def spoilers(mesh):
    # 1: roof spoiler, carried on the tailgate over the rear window
    mesh.begin("spoiler_1", (0, 1.68, -1.75), (1.62, 1.72))
    sections = []
    for x, tuck in ((-0.83, 0.03), (-0.78, 0.0), (0.0, -0.012), (0.78, 0.0), (0.83, 0.03)):
        sections.append([(x, ROOF_Y + 0.004, ROOF_END + 0.05), (x, ROOF_Y + 0.022, -1.80 + tuck), (x, ROOF_Y + 0.016, -1.925 + tuck * 2),
                         (x, ROOF_Y - 0.012, -1.93 + tuck * 2), (x, ROOF_Y - 0.034, ROOF_END - 0.02)])
    mesh.loft(sections, ["paint", "paint", "satin", "satin"], caps="paint")

    # 2: ducktail, swept up off the tailgate under the glass
    mesh.begin("spoiler_2", (0, 1.15, -2.2), (1.08, 1.28))
    sections = []
    for x, tuck in ((-0.93, 0.05), (-0.86, 0.0), (0.0, -0.015), (0.86, 0.0), (0.93, 0.05)):
        sections.append([(x, 1.185, -2.085), (x, 1.245 - tuck * 0.4, -2.30 + tuck), (x, 1.268 - tuck * 0.6, -2.415 + tuck * 1.6),
                         (x, 1.238 - tuck * 0.6, -2.42 + tuck * 1.6), (x, 1.12, -2.215), (x, 1.06, -2.19)])
    mesh.loft(sections, ["paint", "paint", "satin", "paint", "paint"], caps="paint")

    # 3: a carbon wing on alloy uprights
    mesh.begin("spoiler_3", (0, 1.853, -2.21))
    sections = []
    for x in (-0.93, -0.5, 0.0, 0.5, 0.93):
        sections.append([(x, 1.842, -2.02), (x, 1.878, -2.14), (x, 1.876, -2.30), (x, 1.862, -2.40), (x, 1.838, -2.31), (x, 1.826, -2.12)])
    mesh.loft(sections, "carbon", closed=True, density=300)
    # A gurney flap along the trailing edge
    mesh.box((-0.93, 1.862, -2.408), (0.93, 1.895, -2.398), "satin")
    for side in (1, -1):
        mesh.box((side * 0.93, 1.77, -2.44), (side * 0.945, 1.94, -1.99), "carbon", density=300)
        x = side * 0.44
        mesh.loft([[(x - 0.014, 1.16, -2.10), (x - 0.014, 1.16, -2.21), (x - 0.014, 1.83, -2.30), (x - 0.014, 1.83, -2.12)],
                   [(x + 0.014, 1.16, -2.10), (x + 0.014, 1.16, -2.21), (x + 0.014, 1.83, -2.30), (x + 0.014, 1.83, -2.12)]],
                  "alloy", closed=True, caps="alloy", inside=(x, 1.5, -2.18))
        mesh.box((x - 0.05, 1.15, -2.24), (x + 0.05, 1.172, -2.07), "satin")


# ------------------------------------------------------------------ bonnet

def on_bonnet(s, x, h):
    """A point on the bonnet: s from its rear edge (0) to its nose (1), x across, h above the skin."""
    y = BONNET_REAR[0] + (BONNET_FRONT[0] - BONNET_REAR[0]) * s
    z = BONNET_REAR[1] + (BONNET_FRONT[1] - BONNET_REAR[1]) * s
    return (x, y + h, z)


def bonnets(mesh):
    # 1: louvred vents either side
    mesh.begin("bonnet_1", (0, 0.9, 1.7))
    for side in (1, -1):
        x0, x1 = side * 0.28, side * 0.66
        s0, s1, h = 0.26, 0.66, 0.02
        for a, b in (((x0, s0), (x1, s0)), ((x1, s0), (x1, s1)), ((x1, s1), (x0, s1)), ((x0, s1), (x0, s0))):
            mesh.quad(on_bonnet(a[1], a[0], h), on_bonnet(b[1], b[0], h), on_bonnet(b[1], b[0] * 1.0, 0.0 - 0.01), on_bonnet(a[1], a[0], 0.0 - 0.01), "satin")
        mesh.quad(on_bonnet(s1, x0, h), on_bonnet(s1, x1, h), on_bonnet(s0, x1, h), on_bonnet(s0, x0, h), "louvre", mode="rect", turn=0 if side > 0 else 1)

    # 2: a ram-air scoop down the middle
    mesh.begin("bonnet_2", (0, 0.95, 1.7), (1.0, 1.2))
    rear, front = 0.16, 0.66
    base, top, high = 0.30, 0.24, 0.085
    r_l, r_r = on_bonnet(rear, base * 0.75, 0.004), on_bonnet(rear, -base * 0.75, 0.004)
    b_l, b_r = on_bonnet(front, base, 0.004), on_bonnet(front, -base, 0.004)
    t_l, t_r = on_bonnet(front, top, high), on_bonnet(front, -top, high)
    m_l, m_r = on_bonnet(0.42, top * 0.95, high * 0.8), on_bonnet(0.42, -top * 0.95, high * 0.8)
    bm_l, bm_r = on_bonnet(0.42, base * 0.9, 0.004), on_bonnet(0.42, -base * 0.9, 0.004)
    mesh.quad(r_l, r_r, m_r, m_l, "paint")
    mesh.quad(m_l, m_r, t_r, t_l, "paint")
    mesh.quad(r_l, r_l, m_l, bm_l, "paint")
    mesh.quad(bm_l, m_l, t_l, b_l, "paint")
    mesh.quad(r_r, r_r, m_r, bm_r, "paint")
    mesh.quad(bm_r, m_r, t_r, b_r, "paint")
    mesh.quad(b_r, b_l, t_l, t_r, "mesh", inside=(0, 1.0, 1.6))
    lip = 0.012
    mesh.quad(t_l, t_r, on_bonnet(front + 0.012, -top, high - lip), on_bonnet(front + 0.012, top, high - lip), "satin")


# ------------------------------------------------------------------ wheels

def pol(radius, ang, x):
    return (x, radius * math.cos(ang), radius * math.sin(ang))


RIM_R = 0.264
BARREL_R = 0.256


def tyre(mesh, tread="tread"):
    mesh.begin("tyre", (0, 0, 0))
    segs = 28
    for k in range(segs):
        a0 = 2 * math.pi * k / segs
        a1 = 2 * math.pi * (k + 1) / segs
        # Tread, then a rounded shoulder either side
        mesh.quad(pol(TYRE_R, a0, -0.092), pol(TYRE_R, a0, 0.092), pol(TYRE_R, a1, 0.092), pol(TYRE_R, a1, -0.092), tread, mode="rect")
        for side in (1, -1):
            mesh.quad(pol(TYRE_R, a0, side * 0.092), pol(TYRE_R - 0.022, a0, side * (TYRE_HALF + 0.004)), pol(TYRE_R - 0.022, a1, side * (TYRE_HALF + 0.004)),
                      pol(TYRE_R, a1, side * 0.092), "rubber")
    for side in (1, -1):
        mesh.disc((side * (TYRE_HALF + 0.003), 0, 0), (side, 0, 0), TYRE_R, "sidewall")


def rim_base(mesh, part, face_x, hub_r=0.062, lip_x=0.108):
    mesh.begin(part, (0, 0, 0))
    mesh.tube((-0.10, 0, 0), (lip_x, 0, 0), BARREL_R, "alloy_dark", segs=20, inward=True)
    mesh.disc((-0.045, 0, 0), (1, 0, 0), BARREL_R, "back")
    mesh.disc((-0.10, 0, 0), (-1, 0, 0), BARREL_R, "back")
    mesh.disc((lip_x + 0.002, 0, 0), (1, 0, 0), RIM_R, "lip")
    mesh.tube((face_x - 0.05, 0, 0), (face_x + 0.014, 0, 0), hub_r * 0.92, "alloy", segs=12)
    mesh.disc((face_x + 0.016, 0, 0), (1, 0, 0), hub_r, "hub")


def spoke(mesh, a_hub, a_rim, r_hub, r_rim, w_hub, w_rim, x_hub, x_rim, depth=0.032):
    c0 = pol(r_hub, a_hub, x_hub)
    c1 = pol(r_rim, a_rim, x_rim)
    along = unit((0, c1[1] - c0[1], c1[2] - c0[2]))
    perp = (0, -along[2], along[1])
    f = [tuple(c0[i] + perp[i] * w_hub / 2 for i in range(3)), tuple(c0[i] - perp[i] * w_hub / 2 for i in range(3)),
         tuple(c1[i] - perp[i] * w_rim / 2 for i in range(3)), tuple(c1[i] + perp[i] * w_rim / 2 for i in range(3))]
    back = [(p[0] - depth, p[1], p[2]) for p in f]
    middle = tuple((c0[i] + c1[i]) / 2 - (depth / 2 if i == 0 else 0) for i in range(3))
    mesh.quad(f[0], f[1], f[2], f[3], "alloy", inside=middle, density=400)
    mesh.quad(f[0], f[3], back[3], back[0], "alloy_dark", inside=middle)
    mesh.quad(f[1], f[2], back[2], back[1], "alloy_dark", inside=middle)


def wheels(mesh, tread="tread"):
    tyre(mesh, tread)
    tau = 2 * math.pi

    # 1: five broad spokes
    rim_base(mesh, "rim_1", 0.07)
    for k in range(5):
        a = tau * k / 5 + 0.3
        spoke(mesh, a, a, 0.03, 0.25, 0.085, 0.052, 0.07, 0.098)

    # 2: cross-spoke mesh inside a deep polished lip
    rim_base(mesh, "rim_2", 0.062, hub_r=0.07)
    for k in range(12):
        a = tau * k / 12
        for lean in (0.3, -0.3):
            spoke(mesh, a, a + lean, 0.062, 0.212, 0.017, 0.015, 0.062, 0.072, depth=0.02)
    mesh.tube((0.072, 0, 0), (0.108, 0, 0), 0.214, "alloy", segs=20, inward=True, radius_b=BARREL_R)

    # 3: deep dish with four fat spokes
    rim_base(mesh, "rim_3", 0.03, hub_r=0.066)
    for k in range(4):
        a = tau * k / 4 + tau / 8
        spoke(mesh, a, a, 0.03, 0.205, 0.10, 0.125, 0.03, 0.036, depth=0.03)
    mesh.tube((0.03, 0, 0), (0.108, 0, 0), 0.20, "alloy", segs=20, inward=True, radius_b=BARREL_R)

    # 4: turbine blades
    rim_base(mesh, "rim_4", 0.066)
    for k in range(12):
        a = tau * k / 12
        spoke(mesh, a, a + 0.46, 0.058, 0.25, 0.026, 0.05, 0.066, 0.096, depth=0.03)

    # 5: eight stubby spokes round a solid centre
    rim_base(mesh, "rim_5", 0.078, hub_r=0.115)
    for k in range(8):
        a = tau * k / 8
        spoke(mesh, a, a, 0.10, 0.25, 0.056, 0.042, 0.078, 0.096, depth=0.04)


def brakes(mesh):
    """Disc and caliper behind an alloy wheel; they do not turn with it."""
    for level, (radius, disc, caliper) in enumerate(((0.172, "disc", "caliper_grey"), (0.19, "disc", "caliper_black"),
                                                      (0.205, "disc_grooved", "caliper_red"), (0.218, "disc_drilled", "caliper_yellow"))):
        part = "brake_%d" % level
        mesh.begin(part, (0, 0, 0))
        mesh.disc((0.0, 0, 0), (1, 0, 0), radius, disc)
        mesh.tube((-0.012, 0, 0), (0.0, 0, 0), radius, "steel", segs=16)
        # The caliper sits over the rear of the disc
        span = 0.5 + 0.06 * level
        sections = []
        for k in range(5):
            ang = 1.5 * math.pi + (k / 4 - 0.5) * span * 2
            sections.append([pol(radius * 0.55, ang, 0.006), pol(radius * 0.55, ang, 0.034), pol(radius + 0.016, ang, 0.034), pol(radius + 0.016, ang, -0.02)])
        middle = pol(radius * 0.8, 1.5 * math.pi, 0.01)
        mesh.loft(sections[:3], [caliper, "caliper_grey" if level == 0 else caliper, caliper], inside=middle, caps=caliper)
        mesh.loft(sections[2:], [caliper, caliper, caliper], inside=middle, caps=caliper)
        mesh.quad(sections[1][1], sections[3][1], sections[3][2], sections[1][2], caliper, mode="rect", inside=middle)


# ------------------------------------------------------------------ exhausts

def exhausts(mesh):
    silencer = ((-0.62, 0.275, -2.27), (-0.34, 0.425, -1.82))

    # 1: sport silencer with one polished tailpipe
    mesh.begin("exhaust_1", (-0.48, 0.35, -2.05))
    mesh.box(*silencer, "steel")
    mesh.tube((-0.48, 0.325, -2.27), (-0.48, 0.325, -2.47), 0.052, "chrome", wrap="round")
    mesh.disc((-0.48, 0.325, -2.471), (0, 0, -1), 0.052, "tip")

    # 2: twin tailpipes
    mesh.begin("exhaust_2", (-0.48, 0.35, -2.05))
    mesh.box(*silencer, "steel")
    for x in (-0.545, -0.435):
        mesh.tube((x, 0.32, -2.27), (x, 0.32, -2.475), 0.045, "chrome", wrap="round")
        mesh.disc((x, 0.32, -2.476), (0, 0, -1), 0.045, "tip")

    # 3: straight through to a big burnt-titanium megaphone
    mesh.begin("exhaust_3", (-0.48, 0.33, -2.1))
    mesh.tube((-0.48, 0.33, -1.80), (-0.48, 0.325, -2.26), 0.036, "steel", inside=(-0.48, 0.33, -2.0))
    mesh.tube((-0.48, 0.325, -2.24), (-0.48, 0.34, -2.50), 0.05, "titanium", radius_b=0.078, wrap="along")
    mesh.disc((-0.48, 0.34, -2.501), (0, 0.06, -1), 0.078, "tip")


# ------------------------------------------------------------------ underglow

def neon(mesh):
    mesh.begin("neon", (0, 0.5, 0))
    y = 0.215
    for side in (1, -1):
        mesh.box((side * 0.86 - 0.014, y - 0.014, -1.0), (side * 0.86 + 0.014, y + 0.014, 0.9), "neon")
    mesh.box((-0.72, y - 0.014, 1.93), (0.72, y + 0.014, 1.958), "neon")
    mesh.box((-0.72, y - 0.014, -2.06), (0.72, y + 0.014, -2.032), "neon")


# ------------------------------------------------------------------ paint finishes and liveries

def save(image, name):
    path = os.path.join(ENTITY_TEX, name)
    image.save(path, optimize=True)
    return path


def paint_shade():
    """Shading for painted parts: bright where they face the sky, darkening down their flanks and underneath."""
    v = np.interp(np.linspace(0, 1, 64), [0, 0.1, 0.55, 0.7, 1.0], [255, 252, 232, 205, 150])
    data = np.zeros((64, 16, 4), dtype=np.uint8)
    data[..., :3] = v[:, None, None]
    data[..., 3] = 255
    return Image.fromarray(data, "RGBA")


def flake():
    """Metallic paint: fine bright flakes, most of them faint, a few catching the light."""
    size = 128
    rng = np.random.RandomState(7)
    alpha = np.zeros((size, size))
    fine = rng.rand(size, size)
    alpha += np.where(fine > 0.80, (fine - 0.80) * 260, 0)
    for _ in range(140):
        x, y = rng.randint(0, size, 2)
        alpha[y, x] = rng.randint(150, 255)
        if rng.rand() < 0.3:
            alpha[y, (x + 1) % size] = max(alpha[y, (x + 1) % size], 90)
            alpha[(y + 1) % size, x] = max(alpha[(y + 1) % size, x], 90)
    # A soft sheen running across it, so the flakes thin out and gather
    yy, xx = np.mgrid[0:size, 0:size]
    alpha *= 0.65 + 0.35 * np.sin((xx + yy) / size * 2 * math.pi)
    data = np.zeros((size, size, 4), dtype=np.uint8)
    data[..., :3] = 255
    data[..., 3] = np.clip(alpha, 0, 255)
    return Image.fromarray(data, "RGBA")


def chrome_map():
    """What polished metal reflects, by which way it faces: sky above, a dark horizon, the ground below."""
    h = 256
    stops = [(0.0, (120, 165, 235)), (0.22, (190, 215, 250)), (0.40, (250, 252, 255)), (0.47, (255, 255, 255)), (0.50, (40, 42, 50)),
             (0.56, (70, 66, 62)), (0.75, (150, 142, 132)), (1.0, (215, 208, 198))]
    v = np.linspace(0, 1, h)
    data = np.zeros((h, 64, 4), dtype=np.uint8)
    for c in range(3):
        data[..., c] = np.interp(v, [s[0] for s in stops], [s[1][c] for s in stops])[:, None]
    # Clouds in the sky half, to break up the bands
    rng = np.random.RandomState(3)
    cloud = np.asarray(Image.fromarray((rng.rand(h, 64) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5)), dtype=float) - 128
    data[: h // 2, :, :3] = np.clip(data[: h // 2, :, :3] + cloud[: h // 2, :, None] * 0.5, 0, 255)
    data[..., 3] = 255
    return Image.fromarray(data, "RGBA")


def glow():
    """The pool of light underglow tubes throw on the road: brightest under the sills, fading out past them."""
    w, h = 128, 256
    y, x = np.mgrid[0:h, 0:w]
    dx = np.abs(x - (w - 1) / 2) / (w / 2)
    dy = np.abs(y - (h - 1) / 2) / (h / 2)
    # Distance outside a rounded rectangle the size of the car's floor
    ox = np.maximum(dx - 0.42, 0) / 0.58
    oy = np.maximum(dy - 0.62, 0) / 0.38
    out = np.hypot(ox, oy)
    edge = np.exp(-(out * 2.6) ** 2)
    core = np.clip(1 - np.maximum(np.abs(dx - 0.42) / 0.5, 0) , 0, 1) * 0.35
    a = np.clip(edge * (0.55 + core), 0, 1) * np.clip(1 - out, 0, 1)
    # Drawn with light added to the road, which takes no notice of alpha: the brightness is in the colour
    data = np.zeros((h, w, 4), dtype=np.uint8)
    data[..., :3] = (a * 255).astype(np.uint8)[..., None]
    data[..., 3] = 255
    return Image.fromarray(data, "RGBA")


def livery_top(kind):
    """Seen from above: u across the car (0 is its right side), repeated along it."""
    w = 256
    image = Image.new("RGBA", (w, 16), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)
    if kind == "twin":
        for centre in (0.44, 0.56):
            draw.rectangle((int((centre - 0.045) * w), 0, int((centre + 0.045) * w), 15), fill=(255, 255, 255, 255))
    else:
        draw.rectangle((int(0.60 * w), 0, int(0.72 * w), 15), fill=(255, 255, 255, 255))
        draw.rectangle((int(0.735 * w), 0, int(0.75 * w), 15), fill=(255, 255, 255, 255))
    return image


def livery_roof():
    size = 128
    y, x = np.mgrid[0:size, 0:size]
    check = ((x // 16) + (y // 16)) % 2 == 0
    data = np.zeros((size, size, 4), dtype=np.uint8)
    data[..., :3] = 255
    data[..., 3] = np.where(check, 255, 0)
    return Image.fromarray(data, "RGBA")


def livery_side(kind):
    """
    Down the flank, v from the roof (0) to the sill (1). The upper half is the right-hand side of the car, u from
    tail (0) to nose (1); the lower half the left-hand side, nose first, so that lettering reads on both.
    """
    w, h = 1024, 256
    scale = 2
    image = Image.new("RGBA", (w * scale, h * scale), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)
    lettering = None
    if kind == "rally":
        # A broad band and a pinstripe along the doors, stepping up over the rear wheel arch to the tail
        for pts in ([(716, 198), (716, 174), (300, 174), (244, 130), (30, 130), (30, 154), (230, 154), (286, 198)],
                    [(716, 166), (716, 160), (306, 160), (250, 116), (30, 116), (30, 122), (246, 122), (302, 166)]):
            draw.polygon([(x * scale, y * scale) for x, y in pts], fill=(255, 255, 255, 255))
        lettering = ("GTI 16V", 520, 141, 26)
    else:
        # Flames licking back from the front wheel arch
        rng = np.random.RandomState(11)
        for layer, colour in enumerate(((226, 60, 20, 255), (248, 150, 24, 255), (255, 226, 80, 255))):
            shrink = 1 - layer * 0.22
            for tongue in range(7):
                root_y = 120 + tongue * 13 + rng.randint(-4, 5)
                length = (430 - abs(tongue - 3) * 70 + rng.randint(-30, 30)) * shrink
                width = (30 - abs(tongue - 3) * 3) * shrink
                tip_y = root_y - 34 + tongue * 9 + rng.randint(-12, 12)
                root_x = 712
                pts = []
                steps = 24
                for k in range(steps + 1):
                    t = k / steps
                    wave = math.sin(t * math.pi * 2.2 + tongue) * 10 * t
                    pts.append((root_x - length * t, root_y + (tip_y - root_y) * t + wave - width * (1 - t) ** 0.7))
                for k in range(steps, -1, -1):
                    t = k / steps
                    wave = math.sin(t * math.pi * 2.2 + tongue) * 10 * t
                    pts.append((root_x - length * t, root_y + (tip_y - root_y) * t + wave + width * (1 - t) ** 0.7))
                draw.polygon([(x * scale, y * scale) for x, y in pts], fill=colour)
            draw.ellipse(((690 - 30 * shrink) * scale, (165 - 70 * shrink) * scale, 728 * scale, (165 + 62 * shrink) * scale), fill=colour)
    right = image.resize((w, h), Image.LANCZOS)
    left = right.transpose(Image.FLIP_LEFT_RIGHT)
    if lettering:
        text, x, y, size = lettering
        ImageDraw.Draw(right).text((x, y), text, font=font(size), fill=(255, 255, 255, 255), anchor="mm")
        ImageDraw.Draw(left).text((w - x, y), text, font=font(size), fill=(255, 255, 255, 255), anchor="mm")
    both = Image.new("RGBA", (w, h * 2), (255, 255, 255, 0))
    both.paste(right, (0, 0))
    both.paste(left, (0, h))
    return both


# ------------------------------------------------------------------ fleet cars, fitted to their own meshes

class Stock:
    """A fleet vehicle's mesh as tools/gen_fleet.py wrote it, to measure and fit parts to."""

    def __init__(self, vehicle):
        with open(os.path.join(ASSETS, "models", "entity", vehicle + ".json")) as src:
            data = json.load(src)
        self.parts = data["parts"]
        self.anchors = data["anchors"]

    def quads(self, names):
        for name in names:
            d = self.parts.get(name, ())
            for q in range(len(d) // 23):
                yield [tuple(d[q * 23 + v * 5: q * 23 + v * 5 + 3]) for v in range(4)], tuple(d[q * 23 + 20: q * 23 + 23])

    def bounds(self, names):
        pts = [p for quad, _ in self.quads(names) for p in quad]
        return tuple(min(p[k] for p in pts) for k in range(3)), tuple(max(p[k] for p in pts) for k in range(3))

    def cut(self, names, axis, at, lo, hi):
        """Where the edges of these parts cross the plane axis = at, between the heights lo and hi."""
        out = []
        for quad, _ in self.quads(names):
            for i in range(4):
                a, b = quad[i], quad[(i + 1) % 4]
                da, db = a[axis] - at, b[axis] - at
                if da * db > 0 or da == db:
                    continue
                t = da / (da - db)
                p = tuple(a[k] + (b[k] - a[k]) * t for k in range(3))
                if lo <= p[1] <= hi:
                    out.append(p)
        return out

    def end(self, names, x, lo, hi, sign):
        """How far forward (sign 1) or back (-1) the parts reach at this x, or None."""
        pts = self.cut(names, 0, x, lo, hi)
        return max(sign * p[2] for p in pts) * sign if pts else None

    def side(self, names, z, lo, hi, default):
        pts = self.cut(names, 2, z, lo, hi)
        return max(abs(p[0]) for p in pts) if pts else default

    def height(self, names, x, z, default=None):
        """Height of the highest upward face over this point."""
        best = None
        for quad, normal in self.quads(names):
            if normal[1] < 0.2:
                continue
            for (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) in ((quad[0], quad[1], quad[2]), (quad[0], quad[2], quad[3])):
                det = (z1 - z2) * (x0 - x2) + (x2 - x1) * (z0 - z2)
                if abs(det) < 1e-9:
                    continue
                a = ((z1 - z2) * (x - x2) + (x2 - x1) * (z - z2)) / det
                b = ((z2 - z0) * (x - x2) + (x0 - x2) * (z - z2)) / det
                c = 1 - a - b
                if min(a, b, c) >= -1e-6:
                    y = a * y0 + b * y1 + c * y2
                    best = y if best is None else max(best, y)
        return default if best is None else best


def outline(stock, names, lo, hi, sign, half, count=17):
    """Plan of a bumper between two heights: (x, z of its face), the same on both sides."""
    xs = [half * (2 * k / (count - 1) - 1) for k in range(count)]
    zs = [stock.end(names, x * 0.999 + 1e-4, lo, hi, sign) for x in xs]
    for i in range(count):
        pair = [z for z in (zs[i], zs[count - 1 - i]) if z is not None]
        zs[i] = max(sign * z for z in pair) * sign if pair else None
    known = [(x, z) for x, z in zip(xs, zs) if z is not None]
    return [(x, z if z is not None else float(np.interp(x, [k[0] for k in known], [k[1] for k in known]))) for x, z in zip(xs, zs)]


def at(line, x):
    return float(np.interp(x, [p[0] for p in line], [p[1] for p in line]))


def splitter(mesh, part, line, y, reach, back, material):
    """A flat blade under the nose, following its plan."""
    half = line[-1][0]
    mesh.begin(part, (0.0, y - 0.01, min(z for _, z in line) - 0.5))
    sections = []
    for x, z in line:
        out = reach * (1 - 0.6 * (abs(x) / half) ** 4)
        sections.append([(x, y, z - back), (x, y, z + out), (x, y - 0.02, z + out), (x, y - 0.02, z - back)])
    mesh.loft(sections, material, density=300)


def coupe_front(mesh, stock):
    names = ["bumper_front", "bumper_front_paint"]
    lo, hi = stock.bounds(names)
    half = hi[0] * 0.95
    yb, yt = lo[1], hi[1]
    line = outline(stock, names, yb, yb + 0.2, 1, half)

    # 1: a chin spoiler under the standard nose
    splitter(mesh, "bumper_front_1", line, yb + 0.004, 0.055, 0.14, "satin")

    # 2: a carbon splitter on stays, with end plates
    splitter(mesh, "bumper_front_2", line, yb + 0.004, 0.11, 0.16, "carbon")
    for side in (1, -1):
        x, z = line[-1] if side > 0 else line[0]
        mesh.begin("bumper_front_2", (x - side * 0.2, yb + 0.04, z - 0.1))
        mesh.box((min(x, x + side * 0.014), yb - 0.02, z - 0.18), (max(x, x + side * 0.014), yb + 0.11, z + 0.06), "carbon", density=300)
        xr = side * half * 0.45
        zr = at(line, xr)
        mesh.tube((xr, yb, zr + 0.085), (xr, yb + 0.15, zr + 0.012), 0.008, "steel", segs=6)

    # 3: rally trim: an alloy sump guard, and four lamps on a bar across the nose
    zc = at(line, 0.0)
    mesh.begin("bumper_front_3", (0.0, yb + 0.15, zc - 0.25))
    guard = [[(x, yb + 0.05, z + 0.012), (x, yb - 0.01, z + 0.02), (x, yb - 0.045, z - 0.30)] for x, z in line if abs(x) <= half * 0.62]
    mesh.loft(guard, "alloy")
    zf = stock.end(names + ["bonnet_paint", "body_paint"], 0.0, yt - 0.08, yt + 0.02, 1) or zc
    mesh.begin("bumper_front_3", (0.0, yt + 0.008, zf))
    mesh.box((-0.5, yt - 0.005, zf - 0.03), (0.5, yt + 0.02, zf + 0.075), "satin")
    yc = yt + 0.118
    for x in (-0.37, -0.13, 0.13, 0.37):
        mesh.box((x - 0.012, yt + 0.02, zf + 0.035), (x + 0.012, yt + 0.045, zf + 0.065), "steel")
        mesh.tube((x, yc, zf + 0.03), (x, yc, zf + 0.12), 0.098, "satin", segs=14)
        mesh.tube((x, yc, zf + 0.03), (x, yc, zf - 0.015), 0.098, "satin", segs=14, radius_b=0.04)
        mesh.disc((x, yc, zf + 0.122), (0, 0, 1), 0.098, "lamp")
        mesh.disc((x, yc, zf + 0.126), (0, 0, 1), 0.098, "lamp_lit", part="bumper_front_3_glow")


def coupe_rear(mesh, stock):
    names = ["bumper_rear", "bumper_rear_paint"]
    lo, hi = stock.bounds(names)
    half = hi[0] * 0.95
    yb = lo[1]
    line = outline(stock, names, yb, yb + 0.2, -1, half)
    inside = (0.0, yb + 0.05, max(z for _, z in line) + 0.6)

    # 1: a painted valance carried down under the bumper
    mesh.begin("bumper_rear_1", inside, (yb - 0.14, yb + 0.03))
    mesh.loft([[(x, yb + 0.012, z - 0.004), (x, yb - 0.075, z - 0.008), (x, yb - 0.125, z + 0.03), (x, yb - 0.13, z + 0.15)] for x, z in line],
              ["paint", "satin", "satin"])

    # 2: a carbon diffuser with fins
    mesh.begin("bumper_rear_2", inside, (yb - 0.06, yb + 0.03))
    mesh.loft([[(x, yb + 0.012, z - 0.004), (x, yb - 0.03, z - 0.008), (x, yb - 0.13, z + 0.035), (x, yb - 0.15, z + 0.42)] for x, z in line],
              ["paint", "carbon", "carbon"], density=300)
    for x in (-0.33, -0.11, 0.11, 0.33):
        z = at(line, x)
        mesh.box((x - 0.008, yb - 0.175, z - 0.03), (x + 0.008, yb - 0.04, z + 0.30), "carbon", density=300)


def wide_arches(mesh, stock, wheels, radius, part, wide, shell, materials):
    """A flare laid over each wheel opening, both sides, standing off whatever the wing does there."""
    for side in (1, -1):
        for wheel in wheels:
            cy, cz = wheel[1], wheel[2]
            mesh.begin(part, (side * (wide - 0.25), cy, cz), (cy - 0.1, cy + radius + 0.2))
            sections = []
            steps = 12
            for k in range(steps + 1):
                ang = math.radians(10 + 160 * k / steps)
                swell = math.sin(math.pi * k / steps) ** 0.6
                ring = []
                for r, out in ((radius + 0.20, 0.0), (radius + 0.125, 0.04 + 0.03 * swell), (radius + 0.08, 0.045 + 0.03 * swell), (radius + 0.065, -0.01)):
                    y, z = cy + r * math.sin(ang), cz + r * math.cos(ang)
                    skin = stock.side(shell + ["bumper_front_paint", "bumper_rear_paint"], z, y - 0.05, y + 0.05, wide)
                    ring.append((side * (skin + out), y, z))
                sections.append(ring)
            mesh.loft(sections, materials)


def coupe_skirts(mesh, stock, wheels, radius):
    shell = ["body_paint", "door_l_paint", "door_r_paint"]
    yb = stock.bounds(["body_paint"])[0][1]
    z0 = wheels[2][2] + radius + 0.09
    z1 = wheels[0][2] - radius - 0.09
    wide = stock.side(shell, (z0 + z1) / 2, yb, yb + 0.14, 1.0)
    for part, depth, flare in (("skirts_1", 0.035, 0.026), ("skirts_2", 0.05, 0.045)):
        for side in (1, -1):
            mesh.begin(part, (side * (wide - 0.3), yb + 0.03, 0.0), (yb - 0.08, yb + 0.12))
            profile = [(wide, yb + 0.105), (wide + flare, yb + 0.085), (wide + 0.01 + flare, yb + 0.02), (wide - 0.005 + flare, yb - depth), (wide - 0.07, yb - 0.005 - depth)]
            sections = []
            for z, squeeze in ((z0 - 0.012, 0.0), (z0 + 0.05, 1.0), (z1 - 0.05, 1.0), (z1 + 0.012, 0.0)):
                sections.append([(side * (wide - 0.045 + (x - wide + 0.045) * (0.35 + 0.65 * squeeze)), y, z) for x, y in profile])
            mesh.loft(sections, ["paint", "paint", "paint", "satin"], caps="paint")
    wide_arches(mesh, stock, (wheels[0], wheels[2]), radius, "skirts_2", wide, shell, ["paint", "paint", "satin"])


def coupe_spoilers(mesh, stock):
    top = ["body_paint", "hatch_paint", "hatch", "hatch_glass", "glass"]
    tail = stock.bounds(["body_paint"])[0][2]
    deck = stock.height(top, 0.0, tail + 0.2, stock.bounds(["hatch_paint"])[1][1])

    def h(x, z):
        return stock.height(top, x, z, deck)

    # 1: a lip carrying the roof line out over the top of the rear glass, be it a hatch's or a saloon's
    pts = [p for quad, _ in stock.quads(["hatch_glass"]) for p in quad]
    if not pts:
        pts = [p for quad, _ in stock.quads(["glass"]) for p in quad if p[2] < -0.3 and abs(p[0]) < 0.5]
    crest = max(pts, key=lambda p: p[1])
    zt = crest[2]
    hw = stock.side(["body_paint", "hatch_glass", "hatch", "glass"], zt, crest[1] - 0.08, crest[1] + 0.05, 0.7) * 0.88
    ya = h(0.0, zt + 0.05)
    mesh.begin("spoiler_1", (0.0, ya - 0.08, zt - 0.05), (ya - 0.06, ya + 0.03))
    sections = []
    for x, tuck in ((-hw, 0.03), (-hw * 0.93, 0.0), (0.0, -0.01), (hw * 0.93, 0.0), (hw, 0.03)):
        y = h(x * 0.9, zt + 0.05)
        sections.append([(x, y + 0.004, zt + 0.05), (x, y + 0.012 - tuck * 0.3, zt - 0.10 + tuck), (x, y + 0.004 - tuck * 0.3, zt - 0.21 + tuck * 2),
                         (x, y - 0.02 - tuck * 0.3, zt - 0.215 + tuck * 2), (x, h(x * 0.9, zt - 0.10) + 0.002, zt - 0.10)])
    mesh.loft(sections, ["paint", "paint", "satin", "satin"], caps="paint")

    # 2: a ducktail swept up off the tail
    hw = stock.side(["hatch_paint", "body_paint"], tail + 0.2, deck - 0.1, deck + 0.04, 0.9) * 0.93
    h0 = h(0.0, tail + 0.15)
    mesh.begin("spoiler_2", (0.0, h0 - 0.06, tail + 0.2), (h0 - 0.05, h0 + 0.13))
    sections = []
    for x, tuck in ((-hw, 0.05), (-hw * 0.93, 0.0), (0.0, -0.015), (hw * 0.93, 0.0), (hw, 0.05)):
        sections.append([(x, h(x * 0.9, tail + 0.36) + 0.004, tail + 0.36), (x, h0 + 0.085 - tuck * 0.4, tail + 0.10 + tuck),
                         (x, h0 + 0.115 - tuck * 0.6, tail - 0.02 + tuck * 1.6), (x, h0 + 0.085 - tuck * 0.6, tail - 0.025 + tuck * 1.6), (x, h0 - 0.03, tail + 0.03)])
    mesh.loft(sections, ["paint", "paint", "satin", "paint"], caps="paint")

    # 3: a carbon wing on alloy uprights
    yw = h0 + 0.34
    zl = tail + 0.28
    span = hw / 0.93
    mesh.begin("spoiler_3", (0.0, yw, zl - 0.19))
    sections = [[(x, yw - 0.011, zl), (x, yw + 0.025, zl - 0.12), (x, yw + 0.023, zl - 0.28), (x, yw + 0.009, zl - 0.38), (x, yw - 0.015, zl - 0.29), (x, yw - 0.027, zl - 0.10)]
                for x in (-span, -0.5, 0.0, 0.5, span)]
    mesh.loft(sections, "carbon", closed=True, density=300)
    mesh.box((-span, yw + 0.009, zl - 0.388), (span, yw + 0.042, zl - 0.378), "satin")
    for side in (1, -1):
        mesh.box((min(side * span, side * (span + 0.015)), yw - 0.083, zl - 0.42), (max(side * span, side * (span + 0.015)), yw + 0.087, zl + 0.03), "carbon", density=300)
        x = side * 0.40
        yd = h(x, tail + 0.2) - 0.01
        mesh.loft([[(x - 0.014, yd, tail + 0.27), (x - 0.014, yd, tail + 0.16), (x - 0.014, yw - 0.02, zl - 0.28), (x - 0.014, yw - 0.02, zl - 0.10)],
                   [(x + 0.014, yd, tail + 0.27), (x + 0.014, yd, tail + 0.16), (x + 0.014, yw - 0.02, zl - 0.28), (x + 0.014, yw - 0.02, zl - 0.10)]],
                  "alloy", closed=True, caps="alloy", inside=(x, (yd + yw) / 2, tail + 0.2))
        mesh.box((x - 0.05, yd - 0.004, tail + 0.13), (x + 0.05, yd + 0.018, tail + 0.30), "satin")


def coupe_bonnets(mesh, stock):
    skin = ["bonnet_paint"]
    lo, hi = stock.bounds(skin)
    zb = lo[2]
    mid = (lo[1] + hi[1]) / 2

    def on(x, z, lift):
        return (x, stock.height(skin + ["body_paint"], x, z, mid) + lift, z)

    # 1: louvred vents either side, behind the headlamp pods
    mesh.begin("bonnet_1", (0.0, mid - 0.3, zb + 0.6))
    z0, z1, lift = zb + 0.30, zb + 0.86, 0.02
    for side in (1, -1):
        x0, x1 = side * 0.24, side * 0.56
        for a, b in (((x0, z0), (x1, z0)), ((x1, z0), (x1, z1)), ((x1, z1), (x0, z1)), ((x0, z1), (x0, z0))):
            mesh.quad(on(a[0], a[1], lift), on(b[0], b[1], lift), on(b[0], b[1], -0.01), on(a[0], a[1], -0.01), "satin")
        mesh.quad(on(x0, z1, lift), on(x1, z1, lift), on(x1, z0, lift), on(x0, z0, lift), "louvre", mode="rect", turn=0 if side > 0 else 1)

    # 2: a ram-air scoop down the middle
    mesh.begin("bonnet_2", (0.0, mid - 0.3, zb + 0.6), (mid - 0.1, mid + 0.25))
    rear, middle, front = zb + 0.22, zb + 0.58, zb + 0.92
    base, top, high = 0.30, 0.24, 0.085
    r_l, r_r = on(base * 0.75, rear, 0.004), on(-base * 0.75, rear, 0.004)
    b_l, b_r = on(base, front, 0.004), on(-base, front, 0.004)
    t_l, t_r = on(top, front, high), on(-top, front, high)
    m_l, m_r = on(top * 0.95, middle, high * 0.8), on(-top * 0.95, middle, high * 0.8)
    bm_l, bm_r = on(base * 0.9, middle, 0.004), on(-base * 0.9, middle, 0.004)
    mesh.quad(r_l, r_r, m_r, m_l, "paint")
    mesh.quad(m_l, m_r, t_r, t_l, "paint")
    mesh.quad(r_l, r_l, m_l, bm_l, "paint")
    mesh.quad(bm_l, m_l, t_l, b_l, "paint")
    mesh.quad(r_r, r_r, m_r, bm_r, "paint")
    mesh.quad(bm_r, m_r, t_r, b_r, "paint")
    mesh.quad(b_r, b_l, t_l, t_r, "mesh", inside=(0.0, mid, zb + 0.5))
    mesh.quad(t_l, t_r, on(-top, front + 0.012, high - 0.012), on(top, front + 0.012, high - 0.012), "satin")


def coupe_exhausts(mesh, stock):
    lo, hi = stock.bounds(["exhaust"])
    x = (lo[0] + hi[0]) / 2
    y = hi[1] - 0.06
    names = ["bumper_rear", "bumper_rear_paint"]
    rear = stock.bounds(names)[0]
    tip = (stock.end(names, 0.0, rear[1], rear[1] + 0.2, -1) or rear[2]) - 0.03
    box = ((x - 0.17, y - 0.065, tip + 0.25), (x + 0.17, y + 0.065, tip + 0.75))

    # 1: sport silencer with one polished tailpipe
    mesh.begin("exhaust_1", (x, y, tip + 0.5))
    mesh.box(*box, "steel")
    mesh.tube((x, y, tip + 0.25), (x, y, tip), 0.052, "chrome", wrap="round")
    mesh.disc((x, y, tip - 0.001), (0, 0, -1), 0.052, "tip")

    # 2: twin tailpipes
    mesh.begin("exhaust_2", (x, y, tip + 0.5))
    mesh.box(*box, "steel")
    for px in (x - 0.055, x + 0.055):
        mesh.tube((px, y, tip + 0.25), (px, y, tip - 0.005), 0.045, "chrome", wrap="round")
        mesh.disc((px, y, tip - 0.006), (0, 0, -1), 0.045, "tip")

    # 3: straight through to a big burnt-titanium megaphone
    mesh.begin("exhaust_3", (x, y, tip + 0.5))
    mesh.tube((x, y, tip + 0.75), (x, y, tip + 0.24), 0.036, "steel")
    mesh.tube((x, y, tip + 0.26), (x, y + 0.012, tip - 0.02), 0.05, "titanium", radius_b=0.078, wrap="along")
    mesh.disc((x, y + 0.012, tip - 0.021), (0, 0.05, -1), 0.078, "tip")


def coupe_neon(mesh, stock, wheels, radius):
    lo, hi = stock.bounds(["body_paint"])
    y = lo[1] - 0.02
    z0 = wheels[2][2] + radius + 0.12
    z1 = wheels[0][2] - radius - 0.12
    wide = stock.side(["body_paint"], (z0 + z1) / 2, lo[1], lo[1] + 0.14, 1.0) - 0.14
    mesh.begin("neon", (0.0, 0.5, 0.0))
    for side in (1, -1):
        mesh.box((side * wide - 0.014, y - 0.014, z0), (side * wide + 0.014, y + 0.014, z1), "neon")
    front = min(hi[2] - 0.3, wheels[0][2] + radius + 0.2)
    back = max(lo[2] + 0.3, wheels[2][2] - radius - 0.2)
    mesh.box((-wide + 0.14, y - 0.014, front), (wide - 0.14, y + 0.014, front + 0.028), "neon")
    mesh.box((-wide + 0.14, y - 0.014, back - 0.028), (wide - 0.14, y + 0.014, back), "neon")


# ------------------------------------------------------------------ the off-road truck

def rally_lamp(mesh, part, x, y, z):
    """A round lamp looking forward, standing on a bar under it."""
    mesh.box((x - 0.012, y - 0.118, z - 0.015), (x + 0.012, y - 0.09, z + 0.015), "steel", part=part)
    mesh.tube((x, y, z - 0.045), (x, y, z + 0.045), 0.098, "satin", segs=14, part=part)
    mesh.tube((x, y, z - 0.045), (x, y, z - 0.09), 0.098, "satin", segs=14, radius_b=0.04, part=part)
    mesh.disc((x, y, z + 0.047), (0, 0, 1), 0.098, "lamp", part=part)


def steel_bumper(mesh, part, line, yb, yt, sign):
    """A plate-steel bumper folded round the standard one, with recovery shackles."""
    zc = at(line, 0.0)
    mesh.begin(part, (0.0, (yb + yt) / 2, zc - sign * 0.3))
    sections = [[(x, yt + 0.035, z - sign * 0.06), (x, yt + 0.035, z + sign * 0.09), (x, yb + 0.12, z + sign * 0.13),
                 (x, yb - 0.03, z + sign * 0.07), (x, yb - 0.03, z - sign * 0.12)] for x, z in line]
    mesh.loft(sections, "satin", caps="satin")
    half = line[-1][0]
    for side in (1, -1):
        x = side * half * 0.55
        z = at(line, x) + sign * 0.125
        lo_z, hi_z = sorted((z, z + sign * 0.075))
        mesh.box((x - 0.03, yb + 0.02, lo_z), (x + 0.03, yb + 0.105, hi_z), "red")
    return zc


def truck_front(mesh, stock):
    names = ["bumper_front", "bumper_front_paint"]
    lo, hi = stock.bounds(names)
    half = hi[0] * 0.95
    yb, yt = lo[1], hi[1]
    line = outline(stock, names, yb, yt, 1, half)
    zc = at(line, 0.0)
    top = min(yt + 0.50, stock.bounds(["bonnet_paint"])[1][1] - 0.06)
    inside = (0.0, (yb + yt) / 2, zc - 0.3)

    # 1: a chromed bull bar over the grille, with a skid plate under it
    mesh.begin("bumper_front_1", inside)
    zf = zc + 0.10
    for side in (1, -1):
        x = side * 0.36
        mesh.tube((x, yb - 0.03, zc - 0.02), (x, yb + 0.08, zf), 0.032, "chrome", wrap="round")
        mesh.tube((x, yb + 0.05, zf), (x, top + 0.03, zf), 0.032, "chrome", wrap="round")
        mesh.box((min(x, x - side * 0.02), yt - 0.06, zc - 0.02), (max(x, x - side * 0.02), yt, zf), "satin")
    for y in (top, yt + 0.10):
        mesh.tube((-0.39, y, zf), (0.39, y, zf), 0.032, "chrome", wrap="round")
    mesh.quad((-0.34, yb + 0.07, zf), (0.34, yb + 0.07, zf), (0.34, yb - 0.08, zc - 0.22), (-0.34, yb - 0.08, zc - 0.22), "alloy", inside=(0.0, yb + 0.3, zc - 0.3))

    # 2: a steel winch bumper
    steel_bumper(mesh, "bumper_front_2", line, yb, yt, 1)
    yw = (yb + yt) / 2 + 0.03
    mesh.box((-0.21, yw - 0.07, zc + 0.10), (0.21, yw + 0.075, zc + 0.15), "plastic")
    mesh.tube((-0.14, yw, zc + 0.185), (0.14, yw, zc + 0.185), 0.045, "steel", segs=10)
    for side in (1, -1):
        mesh.box((min(side * 0.14, side * 0.2), yw - 0.055, zc + 0.13), (max(side * 0.14, side * 0.2), yw + 0.055, zc + 0.235), "plastic")
    mesh.box((-0.10, yw - 0.105, zc + 0.14), (0.10, yw - 0.07, zc + 0.20), "alloy")
    for side in (1, -1):
        x = side * 0.27
        mesh.tube((x, yt + 0.02, zc + 0.06), (x, yt + 0.27, zc + 0.06), 0.028, "satin")
    mesh.tube((-0.295, yt + 0.27, zc + 0.06), (0.295, yt + 0.27, zc + 0.06), 0.028, "satin")

    # 3: a pre-runner bar with a sump guard and four lamps
    mesh.begin("bumper_front_3", inside)
    zf = zc + 0.11
    for side in (1, -1):
        x = side * half * 0.62
        mesh.tube((x, yb - 0.02, at(line, x) + 0.02), (x * 0.9, top - 0.06, zf), 0.034, "satin")
        mesh.tube((x, yb, at(line, x) + 0.03), (side * 0.2, yb - 0.09, zc - 0.2), 0.028, "satin")
    mesh.tube((-half * 0.585, top - 0.06, zf), (half * 0.585, top - 0.06, zf), 0.034, "satin")
    mesh.tube((-half * 0.6, yt + 0.02, zf - 0.015), (half * 0.6, yt + 0.02, zf - 0.015), 0.028, "satin")
    mesh.quad((-0.3, yt - 0.02, zf - 0.01), (0.3, yt - 0.02, zf - 0.01), (0.22, yb - 0.09, zc - 0.22), (-0.22, yb - 0.09, zc - 0.22), "alloy", inside=(0.0, yb + 0.3, zc - 0.3))
    for x in (-0.37, -0.125, 0.125, 0.37):
        rally_lamp(mesh, "bumper_front_3", x, top + 0.092, zf)
        mesh.disc((x, top + 0.092, zf + 0.051), (0, 0, 1), 0.098, "lamp_lit", part="bumper_front_3_glow")


def truck_rear(mesh, stock):
    names = ["bumper_rear", "bumper_rear_paint"]
    lo, hi = stock.bounds(names)
    half = hi[0] * 0.95
    yb, yt = lo[1], hi[1]
    line = outline(stock, names, yb, yt, -1, half)
    zc = at(line, 0.0)

    # 1: a tow hitch under the bumper, and a chromed step bar
    mesh.begin("bumper_rear_1", (0.0, yb - 0.05, zc + 0.3))
    mesh.box((-0.05, yb - 0.115, zc - 0.01), (0.05, yb - 0.02, zc + 0.4), "satin")
    mesh.box((-0.03, yb - 0.095, zc - 0.115), (0.03, yb - 0.04, zc - 0.01), "steel")
    mesh.tube((0.0, yb - 0.04, zc - 0.085), (0.0, yb + 0.005, zc - 0.085), 0.016, "steel", segs=8)
    mesh.tube((0.0, yb + 0.005, zc - 0.085), (0.0, yb + 0.05, zc - 0.085), 0.028, "chrome", segs=10, wrap="round")
    mesh.tube((-half * 0.82, yb - 0.06, zc - 0.07), (half * 0.82, yb - 0.06, zc - 0.07), 0.034, "chrome", wrap="round")
    for side in (1, -1):
        x = side * half * 0.5
        mesh.box((x - 0.02, yb - 0.085, zc - 0.07), (x + 0.02, yb + 0.14, zc + 0.12), "satin")

    # 2: a steel recovery bumper
    steel_bumper(mesh, "bumper_rear_2", line, yb, yt, -1)


def truck_steps(mesh, stock, wheels, radius, bed):
    shell = ["body_paint", "door_l_paint", "door_r_paint"]
    ys = stock.bounds(["door_l_paint"])[0][1]
    z1 = wheels[0][2] - radius - 0.14
    z0 = bed[0] + 0.06
    wide = stock.side(shell, (z0 + z1) / 2, ys, ys + 0.14, 1.0)

    # 1: chromed nerf bars under the doors
    for side in (1, -1):
        x = side * (wide + 0.065)
        y = ys - 0.085
        mesh.begin("skirts_1", (side * (wide - 0.3), y, (z0 + z1) / 2))
        mesh.tube((x, y, z0 + 0.12), (x, y, z1 - 0.12), 0.04, "chrome", wrap="round")
        mesh.tube((x, y, z0 + 0.13), (side * (wide - 0.12), y + 0.02, z0 - 0.02), 0.04, "chrome", wrap="round")
        mesh.tube((x, y, z1 - 0.13), (side * (wide - 0.12), y + 0.02, z1 + 0.02), 0.04, "chrome", wrap="round")
        for zp in (z0 + (z1 - z0) * 0.3, z0 + (z1 - z0) * 0.72):
            mesh.box((min(x - 0.05, x + 0.05), y + 0.03, zp - 0.16), (max(x - 0.05, x + 0.05), y + 0.047, zp + 0.16), "plastic")
            mesh.box((min(side * (wide - 0.2), x), y - 0.015, zp - 0.02), (max(side * (wide - 0.2), x), y + 0.015, zp + 0.02), "satin")

    # 2: rock sliders, and black flares over all four arches
    for side in (1, -1):
        xa, xb = sorted((side * (wide - 0.12), side * (wide + 0.13)))
        y = ys - 0.075
        mesh.begin("skirts_2", (side * (wide - 0.3), y, (z0 + z1) / 2))
        mesh.box((xa, y - 0.03, z0), (xb, y + 0.012, z1), "satin")
        mesh.quad((xa, y + 0.014, z0 + 0.03), (xb - 0.02 if side > 0 else xb, y + 0.014, z0 + 0.03), (xb - 0.02 if side > 0 else xb, y + 0.014, z1 - 0.03), (xa, y + 0.014, z1 - 0.03),
                  "louvre", mode="rect", inside=(side * wide, y - 0.2, 0.0))
        xo = side * (wide + 0.15)
        mesh.tube((xo, y - 0.005, z0 + 0.1), (xo, y - 0.005, z1 - 0.1), 0.03, "satin")
        mesh.tube((xo, y - 0.005, z0 + 0.11), (side * (wide + 0.02), y - 0.005, z0), 0.03, "satin")
        mesh.tube((xo, y - 0.005, z1 - 0.11), (side * (wide + 0.02), y - 0.005, z1), 0.03, "satin")
    wide_arches(mesh, stock, (wheels[0], wheels[2]), radius, "skirts_2", wide, shell, ["plastic", "plastic", "satin"])


def truck_bed(mesh, stock, bed):
    zf, zr, floor, rail, hw = bed
    roof = stock.bounds(["body_paint"])[1][1]

    # 1: a roll bar behind the cab, braced back to the rails, with four lamps over the roof
    z = zf - 0.2
    top = roof + 0.05
    x = hw - 0.02
    mesh.begin("spoiler_1", (0.0, (rail + top) / 2, z - 0.3))
    for side in (1, -1):
        mesh.box((side * x - 0.06, rail - 0.005, z - 0.07), (side * x + 0.06, rail + 0.015, z + 0.07), "satin")
        mesh.tube((side * x, rail, z), (side * x * 0.9, top, z), 0.04, "chrome", wrap="round")
        mesh.tube((side * x * 0.9, top - 0.04, z), (side * x, rail, z - 0.8), 0.034, "chrome", wrap="round")
        mesh.box((side * x - 0.05, rail - 0.005, z - 0.86), (side * x + 0.05, rail + 0.015, z - 0.74), "satin")
    mesh.tube((-x * 0.9 - 0.03, top, z), (x * 0.9 + 0.03, top, z), 0.04, "chrome", wrap="round")
    mesh.tube((-x * 0.95, rail + (top - rail) * 0.5, z), (x * 0.95, rail + (top - rail) * 0.5, z), 0.03, "chrome", wrap="round")
    for lx in (-0.42, -0.14, 0.14, 0.42):
        rally_lamp(mesh, "spoiler_1", lx, top + 0.135, z)

    # 2: a hard tonneau cover
    mesh.begin("spoiler_2", (0.0, rail - 0.2, (zf + zr) / 2))
    mesh.box((-hw - 0.06, rail - 0.005, zr - 0.03), (hw + 0.06, rail + 0.03, zf + 0.01), "plastic", skip="d")
    for k in range(1, 4):
        zk = zr + (zf - zr) * k / 4
        mesh.box((-hw - 0.04, rail + 0.03, zk - 0.012), (hw + 0.04, rail + 0.038, zk + 0.012), "satin", skip="d")

    # 3: an expedition rack over the bed with the spare wheel and two fuel cans on it
    high = rail + 0.52
    za, zb = zf - 0.12, zr + 0.16
    mesh.begin("spoiler_3", (0.0, (rail + high) / 2, (za + zb) / 2))
    for side in (1, -1):
        for zz in (za, (za + zb) / 2, zb):
            mesh.tube((side * x, rail, zz), (side * x, high, zz), 0.026, "satin")
        mesh.tube((side * x, high, za + 0.03), (side * x, high, zb - 0.03), 0.03, "satin")
        mesh.tube((side * x, rail + 0.26, za), (side * x, rail + 0.26, zb), 0.022, "satin")
    for k in range(5):
        zk = za + (zb - za) * k / 4
        mesh.tube((-x - 0.02, high, zk), (x + 0.02, high, zk), 0.026 if k in (0, 4) else 0.02, "satin")
    zs = za + (zb - za) * 0.62
    mesh.tube((0.0, high + 0.02, zs), (0.0, high + 0.25, zs), 0.42, "rubber", segs=18)
    mesh.disc((0.0, high + 0.252, zs), (0, 1, 0), 0.42, "sidewall", up=(0, 0, 1))
    mesh.disc((0.0, high + 0.2, zs), (0, 1, 0), 0.31, "back", up=(0, 0, 1))
    mesh.disc((0.0, high + 0.22, zs), (0, 1, 0), 0.12, "hub", up=(0, 0, 1))
    for side in (1, -1):
        mesh.box((side * 0.4 - 0.17, high + 0.02, za + 0.02), (side * 0.4 + 0.17, high + 0.5, za + 0.2), "red")
        mesh.box((side * 0.4 - 0.05, high + 0.5, za + 0.07), (side * 0.4 + 0.05, high + 0.55, za + 0.15), "satin")


def truck_stacks(mesh, stock, bed):
    """In place of the third exhaust: two chromed stacks standing in the bed behind the cab."""
    zf, zr, floor, rail, hw = bed
    roof = stock.bounds(["body_paint"])[1][1]
    mesh.parts.pop("exhaust_3", None)
    z = zf - 0.1
    mesh.begin("exhaust_3", (0.0, rail, z))
    for side in (1, -1):
        x = side * (hw - 0.1)
        mesh.tube((x, floor, z), (x, roof + 0.2, z), 0.052, "chrome", segs=14, wrap="round")
        mesh.tube((x, roof + 0.2, z), (x, roof + 0.33, z - 0.06), 0.052, "chrome", segs=14, wrap="round")
        mesh.disc((x, roof + 0.331, z - 0.0605), (0, 1, -0.46), 0.052, "tip", up=(0, 0, 1))
        mesh.box((x - 0.07, rail + 0.02, z - 0.07), (x + 0.07, rail + 0.06, z + 0.07), "satin")


def fitted_offroad(atlas, vehicle):
    stock = Stock(vehicle)
    mesh = Mesh(atlas)
    wheel_at = stock.anchors["wheels"]
    radius = stock.anchors["wheel_radius"]
    bed = stock.anchors["bed"]
    truck_front(mesh, stock)
    truck_rear(mesh, stock)
    truck_steps(mesh, stock, wheel_at, radius, bed)
    truck_bed(mesh, stock, bed)
    coupe_bonnets(mesh, stock)
    coupe_exhausts(mesh, stock)
    truck_stacks(mesh, stock, bed)
    coupe_neon(mesh, stock, wheel_at, radius)
    wheels(mesh, "tread_mud")
    brakes(mesh)
    size_wheels(mesh, stock, radius)
    return mesh


def size_wheels(mesh, stock, radius):
    """The alloys, tyres and brakes are the Golf's, made to the size of this vehicle's wheels."""
    across = stock.bounds(["tyre"])[1][0] / TYRE_HALF
    round_ = radius / TYRE_R
    for name, data in mesh.parts.items():
        if name == "tyre" or name.startswith("rim_") or name.startswith("brake_"):
            for q in range(len(data) // 23):
                for v in range(4):
                    i = q * 23 + v * 5
                    data[i] = round(data[i] * across, 4)
                    data[i + 1] = round(data[i + 1] * round_, 4)
                    data[i + 2] = round(data[i + 2] * round_, 4)


def roof_span(stock, x=0.3, names=("body_paint",)):
    """Top of the roof and where it runs from and to along the car at this x."""
    lo, hi = stock.bounds(names)
    top = hi[1]
    zs = [z / 20.0 for z in range(int(lo[2] * 20), int(hi[2] * 20) + 1) if (stock.height(names, x, z / 20.0) or 0) > top - 0.09]
    return top, max(zs), min(zs)


def roof_bars(mesh, part, stock, stations, half, lift=0.085, material="satin", names=("body_paint",)):
    """Cross bars on feet that stand on the roof; returns the height of their tops."""
    top = stock.bounds(names)[1][1]
    high = 0.0
    for z in stations:
        y0 = stock.height(names, half, z, top)
        y = stock.height(names, 0.0, z, top) + lift
        high = max(high, y + 0.018)
        mesh.box((-half - 0.05, y - 0.018, z - 0.03), (half + 0.05, y + 0.018, z + 0.03), material, part=part)
        for side in (1, -1):
            mesh.box((side * half - 0.035, y0 - 0.02, z - 0.045), (side * half + 0.035, y - 0.018, z + 0.045), "plastic", part=part)
    return high


def roof_basket(mesh, part, stock, za, zb, half, names=("body_paint",)):
    """A rack on the roof: three bars under a basket of tubes."""
    y = roof_bars(mesh, part, stock, (za, (za + zb) / 2, zb), half, names=names)
    for side in (1, -1):
        x = side * (half - 0.02)
        mesh.tube((x, y + 0.012, za + 0.12), (x, y + 0.012, zb - 0.12), 0.014, "satin", part=part)
        mesh.tube((x, y + 0.11, za + 0.12), (x, y + 0.11, zb - 0.12), 0.016, "satin", part=part)
        for k in range(5):
            zk = za + 0.12 + (zb - za - 0.24) * k / 4
            mesh.tube((x, y + 0.012, zk), (x, y + 0.11, zk), 0.01, "satin", segs=6, part=part)
    for zk in (za + 0.12, zb - 0.12):
        mesh.tube((-half + 0.02, y + 0.11, zk), (half - 0.02, y + 0.11, zk), 0.016, "satin", part=part)
    for k in range(1, 8):
        zk = za + 0.12 + (zb - za - 0.24) * k / 8
        mesh.tube((-half + 0.02, y + 0.012, zk), (half - 0.02, y + 0.012, zk), 0.009, "satin", segs=6, part=part)
    return y


def snorkel(mesh, part, stock):
    """A raised air intake: out of the right-hand wing, up the screen pillar, a mushroom head above the roof."""
    top = stock.bounds(["body_paint", "body"])[1][1]
    zc = stock.anchors["wipers"][0][2]
    yw = stock.anchors["wipers"][0][1]
    x = -(stock.side(["body_paint"], zc + 0.3, yw - 0.3, yw - 0.05, 1.0) + 0.045)
    grid = stock.anchors["screen"]
    zh = min(p[2] for p in grid)
    mesh.begin(part, (0.0, yw, zc))
    mesh.box((x - 0.045, yw - 0.26, zc + 0.14), (x + 0.045, yw - 0.06, zc + 0.46), "plastic", part=part)
    mesh.tube((x, yw - 0.12, zc + 0.20), (x, yw + 0.06, zc + 0.02), 0.05, "plastic", part=part)
    mesh.tube((x, yw + 0.06, zc + 0.02), (x * 0.985, top - 0.06, zh + 0.03), 0.045, "plastic", part=part)
    mesh.tube((x * 0.985, top - 0.06, zh + 0.03), (x * 0.985, top + 0.16, zh + 0.03), 0.045, "plastic", part=part)
    mesh.tube((x * 0.985, top + 0.16, zh + 0.03), (x * 0.985, top + 0.25, zh + 0.03), 0.085, "satin", segs=14, part=part)
    mesh.disc((x * 0.985, top + 0.251, zh + 0.03), (0, 1, 0), 0.085, "mesh", up=(0, 0, 1), part=part)
    mesh.box((x * 0.985 - 0.012, top - 0.2, zh + 0.0), (x * 0.985 + 0.05, top - 0.17, zh + 0.06), "steel", part=part)


def defender(atlas, vehicle):
    """The Defender takes the Ram's set, with a rack on the cab roof and a snorkel of its own."""
    mesh = fitted_offroad(atlas, vehicle)
    stock = Stock(vehicle)
    for part in ("spoiler_2", "bonnet_2", "bonnet_2_paint"):
        mesh.parts.pop(part, None)
    shell = ("body_paint", "body")
    top, zf, zr = roof_span(stock, names=shell)
    half = stock.side(shell, (zf + zr) / 2, top - 0.2, top + 0.1, 0.8) - 0.09
    mesh.begin("spoiler_2", (0.0, top - 0.3, (zf + zr) / 2))
    y = roof_basket(mesh, "spoiler_2", stock, zf - 0.12, zr + 0.12, half, names=shell)
    for lx in (-0.45, -0.15, 0.15, 0.45):
        rally_lamp(mesh, "spoiler_2", lx, y + 0.235, zf - 0.02)
    snorkel(mesh, "bonnet_2", stock)
    return mesh


def estate_roof(mesh, stock):
    """An estate carries its extras on the roof: a spoiler over the tailgate, a rack, a roof box in the car's colour."""
    top, zf, zr = roof_span(stock)
    half = stock.side(["body_paint"], (zf + zr) / 2, top - 0.12, top + 0.1, 0.8) - 0.07
    h = lambda x, z: stock.height(["body_paint"], x, z, top)

    # 1: a spoiler on the trailing edge of the roof
    mesh.begin("spoiler_1", (0.0, top - 0.3, zr + 0.3), paint_range=(top - 0.08, top + 0.12))
    sections = []
    for k in range(9):
        x = (half + 0.02) * (k / 4.0 - 1)
        y = h(x, zr + 0.08)
        sections.append([(x, y - 0.012, zr + 0.2), (x, y + 0.06, zr - 0.085), (x, y + 0.03, zr - 0.13), (x, y - 0.03, zr - 0.02)])
    mesh.loft(sections, "paint", closed=True, caps="paint")

    # 2: a rack: three bars under a basket of tubes
    mesh.begin("spoiler_2", (0.0, top - 0.3, (zf + zr) / 2))
    roof_basket(mesh, "spoiler_2", stock, zf - 0.45, zr + 0.3, half)

    # 3: a roof box on two bars, its lid in the car's colour
    za, zb = zf - 0.55, zr + 0.75
    y = roof_bars(mesh, "spoiler_3", stock, (za, zb), half)
    z0, z1 = zb - 0.42, za + 0.5
    mesh.begin("spoiler_3", (0.0, y + 0.15, (z0 + z1) / 2), paint_range=(y + 0.1, y + 0.36))
    plan = [(z1, 0.16, 0.10), (z1 - 0.12, 0.30, 0.20), (z1 - 0.5, 0.40, 0.29), ((z0 + z1) / 2, 0.42, 0.31), (z0 + 0.12, 0.40, 0.29), (z0, 0.34, 0.20)]
    lower, lid = [], []
    for z, w, hgt in plan:
        lower.append([(-w, y + 0.15, z), (-w * 0.82, y + 0.012, z), (w * 0.82, y + 0.012, z), (w, y + 0.15, z)])
        lid.append([(-w, y + 0.15, z), (-w * 0.78, y + 0.05 + hgt, z), (w * 0.78, y + 0.05 + hgt, z), (w, y + 0.15, z)])
    mesh.loft(lower, "plastic", caps="plastic")
    mesh.loft(lid, "paint", caps="paint")
    mesh.box((-0.04, y + 0.13, z0 - 0.012), (0.04, y + 0.17, z0 + 0.004), "chrome")


def fitted(atlas, vehicle, spoilers=None):
    stock = Stock(vehicle)
    mesh = Mesh(atlas)
    wheel_at = stock.anchors["wheels"]
    radius = stock.anchors["wheel_radius"]
    coupe_front(mesh, stock)
    coupe_rear(mesh, stock)
    coupe_skirts(mesh, stock, wheel_at, radius)
    (spoilers or coupe_spoilers)(mesh, stock)
    coupe_bonnets(mesh, stock)
    coupe_exhausts(mesh, stock)
    coupe_neon(mesh, stock, wheel_at, radius)
    wheels(mesh)
    brakes(mesh)
    size_wheels(mesh, stock, radius)
    return mesh


# ------------------------------------------------------------------ the lorries

def shifted(data, dx):
    """A copy of a part moved along x."""
    out = list(data)
    for q in range(len(out) // 23):
        for v in range(4):
            out[q * 23 + v * 5] = round(out[q * 23 + v * 5] + dx, 4)
    return out


def lorry_rim(mesh, part, rr, hw, material, deep=False, offset=0.0, studs=8, cap="hub"):
    """A lorry's wheel in bright metal: the front one stands out to its hub cap, the outer of a twin is dished in to the hub."""
    x1 = offset + hw
    mesh.begin(part, (offset, 0.0, 0.0))
    kw = dict(part=part, segs=18, wrap="round")
    mesh.tube((x1, 0, 0), (x1 - 0.3 * hw, 0, 0), rr, material, inward=True, radius_b=rr * 0.9, **kw)
    if deep:
        xh = x1 - 1.3 * hw
        mesh.tube((x1 - 0.3 * hw, 0, 0), (xh, 0, 0), rr * 0.9, material, inward=True, radius_b=rr * 0.56, **kw)
        mesh.tube((xh, 0, 0), (xh + 0.07, 0, 0), rr * 0.52, material, radius_b=rr * 0.40, **kw)
        mesh.disc((xh + 0.071, 0, 0), (1, 0, 0), rr * 0.40, cap, part=part)
        xs, rs = xh + 0.012, rr * 0.47
    else:
        xh = x1 + 0.03
        mesh.tube((x1 - 0.3 * hw, 0, 0), (xh, 0, 0), rr * 0.9, material, radius_b=rr * 0.50, **kw)
        mesh.tube((xh, 0, 0), (xh + 0.06, 0, 0), rr * 0.34, material, radius_b=rr * 0.26, **kw)
        mesh.disc((xh + 0.061, 0, 0), (1, 0, 0), rr * 0.26, cap, part=part)
        mesh.disc((xh + 0.001, 0, 0), (1, 0, 0), rr * 0.50, "back", part=part)
        xs, rs = xh + 0.004, rr * 0.42
    for k in range(studs):
        a = 2 * math.pi * k / studs
        y, z = rs * math.cos(a), rs * math.sin(a)
        mesh.tube((xs, y, z), (xs + 0.03, y, z), rr * 0.045, "steel", segs=6, part=part)
    mesh.tube((offset - hw * 0.9, 0, 0), (x1 - 0.3 * hw, 0, 0), rr * 0.9, "alloy_dark", segs=14, inward=True, part=part)


def lorry_wheels(mesh, stock, radius):
    """Bright trims, polished alloys and black steel for a lorry; twin rears get a pair of their own (rim_N_rear, tyre_rear)."""
    for name in [n for n in mesh.parts if n.startswith("rim_")]:
        del mesh.parts[name]
    hw = stock.bounds(["tyre"])[1][0]
    rr = stock.bounds(["wheel_bare"])[1][1]
    twin = "wheel_rear" in stock.parts
    inner = -(2 * hw + 0.048)
    for k, (material, cap, studs) in enumerate((("chrome", "hub", 8), ("alloy", "hub", 10), ("alloy_dark", "back", 8)), 1):
        lorry_rim(mesh, "rim_%d" % k, rr, hw, material, cap=cap, studs=studs)
        if twin:
            lorry_rim(mesh, "rim_%d_rear" % k, rr, hw, material, deep=True, cap=cap, studs=studs)
            lorry_rim(mesh, "rim_%d_rear" % k, rr, hw, "alloy_dark", offset=inner, cap="back", studs=0)
    if twin:
        mesh.parts["tyre_rear"] = list(mesh.parts["tyre"]) + shifted(mesh.parts["tyre"], inner)


def lorry_front(mesh, stock):
    names = ["bumper_front", "bumper_front_paint"]
    lo, hi = stock.bounds(names)
    half = hi[0] * 0.95
    yb, yt = lo[1], hi[1]
    line = outline(stock, names, yb, yt, 1, half)
    zc = at(line, 0.0)
    top = yt + 0.62
    inside = (0.0, (yb + yt) / 2, zc - 0.3)
    for part, lamps in (("bumper_front_1", False), ("bumper_front_2", True)):
        # A chromed bull bar standing over the grille; the second carries four spot lamps
        mesh.begin(part, inside)
        zf = zc + 0.11
        for side in (1, -1):
            x = side * 0.48
            mesh.tube((x, yb - 0.02, zc + 0.0), (x, yb + 0.08, zf), 0.038, "chrome", wrap="round")
            mesh.tube((x, yb + 0.05, zf), (x, top + 0.035, zf), 0.038, "chrome", wrap="round")
            mesh.box((min(x, x - side * 0.024), (yb + yt) / 2 - 0.05, zc - 0.02), (max(x, x - side * 0.024), (yb + yt) / 2 + 0.05, zf), "satin")
            mesh.tube((x, top - 0.02, zf), (side * half, yt + 0.16, zc - 0.06), 0.03, "chrome", wrap="round")
            mesh.tube((side * half, yt + 0.16, zc - 0.06), (side * half, yb + 0.04, zc - 0.02), 0.03, "chrome", wrap="round")
        for y in (top, yt + 0.24, yb + 0.10):
            mesh.tube((-0.52, y, zf), (0.52, y, zf), 0.038 if y == top else 0.03, "chrome", wrap="round")
        if lamps:
            for lx in (-0.36, -0.12, 0.12, 0.36):
                rally_lamp(mesh, part, lx, top + 0.155, zf)
    steel_bumper(mesh, "bumper_front_3", line, yb, yt, 1)


def lorry_rear(mesh, stock):
    names = ["bumper_rear", "bumper_rear_paint"]
    lo, hi = stock.bounds(names)
    half = hi[0]
    yb, yt = lo[1], hi[1]
    zc = lo[2]
    # 1: a drawbar coupling under the cross-member
    mesh.begin("bumper_rear_1", (0.0, yb, zc + 0.3))
    mesh.box((-0.10, yb - 0.02, zc + 0.02), (0.10, yb + 0.12, zc + 0.16), "satin")
    mesh.box((-0.06, yb + 0.02, zc - 0.07), (0.06, yb + 0.10, zc + 0.02), "steel")
    mesh.tube((0.0, yb - 0.01, zc - 0.035), (0.0, yb + 0.15, zc - 0.035), 0.016, "chrome", segs=8, wrap="round")
    mesh.tube((0.0, yb + 0.15, zc - 0.035), (0.0, yb + 0.19, zc - 0.035), 0.03, "red", segs=8)
    # 2: an underrun bar in red and white blocks, with a step on each end
    mesh.begin("bumper_rear_2", (0.0, yb, zc + 0.3))
    blocks = 10
    for k in range(blocks):
        xa, xb = -half + 2 * half * k / blocks, -half + 2 * half * (k + 1) / blocks
        mesh.box((xa, yb - 0.02, zc - 0.035), (xb, yt + 0.02, zc + 0.0), "red" if k % 2 else "alloy", skip="n")
    for side in (1, -1):
        mesh.box((min(side * (half - 0.26), side * half), yt + 0.02, zc - 0.03), (max(side * (half - 0.26), side * half), yt + 0.04, zc + 0.10), "satin")


def lorry_cab(mesh, stock, deck=None):
    """What goes on a cab roof: a visor with marker lamps, a bar of lamps, air horns; and the side guards under the body."""
    lo, hi = stock.bounds(["body_paint"])
    top = hi[1]
    grid = stock.anchors["screen"]
    zh = min(p[2] for p in grid)
    yh = max(p[1] for p in grid)
    zr = lo[2]
    half = stock.side(["body_paint", "door_l_paint", "door_r_paint", "glass", "door_l_glass"], (zh + zr) / 2, top - 0.5, top - 0.12, 1.2)

    def visor(part):
        mesh.begin(part, (0.0, top - 0.3, zh - 0.3))
        mesh.quad((-half + 0.03, yh - 0.02, zh + 0.03), (half - 0.03, yh - 0.02, zh + 0.03), (half - 0.03, yh - 0.20, zh + 0.34), (-half + 0.03, yh - 0.20, zh + 0.34), "plastic", inside=(0.0, yh - 0.6, zh))
        mesh.quad((-half + 0.03, yh - 0.035, zh + 0.03), (half - 0.03, yh - 0.035, zh + 0.03), (half - 0.03, yh - 0.215, zh + 0.34), (-half + 0.03, yh - 0.215, zh + 0.34), "satin", inside=(0.0, yh + 0.6, zh + 0.6))
        for side in (1, -1):
            mesh.box((min(side * (half - 0.05), side * (half - 0.02)), yh - 0.2, zh + 0.0), (max(side * (half - 0.05), side * (half - 0.02)), yh - 0.0, zh + 0.34), "plastic")
        for k in range(5):
            x = (half - 0.22) * (k / 2.0 - 1)
            mesh.box((x - 0.05, yh + 0.0, zh + 0.0), (x + 0.05, yh + 0.045, zh + 0.07), "amber")

    # A tipper's cab guard covers the roof: the lamps and horns stand on the guard (deck: its height and front edge)
    roof, zg = (top, zh) if deck is None else (deck[0], deck[1] - 0.05)

    def light_bar(part):
        top = roof
        z = zg - 0.22
        y = top + 0.10
        mesh.begin(part, (0.0, top - 0.3, z))
        mesh.tube((-half + 0.06, y, z), (half - 0.06, y, z), 0.03, "chrome", wrap="round")
        for side in (1, -1):
            mesh.tube((side * (half - 0.08), y, z), (side * (half - 0.08), top - 0.06, z), 0.026, "chrome", wrap="round")
            mesh.box((side * (half - 0.08) - 0.05, top - 0.07, z - 0.05), (side * (half - 0.08) + 0.05, top - 0.04, z + 0.05), "satin")
        for lx in (-0.57, -0.19, 0.19, 0.57):
            rally_lamp(mesh, part, lx * half / 0.9, y + 0.148, z)

    visor("spoiler_1")
    light_bar("spoiler_2")
    visor("spoiler_3")
    light_bar("spoiler_3")
    # Air horns: two chromed trumpets on the roof, the longer one inboard
    mesh.begin("bonnet_1", (0.0, top - 0.3, zh - 0.5))
    for x, length in ((0.30, 0.62), (0.44, 0.48)):
        z = zg - 0.62
        y = roof + 0.085
        mesh.tube((x, y, z - length * 0.5), (x, y, z + length * 0.2), 0.022, "chrome", wrap="round")
        mesh.tube((x, y, z + length * 0.2), (x, y, z + length * 0.5), 0.022, "chrome", radius_b=0.07, wrap="round")
        mesh.tube((x, y, z - length * 0.5), (x, y, z - length * 0.5 - 0.06), 0.04, "satin")
        mesh.disc((x, y, z + length * 0.5 - 0.004), (0, 0, 1), 0.068, "back")
        for zz in (z - length * 0.3, z + length * 0.1):
            mesh.box((x - 0.012, roof - 0.04, zz - 0.02), (x + 0.012, y, zz + 0.02), "satin")
    return top, zh, zr, half


def lorry_stacks(mesh, stock, top, zr, xs):
    """Exhaust stacks behind the cab in place of the pipe under the frame: one, two, and two cut straight and taller."""
    for name in [n for n in mesh.parts if n.startswith("exhaust_")]:
        del mesh.parts[name]
    floor = stock.anchors["wheel_radius"] * 2 + 0.1
    for part, pipes, high, radius, tip in (("exhaust_1", xs[:1], 0.22, 0.058, True), ("exhaust_2", xs, 0.22, 0.058, True), ("exhaust_3", xs, 0.42, 0.07, False)):
        mesh.begin(part, (0.0, top - 0.5, zr))
        for x in pipes:
            z = zr - 0.075
            mesh.tube((x, floor, z), (x, floor + 0.6, z), radius + 0.025, "satin", segs=12)
            mesh.tube((x, floor + 0.6, z), (x, top + high, z), radius, "chrome", segs=14, wrap="round")
            if tip:
                mesh.tube((x, top + high, z), (x, top + high + 0.13, z - 0.07), radius, "chrome", segs=14, wrap="round")
                mesh.disc((x, top + high + 0.131, z - 0.0705), (0, 1, -0.5), radius, "tip", up=(0, 0, 1))
            else:
                mesh.disc((x, top + high + 0.001, z), (0, 1, 0), radius, "tip", up=(0, 0, 1))
            mesh.box((x - radius - 0.03, top - 0.35, z - 0.02), (x + radius + 0.03, top - 0.31, z + 0.06), "satin")


def lorry_sides(mesh, stock, wheels, radius, half):
    """Side guards between the axles, and the neon tubes under the frame."""
    z1 = wheels[0][2] - radius - 0.25
    z0 = wheels[2][2] + radius + 0.25
    for side in (1, -1):
        x = side * half
        mesh.begin("skirts_1", (side * (half - 0.4), radius, (z0 + z1) / 2))
        mesh.box((min(x, x - side * 0.03), radius * 0.95, z0), (max(x, x - side * 0.03), radius * 2.05, z1), "satin")
        for k in range(1, 4):
            zk = z0 + (z1 - z0) * k / 4
            mesh.box((min(x + side * 0.004, x - side * 0.05), radius * 0.9, zk - 0.02), (max(x + side * 0.004, x - side * 0.05), radius * 2.1, zk + 0.02), "alloy")
        mesh.box((min(x + side * 0.006, x), radius * 1.02, z0 + 0.05), (max(x + side * 0.006, x), radius * 1.14, z1 - 0.05), "red")
    y = radius * 1.25
    mesh.begin("neon", (0.0, y + 0.3, 0.0))
    for side in (1, -1):
        mesh.box((side * half * 0.5 - 0.014, y - 0.014, wheels[-1][2]), (side * half * 0.5 + 0.014, y + 0.014, wheels[0][2]), "neon")
    for z in (wheels[0][2] + radius, wheels[-1][2] - radius * 0.5):
        mesh.box((-half * 0.5, y - 0.014, z - 0.014), (half * 0.5, y + 0.014, z + 0.014), "neon")


def lorry_livery(mesh, x, y0, y1, z0, z1, rear=True):
    """Liveries that are parts: a haulier's stripe, hazard blocks, carbon panels, on the two sides and the back of a body."""
    def band(part, ya, yb, material, proud=0.012):
        for side in (1, -1):
            xa, xb = sorted((side * x, side * (x + proud)))
            mesh.box((xa, ya, z0), (xb, yb, z1), material, part=part, skip="rl"[side < 0])
        if rear:
            mesh.box((-x, ya, z0 - proud), (x, yb, z0), material, part=part, skip="n")

    h = y1 - y0
    mesh.begin("livery_1", (0.0, (y0 + y1) / 2, (z0 + z1) / 2))
    band("livery_1", y0 + h * 0.30, y0 + h * 0.48, "red")
    band("livery_1", y0 + h * 0.22, y0 + h * 0.27, "alloy")
    mesh.begin("livery_2", (0.0, (y0 + y1) / 2, (z0 + z1) / 2))
    n = max(6, int((z1 - z0) / 0.3))
    for k in range(n):
        za, zb = z0 + (z1 - z0) * k / n, z0 + (z1 - z0) * (k + 1) / n
        for side in (1, -1):
            xa, xb = sorted((side * x, side * (x + 0.012)))
            mesh.box((xa, y0 + h * 0.04, za), (xb, y0 + h * 0.16, zb), "red" if k % 2 else "alloy", skip="rl"[side < 0])
    if rear:
        for k in range(8):
            xa, xb = -x + 2 * x * k / 8, -x + 2 * x * (k + 1) / 8
            mesh.box((xa, y0 + h * 0.04, z0 - 0.012), (xb, y0 + h * 0.16, z0), "alloy" if k % 2 else "red", skip="n")
    mesh.begin("livery_3", (0.0, (y0 + y1) / 2, (z0 + z1) / 2))
    band("livery_3", y0 + h * 0.03, y0 + h * 0.42, "carbon")
    band("livery_3", y0 + h * 0.42, y0 + h * 0.45, "red", proud=0.016)


def lorry(atlas, vehicle):
    stock = Stock(vehicle)
    mesh = Mesh(atlas)
    wheel_at = stock.anchors["wheels"]
    radius = stock.anchors["wheel_radius"]
    lorry_front(mesh, stock)
    lorry_rear(mesh, stock)
    tipper = stock.bounds(["tool_paint"])[1] if "tool_paint" in stock.parts else None
    top, zh, zr, half = lorry_cab(mesh, stock, deck=(tipper[1], tipper[2]) if tipper else None)
    wheels(mesh, "tread_mud")
    brakes(mesh)
    size_wheels(mesh, stock, radius)
    lorry_wheels(mesh, stock, radius)
    if "tool_paint" in stock.parts:
        # A tipper: stacks outside the cab guard, the livery along the top rail of the body, which tips
        lo, hi = stock.bounds(["tool_paint"])
        lorry_stacks(mesh, stock, top, zr, (hi[0] - 0.03, -hi[0] + 0.03))
        lorry_sides(mesh, stock, wheel_at, radius, hi[0] - 0.12)
        # The top rail of the body is under the cab guard, which is the highest of it
        rail = hi[1] - 0.79
        lorry_livery(mesh, hi[0] - 0.01, rail - 0.86, rail, lo[2] + 1.25, zr - 0.27, rear=False)
    else:
        # A box body: its sides, top and tail are the widest, highest and last of the body
        lo, hi = stock.bounds(["body"])
        x = hi[0] - 0.014
        lorry_stacks(mesh, stock, top, zr, (half - 0.02, half - 0.19))
        lorry_sides(mesh, stock, wheel_at, radius, x)
        lorry_livery(mesh, x + 0.012, radius * 2 + 0.40, hi[1] - 0.1, lo[2] + 0.02, zr - 0.2)
    return mesh


def dozer(atlas, vehicle):
    """The crawler's own set: blade wings and a rock guard, a ripper, forestry sweeps or Killdozer armour, a lamp bar, a tall stack, liveries."""
    stock = Stock(vehicle)
    mesh = Mesh(atlas)
    k = 1.2     # the fleet's meshes are a fifth larger than the metres they are drawn in

    def m(*c):
        return tuple(v * k for v in c)

    lo, hi = stock.bounds(["tool", "tool_paint"])
    bw, bz, bh = hi[0] / k - 0.035, 2.86, 1.27
    hy, hz0, hz1 = 1.98, 2.08, 0.45
    cab0, cab1, post = 0.45, -1.66, 0.635

    def wings(part, reach, out):
        # Plates on the ends of the blade, canted forward and outward: they keep the load from spilling round it
        for side in (1, -1):
            a, b = (side * (bw + 0.035), 0.02, bz + 0.20), (side * (bw + 0.035 + out), 0.02, bz + 0.20 + reach)
            c, d = (b[0], bh, b[2] + 0.08), (a[0], bh, a[2] + 0.04)
            mesh.quad(m(*a), m(*b), m(*c), m(*d), "steel", inside=m(side * 9, 0.6, bz), part=part)
            off = [(p[0] + side * 0.035, p[1], p[2] - 0.01) for p in (a, b, c, d)]
            mesh.quad(*[m(*p) for p in off], "paint", inside=m(0, 0.6, bz), part=part)
            mesh.quad(m(*b), m(*off[1]), m(*off[2]), m(*c), "steel", inside=m(0, 0.6, bz), part=part)
            mesh.quad(m(*d), m(*c), m(*off[2]), m(*off[3]), "paint", inside=m(0, 0.0, bz), part=part)

    def rock_guard(part):
        # A grating over the top rail that turns back what rolls over the blade
        z0, z1, top = bz + 0.165, bz + 0.215, bh + 0.42
        for i in range(9):
            x = -bw + 0.04 + (2 * bw - 0.08) * i / 8
            mesh.box(m(x - 0.025, bh + 0.03, z0), m(x + 0.025, top, z1), "paint", part=part)
        for y in (bh + 0.22, top):
            mesh.box(m(-bw, y - 0.03, z0 - 0.005), m(bw, y + 0.03, z1 + 0.005), "paint", part=part)

    mesh.begin("bumper_front_1", m(0, 0.6, bz))
    wings("bumper_front_1", 0.30, 0.10)
    mesh.begin("bumper_front_2", m(0, 0.6, bz))
    rock_guard("bumper_front_2")
    mesh.begin("bumper_front_3", m(0, 0.6, bz))
    wings("bumper_front_3", 0.52, 0.06)
    rock_guard("bumper_front_3")

    # Ripper: a beam on two links behind the case, three shanks with their tips forward, two cylinders to lift it
    zb = -2.16
    mesh.begin("bumper_rear_1", m(0, 0.8, zb))
    mesh.box(m(-0.95, 0.74, zb - 0.11), m(0.95, 0.96, zb + 0.11), "paint")
    for side in (1, -1):
        mesh.box(m(side * 0.5 - 0.05, 0.62, zb + 0.08), m(side * 0.5 + 0.05, 0.74, -1.62), "paint")
        mesh.box(m(side * 0.5 - 0.07, 0.56, -1.70), m(side * 0.5 + 0.07, 0.80, -1.60), "satin")
        mesh.tube(m(side * 0.34, 1.55, -1.70), m(side * 0.34, 1.22, zb + 0.24), 0.055 * k, "paint", segs=10)
        mesh.tube(m(side * 0.34, 1.22, zb + 0.24), m(side * 0.34, 0.96, zb + 0.04), 0.03 * k, "chrome", segs=8, wrap="round")
        mesh.box(m(side * 0.34 - 0.06, 1.48, -1.72), m(side * 0.34 + 0.06, 1.62, -1.64), "satin")
    for x in (-0.72, 0.0, 0.72):
        mesh.box(m(x - 0.045, 0.30, zb - 0.09), m(x + 0.045, 1.04, zb + 0.09), "steel")
        mesh.quad(m(x - 0.04, 0.30, zb - 0.09), m(x + 0.04, 0.30, zb - 0.09), m(x + 0.04, 0.10, zb + 0.20), m(x - 0.04, 0.10, zb + 0.20), "steel", inside=m(x, 0.5, zb + 0.4))
        mesh.quad(m(x - 0.04, 0.30, zb + 0.09), m(x + 0.04, 0.30, zb + 0.09), m(x + 0.04, 0.10, zb + 0.20), m(x - 0.04, 0.10, zb + 0.20), "steel", inside=m(x, 0.0, zb - 0.4))
        for side in (1, -1):
            mesh.quad(m(x + side * 0.04, 0.30, zb - 0.09), m(x + side * 0.04, 0.30, zb + 0.09), m(x + side * 0.04, 0.10, zb + 0.20), m(x + side * 0.04, 0.10, zb + 0.20),
                      "steel", inside=m(x, 0.2, zb))
        mesh.box(m(x - 0.06, 0.98, zb - 0.02), m(x + 0.06, 1.02, zb + 0.02), "chrome")

    # Forestry guard: sweeps from the canopy down to the radiator guard, screens between the posts and behind the seat
    mesh.begin("spoiler_1", m(0, 2.4, -0.6))
    for side in (1, -1):
        mesh.tube(m(side * 0.74, 3.20, cab0 + 0.06), m(side * 0.60, 2.10, hz0 - 0.06), 0.035 * k, "paint", segs=8)
        mesh.box(m(side * 0.60 - 0.06, 2.02, hz0 - 0.13), m(side * 0.60 + 0.06, 2.10, hz0 - 0.01), "satin")
        mesh.tube(m(side * 0.74, 3.20, cab0 + 0.06), m(side * 0.74, 3.20, cab1 + 0.05), 0.035 * k, "paint", segs=8)
        xa, xb = sorted((side * (post + 0.065), side * (post + 0.075)))
        mesh.box(m(xa, 1.62, cab1 + 0.26), m(xb, 3.04, cab0 - 0.18), "mesh")
        for y in (1.60, 2.32):
            mesh.box(m(xa - 0.012, y - 0.02, cab1 + 0.26), m(xb + 0.012, y + 0.02, cab0 - 0.18), "paint")
    mesh.box(m(-post + 0.06, 2.06, cab1 + 0.135), m(post - 0.06, 3.04, cab1 + 0.145), "mesh")
    mesh.box(m(-post + 0.06, 2.04, cab1 + 0.125), m(post - 0.06, 2.08, cab1 + 0.155), "paint")
    mesh.tube(m(-0.74, 3.20, cab0 + 0.06), m(0.74, 3.20, cab0 + 0.06), 0.035 * k, "paint", segs=8)

    # Killdozer armour: the cab, the engine and the tracks plated over, with slits to see out of at the driver's eye
    # level and camera housings fore and aft, after the armoured crawler of Granby, Colorado
    mesh.begin("spoiler_2", m(0, 2.2, -0.6))
    wall, thick, roof = post + 0.11, 0.05, 3.30
    slit0, slit1 = 2.16, 2.54
    za, zb = cab1 - 0.06, cab0 + 0.06
    for side in (1, -1):
        xa, xb = sorted((side * wall, side * (wall + thick)))
        mesh.box(m(xa, 1.05, za), m(xb, slit0, zb), "armour")
        mesh.box(m(xa, slit1, za), m(xb, roof, zb), "armour")
        for z in (za, -1.15, -0.60, -0.05, zb - 0.08):
            mesh.box(m(xa, slit0, z), m(xb, slit1, z + 0.08), "armour")
        # Over the engine, and a skirt hung over the track with a deck from it to the cab
        ea, eb = sorted((side * 0.62, side * 0.67))
        mesh.box(m(ea, 1.05, zb), m(eb, 2.03, hz0 + 0.10), "armour")
        sa, sb = sorted((side * 1.29, side * 1.33))
        mesh.box(m(sa, 0.62, -1.75), m(sb, 1.16, 1.85), "armour")
        da, db = sorted((side * (wall + thick), side * 1.29))
        mesh.box(m(da, 1.12, -1.75), m(db, 1.16, zb), "armour")
        da, db = sorted((side * 0.67, side * 1.29))
        mesh.box(m(da, 1.12, zb), m(db, 1.16, 1.85), "armour")
    mesh.box(m(-wall - thick, 1.05, za - thick), m(wall + thick, slit0 + 0.06, za), "armour")
    mesh.box(m(-wall - thick, slit1 - 0.06, za - thick), m(wall + thick, roof, za), "armour")
    mesh.box(m(-wall - thick, hy, zb), m(wall + thick, slit0, zb + thick), "armour")
    mesh.box(m(-wall - thick, slit1, zb), m(wall + thick, roof, zb + thick), "armour")
    for x in (-0.25, 0.25):
        mesh.box(m(x - 0.04, slit0, zb), m(x + 0.04, slit1, zb + thick), "armour")
    mesh.box(m(-wall - 0.09, roof, za - 0.09), m(wall + 0.09, roof + 0.05, zb + 0.09), "armour")
    mesh.box(m(-0.67, 2.03, zb + thick), m(0.67, 2.08, hz0 + 0.10), "armour")
    mesh.box(m(-0.67, 1.05, hz0 + 0.10), m(0.67, 2.08, hz0 + 0.15), "armour")
    for y in (1.30, 1.45, 1.60, 1.75):
        mesh.box(m(-0.42, y, hz0 + 0.15), m(0.42, y + 0.07, hz0 + 0.156), "satin")
    # Camera housings behind thick glass, looking forward and back
    for z0, z1, look in ((zb + thick, zb + thick + 0.10, 1), (za - thick - 0.10, za - thick, -1)):
        mesh.box(m(-0.13, 2.76, z0), m(0.13, 2.96, z1), "satin")
        mesh.disc(m(0.0, 2.86, (z1 if look > 0 else z0) + look * 0.002), (0, 0, look), 0.07 * k, "lamp")

    # Lamp bar on the front of the canopy
    y, z = 3.24 + 0.09, cab0 - 0.02
    mesh.begin("bonnet_1", m(0, 3.0, z))
    mesh.tube(m(-0.66, y, z), m(0.66, y, z), 0.025 * k, "chrome", wrap="round")
    for side in (1, -1):
        mesh.tube(m(side * 0.62, y, z), m(side * 0.62, 3.22, z), 0.022 * k, "chrome", wrap="round")
        mesh.box(m(side * 0.62 - 0.045, 3.235, z - 0.045), m(side * 0.62 + 0.045, 3.26, z + 0.045), "satin")
    for lx in (-0.45, -0.15, 0.15, 0.45):
        rally_lamp(mesh, "bonnet_1", lx * k, y * k + 0.148, z * k)

    # A taller stack, chromed, on a silencer of its own
    x, z = -0.22, hz0 - 0.75
    mesh.begin("exhaust_1", m(x, hy, z))
    mesh.tube(m(x, hy - 0.01, z), m(x, hy + 0.46, z), 0.092 * k, "satin", segs=12)
    mesh.tube(m(x, hy + 0.46, z), m(x, hy + 1.42, z), 0.062 * k, "chrome", segs=14, wrap="round")
    mesh.tube(m(x, hy + 1.42, z), m(x, hy + 1.56, z - 0.08), 0.062 * k, "chrome", segs=14, wrap="round")
    mesh.disc(m(x, hy + 1.561, z - 0.0805), (0, 1, -0.55), 0.062 * k, "tip", up=(0, 0, 1))
    for y in (hy + 0.50, hy + 0.96):
        mesh.tube(m(x, y, z), m(x, y + 0.035, z), 0.07 * k, "satin", segs=12)

    # Liveries: a black hood; chevron blocks on the tank and the blade's back; a contractor's stripes along the hood
    mesh.begin("livery_1", m(0, 1.5, 1.2))
    mesh.box(m(-0.505, hy - 0.005, hz1 - 0.005), m(0.505, hy + 0.006, hz0 - 0.18), "satin", skip="b")
    for side in (1, -1):
        xa, xb = sorted((side * 0.498, side * 0.5045))
        mesh.box(m(xa, 1.93, hz1 + 0.02), m(xb, hy - 0.005, hz0 - 0.14), "satin", skip="rl"[side > 0])
    mesh.begin("livery_2", m(0, 1.5, -1.0))
    for i in range(10):
        xa, xb = -0.8 + 1.6 * i / 10, -0.8 + 1.6 * (i + 1) / 10
        mesh.box(m(xa, 1.84, cab1 - 0.008), m(xb, 2.02, cab1), "satin" if i % 2 else "alloy", skip="n")
    for side in (1, -1):
        for i in range(4):
            za, zb_ = hz1 + 0.06 + 0.36 * i, hz1 + 0.06 + 0.36 * (i + 1)
            xa, xb = sorted((side * 0.498, side * 0.5055))
            mesh.box(m(xa, 1.80, za), m(xb, 1.915, zb_), "satin" if i % 2 else "alloy", skip="rl"[side > 0])
    mesh.begin("livery_3", m(0, 1.5, 0.0))
    for side in (1, -1):
        xa, xb = sorted((side * 0.498, side * 0.5055))
        mesh.box(m(xa, 1.80, hz1 + 0.03), m(xb, 1.90, hz0 - 0.15), "red", skip="rl"[side > 0])
        mesh.box(m(xa, 1.74, hz1 + 0.03), m(xb, 1.775, hz0 - 0.15), "alloy", skip="rl"[side > 0])
        xa, xb = sorted((side * 0.798, side * 0.808))
        mesh.box(m(xa, 1.80, cab1), m(xb, 1.90, cab1 + 0.5), "red", skip="rl"[side > 0])
        mesh.box(m(xa, 1.74, cab1), m(xb, 1.775, cab1 + 0.5), "alloy", skip="rl"[side > 0])
    mesh.box(m(-0.8, 1.80, cab1 - 0.008), m(0.8, 1.90, cab1), "red", skip="n")

    # Neon under the belly, between the tracks
    mesh.begin("neon", m(0, 0.6, 0))
    for side in (1, -1):
        mesh.box(m(side * 0.62 - 0.012, 0.31, -1.4), m(side * 0.62 + 0.012, 0.335, 1.5), "neon")
    return mesh


# ------------------------------------------------------------------ main

# Fleet vehicles the workshop takes in besides the Golf: the Porsche 944, the Mercedes-Benz 190 E, and the Dodge Ram
# with its off-road parts. "bed" has what is in the spoiler slot drawn on the body: in a load bed, or on an estate's roof.
FITTED = {"coupe": (fitted, {"additive": 1}), "saloon": (fitted, {"additive": 1}), "pickup": (fitted_offroad, {"additive": 1, "bed": 1}),
          "estate": (lambda atlas, vehicle: fitted(atlas, vehicle, estate_roof), {"additive": 1, "bed": 1}),
          "crew_pickup": (defender, {"additive": 1, "bed": 1}),
          # "tool_livery": the livery's parts ride on the tipper body; "tool_front": the front slot's parts on the blade
          "box_truck": (lorry, {"additive": 1, "bed": 1, "roof": 1}), "dump_truck": (lorry, {"additive": 1, "bed": 1, "tool_livery": 1, "roof": 1}),
          # "roof": what is in the bonnet slot stands on the cab or the canopy, and stays there when the bonnet is lifted
          "bulldozer": (dozer, {"additive": 1, "bed": 1, "tool_front": 1, "roof": 1})}


def golf(atlas):
    mesh = Mesh(atlas)
    front_bumpers(mesh)
    rear_bumpers(mesh)
    skirt(mesh, "skirts_1", 0.04, 0.028)
    skirt(mesh, "skirts_2", 0.055, 0.05)
    arches(mesh, "skirts_2")
    spoilers(mesh)
    bonnets(mesh)
    wheels(mesh)
    brakes(mesh)
    exhausts(mesh)
    neon(mesh)
    return mesh


def write(mesh, name, anchors):
    with open(os.path.join(ASSETS, "models", "entity", name + ".json"), "w") as out:
        json.dump({"texture": "golf_customs", "parts": mesh.parts, "anchors": anchors}, out, separators=(",", ":"))
        out.write("\n")
    print("%s: %d parts, %d quads" % (name, len(mesh.parts), sum(len(v) // 23 for v in mesh.parts.values())))


def main():
    os.makedirs(ENTITY_TEX, exist_ok=True)
    atlas = build_atlas()
    write(golf(atlas), "golf_customs", {})
    # A fleet car's parts go on beside its standard bumpers rather than in their place
    for vehicle, (build, anchors) in FITTED.items():
        write(build(atlas, vehicle), vehicle + "_customs", anchors)
    save(atlas.image, "golf_customs.png")
    save(paint_shade(), "golf_customs_paint.png")
    save(flake(), "customs_flake.png")
    save(chrome_map(), "customs_chrome.png")
    save(glow(), "customs_glow.png")
    save(livery_top("twin"), "livery_1.png")
    save(livery_top("offset"), "livery_2.png")
    save(livery_side("rally"), "livery_3.png")
    save(livery_side("flames"), "livery_4.png")
    save(livery_roof(), "livery_5.png")


if __name__ == "__main__":
    main()
