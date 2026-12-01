#!/usr/bin/env python3
"""Procedurally builds the rest of the fleet, each vehicle after a real one of the Golf's day:

  saloon       Mercedes-Benz 190 E 2.0 (W201)         pickup       Dodge Ram 1500 (BR/BE), regular cab 4x4
  estate       Volvo 240 GL estate (245)              crew_pickup  Land Rover Defender 130 crew cab, 200Tdi
  coupe        Porsche 944 S2                         box_truck    Mercedes-Benz 814 (LK) with a box body
  dump_truck   KrAZ-256B 6x4 tipper                   bulldozer    Caterpillar D7G

Run from the repository root:  python3 tools/gen_fleet.py   (add --no-preview to skip the renders)
Needs numpy and Pillow. Writes one mesh per vehicle, the shared fleet atlas and its paint mask, item icons, item
models, recipes, names in the language files and data/golfgti/fleet.json, which the mod reads for each vehicle's
dimensions and drivetrain. Dimensions, weights, engines and gearing are the real vehicles'; see FLEET at the bottom.

The meshes use the same layout as the Golf's (tools/gen_assets.py): parts are flat lists of quads, four vertices of
(x, y, z, u, v) and a face normal, authored in metres and exported scaled by S. Axes: +x = left, +y up, +z forward.
Part and anchor names are the ones GolfRenderer already draws; the fleet adds wheel_rear (twin rear wheels),
tool / tool_paint (dozer blade, tipper body), track_pad, pod / pod_paint / pod_lt (pop-up headlamps) and wheels
beyond the fourth (a second rear axle).

Bodies are lofted from rounded sections (loft), then bowed and raked at the ends (warp). Paint is shaded per vertex
along a ramp in the paint mask (shade_of), and the art is drawn at K pixels per unit.
"""
import json, math, os, sys
from collections import defaultdict
from types import SimpleNamespace
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "src/main/resources")
ASSETS = os.path.join(RES, "assets/golfgti")
DATA = os.path.join(RES, "data/golfgti")
OUT = os.path.join(ROOT, "tools/out")
S = 1.2
ATLAS = 2048      # width of the shared atlas
ATLAS_H = 4096    # its height: the Ram's art needed the room
K = 2              # texture pixels per unit of the drawing code below

# ---------------------------------------------------------------- atlas ----
tex = Image.new("RGBA", (ATLAS, ATLAS_H), (0, 0, 0, 0))
pnt = Image.new("RGBA", (ATLAS, ATLAS_H), (0, 0, 0, 0))
_shelf = [2, 2, 0]


class _Font:
    """A font sized, and measured, in drawing units."""

    def __init__(self, px):
        try:
            self.f = ImageFont.load_default(size=px * K)
        except TypeError:
            self.f = ImageFont.load_default()

    def getbbox(self, txt):
        return tuple(c / K for c in self.f.getbbox(txt))


def font(px):
    return _Font(px)


class _Draw:
    """ImageDraw in drawing units: coordinates are scaled by k and filled shapes cover whole units."""

    def __init__(self, img, k):
        self.d, self.k = ImageDraw.Draw(img), k

    def _pts(self, xy):
        k = self.k
        if isinstance(xy[0], (tuple, list)):
            return [(q[0] * k, q[1] * k) for q in xy]
        return [c * k for c in xy]

    def _box(self, xy):
        k = self.k
        return [xy[0] * k, xy[1] * k, (xy[2] + 1) * k - 1, (xy[3] + 1) * k - 1]

    def _w(self, width):
        return max(1, int(round(width * self.k)))

    def line(self, xy, fill=None, width=1):
        self.d.line(self._pts(xy), fill=fill, width=self._w(width))

    def rectangle(self, xy, fill=None, outline=None, width=1):
        self.d.rectangle(self._box(xy), fill=fill, outline=outline, width=self._w(width))

    def ellipse(self, xy, fill=None, outline=None, width=1):
        self.d.ellipse(self._box(xy), fill=fill, outline=outline, width=self._w(width))

    def polygon(self, xy, fill=None):
        self.d.polygon(self._pts(xy), fill=fill)

    def text(self, xy, txt, font=None, fill=None):
        self.d.text((xy[0] * self.k, xy[1] * self.k), txt, font=font.f if font else None, fill=fill)


class Panel:
    """A rectangle of the atlas, drawn in units of k pixels; uv(a, b) takes 0..1 across and up it."""

    def __init__(self, w, h, fill=(0, 0, 0, 0), k=None, at=None):
        self.k = K if k is None else k
        w, h = int(math.ceil(w)), int(math.ceil(h))
        rw, rh = w * self.k, h * self.k
        if at is not None:
            # Placed by the caller (the 944's own packer), outside the shelf the rest of the fleet shares
            self.x, self.y, self.w, self.h, self.rw, self.rh = at[0], at[1], w, h, rw, rh
        else:
            if _shelf[0] + rw + 2 > ATLAS:
                _shelf[0], _shelf[1], _shelf[2] = 2, _shelf[1] + _shelf[2] + 2, 0
            self.x, self.y, self.w, self.h, self.rw, self.rh = _shelf[0], _shelf[1], w, h, rw, rh
            _shelf[0] += rw + 2
            _shelf[2] = max(_shelf[2], rh)
        assert self.y + rh < ATLAS_H, "atlas full"
        self.img = Image.new("RGBA", (rw, rh), fill)
        self.d = _Draw(self.img, self.k)

    def uv(self, a, b):
        return ((self.x + 0.5 + a * (self.rw - 1)) / ATLAS, (self.y + 0.5 + (1 - b) * (self.rh - 1)) / ATLAS_H)

    def c(self):
        return self.uv(0.5, 0.5)

    def corners(self):
        """bl, br, tr, tl"""
        return [self.uv(0, 0), self.uv(1, 0), self.uv(1, 1), self.uv(0, 1)]

    def commit(self, target=None):
        (target or tex).paste(self.img, (self.x, self.y))
        return self


MAT = {}


def swatch(name, color):
    p = Panel(8, 8, color, k=1)
    p.commit()
    MAT[name] = p.c()


for _name, _color in {
    "black": (22, 22, 24, 255), "plastic": (38, 39, 42, 255), "rubber": (26, 26, 27, 255), "under": (30, 30, 32, 255),
    "well": (18, 18, 19, 255), "lining": (58, 60, 64, 255), "trim": (74, 76, 80, 255), "carpet": (44, 44, 48, 255),
    "chrome": (196, 200, 206, 255), "steel": (128, 132, 138, 255), "dark_steel": (72, 75, 80, 255),
    "white": (236, 236, 232, 255), "box": (228, 230, 226, 255), "seam": (12, 12, 14, 255), "wood": (124, 92, 58, 255),
    "amber": (232, 140, 28, 255), "red": (170, 22, 20, 255), "lens": (226, 232, 236, 255), "revlens": (214, 214, 210, 255),
    "glass": (118, 156, 150, 112), "glow_white": (255, 248, 225, 255), "glow_amber": (255, 150, 20, 255),
    "glow_red": (255, 30, 20, 255), "glow_dim": (120, 16, 10, 255), "glow_park": (120, 112, 96, 255),
    "needle": (240, 96, 30, 255), "hazard": (224, 178, 28, 255), "rust": (96, 70, 52, 255),
    "cladding": (104, 106, 110, 255), "limestone": (214, 210, 190, 255), "galv": (150, 156, 160, 255),
    "alu": (190, 194, 198, 255), "cat_yellow": (229, 168, 18, 255), "stripe1": (232, 120, 30, 255),
    "stripe2": (240, 196, 48, 255), "stripe3": (176, 36, 28, 255), "tan": (150, 122, 86, 255), "khaki": (92, 100, 70, 255),
    "darkred": (96, 14, 14, 255),
}.items():
    swatch(_name, _color)

# Paint: transparent in the atlas; in the paint mask a ramp from shadow to full light that the renderer tints.
# Every vertex of the paintwork picks its own brightness along it, which is how the bodies are shaded.
P_PAINT = Panel(256, 4, k=1)
for _x in range(256):
    _s = int(255 * (0.25 + 0.75 * _x / 255.0))
    P_PAINT.d.line([_x, 0, _x, 3], fill=(_s, _s, _s, 255))
P_PAINT.commit(pnt)


def paint_uv(b):
    return P_PAINT.uv(min(1.0, max(0.0, b)), 0.5)


def shade_of(ny, y):
    """Brightness of paint that faces up by ny, at height y: lighter towards the sky, darker low down and underneath."""
    b = 0.80 + (0.20 if ny >= 0 else 0.35) * ny
    return max(0.3, min(1.0, b * (0.86 + 0.14 * min(1.0, max(0.0, y / (0.55 * HEIGHT[0]))))))


def text_panel(txt, px, fg, bg=(0, 0, 0, 0), pad=1):
    """A line of lettering, cut out unless given a background."""
    f = font(px)
    l, t, r, b = f.getbbox(txt)
    p = Panel(r - l + 2 * pad, b - t + 2 * pad, bg)
    p.d.text((pad - l, pad - t), txt, font=f, fill=fg)
    return p.commit()


def _noise(panel, base, amount, seed):
    rng = np.random.default_rng(seed)
    a = np.clip(np.array(base[:3])[None, None, :] + rng.integers(-amount, amount + 1, (panel.rh, panel.rw, 1)), 0, 255)
    panel.img = Image.fromarray(np.dstack([a, np.full((panel.rh, panel.rw, 1), 255)]).astype(np.uint8), "RGBA")
    panel.d = _Draw(panel.img, panel.k)


def star(d, cx, cy, r, color, width=2):
    """The three-pointed star in its ring."""
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=width)
    for a in (90, 210, 330):
        d.line([cx, cy, cx + r * math.cos(math.radians(a)), cy - r * math.sin(math.radians(a))], fill=color, width=width)


def wheel_face(style, color=(186, 190, 196), n=5):
    """Wheel seen from outside: tyre wall round the edge, the rim and its centre drawn by style."""
    p = Panel(96, 96)
    d = p.d
    c = 47.5
    dark = (26, 26, 28, 255)
    clear = (0, 0, 0, 0)
    col = tuple(color) + (255,)
    shade = tuple(int(k * 0.62) for k in color) + (255,)
    d.ellipse([0, 0, 95, 95], fill=(24, 24, 25, 255))

    def ring(r, fill):
        d.ellipse([c - r, c - r, c + r, c + r], fill=fill)

    def holes(count, radius, size, fill=dark, phase=0.0):
        for i in range(count):
            a = i * 2 * math.pi / count + phase
            x, y = c + radius * math.cos(a), c + radius * math.sin(a)
            d.ellipse([x - size, y - size, x + size, y + size], fill=fill)

    if style == "holes15":          # Mercedes 15-hole alloy
        ring(33, col)
        ring(30, shade)
        ring(28, col)
        holes(15, 22, 2.6, clear)
        ring(11, shade)
        ring(9, col)
        star(d, c, c, 6, (90, 92, 96, 255), 1)
    elif style == "hubcap":         # Volvo steel wheel under a slotted trim
        ring(33, (60, 62, 66, 255))
        ring(30, col)
        for i in range(12):
            a = i * math.pi / 6
            d.line([c + 19 * math.cos(a), c + 19 * math.sin(a), c + 27 * math.cos(a), c + 27 * math.sin(a)], fill=dark, width=3)
        ring(13, (40, 41, 44, 255))
        ring(7, col)
    elif style == "spokes":         # Porsche Design 90: seven flat spokes
        ring(33, col)
        ring(29, clear)
        for i in range(n):
            a = i * 2 * math.pi / n - math.pi / 2
            ox, oy = math.cos(a), math.sin(a)
            px, py = -oy, ox
            d.polygon([(c + 5 * px, c + 5 * py), (c - 5 * px, c - 5 * py), (c + 30 * ox - 5 * px, c + 30 * oy - 5 * py), (c + 30 * ox + 5 * px, c + 30 * oy + 5 * py)], fill=col)
        ring(10, col)
        ring(5, shade)
    elif style == "hub6":           # KrAZ: no wheel disc, the rim is clamped to a six-spoked hub
        ring(33, shade)
        ring(30, clear)
        for i in range(6):
            a = i * math.pi / 3
            ox, oy = math.cos(a), math.sin(a)
            px, py = -oy, ox
            d.polygon([(c + 9 * px, c + 9 * py), (c - 9 * px, c - 9 * py), (c + 31 * ox - 6 * px, c + 31 * oy - 6 * py), (c + 31 * ox + 6 * px, c + 31 * oy + 6 * py)], fill=col)
            d.ellipse([c + 28 * ox - 2, c + 28 * oy - 2, c + 28 * ox + 2, c + 28 * oy + 2], fill=dark)
        ring(13, col)
        ring(8, shade)
        holes(8, 10.5, 1.2)
    else:                           # pressed steel: ventilation holes, studs and a hub cap
        ring(33, shade)
        ring(31, col)
        ring(24, shade)
        ring(23, col)
        holes(n, 18, 3.4 if n < 9 else 2.6, clear)
        ring(10, shade if style == "steel" else (190, 194, 200, 255))
        holes(6 if n > 5 else 5, 6.5, 1.1)
    return p.commit()


# What is seen through the wheel: the brake disc, its hub and the caliper
P_BRAKE = Panel(48, 48, (18, 18, 20, 255))
P_BRAKE.d.ellipse([9, 9, 38, 38], fill=(132, 136, 140, 255))
P_BRAKE.d.ellipse([11, 11, 36, 36], fill=(112, 116, 120, 255))
P_BRAKE.d.ellipse([17, 17, 30, 30], fill=(52, 54, 58, 255))
P_BRAKE.d.rectangle([18, 5, 29, 13], fill=(60, 62, 66, 255))
P_BRAKE.commit()

P_TREAD = Panel(32, 16, (30, 30, 31, 255))
for _x in range(0, 32, 8):
    P_TREAD.d.line([_x, 0, _x + 4, 7], fill=(14, 14, 15, 255), width=2)
    P_TREAD.d.line([_x + 4, 8, _x, 15], fill=(14, 14, 15, 255), width=2)
P_TREAD.commit()

# Deep blocks for the off-road and lorry tyres
P_TREAD_MUD = Panel(32, 16, (28, 28, 29, 255))
for _x in range(0, 32, 8):
    P_TREAD_MUD.d.rectangle([_x, 0, _x + 2, 15], fill=(10, 10, 11, 255))
    P_TREAD_MUD.d.rectangle([_x + 4, 6, _x + 7, 9], fill=(10, 10, 11, 255))
P_TREAD_MUD.commit()


def lamp_rect(w=48, h=24, bezel=(150, 154, 160, 255)):
    p = Panel(w, h, bezel)
    p.d.rectangle([2, 2, w - 3, h - 3], fill=(222, 228, 232, 255))
    for x in range(5, w - 3, 4):
        p.d.line([x, 3, x, h - 4], fill=(196, 204, 210, 255))
    cy = h / 2
    p.d.ellipse([w / 2 - 6, cy - 6, w / 2 + 6, cy + 6], fill=(246, 248, 242, 255))
    return p.commit()


def lamp_round(px=32, bezel=(170, 174, 180, 255), lens=(224, 230, 234, 255)):
    p = Panel(px, px)
    p.d.ellipse([0, 0, px - 1, px - 1], fill=bezel)
    p.d.ellipse([3, 3, px - 4, px - 4], fill=lens)
    for x in range(6, px - 5, 4):
        p.d.line([x, 6, x, px - 7], fill=tuple(int(k * 0.9) for k in lens[:3]) + (255,))
    p.d.ellipse([px / 2 - 5, px / 2 - 5, px / 2 + 4, px / 2 + 4], fill=(248, 248, 242, 255))
    return p.commit()


def ribbed(color):
    """A lamp lens moulded in ribs, as Mercedes did to keep them clean."""
    p = Panel(16, 16, color)
    for y in range(0, 16, 4):
        p.d.line([0, y, 15, y], fill=tuple(int(k * 0.6) for k in color[:3]) + (255,))
    return p.commit()


def plate(text, fg=(20, 20, 22, 255), bg=(234, 234, 226, 255), w=56, h=13, band=None):
    p = Panel(w, h, bg)
    p.d.rectangle([0, 0, w - 1, h - 1], outline=fg)
    if band:
        p.d.rectangle([1, 1, 5, h - 2], fill=band)
    f = font(10)
    l, t, r, b = f.getbbox(text)
    p.d.text(((w - (r - l)) / 2 - l + (3 if band else 0), (h - (b - t)) / 2 - t), text, font=f, fill=fg)
    return p.commit()


P_LAMP = lamp_rect()
P_ROUND = lamp_round()
P_ROUND_AMBER = lamp_round(16, (60, 60, 62, 255), (236, 150, 36, 255))
P_ROUND_RED = lamp_round(16, (60, 60, 62, 255), (190, 26, 22, 255))
P_ROUND_WHITE = lamp_round(16, (60, 60, 62, 255), (228, 228, 222, 255))
P_RIB = {"red": ribbed((176, 24, 22, 255)), "amber": ribbed((232, 140, 28, 255)), "white": ribbed((218, 218, 212, 255))}

# Round glows for round lamps: the overlay layer is additive, so black draws nothing
RGLOW = {}
for _name, _color in (("white", (255, 248, 225)), ("amber", (255, 150, 20)), ("red", (255, 30, 20)), ("dim", (120, 16, 10)), ("park", (120, 112, 96))):
    _p = Panel(16, 16, (0, 0, 0, 255))
    _p.d.ellipse([1, 1, 14, 14], fill=_color + (255,))
    RGLOW[_name] = _p.commit()
GLOW = {"white": "glow_white", "amber": "glow_amber", "red": "glow_red", "dim": "glow_dim", "park": "glow_park"}


def cloth(base, stripe=None, period=8, seed=3, check=False):
    p = Panel(32, 32)
    _noise(p, base, 6, seed)
    if stripe:
        for x in range(0, 32, period):
            p.d.line([x, 0, x, 31], fill=stripe)
        if check:
            for y in range(0, 32, period):
                p.d.line([0, y, 31, y], fill=stripe)
    return p.commit()


P_DASH = Panel(32, 32)
_noise(P_DASH, (34, 35, 38), 4, 5)
P_DASH.commit()

P_PLANK = Panel(32, 32)
_noise(P_PLANK, (60, 62, 66), 6, 7)
for _x in range(0, 32, 8):
    P_PLANK.d.line([_x, 0, _x, 31], fill=(38, 40, 43, 255))
P_PLANK.commit()

P_WOOD = Panel(32, 32)
_noise(P_WOOD, (132, 100, 64), 8, 9)
for _x in range(0, 32, 6):
    P_WOOD.d.line([_x, 0, _x, 31], fill=(84, 62, 40, 255))
P_WOOD.commit()

P_PAD = Panel(32, 16, (58, 58, 60, 255))
P_PAD.d.rectangle([0, 5, 31, 10], fill=(92, 92, 94, 255))
P_PAD.d.line([0, 0, 31, 0], fill=(22, 22, 24, 255))
P_PAD.commit()

P_MIRROR = Panel(32, 20)
for _y in range(20):
    _t = _y / 19.0
    P_MIRROR.d.line([0, _y, 31, _y], fill=(int(170 - 90 * _t), int(190 - 100 * _t), int(205 - 110 * _t), 255))
P_MIRROR.commit()

P_BEAM = Panel(32, 64, k=1)
for _y in range(64):
    for _x in range(32):
        _across = 1 - abs(_x - 15.5) / 15.5
        _g = int(255 * max(0.0, (_y / 63.0)) ** 1.6 * min(1.0, _across * 2.2) * 0.55)
        P_BEAM.img.putpixel((_x, _y), (_g, int(_g * 0.97), int(_g * 0.86), 255))
P_BEAM.commit()

# Roller shutter of the box lorry, and louvres
P_SHUTTER = Panel(32, 32, (206, 208, 206, 255))
for _y in range(0, 32, 4):
    P_SHUTTER.d.line([0, _y, 31, _y], fill=(150, 152, 152, 255))
P_SHUTTER.commit()

# One panel of a lorry's box body: sheet between aluminium sections
P_BOXSIDE = Panel(48, 96, (226, 228, 224, 255))
P_BOXSIDE.d.rectangle([0, 0, 47, 95], outline=(176, 180, 180, 255))
P_BOXSIDE.d.line([1, 2, 1, 93], fill=(240, 242, 238, 255))
for _y in (24, 48, 72):
    P_BOXSIDE.d.line([2, _y, 45, _y], fill=(214, 216, 212, 255))
P_BOXSIDE.commit()

P_LOUVRE = Panel(32, 16)
for _x in range(2, 32, 4):
    P_LOUVRE.d.rectangle([_x, 1, _x + 1, 14], fill=(16, 16, 18, 255))
P_LOUVRE.commit()

# Centre of the dashboard: vents, radio, heater slides
P_STACK = Panel(48, 40, (30, 31, 34, 255))
for _x in (4, 26):
    P_STACK.d.rectangle([_x, 3, _x + 18, 11], fill=(12, 12, 14, 255))
    for _k in range(_x + 2, _x + 18, 3):
        P_STACK.d.line([_k, 4, _k, 10], fill=(52, 54, 58, 255))
P_STACK.d.rectangle([6, 15, 41, 25], fill=(16, 16, 18, 255), outline=(90, 92, 96, 255))
P_STACK.d.rectangle([14, 17, 33, 23], fill=(40, 70, 52, 255))
for _x in (8, 38):
    P_STACK.d.ellipse([_x - 2, 18, _x + 2, 22], fill=(120, 122, 126, 255))
for _y in (30, 35):
    P_STACK.d.line([8, _y, 39, _y], fill=(80, 82, 86, 255))
    P_STACK.d.rectangle([14 + _y % 9, _y - 1, 17 + _y % 9, _y + 1], fill=(200, 200, 196, 255))
P_STACK.commit()

# Instrument cluster: speedometer left, rev counter right, fuel below and temperature above the middle
CLUSTER = {"speed": (0.24, 0.5), "rpm": (0.76, 0.5), "fuel": (0.5, 0.26), "temp": (0.5, 0.76)}


def _cluster(lit):
    p = Panel(96, 40, (30, 22, 12, 255) if lit else (14, 14, 16, 255))
    d = p.d
    ink = (255, 190, 90, 255) if lit else (214, 214, 206, 255)
    for key, r in (("speed", 17), ("rpm", 17), ("fuel", 7), ("temp", 7)):
        cx, cy = CLUSTER[key][0] * 95, (1 - CLUSTER[key][1]) * 39
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(46, 30, 12, 255) if lit else (24, 25, 28, 255), outline=ink)
        sweep = (-135, 135, 13) if r > 10 else (-60, 60, 5)
        for i in range(sweep[2]):
            a = math.radians(sweep[0] + (sweep[1] - sweep[0]) * i / (sweep[2] - 1))
            d.line([cx + (r - 4) * math.sin(a), cy - (r - 4) * math.cos(a), cx + (r - 1) * math.sin(a), cy - (r - 1) * math.cos(a)],
                   fill=(230, 60, 40, 255) if key == "rpm" and i > 10 else ink)
    return p.commit()


P_CLUSTER = _cluster(False)
P_CLUSTER_LIT = _cluster(True)

# ---------------------------------------------------------------- mesh -----
parts = defaultdict(list)
ANCH = {}
HEIGHT = [1.5]
XF = [None]


def V(*a):
    return np.array(a, float)


def _unit(p):
    n = np.cross(p[1] - p[0], p[2] - p[0])
    if np.linalg.norm(n) < 1e-9:
        n = np.cross(p[2] - p[0], p[3] - p[0])
    return None if np.linalg.norm(n) < 1e-9 else n / np.linalg.norm(n)


def Q(part, pts, uv, out=None):
    """One quad. uv is a single point or four; out makes the face point that way (a vector, or a function of the centre)."""
    p = [np.array(v, float) for v in pts]
    n = _unit(p)
    if n is None:
        return None
    uvs = [tuple(uv)] * 4 if not isinstance(uv[0], (tuple, list)) else [tuple(u) for u in uv]
    if callable(out):
        out = out(sum(p) / 4)
    if out is not None and np.dot(n, np.array(out, float)) < 0:
        n, p, uvs = -n, p[::-1], uvs[::-1]
    if XF[0] is not None:
        p = [XF[0](q) for q in p]
        n = _unit(p)
    parts[part].append((p, uvs, n))
    return n


def _mat(m):
    return m.corners() if isinstance(m, Panel) else MAT[m]


def paint(part, pts, out, lining="lining", bright=None):
    """
    A painted outer skin (part + "_paint") with an inner skin behind it, since the paint is drawn single-sided.
    bright gives each corner its brightness; left out, it follows from which way the face looks and how high it is.
    """
    p = [np.array(q, float) for q in pts]
    if bright is None:
        n = _unit(p)
        o = out(sum(p) / 4) if callable(out) else out
        ny = 0.0 if n is None else float(n[1]) * (-1 if o is not None and np.dot(n, np.array(o, float)) < 0 else 1)
        bright = [shade_of(ny, q[1]) for q in p]
    n = Q(part + "_paint", p, [paint_uv(b) for b in bright], out)
    if n is not None and lining:
        Q("body" if part == "body" else part, [q - n * 0.014 for q in p][::-1], MAT[lining], -n)


def face(part, pts, mat, out):
    """A quad of paintwork ("paint") or of a material or texture."""
    if mat == "paint":
        paint(part, pts, out, lining=None)
    else:
        Q(part, pts, _mat(mat), out)


def box(part, lo, hi, mat, skip=(), mats=None):
    """Axis-aligned box. skip and mats name faces: x+ x- y+ y- z+ z-. A material of "paint" makes that face paintwork."""
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    faces = {
        "x+": ([(x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0)], (1, 0, 0)),
        "x-": ([(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)], (-1, 0, 0)),
        "y+": ([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], (0, 1, 0)),
        "y-": ([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], (0, -1, 0)),
        "z+": ([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], (0, 0, 1)),
        "z-": ([(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)], (0, 0, -1)),
    }
    for key, (pts, n) in faces.items():
        if key not in skip:
            face(part, pts, (mats or {}).get(key, mat), n)


def sbox(part, a, b, half_w, thick, mat):
    """A slab from point a to point b in the y-z plane, half_w either side of x = a[0], thick across."""
    a, b = V(*a), V(*b)
    along = b - a
    side = np.cross(V(1, 0, 0), along)
    side = side / np.linalg.norm(side) * thick / 2
    ring = [a - side, a + side, b + side, b - side]
    for sx in (-1, 1):
        face(part, [r + V(sx * half_w, 0, 0) for r in ring], mat, (sx, 0, 0))
    for i in range(4):
        r0, r1 = ring[i], ring[(i + 1) % 4]
        mid = (r0 + r1) / 2 - (a + b) / 2
        face(part, [r0 + V(-half_w, 0, 0), r0 + V(half_w, 0, 0), r1 + V(half_w, 0, 0), r1 + V(-half_w, 0, 0)], mat, mid)


def rod(part, a, b, r, mat, n=6):
    """A round bar between two points."""
    a, b = V(*a), V(*b)
    along = (b - a) / np.linalg.norm(b - a)
    u = np.cross(along, V(0, 1, 0) if abs(along[1]) < 0.9 else V(1, 0, 0))
    u /= np.linalg.norm(u)
    w = np.cross(along, u)
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        d0, d1 = u * math.cos(a0) + w * math.sin(a0), u * math.cos(a1) + w * math.sin(a1)
        face(part, [a + d0 * r, a + d1 * r, b + d1 * r, b + d0 * r], mat, d0 + d1)


def cyl(part, c, axis, r, h, n, mat, caps=True, cap_mat=None, r1=None):
    """Cylinder centred on c along axis (0 x, 1 y, 2 z), height h; r1 gives the far end another radius."""
    c = V(*c)
    r1 = r if r1 is None else r1
    u, w = [(1, 2), (2, 0), (0, 1)][axis]

    def pt(rad, a, side):
        p = c.copy()
        p[axis] += side * h / 2
        p[u] += rad * math.cos(a)
        p[w] += rad * math.sin(a)
        return p

    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        mid = pt(1, (a0 + a1) / 2, 0) - c
        face(part, [pt(r, a0, -1), pt(r, a1, -1), pt(r1, a1, 1), pt(r1, a0, 1)], mat, mid)
        if caps:
            for side, rad in ((-1, r), (1, r1)):
                o = V(0, 0, 0)
                o[axis] = side
                centre = c.copy()
                centre[axis] += side * h / 2
                m = cap_mat or mat
                if m == "paint":
                    paint(part, [centre, pt(rad, a0, side), pt(rad, a1, side), centre], o, lining=None)
                else:
                    Q(part, [centre, pt(rad, a0, side), pt(rad, a1, side), centre], m.c() if isinstance(m, Panel) else MAT[m], o)


def disc(part, c, axis, r, tex_panel, sgn, n=12):
    """A round textured face (a lamp, a badge) on the end of something."""
    c = V(*c)
    u, w = [(1, 2), (2, 0), (0, 1)][axis]
    o = V(0, 0, 0)
    o[axis] = sgn
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        pts, uvs = [c], [tex_panel.uv(0.5, 0.5)]
        for a in (a0, a1):
            p = c.copy()
            p[u] += r * math.cos(a)
            p[w] += r * math.sin(a)
            pts.append(p)
            uvs.append(tex_panel.uv(0.5 + 0.5 * math.cos(a), 0.5 + 0.5 * math.sin(a)))
        Q(part, pts + [c], uvs + [uvs[0]], o)


def ip(z, pts):
    """Piecewise linear through (z, value) points given in falling z."""
    zs = [p[0] for p in pts][::-1]
    ys = [p[1] for p in pts][::-1]
    return float(np.interp(z, zs, ys))


def zquad(part, x0, x1, y0, y1, z, tex_or_mat, sgn):
    """A face on the nose (sgn 1) or tail (-1), lettering the right way round, in strips that can follow a curved end."""
    x0, x1 = min(x0, x1), max(x0, x1)
    n = max(1, int(math.ceil((x1 - x0) / 0.13)))
    for i in range(n):
        fa, fb = i / n, (i + 1) / n
        xa, xb = x0 + (x1 - x0) * fa, x0 + (x1 - x0) * fb
        if isinstance(tex_or_mat, Panel):
            ua, ub = (fa, fb) if sgn > 0 else (1 - fa, 1 - fb)
            uv = [tex_or_mat.uv(ua, 0), tex_or_mat.uv(ub, 0), tex_or_mat.uv(ub, 1), tex_or_mat.uv(ua, 1)]
        else:
            uv = MAT[tex_or_mat]
        Q(part, [V(xa, y0, z), V(xb, y0, z), V(xb, y1, z), V(xa, y1, z)], uv, (0, 0, sgn))


def xbox(part, lo, hi, mat, skip=(), mats=None):
    """A box cut into lengths across the car, so that a bumper can follow a curved end."""
    n = max(1, int(math.ceil((hi[0] - lo[0]) / 0.2)))
    for i in range(n):
        xa, xb = lo[0] + (hi[0] - lo[0]) * i / n, lo[0] + (hi[0] - lo[0]) * (i + 1) / n
        box(part, (xa, lo[1], lo[2]), (xb, hi[1], hi[2]), mat, skip=tuple(skip) + (("x-",) if i else ()) + (("x+",) if i < n - 1 else ()), mats=mats)


# ---------------------------------------------------------------- lamps ----
OVERLAYS = {
    "head": (("lt_low", "white"), ("lt_high", "white"), ("lt_park", "park")), "low": (("lt_low", "white"), ("lt_park", "park")),
    "high": (("lt_high", "white"),), "park": (("lt_park", "park"),), "ind": (("IND", "amber"),),
    "brake": (("lt_brake", "red"), ("lt_park", "dim")), "tail": (("lt_park", "dim"),), "rev": (("lt_rev", "white"),), "none": (),
}


def lamp(kind, x0, x1, y0, y1, z, texture, sgn=1, part="body", round_=False, sides=(1, -1)):
    """A lamp lens on the nose or tail, mirrored to both sides, with the overlays that light it."""
    for sx in sides:
        zquad(part, sx * x0, sx * x1, y0, y1, z, texture, 1 if isinstance(texture, Panel) else sgn)
        if sgn < 0 and isinstance(texture, Panel):
            # zquad faced it forwards to keep the lens unmirrored: turn the quads it just made
            k = max(1, int(math.ceil(abs(x1 - x0) / 0.13)))
            parts[part][-k:] = [(q[0][::-1], q[1][::-1], -q[2]) for q in parts[part][-k:]]
        for name, col in OVERLAYS[kind]:
            if name == "IND":
                name = "lt_left" if sx > 0 else "lt_right"
            zquad(name, sx * x0, sx * x1, y0, y1, z + sgn * 0.004, RGLOW[col] if round_ else GLOW[col], sgn)


def side_lamp(kind, x, z0, z1, y0, y1, texture, part="body", sides=(1, -1)):
    """A lamp facing sideways: a wrapped indicator, a repeater or a marker. x may be a function of (z, y) that follows the flank."""
    at = x if callable(x) else (lambda z, y: x)
    for sx in sides:
        pts = [V(sx * at(z0, y0), y0, z0), V(sx * at(z1, y0), y0, z1), V(sx * at(z1, y1), y1, z1), V(sx * at(z0, y1), y1, z0)]
        Q(part, pts, _mat(texture), (sx, 0, 0))
        for name, col in OVERLAYS[kind]:
            if name == "IND":
                name = "lt_left" if sx > 0 else "lt_right"
            Q(name, [q + V(sx * 0.004, 0, 0) for q in pts], MAT[GLOW[col]], (sx, 0, 0))


def beams(lx, yl, z0, low=9.0, high=20.0):
    """Headlamp beams: a flat fan on the road and an upright one, as the Golf has."""
    uv = [P_BEAM.uv(0.47, 0), P_BEAM.uv(0.53, 0), P_BEAM.uv(1, 1), P_BEAM.uv(0, 1)]
    for sx in (1, -1):
        x = sx * lx
        for part, length, spread, drop in (("beam_low", low, 1.7, yl - 0.09), ("beam_high", high, 2.6, yl - 0.24)):
            Q(part, [V(x - 0.10, yl, z0), V(x + 0.10, yl, z0), V(x * 1.4 + spread, yl - drop, z0 + length), V(x * 1.4 - spread, yl - drop, z0 + length)], uv, (0, 1, 0))
            Q(part, [V(x, yl - 0.07, z0), V(x, yl + 0.07, z0), V(x * 1.4, yl - drop + 0.9, z0 + length), V(x * 1.4, yl - drop - 0.2, z0 + length)], uv, (sx, 0, 0))


# ---------------------------------------------------------------- shell ----
FRT = [1.0, 0.8, 0.5, 0.2, -0.2, -0.5, -0.8, -1.0]           # across a bonnet or boot lid
FRR = [0.9, 0.6, 0.3, 0.0, -0.3, -0.6, -0.9]                 # across a roof, between the cant rails
FRC = [1.0, 0.82, 0.6, 0.3, 0.0, -0.3, -0.6, -0.82, -1.0]    # across the nose and tail
WELL = 0.34
NL, NU, NC = 3, 3, 3


def bez(a, c, b, t):
    return a * (1 - t) ** 2 + c * (2 * t * (1 - t)) + b * t * t


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def loft(v):
    """
    The body shell. Each section across the car runs from the sill, rolled under, out to the crease, in again to the
    waist, round the shoulder onto the bonnet or deck, or up the glass and round the cant rail onto the roof.
    """
    W, sill, R = v["W"], v["sill"], v["R"]
    Ra = R + v.get("arch_gap", 0.07)
    belt, roof = v["belt"], v.get("roof")
    wprof = v.get("wprof")
    z_nose, z_tail = belt[0][0], belt[-1][0]
    arches = [a for a in v.get("arch_axles", v["axles"]) if z_tail + Ra < a < z_nose - Ra]
    doors, pillars, bed = v.get("doors"), v.get("pillars", []), v.get("bed")
    hatch_z = v.get("hatch_z")
    taper, tl = v.get("taper", 0.08), v.get("taper_len", 0.22)
    tuck, shoulder, tumble = v.get("tuck", 0.035), v.get("shoulder", 0.03), v.get("tumble", 0.12)
    rnd = max(0.008, v.get("round", 0.04))
    rv = rnd * 0.8
    crown_roof, crown_deck = v.get("crown", 0.035), v.get("deck_crown", 0.02)
    trim = v.get("window_trim", "black")
    if roof:
        z_cowl, z_header, z_rh, z_base = [p[0] for p in roof]
        roof_top, roof_min = max(p[1] for p in roof), min(p[1] for p in roof)
    eps = 1e-4

    zs = {z_nose, z_tail, z_nose - tl, z_tail + tl, z_nose - tl / 2, z_tail + tl / 2}
    zs |= {p[0] for p in belt} | set(v.get("cuts", ())) | set(v.get("seams", ()))
    # Enough sections near the ends for them to be bent round in plan
    zs |= {z_nose - d for d in (0.12, 0.3, 0.5)} | {z_tail + d for d in (0.12, 0.3, 0.5)}
    if roof:
        zs |= {p[0] for p in roof}
        zs |= {(z_cowl + z_header) / 2, (z_rh + z_base) / 2}
    if wprof:
        zs |= {p[0] for p in wprof}
    for a in arches:
        zs |= {a + Ra * math.cos(t) for t in np.linspace(0, math.pi, 13)}
    for z0, z1 in pillars:
        zs |= {z0, z1}
    if doors:
        zs |= set(doors)
    if bed:
        zs |= set(bed)
    if hatch_z is not None:
        zs.add(hatch_z)
    zs = sorted({round(z, 4) for z in zs if z_tail - eps <= z <= z_nose + eps}, reverse=True)

    def width(z):
        t = max(0.0, 1 - (z_nose - z) / tl, 1 - (z - z_tail) / tl)
        return (ip(z, wprof) if wprof else W) - taper * t * t

    def bottom(z):
        y = sill + v.get("nose_lift", 0.06) * max(0.0, 1 - (z_nose - z) / 0.5) + v.get("tail_lift", 0.06) * max(0.0, 1 - (z - z_tail) / 0.5)
        for a in arches:
            if abs(z - a) < Ra:
                y = max(y, R + math.sqrt(max(0.0, Ra * Ra - (z - a) ** 2)))
        return y

    def in_arch(z):
        return any(abs(z - a) < Ra - 1e-3 for a in arches)

    def crown(z):
        """How far the middle of the top stands above its edges; it grows from the scuttle up the screen to the roof."""
        if not roof or z > z_cowl or z < z_base:
            return crown_deck
        if z > z_header:
            return crown_deck + (crown_roof - crown_deck) * (z_cowl - z) / max(1e-6, z_cowl - z_header)
        if z < z_rh:
            return crown_deck + (crown_roof - crown_deck) * (z - z_base) / max(1e-6, z_rh - z_base)
        return crown_roof

    def keep(z):
        """Share of the height between waist and roof that is glass; the screen pillars are stouter than the cant rails."""
        g = v.get("glass_top", 0.88)
        if z > z_header:
            return g - 0.14 * (z - z_header) / max(1e-6, z_cowl - z_header)
        if z < z_rh:
            return g - 0.14 * (z_rh - z) / max(1e-6, z_rh - z_base)
        return g

    def ring(z):
        """The key points of a section: sill, crease, the edge of the bonnet or the foot of the glass, the roof corner."""
        w = width(z)
        yb = bottom(z)
        yt = ip(z, belt)
        crease = v.get("crease", sill + (yt - sill) * 0.5)
        ym = min(yt - rv - 0.03, max(crease, yb + 0.03))
        yb = min(yb, ym - 0.01)
        pts = [(w - tuck, yb), (w, ym), (w - shoulder - rnd, yt)]
        if roof and z_base - eps <= z <= z_cowl + eps:
            yr = max(yt, ip(z, roof))
            pts.append((pts[2][0] - tumble * (yr - yt) / max(0.05, roof_top - roof_min), yr))
        return pts

    def profile(z):
        """The flank in full, from the sill round the shoulder to the third key point."""
        (x0, y0), (x1, y1), (x2, y2) = ring(z)[:3]
        xs, ys = x2 + rnd, y2 - rv
        pts = [(x1 - (x1 - x0) * (1 - i / NL) ** 1.8, y0 + (y1 - y0) * i / NL) for i in range(NL + 1)]
        pts += [(x1 - (x1 - xs) * (i / NU) ** 1.6, y1 + (ys - y1) * i / NU) for i in range(1, NU + 1)]
        pts += [tuple(bez(V(xs, ys), V(xs, y2), V(x2, y2), i / NC)) for i in range(1, NC + 1)]
        return pts

    def shades(pr):
        out = []
        for i in range(len(pr)):
            a, b = pr[max(0, i - 1)], pr[min(len(pr) - 1, i + 1)]
            out.append(shade_of(-(b[0] - a[0]) / (math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0), pr[i][1]))
        return out

    def skin(z, y):
        pr, r = profile(z), ring(z)
        xs_, ys_ = [q[0] for q in pr], [q[1] for q in pr]
        if len(r) > 3 and r[3][1] > ys_[-1]:
            xs_.append(r[3][0])
            ys_.append(r[3][1])
        return float(np.interp(y, ys_, xs_))

    def side_part(z):
        return ("door_l", "door_r") if doors and doors[1] < z < doors[0] else ("body", "body")

    rings = [ring(z) for z in zs]
    profs = [profile(z) for z in zs]
    shade = [shades(pr) for pr in profs]
    edge = lambda f: 1.0 - 0.06 * f * f
    arc_b = [0.86, 0.93, 0.98, edge(0.9)]
    for i in range(len(zs) - 1):
        za, zb = zs[i], zs[i + 1]
        zm = (za + zb) / 2
        ra, rb = rings[i], rings[i + 1]
        pa, pb = profs[i], profs[i + 1]
        has_roof = roof is not None and z_base < zm < z_cowl and len(ra) > 3 and len(rb) > 3
        ramp = has_roof and (zm > z_header or zm < z_rh)
        in_bed = bed is not None and bed[1] < zm < bed[0]
        in_door = doors is not None and doors[1] < zm < doors[0]
        in_hatch = hatch_z is not None and zm < hatch_z
        pillar = any(z1 < zm < z0 for z0, z1 in pillars)
        top_part = "bonnet" if (roof is None or zm > z_cowl) and v.get("bonnet", True) and zm > v.get("bonnet_z", -99) else "hatch" if in_hatch else "body"
        for sx, door in ((1, "door_l"), (-1, "door_r")):
            part = door if in_door else "body"
            out = (sx, 0, 0)
            for k in range(len(pa) - 1):
                paint(part, [V(sx * pa[k][0], pa[k][1], za), V(sx * pb[k][0], pb[k][1], zb), V(sx * pb[k + 1][0], pb[k + 1][1], zb), V(sx * pa[k + 1][0], pa[k + 1][1], za)],
                      out, bright=[shade[i][k], shade[i + 1][k], shade[i + 1][k + 1], shade[i][k + 1]])
            if in_arch(zm):
                inner = lambda r, z: V(sx * (r[0][0] - WELL), r[0][1], z)
                Q("body", [V(sx * ra[0][0], ra[0][1], za), V(sx * rb[0][0], rb[0][1], zb), inner(rb, zb), inner(ra, za)], MAT["well"], (0, -1, 0))
                Q("body", [inner(ra, za), inner(rb, zb), V(sx * (rb[0][0] - WELL), sill, zb), V(sx * (ra[0][0] - WELL), sill, za)], MAT["well"], out)
            if has_roof:
                upper = "hatch" if in_hatch and v.get("hatch_sides") else part
                a2, b2, a3, b3 = V(sx * ra[2][0], ra[2][1], za), V(sx * rb[2][0], rb[2][1], zb), V(sx * ra[3][0], ra[3][1], za), V(sx * rb[3][0], rb[3][1], zb)
                ga, gb = a2 + (a3 - a2) * keep(za), b2 + (b3 - b2) * keep(zb)
                if pillar and v.get("pillar_mat"):
                    Q(upper, [a2, b2, gb, ga], MAT[v["pillar_mat"]], out)
                    Q(upper, [q - V(sx * 0.03, 0, 0) for q in (a2, b2, gb, ga)], MAT["lining"], (-sx, 0, 0))
                elif pillar or (ramp and zm < z_rh and not v.get("quarter_glass")):
                    paint(upper, [a2, b2, gb, ga], out, bright=[0.78, 0.78, 0.84, 0.84])
                else:
                    Q(("glass" if upper == "body" else upper + "_glass"), [a2, b2, gb, ga], MAT["glass"], out)
                    if trim and min(ga[1] - a2[1], gb[1] - b2[1]) > 0.1:
                        # Rubber round the glass: a seal along the waist, a drip rail under the roof
                        o = V(sx * 0.004, 0, 0)
                        for t0, t1 in ((0.0, 0.07), (0.94, 1.0)):
                            Q(upper, [a2 + (ga - a2) * t0 + o, b2 + (gb - b2) * t0 + o, b2 + (gb - b2) * t1 + o, a2 + (ga - a2) * t1 + o], MAT[trim], out)
                # Round the cant rail onto the roof
                ta, tb = V(sx * ra[3][0] * 0.9, ra[3][1] + crown(za) * 0.19, za), V(sx * rb[3][0] * 0.9, rb[3][1] + crown(zb) * 0.19, zb)
                for k in range(NC):
                    quad = [bez(ga, a3, ta, k / NC), bez(gb, b3, tb, k / NC), bez(gb, b3, tb, (k + 1) / NC), bez(ga, a3, ta, (k + 1) / NC)]
                    if v.get("roof_mat") and not ramp:
                        Q("body", quad, MAT[v["roof_mat"]], lambda c, s_=sx: (s_, 1, 0))
                        Q("body", [q - V(sx * 0.01, 0.01, 0) for q in quad], MAT["lining"], lambda c, s_=sx: (-s_, -1, 0))
                    else:
                        paint(upper, quad, lambda c, s_=sx: (s_, 1, 0), bright=[arc_b[k], arc_b[k], arc_b[k + 1], arc_b[k + 1]])
        # Floor, narrowed between the wheel wells
        fa = ra[0][0] - (WELL if in_arch(zm) else 0)
        fb = rb[0][0] - (WELL if in_arch(zm) else 0)
        Q("body", [V(-fa, sill, za), V(fa, sill, za), V(fb, sill, zb), V(-fb, sill, zb)], MAT["under"], (0, -1, 0))
        if in_bed:
            continue
        k, fr = (3, FRR) if has_roof else (2, FRT)
        ta = [V(ra[k][0] * f, ra[k][1] + crown(za) * (1 - f * f), za) for f in fr]
        tb = [V(rb[k][0] * f, rb[k][1] + crown(zb) * (1 - f * f), zb) for f in fr]
        for j in range(len(fr) - 1):
            pts = [ta[j], tb[j], tb[j + 1], ta[j + 1]]
            if ramp:
                Q("glass" if top_part == "body" else top_part + "_glass", pts, MAT["glass"], (0, 1, 0.01))
            elif has_roof and v.get("roof_mat"):
                Q("body", pts, MAT[v["roof_mat"]], (0, 1, 0.01))
                Q("body", [q - V(0, 0.014, 0) for q in pts], MAT["lining"], (0, -1, 0))
            else:
                paint(top_part, pts, (0, 1, 0.01), bright=[edge(fr[j]), edge(fr[j]), edge(fr[j + 1]), edge(fr[j + 1])])
                if top_part != "body" and not has_roof and j in (0, len(fr) - 2):
                    # The shut line where the lid meets the wing
                    e0, e1, i0, i1 = (ta[j], tb[j], ta[j + 1], tb[j + 1]) if j == 0 else (ta[j + 1], tb[j + 1], ta[j], tb[j])
                    up = V(0, 0.003, 0)
                    Q("body", [e0 + (i0 - e0) * 0.10 + up, e1 + (i1 - e1) * 0.10 + up, e1 + (i1 - e1) * 0.16 + up, e0 + (i0 - e0) * 0.16 + up], MAT["seam"], (0, 1, 0))

    # Nose and tail, filled in strips so that they can be bowed
    for z, pr, sh, sgn, part in ((z_nose, profs[0], shade[0], 1, "body"), (z_tail, profs[-1], shade[-1], -1, "hatch" if v.get("hatch_cap") else "body")):
        if (sgn > 0 and v.get("no_front_cap")) or (sgn < 0 and v.get("no_rear_cap")):
            continue
        rows = [[V(x * f, y, z) for f in FRC] for x, y in pr] + [[V(pr[-1][0] * f, pr[-1][1] + crown(z) * (1 - f * f), z) for f in FRC]]
        light = [min(1.0, b + 0.04) for b in sh] + [min(1.0, sh[-1] + 0.04)]
        for k in range(len(rows) - 1):
            for j in range(len(FRC) - 1):
                paint(part, [rows[k][j], rows[k][j + 1], rows[k + 1][j + 1], rows[k + 1][j]], (0, 0, sgn), lining="lining" if sgn < 0 else None,
                      bright=[light[k], light[k], light[k + 1], light[k + 1]])

    def cross_strip(z0, z1, mat, k=2, proud=0.004, part="body"):
        """A strip across the top of the body: a scuttle panel, a shut line, the rubber round a screen."""
        rows = []
        for z in (z0, z1):
            r = ring(z)
            kk = min(k, len(r) - 1)
            rows.append([V(r[kk][0] * f, r[kk][1] + crown(z) * (1 - f * f) + proud, z) for f in (FRR if kk == 3 else FRT)])
        for j in range(len(rows[0]) - 1):
            Q(part, [rows[0][j], rows[1][j], rows[1][j + 1], rows[0][j + 1]], MAT[mat], (0, 1, 0))

    if roof:
        # Scuttle under the screen, rubbers round the screen and the rear window
        if v.get("scuttle", True) and z_nose - z_cowl > 0.3:
            cross_strip(z_cowl + 0.085, z_cowl + 0.004, "plastic")
        if trim:
            rubber = "black"
            for za_, zb_ in ((z_cowl, z_header), (z_base, z_rh)):
                slope = abs(zb_ - za_) / max(1e-6, math.hypot(zb_ - za_, ip(zb_, roof) - ip(za_, roof)))
                d = 0.035 * slope * (1 if zb_ < za_ else -1)
                if abs(zb_ - za_) > 4 * abs(d):
                    cross_strip(zb_ + d, zb_ + d * 0.05, rubber, k=3)
                    cross_strip(za_ - d * 0.05, za_ - d, rubber, k=3)
    if hatch_z is not None and not (roof and z_base + eps < hatch_z < z_cowl):
        cross_strip(hatch_z - 0.010, hatch_z - 0.024, "seam", proud=0.003)
    if v.get("bonnet", True) and "bonnet_z" not in v and (not roof or z_nose - z_cowl > 0.3):
        cross_strip(z_nose - 0.03, z_nose - 0.044, "seam", proud=0.003)

    B = SimpleNamespace(ring=ring, width=width, zs=zs, bottom=bottom, in_arch=in_arch, skin=skin, side_part=side_part, crown=crown,
                        z_nose=z_nose, z_tail=z_tail, arches=arches, Ra=Ra, v=v, cross_strip=cross_strip)
    v["_ends"] = (z_nose, z_tail)

    def seam(z, top=None):
        """A shut line down the flank, and on up the glass where there is some."""
        pr, r = profile(z), ring(z)
        line = list(pr) + ([r[3]] if len(r) > 3 and top is None else [])
        for sx in (1, -1):
            for (xa, ya), (xb, yb) in zip(line, line[1:]):
                a, b = V(sx * (xa + 0.004), ya, z), V(sx * (xb + 0.004), yb, z)
                Q("body", [a - V(0, 0, 0.008), a + V(0, 0, 0.008), b + V(0, 0, 0.008), b - V(0, 0, 0.008)], MAT["seam"], (sx, 0.3, 0))

    B.seam = seam
    if doors:
        seam(doors[0])
        seam(doors[1])
        handle(B, doors[1] + 0.16)
    for z in v.get("seams", ()):
        seam(z)
    for z in v.get("handles", ()):
        handle(B, z)
    return B


def warp(v):
    """
    Bends the finished body: the nose and tail are bowed in plan and raked in side view, which the straight
    sections of the loft cannot do. Everything fixed to the shell bends with it; what moves on an anchor does not.
    """
    bow_f, bow_r, rake_f, rake_r = v.get("bow", 0.0), v.get("bow_rear", 0.0), v.get("rake", 0.0), v.get("rake_rear", 0.0)
    if "_ends" not in v or not (bow_f or bow_r or rake_f or rake_r):
        return
    zn, zt = v["_ends"]
    reach, W, y0 = v.get("bow_len", 0.7), v["W"], v["sill"] + 0.25
    fixed = ("wheel", "tyre", "brake", "steering", "needle_", "pedal_", "gear_lever", "handbrake", "wiper", "track_pad", "beam_", "tool", "belt_worn")

    def bend(q):
        k = min(1.0, abs(q[0]) / W) ** 2.2
        h = max(0.0, q[1] - y0)
        front = 1 - smooth(max(0.0, zn - q[2]) / reach)
        rear = 1 - smooth(max(0.0, q[2] - zt) / reach)
        return V(q[0], q[1], q[2] - (bow_f * k + rake_f * h) * front + (bow_r * k + rake_r * h) * rear)

    for name in list(parts):
        if name.startswith(fixed):
            continue
        bent = []
        for p, uvs, n in parts[name]:
            p2 = [bend(q) for q in p]
            n2 = _unit(p2)
            if n2 is not None:
                bent.append((p2, uvs, n2 if np.dot(n2, n) >= 0 else -n2))
        parts[name] = bent


def handle(B, z, mat=None):
    """A door handle just under the waist line."""
    mat = mat or B.v.get("handle_mat", "chrome")
    y = B.ring(z)[2][1] - 0.15
    for i, sx in enumerate((1, -1)):
        x = B.skin(z, y) - 0.006
        xa, xb = sorted((sx * x, sx * (x + 0.024)))
        box(B.side_part(z)[i], (xa, y - 0.02, z - 0.07), (xb, y + 0.02, z + 0.07), mat)


def side_strip(B, y0, y1, z0, z1, mat, proud=0.012, part=None):
    """A strip laid along the flank between two heights: a rubbing strip, cladding, a stripe, bright trim."""
    zf, zr = max(z0, z1), min(z0, z1)
    cuts = sorted({zf, zr} | {z for z in B.zs if zr < z < zf}, reverse=True)
    for za, zb in zip(cuts, cuts[1:]):
        zm = (za + zb) / 2
        if B.bottom(zm) > y0 + 0.004:
            continue
        for i, sx in enumerate((1, -1)):
            p = part or B.side_part(zm)[i]
            X = lambda z, y: sx * (B.skin(z, y) + proud)
            face(p, [V(X(za, y0), y0, za), V(X(zb, y0), y0, zb), V(X(zb, y1), y1, zb), V(X(za, y1), y1, za)], mat, (sx, 0, 0))
            if proud > 0.008:
                face(p, [V(X(za, y1), y1, za), V(X(zb, y1), y1, zb), V(X(zb, y1) - sx * proud, y1, zb), V(X(za, y1) - sx * proud, y1, za)], mat, (0, 1, 0))
                face(p, [V(X(za, y0), y0, za), V(X(zb, y0), y0, zb), V(X(zb, y0) - sx * proud, y0, zb), V(X(za, y0) - sx * proud, y0, za)], mat, (0, -1, 0))


def side_decal(B, part, z0, z1, y0, y1, texture, sx, proud=0.006):
    """Lettering or a badge on the flank, reading the right way round on either side."""
    zf, zr = max(z0, z1), min(z0, z1)
    X = lambda z, y: sx * (B.skin(z, y) + proud)
    pts = [V(X(zf, y0), y0, zf), V(X(zr, y0), y0, zr), V(X(zr, y1), y1, zr), V(X(zf, y1), y1, zf)]
    c = texture.corners()
    Q(part, pts, c if sx > 0 else [c[1], c[0], c[3], c[2]], (sx, 0, 0))


def arch_lip(B, axle, mat, width=0.035, proud=0.014, n=12):
    """The lip, flare or eyebrow round a wheel arch."""
    v = B.v
    a_min = math.asin(max(0.0, min(1.0, (v["sill"] - v["R"]) / B.Ra)))
    for i in range(n):
        a0 = a_min + (math.pi - 2 * a_min) * i / n
        a1 = a_min + (math.pi - 2 * a_min) * (i + 1) / n
        for sx in (1, -1):
            pts = []
            for a, r in ((a0, B.Ra), (a1, B.Ra), (a1, B.Ra + width), (a0, B.Ra + width)):
                y, z = v["R"] + r * math.sin(a), axle + r * math.cos(a)
                pts.append(V(sx * (B.skin(z, y) + proud), y, z))
            face("body", pts, mat, (sx, 0, 0))
            # The inner edge, turned in under the wing
            e0, e1 = pts[0], pts[1]
            face("body", [e0, e1, e1 - V(sx * (proud + 0.02), 0, 0), e0 - V(sx * (proud + 0.02), 0, 0)], mat,
                 (0, -math.sin((a0 + a1) / 2), -math.cos((a0 + a1) / 2)))


def mud_flap(B, axle, w=0.24, drop=None):
    v = B.v
    z = axle - B.Ra - 0.02
    for sx in (1, -1):
        x1 = sx * (B.width(z) - 0.03)
        xa, xb = sorted((x1, x1 - sx * w))
        box("body", (xa, drop if drop is not None else v["R"] * 0.45, z - 0.012), (xb, v["sill"] + 0.06, z + 0.012), "rubber")


def bumper(part, z, w, y0, y1, sgn, mat="plastic", depth=0.09, wrap=0.25, plate_tex=None, strip=None):
    """A bumper bar with its ends wrapped round the corners; returns the plane of its face."""
    za, zb = (z - 0.10, z + depth) if sgn > 0 else (z - depth, z + 0.10)
    xbox(part, (-w, y0, za), (w, y1, zb), mat)
    if wrap:
        for sx in (1, -1):
            xa, xb = sorted((sx * (w - 0.055), sx * (w + 0.004)))
            zc, zd = sorted((z - sgn * 0.10, z - sgn * (0.10 + wrap)))
            box(part, (xa, y0, zc), (xb, y1, zd), mat)
    f = zb + 0.004 if sgn > 0 else za - 0.004
    if strip:
        zquad(part, -w + 0.02, w - 0.02, y1 - 0.045, y1 - 0.015, f, strip, sgn)
    if plate_tex:
        ym = (y0 + y1) / 2
        zquad(part, -0.26, 0.26, ym - 0.06, ym + 0.06, f + sgn * 0.004, plate_tex, sgn)
    return f


def steering_wheel(rim=0.185, spokes=4, pad=0.05, n=14):
    """In its own plane, turned and tilted by the renderer."""
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        for r0, r1, z0, z1 in ((rim - 0.016, rim + 0.016, -0.014, -0.014), (rim - 0.016, rim + 0.016, 0.014, 0.014), (rim + 0.016, rim + 0.016, -0.014, 0.014), (rim - 0.016, rim - 0.016, -0.014, 0.014)):
            Q("steering", [V(r0 * math.cos(a0), r0 * math.sin(a0), z0), V(r0 * math.cos(a1), r0 * math.sin(a1), z0),
                           V(r1 * math.cos(a1), r1 * math.sin(a1), z1), V(r1 * math.cos(a0), r1 * math.sin(a0), z1)], MAT["black"])
    if spokes == 2:
        box("steering", (-rim, -0.03, -0.008), (rim, 0.012, 0.008), "plastic")
    elif spokes == 3:
        box("steering", (-rim, -0.016, -0.008), (rim, 0.016, 0.008), "plastic")
        box("steering", (-0.016, -rim, -0.008), (0.016, 0, 0.008), "plastic")
    else:
        box("steering", (-rim, -0.022, -0.008), (rim, 0.022, 0.008), "plastic")
        box("steering", (-0.07, -rim, -0.008), (-0.03, 0, 0.008), "plastic")
        box("steering", (0.03, -rim, -0.008), (0.07, 0, 0.008), "plastic")
    box("steering", (-pad * 1.4, -pad, -0.022), (pad * 1.4, pad, 0.02), "black")


def cluster(c, tilt_deg=15.0):
    """The instrument panel face about point c, its lit overlay, and the four needles."""
    tilt = math.radians(tilt_deg)
    up = V(0, math.cos(tilt), math.sin(tilt))
    facing = V(0, math.sin(tilt), -math.cos(tilt))
    hw, hh = 0.18, 0.075
    quad = [c + V(hw, 0, 0) - up * hh, c - V(hw, 0, 0) - up * hh, c - V(hw, 0, 0) + up * hh, c + V(hw, 0, 0) + up * hh]
    Q("body", quad, [P_CLUSTER.uv(0, 0), P_CLUSTER.uv(1, 0), P_CLUSTER.uv(1, 1), P_CLUSTER.uv(0, 1)], facing)
    Q("lt_dash", [p + facing * 0.002 for p in quad], [P_CLUSTER_LIT.uv(0, 0), P_CLUSTER_LIT.uv(1, 0), P_CLUSTER_LIT.uv(1, 1), P_CLUSTER_LIT.uv(0, 1)], facing)
    for key, (a, b) in CLUSTER.items():
        ANCH["dial_" + key] = tuple(c + V(hw - 2 * hw * a, 0, 0) + up * (2 * hh * b - hh) + facing * 0.005)
        length = 0.055 if key in ("speed", "rpm") else 0.024
        Q("needle_" + key, [V(-0.004, -0.008, 0), V(0.004, -0.008, 0), V(0.0015, length, 0), V(-0.0015, length, 0)], MAT["needle"], (0, 0, -1))
    ANCH["dial_tilt"] = tilt_deg


def seat(i, x, cushion, z, hw, floor, fabric, headrest=True):
    box("body", (x - hw, max(floor, cushion - 0.14), z - 0.24), (x + hw, cushion, z + 0.26), fabric, skip=("y-",))
    sbox("body", (x, cushion - 0.02, z - 0.22), (x, cushion + 0.56, z - 0.36), hw, 0.10, fabric)
    if hw < 0.3:
        # Bolsters either side of the cushion and of the back
        for side in (1, -1):
            xa, xb = sorted((x + side * (hw - 0.055), x + side * hw))
            box("body", (xa, cushion, z - 0.20), (xb, cushion + 0.035, z + 0.24), fabric, skip=("y-",))
            sbox("body", (x + side * (hw - 0.028), cushion + 0.04, z - 0.20), (x + side * (hw - 0.028), cushion + 0.50, z - 0.315), 0.028, 0.15, fabric)
    if headrest:
        sbox("body", (x, cushion + 0.60, z - 0.37), (x, cushion + 0.76, z - 0.39), 0.11, 0.08, fabric)
    # Belt as worn: shoulder strap from the pillar across to the buckle, and the lap strap
    outer = 1 if x >= 0 else -1
    a = V(x + outer * (hw + 0.03), cushion + 0.60, z - 0.30)
    b = V(x - outer * (hw - 0.02), cushion + 0.06, z - 0.02)
    for p0, p1 in ((a, b), (V(x + outer * (hw - 0.01), cushion + 0.07, z - 0.05), b)):
        Q("belt_worn_%d" % i, [p0 + V(0, 0, 0.09), p0 + V(0, 0, 0.14), p1 + V(0, 0, 0.14 + 0.05), p1 + V(0, 0, 0.09 + 0.05)], MAT["black"])


def interior(v, B):
    """Floor, bulkheads, dashboard with its dials, seats, belts, door trims and the hand and foot controls."""
    W, sill = v["W"], v["sill"]
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    belt_y = ip(z_cowl, v["belt"])
    floor = v.get("floor", sill + 0.05)
    seats = v["seats"]
    fabric = v.get("fabric") or cloth((52, 56, 66), (40, 43, 52, 255))
    back = min(s[2] for s in seats) - 0.42
    back = max(back, z_base + 0.02) if v.get("cab_wall", True) else back
    iw = B.width(z_cowl - 0.2) - 0.07
    Q("body", [V(-iw, floor, z_cowl), V(iw, floor, z_cowl), V(iw, floor, back), V(-iw, floor, back)], MAT[v.get("floor_mat", "carpet")], (0, 1, 0))
    Q("body", [V(-iw, floor, z_cowl - 0.03), V(iw, floor, z_cowl - 0.03), V(iw, belt_y, z_cowl - 0.03), V(-iw, belt_y, z_cowl - 0.03)], MAT["black"], (0, 0, -1))
    Q("body", [V(-iw, floor, back), V(iw, floor, back), V(iw, ip(back, v["belt"]), back), V(-iw, ip(back, v["belt"]), back)], MAT["trim"], (0, 0, 1))
    if v.get("shelf"):
        # Parcel shelf from the rear seat back to the foot of the rear window
        Q("body", [V(-iw, ip(back, v["belt"]) - 0.02, back), V(iw, ip(back, v["belt"]) - 0.02, back), V(iw, ip(z_base, v["belt"]) - 0.02, z_base), V(-iw, ip(z_base, v["belt"]) - 0.02, z_base)], MAT["trim"], (0, 1, 0))
    if v.get("load_floor"):
        # Estate: a flat load floor behind the seats, up to the tailgate
        y = floor + 0.22
        Q("body", [V(-iw, y, back), V(iw, y, back), V(iw, y, z_base + 0.05), V(-iw, y, z_base + 0.05)], MAT["carpet"], (0, 1, 0))
    # Dashboard under the windscreen, a binnacle in front of the driver, the centre stack beside it
    dash = v.get("dash", P_DASH)
    box("body", (-iw, belt_y - 0.26, z_cowl - 0.40), (iw, belt_y - 0.02, z_cowl - 0.03), dash, skip=("z+",))
    sx, scush, sz = seats[0]
    box("body", (sx - 0.20, belt_y - 0.06, z_cowl - 0.40), (sx + 0.20, belt_y + 0.12, z_cowl - 0.2), "plastic", skip=("z-",))
    cluster(V(sx, belt_y + 0.035, z_cowl - 0.41))
    zquad("body", -0.17, 0.17, belt_y - 0.25, belt_y - 0.03, z_cowl - 0.403, P_STACK, -1)
    # Glovebox lid
    zquad("body", -sx - 0.2, -sx + 0.2, belt_y - 0.22, belt_y - 0.08, z_cowl - 0.403, "plastic", -1)

    steering_wheel(v.get("wheel_rim", 0.185), v.get("wheel_spokes", 4))
    steer = V(sx, scush + 0.47, sz + 0.60)
    ANCH["steering"] = tuple(steer)
    ANCH["steering_tilt"] = v.get("steer_tilt", 22.0)
    st = math.radians(ANCH["steering_tilt"])
    sbox("body", steer + V(0, -0.01 * math.sin(st), 0.01), (sx, belt_y - 0.14, z_cowl - 0.2), 0.03, 0.06, "plastic")

    # Pedals, gear lever and handbrake
    py = floor + 0.42
    for name, dx in (("clutch", 0.14), ("brake", 0.02)):
        ANCH["pedal_%s_pivot" % name] = (sx + dx, py, z_cowl - 0.12)
        box("pedal_" + name, (-0.008, -0.30, -0.008), (0.008, 0, 0.008), "dark_steel")
        box("pedal_" + name, (-0.04, -0.34, -0.02), (0.04, -0.27, -0.005), "rubber")
    ANCH["pedal_throttle_pivot"] = (sx - 0.12, floor + 0.02, z_cowl - 0.10)
    box("pedal_throttle", (-0.03, 0, -0.012), (0.03, 0.2, 0.0), "rubber")
    tunnel_x = v.get("lever_x", 0.0)
    tunnel = v.get("tunnel", 0.12)
    box("body", (tunnel_x - 0.09, floor, sz - 0.35), (tunnel_x + 0.09, floor + tunnel, z_cowl - 0.4), "plastic", skip=("y-",))
    ANCH["gear_pivot"] = (tunnel_x, floor + tunnel, sz + 0.34)
    ANCH["gear_len"] = v.get("lever_len", 0.24)
    ANCH["gear_pattern"] = (0.045, 0.05, 0.0)
    box("gear_lever", (-0.008, 0, -0.008), (0.008, ANCH["gear_len"] - 0.03, 0.008), "chrome")
    box("gear_lever", (-0.024, ANCH["gear_len"] - 0.035, -0.024), (0.024, ANCH["gear_len"] + 0.012, 0.024), "black")
    ANCH["handbrake_pivot"] = (tunnel_x + 0.05, floor + tunnel + 0.01, sz - 0.25)
    box("handbrake", (-0.016, -0.012, 0), (0.016, 0.02, 0.26), "black")

    hw = v.get("seat_w", 0.23)
    for i, (x, cushion, z) in enumerate(seats):
        seat(i, x, cushion, z, hw, floor, fabric, headrest=v.get("headrests", True))
    if v.get("bench") and len(seats) > 2:
        # The rear seat is one bench
        x, cushion, z = seats[2]
        box("body", (-abs(x) + hw, max(floor, cushion - 0.14), z - 0.24), (abs(x) - hw, cushion, z + 0.26), fabric, skip=("y-",))
        sbox("body", (0, cushion - 0.02, z - 0.22), (0, cushion + 0.56, z - 0.36), abs(x) - hw, 0.10, fabric)
    # Door trims with an armrest
    if v.get("doors"):
        d0, d1 = v["doors"]
        for i, side in enumerate((1, -1)):
            zm = (d0 + d1) / 2
            x = B.skin(zm, belt_y - 0.2) - 0.03
            xa, xb = sorted((side * x, side * (x - 0.07)))
            box(("door_l", "door_r")[i], (xa, belt_y - 0.27, d1 + 0.15), (xb, belt_y - 0.21, d0 - 0.2), "plastic")
    # Interior mirror at the top of the screen
    if v.get("mirrors", True):
        my = ip(z_header, v["roof"]) - 0.10
        mz = z_header + 0.10
        Q("mirror_in_glass", [V(0.10, my - 0.03, mz + 0.01), V(-0.10, my - 0.03, mz - 0.02), V(-0.10, my + 0.03, mz - 0.025), V(0.10, my + 0.03, mz + 0.005)],
          [P_MIRROR.uv(0, 0), P_MIRROR.uv(1, 0), P_MIRROR.uv(1, 1), P_MIRROR.uv(0, 1)], (0.2, -0.1, -1))
        box("body", (-0.11, my - 0.04, mz + 0.012), (0.11, my + 0.04, mz + 0.03), "black")
    ANCH["kmh_max"] = v.get("kmh_max", 220.0)
    ANCH["rpm_max"] = v.get("rpm_max", 7000.0)


def screen_and_wipers(v, B):
    """Anchors for the rain on the windscreen and the wipers that clear it."""
    z_cowl, z_header = v["roof"][0][0], v["roof"][1][0]
    ra, rb = B.ring(z_cowl - 1e-4), B.ring(z_header + 1e-4)
    grid = []
    for row in range(5):
        t = row / 4.0
        half = (ra[3][0] + (rb[3][0] - ra[3][0]) * t) * 0.9
        y = ra[3][1] + (rb[3][1] - ra[3][1]) * t
        z = z_cowl + (z_header - z_cowl) * t
        for col in range(9):
            f = -1 + col / 4.0
            grid.append((half * f, y + B.crown(z) * (1 - 0.81 * f * f) + 0.004, z))
    ANCH["screen"] = grid
    slope = math.degrees(math.atan2(z_cowl - z_header, rb[3][1] - ra[3][1]))
    ANCH["wiper_tilt"] = round(-slope, 3)
    length = min(0.52, math.hypot(z_cowl - z_header, rb[3][1] - ra[3][1]) * 0.86)
    half = ra[3][0] * 0.9
    ANCH["wipers"] = [(half * 0.72, ra[3][1] + 0.03, z_cowl + 0.01), (-half * 0.06, ra[3][1] + 0.03, z_cowl + 0.01)]
    ANCH["wiper_blade"] = (length * 0.22, length, 0.0)
    box("wiper", (-0.008, 0, 0.004), (0.008, length * 0.6, 0.014), "black")
    box("wiper", (-0.012, length * 0.22, 0.0), (0.012, length, 0.012), "black")


def mirrors(v, B):
    """Door mirrors; a lorry's stand out on arms."""
    z = v["roof"][0][0] - v.get("mirror_back", 0.10)
    r = B.ring(z)
    arm = v.get("mirror_arm", 0.0)
    mat = v.get("mirror_mat", "black")
    for sx, name in ((1, "mirror_l"), (-1, "mirror_r")):
        base, y0 = r[2][0] + 0.02 + arm, r[2][1] + 0.02 + v.get("mirror_up", 0.0)
        x0, x1 = sx * base, sx * (base + v.get("mirror_w", 0.16))
        h = v.get("mirror_h", 0.10)
        box(name, (min(x0, x1), y0, z - 0.02), (max(x0, x1), y0 + h, z + 0.05), mat, skip=("z-",))
        if arm:
            for y in (y0 + 0.03, y0 + h - 0.03):
                rod(name, (sx * (r[2][0] - 0.01), y - 0.12, z + 0.03), (sx * (base + 0.02), y, z + 0.03), 0.012, "black", 5)
        else:
            box(name, (min(x0, sx * r[2][0] - 0.02), y0 + 0.02, z), (max(x0, sx * r[2][0] - 0.02), y0 + 0.06, z + 0.04), mat)
        xa, xb = (max(x0, x1) - 0.012, min(x0, x1) + 0.012)
        # Turned a little towards the driver
        za, zb = (z - 0.012 + (0.02 if sx < 0 else 0.0), z - 0.012 + (0.0 if sx < 0 else 0.02))
        Q(name + "_glass", [V(xa, y0 + 0.012, za), V(xb, y0 + 0.012, zb), V(xb, y0 + h - 0.012, zb), V(xa, y0 + h - 0.012, za)],
          [P_MIRROR.uv(0, 0), P_MIRROR.uv(1, 0), P_MIRROR.uv(1, 1), P_MIRROR.uv(0, 1)], (0, 0, -1))


def build_wheel(part, R, w, wheel_tex, offset=0.0, tyre=True, rim=True, n=24, tread=None, dish=0.22, rr=None, polar_wall=False, brake_tex=None):
    """
    Wheel about the x axis with its outer face on +x: a tyre with rounded shoulders and bulging walls round a rim
    that has depth. The face is set back inside the rim, and through its openings the brake is seen.
    """
    rr = R * 0.66 if rr is None else rr
    tread = tread or P_TREAD
    x0, x1 = offset - w / 2, offset + w / 2
    lip = rr - 0.05 * R
    xf = x1 - w * max(0.04, dish)
    xb = min(xf - 0.02, x0 + w * 0.3)
    wall = [(x0, rr), (x0 - 0.012, (rr + R) / 2), (x0 + 0.02, R * 0.955), (x0 + w * 0.14, R), (x1 - w * 0.14, R), (x1 - 0.02, R * 0.955), (x1 + 0.012, (rr + R) / 2), (x1, rr)]
    xc, rc = (x0 + x1) / 2, (rr + R) / 2

    def pt(x, r, a):
        return V(x, r * math.cos(a), r * math.sin(a))

    def uvf(r, a):
        return wheel_tex.uv(0.5 + 0.5 * r / R * math.sin(a), 0.5 + 0.5 * r / R * math.cos(a))

    def uvb(r, a):
        return (brake_tex or P_BRAKE).uv(0.5 + 0.5 * r / lip * math.sin(a), 0.5 + 0.5 * r / lip * math.cos(a))

    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        mid = pt(0, 1, (a0 + a1) / 2)
        if tyre:
            for k, ((xa, ra), (xe, re)) in enumerate(zip(wall, wall[1:])):
                uv = [tread.uv(0, 0), tread.uv(1, 0), tread.uv(1, 1), tread.uv(0, 1)] if k == 3 else MAT["rubber"]
                if polar_wall and k >= 4:
                    # The outer sidewall takes its lettering from the wheel's own art, which reaches out to the tyre's edge
                    uv = [uvf(ra, a0), uvf(re, a0), uvf(re, a1), uvf(ra, a1)]
                Q(part, [pt(xa, ra, a0), pt(xe, re, a0), pt(xe, re, a1), pt(xa, ra, a1)], uv, V((xa + xe) / 2 - xc, 0, 0) + mid * ((ra + re) / 2 - rc))
        if rim:
            Q(part, [pt(x1, lip, a0), pt(x1, rr, a0), pt(x1, rr, a1), pt(x1, lip, a1)], [uvf(lip, a0), uvf(rr, a0), uvf(rr, a1), uvf(lip, a1)], (1, 0, 0))
            Q(part, [pt(xf, lip, a0), pt(x1, lip, a0), pt(x1, lip, a1), pt(xf, lip, a1)], MAT["steel"], -mid)
            Q(part, [pt(xf, 0, 0), pt(xf, lip, a0), pt(xf, lip, a1), pt(xf, 0, 0)], [uvf(0, 0), uvf(lip, a0), uvf(lip, a1), uvf(0, 0)], (1, 0, 0))
            Q(part, [pt(xb, lip, a0), pt(xf, lip, a0), pt(xf, lip, a1), pt(xb, lip, a1)], MAT["well"], -mid)
            Q(part, [pt(xb, 0, 0), pt(xb, lip, a0), pt(xb, lip, a1), pt(xb, 0, 0)], [uvb(0, 0), uvb(lip, a0), uvb(lip, a1), uvb(0, 0)], (1, 0, 0))
            Q(part, [pt(x0, rr, a0), pt(x1, rr, a0), pt(x1, rr, a1), pt(x0, rr, a1)], MAT["dark_steel"], -mid)
            Q(part, [pt(x0 + 0.02, 0, 0), pt(x0 + 0.02, rr, a0), pt(x0 + 0.02, rr, a1), pt(x0 + 0.02, 0, 0)], MAT["dark_steel"], (-1, 0, 0))


def wheels(v):
    R, w = v["R"], v["tw"]
    wheel_tex = v["wheel"]
    kw = dict(tread=v.get("tread"), dish=v.get("dish", 0.22), rr=v.get("rim_r"), polar_wall=v.get("polar_wall", False), brake_tex=v.get("brake_tex"))
    build_wheel("wheel", R, w, wheel_tex, **kw)
    build_wheel("wheel_bare", R, w, wheel_tex, tyre=False, **kw)
    build_wheel("tyre", R, w, wheel_tex, rim=False, **kw)
    if v.get("twin"):
        # Twin rear wheels: the outer one dished deep, the inner one beside it
        kw2 = dict(kw, dish=0.6)
        build_wheel("wheel_rear", R, w, v.get("wheel_rear", wheel_tex), **kw2)
        build_wheel("wheel_rear", R, w, wheel_tex, offset=-(w + 0.04), **kw2)
    if v.get("brake_fn"):
        v["brake_fn"]()
    else:
        cyl("brake", (-0.02, 0, 0), 0, R * 0.52, 0.03, 14, "steel")
        cyl("brake", (0.02, 0, 0), 0, R * 0.2, 0.08, 10, "dark_steel")
    x = v["track"]
    xr = v.get("track_rear", x)
    zf, zr = v["axles"][0], v["axles"][1]
    ANCH["wheels"] = [(x, R, zf), (-x, R, zf), (xr, R, zr), (-xr, R, zr)]
    for extra in v["axles"][2:]:
        ANCH["wheels"] += [(xr, R, extra), (-xr, R, extra)]
    ANCH["wheel_radius"] = R
    for k, z in enumerate(v["axles"]):
        cyl("body", (0, R, z), 0, 0.045 if R < 0.45 else 0.08, 2 * (x if k == 0 else xr) - 0.1, 8, "dark_steel", caps=False)
        if R >= 0.38 and (k > 0 or v.get("front_diff")):
            cyl("body", (0.0, R, z), 2, 0.15 if R < 0.45 else 0.24, 0.3, 10, "dark_steel")


def exhaust_pipe(v, z_end, x=-0.42, y=None, r=0.035):
    y = v["sill"] - 0.03 if y is None else y
    cyl("exhaust", (x, y, z_end + 0.55), 2, r, 1.1, 8, "dark_steel")
    cyl("exhaust", (x, y, z_end + 0.75), 2, r * 2, 0.5, 8, "steel")
    ANCH["exhaust"] = (x, y, z_end - 0.02)
    ANCH["exhaust_mount"] = (x, y + 0.05, z_end + 1.05)


def engine_bay(z0, z1, y0, y1, half=0.30):
    box("body", (-half, y0, z0), (half, y1, z1), "dark_steel")
    box("body", (-half - 0.06, y1 - 0.02, z0 + 0.05), (half + 0.06, y1 + 0.03, z1 - 0.05), "black")


def bed(v, B, z0, z1, floor_y, liner="dark_steel", boards=P_PLANK):
    """Open load bed of a pickup: inner sides, front wall, floor and the capping of the sides."""
    r = B.ring((z0 + z1) / 2)
    wo, rail = r[2][0], r[2][1]
    wi = wo - 0.07
    for sx in (1, -1):
        Q("body", [V(sx * wi, floor_y, z0), V(sx * wi, floor_y, z1), V(sx * wi, rail, z1), V(sx * wi, rail, z0)], MAT[liner], (-sx, 0, 0))
        paint("body", [V(sx * wo, rail, z0), V(sx * wo, rail, z1), V(sx * wi, rail, z1), V(sx * wi, rail, z0)], (0, 1, 0), lining=None)
        # Wheel boxes in the bed
        for a in v["axles"][1:]:
            xa, xb = sorted((sx * wi, sx * (wi - 0.2)))
            box("body", (xa, floor_y, a - v["R"] - 0.06), (xb, min(rail - 0.05, v["R"] * 2 + 0.1), a + v["R"] + 0.06), liner, skip=("y-",))
    Q("body", [V(-wi, floor_y, z0), V(wi, floor_y, z0), V(wi, floor_y, z1), V(-wi, floor_y, z1)], _mat(boards), (0, 1, 0))
    Q("body", [V(-wi, floor_y, z0), V(wi, floor_y, z0), V(wi, rail, z0), V(-wi, rail, z0)], MAT[liner], (0, 0, -1))
    paint("body", [V(-wo, rail, z0 + 0.05), V(wo, rail, z0 + 0.05), V(wo, rail, z0), V(-wo, rail, z0)], (0, 1, 0), lining=None)
    Q("hatch", [V(-wi, floor_y, z1 + 0.05), V(wi, floor_y, z1 + 0.05), V(wi, rail, z1 + 0.05), V(-wi, rail, z1 + 0.05)], MAT[liner], (0, 0, 1))
    paint("hatch", [V(-wo, rail, z1), V(wo, rail, z1), V(wo, rail, z1 + 0.05), V(-wo, rail, z1 + 0.05)], (0, 1, 0), lining=None)
    return wi, rail


def chassis(v, z0, z1, top, half=0.42, tank=None):
    """Ladder frame, propshaft and fuel tank of a lorry behind its cab."""
    for sx in (1, -1):
        box("body", (sx * half - 0.05, top - 0.24, z1), (sx * half + 0.05, top, z0), "dark_steel")
    for z in np.arange(z1 + 0.3, z0, 0.9):
        box("body", (-half, top - 0.18, z - 0.04), (half, top - 0.04, z + 0.04), "dark_steel")
    rod("body", (0, top - 0.3, z0 - 0.3), (0, v["R"], v["axles"][1]), 0.05, "dark_steel")
    if tank:
        cyl("body", tank[:3], 2, tank[3], tank[4], 12, "steel", cap_mat="dark_steel")
        for dz in (-tank[4] * 0.3, tank[4] * 0.3):
            cyl("body", (tank[0], tank[1], tank[2] + dz), 2, tank[3] + 0.012, 0.05, 12, "dark_steel", caps=False)


def spare_wheel(v, centre, axis_vec, part="body"):
    """A spare, lying or standing where the real vehicle carries it."""
    ax = V(*axis_vec) / np.linalg.norm(axis_vec)
    u = np.cross(ax, V(0, 1, 0) if abs(ax[1]) < 0.9 else V(0, 0, 1))
    u /= np.linalg.norm(u)
    w = np.cross(ax, u)
    c = V(*centre)
    XF[0] = lambda p: c + ax * p[0] + u * p[1] + w * p[2]
    build_wheel(part, v["R"], v["tw"], v["wheel"], tread=v.get("tread"), dish=v.get("dish", 0.22), rr=v.get("rim_r"), n=16)
    XF[0] = None


# ---------------------------------------------------------------- the cars -
def car(v):
    B = loft(v)
    v.get("interior_fn", interior)(v, B)
    screen_and_wipers(v, B)
    v.get("mirrors_fn", mirrors)(v, B)
    wheels(v)
    z_cowl = v["roof"][0][0]
    engine_bay(z_cowl + 0.12, B.z_nose - 0.35, v["sill"] + 0.05, ip(B.z_nose - 0.3, v["belt"]) - 0.12)
    if v.get("bed"):
        v["_bed"] = bed(v, B, v["bed"][0], v["bed"][1], v["bed_floor"], boards=v.get("bed_boards", "dark_steel"))
    v["details"](v, B)
    return B


# ------------------------------------------------------------ Porsche 944 S2 ----
# The 944 is drawn at 4-8 px per centimetre (Panel k) in centimetre units, finer than the K = 2 of the rest of the fleet.
ART = {}
SIL = (204, 207, 212, 255)
HI = (238, 240, 242, 255)
LO = (132, 136, 142, 255)
NEAR_BLACK = (22, 22, 24, 255)
_FT = {}


PACK_Y0 = 790           # the rest of the fleet's shelf ends above this; the 944's and the 190 E's art is packed below it
_FREE = [[2, PACK_Y0, ATLAS - 4, ATLAS_H - 2 - PACK_Y0]]


_PACKED = [0]


def _pack(rw, rh):
    """Max-rects packing: the free rectangle with the least waste on its short side, then every free rectangle the new one cuts is split."""
    rw, rh = rw + 2, rh + 2
    best = None
    for i, (x, y, w, h) in enumerate(_FREE):
        if rw <= w and rh <= h:
            key = (min(w - rw, h - rh), max(w - rw, h - rh), y, x)
            if best is None or key < best[0]:
                best = (key, x, y)
    assert best, "atlas full (944 / 190 E region)"
    _, px, py = best
    out = []
    for x, y, w, h in _FREE:
        if px >= x + w or px + rw <= x or py >= y + h or py + rh <= y:
            out.append([x, y, w, h])
            continue
        if px > x:
            out.append([x, y, px - x, h])
        if px + rw < x + w:
            out.append([px + rw, y, x + w - px - rw, h])
        if py > y:
            out.append([x, y, w, py - y])
        if py + rh < y + h:
            out.append([x, py + rh, w, y + h - py - rh])
    _FREE[:] = [r for i, r in enumerate(out) if not any(k != i and r[0] >= o[0] and r[1] >= o[1] and r[0] + r[2] <= o[0] + o[2] and r[1] + r[3] <= o[1] + o[3] for k, o in enumerate(out))]
    _PACKED[0] += rw * rh
    return px, py


def hp(w, h, fill=(0, 0, 0, 0), k=6):
    return Panel(w, h, fill, k=k, at=_pack(int(math.ceil(w)) * k, int(math.ceil(h)) * k))


def _ft(size, k):
    key = (size, k)
    if key not in _FT:
        try:
            _FT[key] = ImageFont.load_default(size=max(6, int(round(size * k))))
        except TypeError:
            _FT[key] = ImageFont.load_default()
    return _FT[key]


def ptext(p, x, y, txt, size, fill, anchor="mm"):
    """Lettering of size units centred on (x, y) of a panel."""
    p.d.d.text((x * p.k, y * p.k), txt, font=_ft(size, p.k), fill=fill, anchor=anchor)


def arc_text(p, cx, cy, r, txt, size, fill, a0, step):
    """Lettering round a circle, upright towards the outside; angles in degrees clockwise from the top."""
    k = p.k
    f = _ft(size, k)
    sz = int(size * k * 2)
    for i, ch in enumerate(txt):
        a = a0 + i * step
        tile = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        ImageDraw.Draw(tile).text((sz / 2, sz / 2), ch, font=f, fill=fill, anchor="mm")
        tile = tile.rotate(-a, resample=Image.BICUBIC)
        x, y = cx + r * math.sin(math.radians(a)), cy - r * math.cos(math.radians(a))
        p.img.paste(tile, (int(x * k - sz / 2), int(y * k - sz / 2)), tile)


def vgrad(p, box, c0, c1):
    k = p.k
    x0, y0, x1, y1 = box
    n = max(1, int((y1 - y0) * k))
    for i in range(n):
        t = i / max(1, n - 1)
        col = tuple(int(c0[j] + (c1[j] - c0[j]) * t) for j in range(3)) + (255,)
        p.d.d.line([x0 * k, y0 * k + i, x1 * k - 1, y0 * k + i], fill=col)


def shade_c(c, f):
    return tuple(max(0, min(255, int(x * f))) for x in c[:3]) + (255,)


def circ(d, cx, cy, r, fill=None, outline=None, width=0.3):
    d.d.ellipse([(cx - r) * d.k, (cy - r) * d.k, (cx + r) * d.k - 1, (cy + r) * d.k - 1], fill=fill, outline=outline, width=max(1, int(width * d.k)))


def crest_art(p, cx, cy, s):
    """The Porsche crest, s units tall: gold shield, stripes and antlers quartered round the Stuttgart horse."""
    d = p.d
    gold, red, blk = (206, 168, 62, 255), (178, 28, 24, 255), (20, 18, 16, 255)
    w = s * 0.82
    top, bot = cy - s / 2, cy + s / 2
    outline = [(cx - w / 2, top + s * 0.06), (cx - w / 2, cy + s * 0.12), (cx - w * 0.34, bot - s * 0.1), (cx, bot), (cx + w * 0.34, bot - s * 0.1), (cx + w / 2, cy + s * 0.12), (cx + w / 2, top + s * 0.06), (cx, top)]
    d.polygon(outline, fill=blk)
    inner = [(cx + (x - cx) * 0.9, cy + (y - cy) * 0.92) for x, y in outline]
    d.polygon(inner, fill=gold)
    q = 0.42
    for sx_, sy_, col in ((-1, -1, red), (1, 1, red), (1, -1, gold), (-1, 1, gold)):
        x0, x1 = (cx - w * q, cx - w * 0.03) if sx_ < 0 else (cx + w * 0.03, cx + w * q)
        y0, y1 = (cy - s * 0.38, cy - s * 0.05) if sy_ < 0 else (cy + s * 0.05, cy + s * 0.34)
        if col == red:
            d.rectangle([x0, y0, x1, y1], fill=red)
            for i in range(1, 4):
                d.line([x0, y0 + (y1 - y0) * i / 4, x1, y0 + (y1 - y0) * i / 4], fill=blk, width=s * 0.025)
        else:
            d.rectangle([x0, y0, x1, y1], fill=(222, 190, 90, 255))
            for i in range(3):
                d.line([x0 + (x1 - x0) * (0.2 + 0.3 * i), y1, x0 + (x1 - x0) * (0.3 + 0.2 * i), y0 + (y1 - y0) * 0.25], fill=blk, width=s * 0.025)
    circ(d, cx, cy, s * 0.17, fill=blk)
    circ(d, cx, cy, s * 0.145, fill=gold)
    d.polygon([(cx - s * 0.07, cy + s * 0.08), (cx - s * 0.05, cy - s * 0.02), (cx - s * 0.02, cy - s * 0.09), (cx + s * 0.03, cy - s * 0.05),
               (cx + s * 0.07, cy - s * 0.02), (cx + s * 0.04, cy + s * 0.01), (cx + s * 0.05, cy + s * 0.08), (cx + s * 0.02, cy + s * 0.08), (cx, cy + s * 0.02), (cx - s * 0.03, cy + s * 0.08)], fill=blk)
    ptext(p, cx, top + s * 0.075, "PORSCHE", s * 0.09, blk)


def wheel_944():
    """Seven-spoke cast alloy with the crest in its cap; the tyre's sidewall lettering runs round the rim."""
    p = hp(96, 96, (0, 0, 0, 0), 4)
    d = p.d
    c = 48
    d.ellipse([0, 0, 95, 95], fill=(24, 24, 25, 255))
    arc_text(p, c, c, 43.2, "PIRELLI P700 · 225/50 ZR 16 · TUBELESS", 3.5, (96, 96, 100, 255), -170, 6.0)
    arc_text(p, c, c, 37.2, "RADIAL · MADE IN ITALY", 2.6, (70, 70, 74, 255), 205, -7.2)
    circ(d, c, c, 33.4, fill=(36, 36, 38, 255))
    circ(d, c, c, 31.6, fill=SIL)
    circ(d, c, c, 30.4, fill=LO)
    circ(d, c, c, 29.3, fill=(0, 0, 0, 0))
    n = 7
    for i in range(n):
        a0 = i * 2 * math.pi / n
        left, right = [], []
        for t in np.linspace(0, 1, 16):
            r = 11 + 18.6 * t
            ang = a0 + 0.62 * t - 0.12 * math.sin(t * math.pi)
            hw = (4.4 - 1.5 * t) / r + 0.02
            left.append((c + r * math.sin(ang - hw), c - r * math.cos(ang - hw)))
            right.append((c + r * math.sin(ang + hw), c - r * math.cos(ang + hw)))
        d.polygon(left + right[::-1], fill=SIL)
        d.line(left, fill=HI, width=0.7)
        d.line(right, fill=shade_c(LO, 0.9), width=0.7)
        mid = [((l[0] + r_[0]) / 2, (l[1] + r_[1]) / 2) for l, r_ in zip(left, right)]
        d.line(mid[2:-2], fill=(176, 180, 186, 255), width=0.5)
    circ(d, c, c, 13.2, fill=LO)
    circ(d, c, c, 12.3, fill=SIL)
    for i in range(5):
        a = i * 2 * math.pi / 5 + 0.3
        circ(d, c + 8.6 * math.sin(a), c - 8.6 * math.cos(a), 1.55, fill=(60, 62, 66, 255))
        circ(d, c + 8.6 * math.sin(a), c - 8.6 * math.cos(a), 0.9, fill=(168, 172, 178, 255))
    circ(d, c, c, 5.4, fill=(24, 24, 26, 255))
    crest_art(p, c, c, 8.6)
    return p.commit()


def brake_944(R=0.316, rotor="rotor", caliper="caliper", cal_col="black"):
    """Ventilated disc and a caliper at the top of it; the disc does not turn with the wheel's art."""
    rd = R * 0.47
    cyl("brake", (-0.02, 0, 0), 0, rd, 0.03, 20, "steel")
    cyl("brake", (0.02, 0, 0), 0, R * 0.2, 0.08, 10, "dark_steel")
    disc("brake", (-0.0045, 0, 0), 0, rd, ART[rotor], 1, 20)
    cyl("brake", (0.0, 0, 0), 0, rd * 0.5, 0.012, 14, "dark_steel")
    box("brake", (-0.050, rd * 0.62, -0.060), (0.028, rd * 1.0, 0.060), cal_col, mats={"x+": ART[caliper]})
    box("brake", (-0.050, rd * 0.50, -0.055), (0.028, rd * 0.62, 0.055), "dark_steel")
    box("brake", (-0.022, rd * 0.78, -0.07), (0.0, rd * 0.86, -0.06), "chrome")


def lens_art(w, h, color, kind="rib", frame=(14, 14, 16, 255)):
    """A moulded tail-lamp or indicator lens, w x h cm."""
    p = hp(w, h, frame, 6)
    d = p.d
    d.rectangle([0.7, 0.7, w - 1.7, h - 1.7], fill=color)
    dk, lt = shade_c(color, 0.6), shade_c(color, 1.22)
    if kind == "rib":
        for i in range(1, int(h / 1.15)):
            y = 0.7 + i * 1.15
            d.line([0.8, y, w - 1.8, y], fill=dk, width=0.3)
            d.line([0.8, y + 0.35, w - 1.8, y + 0.35], fill=lt, width=0.2)
    elif kind == "facet":
        for i in range(1, int(w / 1.3)):
            d.line([0.8 + i * 1.3, 0.8, 0.8 + i * 1.3, h - 1.8], fill=dk, width=0.25)
        for i in range(1, int(h / 1.3)):
            d.line([0.8, 0.8 + i * 1.3, w - 1.8, 0.8 + i * 1.3], fill=lt, width=0.2)
    d.line([0.7, 0.7, w - 1.7, 0.7], fill=lt, width=0.3)
    return p.commit()


def lamp_front_art(w, h, kind="drive"):
    """A rectangular lamp behind a clear lens, w x h cm, with its reflector."""
    p = hp(w, h, (16, 16, 18, 255), 7)
    d = p.d
    d.rectangle([0.5, 0.5, w - 1.5, h - 1.5], fill=(214, 220, 224, 255))
    d.rectangle([1.3, 1.3, w - 2.3, h - 2.3], fill=(176, 182, 188, 255))
    vgrad(p, (1.6, 1.6, w - 1.6, h - 1.6), (226, 230, 232), (168, 174, 180))
    bx, by = w / 2, h / 2
    circ(d, bx, by, h * 0.30, fill=(238, 240, 236, 255), outline=(120, 124, 128, 255))
    circ(d, bx, by, h * 0.12, fill=(255, 252, 232, 255))
    for i in range(1, int(w / 1.6)):
        d.line([0.6 + i * 1.6, 0.6, 0.6 + i * 1.6, h - 1.6], fill=(196, 202, 208, 255), width=0.2)
    if kind == "head":
        d.rectangle([w * 0.5 - 0.15, 1.2, w * 0.5 + 0.15, h - 2.2], fill=(120, 124, 128, 255))
        d.line([1.4, h * 0.5, w - 2.4, h * 0.5], fill=(120, 124, 128, 255), width=0.3)
    return p.commit()


def plate9(text, w=52, h=11, rear=False, k=6):
    p = hp(w, h, (240, 240, 232, 255) if not rear else (238, 238, 228, 255), k)
    d = p.d
    d.rectangle([0, 0, w - 1, h - 1], outline=(20, 20, 22, 255), width=0.45)
    d.rectangle([0.5, 0.5, 4.8, h - 1.5], fill=(24, 58, 150, 255))
    for i in range(10):
        a = i * 2 * math.pi / 10
        circ(d, 2.65 + 1.6 * math.sin(a), 3.0 - 1.6 * math.cos(a), 0.25, fill=(240, 210, 50, 255))
    ptext(p, 2.65, h - 2.6, "D", 2.8, (240, 240, 240, 255))
    ptext(p, 5.0 + (w - 5.0) / 2, h / 2 + 0.2, text, 6.4, (18, 18, 20, 255))
    for x in (7.5, w - 3):
        circ(d, x, h - 1.5, 0.45, fill=(150, 154, 160, 255))
    return p.commit()


def art_944(v):
    A = ART
    swatch("leather9", (62, 62, 68, 255))
    A["wheel"] = wheel_944()
    v["wheel"] = A["wheel"]
    # Tyre tread: directional blocks, four to a wheel's width
    t = hp(32, 16, (30, 30, 31, 255), 4)
    for x in range(0, 32, 8):
        t.d.line([x, 0, x + 3, 7.5], fill=(12, 12, 13, 255), width=1.6)
        t.d.line([x + 3, 8, x, 16], fill=(12, 12, 13, 255), width=1.6)
    t.d.line([0, 8, 31, 8], fill=(12, 12, 13, 255), width=0.9)
    v["tread"] = t.commit()
    # Backplate behind the spokes: dark with the disc's shadow; the real disc and caliper are in the brake part
    b = hp(48, 48, (14, 14, 16, 255), 3)
    circ(b.d, 24, 24, 21, fill=(30, 31, 34, 255))
    circ(b.d, 24, 24, 12, fill=(20, 20, 22, 255))
    v["brake_tex"] = b.commit()
    r = hp(48, 48, (0, 0, 0, 0), 4)
    circ(r.d, 24, 24, 24, fill=(126, 128, 132, 255))
    circ(r.d, 24, 24, 22.4, fill=(150, 152, 156, 255))
    for i in range(36):
        a = i * math.pi / 18
        r.d.line([24 + 10 * math.cos(a), 24 + 10 * math.sin(a), 24 + 21 * math.cos(a), 24 + 21 * math.sin(a)], fill=(112, 114, 118, 255), width=0.5)
    circ(r.d, 24, 24, 17.5, fill=(60, 62, 66, 255))
    circ(r.d, 24, 24, 15.5, fill=(80, 82, 86, 255))
    for i in range(5):
        a = i * 2 * math.pi / 5
        circ(r.d, 24 + 9 * math.cos(a), 24 + 9 * math.sin(a), 1.4, fill=(40, 42, 46, 255))
    A["rotor"] = r.commit()
    c = hp(20, 9, (18, 18, 20, 255), 8)
    for i in range(4):
        circ(c.d, 3 + i * 4.6, 4.5, 1.9, fill=(54, 56, 60, 255), outline=(90, 92, 96, 255), width=0.25)
    c.d.rectangle([0, 0, 19, 8], outline=(70, 72, 76, 255), width=0.3)
    A["caliper"] = c.commit()
    # Nose
    p = hp(116, 9, (8, 8, 9, 255), 6)
    for i in range(4):
        y = 1.0 + i * 2.0
        p.d.rectangle([1.5, y, 114, y + 0.9], fill=(52, 54, 58, 255))
        p.d.rectangle([1.5, y + 0.9, 114, y + 1.2], fill=(24, 24, 26, 255))
    for x in np.arange(3, 114, 1.4):
        p.d.line([x, 0.5, x, 8.5], fill=(18, 18, 20, 255), width=0.12)
    p.d.rectangle([0, 0, 115, 8], outline=(40, 40, 44, 255), width=0.4)
    A["intake"] = p.commit()
    s = hp(60, 4, (24, 24, 26, 255), 6)
    s.d.line([0, 0.4, 59, 0.4], fill=(64, 64, 68, 255), width=0.5)
    s.d.line([0, 3.4, 59, 3.4], fill=(10, 10, 11, 255), width=0.5)
    A["rubstrip"] = s.commit()
    A["drive"] = lamp_front_art(22, 8, "drive")
    A["head"] = lamp_front_art(26, 13, "head")
    A["ind_f"] = lens_art(18, 8, (236, 148, 34, 255), "facet")
    A["plate_f"] = plate9("S · PO 944")
    A["plate_r"] = plate9("S · PO 944", rear=True)
    tw = hp(8, 6, (0, 0, 0, 0), 6)
    tw.d.rectangle([0, 0, 7, 5], outline=(30, 30, 32, 255), width=0.4)
    tw.d.line([1, 4.2, 7, 4.2], fill=(30, 30, 32, 255), width=0.3)
    circ(tw.d, 5.4, 1.6, 0.55, fill=(30, 30, 32, 255))
    A["tow"] = tw.commit()
    cr = hp(10, 11, (0, 0, 0, 0), 10)
    crest_art(cr, 5, 5.5, 10)
    A["crest"] = cr.commit()
    # Scuttle grille: black slots in a grey panel
    sg = hp(110, 5, (44, 46, 50, 255), 6)
    for x in np.arange(1, 109, 1.6):
        sg.d.rectangle([x, 0.8, x + 0.8, 4.2], fill=(10, 10, 11, 255))
    A["scuttle"] = sg.commit()
    # Door handle: the recess round it and the lock barrel
    dh = hp(24, 8, (0, 0, 0, 0), 6)
    dh.d.rectangle([0, 0, 22, 7], outline=(18, 18, 20, 255), width=0.5)
    dh.d.rectangle([0.5, 0.5, 21.5, 6.5], outline=(60, 62, 66, 255), width=0.25)
    circ(dh.d, 19.4, 3.6, 1.0, fill=(150, 154, 160, 255), outline=(20, 20, 22, 255), width=0.25)
    dh.d.line([19.0, 3.6, 19.8, 3.6], fill=(20, 20, 22, 255), width=0.25)
    A["handle"] = dh.commit()
    fl = hp(16, 14, (0, 0, 0, 0), 6)
    fl.d.rectangle([0, 0, 14, 12], outline=(20, 20, 22, 255), width=0.4)
    fl.d.line([1.5, 1.2, 1.5, 11], fill=(20, 20, 22, 255), width=0.25)
    circ(fl.d, 12, 6, 0.7, fill=(120, 124, 128, 255))
    A["flap"] = fl.commit()
    # Removable roof panel: seal outline and the two latches
    sr = hp(84, 52, (0, 0, 0, 0), 4)
    sr.d.rectangle([0, 0, 82, 50], outline=(18, 18, 20, 255), width=1.0)
    sr.d.rectangle([1.2, 1.2, 80.8, 48.8], outline=(70, 72, 76, 255), width=0.35)
    A["sunroof"] = sr.commit()
    # Rear glass: ceramic frame band with fading dots, heater element
    fr = hp(100, 110, (0, 0, 0, 0), 3)
    d = fr.d
    d.rectangle([0, 0, 99, 5], fill=(14, 14, 15, 255))
    d.rectangle([0, 104, 99, 109], fill=(14, 14, 15, 255))
    d.rectangle([0, 0, 3.5, 109], fill=(14, 14, 15, 255))
    d.rectangle([96.5, 0, 99, 109], fill=(14, 14, 15, 255))
    for row, rad in ((1, 0.9), (2, 0.65), (3, 0.4)):
        for x in np.arange(4, 96, 2.2):
            for y0 in (5.8 + row * 1.4, 103.2 - row * 1.4 - 1):
                circ(d, x, y0, rad * 0.8, fill=(14, 14, 15, 255))
    for y in np.arange(12, 100, 2.6):
        d.line([4, y, 96, y], fill=(44, 38, 34, 255), width=0.32)
    d.rectangle([5.5, 12, 6.8, 100], fill=(40, 40, 42, 255))
    d.rectangle([93.2, 12, 94.5, 100], fill=(40, 40, 42, 255))
    A["frit"] = fr.commit()
    # Tail lamps
    A["tail_amber"] = lens_art(12, 15, (232, 138, 26, 255), "rib")
    A["tail_red"] = lens_art(16, 15, (176, 22, 22, 255), "rib")
    A["tail_white"] = lens_art(8, 15, (218, 218, 212, 255), "facet")
    rf = hp(84, 14, (122, 14, 14, 255), 5)
    rf.d.rectangle([0, 0, 83, 13], outline=(16, 16, 18, 255), width=0.8)
    for i in range(1, 11):
        rf.d.line([1, i * 1.25, 82, i * 1.25], fill=(96, 10, 10, 255), width=0.2)
    ptext(rf, 42, 7.2, "P O R S C H E", 6.2, (236, 228, 220, 255))
    A["tail_ctr"] = rf.commit()
    A["badge"] = text_panel("944 S2", 12, (176, 180, 186, 255))
    va = hp(120, 10, (14, 14, 16, 255), 5)
    for x in np.arange(2, 118, 2.4):
        va.d.line([x, 1, x, 9], fill=(34, 34, 38, 255), width=0.5)
    va.d.rectangle([0, 0, 119, 9], outline=(40, 40, 44, 255), width=0.4)
    A["valance"] = va.commit()
    pl = hp(10, 3, (226, 226, 218, 255), 6)
    pl.d.rectangle([0, 0, 9, 2], outline=(60, 60, 64, 255), width=0.3)
    A["platelamp"] = pl.commit()
    rr = hp(7, 3, (150, 20, 18, 255), 6)
    rr.d.rectangle([0, 0, 6, 2], outline=(20, 20, 22, 255), width=0.4)
    A["reflector"] = rr.commit()
    sp = hp(8, 4, (0, 0, 0, 0), 6)
    A["amber_side"] = lens_art(9, 4, (236, 148, 34, 255), "facet")
    art_944_interior(v)


# -- surfaces -------------------------------------------------------------
def deck_y(B, z, x):
    r = B.ring(z)
    f = min(1.0, abs(x) / r[2][0])
    return r[2][1] + B.crown(z) * (1 - f * f)


def roof_y(B, z, x):
    r = B.ring(z)
    f = min(0.9, abs(x) / r[3][0])
    return r[3][1] + B.crown(z) * (1 - f * f)


def patch(part, f, nu, nv, panel, out, flip=False):
    """A textured surface patch: f(u, v) gives the point; v runs up the texture."""
    for i in range(nu):
        for j in range(nv):
            u0, u1, v0, v1 = i / nu, (i + 1) / nu, j / nv, (j + 1) / nv
            pts = [f(u0, v0), f(u1, v0), f(u1, v1), f(u0, v1)]
            if flip:
                cs = [panel.uv(1 - u0, v0), panel.uv(1 - u1, v0), panel.uv(1 - u1, v1), panel.uv(1 - u0, v1)]
            else:
                cs = [panel.uv(u0, v0), panel.uv(u1, v0), panel.uv(u1, v1), panel.uv(u0, v1)]
            Q(part, pts, cs, out)


def glass_pt(B, z, t, sx):
    """A point t of the way up the side glass at z (0 at the waist, 1 at the top of the glass)."""
    v = B.v
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    r = B.ring(z)
    g = v.get("glass_top", 0.88)
    if z > z_header:
        g -= 0.14 * (z - z_header) / max(1e-6, z_cowl - z_header)
    elif z < z_rh:
        g -= 0.14 * (z_rh - z) / max(1e-6, z_rh - z_base)
    a2, a3 = V(r[2][0], r[2][1], z), V(r[3][0], r[3][1], z)
    p = a2 + (a3 - a2) * (g * t)
    return V(sx * p[0], p[1], z)


def glass_strip(B, z0, z1, t0, t1, mat, part=None, proud=0.005):
    """A black frame piece laid on the side glass between two heights and two stations."""
    zf, zr = max(z0, z1), min(z0, z1)
    cuts = sorted({zf, zr} | {z for z in B.zs if zr < z < zf}, reverse=True)
    for za, zb in zip(cuts, cuts[1:]):
        for i, sx in enumerate((1, -1)):
            o = V(sx * proud, 0, 0)
            p = part[i] if part else B.side_part((za + zb) / 2)[i]
            Q(p, [glass_pt(B, za, t0, sx) + o, glass_pt(B, zb, t0, sx) + o, glass_pt(B, zb, t1, sx) + o, glass_pt(B, za, t1, sx) + o], _mat(mat), (sx, 0, 0))


# -- the nose ------------------------------------------------------------
NOSE_Y = [0.165, 0.185, 0.215, 0.225, 0.30, 0.32, 0.42, 0.50]
NOSE_DZ = [0.005, 0.060, 0.075, 0.045, 0.045, 0.060, 0.060, 0.045]
TAIL_Y = [0.165, 0.19, 0.26, 0.30, 0.45, 0.50]
TAIL_DZ = [0.0, 0.035, 0.080, 0.075, 0.075, 0.060]


def nose_decal(B, y0, y1, x0, x1, panel, lift=0.004, flip=False, part="bumper_front"):
    """A texture laid on the nose face between two heights, following its profile."""
    zn = B.z_nose
    ys = sorted({y0, y1} | {y for y in NOSE_Y if y0 < y < y1})
    nu = max(1, int(math.ceil(abs(x1 - x0) / 0.1)))
    for a, b in zip(ys, ys[1:]):
        v0, v1 = (a - y0) / (y1 - y0), (b - y0) / (y1 - y0)
        for i in range(nu):
            u0, u1 = i / nu, (i + 1) / nu
            xs0, xs1 = x0 + (x1 - x0) * u0, x0 + (x1 - x0) * u1
            za = zn + float(np.interp(a, NOSE_Y, NOSE_DZ)) + lift
            zb = zn + float(np.interp(b, NOSE_Y, NOSE_DZ)) + lift
            ua, ub = (1 - u0, 1 - u1) if flip else (u0, u1)
            Q(part, [V(xs0, a, za), V(xs1, a, za), V(xs1, b, zb), V(xs0, b, zb)],
              [panel.uv(ua, v0), panel.uv(ub, v0), panel.uv(ub, v1), panel.uv(ua, v1)], (0, 0, 1))


def nose_944(v, B):
    zn = B.z_nose
    p = 0.008
    xe = lambda y: B.skin(zn, y) + p
    nz = lambda y: zn + float(np.interp(y, NOSE_Y, NOSE_DZ))
    cols = 14
    top_y = lambda f: B.ring(zn)[2][1] + B.crown(zn) * (1 - f * f) - 0.006
    for a in range(len(NOSE_Y) - 1):
        y0, y1 = NOSE_Y[a], NOSE_Y[a + 1]
        for j in range(cols):
            f0, f1 = -1 + 2 * j / cols, -1 + 2 * (j + 1) / cols
            paint("bumper_front", [V(f0 * xe(y0), y0, nz(y0)), V(f1 * xe(y0), y0, nz(y0)), V(f1 * xe(y1), y1, nz(y1)), V(f0 * xe(y1), y1, nz(y1))], (0, 0.15, 1))
    y0 = NOSE_Y[-1]
    for j in range(cols):
        f0, f1 = -1 + 2 * j / cols, -1 + 2 * (j + 1) / cols
        t0, t1 = top_y(f0), top_y(f1)
        paint("bumper_front", [V(f0 * xe(y0), y0, nz(y0)), V(f1 * xe(y0), y0, nz(y0)), V(f1 * xe(t1), t1, zn + 0.008), V(f0 * xe(t0), t0, zn + 0.008)], (0, 0.3, 1))
    # The corner: the thickness of the cover, then the wrap along the wing up to the arch
    wrap = 0.32
    cuts = sorted({zn, zn - wrap} | {z for z in B.zs if zn - wrap < z < zn}, reverse=True)
    for sx in (1, -1):
        X = lambda z, y: sx * (B.skin(z, y) + p)
        for a in range(len(NOSE_Y) - 1):
            y0_, y1_ = NOSE_Y[a], NOSE_Y[a + 1]
            paint("bumper_front", [V(X(zn, y0_), y0_, nz(y0_)), V(X(zn, y0_), y0_, zn), V(X(zn, y1_), y1_, zn), V(X(zn, y1_), y1_, nz(y1_))], (sx, 0, 0))
            for za, zb in zip(cuts, cuts[1:]):
                paint("bumper_front", [V(X(za, y0_), y0_, za), V(X(zb, y0_), y0_, zb), V(X(zb, y1_), y1_, zb), V(X(za, y1_), y1_, za)], (sx, 0, 0))
        # Shut line where the cover ends, and the amber repeater just ahead of the arch
        Q("bumper_front", [V(X(zn - wrap, 0.19), 0.19, zn - wrap + 0.006), V(X(zn - wrap, 0.19), 0.19, zn - wrap - 0.006), V(X(zn - wrap, 0.52), 0.52, zn - wrap - 0.006), V(X(zn - wrap, 0.52), 0.52, zn - wrap + 0.006)], MAT["seam"], (sx, 0, 0))
        Q("bumper_front", [V(X(zn, 0.185), 0.185, zn), V(X(zn - wrap, 0.185), 0.185, zn - wrap), V(X(zn - wrap, 0.165), 0.165, zn - wrap), V(X(zn, 0.165), 0.165, zn)], MAT["under"], (0, -1, 0))
    # Underside of the cover, so the chin does not read as hollow
    Q("bumper_front", [V(-0.76, 0.166, zn + 0.003), V(0.76, 0.166, zn + 0.003), V(0.76, 0.166, zn - 0.3), V(-0.76, 0.166, zn - 0.3)], MAT["under"], (0, -1, 0))
    # Face: intake, rubbing strip, lamps, plate, tow-eye cover
    nose_decal(B, 0.228, 0.298, -0.60, 0.60, ART["intake"], lift=0.003)
    nose_decal(B, 0.326, 0.366, -xe(0.35) + 0.02, xe(0.35) - 0.02, ART["rubstrip"], lift=0.003)
    nose_decal(B, 0.246, 0.296, 0.64, 0.72, ART["tow"], lift=0.004, flip=True)
    f = zn + 0.060 + 0.004
    lamp("high", 0.30, 0.52, 0.376, 0.456, f, ART["drive"], part="bumper_front")
    for sx in (1, -1):
        zquad("lt_park", sx * 0.30, sx * 0.52, 0.376, 0.456, f + 0.005, GLOW["park"], 1)
    lamp("ind", 0.54, 0.72, 0.376, 0.456, f, ART["ind_f"], part="bumper_front")
    zquad("bumper_front", -0.26, 0.26, 0.376, 0.486, f, ART["plate_f"], 1)
    # Side repeater on the wing and the bumper's shut line
    side_lamp("ind", lambda z, y: B.skin(z, y) + 0.006, zn - wrap - 0.09, zn - wrap - 0.03, 0.47, 0.51, ART["amber_side"], part="body")


# -- pop-up headlamps ---------------------------------------------------
def pods_944(v, B):
    zn = B.z_nose
    z0, z1 = zn - 0.56, zn - 0.24
    xa, xb = 0.38, 0.72
    lift = 0.006
    rows = [z0, z0 + (z1 - z0) * 0.34, z0 + (z1 - z0) * 0.67, z1]
    cols = [xa, xa + (xb - xa) / 3, xa + 2 * (xb - xa) / 3, xb]
    for sx in (1, -1):
        for a in range(3):
            for b in range(3):
                xs = [sx * cols[a], sx * cols[a + 1]]
                zs_ = [rows[b], rows[b + 1]]
                pts = [V(xs[0], deck_y(B, zs_[0], xs[0]) + lift, zs_[0]), V(xs[1], deck_y(B, zs_[0], xs[1]) + lift, zs_[0]),
                       V(xs[1], deck_y(B, zs_[1], xs[1]) + lift, zs_[1]), V(xs[0], deck_y(B, zs_[1], xs[0]) + lift, zs_[1])]
                paint("pod", pts, (0, 1, 0.05), lining="black")
        # The shut line: a dark pit under the lid, a little larger than it, which shows as the lid opens
        m = 0.007
        pit = [V(sx * (xa - m), deck_y(B, z0 - m, xa - m) + 0.002, z0 - m), V(sx * (xb + m), deck_y(B, z0 - m, xb + m) + 0.002, z0 - m),
               V(sx * (xb + m), deck_y(B, z1 + m, xb + m) + 0.002, z1 + m), V(sx * (xa - m), deck_y(B, z1 + m, xa - m) + 0.002, z1 + m)]
        Q("bonnet", pit, MAT["seam"], (0, 1, 0))
        # Lamp: bezel, lens with its art, the bucket behind and the walls of the lid
        yf = deck_y(B, z1, 0.55) + lift
        lo, hi = min(sx * (xa + 0.02), sx * (xb - 0.02)), max(sx * (xa + 0.02), sx * (xb - 0.02))
        y_lo = yf - 0.135
        Q("pod", [V(lo - 0.006, y_lo - 0.006, z1 - 0.008), V(hi + 0.006, y_lo - 0.006, z1 - 0.008), V(hi + 0.006, yf, z1 - 0.008), V(lo - 0.006, yf, z1 - 0.008)], MAT["black"], (0, 0, 1))
        lens = [V(hi, y_lo, z1 - 0.006), V(lo, y_lo, z1 - 0.006), V(lo, yf - 0.006, z1 - 0.006), V(hi, yf - 0.006, z1 - 0.006)]
        c = ART["head"].corners()
        Q("pod", lens, [c[0], c[1], c[2], c[3]] if sx > 0 else [c[1], c[0], c[3], c[2]], (0, 0, 1))
        Q("pod_lt", [q + V(0, 0, 0.004) for q in lens], MAT["glow_white"], (0, 0, 1))
        box("pod", (lo - 0.006, y_lo - 0.006, z1 - 0.2), (hi + 0.006, yf, z1 - 0.01), "black", skip=("z+", "y+"))
        for x in (lo - 0.006, hi + 0.006):
            Q("pod", [V(x, deck_y(B, z0, 0.55) + lift - 0.004, z0), V(x, yf, z1 - 0.008), V(x, y_lo - 0.006, z1 - 0.008), V(x, y_lo - 0.006, z1 - 0.2), V(x, deck_y(B, z0, 0.55) + lift - 0.004, z0)][:4], MAT["black"], (-1 if x < 0 else 1, 0, 0))
        # Hinge arm on the inside
    ANCH["pod_hinge"] = (0.0, ip(z0, v["belt"]), z0)
    ANCH["pod_angle"] = 24.0
    beams(0.56, 0.70, z1 + 0.05)


# -- bonnet and scuttle ---------------------------------------------------
def bonnet_944(v, B):
    zn = B.z_nose
    z_cowl = v["roof"][0][0]
    f = lambda u, w: V((u - 0.5) * 0.075, deck_y(B, zn - 0.085 - w * 0.09, (u - 0.5) * 0.075) + 0.004, zn - 0.085 - w * 0.09)
    patch("bonnet", f, 2, 2, ART["crest"], (0, 1, 0.1))
    # Washer jets and the scuttle grille with the wiper spindles
    for sx in (1, -1):
        x, z = sx * 0.26, z_cowl + 0.16
        y = deck_y(B, z, x)
        box("bonnet", (x - 0.012, y, z - 0.008), (x + 0.012, y + 0.014, z + 0.008), "black")
        box("bonnet", (x - 0.004, y + 0.014, z - 0.004), (x + 0.004, y + 0.019, z + 0.004), "steel")
    zc0, zc1 = z_cowl + 0.088, z_cowl + 0.015
    g = lambda u, w: V((u - 0.5) * 1.30, deck_y(B, zc0 + (zc1 - zc0) * w, (u - 0.5) * 1.30) + 0.008, zc0 + (zc1 - zc0) * w)
    patch("body", g, 8, 1, ART["scuttle"], (0, 1, 0))
    cross = lambda za, zb: B.cross_strip(za, zb, "seam", proud=0.003, part="body")
    cross(z_cowl + 0.003, z_cowl - 0.008)
    for x, y, z in ANCH["wipers"]:
        cyl("body", (x, y - 0.012, z), 1, 0.017, 0.03, 8, "black")
        cyl("body", (x, y + 0.006, z), 1, 0.008, 0.012, 8, "chrome")


# -- flanks ---------------------------------------------------------------
def flanks_944(v, B):
    zn, zt = B.z_nose, B.z_tail
    d0, d1 = v["doors"]
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    for a in B.arches:
        arch_lip(B, a, "paint", 0.06, 0.014)
    # Rubbing strips and the sill covers that carry the S2's side skirts
    side_strip(B, 0.435, 0.485, zn - 0.5, zt + 0.5, "black", proud=0.010, part="body")
    side_strip(B, 0.205, 0.31, B.arches[0] - B.Ra, B.arches[1] + B.Ra, "paint", proud=0.028, part="body")
    side_strip(B, 0.17, 0.205, B.arches[0] - B.Ra, B.arches[1] + B.Ra, "black", proud=0.028, part="body")
    # Door handles: flap and lock barrel in a recess
    zh = d1 + 0.16
    for i, sx in enumerate((1, -1)):
        side_decal(B, B.side_part(zh)[i], zh + 0.14, zh - 0.10, 0.705, 0.785, ART["handle"], sx, proud=0.0062)
    # Black frames: B-pillar, the front of the door glass and the quarter window's edge
    glass_strip(B, d1 + 0.005, d1 - 0.085, 0.0, 1.0, "black", part=("body", "body"))
    glass_strip(B, d0 - 0.005, d0 - 0.055, 0.0, 1.0, "black")
    glass_strip(B, z_base + 0.35, z_base + 0.03, 0.0, 1.0, "black", part=("body", "body"))
    # A-pillars: the corner between the screen and the side glass
    z_header_, z_cowl_ = z_header, z_cowl
    cuts = sorted({z_cowl_, z_header_} | {z for z in B.zs if z_header_ < z < z_cowl_}, reverse=True)
    for za, zb in zip(cuts, cuts[1:]):
        for sx in (1, -1):
            pts = []
            for z in (za, zb):
                r = B.ring(z)
                a2, a3 = V(sx * r[2][0], r[2][1], z), V(sx * r[3][0], r[3][1], z)
                g = v.get("glass_top", 0.88) - 0.14 * (z - z_header_) / (z_cowl_ - z_header_)
                ga = a2 + (a3 - a2) * g
                ta = V(a3[0] * 0.9, a3[1] + B.crown(z) * 0.19, z)
                pts.append([bez(ga, a3, ta, k) + V(0, 0.004, 0) for k in (0.0, 0.45)])
            Q("body", [pts[0][0], pts[1][0], pts[1][1], pts[0][1]], MAT["black"], (sx, 1, 0))
    # Fuel flap on the right rear wing, and the door lock's keyhole is in the handle art
    side_decal(B, "body", -1.42, -1.62, 0.66, 0.80, ART["flap"], -1, proud=0.0062)
    # Aerial on the right rear wing
    ax, az = -0.70, -1.50
    ay = float(np.interp(az, [p[0] for p in v["belt"]][::-1], [p[1] for p in v["belt"]][::-1])) + 0.02
    cyl("body", (ax, ay + 0.01, az), 1, 0.012, 0.02, 8, "black")
    rod("body", (ax, ay + 0.02, az), (ax - 0.02, ay + 0.55, az - 0.16), 0.003, "steel", 4)


def mirrors_944(v, B):
    """Door mirrors on their bases, the housings in the body colour."""
    z = v["roof"][0][0] - 0.12
    r = B.ring(z)
    for sx, name in ((1, "mirror_l"), (-1, "mirror_r")):
        xi = r[2][0] - 0.005
        y0 = r[2][1] + 0.015
        # Base on the door, an arm out and the flag-shaped housing
        for dz, dy in ((-0.02, 0.0), (0.045, 0.012)):
            box(name, (min(sx * xi, sx * (xi + 0.07)), y0, z + dz - 0.012), (max(sx * xi, sx * (xi + 0.07)), y0 + 0.032 + dy, z + dz + 0.012), "black")
        x1 = xi + 0.075
        hx0, hx1 = sorted((sx * x1, sx * (x1 + 0.115)))
        box(name, (hx0, y0 + 0.004, z - 0.045), (hx1, y0 + 0.108, z + 0.05), "paint", skip=("z-",))
        # Chamfered top and bottom, to take the edge off the box
        box(name, (hx0, y0 + 0.108, z - 0.035), (hx1, y0 + 0.118, z + 0.04), "paint", skip=("y-",))
        box(name, (hx0, y0 - 0.006, z - 0.035), (hx1, y0 + 0.004, z + 0.04), "paint", skip=("y+",))
        xa, xb = (hx1 - 0.012, hx0 + 0.012) if sx > 0 else (hx0 + 0.012, hx1 - 0.012)
        za, zb = (z - 0.047 + (0.02 if sx < 0 else 0.0), z - 0.047 + (0.0 if sx < 0 else 0.02))
        Q(name + "_glass", [V(xa, y0 + 0.014, za), V(xb, y0 + 0.014, zb), V(xb, y0 + 0.098, zb), V(xa, y0 + 0.098, za)],
          [P_MIRROR.uv(0, 0), P_MIRROR.uv(1, 0), P_MIRROR.uv(1, 1), P_MIRROR.uv(0, 1)], (0, 0, -1))


# -- roof and hatch ----------------------------------------------------
def roof_944(v, B):
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    # Removable panel: its seal laid on the roof
    za, zb = z_header - 0.10, z_rh + 0.10
    xm = 0.40
    f = lambda u, w: V((u - 0.5) * 2 * xm, roof_y(B, za + (zb - za) * w, (u - 0.5) * 2 * xm) + 0.004, za + (zb - za) * w)
    patch("body", f, 6, 2, ART["sunroof"], (0, 1, 0.01))
    # Gutters along the cant rails
    cuts = sorted({z_header, z_rh} | {z for z in B.zs if z_rh < z < z_header}, reverse=True)
    for za_, zb_ in zip(cuts, cuts[1:]):
        for sx in (1, -1):
            pts = []
            for z in (za_, zb_):
                r = B.ring(z)
                a2, a3 = V(sx * r[2][0], r[2][1], z), V(sx * r[3][0], r[3][1], z)
                ga = a2 + (a3 - a2) * v.get("glass_top", 0.88)
                ta = V(a3[0] * 0.9, a3[1] + B.crown(z) * 0.19, z)
                pts.append([bez(ga, a3, ta, k) + V(0, 0.003, 0) for k in (0.30, 0.42)])
            Q("body", [pts[0][0], pts[1][0], pts[1][1], pts[0][1]], MAT["black"], (sx, 1, 0))


def hatch_944(v, B):
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    zt = B.z_tail
    # Ceramic frame band and heater element over the glass
    top = lambda w: z_rh - 0.012 - (z_rh - z_base - 0.025) * w
    f = lambda u, w: V((u - 0.5) * 2 * 0.9 * B.ring(top(w))[3][0] * 0.99, roof_y(B, top(w), (u - 0.5) * 2 * 0.9 * B.ring(top(w))[3][0] * 0.99) + 0.004, top(w))
    patch("hatch", f, 8, 8, ART["frit"], (0, 1, 0.3), flip=False)
    # Bridge spoiler on the foot of the glass: wedge section, ends swept down, two risers
    zb = z_base
    xs = [-0.69, -0.58, -0.38, -0.19, 0.0, 0.19, 0.38, 0.58, 0.69]
    for sx0, sx1 in zip(xs, xs[1:]):
        def sec(x):
            yb = B.ring(zb)[2][1] + B.crown(zb) * (1 - min(1.0, abs(x) / B.ring(zb)[2][0]) ** 2) * 0.6
            k = 1.0 - 0.45 * smooth((abs(x) - 0.5) / 0.19)
            return [V(x, yb + 0.004, zb + 0.14), V(x, yb + 0.012 + 0.062 * k, zb + 0.015), V(x, yb + 0.010 + 0.060 * k, zb - 0.05), V(x, yb - 0.003, zb - 0.085)]
        sa, sb = sec(sx0), sec(sx1)
        for i in range(3):
            Q("hatch", [sa[i], sb[i], sb[i + 1], sa[i + 1]], MAT["plastic"], (0, 1, 0) if i < 2 else (0, 0.3, -1))
        Q("hatch", [sa[3], sb[3], sb[0], sa[0]], MAT["black"], (0, -1, 0))
    for sx in (-1, 1):
        s = sec(sx * 0.69)
        Q("hatch", s + [], MAT["plastic"], (sx, 0, 0))
    # Rear wiper (fixed in this model): pivot, arm and blade lying on the glass
    px, pz = -0.06, zb + 0.14
    py = roof_y(B, pz, px) + 0.006
    cyl("hatch", (px, py + 0.004, pz), 1, 0.014, 0.014, 8, "black")
    sbox("hatch", (px, py + 0.012, pz), (px + 0.0, py + 0.016, pz + 0.01), 0.004, 0.004, "black")
    box("hatch", (px, py + 0.002, pz - 0.006), (px + 0.38, py + 0.01, pz + 0.006), "black")
    box("hatch", (px + 0.12, py, pz - 0.014), (px + 0.38, py + 0.008, pz + 0.014 - 0.02), "rubber")
    # Hatch hinges at the top of the glass
    for sx in (1, -1):
        x = sx * 0.50
        yh = roof_y(B, z_rh - 0.02, x)
        box("hatch", (x - 0.04, yh + 0.002, z_rh - 0.05), (x + 0.04, yh + 0.016, z_rh - 0.005), "black")
        box("hatch", (x - 0.012, yh + 0.016, z_rh - 0.04), (x + 0.012, yh + 0.022, z_rh - 0.012), "steel")


# -- the tail ----------------------------------------------------------------
def tail_944(v, B):
    zt = B.z_tail
    r = zt - 0.006
    xe = lambda y: B.skin(zt, y) + 0.008
    tz = lambda y: zt - float(np.interp(y, TAIL_Y, TAIL_DZ))
    cols = 14
    rows = TAIL_Y[2:]
    for a in range(len(rows) - 1):
        y0, y1 = rows[a], rows[a + 1]
        for j in range(cols):
            f0, f1 = -1 + 2 * j / cols, -1 + 2 * (j + 1) / cols
            paint("bumper_rear", [V(f1 * xe(y0), y0, tz(y0)), V(f0 * xe(y0), y0, tz(y0)), V(f0 * xe(y1), y1, tz(y1)), V(f1 * xe(y1), y1, tz(y1))], (0, 0.1, -1))
    # Black valance below the bumper cover, with its fins
    y0, y1 = 0.165, 0.26
    for j in range(cols):
        f0, f1 = -1 + 2 * j / cols, -1 + 2 * (j + 1) / cols
        u0, u1 = (f0 + 1) / 2, (f1 + 1) / 2
        Q("bumper_rear", [V(f1 * xe(y0) * 0.97, y0, tz(y0)), V(f0 * xe(y0) * 0.97, y0, tz(y0)), V(f0 * xe(y1), y1, tz(y1)), V(f1 * xe(y1), y1, tz(y1))],
          [ART["valance"].uv(1 - u1, 0), ART["valance"].uv(1 - u0, 0), ART["valance"].uv(1 - u0, 1), ART["valance"].uv(1 - u1, 1)], (0, -0.2, -1))
    # Wrap round the corners and the cover's shut line
    wrap = 0.30
    cuts = sorted({zt, zt + wrap} | {z for z in B.zs if zt < z < zt + wrap}, reverse=True)
    for sx in (1, -1):
        X = lambda z, y: sx * (B.skin(z, y) + 0.008)
        for a in range(len(rows) - 1):
            y0_, y1_ = rows[a], rows[a + 1]
            paint("bumper_rear", [V(X(zt, y0_), y0_, tz(y0_)), V(X(zt, y0_), y0_, zt), V(X(zt, y1_), y1_, zt), V(X(zt, y1_), y1_, tz(y1_))], (sx, 0, 0))
            for za, zb in zip(cuts, cuts[1:]):
                paint("bumper_rear", [V(X(za, y0_), y0_, za), V(X(zb, y0_), y0_, zb), V(X(zb, y1_), y1_, zb), V(X(za, y1_), y1_, za)], (sx, 0, 0))
        Q("bumper_rear", [V(X(zt + wrap, 0.2), 0.2, zt + wrap - 0.006), V(X(zt + wrap, 0.2), 0.2, zt + wrap + 0.006), V(X(zt + wrap, 0.5), 0.5, zt + wrap + 0.006), V(X(zt + wrap, 0.5), 0.5, zt + wrap - 0.006)], MAT["seam"], (sx, 0, 0))
    Q("bumper_rear", [V(-0.76, 0.166, zt - 0.003), V(0.76, 0.166, zt - 0.003), V(0.76, 0.166, zt + 0.3), V(-0.76, 0.166, zt + 0.3)], MAT["under"], (0, -1, 0))
    fz = zt - 0.075 - 0.004
    # Rubbing strip broken by the plate, plate with its lamps, reflectors
    for a, b in ((0.30, xe(0.42) - 0.02), (-xe(0.42) + 0.02, -0.30)):
        zquad("bumper_rear", a, b, 0.392, 0.432, fz, ART["rubstrip"], -1)
    zquad("bumper_rear", -0.275, 0.275, 0.330, 0.452, fz - 0.001, "black", -1)
    zquad("bumper_rear", -0.26, 0.26, 0.336, 0.446, fz - 0.002, ART["plate_r"], -1)
    for x in (-0.20, 0.20):
        zquad("bumper_rear", x - 0.05, x + 0.05, 0.462, 0.492, fz, ART["platelamp"], -1)
    for sx in (1, -1):
        zquad("bumper_rear", sx * 0.62, sx * 0.69, 0.305, 0.335, fz, ART["reflector"], -1)
    # Lamp band
    zquad("body", -0.42, 0.42, 0.63, 0.77, r, ART["tail_ctr"], -1)
    lamp("ind", 0.66, 0.78, 0.625, 0.775, r, ART["tail_amber"], -1)
    lamp("brake", 0.50, 0.66, 0.625, 0.775, r, ART["tail_red"], -1)
    lamp("rev", 0.42, 0.50, 0.625, 0.775, r, ART["tail_white"], -1)
    # Hatch lock above the band, and the badge below it
    zquad("body", -0.045, 0.045, 0.795, 0.835, r, "black", -1)
    zquad("body", -0.03, 0.03, 0.80, 0.83, r - 0.002, "chrome", -1)
    zquad("body", -0.74, -0.46, 0.560, 0.600, r, ART["badge"], -1)
    # Tailpipe: an oval tip on the silencer
    exhaust_pipe(v, zt, x=-0.42, r=0.045)
    ex, ey, ez = -0.42, v["sill"] - 0.03, zt - 0.03
    n = 12
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        ring_pts = [(math.cos(a) * 0.058, math.sin(a) * 0.036) for a in (a0, a1)]
        (x0, y0_), (x1, y1_) = ring_pts
        Q("exhaust", [V(ex + x0, ey + y0_, ez), V(ex + x1, ey + y1_, ez), V(ex + x1, ey + y1_, ez + 0.14), V(ex + x0, ey + y0_, ez + 0.14)], MAT["chrome"], (x0 + x1, y0_ + y1_, 0))
        Q("exhaust", [V(ex, ey, ez + 0.02), V(ex + x0 * 0.9, ey + y0_ * 0.9, ez + 0.02), V(ex + x1 * 0.9, ey + y1_ * 0.9, ez + 0.02), V(ex, ey, ez + 0.02)], MAT["black"], (0, 0, -1))


def under_944(v, B):
    """What shows from underneath: the torque tube, silencer, wishbones and the subframes."""
    box("body", (-0.17, 0.10, B.arches[1] - 0.4), (0.17, 0.165, B.arches[0] + 0.1), "black", skip=("y+",))
    cyl("body", (0, 0.125, 0.4), 2, 0.045, 2.6, 8, "dark_steel", caps=False)
    box("body", (-0.24, 0.085, -1.52), (0.24, 0.17, -1.0), "dark_steel", skip=("y+",))
    box("body", (-0.50, 0.095, -1.80), (-0.34, 0.15, -1.30), "steel", skip=("y+",))
    for sx in (1, -1):
        for z0, z1, z_hub in ((1.52, 1.27, 1.27), (1.02, 1.27, 1.27)):
            rod("body", (sx * 0.28, 0.18, z0), (sx * 0.66, 0.20, z_hub), 0.016, "dark_steel", 5)
        rod("body", (sx * 0.26, 0.19, -0.82), (sx * 0.66, 0.21, -1.13), 0.018, "dark_steel", 5)
        rod("body", (sx * 0.26, 0.19, -1.40), (sx * 0.66, 0.21, -1.13), 0.016, "dark_steel", 5)
        rod("body", (sx * 0.62, 0.30, 1.23), (sx * 0.62, 0.52, 1.23), 0.02, "steel", 5)
        rod("body", (sx * 0.58, 0.30, -1.13), (sx * 0.58, 0.54, -1.13), 0.025, "steel", 5)
    cyl("body", (0, 0.20, 1.0), 0, 0.012, 1.0, 6, "dark_steel", caps=False)


def details_944(v, B):
    """Porsche 944 S2: the one-piece nose, pop-up lamps, flared arches, the wrap-round glass hatch, the tail band."""
    nose_944(v, B)
    pods_944(v, B)
    bonnet_944(v, B)
    flanks_944(v, B)
    roof_944(v, B)
    hatch_944(v, B)
    tail_944(v, B)
    under_944(v, B)


# -- the interior: the post-1985 "oval" dashboard ---------------------------------
CL944 = {"speed": (28.0 / 42, 1 - 7.5 / 15), "rpm": (15.0 / 42, 1 - 7.5 / 15), "fuel": (38.2 / 42, 1 - 10.7 / 15), "temp": (38.2 / 42, 1 - 4.3 / 15)}


def cluster_art(lit):
    """Five round dials, 42 x 15 cm: oil and volts at the left, rev counter, speedometer, then fuel over temperature."""
    face = (40, 26, 12, 255) if lit else (18, 19, 22, 255)
    ink = (255, 196, 100, 255) if lit else (224, 224, 216, 255)
    p = hp(42, 15, (8, 8, 9, 255) if not lit else (20, 12, 6, 255), 8)
    d = p.d

    def dial(cx, cy, r, sweep, labels, minor=0, red=None, text=None):
        circ(d, cx, cy, r + 0.5, fill=(70, 72, 76, 255) if not lit else (60, 40, 18, 255))
        circ(d, cx, cy, r, fill=face)
        n = len(labels)
        a0, a1 = sweep
        for i, lab in enumerate(labels):
            a = math.radians(a0 + (a1 - a0) * i / max(1, n - 1))
            col = (230, 60, 40, 255) if red and i >= red and not lit else ink
            d.line([cx + (r - 1.1) * math.sin(a), cy - (r - 1.1) * math.cos(a), cx + (r - 0.25) * math.sin(a), cy - (r - 0.25) * math.cos(a)], fill=col, width=0.28)
            if lab:
                ptext(p, cx + (r - 2.3) * math.sin(a), cy - (r - 2.3) * math.cos(a), lab, r * 0.2 if r > 5 else r * 0.3, col)
            if minor and i < n - 1:
                for m in range(1, minor + 1):
                    b = a + math.radians((a1 - a0) / (n - 1) * m / (minor + 1))
                    d.line([cx + (r - 0.8) * math.sin(b), cy - (r - 0.8) * math.cos(b), cx + (r - 0.25) * math.sin(b), cy - (r - 0.25) * math.cos(b)], fill=ink, width=0.15)
        if text:
            ptext(p, cx, cy + r * 0.42, text, r * 0.19, ink)

    dial(15.0, 7.5, 6.4, (-135, 135), ["0", "1", "2", "3", "4", "5", "6", "7"], minor=1, red=6)
    ptext(p, 15.0, 11.2, "x1000 min", 1.1, ink)
    ptext(p, 15.0, 4.0, "PORSCHE", 1.15, ink)
    dial(28.0, 7.5, 6.4, (-135, 135), ["0", "", "40", "", "80", "", "120", "", "160", "", "200", "", "240", ""], minor=1)
    ptext(p, 28.0, 4.0, "km/h", 1.1, ink)
    d.rectangle([25.2, 10.4, 30.8, 11.9], fill=(8, 8, 9, 255) if not lit else (20, 12, 6, 255), outline=(90, 92, 96, 255), width=0.2)
    ptext(p, 28.0, 11.2, "128453", 1.2, ink)
    # Oil pressure over volts, fixed needles
    dial(4.4, 4.0, 3.2, (-60, 60), ["0", "", "5"], text=None)
    ptext(p, 4.4, 5.6, "OIL", 0.9, ink)
    d.line([4.4, 4.0, 5.3, 2.6], fill=(240, 96, 30, 255), width=0.3)
    dial(4.4, 11.0, 3.2, (-60, 60), ["8", "12", "16"], text=None)
    ptext(p, 4.4, 12.5, "V", 0.9, ink)
    d.line([4.4, 11.0, 4.0, 8.4], fill=(240, 96, 30, 255), width=0.3)
    # Fuel and temperature
    dial(38.2, 10.7, 3.0, (-60, 60), ["E", "", "F"])
    ptext(p, 38.2, 12.1, "L", 0.9, ink)
    dial(38.2, 4.3, 3.0, (-60, 60), ["C", "", "H"], red=2)
    ptext(p, 38.2, 5.8, "°C", 0.9, ink)
    # Warning lamps along the lower edge
    for i, (x, col) in enumerate(((10.2, (230, 40, 30)), (12.0, (230, 170, 30)), (21.3, (40, 120, 230)), (33.5, (230, 40, 30)), (35.1, (40, 200, 60)), (36.7, (230, 170, 30)))):
        circ(d, x, 14.0, 0.5, fill=col + (255,) if not lit else (70, 40, 16, 255))
    return p.commit()


def stack_art():
    """The centre of the dashboard: vents round the clock, the radio-cassette, the heater panel and the ashtray; 34 x 40 cm."""
    p = hp(34, 40, (32, 33, 36, 255), 6)
    d = p.d
    for x0 in (1.5, 21.5):
        d.rectangle([x0, 1.5, x0 + 11, 7], fill=(10, 10, 11, 255), outline=(60, 62, 66, 255), width=0.3)
        for i in range(5):
            d.line([x0 + 0.6, 2.3 + i * 0.9, x0 + 10.4, 2.3 + i * 0.9], fill=(46, 48, 52, 255), width=0.3)
    circ(d, 17, 4.3, 3.7, fill=(20, 20, 22, 255), outline=(150, 154, 160, 255), width=0.35)
    circ(d, 17, 4.3, 3.2, fill=(236, 236, 228, 255))
    for i in range(12):
        a = i * math.pi / 6
        d.line([17 + 2.7 * math.sin(a), 4.3 - 2.7 * math.cos(a), 17 + 3.1 * math.sin(a), 4.3 - 3.1 * math.cos(a)], fill=(20, 20, 22, 255), width=0.2)
    d.line([17, 4.3, 17, 2.1], fill=(20, 20, 22, 255), width=0.3)
    d.line([17, 4.3, 18.4, 4.9], fill=(20, 20, 22, 255), width=0.25)
    # Radio-cassette
    d.rectangle([2, 9.5, 32, 19.5], fill=(14, 14, 16, 255), outline=(78, 80, 84, 255), width=0.35)
    d.rectangle([9.5, 10.5, 22, 13.2], fill=(40, 78, 52, 255), outline=(90, 92, 96, 255), width=0.25)
    ptext(p, 15.8, 11.9, "FM  98.4", 1.6, (170, 230, 170, 255))
    d.rectangle([9.5, 14.4, 25.5, 16.2], fill=(6, 6, 7, 255), outline=(70, 72, 76, 255), width=0.25)
    for i in range(6):
        d.rectangle([9.5 + i * 2.6, 17.2, 11.6 + i * 2.6, 18.6], fill=(52, 54, 58, 255))
    for x in (5.2, 28.8):
        circ(d, x, 13.2, 2.0, fill=(34, 34, 38, 255), outline=(120, 124, 128, 255), width=0.3)
        d.line([x, 13.2, x, 11.6], fill=(220, 220, 214, 255), width=0.25)
    d.rectangle([26.2, 14.6, 29.8, 16.2], fill=(44, 46, 50, 255))
    # Heater controls: three sliders, a fan switch and the buttons
    d.rectangle([2, 21.5, 32, 33], fill=(20, 20, 22, 255), outline=(70, 72, 76, 255), width=0.35)
    for i, y in enumerate((24.0, 27.0, 30.0)):
        d.rectangle([5, y - 0.35, 24, y + 0.35], fill=(6, 6, 7, 255))
        kx = 8 + i * 5
        d.rectangle([kx, y - 1.0, kx + 2.2, y + 1.0], fill=(190, 192, 188, 255), outline=(40, 40, 44, 255), width=0.2)
        for t in range(6):
            d.line([5 + t * 3.8, y - 1.5, 5 + t * 3.8, y - 1.1], fill=(150, 150, 146, 255), width=0.2)
    ptext(p, 3.5, 23.0, "-", 1.2, (230, 70, 50, 255))
    ptext(p, 25.0, 23.0, "+", 1.2, (80, 120, 230, 255))
    circ(d, 28.2, 25.6, 2.2, fill=(38, 38, 42, 255), outline=(120, 124, 128, 255), width=0.3)
    d.line([28.2, 25.6, 29.3, 24.0], fill=(220, 220, 214, 255), width=0.3)
    for x, col in ((26.0, (60, 62, 66)), (30.0, (226, 160, 30))):
        d.rectangle([x - 1.4, 29.4, x + 1.4, 31.8], fill=col + (255,), outline=(10, 10, 11, 255), width=0.2)
    # Ashtray flap and the lighter
    d.rectangle([2, 34.5, 20, 38.8], fill=(26, 27, 30, 255), outline=(66, 68, 72, 255), width=0.35)
    d.rectangle([8, 35.5, 14, 36.1], fill=(8, 8, 9, 255))
    circ(d, 27, 36.6, 2.1, fill=(18, 18, 20, 255), outline=(150, 154, 160, 255), width=0.35)
    circ(d, 27, 36.6, 1.0, fill=(96, 98, 102, 255))
    return p.commit()


def door_art(fwd_right):
    """A door card seen from inside, 100 x 58 cm: pad, panel with its stitching, armrest, pocket, speaker and carpet."""
    p = hp(100, 58, (36, 37, 40, 255), 4)
    d = p.d
    X = (lambda x: x) if fwd_right else (lambda x: 100 - x)

    def rect(x0, y0, x1, y1, **kw):
        a, b = sorted((X(x0), X(x1)))
        d.rectangle([a, y0, b, y1], **kw)

    _noise(p, (36, 37, 40), 5, 31)
    d = p.d
    rect(0, 0, 99, 9, fill=(24, 24, 26, 255))
    d.line([0, 9.2, 99, 9.2], fill=(58, 60, 64, 255), width=0.5)
    rect(0, 40, 99, 57, fill=(36, 36, 38, 255))
    for y in (11.5, 38.5):
        d.line([2, y, 97, y], fill=(78, 78, 80, 255), width=0.25)
    rect(2, 11.5, 2.4, 38.5, fill=(78, 78, 80, 255))
    rect(97.6, 11.5, 98, 38.5, fill=(78, 78, 80, 255))
    # Carpet along the foot of the card
    cp = hp(100, 12, (44, 44, 48, 255), 4)
    _noise(cp, (44, 44, 48), 9, 17)
    p.img.paste(cp.img, (0, int(46 * p.k)))
    d.line([0, 46, 99, 46], fill=(14, 14, 16, 255), width=0.5)
    # Speaker grille low at the front
    sx_ = X(84)
    circ(d, sx_, 51.5, 6.2, fill=(16, 16, 18, 255), outline=(60, 62, 66, 255), width=0.4)
    for i in range(-5, 6):
        d.line([sx_ - 5, 51.5 + i * 1.0, sx_ + 5, 51.5 + i * 1.0], fill=(40, 40, 44, 255), width=0.25)
    # Lock button and the release lever on the pad
    circ(d, X(12), 5, 0.8, fill=(190, 30, 24, 255))
    rect(52, 12.5, 68, 15.5, fill=(18, 18, 20, 255), outline=(110, 112, 116, 255), width=0.3)
    # Pocket and its elastic
    rect(24, 40.5, 78, 45.5, fill=(18, 18, 20, 255))
    # Armrest shadows and the pull-handle recess
    rect(14, 30.5, 76, 38.2, fill=(26, 26, 28, 255))
    rect(26, 31.5, 52, 34.8, fill=(8, 8, 9, 255), outline=(70, 72, 76, 255), width=0.3)
    ptext(p, X(48), 54.5, "PORSCHE", 2.2, (150, 150, 146, 255))
    return p.commit()


def seat_art():
    """Pinstriped cloth between leatherette bolsters, for the back, the cushion and the integrated head restraint."""
    def cloth_fill(p, box):
        x0, y0, x1, y1 = box
        d = p.d
        d.rectangle([x0, y0, x1, y1], fill=(46, 48, 56, 255))
        for x in np.arange(x0 + 0.8, x1, 1.6):
            d.line([x, y0, x, y1], fill=(70, 72, 82, 255), width=0.22)
        for x in np.arange(x0 + 0.8, x1, 6.4):
            d.line([x, y0, x, y1], fill=(150, 150, 154, 255), width=0.28)

    def leather(p, w, h):
        _noise(p, (30, 30, 32), 4, 23)

    back = hp(52, 62, (30, 30, 32, 255), 4)
    _noise(back, (30, 30, 32), 4, 23)
    cloth_fill(back, (11, 6, 41, 46))
    for x in (11, 41):
        back.d.line([x, 6, x, 46], fill=(70, 70, 74, 255), width=0.3)
    back.d.rectangle([11, 46, 41, 61], fill=(30, 30, 32, 255))
    for x in (6, 46):
        back.d.line([x, 3, x, 60], fill=(76, 76, 80, 255), width=0.25)
    ART["seat_back"] = back.commit()
    cush = hp(52, 50, (30, 30, 32, 255), 4)
    _noise(cush, (30, 30, 32), 4, 24)
    cloth_fill(cush, (11, 4, 41, 46))
    for x in (11, 41):
        cush.d.line([x, 4, x, 46], fill=(70, 70, 74, 255), width=0.3)
    ART["seat_cush"] = cush.commit()
    head = hp(26, 20, (30, 30, 32, 255), 6)
    _noise(head, (30, 30, 32), 4, 25)
    cloth_fill(head, (4, 3, 22, 17))
    ptext(head, 13, 10, "porsche", 3.0, (150, 150, 154, 255))
    ART["seat_head"] = head.commit()
    rs = hp(38, 30, (30, 30, 32, 255), 5)
    _noise(rs, (30, 30, 32), 4, 26)
    cloth_fill(rs, (5, 3, 33, 27))
    ART["seat_rear"] = rs.commit()


def art_944_interior(v):
    A = ART
    seat_art()
    A["cluster"] = cluster_art(False)
    A["cluster_lit"] = cluster_art(True)
    A["stack"] = stack_art()
    A["door_l"] = door_art(True)
    A["door_r"] = door_art(False)
    t = hp(32, 32, (34, 35, 38, 255), 5)
    _noise(t, (36, 36, 39), 4, 41)
    A["dash"] = t.commit()
    t = hp(32, 32, (40, 40, 44, 255), 4)
    _noise(t, (42, 42, 46), 8, 42)
    A["carpet"] = t.commit()
    t = hp(32, 32, (96, 94, 90, 255), 3)
    _noise(t, (104, 102, 96), 6, 43)
    A["headliner"] = t.commit()
    t = hp(40, 56, (22, 22, 24, 255), 4)
    _noise(t, (26, 26, 28), 5, 44)
    t.d.rectangle([1, 1, 38, 54], outline=(70, 70, 74, 255), width=0.5)
    t.d.rectangle([3, 3, 36, 52], outline=(40, 40, 44, 255), width=0.3)
    ptext(t, 20, 46, "PORSCHE", 3.0, (150, 150, 146, 255))
    A["mat"] = t.commit()
    t = hp(8, 10, (22, 22, 24, 255), 8)
    for y in np.arange(1.0, 10, 1.4):
        t.d.rectangle([0.8, y, 7.2, y + 0.6], fill=(52, 52, 56, 255))
    t.d.rectangle([0, 0, 7, 9], outline=(110, 112, 116, 255), width=0.35)
    A["pedal"] = t.commit()
    t = hp(10, 10, (0, 0, 0, 0), 12)
    circ(t.d, 5, 5, 4.8, fill=(16, 16, 18, 255), outline=(150, 154, 160, 255), width=0.25)
    pts = {"1": (2.7, 2.4), "2": (2.7, 7.6), "3": (5.0, 2.4), "4": (5.0, 7.6), "5": (7.3, 2.4), "R": (7.3, 7.6)}
    t.d.line([2.7, 2.4, 2.7, 7.6], fill=(220, 220, 214, 255), width=0.3)
    t.d.line([2.7, 5.0, 7.3, 5.0], fill=(220, 220, 214, 255), width=0.3)
    t.d.line([5.0, 2.4, 5.0, 7.6], fill=(220, 220, 214, 255), width=0.3)
    t.d.line([7.3, 2.4, 7.3, 7.6], fill=(220, 220, 214, 255), width=0.3)
    for k, (x, y) in pts.items():
        ptext(t, x, y + (-1.1 if y < 5 else 1.1), k, 1.2, (240, 240, 236, 255))
    A["pattern"] = t.commit()
    t = hp(14, 14, (14, 14, 16, 255), 8)
    crest_art(t, 7, 7, 7.2)
    A["horn"] = t.commit()
    t = hp(14, 8, (22, 22, 24, 255), 8)
    for x in (2.4, 5.0):
        t.d.rectangle([x, 1.0, x + 1.6, 7.0], fill=(40, 42, 46, 255), outline=(90, 92, 96, 255), width=0.2)
        t.d.rectangle([x + 0.2, 1.2, x + 1.4, 3.0], fill=(70, 72, 76, 255))
    circ(t.d, 10.4, 4.0, 1.8, fill=(30, 30, 34, 255), outline=(100, 102, 106, 255), width=0.25)
    circ(t.d, 10.4, 4.0, 0.5, fill=(180, 182, 186, 255))
    A["switches"] = t.commit()
    t = hp(14, 8, (22, 22, 24, 255), 8)
    for x in (2.2, 4.6):
        t.d.rectangle([x, 1.3, x + 1.8, 6.7], fill=(38, 40, 44, 255), outline=(90, 92, 96, 255), width=0.2)
    t.d.line([3.1, 4, 3.1, 2], fill=(210, 210, 206, 255), width=0.2)
    t.d.line([5.5, 4, 5.5, 2], fill=(210, 210, 206, 255), width=0.2)
    A["winsw"] = t.commit()
    t = hp(22, 14, (22, 23, 26, 255), 6)
    circ(t.d, 5.0, 7, 3.5, fill=(34, 34, 38, 255), outline=(120, 124, 128, 255), width=0.3)
    t.d.line([5.0, 7, 5.0, 4.0], fill=(230, 230, 224, 255), width=0.3)
    for x, y in ((11, 3.5), (11, 7), (11, 10.5)):
        t.d.rectangle([x, y - 1.2, x + 3, y + 1.2], fill=(44, 46, 50, 255), outline=(90, 92, 96, 255), width=0.2)
    circ(t.d, 18, 4.2, 1.7, fill=(30, 30, 34, 255), outline=(110, 112, 116, 255), width=0.25)
    circ(t.d, 18, 9.8, 1.7, fill=(30, 30, 34, 255), outline=(110, 112, 116, 255), width=0.25)
    A["lights"] = t.commit()
    t = hp(42, 18, (24, 25, 28, 255), 6)
    _noise(t, (26, 26, 29), 4, 45)
    t.d.rectangle([0.5, 0.5, 40.5, 16.5], outline=(54, 56, 60, 255), width=0.4)
    t.d.rectangle([17, 2.5, 25, 4.2], fill=(10, 10, 11, 255), outline=(70, 72, 76, 255), width=0.25)
    circ(t.d, 21, 3.4, 0.5, fill=(150, 154, 160, 255))
    ptext(t, 21, 11.5, "944 S2", 3.6, (110, 110, 106, 255))
    A["glove"] = t.commit()
    t = hp(110, 6, (28, 29, 32, 255), 5)
    for x in np.arange(1, 108, 2.2):
        t.d.rectangle([x, 1.0, x + 1.0, 5.0], fill=(8, 8, 9, 255))
    A["defrost"] = t.commit()
    t = hp(8, 5, (14, 14, 16, 255), 8)
    for i in range(4):
        t.d.line([0.6, 1.0 + i * 1.0, 7.4, 1.0 + i * 1.0], fill=(48, 50, 54, 255), width=0.3)
    A["sidevent"] = t.commit()
    t = hp(16, 10, (20, 21, 24, 255), 8)
    for i in range(3):
        t.d.rectangle([0.8 + i * 4.9, 1.5, 4.9 + i * 4.9, 9], fill=(52, 50, 48, 255), outline=(90, 88, 84, 255), width=0.25)
        circ(t.d, 2.0 + i * 4.9, 4.0, 0.8, fill=(18, 18, 20, 255))
        circ(t.d, 3.8 + i * 4.9, 4.0, 0.8, fill=(18, 18, 20, 255))
    A["tapes"] = t.commit()
    t = hp(50, 7, (170, 174, 180, 255), 6)
    t.d.rectangle([0, 0, 49, 6], outline=(96, 100, 106, 255), width=0.4)
    for x in np.arange(2, 48, 1.2):
        t.d.line([x, 1.0, x + 0.4, 6], fill=(150, 154, 160, 255), width=0.15)
    ptext(t, 25, 3.4, "PORSCHE", 3.3, (30, 30, 34, 255))
    A["tread"] = t.commit()
    t = hp(60, 40, (46, 46, 50, 255), 4)
    _noise(t, (50, 50, 54), 5, 46)
    t.d.rectangle([0, 0, 59, 3], fill=(24, 24, 26, 255))
    for x in (12, 48):
        t.d.rectangle([x - 1.2, 4, x + 1.2, 39], fill=(26, 26, 28, 255))
    A["cover"] = t.commit()
    t = hp(30, 12, (36, 37, 40, 255), 5)
    _noise(t, (38, 38, 42), 5, 47)
    circ(t.d, 7, 6, 4.2, fill=(14, 14, 16, 255), outline=(70, 72, 76, 255), width=0.3)
    for i in range(-3, 4):
        t.d.line([7 - 3.6, 6 + i, 7 + 3.6, 6 + i], fill=(36, 36, 40, 255), width=0.25)
    t.d.rectangle([17, 3, 28, 4.6], fill=(14, 14, 16, 255))
    A["quarter"] = t.commit()


def flat(part, x0, x1, z0, z1, y, panel, out=(0, 1, 0)):
    """A horizontal textured quad that reads the right way up for someone sitting behind it."""
    Q(part, [V(x1, y, z0), V(x0, y, z0), V(x0, y, z1), V(x1, y, z1)], panel.corners(), out)


def wall_z(part, x0, x1, y0, y1, z, panel):
    """A vertical quad facing back towards the driver."""
    Q(part, [V(x1, y0, z), V(x0, y0, z), V(x0, y1, z), V(x1, y1, z)], panel.corners() if isinstance(panel, Panel) else MAT[panel], (0, 0, -1))


def slab(part, a, b, hw, thick, mat, front=None):
    """sbox with a textured front: the face towards +z of a slab leaning back from a (low) to b (high)."""
    a, b = V(*a), V(*b)
    along = b - a
    side = np.cross(V(1, 0, 0), along)
    side = side / np.linalg.norm(side) * thick / 2
    ring_ = [a - side, a + side, b + side, b - side]
    for sx_ in (-1, 1):
        face(part, [r + V(sx_ * hw, 0, 0) for r in ring_], mat, (sx_, 0, 0))
    for i in range(4):
        r0, r1 = ring_[i], ring_[(i + 1) % 4]
        mid = (r0 + r1) / 2 - (a + b) / 2
        pts = [r0 + V(hw, 0, 0), r0 + V(-hw, 0, 0), r1 + V(-hw, 0, 0), r1 + V(hw, 0, 0)]
        if i == 1 and front is not None:
            # Seen from the front, the left-hand side of the picture is towards -x
            Q(part, [r0 + V(-hw, 0, 0), r0 + V(hw, 0, 0), r1 + V(hw, 0, 0), r1 + V(-hw, 0, 0)], front.corners(), mid)
        else:
            face(part, pts, mat, mid)


def seat_944(i, x, cushion, z, floor):
    """Sport seat: high back with the head restraint built in, side bolsters, patterned cloth between leatherette."""
    hw = 0.26
    outer = 1 if x >= 0 else -1
    lea = "leather9"
    # Cushion with raised bolsters and its cloth insert
    box("body", (x - hw, floor + 0.03, z - 0.24), (x + hw, cushion - 0.015, z + 0.27), lea, skip=("y+",))
    flat("body", x - hw + 0.07, x + hw - 0.07, z - 0.22, z + 0.26, cushion, ART["seat_cush"])
    for sd in (1, -1):
        xa, xb = sorted((x + sd * (hw - 0.07), x + sd * hw))
        box("body", (xa, cushion - 0.015, z - 0.22), (xb, cushion + 0.04, z + 0.25), lea)
    box("body", (x - hw + 0.07, cushion - 0.02, z + 0.26), (x + hw - 0.07, cushion + 0.012, z + 0.285), lea)
    for rx in (x - 0.15, x + 0.15):
        box("body", (rx - 0.012, floor, z - 0.30), (rx + 0.012, floor + 0.03, z + 0.22), "steel")
    # Back, bolster wings and integrated head restraint
    slab("body", (x, cushion - 0.02, z - 0.22), (x, cushion + 0.60, z - 0.37), hw, 0.09, lea, ART["seat_back"])
    for sd in (1, -1):
        slab("body", (x + sd * (hw - 0.032), cushion + 0.04, z - 0.20), (x + sd * (hw - 0.032), cushion + 0.52, z - 0.325), 0.032, 0.15, lea)
    slab("body", (x, cushion + 0.58, z - 0.365), (x, cushion + 0.82, z - 0.40), 0.135, 0.09, lea, ART["seat_head"])
    # Recline knob and the fore-aft lever
    cyl("body", (x + outer * (hw + 0.012), cushion + 0.04, z - 0.18), 0, 0.032, 0.024, 10, "black")
    cyl("body", (x + outer * (hw + 0.026), cushion + 0.04, z - 0.18), 0, 0.012, 0.004, 8, "chrome")
    rod("body", (x - outer * 0.10, floor + 0.015, z + 0.20), (x - outer * 0.10, floor + 0.015, z + 0.34), 0.008, "chrome", 5)
    # Belt as worn: shoulder strap from the pillar across to the buckle, and the lap strap
    a = V(x + outer * (hw + 0.03), cushion + 0.60, z - 0.30)
    b = V(x - outer * (hw - 0.02), cushion + 0.06, z - 0.02)
    for p0, p1 in ((a, b), (V(x + outer * (hw - 0.01), cushion + 0.07, z - 0.05), b)):
        Q("belt_worn_%d" % i, [p0 + V(0, 0, 0.09), p0 + V(0, 0, 0.14), p1 + V(0, 0, 0.14 + 0.05), p1 + V(0, 0, 0.09 + 0.05)], MAT["black"])
    # Buckle stalk by the tunnel
    box("body", (x - outer * (hw - 0.01) - 0.012, cushion - 0.01, z - 0.10), (x - outer * (hw - 0.01) + 0.012, cushion + 0.07, z - 0.07), "black")


def steering_944(rim=0.185):
    """Three-spoke leather wheel in its own plane, with the crest on the padded centre."""
    n = 22
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        sec = [(math.cos(k * math.pi / 3) * 0.0175, math.sin(k * math.pi / 3) * 0.0175) for k in range(7)]
        for (dr0, dz0), (dr1, dz1) in zip(sec, sec[1:]):
            r0, r1 = rim + dr0, rim + dr1
            Q("steering", [V(r0 * math.cos(a0), r0 * math.sin(a0), dz0), V(r0 * math.cos(a1), r0 * math.sin(a1), dz0),
                           V(r1 * math.cos(a1), r1 * math.sin(a1), dz1), V(r1 * math.cos(a0), r1 * math.sin(a0), dz1)], MAT["black"], V(math.cos((a0 + a1) / 2) * (dr0 + dr1), math.sin((a0 + a1) / 2) * (dr0 + dr1), dz0 + dz1))
    for ang, w1, w0 in ((-14, 0.020, 0.036), (194, 0.020, 0.036), (-90, 0.022, 0.044)):
        a = math.radians(ang)
        ux, uy = math.cos(a), math.sin(a)
        px, py = -uy, ux
        p0, p1 = V(ux * 0.04, uy * 0.04, 0), V(ux * (rim - 0.012), uy * (rim - 0.012), 0)
        pts = [p0 + V(px, py, 0) * w0, p0 - V(px, py, 0) * w0, p1 - V(px, py, 0) * w1, p1 + V(px, py, 0) * w1]
        for zc, o in ((-0.011, -1), (0.011, 1)):
            Q("steering", [q + V(0, 0, zc) for q in pts], MAT["black"], (0, 0, o))
        for k in range(4):
            q0, q1 = pts[k], pts[(k + 1) % 4]
            Q("steering", [q0 + V(0, 0, -0.011), q1 + V(0, 0, -0.011), q1 + V(0, 0, 0.011), q0 + V(0, 0, 0.011)], MAT["black"], V(*(q0 + q1)[:2], 0) / 2 - (p0 + p1) / 2)
    box("steering", (-0.062, -0.052, -0.030), (0.062, 0.050, 0.02), "black", skip=("z-",))
    box("steering", (-0.066, -0.056, 0.012), (0.066, 0.054, 0.020), "black")
    r_ = 0.050
    Q("steering", [V(r_ * 1.2, -r_, -0.0305), V(-r_ * 1.2, -r_, -0.0305), V(-r_ * 1.2, r_, -0.0305), V(r_ * 1.2, r_, -0.0305)], ART["horn"].corners(), (0, 0, -1))


def pedals_944(v, sx, floor, z_cowl, pedal=None):
    pedal = pedal or ART["pedal"]
    py = floor + 0.42
    for name, dx in (("clutch", 0.14), ("brake", 0.02)):
        ANCH["pedal_%s_pivot" % name] = (sx + dx, py, z_cowl - 0.12)
        box("pedal_" + name, (-0.008, -0.30, -0.008), (0.008, 0, 0.008), "dark_steel")
        box("pedal_" + name, (-0.05 if name == "clutch" else -0.045, -0.345, -0.022), (0.05 if name == "clutch" else 0.045, -0.265, -0.004), "rubber", mats={"z-": pedal})
    ANCH["pedal_throttle_pivot"] = (sx - 0.12, floor + 0.02, z_cowl - 0.10)
    box("pedal_throttle", (-0.03, 0, -0.014), (0.03, 0.21, 0.0), "rubber", mats={"z-": pedal})
    box("pedal_throttle", (-0.012, -0.02, -0.004), (0.012, 0.0, 0.01), "steel")
    # Dead pedal for the left foot
    sbox("body", (sx + 0.28, floor + 0.01, z_cowl - 0.20), (sx + 0.28, floor + 0.15, z_cowl - 0.08), 0.085, 0.016, "dark_steel")
    sbox("body", (sx + 0.28, floor + 0.012, z_cowl - 0.195), (sx + 0.28, floor + 0.148, z_cowl - 0.0865), 0.075, 0.019, "rubber")


def cluster_944(c, tilt_deg=12.0, panels=None, table=None, hw=0.21, hh=0.075, hub=None, needle=None):
    panels = panels or (ART["cluster"], ART["cluster_lit"])
    table = table or CL944
    hub = hub or ART["horn"]
    tilt = math.radians(tilt_deg)
    up = V(0, math.cos(tilt), math.sin(tilt))
    facing = V(0, math.sin(tilt), -math.cos(tilt))
    quad = [c + V(hw, 0, 0) - up * hh, c - V(hw, 0, 0) - up * hh, c - V(hw, 0, 0) + up * hh, c + V(hw, 0, 0) + up * hh]
    Q("body", quad, [panels[0].uv(0, 0), panels[0].uv(1, 0), panels[0].uv(1, 1), panels[0].uv(0, 1)], facing)
    Q("lt_dash", [p + facing * 0.002 for p in quad], [panels[1].uv(0, 0), panels[1].uv(1, 0), panels[1].uv(1, 1), panels[1].uv(0, 1)], facing)
    for key, (a, b) in table.items():
        ANCH["dial_" + key] = tuple(c + V(hw - 2 * hw * a, 0, 0) + up * (2 * hh * b - hh) + facing * 0.005)
        length = 0.057 if key in ("speed", "rpm") else 0.026
        w = 0.0035 if key in ("speed", "rpm") else 0.0022
        if needle and key in needle:
            length, w = needle[key]
        Q("needle_" + key, [V(-w, -0.012, 0), V(w, -0.012, 0), V(w * 0.35, length, 0), V(-w * 0.35, length, 0)], MAT["needle"], (0, 0, -1))
        disc("needle_" + key, (0, 0, -0.001), 2, w * 2.4, hub, -1, 8)
    ANCH["dial_tilt"] = tilt_deg
    # Bezel round the instruments
    for dx, dy, w_, h_ in ((0, hh + 0.008, hw + 0.012, 0.008), (0, -hh - 0.008, hw + 0.012, 0.008), (hw + 0.008, 0, 0.008, hh), (-hw - 0.008, 0, 0.008, hh)):
        pts = [c + V(dx + w_, 0, 0) + up * (dy - h_), c + V(dx - w_, 0, 0) + up * (dy - h_), c + V(dx - w_, 0, 0) + up * (dy + h_), c + V(dx + w_, 0, 0) + up * (dy + h_)]
        Q("body", pts, MAT["black"], facing)


Z_DASH = 0.26   # the face of the dashboard; the wheel, tilted forward at its top, stays behind it


def dash_944(v, B, sx, belt_y):
    """The dashboard: a height field with the instrument hood over the driver, the face with its modules below."""
    ZR = [0.535, 0.49, 0.45, 0.40, 0.35, 0.30, Z_DASH]
    BASE = [0.848, 0.842, 0.832, 0.820, 0.806, 0.790, 0.770]
    HOOD = [0.850, 0.905, 0.958, 0.992, 1.002, 1.002, 0.992]
    edge = lambda z: B.skin(z, 0.80) - 0.045
    bump = lambda x: min(1.0, max(0.0, (0.34 - abs(x - sx)) / 0.09))
    fs = [-1, -0.82, -0.64, -0.46, -0.30, -0.15, 0, 0.15, 0.30, 0.46, 0.64, 0.82, 1]

    def top(f, j):
        z = ZR[j]
        x = f * edge(z)
        b = bump(x)
        return V(x, BASE[j] + b * (HOOD[j] - BASE[j]), z)

    # Finer columns on the hood's flanks
    fcols = sorted(set(fs) | {round((sx + d) / 0.80, 3) for d in (-0.345, -0.30, -0.26, -0.22, 0.22, 0.26, 0.30, 0.345)})
    for j in range(len(ZR) - 1):
        for a in range(len(fcols) - 1):
            pts = [top(fcols[a], j), top(fcols[a + 1], j), top(fcols[a + 1], j + 1), top(fcols[a], j + 1)]
            Q("body", pts, ART["dash"].corners(), (0, 1, 0))
    # Defroster grille and the speaker at the foot of the screen
    flat("body", -0.62, 0.62, 0.45, 0.535, 0.856, ART["defrost"])
    # Hood lip, and the face of the dash below it
    z_f = Z_DASH
    for a in range(len(fcols) - 1):
        p0, p1 = top(fcols[a], 6), top(fcols[a + 1], 6)
        low = lambda x: BASE[6] + (0.955 - BASE[6]) * bump(x)
        Q("body", [p0, p1, V(p1[0], low(p1[0]), z_f - 0.004), V(p0[0], low(p0[0]), z_f - 0.004)], MAT["plastic"], (0, 0, -1))
    xe = edge(z_f)
    Q("body", [V(xe, 0.455, z_f - 0.004), V(-xe, 0.455, z_f - 0.004), V(-xe, BASE[6], z_f - 0.004), V(xe, BASE[6], z_f - 0.004)], ART["dash"].corners(), (0, 0, -1))
    # Opening under the hood behind the instruments and the lip's underside
    for sd in (1, -1):
        xa = sx + sd * 0.235
        Q("body", [V(xa, BASE[6], z_f + 0.02), V(xa, 0.93, z_f + 0.02), V(xa, 0.96, z_f + 0.06), V(xa, BASE[4], z_f + 0.12)], MAT["black"], (-sd, 0, 0))
    Q("body", [V(sx + 0.235, 0.955, z_f + 0.002), V(sx - 0.235, 0.955, z_f + 0.002), V(sx - 0.235, 0.955, z_f + 0.09), V(sx + 0.235, 0.955, z_f + 0.09)], MAT["black"], (0, -1, 0))
    # Face modules: light switches left of the wheel, glovebox on the passenger's side, side vents at both ends
    wall_z("body", sx + 0.215, min(xe - 0.02, sx + 0.38), 0.575, 0.715, z_f - 0.006, ART["lights"])
    wall_z("body", -0.66, -0.24, 0.52, 0.74, z_f - 0.006, ART["glove"])
    for sd in (1, -1):
        wall_z("body", sd * (xe - 0.115), sd * (xe - 0.01), 0.735, 0.763, z_f - 0.006, ART["sidevent"])
    # Centre stack: a module standing out of the dash with its own face
    zs_ = z_f - 0.045
    box("body", (-0.17, 0.455, zs_), (0.17, 0.80, z_f), "plastic", skip=("z-", "z+"))
    wall_z("body", -0.17, 0.17, 0.455, 0.80, zs_, ART["stack"])
    # Knee bolster: under-dash panel and the bulkhead behind it
    z_cowl = v["roof"][0][0]
    Q("body", [V(xe, 0.455, z_f - 0.004), V(-xe, 0.455, z_f - 0.004), V(-xe, 0.455, z_cowl - 0.03), V(xe, 0.455, z_cowl - 0.03)], MAT["black"], (0, -1, 0))
    wall_z("body", -xe, xe, v["sill"] + 0.05, 0.455, z_cowl - 0.03, "well")
    # Hood release and fuse cover on the left, low
    box("body", (sx + 0.36, 0.40, z_f + 0.02), (sx + 0.46, 0.44, z_f + 0.10), "black")
    return xe


def interior_944(v, B):
    W, sill = v["W"], v["sill"]
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    belt_y = ip(z_cowl, v["belt"])
    floor = v.get("floor", sill + 0.05)
    seats = v["seats"]
    sx, scush, sz = seats[0]
    iw = lambda z, y=0.30: B.skin(z, y) - 0.03
    zb_end = z_base + 0.02

    # Floor: carpet with the tunnel, wells for the rear wheels, a raised luggage floor behind the seats
    zc = [0.52, 0.30, 0.0, -0.42, -0.74, -0.90]
    for za, zb in zip(zc, zc[1:]):
        Q("body", [V(-iw(za), floor, za), V(iw(za), floor, za), V(iw(zb), floor, zb), V(-iw(zb), floor, zb)], ART["carpet"].corners(), (0, 1, 0))
    wells = [a for a in B.arches if a < 0]
    ra = B.Ra
    z_lf0, z_lf1 = -0.90, z_base - 0.0
    luggage_y = floor + 0.12
    # Rear wheel tubs: carpeted inner walls and shelves
    tub = lambda z: B.ring(z)[0][0] - WELL + 0.0
    zt0, zt1 = wells[0] + ra, wells[0] - ra
    cuts = sorted({zt0, zt1} | {z for z in B.zs if zt1 < z < zt0}, reverse=True)
    for sd in (1, -1):
        for za, zb in zip(cuts, cuts[1:]):
            ya, yb = B.bottom(za), B.bottom(zb)
            xa_, xb_ = sd * tub(za), sd * tub(zb)
            Q("body", [V(xa_, floor, za), V(xb_, floor, zb), V(xb_, yb, zb), V(xa_, ya, za)], ART["carpet"].corners(), (-sd, 0, 0))
            Q("body", [V(xa_, ya, za), V(xb_, yb, zb), V(sd * iw(zb, yb), yb, zb), V(sd * iw(za, ya), ya, za)], ART["carpet"].corners(), (0, 1, 0))
    # Floor between the tubs steps up to the luggage floor
    xt = tub(wells[0])
    for za, zb in ((-0.90, -0.95), ):
        Q("body", [V(-xt, floor, za), V(xt, floor, za), V(xt, luggage_y, zb), V(-xt, luggage_y, zb)], ART["carpet"].corners(), (0, 0.5, 1))
    Q("body", [V(-xt, luggage_y, -0.95), V(xt, luggage_y, -0.95), V(xt, luggage_y, zb_end), V(-xt, luggage_y, zb_end)], ART["carpet"].corners(), (0, 1, 0))
    # Behind the tubs the floor widens again
    zr0 = wells[0] - ra
    if zr0 > zb_end:
        Q("body", [V(-iw(zr0, luggage_y), luggage_y, zr0), V(iw(zr0, luggage_y), luggage_y, zr0), V(iw(zb_end, luggage_y), luggage_y, zb_end), V(-iw(zb_end, luggage_y), luggage_y, zb_end)], ART["carpet"].corners(), (0, 1, 0))
    # Bulkhead at the foot of the hatch glass and the quarter trims
    by_ = ip(zb_end, v["belt"]) - 0.01
    Q("body", [V(iw(zb_end, luggage_y), luggage_y, zb_end), V(-iw(zb_end, luggage_y), luggage_y, zb_end), V(-iw(zb_end, by_), by_, zb_end), V(iw(zb_end, by_), by_, zb_end)], MAT["trim"], (0, 0, 1))
    d0, d1 = v["doors"]
    zq = sorted({d1 - 0.02, zb_end} | {z for z in B.zs if zb_end < z < d1 - 0.02}, reverse=True)
    for sd in (1, -1):
        for za, zb in zip(zq, zq[1:]):
            ya, yb = max(B.bottom(za), luggage_y) + (0.0), max(B.bottom(zb), luggage_y)
            Q("body", [V(sd * iw(za, ya), ya, za), V(sd * iw(zb, yb), yb, zb), V(sd * iw(zb, by_), ip(zb, v["belt"]) - 0.02, zb), V(sd * iw(za, by_), ip(za, v["belt"]) - 0.02, za)],
              MAT["trim"], (-sd, 0, 0))
        # Speaker and ashtray set into the trim behind each seat
        zm = -0.88
        xq = iw(zm, 0.62)
        yq0 = 0.52
        pts = [V(sd * xq, yq0, zm + 0.12), V(sd * xq, yq0, zm - 0.12), V(sd * xq, yq0 + 0.11, zm - 0.12), V(sd * xq, yq0 + 0.11, zm + 0.12)]
        Q("body", pts, ART["quarter"].corners() if sd > 0 else [ART["quarter"].corners()[k] for k in (1, 0, 3, 2)], (-sd, 0, 0))
    # Sill treads
    for sd in (1, -1):
        xi = iw(0.0, floor)
        zf_, zr_ = d0 - 0.06, d1 + 0.02
        quad = [V(sd * xi, floor + 0.004, zf_), V(sd * xi, floor + 0.004, zr_), V(sd * (xi - 0.095), floor + 0.004, zr_), V(sd * (xi - 0.095), floor + 0.004, zf_)]
        tc = ART["tread"].corners()
        Q("body", quad if sd > 0 else [quad[1], quad[0], quad[3], quad[2]], tc, (0, 1, 0))
    # Floor mats
    flat("body", sx - 0.20, sx + 0.20, -0.06, 0.48, floor + 0.004, ART["mat"])
    flat("body", -sx - 0.20, -sx + 0.20, -0.06, 0.48, floor + 0.004, ART["mat"])

    # Dashboard
    xe = dash_944(v, B, sx, belt_y)
    cluster_944(V(sx, 0.875, Z_DASH + 0.04))

    # Steering wheel and column
    steering_944(v.get("wheel_rim", 0.185))
    steer = V(sx, scush + 0.47, sz + 0.60)
    ANCH["steering"] = tuple(steer)
    ANCH["steering_tilt"] = v.get("steer_tilt", 22.0)
    rod("body", steer + V(0, -0.055, 0.075), (sx, 0.70, 0.36), 0.043, "plastic", 10)
    rod("body", (sx, 0.69, 0.34), (sx, 0.66, 0.45), 0.052, "black", 10)
    for sd, yy in ((1, 0.80), (-1, 0.775)):
        rod("body", (sx + sd * 0.045, yy - 0.04, 0.215), (sx + sd * 0.15, yy - 0.032, 0.185), 0.0085, "black", 6)
        cyl("body", (sx + sd * 0.155, yy - 0.032, 0.183), 0, 0.012, 0.016, 8, "black")
    cyl("body", (sx - 0.052, 0.705, 0.26), 0, 0.016, 0.018, 8, "chrome")
    cyl("body", (sx - 0.062, 0.705, 0.26), 0, 0.008, 0.006, 6, "black")

    # Pedals and the footwell
    pedals_944(v, sx, floor, z_cowl)

    # Tunnel, console, gear lever, handbrake
    tx = 0.095
    ANCH["gear_pivot"] = (0.0, floor + 0.12, sz + 0.34)
    ANCH["gear_len"] = v.get("lever_len", 0.24)
    ANCH["gear_pattern"] = (0.045, 0.05, 0.0)
    ANCH["handbrake_pivot"] = (0.05, floor + 0.13, sz - 0.25)
    ty = floor + 0.125
    z_t0, z_t1 = Z_DASH - 0.07, -0.82
    for sd in (1, -1):
        Q("body", [V(sd * tx, floor, z_t0), V(sd * tx, floor, z_t1), V(sd * tx, ty, z_t1), V(sd * tx, ty, z_t0)], ART["carpet"].corners(), (sd, 0, 0))
    Q("body", [V(-tx, ty, z_t0), V(tx, ty, z_t0), V(tx, ty, z_t1), V(-tx, ty, z_t1)], MAT["plastic"], (0, 1, 0))
    Q("body", [V(tx, ty, z_t1), V(-tx, ty, z_t1), V(-tx, floor, z_t1), V(tx, floor, z_t1)], ART["carpet"].corners(), (0, 0, -1))
    # The front of the console climbs to the centre stack
    for sd in (1, -1):
        Q("body", [V(sd * tx, ty, z_t0), V(sd * 0.17, 0.455, Z_DASH - 0.045), V(sd * 0.17, 0.455, Z_DASH), V(sd * tx, floor, Z_DASH)], MAT["plastic"], (sd, 0, 0))
    Q("body", [V(tx, ty, z_t0), V(-tx, ty, z_t0), V(-0.17, 0.455, Z_DASH - 0.045), V(0.17, 0.455, Z_DASH - 0.045)], MAT["plastic"], (0, 0.5, -1))
    # Gaiter, collar and the shift pattern on the knob
    gp = ANCH["gear_pivot"]
    cyl("body", (gp[0], gp[1] + 0.003, gp[2]), 1, 0.09, 0.006, 14, "chrome")
    cyl("body", (gp[0], gp[1] + 0.035, gp[2]), 1, 0.075, 0.07, 12, "black", r1=0.042)
    for k in range(3):
        cyl("body", (gp[0], gp[1] + 0.012 + k * 0.022, gp[2]), 1, 0.07 - 0.012 * k, 0.003, 12, "seam", caps=False)
    L = ANCH["gear_len"]
    cyl("gear_lever", (0, (L - 0.03) / 2, 0), 1, 0.008, L - 0.03, 6, "chrome", caps=False)
    cyl("gear_lever", (0, L - 0.045, 0), 1, 0.020, 0.03, 10, "black", r1=0.029)
    cyl("gear_lever", (0, L - 0.02, 0), 1, 0.029, 0.022, 10, "black", r1=0.026)
    Q("gear_lever", [V(0.026, L - 0.0085, -0.026), V(-0.026, L - 0.0085, -0.026), V(-0.026, L - 0.0085, 0.026), V(0.026, L - 0.0085, 0.026)], ART["pattern"].corners(), (0, 1, 0))
    # Switches behind the lever, oddments tray, armrest lid
    flat("body", -0.065, 0.065, -0.265, -0.18, ty + 0.002, ART["winsw"])
    box("body", (-0.075, ty, -0.40), (0.075, ty + 0.002, -0.285), "black")
    flat("body", -0.065, 0.065, -0.395, -0.29, ty + 0.0035, ART["tapes"])
    box("body", (-0.09, ty, -0.84), (0.09, ty + 0.05, -0.70), "plastic", mats={"y+": ART["dash"]})
    box("body", (0.032, ty, -0.69), (0.068, ty + 0.002, -0.42), "black")
    # Handbrake: arm and grip, with its boot
    hp_ = ANCH["handbrake_pivot"]
    box("handbrake", (-0.006, -0.012, 0.0), (0.006, 0.01, 0.20), "steel")
    box("handbrake", (-0.016, -0.014, 0.17), (0.016, 0.024, 0.275), "black")
    box("handbrake", (-0.012, 0.024, 0.22), (0.012, 0.030, 0.265), "chrome")
    box("body", (hp_[0] - 0.026, ty, hp_[2] - 0.03), (hp_[0] + 0.026, ty + 0.012, hp_[2] + 0.30), "black")

    # Seats: the two sport seats and the small seats behind them
    for i, (x, cushion, z) in enumerate(seats):
        seat_944(i, x, cushion, z, floor)
    for x in (0.25, -0.25):
        box("body", (x - 0.19, floor, -1.16), (x + 0.19, floor + 0.20, -0.89), "plastic", skip=("y+",))
        flat("body", x - 0.165, x + 0.165, -1.145, -0.905, floor + 0.20, ART["seat_cush"])
        slab("body", (x, floor + 0.20, -1.17), (x, floor + 0.62, -1.23), 0.19, 0.07, "plastic", ART["seat_rear"])
        box("body", (x - 0.012 * 0 - 0.02, floor + 0.20, -1.12), (x + 0.02, floor + 0.218, -1.08), "black")
    # Luggage cover with its retaining straps and the rail it rolls out from
    yc = 0.72
    zc0, zc1 = -1.26, zb_end + 0.03
    flat("body", -iw(zc0, yc), iw(zc0, yc), zc1, zc0, yc, ART["cover"], out=(0, 1, 0))
    flat("body", -iw(zc0, yc), iw(zc0, yc), zc1, zc0, yc - 0.003, ART["carpet"], out=(0, -1, 0))
    box("body", (-iw(zc0, yc), yc - 0.02, zc0 - 0.03), (iw(zc0, yc), yc + 0.012, zc0), "black")
    for x in (0.45, -0.45):
        rod("body", (x, yc + 0.004, zc1 + 0.03), (x * 1.1, ip(zb_end + 0.01, v["belt"]) + 0.12, zb_end + 0.01), 0.0045, "black", 4)

    # Door cards, armrests, pull handles, pockets
    for i, sd in enumerate((1, -1)):
        door = ("door_l", "door_r")[i]
        art = ART["door_l" if sd > 0 else "door_r"]
        zf, zr = d0 - 0.05, d1 + 0.04
        zk = sorted({zf, zr} | {z for z in B.zs if zr < z < zf}, reverse=True)
        yb = 0.245
        yt = lambda z: B.ring(z)[2][1] - 0.025
        X_ = lambda z, y: sd * (B.skin(z, y) - 0.045)
        nv = 6
        for za, zb in zip(zk, zk[1:]):
            ua, ub = ((zr - za) / (zr - zf), (zr - zb) / (zr - zf)) if sd > 0 else ((zf - za) / (zf - zr), (zf - zb) / (zf - zr))
            # u runs to the right of someone looking at the card: forward on the left door, back on the right
            ua, ub = ((za - zr) / (zf - zr), (zb - zr) / (zf - zr)) if sd > 0 else ((zf - za) / (zf - zr), (zf - zb) / (zf - zr))
            for j in range(nv):
                ta, tb = j / nv, (j + 1) / nv
                pts = [V(X_(za, yb + (yt(za) - yb) * ta), yb + (yt(za) - yb) * ta, za), V(X_(zb, yb + (yt(zb) - yb) * ta), yb + (yt(zb) - yb) * ta, zb),
                       V(X_(zb, yb + (yt(zb) - yb) * tb), yb + (yt(zb) - yb) * tb, zb), V(X_(za, yb + (yt(za) - yb) * tb), yb + (yt(za) - yb) * tb, za)]
                Q(door, pts, [art.uv(ua, ta), art.uv(ub, ta), art.uv(ub, tb), art.uv(ua, tb)], (-sd, 0, 0))
        zm = (zf + zr) / 2
        xin = X_(zm, 0.6)
        # Armrest with the pull handle let into it and the window switches at its front
        ya0, ya1 = 0.545, 0.625
        xa, xb = sorted((xin, xin - sd * 0.07))
        box(door, (xa, ya0, zr + 0.10), (xb, ya1, zf - 0.28), "plastic", skip=("x+" if sd < 0 else "x-",))
        xin2 = X_(zf - 0.28, 0.6)
        xa, xb = sorted((xin2, xin2 - sd * 0.07))
        box(door, (xa, ya0, zf - 0.28), (xb, ya1 - 0.01, zf - 0.04), "plastic", skip=("x+" if sd < 0 else "x-",), mats={"y+": ART["winsw"]})
        xh = xin - sd * 0.03
        box(door, (min(xh, xh - sd * 0.022), ya1 - 0.002, zr + 0.14), (max(xh, xh - sd * 0.022), ya1 + 0.004, zr + 0.36), "black")
        rod(door, (xh - sd * 0.011, ya1 + 0.012, zr + 0.17), (xh - sd * 0.011, ya1 + 0.012, zr + 0.33), 0.010, "alu", 6)
        # Door release lever, lock pin, upper pad edge
        xp = X_(zr + 0.2, 0.74)
        box(door, (min(xp, xp - sd * 0.028), 0.716, zr + 0.20), (max(xp, xp - sd * 0.028), 0.742, zr + 0.34), "chrome")
        xl = X_(zr + 0.13, 0.82)
        rod(door, (xl, 0.80, zr + 0.13), (xl, 0.87, zr + 0.13), 0.006, "red", 5)
        # Map pocket
        xpk = X_(zm, 0.4)
        xa, xb = sorted((xpk, xpk - sd * 0.06))
        box(door, (xa, 0.30, zr + 0.11), (xb, 0.40, zf - 0.20), "plastic", skip=("y+", "x+" if sd < 0 else "x-"))
        Q(door, [V(xa, 0.385, zr + 0.11), V(xb, 0.385, zr + 0.11), V(xb, 0.385, zf - 0.20), V(xa, 0.385, zf - 0.20)], MAT["well"], (0, 1, 0))
    # B-pillar: belt reels and guides, and the trim along the quarter
    for i, sd in enumerate((1, -1)):
        zbp = d1 - 0.07
        xp = B.skin(zbp, 0.6) - 0.03
        box("body", (min(sd * xp, sd * (xp - 0.07)), 0.45, zbp - 0.06), (max(sd * xp, sd * (xp - 0.07)), 0.72, zbp + 0.05), "plastic")
        gp_ = glass_pt(B, zbp, 0.30, sd) - V(sd * 0.03, 0, 0)
        box("body", (gp_[0] - 0.02, gp_[1] - 0.012, gp_[2] - 0.012), (gp_[0] + 0.02, gp_[1] + 0.012, gp_[2] + 0.012), "black")
        # A and B pillar linings along the glass
        for zq0, zq1 in ((d1 + 0.01, d1 - 0.12),):
            Q("body", [glass_pt(B, zq0, 0.0, sd) - V(sd * 0.03, 0, 0), glass_pt(B, zq1, 0.0, sd) - V(sd * 0.03, 0, 0), glass_pt(B, zq1, 1.0, sd) - V(sd * 0.03, 0, 0), glass_pt(B, zq0, 1.0, sd) - V(sd * 0.03, 0, 0)], MAT["lining"], (-sd, 0, 0))
    cuts = sorted({z_cowl, z_header} | {z for z in B.zs if z_header < z < z_cowl}, reverse=True)
    for za, zb in zip(cuts, cuts[1:]):
        for sd in (1, -1):
            pts = []
            for z in (za, zb):
                r = B.ring(z)
                a2, a3 = V(sd * r[2][0], r[2][1], z), V(sd * r[3][0], r[3][1], z)
                g = v.get("glass_top", 0.88) - 0.14 * (z - z_header) / (z_cowl - z_header)
                ga = a2 + (a3 - a2) * g
                ta = V(a3[0] * 0.9, a3[1] + B.crown(z) * 0.19, z)
                pts.append([bez(ga, a3, ta, k) + V(-sd * 0.03, -0.03, 0) for k in (0.0, 0.5)])
            Q("body", [pts[0][0], pts[1][0], pts[1][1], pts[0][1]], MAT["trim"], (-sd, -1, 0))

    # Headlining with the roof panel's latches, light, visors and grab handle
    za_, zb_ = z_header - 0.0, z_rh + 0.0
    zk = sorted({za_, zb_} | {z for z in B.zs if zb_ < z < za_}, reverse=True)
    cx = [-0.52, -0.34, -0.17, 0.0, 0.17, 0.34, 0.52]
    for za, zb in zip(zk, zk[1:]):
        for a in range(len(cx) - 1):
            pts = [V(cx[a], roof_y(B, za, cx[a]) - 0.03, za), V(cx[a + 1], roof_y(B, za, cx[a + 1]) - 0.03, za), V(cx[a + 1], roof_y(B, zb, cx[a + 1]) - 0.03, zb), V(cx[a], roof_y(B, zb, cx[a]) - 0.03, zb)]
            Q("body", pts, ART["headliner"].corners(), (0, -1, 0))
    for sd in (1, -1):
        r = B.ring(z_header)
        Q("body", [V(sd * 0.52, roof_y(B, za_, 0.52) - 0.03, za_), V(sd * r[3][0] * 0.88, roof_y(B, za_, r[3][0] * 0.88) - 0.03, za_), V(sd * r[3][0] * 0.88, roof_y(B, zb_, r[3][0] * 0.88) - 0.03, zb_), V(sd * 0.52, roof_y(B, zb_, 0.52) - 0.03, zb_)], ART["headliner"].corners(), (0, -1, 0))
    yh = roof_y(B, z_header - 0.10, 0.0) - 0.034
    box("body", (-0.62, yh - 0.012, z_header - 0.0), (0.62, yh + 0.012, z_header + 0.06), "plastic")
    for sd in (1, -1):
        x = sd * 0.20
        box("body", (min(x - 0.025, x + 0.025), yh - 0.012, z_header - 0.34), (max(x - 0.025, x + 0.025), yh + 0.0, z_header - 0.30), "black")
        rod("body", (x, yh, z_header - 0.34), (x, yh - 0.02, z_header - 0.36), 0.005, "steel", 4)
    # Visors, stowed flat against the headlining; the passenger's has the vanity mirror
    for sd, mirror in ((1, False), (-1, True)):
        xa, xb = sorted((sd * 0.12, sd * 0.58))
        yv = roof_y(B, z_header - 0.12, 0.35) - 0.034 - 0.016
        box("body", (xa, yv, z_header - 0.20), (xb, yv + 0.014, z_header - 0.04), "lining", mats={"y-": ART["headliner"]})
        if mirror:
            flat("body", xa + 0.06, xb - 0.06, z_header - 0.17, z_header - 0.07, yv - 0.002, P_MIRROR, out=(0, -1, 0))
    # Interior light and the roof's own grab handle
    box("body", (-0.06, yh - 0.012, z_rh + 0.02), (0.06, yh + 0.0, z_rh + 0.07), "plastic")
    Q("body", [V(-0.045, yh - 0.0125, z_rh + 0.03), V(0.045, yh - 0.0125, z_rh + 0.03), V(0.045, yh - 0.0125, z_rh + 0.06), V(-0.045, yh - 0.0125, z_rh + 0.06)], MAT["lens"], (0, -1, 0))
    yg = roof_y(B, z_header - 0.40, 0.45) - 0.07
    for z in (z_header - 0.30, z_header - 0.50):
        rod("body", (-0.50, yg + 0.04, z), (-0.50, yg, z), 0.009, "plastic", 5)
    rod("body", (-0.50, yg, z_header - 0.30), (-0.50, yg, z_header - 0.50), 0.011, "plastic", 6)

    # Interior mirror at the top of the screen, on its stalk
    if v.get("mirrors", True):
        my = ip(z_header, v["roof"]) - 0.10
        mz = z_header + 0.10
        Q("mirror_in_glass", [V(0.10, my - 0.03, mz + 0.01), V(-0.10, my - 0.03, mz - 0.02), V(-0.10, my + 0.03, mz - 0.025), V(0.10, my + 0.03, mz + 0.005)],
          [P_MIRROR.uv(0, 0), P_MIRROR.uv(1, 0), P_MIRROR.uv(1, 1), P_MIRROR.uv(0, 1)], (0.2, -0.1, -1))
        box("body", (-0.11, my - 0.04, mz + 0.012), (0.11, my + 0.04, mz + 0.03), "black")
        box("body", (-0.112, my - 0.042, mz + 0.01), (0.112, my + 0.042, mz + 0.012), "plastic")
        rod("body", (0.0, my + 0.04, mz + 0.026), (0.0, my + 0.115, mz + 0.06), 0.008, "black", 5)
    ANCH["kmh_max"] = v.get("kmh_max", 220.0)
    ANCH["rpm_max"] = v.get("rpm_max", 7000.0)


VIEWS_944 = {
    "nose": ((1.9, 0.85, 3.7), (0.15, 0.45, 2.0), 30, 1.0),
    "nose_low": ((0.9, 0.5, 3.4), (0.0, 0.42, 2.1), 30, 0.0),
    "rear34": ((-2.2, 1.2, -4.6), (0, 0.65, -1.9), 30, 0.0),
    "tail": ((-0.7, 0.8, -3.9), (0, 0.55, -2.1), 30, 0.0),
    "top": ((0.01, 5.5, -0.2), (0, 0.5, -0.2), 30, 0.0),
    "wheel": ((3.1, 0.35, 1.27), (0.74, 0.3, 1.27), 18, 0.0),
    "side_door": ((3.2, 1.0, -0.2), (0.7, 0.75, -0.2), 28, 0.0),
    "dash": ((0.37, 1.05, -0.5), (0.0, 0.62, 0.1), 62, 0.0),
    "cabin_r": ((0.37, 1.05, -0.45), (-1.0, 0.55, -0.35), 70, 0.0),
    "cabin_l": ((-0.3, 1.0, -0.45), (1.0, 0.55, -0.25), 70, 0.0),
    "rearseat": ((0.1, 1.0, -0.2), (0.0, 0.55, -1.5), 70, 0.0),
    "seats": ((1.3, 1.1, -1.0), (-0.1, 0.5, -0.4), 60, 0.0),
}


# ---------------------------------------------------------------- lorries --
def mudguard(part, x0, x1, zc, yc, r, a0, a1, mat="paint", n=8, skirt=0.07):
    """A curved wing over a wheel, from angle a0 (0 = straight ahead) round over the top to a1, in degrees."""
    for sx in (1, -1):
        xa, xb = sx * x0, sx * x1
        prev = None
        for i in range(n + 1):
            a = math.radians(a0 + (a1 - a0) * i / n)
            cur = (yc + r * math.sin(a), zc + r * math.cos(a), a)
            if prev:
                out = (0, math.sin((prev[2] + cur[2]) / 2), math.cos((prev[2] + cur[2]) / 2))
                pts = [V(xa, prev[0], prev[1]), V(xb, prev[0], prev[1]), V(xb, cur[0], cur[1]), V(xa, cur[0], cur[1])]
                if mat == "paint":
                    paint(part, pts, out)
                else:
                    Q(part, pts, MAT[mat], out)
                    Q(part, [p for p in pts], MAT["under"], tuple(-k for k in out))
                # Outer valance, towards the wheel
                inner = lambda p, k=skirt: (yc + (r - k) * math.sin(p[2]), zc + (r - k) * math.cos(p[2]))
                py, pz = inner(prev)
                cy, cz = inner(cur)
                face(part, [V(xb, prev[0], prev[1]), V(xb, cur[0], cur[1]), V(xb, cy, cz), V(xb, py, pz)], mat, (sx, 0, 0))
            prev = cur


def dump_truck(v):
    """KrAZ-256B: long narrow bonnet between separate wings, lamps on the wings, a rock body with a cab guard."""
    B = loft(v)
    v.get("interior_fn", interior)(v, B)
    screen_and_wipers(v, B)
    mirrors(v, B)
    wheels(v)
    zn, zt = B.z_nose, B.z_tail
    R, track, top = v["R"], v["track"], v["frame"]
    z_cowl = v["roof"][0][0]
    f = zn + 0.006
    # Radiator shell with upright bars, bonnet louvres, the works' name
    g = Panel(64, 56, (22, 22, 24, 255))
    for x in range(5, 64, 6):
        g.d.rectangle([x, 4, x + 2, 51], fill=(226, 224, 214, 255))
    g.d.rectangle([0, 0, 63, 55], outline=(226, 224, 214, 255), width=3)
    g.commit()
    zquad("body", -0.37, 0.37, 1.08, 1.66, f, g, 1)
    name = text_panel("KrAZ", 18, (226, 224, 214, 255))
    for sx in (1, -1):
        side_decal(B, "body", 2.2, 1.3, 1.30, 1.56, P_LOUVRE, sx)
        side_decal(B, "body", 2.3, 1.9, 1.60, 1.70, name, sx)
    sbox("bonnet", (0.0, 1.74 + 0.075, zn - 0.04), (0.0, 1.86 + 0.075, z_cowl + 0.06), 0.025, 0.03, "chrome")
    engine_bay(z_cowl + 0.1, zn - 0.3, 0.75, 1.0, half=0.36)
    # Wings over the front wheels, running boards back to the cab, lamps on the wing fronts
    fz = v["axles"][0]
    mudguard("body", 0.56, 1.28, fz, R, R + 0.14, 15, 165)
    for sx in (1, -1):
        xa, xb = sorted((sx * 0.56, sx * 1.28))
        y = R + (R + 0.14) * math.sin(math.radians(165))
        zr = fz + (R + 0.14) * math.cos(math.radians(165))
        box("body", (xa, y - 0.03, 0.15), (xb, y, zr), "dark_steel")
        box("body", (min(sx * 1.0, sx * 1.28), 0.62, 0.3), (max(sx * 1.0, sx * 1.28), 0.66, 0.9), "dark_steel")
        hx, hy, hz = sx * 0.92, 1.36, fz + 0.62
        cyl("body", (hx, hy, hz), 2, 0.115, 0.2, 12, "paint", caps=False)
        disc("body", (hx, hy, hz + 0.101), 2, 0.115, P_ROUND, 1)
        for name_, col in (("lt_low", "white"), ("lt_high", "white"), ("lt_park", "park")):
            Q(name_, [V(hx - 0.1, hy - 0.1, hz + 0.106), V(hx + 0.1, hy - 0.1, hz + 0.106), V(hx + 0.1, hy + 0.1, hz + 0.106), V(hx - 0.1, hy + 0.1, hz + 0.106)], RGLOW[col].corners(), (0, 0, 1))
        cyl("body", (sx * 1.14, 1.30, fz + 0.5), 2, 0.05, 0.1, 8, "black", caps=False)
        disc("body", (sx * 1.14, 1.30, fz + 0.551), 2, 0.05, P_ROUND_AMBER, 1)
        Q("lt_left" if sx > 0 else "lt_right", [V(sx * 1.14 - 0.045, 1.255, fz + 0.556), V(sx * 1.14 + 0.045, 1.255, fz + 0.556), V(sx * 1.14 + 0.045, 1.345, fz + 0.556), V(sx * 1.14 - 0.045, 1.345, fz + 0.556)],
          RGLOW["amber"].corners(), (0, 0, 1))
    beams(0.92, 1.36, fz + 0.77)
    # Bumper beam on the frame horns, with tow hooks
    bz = zn + 0.12
    box("bumper_front", (-1.28, 0.78, bz), (1.28, 1.0, bz + 0.12), "paint")
    zquad("bumper_front", -0.3, 0.3, 0.83, 0.95, bz + 0.126, plate("25-60 KPA", fg=(236, 236, 230, 255), bg=(20, 20, 22, 255), w=60), 1)
    for sx in (1, -1):
        box("bumper_front", (sx * 0.42 - 0.05, 0.86, zn - 0.2), (sx * 0.42 + 0.05, 1.0, bz), "dark_steel")
        box("bumper_front", (sx * 0.7 - 0.03, 0.80, bz + 0.12), (sx * 0.7 + 0.03, 0.9, bz + 0.2), "dark_steel")
    # Split windscreen
    hz, hy = v["roof"][1][0], v["roof"][1][1]
    sbox("body", (0.0, v["roof"][0][1], z_cowl + 0.012), (0.0, hy, hz + 0.012), 0.025, 0.02, "black")
    # Frame, tanks and air reservoirs
    z1 = v["tail"]
    chassis(v, zt + 0.3, z1 + 0.25, top, half=0.43, tank=(1.0, top - 0.3, zt - 0.75, 0.27, 1.0))
    for z in (zt - 0.5, zt - 0.95):
        cyl("body", (-0.85, top - 0.36, z), 0, 0.12, 0.6, 10, "dark_steel")
    # Balance beams of the rear bogie
    for sx in (1, -1):
        box("body", (sx * 0.62 - 0.05, R - 0.1, v["axles"][2]), (sx * 0.62 + 0.05, R + 0.1, v["axles"][1]), "dark_steel")
    # Rock body, hinged at the tail: authored down, raised by the renderer. Its floor is swept up at the back, with no tailgate.
    half, b0, floor, rim = v["box_w"], zt - 0.22, top + 0.16, v["box_top"]
    # The headboard stands high enough for the guard to clear the cab roof
    guard_y = max(rim + 0.3, max(p[1] for p in v["roof"]) + 0.08)
    zk = z1 + 1.0
    lip = floor + 0.5
    for sx in (1, -1):
        side = [V(sx * half, floor, b0), V(sx * half, floor, zk), V(sx * half, lip, z1), V(sx * (half + 0.03), rim, z1), V(sx * (half + 0.03), rim, b0)]
        paint("tool", [side[0], side[1], side[4], side[4]], (sx, 0, 0), lining=None)
        paint("tool", [side[1], side[2], side[3], side[4]], (sx, 0, 0), lining=None)
        inner = [p - V(sx * 0.03, 0, 0) for p in side]
        Q("tool", [inner[0], inner[1], inner[4], inner[4]], MAT["dark_steel"], (-sx, 0, 0))
        Q("tool", [inner[1], inner[2], inner[3], inner[4]], MAT["dark_steel"], (-sx, 0, 0))
        paint("tool", [V(sx * half, rim, b0), V(sx * half, rim, z1), V(sx * (half + 0.03), rim, z1), V(sx * (half + 0.03), rim, b0)], (0, 1, 0), lining=None)
        # Stiffening ribs
        for z in np.arange(zk + 0.4, b0 - 0.2, 0.75):
            box("tool", (min(sx * half, sx * (half + 0.08)), floor, z - 0.045), (max(sx * half, sx * (half + 0.08)), rim, z + 0.045), "paint")
        box("tool", (min(sx * half, sx * (half + 0.06)), rim - 0.1, z1), (max(sx * half, sx * (half + 0.06)), rim, b0), "paint")
    paint("tool", [V(-half, floor, b0), V(half, floor, b0), V(half + 0.03, guard_y, b0), V(-half - 0.03, guard_y, b0)], (0, 0, 1), lining=None)
    Q("tool", [V(-half, floor, b0 - 0.03), V(half, floor, b0 - 0.03), V(half, guard_y, b0 - 0.03), V(-half, guard_y, b0 - 0.03)], MAT["dark_steel"], (0, 0, -1))
    # Cab guard
    gz = v["roof"][1][0] + 0.1
    gy = guard_y
    paint("tool", [V(-half - 0.03, gy, b0), V(half + 0.03, gy, b0), V(half + 0.03, gy + 0.04, gz), V(-half - 0.03, gy + 0.04, gz)], (0, 1, 0), lining=None)
    Q("tool", [V(-half, gy - 0.015, b0), V(half, gy - 0.015, b0), V(half, gy + 0.025, gz), V(-half, gy + 0.025, gz)], MAT["dark_steel"], (0, -1, 0))
    paint("tool", [V(-half - 0.03, gy + 0.04, gz), V(half + 0.03, gy + 0.04, gz), V(half + 0.03, gy - 0.06, gz), V(-half - 0.03, gy - 0.06, gz)], (0, 0, 1), lining=None)
    for sx in (1, -1):
        paint("tool", [V(sx * (half + 0.03), gy - 0.3, b0), V(sx * (half + 0.03), gy, b0), V(sx * (half + 0.03), gy + 0.04, gz), V(sx * (half + 0.03), gy - 0.06, gz)], (sx, 0, 0), lining=None)
    Q("tool", [V(-half + 0.03, floor, b0), V(half - 0.03, floor, b0), V(half - 0.03, floor, zk), V(-half + 0.03, floor, zk)], MAT["dark_steel"], (0, 1, 0))
    Q("tool", [V(-half + 0.03, floor, zk), V(half - 0.03, floor, zk), V(half - 0.03, lip, z1), V(-half + 0.03, lip, z1)], MAT["dark_steel"], (0, 1, 0))
    Q("tool", [V(-half + 0.03, floor - 0.012, b0), V(half - 0.03, floor - 0.012, b0), V(half - 0.03, floor - 0.012, zk), V(-half + 0.03, floor - 0.012, zk)], MAT["under"], (0, -1, 0))
    paint("tool", [V(-half, floor - 0.012, zk), V(half, floor - 0.012, zk), V(half, lip - 0.012, z1), V(-half, lip - 0.012, z1)], (0, -1, -0.5), lining=None)
    for sx in (1, -1):
        box("tool", (sx * 0.43 - 0.06, floor - 0.14, zk), (sx * 0.43 + 0.06, floor - 0.012, b0 - 0.3), "dark_steel")
    ANCH["tool_pivot"] = (0.0, top + 0.04, v["axles"][2] - 0.2)
    ANCH["tool_rest"] = 0.0
    ANCH["tool_active"] = 55.0
    # The ram that lifts it stays on the frame
    cyl("body", (0, top + 0.02, b0 - 0.7), 2, 0.09, 1.1, 8, "steel")
    # Tail lamps on the rear cross-member
    r = z1 + 0.25
    box("bumper_rear", (-0.9, top - 0.3, r), (0.9, top - 0.12, r + 0.08), "dark_steel")
    lamp("brake", 0.62, 0.74, top - 0.27, top - 0.15, r - 0.004, P_ROUND_RED, -1, round_=True)
    lamp("ind", 0.76, 0.88, top - 0.27, top - 0.15, r - 0.004, P_ROUND_AMBER, -1, round_=True)
    lamp("rev", 0.48, 0.60, top - 0.27, top - 0.15, r - 0.004, P_ROUND_WHITE, -1, round_=True)
    zquad("bumper_rear", -0.3, 0.3, top - 0.27, top - 0.15, r - 0.004, plate("25-60 KPA", fg=(236, 236, 230, 255), bg=(20, 20, 22, 255), w=60), -1)
    # Silencer across the frame under the cab, tail pipe out to the right
    cyl("exhaust", (-0.3, 0.72, 0.5), 0, 0.12, 0.8, 10, "dark_steel")
    rod("exhaust", (-0.7, 0.72, 0.5), (-1.15, 0.66, 0.5), 0.05, "dark_steel")
    ANCH["exhaust"] = (-1.2, 0.66, 0.5)
    ANCH["exhaust_mount"] = (-0.3, 0.8, 0.5)
    if v.get("extras"):
        v["extras"](v, B)


# ---------------------------------------------------------------- dozer ----
def bulldozer(v):
    """Caterpillar D7G: oval tracks, a long hood behind the radiator guard, ROPS canopy, straight blade on push arms."""
    R, tx, tw = v["R"], v["track"], v["tw"]
    zf, zr = v["axles"]
    yellow = "paint"
    # Track frames, sprocket, idler, rollers; the pads are laid round them by the renderer
    spr = Panel(48, 48)
    spr.d.ellipse([0, 0, 47, 47], fill=(70, 72, 76, 255))
    for i in range(14):
        a = i * 2 * math.pi / 14
        spr.d.ellipse([23.5 + 21 * math.cos(a) - 3, 23.5 + 21 * math.sin(a) - 3, 23.5 + 21 * math.cos(a) + 3, 23.5 + 21 * math.sin(a) + 3], fill=(0, 0, 0, 0))
    spr.d.ellipse([10, 10, 37, 37], fill=(196, 146, 20, 255))
    for i in range(8):
        a = i * math.pi / 4
        spr.d.ellipse([23.5 + 10 * math.cos(a) - 1.5, 23.5 + 10 * math.sin(a) - 1.5, 23.5 + 10 * math.cos(a) + 1.5, 23.5 + 10 * math.sin(a) + 1.5], fill=(40, 40, 42, 255))
    spr.commit()
    for sx in (1, -1):
        for z, r in ((zf, R - 0.05), (zr, R - 0.05)):
            cyl("body", (sx * tx, R, z), 0, r, tw * 0.5, 14, "dark_steel", caps=False)
            for side in (1, -1):
                disc("body", (sx * tx + side * tw * 0.26, R, z), 0, r + 0.03, spr, side)
        for z in np.linspace(zr + 0.42, zf - 0.42, 6):
            cyl("body", (sx * tx, 0.16, z), 0, 0.12, tw * 0.5, 10, "dark_steel")
        for z in (zr + 0.9, zf - 0.9):
            cyl("body", (sx * tx, 2 * R - 0.11, z), 0, 0.09, tw * 0.4, 8, "dark_steel")
        box("body", (sx * tx - tw * 0.3, 0.22, zr + 0.1), (sx * tx + tw * 0.3, R + 0.12, zf - 0.1), yellow, mats={"y-": "under"})
        # Fenders over the tracks
        x0, x1 = sorted((sx * (tx - tw / 2 - 0.03), sx * (tx + tw / 2 + 0.04)))
        box("body", (x0, 2 * R + 0.08, zr - 0.3), (x1, 2 * R + 0.12, 0.45), yellow, mats={"y-": "under"})
    ANCH["track"] = (tx, R, zf, zr, R)
    ANCH["track_pitch"] = 0.203
    box("track_pad", (-tw / 2, -0.035, -0.092), (tw / 2, 0.0, 0.092), P_PAD, mats={"x+": "dark_steel", "x-": "dark_steel", "z+": "dark_steel", "z-": "dark_steel"})
    box("track_pad", (-tw / 2, -0.09, -0.016), (tw / 2, -0.035, 0.016), "dark_steel", skip=("y+",))
    inner = tx - tw / 2 - 0.05
    # Belly and main case
    box("body", (-inner, 0.40, zr - 0.25), (inner, 1.02, zf + 0.25), yellow, mats={"y-": "under"})
    # Hood, engine doors with the maker's name, radiator guard
    hz0, hz1, hy = zf + 0.72, 0.45, 1.98
    box("bonnet", (-0.50, hy - 0.06, hz1), (0.50, hy, hz0 - 0.02), yellow)
    cat = Panel(64, 22, (229, 168, 18, 255))
    ft = font(20)
    l, t, r_, b = ft.getbbox("CAT")
    cat.d.text((32 - (r_ - l) / 2 - l, 11 - (b - t) / 2 - t), "CAT", font=ft, fill=(20, 20, 20, 255))
    cat.d.polygon([(22, 19), (32, 13), (42, 19)], fill=(229, 168, 18, 255))
    cat.commit()
    model = text_panel("D7G", 18, (20, 20, 20, 255))
    for sx in (1, -1):
        x = sx * 0.48
        xa, xb = sorted((x, x + sx * 0.02))
        box("body", (xa, 1.02, hz1 + 0.02), (xb, hy - 0.06, hz0 - 0.14), yellow)
        xd = sx * 0.502
        c = cat.corners()
        Q("body", [V(xd, 1.55, hz0 - 0.3), V(xd, 1.55, hz0 - 0.9), V(xd, 1.78, hz0 - 0.9), V(xd, 1.78, hz0 - 0.3)], c if sx > 0 else [c[1], c[0], c[3], c[2]], (sx, 0, 0))
        c = model.corners()
        Q("body", [V(xd, 1.6, hz1 + 0.6), V(xd, 1.6, hz1 + 0.15), V(xd, 1.74, hz1 + 0.15), V(xd, 1.74, hz1 + 0.6)], c if sx > 0 else [c[1], c[0], c[3], c[2]], (sx, 0, 0))
        c = P_LOUVRE.corners()
        Q("body", [V(xd, 1.12, hz0 - 0.3), V(xd, 1.12, hz1 + 0.2), V(xd, 1.46, hz1 + 0.2), V(xd, 1.46, hz0 - 0.3)], c, (sx, 0, 0))
    box("body", (-0.44, 1.02, hz1 + 0.1), (0.44, 1.7, hz0 - 0.2), "dark_steel")
    guard = Panel(48, 64, (229, 168, 18, 255))
    for y in range(8, 60, 6):
        guard.d.rectangle([7, y, 40, y + 2], fill=(26, 26, 28, 255))
    guard.d.rectangle([0, 0, 47, 63], outline=(150, 108, 10, 255), width=2)
    guard.commit()
    box("body", (-0.56, 0.95, hz0 - 0.14), (0.56, hy + 0.04, hz0), yellow, mats={"z+": guard})
    # Stack with its rain cap, air pre-cleaner
    cyl("exhaust", (-0.22, hy + 0.5, hz0 - 0.75), 1, 0.055, 1.0, 8, "dark_steel")
    sbox("exhaust", (-0.22, hy + 1.0, hz0 - 0.80), (-0.22, hy + 1.06, hz0 - 0.68), 0.06, 0.012, "dark_steel")
    cyl("body", (0.24, hy + 0.14, hz0 - 0.75), 1, 0.05, 0.28, 8, "black")
    cyl("body", (0.24, hy + 0.34, hz0 - 0.75), 1, 0.11, 0.14, 10, "black")
    ANCH["exhaust"] = (-0.22, hy + 1.08, hz0 - 0.75)
    ANCH["exhaust_mount"] = (-0.22, hy, hz0 - 0.75)
    # Operator's station, fuel tank behind the seat, ROPS canopy
    cab0, cab1 = hz1, zr - 0.3
    floor = 1.08
    box("body", (-inner, 1.02, cab1), (inner, floor, cab0), "dark_steel")
    box("body", (-0.8, floor, cab1), (0.8, floor + 0.95, cab1 + 0.5), yellow)
    for sx in (1, -1):
        xa, xb = sorted((sx * (inner - 0.02), sx * (inner - 0.3)))
        box("body", (xa, floor, cab1 + 0.5), (xb, floor + 0.5, cab0 - 0.5), yellow)
        for z in (cab0 - 0.12, cab1 + 0.2):
            box("body", (sx * (inner - 0.05) - 0.06, floor, z - 0.06), (sx * (inner - 0.05) + 0.06, 3.14, z + 0.06), yellow)
    box("body", (-inner - 0.1, 3.14, cab1), (inner + 0.1, 3.24, cab0 + 0.1), yellow, mats={"y-": "lining"})
    v.get("interior_fn", dozer_station)(v, floor, cab0)
    # Lamps: on the canopy front, behind the tank
    for sx in (1, -1):
        x0, x1 = sorted((sx * (inner - 0.34), sx * (inner - 0.1)))
        z = cab0 + 0.11
        box("body", (x0, 2.96, z - 0.1), (x1, 3.14, z), "black")
        zquad("body", x0 + 0.02, x1 - 0.02, 2.98, 3.12, z + 0.002, P_LAMP, 1)
        for part, mat in (("lt_low", "glow_white"), ("lt_high", "glow_white"), ("lt_park", "glow_park")):
            zquad(part, x0 + 0.02, x1 - 0.02, 2.98, 3.12, z + 0.006, mat, 1)
        lx, yl = (x0 + x1) / 2, 3.05
        uv = [P_BEAM.uv(0.47, 0), P_BEAM.uv(0.53, 0), P_BEAM.uv(1, 1), P_BEAM.uv(0, 1)]
        for part, length, spread in (("beam_low", 9.0, 1.9), ("beam_high", 16.0, 2.8)):
            Q(part, [V(lx - 0.1, yl, z + 0.05), V(lx + 0.1, yl, z + 0.05), V(lx * 1.4 + spread, 0.1, z + length), V(lx * 1.4 - spread, 0.1, z + length)], uv, (0, 1, 0))
        zb = cab1 - 0.006
        xa, xb = sorted((sx * 0.5, sx * 0.72))
        for mat, y, overlays in (("red", 1.62, (("lt_brake", "glow_red"), ("lt_park", "glow_dim"))), ("amber", 1.76, (("lt_left" if sx > 0 else "lt_right", "glow_amber"),)), ("revlens", 1.48, (("lt_rev", "glow_white"),))):
            zquad("body", xa, xb, y, y + 0.1, zb, mat, -1)
            for part, glow in overlays:
                zquad(part, xa, xb, y, y + 0.1, zb - 0.004, glow, -1)
        zquad("body", x0, x1, 2.82, 2.92, z + 0.002, "amber", 1)
        zquad("lt_left" if sx > 0 else "lt_right", x0, x1, 2.82, 2.92, z + 0.006, "glow_amber", 1)
    zquad("body", -0.3, 0.3, 1.2, 1.45, cab1 - 0.006, cat, -1)
    box("body", (-0.12, 0.5, zr - 0.5), (0.12, 0.62, zr - 0.25), "dark_steel")
    # Blade and push arms, authored on the ground; the renderer carries it raised until it is lowered
    bz, bw, bh = v["blade_z"], v["blade_w"], v["blade_h"]
    prof = [(0.0, 0.14), (0.3, 0.0), (0.7, -0.05), (1.05, 0.03), (bh, 0.22)]
    for (y0, d0), (y1, d1) in zip(prof, prof[1:]):
        Q("tool", [V(-bw, y0, bz + d0), V(bw, y0, bz + d0), V(bw, y1, bz + d1), V(-bw, y1, bz + d1)], MAT["steel"], (0, 0, 1))
        Q("tool_paint", [V(-bw, y0, bz + d0 - 0.06), V(bw, y0, bz + d0 - 0.06), V(bw, y1, bz + d1 - 0.06), V(-bw, y1, bz + d1 - 0.06)], [paint_uv(0.62 + 0.25 * y0 / bh)] * 2 + [paint_uv(0.62 + 0.25 * y1 / bh)] * 2, (0, 0, -1))
        for sx in (1, -1):
            Q("tool", [V(sx * bw, y0, bz + d0), V(sx * bw, y0, bz + d0 - 0.06), V(sx * bw, y1, bz + d1 - 0.06), V(sx * bw, y1, bz + d1)], MAT["dark_steel"], (sx, 0, 0))
    box("tool", (-bw, 0.0, bz + 0.07), (bw, 0.07, bz + 0.18), "dark_steel")
    for x in np.linspace(-bw + 0.3, bw - 0.3, 5):
        box("tool", (x - 0.03, 0.1, bz - 0.2), (x + 0.03, bh - 0.1, bz - 0.06), yellow)
    box("tool", (-bw, 0.5, bz - 0.2), (bw, 0.62, bz - 0.06), yellow)
    pivot = (0.0, 0.62, 0.1)
    for sx in (1, -1):
        x = sx * (tx + tw / 2 + 0.14)
        sbox("tool", (x, pivot[1], pivot[2]), (x, 0.36, bz - 0.12), 0.06, 0.16, yellow)
        # Lift cylinders from the radiator guard down to the blade
        rod("tool", (sx * 0.66, 1.8, hz0 - 0.1), (sx * 0.66, 1.25, hz0 + 0.3), 0.06, yellow, 8)
        rod("tool", (sx * 0.66, 1.25, hz0 + 0.3), (sx * 0.66, 0.7, bz - 0.14), 0.035, "chrome", 6)
        # Tilt braces from the arms up to the back of the blade
        rod("tool", (x, 0.5, bz - 0.9), (sx * (bw - 0.5), bh - 0.25, bz - 0.14), 0.04, "dark_steel", 6)
    ANCH["tool_pivot"] = pivot
    ANCH["tool_rest"] = 9.0
    ANCH["tool_active"] = 0.0
    ANCH["wheels"] = [(tx, R, zf), (-tx, R, zf), (tx, R, zr), (-tx, R, zr)]
    ANCH["wheel_radius"] = R
    if v.get("extras"):
        v["extras"](v, (inner, hz0, hz1, hy, cab0, cab1, floor))


def dozer_station(v, floor, front):
    """An open platform: one seat with armrests, steering clutch levers, a small panel of dials."""
    x, cushion, z = v["seats"][0]
    vinyl = cloth((30, 30, 32), None)
    box("body", (x - 0.26, cushion - 0.14, z - 0.24), (x + 0.26, cushion, z + 0.26), vinyl)
    box("body", (x - 0.2, floor, z - 0.15), (x + 0.2, cushion - 0.14, z + 0.15), "black")
    sbox("body", (x, cushion - 0.02, z - 0.22), (x, cushion + 0.6, z - 0.34), 0.26, 0.10, vinyl)
    for sx in (1, -1):
        box("body", (x + sx * 0.3 - 0.04, cushion + 0.16, z - 0.25), (x + sx * 0.3 + 0.04, cushion + 0.22, z + 0.2), "black")
    Q("belt_worn_0", [V(x - 0.26, cushion + 0.05, z - 0.05), V(x - 0.26, cushion + 0.05, z + 0.02), V(x + 0.26, cushion + 0.05, z + 0.02), V(x + 0.26, cushion + 0.05, z - 0.05)], MAT["black"])
    box("body", (x - 0.3, floor, front - 0.14), (x + 0.3, floor + 0.78, front - 0.02), P_DASH)
    cluster(V(x, floor + 0.66, front - 0.15))
    # Steering clutch levers and the brake pedals
    for sx in (1, -1):
        rod("body", (x + sx * 0.1, floor, front - 0.3), (x + sx * 0.1, floor + 0.6, front - 0.42), 0.012, "chrome", 5)
        box("body", (x + sx * 0.1 - 0.02, floor + 0.6, front - 0.445), (x + sx * 0.1 + 0.02, floor + 0.68, front - 0.405), "black")
    py = floor + 0.36
    for name, dx in (("clutch", 0.22), ("brake", -0.22)):
        ANCH["pedal_%s_pivot" % name] = (x + dx, py, front - 0.18)
        box("pedal_" + name, (-0.008, -0.28, -0.008), (0.008, 0, 0.008), "dark_steel")
        box("pedal_" + name, (-0.05, -0.32, -0.02), (0.05, -0.25, -0.005), "rubber")
    ANCH["pedal_throttle_pivot"] = (x - 0.34, floor + 0.02, front - 0.22)
    box("pedal_throttle", (-0.03, 0, -0.012), (0.03, 0.2, 0.0), "rubber")
    ANCH["gear_pivot"] = (x + 0.4, floor + 0.05, z + 0.25)
    ANCH["gear_len"] = 0.5
    ANCH["gear_pattern"] = (0.06, 0.07, 0.0)
    box("gear_lever", (-0.01, 0, -0.01), (0.01, 0.47, 0.01), "chrome")
    box("gear_lever", (-0.028, 0.46, -0.028), (0.028, 0.52, 0.028), "black")
    ANCH["handbrake_pivot"] = (x - 0.4, floor + 0.3, z + 0.05)
    box("handbrake", (-0.016, -0.012, 0), (0.016, 0.02, 0.3), "hazard")
    ANCH["kmh_max"] = v.get("kmh_max", 20.0)
    ANCH["rpm_max"] = v.get("rpm_max", 2500.0)


# ---------------------------------------------------------------- fleet ----
# Real figures. turn is the kerb-to-kerb turning radius in metres; cd_a the drag area (Cd x frontal area, m2);
# curve the full-throttle torque in N·m against rpm, drawn through the factory's peak torque and peak power.
# ---------------------------------------------------------------- Mercedes-Benz 190 E (W201) ----
M = {}                    # the 190 E's art, apart from the 944's
Z_DASH_M = 0.66           # the face of its dashboard; the wheel, tilted forward at its top, stays behind it
CL190 = {"speed": (24.0 / 50, 1 - 7.5 / 15), "rpm": (38.0 / 50, 1 - 7.5 / 15), "fuel": (6.5 / 50, 1 - 10.6 / 15), "temp": (6.5 / 50, 1 - 4.4 / 15)}
CHR = (206, 210, 216, 255)


def txt_panel(txt, w, h, size, fill, k=10, bg=(0, 0, 0, 0)):
    p = hp(w, h, bg, k)
    ptext(p, w / 2, h / 2 + 0.1, txt, size, fill)
    return p.commit()


def wheel_190e():
    """15-inch 'Gullideckel' alloy: a flat face with fifteen oval openings round a hub with the star, sidewall lettering round the rim."""
    p = hp(96, 96, (0, 0, 0, 0), 3)
    d = p.d
    c = 48
    d.ellipse([0, 0, 95, 95], fill=(24, 24, 25, 255))
    arc_text(p, c, c, 43.4, "MICHELIN MXV · 195/65 R 15 91 H · TUBELESS", 3.4, (96, 96, 100, 255), -170, 5.8)
    arc_text(p, c, c, 37.4, "RADIAL · MADE IN FRANCE", 2.6, (70, 70, 74, 255), 205, -7.2)
    circ(d, c, c, 33.4, fill=(36, 36, 38, 255))
    circ(d, c, c, 31.6, fill=SIL)
    circ(d, c, c, 30.4, fill=LO)
    circ(d, c, c, 29.3, fill=(186, 190, 196, 255))
    for r, col in ((29.3, (150, 154, 160, 255)), (27.8, (196, 200, 206, 255)), (14.5, (160, 164, 170, 255)), (13.6, (204, 208, 214, 255))):
        circ(d, c, c, r, fill=col)
    # Fifteen oval openings, each a little longer along the radius than across
    n = 15
    for i in range(n):
        a = i * 2 * math.pi / n
        ux, uy, px_, py_ = math.sin(a), -math.cos(a), math.cos(a), math.sin(a)
        poly, rim_ = [], []
        for t in np.linspace(0, 2 * math.pi, 18, endpoint=False):
            r_, w_ = 21.0 + 4.6 * math.cos(t), 2.7 * math.sin(t) * (1 - 0.18 * math.cos(t))
            poly.append((c + r_ * ux + w_ * px_, c + r_ * uy + w_ * py_))
        d.polygon(poly, fill=(0, 0, 0, 0))
        d.line(poly + [poly[0]], fill=(120, 124, 130, 255), width=0.45)
    for i in range(5):
        a = i * 2 * math.pi / 5 + 0.3
        circ(d, c + 9.4 * math.sin(a), c - 9.4 * math.cos(a), 1.5, fill=(70, 72, 76, 255))
        circ(d, c + 9.4 * math.sin(a), c - 9.4 * math.cos(a), 0.9, fill=(176, 180, 186, 255))
    circ(d, c, c, 6.0, fill=(40, 42, 46, 255))
    circ(d, c, c, 5.2, fill=(222, 226, 230, 255))
    star(d, c, c, 4.0, (40, 42, 46, 255), 0.8)
    return p.commit()


def rotor_art(vents=24, bolts=5):
    r = hp(48, 48, (0, 0, 0, 0), 3)
    circ(r.d, 24, 24, 24, fill=(126, 128, 132, 255))
    circ(r.d, 24, 24, 22.4, fill=(150, 152, 156, 255))
    for i in range(vents):
        a = i * 2 * math.pi / vents
        r.d.line([24 + 10 * math.cos(a), 24 + 10 * math.sin(a), 24 + 21 * math.cos(a), 24 + 21 * math.sin(a)], fill=(112, 114, 118, 255), width=0.5)
    circ(r.d, 24, 24, 17.5, fill=(60, 62, 66, 255))
    circ(r.d, 24, 24, 15.5, fill=(80, 82, 86, 255))
    for i in range(bolts):
        a = i * 2 * math.pi / bolts
        circ(r.d, 24 + 9 * math.cos(a), 24 + 9 * math.sin(a), 1.4, fill=(40, 42, 46, 255))
    return r.commit()


def caliper_art(text="ATE"):
    c = hp(20, 9, (96, 98, 104, 255), 8)
    c.d.rectangle([0, 0, 19, 8], outline=(60, 62, 68, 255), width=0.35)
    c.d.line([1, 6.8, 18, 6.8], fill=(70, 72, 78, 255), width=0.4)
    for x in (3.0, 17.0):
        circ(c.d, x, 2.6, 1.2, fill=(60, 62, 68, 255), outline=(150, 152, 158, 255), width=0.2)
    ptext(c, 10, 3.4, text, 2.6, (212, 214, 218, 255))
    return c.commit()


def lamp_head_art(inner_left):
    """Large rectangular headlamp unit, 32 x 19 cm: the inner fog and high-beam lens under fluting, the main reflector outboard of it."""
    p = hp(32, 19, (14, 14, 16, 255), 4)
    d = p.d
    xi0, xi1, xo0, xo1 = (1.0, 11.2, 11.8, 31.0) if inner_left else (20.8, 31.0, 1.0, 20.2)
    d.rectangle([xo0, 1.0, xo1, 18.0], fill=(214, 220, 224, 255))
    vgrad(p, (xo0 + 0.5, 1.5, xo1 - 0.5, 17.5), (230, 233, 235), (170, 176, 182))
    bx = (xo0 + xo1) / 2
    circ(d, bx, 9.5, 6.4, fill=(240, 241, 238, 255), outline=(126, 130, 134, 255))
    circ(d, bx, 9.5, 3.0, fill=(255, 252, 232, 255), outline=(186, 190, 192, 255), width=0.25)
    d.line([xo0 + 1, 9.5, xo1 - 1, 9.5], fill=(150, 154, 158, 255), width=0.3)
    d.rectangle([xi0, 1.0, xi1, 18.0], fill=(206, 212, 216, 255))
    for x in np.arange(xi0 + 0.9, xi1, 1.1):
        d.line([x, 1.3, x, 17.7], fill=(172, 178, 184, 255), width=0.3)
    circ(d, (xi0 + xi1) / 2, 9.5, 3.9, fill=(244, 244, 238, 255), outline=(128, 132, 136, 255), width=0.3)
    circ(d, (xi0 + xi1) / 2, 9.5, 1.4, fill=(255, 244, 190, 255))
    d.line([xi0, 1.0, xo1 if not inner_left else xo1, 1.0], fill=(236, 238, 240, 255), width=0.4)
    d.rectangle([0.4, 0.4, 31.2, 18.4], outline=(40, 42, 46, 255), width=0.6)
    return p.commit()


def tail_rev_art():
    """Reverse lamp over the red rear fog lamp, one fluted lens 11 x 20 cm."""
    p = lens_art(11, 20, (232, 232, 226, 255), "rib")
    d = p.d
    d.rectangle([0.7, 12.2, 9.3, 18.3], fill=(190, 24, 22, 255))
    for i in range(1, 6):
        y = 12.2 + i * 1.0
        d.line([0.8, y, 9.2, y], fill=(120, 14, 12, 255), width=0.3)
        d.line([0.8, y + 0.35, 9.2, y + 0.35], fill=(230, 70, 60, 255), width=0.2)
    return p.commit()


def art_190e(v):
    A = M
    swatch("leather9", (62, 62, 68, 255))
    A["wheel"] = v["wheel"] = wheel_190e()
    t = hp(32, 16, (32, 32, 33, 255), 4)
    for gx in (8.0, 24.0):
        t.d.line([gx, 0, gx, 15], fill=(10, 10, 11, 255), width=1.5)
    for x in range(0, 32, 4):
        t.d.line([x, 0, x + 3, 15.5], fill=(14, 14, 15, 255), width=0.4)
    v["tread"] = t.commit()
    b = hp(48, 48, (14, 14, 16, 255), 2)
    circ(b.d, 24, 24, 21, fill=(30, 31, 34, 255))
    circ(b.d, 24, 24, 12, fill=(20, 20, 22, 255))
    v["brake_tex"] = b.commit()
    ART["rotor_m"] = rotor_art(24, 5)
    ART["caliper_m"] = caliper_art("ATE")
    # Front: the radiator grille, the headlamps and the bumper's furniture
    g = hp(58, 28, (14, 14, 16, 255), 4)
    for y in range(3, 27, 3):
        g.d.rectangle([2.2, y, 55.8, y + 1.6], fill=(160, 164, 170, 255))
        g.d.line([2.2, y, 55.8, y], fill=(232, 236, 240, 255), width=0.3)
        g.d.line([2.2, y + 1.7, 55.8, y + 1.7], fill=(52, 54, 58, 255), width=0.3)
    g.d.rectangle([0, 0, 57, 27], outline=(214, 218, 224, 255), width=1.6)
    g.d.rectangle([1.6, 1.6, 56.4, 26.4], outline=(110, 114, 120, 255), width=0.3)
    A["grille"] = g.commit()
    A["head_l"], A["head_r"] = lamp_head_art(True), lamp_head_art(False)
    A["ind_f"] = lens_art(11, 18, (236, 148, 34, 255), "facet")
    A["rep"] = lens_art(6, 3, (236, 148, 34, 255), "facet")
    A["plate_f"] = plate9("S · MB 190", k=4)
    A["plate_r"] = plate9("S · MB 190", rear=True, k=4)
    r = hp(124, 6, (22, 22, 24, 255), 3)
    for x in np.arange(1.0, 123, 1.6):
        r.d.line([x, 0.5, x, 5.5], fill=(10, 10, 11, 255), width=0.25)
    r.d.line([0, 0.3, 123, 0.3], fill=(70, 72, 76, 255), width=0.4)
    r.d.line([0, 5.6, 123, 5.6], fill=(8, 8, 9, 255), width=0.4)
    A["rub"] = r.commit()
    a = hp(124, 6, (12, 12, 13, 255), 3)
    for x0 in np.arange(6, 118, 7.5):
        a.d.rectangle([x0, 1.6, x0 + 4.6, 3.6], fill=(2, 2, 3, 255), outline=(40, 40, 44, 255), width=0.3)
    A["apron"] = a.commit()
    tw = hp(8, 4, (44, 46, 50, 255), 8)
    tw.d.rectangle([0, 0, 7, 3], outline=(18, 18, 20, 255), width=0.4)
    circ(tw.d, 4, 2, 0.9, fill=(20, 20, 22, 255))
    A["tow"] = tw.commit()
    s = hp(124, 8, (20, 20, 22, 255), 3)
    for x in np.arange(1.0, 123, 1.4):
        s.d.rectangle([x, 1.0, x + 0.7, 7.0], fill=(6, 6, 7, 255))
    s.d.rectangle([0, 0, 123, 7], outline=(54, 54, 58, 255), width=0.4)
    A["scuttle"] = s.commit()
    # Flanks
    for key, barrel in (("handle_f", True), ("handle_r", False)):
        h = hp(28, 9, (0, 0, 0, 0), 8)
        h.d.rectangle([0, 0, 27, 8], fill=(16, 16, 18, 255), outline=(60, 62, 66, 255), width=0.3)
        h.d.rectangle([2.5, 3.0, 17.5, 5.6], fill=(8, 8, 9, 255))
        if barrel:
            circ(h.d, 4.6, 4.4, 1.6, fill=(190, 194, 200, 255), outline=(60, 62, 66, 255), width=0.3)
            h.d.line([4.6, 3.6, 4.6, 5.2], fill=(30, 30, 32, 255), width=0.3)
        A[key] = h.commit()
    fl = hp(16, 14, (0, 0, 0, 0), 6)
    fl.d.rectangle([0, 0, 15, 13], fill=(54, 56, 60, 255))
    fl.d.rectangle([1, 1, 14, 12], outline=(20, 20, 22, 255), width=0.3)
    circ(fl.d, 8, 7, 3.4, fill=(36, 38, 42, 255), outline=(150, 154, 160, 255), width=0.3)
    A["flap"] = fl.commit()
    # Tail
    A["tail_amber"] = lens_art(13, 20, (236, 148, 34, 255), "rib")
    A["tail_red"] = lens_art(18, 20, (192, 28, 26, 255), "rib")
    A["tail_rev"] = tail_rev_art()
    A["b190"] = txt_panel("190 E", 24, 5, 4.6, CHR)
    A["b20"] = txt_panel("2.0", 12, 5, 4.6, CHR)
    A["ring"] = hp(20, 20, (0, 0, 0, 0), 8)
    star(A["ring"].d, 9.5, 9.5, 8.4, CHR, 1.2)
    A["ring"].commit()
    A["lock"] = hp(8, 3, (172, 176, 182, 255), 8)
    circ(A["lock"].d, 4, 1.5, 0.9, fill=(30, 30, 32, 255))
    A["lock"].commit()
    # Interior art
    art_190e_interior(v)


def mirrors_190e(v, B):
    """Door mirrors on a black stalk each, the housings in the body colour; the driver's is the larger, as on the W201."""
    z = v["roof"][0][0] - 0.10
    r = B.ring(z)
    for sx, name, k in ((1, "mirror_l", 1.0), (-1, "mirror_r", 0.84)):
        xi = r[2][0] - 0.005
        y0 = r[2][1] + 0.012
        box(name, (min(sx * xi, sx * (xi + 0.06)), y0, z - 0.035), (max(sx * xi, sx * (xi + 0.06)), y0 + 0.032, z + 0.03), "black")
        x1 = xi + 0.05
        hx0, hx1 = sorted((sx * x1, sx * (x1 + 0.125 * k)))
        hh, hd = 0.105 * k, 0.05 * k
        box(name, (hx0, y0 + 0.004, z - hd), (hx1, y0 + 0.004 + hh, z + hd * 0.8), "paint", skip=("z-",))
        box(name, (hx0 + 0.004, y0 + 0.004 + hh, z - hd + 0.01), (hx1 - 0.004, y0 + 0.012 + hh, z + hd * 0.8 - 0.01), "black", skip=("y-",))
        box(name, (hx0 + 0.004, y0 - 0.004, z - hd + 0.01), (hx1 - 0.004, y0 + 0.004, z + hd * 0.8 - 0.01), "black", skip=("y+",))
        xa, xb = (hx1 - 0.012, hx0 + 0.012) if sx > 0 else (hx0 + 0.012, hx1 - 0.012)
        za, zb = (z - hd - 0.002 + (0.02 if sx < 0 else 0.0), z - hd - 0.002 + (0.0 if sx < 0 else 0.02))
        Q(name + "_glass", [V(xa, y0 + 0.014, za), V(xb, y0 + 0.014, zb), V(xb, y0 + hh - 0.006, zb), V(xa, y0 + hh - 0.006, za)],
          [P_MIRROR.uv(0, 0), P_MIRROR.uv(1, 0), P_MIRROR.uv(1, 1), P_MIRROR.uv(0, 1)], (0, 0, -1))


def brake_190e():
    brake_944(0.305, "rotor_m", "caliper_m", "dark_steel")


def star3d(part, c, ro=0.052, ri=0.045, depth=0.008, n=18, mat="chrome"):
    """The three-pointed star in its ring, standing in the plane x-y facing +z."""
    cx, cy, cz = c
    P = lambda r, a, z: V(cx + r * math.cos(a), cy + r * math.sin(a), cz + z)
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        am = (a0 + a1) / 2
        for z, o in ((depth, 1), (-depth, -1)):
            Q(part, [P(ri, a0, z), P(ro, a0, z), P(ro, a1, z), P(ri, a1, z)], MAT[mat], (0, 0, o))
        for r_, o in ((ro, 1), (ri, -1)):
            Q(part, [P(r_, a0, -depth), P(r_, a1, -depth), P(r_, a1, depth), P(r_, a0, depth)], MAT[mat], V(math.cos(am), math.sin(am), 0) * o)
    for deg in (90, 210, 330):
        a = math.radians(deg)
        for z, o in ((depth * 0.8, 1), (-depth * 0.8, -1)):
            pts = [V(cx, cy, cz + z), P(ri, a - 0.34, z), P(ri, a, z), P(ri, a + 0.34, z)]
            Q(part, pts, MAT[mat], (0, 0, o))
        pass


def details_190e(v, B):
    """Mercedes-Benz 190 E: chrome radiator shell with the star on it, wide lamps, grey cladding, four-door flanks, ribbed tail lamps."""
    A = M
    zn, zt = B.z_nose, B.z_tail
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    d0, d1 = v["doors"]
    f = zn + 0.006
    w = B.width(zn) + 0.012
    # Radiator shell with its slatted grille, and the star standing on top of it
    box("body", (-0.29, 0.50, zn - 0.02), (0.29, 0.775, zn + 0.035), "chrome", skip=("z-", "y-"), mats={"z+": A["grille"]})
    box("body", (-0.305, 0.768, zn - 0.02), (0.305, 0.782, zn + 0.042), "chrome")
    box("body", (-0.305, 0.50, zn - 0.02), (-0.292, 0.775, zn + 0.042), "chrome")
    box("body", (0.292, 0.50, zn - 0.02), (0.305, 0.775, zn + 0.042), "chrome")
    box("bonnet", (-0.032, 0.782, zn - 0.045), (0.032, 0.800, zn + 0.01), "chrome")
    star3d("bonnet", (0.0, 0.855, zn - 0.02))
    # Headlamps: main unit with the fog and high-beam lens inboard, the indicator wrapping the corner
    lamp("head", 0.31, 0.63, 0.555, 0.74, f, A["head_l"], sides=(1,))
    lamp("head", 0.31, 0.63, 0.555, 0.74, f, A["head_r"], sides=(-1,))
    lamp("ind", 0.63, 0.742, 0.555, 0.74, f, A["ind_f"])
    for sx in (1, -1):
        box("body", (min(sx * 0.30, sx * 0.745), 0.74, zn - 0.01), (max(sx * 0.30, sx * 0.745), 0.752, zn + 0.012), "chrome")
        box("body", (min(sx * 0.30, sx * 0.745), 0.543, zn - 0.01), (max(sx * 0.30, sx * 0.745), 0.555, zn + 0.012), "black")
    side_lamp("ind", lambda z, y: B.skin(z, y) + 0.004, zn - 0.005, zn - 0.14, 0.57, 0.73, A["ind_f"])
    beams(0.47, 0.65, f + 0.05)
    # Bumper: grey moulding with the rubber insert, the plate, the tow-eye cover and the slotted apron
    fb = bumper("bumper_front", zn, w, 0.225, 0.47, 1, "cladding", plate_tex=A["plate_f"])
    for x0, x1 in ((-w + 0.06, -0.30), (0.30, w - 0.06)):
        zquad("bumper_front", x0, x1, 0.315, 0.375, fb + 0.002, A["rub"], 1)
    zquad("bumper_front", -0.30, 0.30, 0.425, 0.455, fb + 0.002, A["rub"], 1)
    zquad("bumper_front", 0.46, 0.54, 0.395, 0.435, fb + 0.003, A["tow"], 1)
    box("bumper_front", (-0.62, 0.17, zn - 0.08), (0.62, 0.225, zn + 0.05), "black", mats={"z+": A["apron"]})
    # Bonnet: the raised centre running up from the grille, washer jets and the scuttle grille
    z0, z1 = zn - 0.06, z_cowl + 0.20
    zs = [z0 + (z1 - z0) * i / 6 for i in range(7)]
    for sx in (1, -1):
        for (xa, ha), (xb, hb) in (((0.0, 0.016), (0.12, 0.016)), ((0.12, 0.016), (0.20, 0.0))):
            for za, zb in zip(zs, zs[1:]):
                pts = [V(sx * xa, deck_y(B, za, xa) + ha, za), V(sx * xa, deck_y(B, zb, xa) + ha, zb), V(sx * xb, deck_y(B, zb, xb) + hb, zb), V(sx * xb, deck_y(B, za, xb) + hb, za)]
                paint("bonnet", pts, (0, 1, 0), lining=None)
    for sx in (1, -1):
        x, z = sx * 0.34, z_cowl + 0.26
        y = deck_y(B, z, x)
        box("bonnet", (x - 0.012, y, z - 0.008), (x + 0.012, y + 0.012, z + 0.008), "black")
        box("bonnet", (x - 0.004, y + 0.012, z - 0.004), (x + 0.004, y + 0.017, z + 0.004), "steel")
    zc0, zc1 = z_cowl + 0.075, z_cowl + 0.012
    patch("body", lambda u, w_: V((u - 0.5) * 1.20, deck_y(B, zc0 + (zc1 - zc0) * w_, (u - 0.5) * 1.20) + 0.007, zc0 + (zc1 - zc0) * w_), 8, 1, A["scuttle"], (0, 1, 0))
    for x, y, z in ANCH["wipers"][:1]:
        cyl("body", (x, y - 0.012, z), 1, 0.017, 0.03, 8, "black")
        cyl("body", (x, y + 0.006, z), 1, 0.008, 0.012, 8, "chrome")
    # Flanks: grey cladding with a bright top edge, shut lines on a four-door body, handles in recesses
    side_strip(B, 0.20, 0.40, zn - 0.36, zt + 0.36, "cladding", proud=0.014)
    side_strip(B, 0.40, 0.409, zn - 0.36, zt + 0.36, "chrome", proud=0.014)
    side_strip(B, 0.905, 0.925, v["roof"][0][0] - 0.05, v["roof"][3][0] + 0.05, "chrome", proud=0.006)
    for a in B.arches:
        arch_lip(B, a, "paint", 0.03, 0.008)
    for zh, key in ((d1 + 0.16, "handle_f"), (-0.86, "handle_r")):
        yh = B.ring(zh)[2][1] - 0.15
        for i, sx in enumerate((1, -1)):
            side_decal(B, B.side_part(zh)[i], zh + 0.19, zh - 0.09, yh - 0.045, yh + 0.045, A[key], sx, proud=0.0035)
    # The rear quarter light and the C-pillar
    glass_strip(B, z_rh + 0.0, z_rh - 0.03, 0.0, 1.0, "black", part=("body", "body"))
    glass_strip(B, d1 - 0.005, d1 - 0.05, 0.0, 1.0, "black")
    # Repeaters on the front wings
    side_lamp("ind", lambda z, y: B.skin(z, y) + 0.004, 1.84, 1.78, 0.60, 0.645, A["rep"])
    # Fuel flap on the right rear wing, the aerial beside it
    side_decal(B, "body", -1.80, -1.96, 0.70, 0.84, A["flap"], -1, proud=0.0062)
    ay = ip(-1.95, v["belt"]) + 0.015
    cyl("body", (-0.70, ay + 0.01, -1.95), 1, 0.012, 0.02, 8, "black")
    rod("body", (-0.70, ay + 0.02, -1.95), (-0.72, ay + 0.62, -2.10), 0.003, "steel", 4)
    # Roof drip rails and the sunroof's outline
    zs = sorted({z_header, z_rh} | {z for z in B.zs if z_rh < z < z_header}, reverse=True)
    for za, zb in zip(zs, zs[1:]):
        for sx in (1, -1):
            ra_, rb_ = B.ring(za)[3], B.ring(zb)[3]
            Q("body", [V(sx * (ra_[0] + 0.006), ra_[1] - 0.02, za), V(sx * (rb_[0] + 0.006), rb_[1] - 0.02, zb), V(sx * (rb_[0] + 0.006), rb_[1] + 0.002, zb), V(sx * (ra_[0] + 0.006), ra_[1] + 0.002, za)], MAT["chrome"], (sx, 0.2, 0))
    zsr = [0.10 - 0.62 * i / 7 for i in range(8)]
    for xa, xb in ((-0.31, -0.29), (0.29, 0.31)):
        for za, zb in zip(zsr, zsr[1:]):
            Q("body", [V(xa, roof_y(B, za, xa) + 0.009, za), V(xb, roof_y(B, za, xb) + 0.009, za), V(xb, roof_y(B, zb, xb) + 0.009, zb), V(xa, roof_y(B, zb, xa) + 0.009, zb)], MAT["seam"], (0, 1, 0))
    for zz in (zsr[0], zsr[-1]):
        Q("body", [V(-0.31, roof_y(B, zz, -0.31) + 0.009, zz), V(0.31, roof_y(B, zz, 0.31) + 0.009, zz), V(0.31, roof_y(B, zz - 0.02, 0.31) + 0.009, zz - 0.02), V(-0.31, roof_y(B, zz - 0.02, -0.31) + 0.009, zz - 0.02)], MAT["seam"], (0, 1, 0))
    # Tail: ribbed lamps across the corners, the plate between them, bumper with its rubber insert
    wr = B.width(zt) + 0.012
    rf = bumper("bumper_rear", zt, wr, 0.25, 0.47, -1, "cladding", plate_tex=None)
    for x0, x1 in ((-wr + 0.06, -0.30), (0.30, wr - 0.06)):
        zquad("bumper_rear", x0, x1, 0.315, 0.375, rf - 0.002, A["rub"], -1)
    box("bumper_rear", (-0.62, 0.20, zt - 0.07), (0.62, 0.25, zt + 0.05), "black")
    r = zt - 0.006
    lamp("ind", 0.62, 0.75, 0.60, 0.80, r, A["tail_amber"], -1)
    lamp("brake", 0.44, 0.62, 0.60, 0.80, r, A["tail_red"], -1)
    lamp("rev", 0.33, 0.44, 0.60, 0.80, r, A["tail_rev"], -1)
    zquad("body", -0.33, 0.33, 0.58, 0.82, r + 0.003, "black", -1)
    zquad("body", -0.26, 0.26, 0.62, 0.73, r, A["plate_r"], -1)
    for sx in (1, -1):
        box("body", (sx * 0.235 - 0.03, 0.745, zt - 0.014), (sx * 0.235 + 0.03, 0.775, zt + 0.004), "chrome")
    zquad("hatch", -0.045, 0.045, 0.85, 0.94, r, A["ring"], -1)
    zquad("hatch", 0.42, 0.66, 0.855, 0.905, r, A["b190"], -1)
    zquad("hatch", -0.62, -0.50, 0.855, 0.905, r, A["b20"], -1)
    zquad("hatch", -0.10, 0.10, 0.775, 0.805, r, A["lock"], -1)
    # Underneath: silencer, propshaft, tank, rear axle and the arms that locate it
    fl = v["sill"]
    exhaust_pipe(v, zt, x=-0.45)
    rod("exhaust", (-0.45, fl - 0.03, zt), (-0.45, fl - 0.085, zt - 0.10), 0.040, "chrome", 8)
    cyl("exhaust", (-0.45, fl - 0.03, zt + 1.20), 2, 0.085, 0.65, 10, "steel")
    cyl("body", (0.0, fl - 0.02, 0.0), 2, 0.032, 2.4, 8, "dark_steel")
    box("body", (-0.30, fl - 0.05, -1.32), (0.30, fl, -0.82), "dark_steel")
    ra = v["axles"][1]
    cyl("body", (0.0, fl - 0.045, ra), 2, 0.10, 0.20, 10, "steel")
    for sx in (1, -1):
        rod("body", (sx * 0.10, fl - 0.05, ra - 0.04), (sx * 0.62, v["R"] - 0.02, ra - 0.22), 0.016, "dark_steel", 5)
        rod("body", (sx * 0.10, fl - 0.05, ra + 0.04), (sx * 0.62, v["R"] - 0.02, ra + 0.22), 0.016, "dark_steel", 5)


def cluster_art_190e(lit):
    """Binnacle, 50 x 15 cm: the combined fuel, temperature and oil gauge at the left, the big speedometer, the rev counter and the clock."""
    face = (40, 26, 12, 255) if lit else (18, 19, 22, 255)
    ink = (255, 196, 100, 255) if lit else (224, 224, 216, 255)
    p = hp(50, 15, (8, 8, 9, 255) if not lit else (20, 12, 6, 255), 7)
    d = p.d

    def dial(cx, cy, r, sweep, labels, minor=0, red=None):
        circ(d, cx, cy, r + 0.5, fill=(70, 72, 76, 255) if not lit else (60, 40, 18, 255))
        circ(d, cx, cy, r, fill=face)
        n = len(labels)
        a0, a1 = sweep
        for i, lab in enumerate(labels):
            a = math.radians(a0 + (a1 - a0) * i / max(1, n - 1))
            col = (230, 60, 40, 255) if red is not None and i >= red and not lit else ink
            d.line([cx + (r - 1.1) * math.sin(a), cy - (r - 1.1) * math.cos(a), cx + (r - 0.25) * math.sin(a), cy - (r - 0.25) * math.cos(a)], fill=col, width=0.28)
            if lab:
                ptext(p, cx + (r - 2.3) * math.sin(a), cy - (r - 2.3) * math.cos(a), lab, r * 0.2 if r > 5 else r * 0.3, col)
            if minor and i < n - 1:
                for m in range(1, minor + 1):
                    b = a + math.radians((a1 - a0) / (n - 1) * m / (minor + 1))
                    d.line([cx + (r - 0.8) * math.sin(b), cy - (r - 0.8) * math.cos(b), cx + (r - 0.25) * math.sin(b), cy - (r - 0.25) * math.cos(b)], fill=ink, width=0.15)

    # Combined gauge: temperature over fuel, oil pressure beside them
    d.rectangle([0.3, 0.3, 12.7, 14.7], fill=(26, 27, 30, 255) if not lit else (40, 24, 10, 255), outline=(70, 72, 76, 255), width=0.3)
    dial(5.5, 4.5, 3.2, (-60, 60), ["C", "", "H"], red=2)
    ptext(p, 5.5, 6.2, "°C", 0.9, ink)
    dial(5.5, 10.5, 3.2, (-60, 60), ["E", "", "F"])
    ptext(p, 5.5, 12.2, "L", 0.9, ink)
    dial(10.4, 7.5, 2.0, (-60, 60), ["0", "", "5"])
    d.line([10.4, 7.5, 11.3, 6.4], fill=(240, 96, 30, 255), width=0.3)
    ptext(p, 10.4, 9.4, "OIL", 0.8, ink)
    dial(24.0, 7.5, 6.8, (-135, 135), ["0", "", "40", "", "80", "", "120", "", "160", "", "200", ""], minor=1)
    ptext(p, 24.0, 4.0, "km/h", 1.1, ink)
    ptext(p, 24.0, 2.0, "MERCEDES-BENZ", 0.9, ink)
    d.rectangle([21.4, 10.4, 26.6, 11.9], fill=(8, 8, 9, 255) if not lit else (20, 12, 6, 255), outline=(90, 92, 96, 255), width=0.2)
    ptext(p, 24.0, 11.2, "083472", 1.2, ink)
    dial(36.5, 7.5, 5.6, (-135, 135), ["0", "1", "2", "3", "4", "5", "6", "7"], minor=1, red=6)
    ptext(p, 36.5, 11.0, "x1000 min", 1.0, ink)
    # Clock
    circ(d, 46.0, 7.5, 3.9, fill=(70, 72, 76, 255) if not lit else (60, 40, 18, 255))
    circ(d, 46.0, 7.5, 3.4, fill=face)
    for i in range(12):
        a = math.radians(i * 30)
        d.line([46.0 + 2.6 * math.sin(a), 7.5 - 2.6 * math.cos(a), 46.0 + 3.2 * math.sin(a), 7.5 - 3.2 * math.cos(a)], fill=ink, width=0.2)
    d.line([46.0, 7.5, 44.9, 6.2], fill=ink, width=0.35)
    d.line([46.0, 7.5, 47.4, 5.2], fill=ink, width=0.25)
    # Warning lamps along the lower edge
    for x, col in ((14.2, (230, 40, 30)), (15.6, (230, 170, 30)), (17.0, (40, 200, 60)), (31.0, (40, 120, 230)), (32.4, (230, 40, 30)), (42.0, (230, 170, 30))):
        circ(d, x, 13.9, 0.45, fill=col + (255,) if not lit else (70, 40, 16, 255))
    return p.commit()


def zebrano(w, h, k=4, vertical=True):
    p = hp(w, h, (116, 82, 48, 255), k)
    rng = np.random.RandomState(7)
    for _ in range(int((w if vertical else h) * 1.2)):
        t = rng.uniform(0, w if vertical else h)
        col = (60, 38, 22, 255) if rng.rand() < 0.55 else (150, 112, 70, 255)
        if vertical:
            p.d.line([t, 0, t + rng.uniform(-0.6, 0.6), h], fill=col, width=rng.uniform(0.15, 0.5))
        else:
            p.d.line([0, t, w, t + rng.uniform(-0.6, 0.6)], fill=col, width=rng.uniform(0.15, 0.5))
    p.d.rectangle([0, 0, w - 1, h - 1], outline=(40, 26, 14, 255), width=0.3)
    return p.commit()


def art_190e_interior(v):
    A = M
    A["cluster"] = cluster_art_190e(False)
    A["cluster_lit"] = cluster_art_190e(True)
    for key, sz, col, seed in (("dash_top", (154, 22, 2), (34, 35, 38), 51), ("carpet", (32, 32, 3), (44, 44, 48), 52), ("headliner", (32, 32, 3), (110, 108, 102), 53)):
        t = hp(sz[0], sz[1], col + (255,), sz[2])
        _noise(t, col, 6, seed)
        A[key] = t
    dt = A["dash_top"]
    for x in np.arange(18, 62, 1.8):
        dt.d.rectangle([x, 17.5, x + 0.9, 20.5], fill=(12, 12, 13, 255))
    for x in np.arange(95, 135, 1.8):
        dt.d.rectangle([x, 17.5, x + 0.9, 20.5], fill=(12, 12, 13, 255))
    for yy in range(2, 12, 2):
        dt.d.line([66, yy, 88, yy], fill=(16, 16, 18, 255), width=0.5)
    dt.d.rectangle([66, 1, 88, 11], outline=(60, 60, 64, 255), width=0.3)
    dt.commit()
    A["carpet"].commit()
    A["headliner"].commit()
    wood = zebrano(48, 6)
    A["wood"] = wood
    # Dashboard face, 154 x 21.5 cm from the driver's end to the passenger's: round vents at the ends, the light switch, the glovebox
    f = hp(154, 22, (34, 35, 38, 255), 3)
    _noise(f, (34, 35, 38), 5, 54)
    d = f.d
    for cx in (7.0, 147.0):
        circ(d, cx, 7.5, 3.6, fill=(14, 14, 16, 255), outline=(150, 154, 160, 255), width=0.4)
        for yy in np.arange(5.0, 10.5, 1.0):
            d.line([cx - 3.0, yy, cx + 3.0, yy], fill=(60, 62, 66, 255), width=0.25)
    circ(d, 19.0, 12.0, 2.6, fill=(20, 20, 22, 255), outline=(130, 134, 140, 255), width=0.4)
    d.line([19.0, 12.0, 19.0, 9.8], fill=(230, 230, 224, 255), width=0.5)
    ptext(f, 19.0, 16.0, "OFF", 1.5, (200, 200, 196, 255))
    d.rectangle([34, 12.0, 54, 20.5], fill=(26, 27, 30, 255), outline=(70, 72, 76, 255), width=0.3)
    ptext(f, 44, 16.2, "FUSES", 1.6, (150, 150, 146, 255))
    circ(d, 62.0, 16.0, 1.4, fill=(150, 154, 160, 255), outline=(40, 40, 44, 255), width=0.3)
    d.rectangle([94, 1.0, 138, 21], fill=(38, 39, 42, 255), outline=(84, 86, 90, 255), width=0.5)
    d.rectangle([94, 0, 138, 4.5], fill=(116, 82, 48, 255))
    for x in np.arange(95, 138, 1.4):
        d.line([x, 0.2, x + 0.4, 4.3], fill=(60, 38, 22, 255) if int(x * 3) % 3 else (150, 112, 70, 255), width=0.25)
    circ(d, 116, 13.0, 1.5, fill=(160, 164, 170, 255), outline=(50, 52, 56, 255), width=0.4)
    d.line([116, 11.8, 116, 14.2], fill=(40, 40, 44, 255), width=0.3)
    ptext(f, 116, 19.0, "GLOVE", 1.5, (110, 110, 106, 255))
    A["dash_face"] = f.commit()
    # Centre stack, 34 x 55 cm: vents, switches with the hazard triangle, radio and cassette, heater controls, ashtray
    s = hp(34, 55, (30, 30, 33, 255), 4)
    d = s.d
    for x0 in (2.5, 18.5):
        d.rectangle([x0, 1.5, x0 + 13, 7.5], fill=(10, 10, 11, 255), outline=(90, 92, 96, 255), width=0.3)
        for yy in np.arange(2.4, 7.2, 1.0):
            d.line([x0 + 0.8, yy, x0 + 12.2, yy], fill=(48, 50, 54, 255), width=0.3)
    d.rectangle([1.5, 9.5, 32.5, 15.0], fill=(22, 22, 24, 255), outline=(70, 72, 76, 255), width=0.3)
    for i in range(6):
        x = 4.0 + i * 5.0
        if i == 2:
            d.polygon([(x + 2.5, 10.4), (x + 0.4, 14.0), (x + 4.6, 14.0)], fill=(210, 40, 36, 255))
        else:
            d.rectangle([x, 10.6, x + 4.0, 13.8], fill=(44, 46, 50, 255), outline=(100, 102, 106, 255), width=0.25)
            d.line([x + 1.0, 12.2, x + 3.0, 12.2], fill=(200, 200, 194, 255), width=0.3)
    d.rectangle([1.0, 17.0, 33.0, 28.5], fill=(16, 16, 18, 255), outline=(120, 124, 130, 255), width=0.4)
    d.rectangle([9.5, 18.5, 24.5, 22.5], fill=(34, 74, 58, 255), outline=(60, 62, 66, 255), width=0.3)
    ptext(s, 17.0, 20.6, "FM 93.4  BECKER", 1.6, (150, 236, 196, 255))
    for cx in (4.8, 29.2):
        circ(d, cx, 20.5, 2.2, fill=(40, 42, 46, 255), outline=(150, 154, 160, 255), width=0.3)
    d.rectangle([5.0, 24.6, 29.0, 26.4], fill=(4, 4, 5, 255), outline=(80, 82, 86, 255), width=0.3)
    for x in np.arange(3.0, 32, 2.6):
        d.rectangle([x, 27.0, x + 1.6, 27.9], fill=(150, 154, 160, 255))
    d.rectangle([1.0, 30.0, 33.0, 41.0], fill=(24, 24, 26, 255), outline=(70, 72, 76, 255), width=0.3)
    for cx in (6.5, 17.0, 27.5):
        circ(d, cx, 35.0, 3.6, fill=(18, 18, 20, 255), outline=(170, 174, 180, 255), width=0.4)
        circ(d, cx, 35.0, 2.6, fill=(40, 42, 46, 255))
        d.line([cx, 35.0, cx + 1.2, 32.8], fill=(230, 230, 224, 255), width=0.5)
    for x in (1.6, 31.4):
        d.rectangle([x - 0.5, 31.5, x + 0.9, 39.5], fill=(60, 62, 66, 255), outline=(130, 134, 140, 255), width=0.2)
    d.rectangle([0, 42.5, 33, 45.5], fill=(116, 82, 48, 255))
    for x in np.arange(0.5, 33, 1.3):
        d.line([x, 42.5, x + 0.3, 45.5], fill=(60, 38, 22, 255) if int(x * 3) % 3 else (150, 112, 70, 255), width=0.25)
    d.rectangle([5.0, 47.0, 29.0, 53.0], fill=(18, 18, 20, 255), outline=(100, 102, 106, 255), width=0.3)
    ptext(s, 17.0, 50.0, "ASH", 3.0, (150, 150, 146, 255))
    circ(d, 28.0, 50.0, 1.3, fill=(60, 62, 66, 255), outline=(150, 154, 160, 255), width=0.3)
    A["stack"] = s.commit()
    # Console top, 23 x 65 cm seen from above with the front at the top: oddments tray, wood round the gaiter, window switches
    c = hp(23, 65, (116, 82, 48, 255), 3)
    d = c.d
    rng = np.random.RandomState(9)
    for _ in range(26):
        x = rng.uniform(0, 23)
        d.line([x, 0, x + rng.uniform(-1, 1), 65], fill=(60, 38, 22, 255) if rng.rand() < 0.55 else (150, 112, 70, 255), width=rng.uniform(0.15, 0.5))
    d.rectangle([2.5, 3, 20.5, 14], fill=(24, 24, 26, 255), outline=(40, 26, 14, 255), width=0.5)
    circ(d, 11.5, 31.0, 7.2, fill=(20, 20, 22, 255), outline=(40, 26, 14, 255), width=0.5)
    for i, x in enumerate((3.5, 8.0, 12.5, 17.0)):
        d.rectangle([x, 43.0, x + 3.0, 49.0], fill=(26, 27, 30, 255), outline=(100, 102, 106, 255), width=0.25)
        d.line([x + 0.7, 46.0, x + 2.3, 46.0], fill=(210, 210, 204, 255), width=0.3)
    d.rectangle([2.0, 54, 21, 63], fill=(34, 35, 38, 255), outline=(40, 26, 14, 255), width=0.4)
    A["console"] = c.commit()
    # Steering wheel's centre, shift pattern, pedals, floor mat
    h = hp(14, 14, (14, 14, 16, 255), 8)
    star(h.d, 7, 7, 5.6, CHR, 0.7)
    circ(h.d, 7, 7, 6.6, outline=(120, 124, 130, 255), width=0.3)
    A["horn"] = h.commit()
    t = hp(10, 10, (0, 0, 0, 0), 10)
    circ(t.d, 5, 5, 4.8, fill=(16, 16, 18, 255), outline=(150, 154, 160, 255), width=0.25)
    t.d.line([2.7, 2.6, 2.7, 7.4], fill=(220, 220, 214, 255), width=0.3)
    t.d.line([5.0, 2.6, 5.0, 7.4], fill=(220, 220, 214, 255), width=0.3)
    t.d.line([7.3, 2.6, 7.3, 7.4], fill=(220, 220, 214, 255), width=0.3)
    t.d.line([2.7, 5.0, 7.3, 5.0], fill=(220, 220, 214, 255), width=0.3)
    for k, (x, y) in {"1": (2.7, 1.9), "3": (5.0, 1.9), "5": (7.3, 1.9), "2": (2.7, 8.1), "4": (5.0, 8.1), "R": (7.3, 8.1)}.items():
        ptext(t, x, y, k, 1.1, (240, 240, 236, 255))
    A["pattern"] = t.commit()
    t = hp(8, 10, (22, 22, 24, 255), 8)
    for y in np.arange(1.0, 10, 1.4):
        t.d.rectangle([0.8, y, 7.2, y + 0.6], fill=(52, 52, 56, 255))
    t.d.rectangle([0, 0, 7, 9], outline=(110, 112, 116, 255), width=0.35)
    A["pedal"] = t.commit()
    t = hp(40, 56, (40, 40, 44, 255), 3)
    _noise(t, (42, 42, 46), 6, 55)
    t.d.rectangle([1, 1, 38, 54], outline=(80, 80, 84, 255), width=0.5)
    ptext(t, 20, 47, "MERCEDES-BENZ", 3.2, (170, 170, 166, 255))
    A["mat"] = t.commit()
    tp = hp(80, 8, (150, 154, 160, 255), 3)
    for x in np.arange(2, 78, 2.2):
        tp.d.line([x, 1.5, x, 6.5], fill=(110, 114, 120, 255), width=0.3)
    ptext(tp, 40, 4.2, "MERCEDES-BENZ", 3.6, (30, 30, 34, 255))
    A["tread_plate"] = tp.commit()
    # Seats: pleated cloth centres between smooth bolsters, a map pocket
    for key, w, h_ in (("seat_cush", 35, 46), ("seat_back", 35, 55), ("seat_head", 24, 15)):
        t = hp(w, h_, (66, 68, 76, 255), 3)
        for y in np.arange(0, h_, 2.4):
            t.d.line([0, y, w, y], fill=(44, 46, 54, 255), width=0.5)
            t.d.line([0, y + 0.6, w, y + 0.6], fill=(84, 86, 94, 255), width=0.3)
        for x in np.arange(0, w, 3.0):
            t.d.line([x, 0, x, h_], fill=(60, 62, 70, 255), width=0.12)
        A[key] = t.commit()
    t = hp(24, 15, (36, 36, 40, 255), 3)
    for x in np.arange(0, 24, 1.2):
        t.d.line([x, 0, x, 15], fill=(60, 60, 66, 255), width=0.2)
    t.d.rectangle([0, 0, 23, 14], outline=(70, 70, 76, 255), width=0.5)
    A["pocket"] = t.commit()
    # Parcel shelf: speaker grilles and the first-aid kit's recess
    t = hp(140, 23, (84, 84, 88, 255), 3)
    _noise(t, (84, 84, 88), 5, 56)
    for cx in (28, 112):
        t.d.rectangle([cx - 14, 3, cx + 14, 19], fill=(14, 14, 16, 255), outline=(50, 50, 54, 255), width=0.4)
        for y in np.arange(4.0, 19, 1.0):
            t.d.line([cx - 13.5, y, cx + 13.5, y], fill=(40, 40, 44, 255), width=0.25)
    t.d.rectangle([62, 4, 78, 18], fill=(150, 20, 20, 255), outline=(60, 60, 64, 255), width=0.4)
    t.d.line([70, 6, 70, 16], fill=(240, 240, 236, 255), width=1.0)
    t.d.line([65, 11, 75, 11], fill=(240, 240, 236, 255), width=1.0)
    A["shelf"] = t.commit()
    # Door cards, front at the left of the picture
    for key, w, h_, k in (("door_f", 93, 68, 3), ("door_r", 76, 68, 3)):
        t = hp(w, h_, (50, 50, 54, 255), k)
        _noise(t, (52, 52, 56), 5, 57)
        d = t.d
        d.rectangle([0, 0, w - 1, 5], fill=(24, 24, 26, 255))
        d.line([0, 5.5, w, 5.5], fill=(190, 194, 200, 255), width=0.4)
        d.rectangle([2, 10, w - 3, 14.5], fill=(116, 82, 48, 255))
        rng = np.random.RandomState(11)
        for _ in range(int(w * 0.8)):
            x = rng.uniform(2, w - 3)
            d.line([x, 10, x + rng.uniform(-0.5, 0.5), 14.5], fill=(60, 38, 22, 255) if rng.rand() < 0.55 else (150, 112, 70, 255), width=rng.uniform(0.15, 0.4))
        d.rectangle([w - 14, 17, w - 6, 19], fill=(12, 12, 13, 255))
        d.rectangle([4, 24, w - 5, 40], fill=(44, 44, 48, 255), outline=(30, 30, 33, 255), width=0.4)
        d.rectangle([w * 0.30, 28, w * 0.58, 35], fill=(14, 14, 16, 255), outline=(70, 72, 76, 255), width=0.4)
        circ(d, w * 0.20, 31.0, 2.2, fill=(160, 164, 170, 255), outline=(40, 40, 44, 255), width=0.3)
        d.line([w * 0.20, 31.0, w * 0.20 + 2.6, 29.0], fill=(200, 204, 210, 255), width=0.6)
        d.rectangle([w * 0.66, 30, w * 0.74, 33], fill=(186, 190, 196, 255), outline=(40, 40, 44, 255), width=0.3)
        d.rectangle([4, 43, w * 0.62, 59], fill=(36, 36, 40, 255), outline=(20, 20, 22, 255), width=0.5)
        d.line([4, 45.5, w * 0.62, 45.5], fill=(80, 80, 86, 255), width=0.5)
        d.rectangle([w * 0.68, 44, w - 6, 58], fill=(14, 14, 16, 255), outline=(60, 60, 64, 255), width=0.4)
        for y in np.arange(45.0, 58, 1.1):
            d.line([w * 0.68 + 1, y, w - 7, y], fill=(40, 40, 44, 255), width=0.25)
        d.rectangle([0, 62, w - 1, h_ - 1], fill=(40, 40, 44, 255))
        A[key] = t.commit()

def steering_190e(rim=0.185, horn=None, spokes=None, hub=(0.082, 0.066)):
    """Four-spoke wheel in its own plane: padded rim, two broad spokes either side and two below, the big centre with the star."""
    n = 22
    sec = [(math.cos(k * math.pi / 3) * 0.0185, math.sin(k * math.pi / 3) * 0.0185) for k in range(7)]
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        for (dr0, dz0), (dr1, dz1) in zip(sec, sec[1:]):
            r0, r1 = rim + dr0, rim + dr1
            Q("steering", [V(r0 * math.cos(a0), r0 * math.sin(a0), dz0), V(r0 * math.cos(a1), r0 * math.sin(a1), dz0),
                           V(r1 * math.cos(a1), r1 * math.sin(a1), dz1), V(r1 * math.cos(a0), r1 * math.sin(a0), dz1)], MAT["black"],
              V(math.cos((a0 + a1) / 2) * (dr0 + dr1), math.sin((a0 + a1) / 2) * (dr0 + dr1), dz0 + dz1))
    for ang, w1, w0 in spokes or ((-8, 0.016, 0.030), (188, 0.016, 0.030), (-62, 0.015, 0.028), (-118, 0.015, 0.028)):
        a = math.radians(ang)
        ux, uy = math.cos(a), math.sin(a)
        px, py = -uy, ux
        p0, p1 = V(ux * 0.05, uy * 0.05, 0), V(ux * (rim - 0.012), uy * (rim - 0.012), 0)
        pts = [p0 + V(px, py, 0) * w0, p0 - V(px, py, 0) * w0, p1 - V(px, py, 0) * w1, p1 + V(px, py, 0) * w1]
        for zc, o in ((-0.011, -1), (0.011, 1)):
            Q("steering", [q + V(0, 0, zc) for q in pts], MAT["black"], (0, 0, o))
        for k in range(4):
            q0, q1 = pts[k], pts[(k + 1) % 4]
            Q("steering", [q0 + V(0, 0, -0.011), q1 + V(0, 0, -0.011), q1 + V(0, 0, 0.011), q0 + V(0, 0, 0.011)], MAT["black"], V(*(q0 + q1)[:2], 0) / 2 - (p0 + p1) / 2)
    hx, hy = hub
    box("steering", (-hx, -hy, -0.032), (hx, hy, 0.02), "black", skip=("z-",))
    box("steering", (-hx - 0.006, -hy - 0.004, 0.012), (hx + 0.006, hy + 0.004, 0.020), "black")
    r_ = hy - 0.006
    Q("steering", [V(r_, -r_, -0.0325), V(-r_, -r_, -0.0325), V(-r_, r_, -0.0325), V(r_, r_, -0.0325)], (horn or M["horn"]).corners(), (0, 0, -1))


def belt_worn(i, x, cushion, z, hw, top=None):
    outer = 1 if x >= 0 else -1
    a = V(*top) if top else V(x + outer * (hw + 0.03), cushion + 0.60, z - 0.30)
    b = V(x - outer * (hw - 0.02), cushion + 0.06, z - 0.02)
    for p0, p1 in ((a, b), (V(x + outer * (hw - 0.01), cushion + 0.07, z - 0.05), b)):
        Q("belt_worn_%d" % i, [p0 + V(0, 0, 0.09), p0 + V(0, 0, 0.14), p1 + V(0, 0, 0.14 + 0.05), p1 + V(0, 0, 0.09 + 0.05)], MAT["black"])
    box("body", (x - outer * (hw - 0.01) - 0.012, cushion - 0.01, z - 0.10), (x - outer * (hw - 0.01) + 0.012, cushion + 0.07, z - 0.07), "black")


def seat_190e(i, x, cushion, z, floor, hw=0.235, wide=None, art=None, vin="leather9"):
    """Front or rear seat: pleated cloth centre, smooth bolsters, a separate head restraint on posts, rails and a map pocket."""
    A = art or M
    outer = 1 if x >= 0 else -1
    xl, xr = (x - hw, x + hw) if wide is None else (wide[0], wide[1])
    box("body", (xl, max(floor + 0.03, cushion - 0.14), z - 0.24), (xr, cushion - 0.012, z + 0.26), vin, skip=("y+",))
    flat("body", xl + 0.07, xr - 0.07, z - 0.22, z + 0.24, cushion + 0.001, A["seat_cush"])
    for xa, xb in ((xl, xl + 0.07), (xr - 0.07, xr)):
        box("body", (xa, cushion - 0.012, z - 0.22), (xb, cushion + 0.035, z + 0.25), vin)
    box("body", (xl + 0.07, cushion - 0.012, z + 0.24), (xr - 0.07, cushion + 0.012, z + 0.27), vin)
    if wide is None:
        for rx in (x - 0.15, x + 0.15):
            box("body", (rx - 0.012, floor, z - 0.30), (rx + 0.012, floor + 0.03, z + 0.22), "steel")
        for dx in (-0.15, 0.15):
            box("body", (x + dx - 0.02, floor + 0.03, z + 0.18), (x + dx + 0.02, cushion - 0.14, z + 0.22), "dark_steel")
    slab("body", (x if wide is None else (xl + xr) / 2, cushion - 0.02, z - 0.22), ((x if wide is None else (xl + xr) / 2), cushion + 0.56, z - 0.36), (xr - xl) / 2, 0.10, vin, A["seat_back"])
    if wide is None:
        for sd in (1, -1):
            slab("body", (x + sd * (hw - 0.032), cushion + 0.04, z - 0.20), (x + sd * (hw - 0.032), cushion + 0.50, z - 0.315), 0.032, 0.15, vin)
        Q("body", [V(x + 0.10, cushion + 0.18, z - 0.372), V(x - 0.10, cushion + 0.18, z - 0.372), V(x - 0.10, cushion + 0.33, z - 0.372), V(x + 0.10, cushion + 0.33, z - 0.372)], A["pocket"].corners(), (0, 0, -1))
        cyl("body", (x + outer * (hw + 0.012), cushion + 0.04, z - 0.18), 0, 0.03, 0.022, 10, "black")
        cyl("body", (x + outer * (hw + 0.025), cushion + 0.04, z - 0.18), 0, 0.011, 0.004, 8, "chrome")
        rod("body", (x - outer * 0.10, floor + 0.015, z + 0.20), (x - outer * 0.10, floor + 0.015, z + 0.34), 0.008, "chrome", 5)
    heads = [x] if wide is None else [(xl + xr) / 2 - 0.30, (xl + xr) / 2 + 0.30]
    for hx in heads:
        for dx in (-0.06, 0.06):
            rod("body", (hx + dx, cushion + 0.52, z - 0.34), (hx + dx, cushion + 0.63, z - 0.37), 0.006, "chrome", 5)
        slab("body", (hx, cushion + 0.60, z - 0.37), (hx, cushion + 0.78, z - 0.395), 0.115, 0.085, vin, A["seat_head"])
    if wide is not None:
        # Fold-down centre armrest and the bench's seam between the two seats
        box("body", (-0.10, cushion + 0.20, z - 0.34), (0.10, cushion + 0.31, z - 0.20), vin)
        box("body", (-0.10, cushion + 0.31, z - 0.34), (0.10, cushion + 0.32, z - 0.20), "dark_steel")
    return hw


def door_card_190e(B, part, sd, zf, zr, art, yb=0.20, nv=6, crank=True):
    """A trim card on the inside of a door (or of the body, for the rear doors) with its armrest, pull handle and winder."""
    zk = sorted({zf, zr} | {z for z in B.zs if zr < z < zf}, reverse=True)
    yt = lambda z: B.ring(z)[2][1] - 0.025
    X_ = lambda z, y: sd * (B.skin(z, y) - 0.045)
    for za, zb in zip(zk, zk[1:]):
        ua, ub = ((za - zr) / (zf - zr), (zb - zr) / (zf - zr)) if sd > 0 else ((zf - za) / (zf - zr), (zf - zb) / (zf - zr))
        for j in range(nv):
            ta, tb = j / nv, (j + 1) / nv
            ya0, ya1 = yb + (yt(za) - yb) * ta, yb + (yt(za) - yb) * tb
            yb0, yb1 = yb + (yt(zb) - yb) * ta, yb + (yt(zb) - yb) * tb
            pts = [V(X_(za, ya0), ya0, za), V(X_(zb, yb0), yb0, zb), V(X_(zb, yb1), yb1, zb), V(X_(za, ya1), ya1, za)]
            Q(part, pts, [art.uv(ua, ta), art.uv(ub, ta), art.uv(ub, tb), art.uv(ua, tb)], (-sd, 0, 0))
    # The card's art is 68 cm tall for the height between sill and belt: armrest and handle sit at fractions of it
    zm = (zf + zr) / 2
    h_card = yt(zm) - yb
    y_arm = yb + h_card * (1 - 31.0 / 68)
    xin = X_(zm, y_arm)
    xa, xb = sorted((xin, xin - sd * 0.06))
    box(part, (xa, y_arm - 0.035, zr + 0.10), (xb, y_arm + 0.01, zf - 0.30), "plastic", skip=("x+" if sd < 0 else "x-",))
    xa2, xb2 = sorted((xin - sd * 0.002, xin - sd * 0.05))
    box(part, (xa2, y_arm + 0.01, zm - 0.05), (xb2, y_arm + 0.021, zm + 0.09), "black")
    # Chrome release lever and the window winder
    cx0, cx1 = sorted((xin + sd * 0.002, xin - sd * 0.016))
    zl = zf - (zf - zr) * (0.66 + 0.04) if sd < 0 else zr + (zf - zr) * (0.66 + 0.04)
    box(part, (cx0, y_arm - 0.012, zl - 0.03), (cx1, y_arm + 0.002, zl + 0.03), "chrome")
    if crank:
        zc = zf - (zf - zr) * 0.20 if sd < 0 else zr + (zf - zr) * 0.20
        xc = X_(zc, y_arm + 0.02)
        cyl(part, (xc - sd * 0.004, y_arm + 0.015, zc), 0, 0.022, 0.012, 10, "chrome")
        rod(part, (xc - sd * 0.01, y_arm + 0.015, zc), (xc - sd * 0.045, y_arm + 0.015, zc), 0.006, "chrome", 5)
        rod(part, (xc - sd * 0.045, y_arm + 0.015, zc), (xc - sd * 0.045, y_arm - 0.03, zc), 0.007, "black", 5)
    # Lock pin on the sill of the glass
    zp = zf - (zf - zr) * 0.10 if sd < 0 else zr + (zf - zr) * 0.10
    yp = yt(zp)
    rod(part, (X_(zp, yp), yp, zp), (X_(zp, yp), yp + 0.03, zp), 0.0055, "chrome", 5)


def dash_190e(v, B, sx, belt_y):
    """The W201's slim dashboard: a padded top, the face with the round vents, a hooded binnacle, the stack down to the console."""
    A = M
    Zf = Z_DASH_M
    zc = v["roof"][0][0]
    xe = B.skin(Zf, 0.80) - 0.045
    y0, y1 = 0.70, 0.915
    # Top pad
    zb_ = zc - 0.02
    patch("body", lambda u, w: V(xe * (1 - 2 * u), y1 + 0.012 * w, Zf + (zb_ - Zf) * w), 6, 3, A["dash_top"], (0, 1, 0))
    # Face and the soffit under it, front wall of the footwell
    Q("body", [V(xe, y0, Zf), V(-xe, y0, Zf), V(-xe, y1 + 0.001, Zf), V(xe, y1 + 0.001, Zf)], A["dash_face"].corners(), (0, 0, -1))
    Q("body", [V(xe, y0, Zf), V(-xe, y0, Zf), V(-xe, y0, zc - 0.03), V(xe, y0, zc - 0.03)], MAT["black"], (0, -1, 0))
    Q("body", [V(xe, y1 + 0.012, zb_), V(-xe, y1 + 0.012, zb_), V(-xe, y1 + 0.012, zb_), V(xe, y1 + 0.012, zb_)], MAT["black"], (0, 0, -1))
    for sd in (1, -1):
        Q("body", [V(sd * xe, y0, Zf), V(sd * xe, y0, zc - 0.03), V(sd * xe, y1 + 0.012, zb_), V(sd * xe, y1, Zf)], MAT["plastic"], (-sd, 0, 0))
    # Instrument binnacle: the panel set back under a hood with a lip, cheeks either side
    cz = Zf - 0.008
    cluster_944(V(sx, 0.955, cz), 12.0, (A["cluster"], A["cluster_lit"]), CL190, 0.25, 0.075, A["horn"])
    hxl, hxr = sx - 0.275, sx + 0.275
    yh = 1.064
    zh0, zh1 = Zf - 0.045, Zf + 0.17
    Q("body", [V(hxr, yh, zh0), V(hxl, yh, zh0), V(hxl, yh + 0.004, zh1), V(hxr, yh + 0.004, zh1)], MAT["plastic"], (0, 1, 0))
    Q("body", [V(hxr, yh - 0.03, zh0), V(hxl, yh - 0.03, zh0), V(hxl, yh, zh0), V(hxr, yh, zh0)], MAT["black"], (0, 0, -1))
    for xx, sd in ((hxr, 1), (hxl, -1)):
        Q("body", [V(xx, y1, zh0 + 0.02), V(xx, yh, zh0), V(xx, yh + 0.004, zh1), V(xx, y1, zh1)], MAT["plastic"], (sd, 0, 0))
        Q("body", [V(xx, y1, zh0 + 0.02), V(xx, y1, zh1), V(xx, yh + 0.004, zh1), V(xx, yh, zh0)], MAT["black"], (-sd, 0, 0))
    Q("body", [V(hxr, y1, zh1), V(hxl, y1, zh1), V(hxl, yh + 0.004, zh1), V(hxr, yh + 0.004, zh1)], MAT["plastic"], (0, 0, 1))
    # Column cowl under the binnacle and the ignition lock on the dash beside it
    box("body", (sx - 0.095, 0.70, Zf - 0.075), (sx + 0.095, 0.795, Zf + 0.002), "plastic", skip=("z+",))
    cyl("body", (sx - 0.115, 0.775, Zf - 0.006), 2, 0.016, 0.012, 10, "chrome")
    cyl("body", (sx - 0.115, 0.775, Zf - 0.0125), 2, 0.007, 0.002, 8, "black")
    # Centre stack, protruding a little from the face and running down to the console
    sw = 0.17
    box("body", (-sw, 0.36, Zf - 0.012), (sw, y1, zc - 0.05), "plastic", skip=("z-",))
    Q("body", [V(sw, 0.36, Zf - 0.0125), V(-sw, 0.36, Zf - 0.0125), V(-sw, y1, Zf - 0.0125), V(sw, y1, Zf - 0.0125)], A["stack"].corners(), (0, 0, -1))
    return xe


def interior_190e(v, B):
    A = M
    W, sill = v["W"], v["sill"]
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    belt_y = ip(z_cowl, v["belt"])
    floor = v.get("floor", sill + 0.05)
    seats = v["seats"]
    sx, scush, sz = seats[0]
    iw = lambda z, y=0.30: B.skin(z, y) - 0.03
    back = min(s[2] for s in seats) - 0.42
    d0, d1 = v["doors"]
    zq = sorted({z_cowl - 0.03, back} | {z for z in B.zs if back < z < z_cowl - 0.03}, reverse=True)
    # Floor: carpet with the propshaft tunnel raised along its middle behind the front seats
    for za, zb in zip(zq, zq[1:]):
        Q("body", [V(-iw(za), floor, za), V(iw(za), floor, za), V(iw(zb), floor, zb), V(-iw(zb), floor, zb)], A["carpet"].corners(), (0, 1, 0))
    box("body", (-0.115, floor, back + 0.02), (0.115, floor + 0.12, z_cowl - 0.03), "carpet", mats={"y+": A["carpet"]}, skip=("y-", "z-", "z+"))
    box("body", (-0.10, floor + 0.12, back + 0.02), (0.10, floor + 0.20, -0.62), "carpet", skip=("y-", "z+"))
    flat("body", sx - 0.20, sx + 0.20, -0.06, 0.50, floor + 0.004, A["mat"])
    flat("body", -sx - 0.20, -sx + 0.20, -0.06, 0.50, floor + 0.004, A["mat"])
    Q("body", [V(-iw(z_cowl - 0.03), floor, z_cowl - 0.03), V(iw(z_cowl - 0.03), floor, z_cowl - 0.03), V(iw(z_cowl - 0.03), belt_y, z_cowl - 0.03), V(-iw(z_cowl - 0.03), belt_y, z_cowl - 0.03)], MAT["black"], (0, 0, -1))
    ybk = ip(back, v["belt"])
    Q("body", [V(-iw(back), floor, back), V(iw(back), floor, back), V(iw(back), ybk, back), V(-iw(back), ybk, back)], MAT["trim"], (0, 0, 1))
    # Parcel shelf behind the rear seat: speaker grilles and the first-aid kit
    ys0, ys1 = ip(back, v["belt"]) - 0.02, ip(z_base, v["belt"]) - 0.02
    Q("body", [V(iw(back, ys0), ys0, back), V(-iw(back, ys0), ys0, back), V(-iw(z_base, ys1), ys1, z_base), V(iw(z_base, ys1), ys1, z_base)], A["shelf"].corners(), (0, 1, 0))
    # Sill tread plates
    for sd in (1, -1):
        for za, zb in ((d0 - 0.05, d1 + 0.02), (d1 - 0.04, -1.0)):
            xo = iw((za + zb) / 2)
            Q("body", [V(sd * (xo - 0.085), floor + 0.012, za), V(sd * (xo - 0.085), floor + 0.012, zb), V(sd * (xo + 0.01), floor + 0.012, zb), V(sd * (xo + 0.01), floor + 0.012, za)],
              A["tread_plate"].corners() if sd > 0 else [A["tread_plate"].corners()[k] for k in (3, 2, 1, 0)], (0, 1, 0))
    # Dashboard, wheel, column and the stalk
    dash_190e(v, B, sx, belt_y)
    steering_190e(v.get("wheel_rim", 0.185))
    steer = V(sx, scush + 0.47, sz + 0.60)
    ANCH["steering"] = tuple(steer)
    ANCH["steering_tilt"] = v.get("steer_tilt", 22.0)
    rod("body", steer + V(0, -0.045, 0.07), (sx, 0.745, Z_DASH_M - 0.04), 0.040, "plastic", 10)
    for sd, yy in ((1, 0.80),):
        rod("body", (sx + 0.04, yy - 0.03, 0.606), (sx + 0.15, yy - 0.015, 0.575), 0.009, "black", 6)
        cyl("body", (sx + 0.155, yy - 0.014, 0.573), 0, 0.013, 0.018, 8, "black")
    pedals_944(v, sx, floor, z_cowl, A["pedal"])
    # Console: the tunnel's front, wood on top with the gaiter, gear lever and handbrake
    ct = floor + 0.12
    box("body", (-0.115, floor, -0.40), (0.115, ct, Z_DASH_M - 0.012), "plastic", skip=("y-", "y+", "z+"))
    flat("body", -0.115, 0.115, -0.05, 0.60, ct + 0.002, A["console"])
    box("body", (-0.115, ct - 0.004, -0.40), (0.115, ct, -0.05), "black", skip=("y-",))
    box("body", (-0.07, ct, -0.60), (0.07, ct + 0.06, -0.36), "leather9", skip=("y-",))
    ANCH["gear_pivot"] = (0.0, ct, sz + 0.34)
    ANCH["gear_len"] = v.get("lever_len", 0.24)
    ANCH["gear_pattern"] = (0.045, 0.05, 0.0)
    gp = ANCH["gear_pivot"]
    cyl("body", (gp[0], ct + 0.018, gp[2]), 1, 0.062, 0.036, 14, "black", r1=0.030)
    cyl("body", (gp[0], ct + 0.003, gp[2]), 1, 0.074, 0.006, 14, "chrome")
    L = ANCH["gear_len"]
    cyl("gear_lever", (0, (L - 0.03) / 2, 0), 1, 0.008, L - 0.03, 6, "chrome", caps=False)
    cyl("gear_lever", (0, L - 0.045, 0), 1, 0.020, 0.03, 10, "black", r1=0.029)
    cyl("gear_lever", (0, L - 0.02, 0), 1, 0.029, 0.022, 10, "black", r1=0.026)
    Q("gear_lever", [V(0.026, L - 0.0085, -0.026), V(-0.026, L - 0.0085, -0.026), V(-0.026, L - 0.0085, 0.026), V(0.026, L - 0.0085, 0.026)], A["pattern"].corners(), (0, 1, 0))
    ANCH["handbrake_pivot"] = (0.05, ct + 0.01, sz - 0.25)
    box("handbrake", (-0.006, -0.012, 0.0), (0.006, 0.01, 0.20), "steel")
    box("handbrake", (-0.016, -0.014, 0.17), (0.016, 0.024, 0.275), "black")
    box("handbrake", (-0.012, 0.024, 0.22), (0.012, 0.030, 0.265), "chrome")
    # Seats: two in front, the rear bench with its two head restraints and centre armrest
    hw = 0.235
    for i, (x, cushion, z) in enumerate(seats):
        if i < 2:
            seat_190e(i, x, cushion, z, floor, hw)
            belt_worn(i, x, cushion, z, hw)
    xr_, cr_, zr_ = seats[2]
    seat_190e(2, xr_, cr_, zr_, floor, hw, wide=(-abs(xr_) - hw, abs(xr_) + hw))
    for i in (2, 3):
        x, cushion, z = seats[i]
        belt_worn(i, x, cushion, z, hw)
    # Belt reels low on the B-pillar and the C-pillar
    for sd in (1, -1):
        for zr_, yr in ((-0.165, 0.62), (-1.10, 0.66)):
            xr = sd * (B.skin(zr_, yr) - 0.05)
            box("body", (min(xr, xr - sd * 0.02), yr - 0.07, zr_ - 0.03), (max(xr, xr - sd * 0.02), yr + 0.07, zr_ + 0.03), "black")
    # Door cards: fronts on the doors, rears on the body
    for i, sd in enumerate((1, -1)):
        door = ("door_l", "door_r")[i]
        door_card_190e(B, door, sd, d0 - 0.05, d1 + 0.04, A["door_f"])
        door_card_190e(B, "body", sd, d1 - 0.04, -1.0 + 0.02, A["door_r"])
        # B-pillar trim
        xp = sd * (B.skin(d1 + 0.02, 0.6) - 0.040)
        box("body", (min(xp, xp - sd * 0.012), floor + 0.30, d1 - 0.04), (max(xp, xp - sd * 0.012), belt_y + 0.05, d1 + 0.12), "black")
    # Headlining with the roof lamp, visors, grab handles
    za_, zb_ = z_header, z_rh
    zk = sorted({za_, zb_} | {z for z in B.zs if zb_ < z < za_}, reverse=True)
    cx = [-0.52, -0.34, -0.17, 0.0, 0.17, 0.34, 0.52]
    for za, zb in zip(zk, zk[1:]):
        for a in range(len(cx) - 1):
            pts = [V(cx[a], roof_y(B, za, cx[a]) - 0.03, za), V(cx[a + 1], roof_y(B, za, cx[a + 1]) - 0.03, za), V(cx[a + 1], roof_y(B, zb, cx[a + 1]) - 0.03, zb), V(cx[a], roof_y(B, zb, cx[a]) - 0.03, zb)]
            Q("body", pts, A["headliner"].corners(), (0, -1, 0))
    for sd in (1, -1):
        r = B.ring(z_header)
        xo = r[3][0] * 0.88
        Q("body", [V(sd * 0.52, roof_y(B, za_, 0.52) - 0.03, za_), V(sd * xo, roof_y(B, za_, xo) - 0.03, za_), V(sd * xo, roof_y(B, zb_, xo) - 0.03, zb_), V(sd * 0.52, roof_y(B, zb_, 0.52) - 0.03, zb_)], MAT["lining"], (0, -1, 0))
    yh = roof_y(B, z_header - 0.10, 0.0) - 0.034
    box("body", (-0.62, yh - 0.012, z_header - 0.0), (0.62, yh + 0.012, z_header + 0.06), "plastic")
    for sd in (1, -1):
        x = sd * 0.20
        box("body", (min(x - 0.025, x + 0.025), yh - 0.012, z_header - 0.34), (max(x - 0.025, x + 0.025), yh + 0.0, z_header - 0.30), "black")
    for sd, mirror in ((1, False), (-1, True)):
        xa, xb = sorted((sd * 0.12, sd * 0.58))
        yv = roof_y(B, z_header - 0.12, 0.35) - 0.034 - 0.016
        box("body", (xa, yv, z_header - 0.20), (xb, yv + 0.014, z_header - 0.04), "lining", mats={"y-": A["headliner"]})
        if mirror:
            flat("body", xa + 0.06, xb - 0.06, z_header - 0.17, z_header - 0.07, yv - 0.002, P_MIRROR, out=(0, -1, 0))
    yl = roof_y(B, z_header - 0.60, 0.0) - 0.034
    box("body", (-0.06, yl - 0.012, z_header - 0.62), (0.06, yl + 0.0, z_header - 0.54), "plastic")
    Q("body", [V(-0.045, yl - 0.0125, z_header - 0.60), V(0.045, yl - 0.0125, z_header - 0.60), V(0.045, yl - 0.0125, z_header - 0.56), V(-0.045, yl - 0.0125, z_header - 0.56)], MAT["lens"], (0, -1, 0))
    for sd, zs_ in ((1, (-0.10, -0.40)), (-1, (-0.10, -0.40)), (1, (-0.70, -0.98)), (-1, (-0.70, -0.98))):
        xg = sd * 0.60
        for zz in zs_:
            yg = roof_y(B, zz, 0.60) - 0.07
            rod("body", (xg, yg + 0.04, zz), (xg, yg, zz), 0.009, "plastic", 5)
        yg = roof_y(B, zs_[0], 0.60) - 0.07
        rod("body", (xg, yg, zs_[0]), (xg, yg, zs_[1]), 0.011, "plastic", 6)
    # Interior mirror on its stalk
    my = ip(z_header, v["roof"]) - 0.10
    mz = z_header + 0.10
    Q("mirror_in_glass", [V(0.10, my - 0.03, mz + 0.01), V(-0.10, my - 0.03, mz - 0.02), V(-0.10, my + 0.03, mz - 0.025), V(0.10, my + 0.03, mz + 0.005)],
      [P_MIRROR.uv(0, 0), P_MIRROR.uv(1, 0), P_MIRROR.uv(1, 1), P_MIRROR.uv(0, 1)], (0.2, -0.1, -1))
    box("body", (-0.11, my - 0.04, mz + 0.012), (0.11, my + 0.04, mz + 0.03), "black")
    box("body", (-0.112, my - 0.042, mz + 0.01), (0.112, my + 0.042, mz + 0.012), "plastic")
    rod("body", (0.0, my + 0.04, mz + 0.026), (0.0, my + 0.115, mz + 0.06), 0.008, "black", 5)
    ANCH["kmh_max"] = v.get("kmh_max", 220.0)
    ANCH["rpm_max"] = v.get("rpm_max", 7000.0)


VIEWS_190E = {
    "nose": ((1.4, 0.9, 3.9), (0.2, 0.55, 2.2), 30, 0.0),
    "nose_low": ((0.9, 0.5, 3.6), (0.0, 0.40, 2.2), 30, 0.0),
    "star": ((0.25, 1.05, 3.4), (0.0, 0.86, 2.2), 12, 0.0),
    "rear34": ((-2.4, 1.2, -4.9), (0, 0.65, -2.0), 30, 0.0),
    "tail": ((-0.7, 0.85, -4.2), (0, 0.6, -2.3), 30, 0.0),
    "top": ((0.01, 6.0, -0.1), (0, 0.5, -0.1), 30, 0.0),
    "wheel": ((3.3, 0.35, 1.4), (0.72, 0.3, 1.4), 18, 0.0),
    "side_door": ((3.4, 1.0, 0.3), (0.8, 0.78, 0.3), 28, 0.0),
    "side_rear": ((3.6, 1.0, -1.1), (0.8, 0.8, -1.1), 28, 0.0),
    "under": ((1.6, 0.10, -3.4), (0, 0.2, -1.6), 40, 0.0),
    "dash": ((0.37, 1.08, -0.1), (0.0, 0.7, 0.6), 62, 0.0),
    "cabin_r": ((0.37, 1.08, -0.05), (-1.0, 0.6, 0.0), 70, 0.0),
    "cabin_l": ((-0.3, 1.08, -0.05), (1.0, 0.6, 0.05), 70, 0.0),
    "rearseat": ((0.0, 1.1, -0.2), (0.0, 0.55, -1.1), 70, 0.0),
    "door_l": ((-0.15, 0.95, 0.2), (1.0, 0.6, 0.15), 62, 0.0),
    "door_rear_l": ((-0.15, 0.95, -0.55), (1.0, 0.6, -0.6), 62, 0.0),
    "console": ((0.0, 1.25, -0.5), (0.0, 0.4, 0.4), 60, 0.0),
    "seats": ((0.0, 1.45, -0.4), (0.0, 0.4, -0.25), 70, 0.0),
}


# >>> RAM BEGIN
# ====================================================================== Dodge Ram 1500 (BR/BE, 2000) =
RM = {}                   # the Ram's art
Z_DASH_R = 0.74           # the face of its dashboard
CL_RAM = {"speed": (13.6 / 38, 1 - 6.6 / 13), "rpm": (24.4 / 38, 1 - 6.6 / 13), "fuel": (4.6 / 38, 1 - 4.0 / 13), "temp": (4.6 / 38, 1 - 9.6 / 13)}
RAM_CHROME = (206, 210, 216, 255)


def ram_head(p, cx, cy, s, fg=RAM_CHROME, bg=(24, 24, 26, 255), rim=None):
    """The ram's head, s units across: two heavy horns sweeping out and curling forward round a broad face."""
    d = p.d

    def chaikin(pts, n):
        for _ in range(n):
            out = []
            for a, b in zip(pts, pts[1:]):
                out += [(0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]), (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1])]
            pts = [pts[0]] + out + [pts[-1]]
        return pts
    horn = chaikin([(0.16, -0.50), (0.46, -0.66), (0.80, -0.50), (0.98, -0.12), (0.92, 0.32), (0.66, 0.58), (0.40, 0.56), (0.30, 0.38), (0.40, 0.24)], 3)
    for sx in (1, -1):
        for i, (hx, hy) in enumerate(horn):
            t = i / (len(horn) - 1)
            circ(d, cx + sx * hx * s / 2, cy + hy * s / 2, max(0.035 * s / 2, 0.6 / p.k, (0.27 * (1 - t) ** 0.8 + 0.035) * s / 2), fill=fg)
    face = [(-0.22, -0.62), (0.22, -0.62), (0.30, -0.30), (0.26, 0.10), (0.20, 0.52), (0.12, 0.80), (0, 0.86), (-0.12, 0.80), (-0.20, 0.52), (-0.26, 0.10), (-0.30, -0.30)]
    d.polygon([(cx + x * s / 2, cy + y * s / 2) for x, y in face], fill=fg)
    for sx in (1, -1):
        d.polygon([(cx + sx * 0.07 * s / 2, cy - 0.30 * s / 2), (cx + sx * 0.27 * s / 2, cy - 0.40 * s / 2), (cx + sx * 0.23 * s / 2, cy - 0.20 * s / 2)], fill=bg)
        circ(d, cx + sx * 0.08 * s / 2, cy + 0.70 * s / 2, max(0.045 * s / 2, 0.6 / p.k), fill=bg)
        d.line([cx + sx * 0.30 * s / 2, cy - 0.58 * s / 2, cx + sx * 0.52 * s / 2, cy - 0.40 * s / 2], fill=bg, width=max(0.12, 0.02 * s))
    d.line([cx, cy - 0.50 * s / 2, cx, cy + 0.34 * s / 2], fill=bg, width=max(0.12, 0.02 * s))


def ram_grille_art():
    """Crosshair grille, 80 x 40 cm: chrome surround, a chrome cross and four black mesh openings, the ram at the top centre."""
    p = hp(80, 40, (20, 20, 22, 255), 5)
    d = p.d
    for q in range(4):
        x0, x1 = (4.2, 38.4) if q % 2 == 0 else (41.6, 75.8)
        y0, y1 = (4.2, 18.4) if q < 2 else (21.6, 35.8)
        d.rectangle([x0, y0, x1, y1], fill=(10, 10, 12, 255))
        for x in np.arange(x0 + 0.6, x1, 1.2):
            d.line([x, y0, x, y1], fill=(34, 35, 38, 255), width=0.25)
        for y in np.arange(y0 + 0.6, y1, 1.2):
            d.line([x0, y, x1, y], fill=(30, 31, 34, 255), width=0.25)
        d.line([x0, y0, x1, y0], fill=(60, 62, 66, 255), width=0.4)
    chrome, hi, lo = RAM_CHROME, (244, 246, 248, 255), (120, 124, 130, 255)
    d.rectangle([0, 0, 79, 39], outline=chrome, width=4.0)
    d.rectangle([0, 0, 79, 39], outline=lo, width=0.5)
    d.line([1, 1, 78, 1], fill=hi, width=0.5)
    d.line([1, 3.8, 78, 3.8], fill=lo, width=0.4)
    d.rectangle([38.4, 4, 41.5, 35], fill=chrome)
    d.rectangle([4, 18.4, 75, 21.5], fill=chrome)
    d.line([39.9, 4, 39.9, 35], fill=hi, width=0.4)
    d.line([4, 19.9, 75, 19.9], fill=hi, width=0.4)
    d.line([38.4, 4, 38.4, 35], fill=lo, width=0.3)
    d.line([4, 21.5, 75, 21.5], fill=lo, width=0.3)
    d.rectangle([31, 0.4, 48, 5.6], fill=chrome)
    ram_head(p, 39.9, 2.9, 12.5, (60, 62, 66, 255), chrome)
    return p.commit()


def ram_head_lamp(left):
    """Rectangular headlamp, 31 x 17 cm: a wide reflector with the dipped and main beam bulbs, fluted lens, the amber side marker at the outer end."""
    p = hp(31, 17, (12, 12, 14, 255), 5)
    d = p.d
    d.rectangle([0.5, 0.5, 30.2, 16.2], fill=(206, 212, 216, 255))
    vgrad(p, (1.2, 1.2, 29.6, 15.6), (236, 238, 238), (166, 172, 178))
    xs = (4.0, 15.5, 27.0) if left else (4.0, 15.5, 27.0)
    d.rectangle([1.2, 1.2, 14.9, 15.6], fill=None, outline=(120, 124, 130, 255), width=0.3)
    d.rectangle([16.0, 1.2, 29.6, 15.6], fill=None, outline=(120, 124, 130, 255), width=0.3)
    for cx in (8.0, 22.8):
        circ(d, cx, 8.4, 4.8, fill=(244, 245, 242, 255), outline=(130, 134, 138, 255), width=0.35)
        circ(d, cx, 8.4, 2.4, fill=(255, 252, 232, 255), outline=(190, 194, 196, 255), width=0.25)
    for x in np.arange(2.0, 30, 1.5):
        d.line([x, 1.0, x, 16.0], fill=(186, 192, 198, 255), width=0.2)
    d.line([1.2, 8.4, 29.6, 8.4], fill=(150, 154, 158, 255), width=0.3)
    d.rectangle([0.5, 0.5, 30.2, 16.2], outline=(40, 42, 46, 255), width=0.8)
    return p.commit()


def ram_plate(text, w=30, h=15, k=8):
    """US-size plate, 30 x 15 cm."""
    p = hp(w, h, (236, 236, 228, 255), k)
    d = p.d
    d.rectangle([0, 0, w - 1, h - 1], outline=(30, 30, 34, 255), width=0.5)
    d.rectangle([1.2, 1.2, w - 2.2, h - 2.2], outline=(40, 70, 150, 255), width=0.35)
    ptext(p, w / 2, 3.2, "GREAT PLAINS", 2.1, (40, 70, 150, 255))
    ptext(p, w / 2, h / 2 + 1.6, text, 6.4, (30, 40, 120, 255))
    for x in (3.0, w - 3.0):
        circ(d, x, h - 2.4, 0.5, fill=(130, 134, 140, 255))
    return p.commit()


def wheel_ram():
    """16 x 7 in five-spoke cast aluminium: wide tapered spokes with pockets between them, a ram's-head centre cap, lug nuts; P245/75 R16 lettering round the tyre."""
    p = hp(96, 96, (0, 0, 0, 0), 4)
    d = p.d
    c = 48
    d.ellipse([0, 0, 95, 95], fill=(24, 24, 25, 255))
    arc_text(p, c, c, 43.4, "ALL-SEASON RADIAL · P245/75 R16 109 S · M+S · TUBELESS", 3.3, (98, 98, 102, 255), -170, 5.5)
    arc_text(p, c, c, 37.0, "TREADWEAR 400 · TRACTION A · TEMPERATURE B", 2.5, (72, 72, 76, 255), -125, 6.1)
    d.line([c - 0.2, 28.0, c + 0.2, 28.0], fill=(24, 24, 25, 255), width=0.4)
    circ(d, c, c, 27.4, fill=(40, 40, 42, 255))
    # Bead flange and the rim's flat lip
    circ(d, c, c, 26.6, fill=(150, 154, 160, 255))
    circ(d, c, c, 25.2, fill=(214, 218, 224, 255))
    circ(d, c, c, 24.4, fill=(176, 180, 186, 255))
    circ(d, c, c, 22.6, fill=(196, 200, 206, 255))
    circ(d, c, c, 22.0, fill=(120, 124, 130, 255))
    circ(d, c, c, 21.6, fill=(204, 208, 214, 255))
    # The face: a darker well between the spokes, the five spokes standing proud of it
    ptn = 5

    def pocket(i, r_in, r_out, w_in, w_out, fill):
        a_c = (i + 0.5) * 2 * math.pi / ptn
        pts = []
        for t in np.linspace(-1, 1, 9):
            a = a_c + t * w_out
            pts.append((c + r_out * math.sin(a), c - r_out * math.cos(a)))
        for t in np.linspace(1, -1, 7):
            a = a_c + t * w_in
            pts.append((c + r_in * math.sin(a), c - r_in * math.cos(a)))
        d.polygon(pts, fill=fill)
        return pts
    for i in range(ptn):
        pts = pocket(i, 10.8, 20.6, 0.30, 0.44, (0, 0, 0, 0))
        d.line(pts + [pts[0]], fill=(110, 114, 120, 255), width=0.5)
    for i in range(ptn):
        # Spoke highlights: a pale edge along each side of every spoke
        a_s = i * 2 * math.pi / ptn
        for side in (-1, 1):
            a0 = a_s + side * 0.20
            d.line([c + 10 * math.sin(a0), c - 10 * math.cos(a0), c + 21 * math.sin(a_s + side * 0.14), c - 21 * math.cos(a_s + side * 0.14)], fill=(238, 240, 242, 255), width=0.4)
        d.line([c + 9 * math.sin(a_s), c - 9 * math.cos(a_s), c + 21.5 * math.sin(a_s), c - 21.5 * math.cos(a_s)], fill=(160, 164, 170, 255), width=0.3)
    circ(d, c, c, 11.0, fill=(184, 188, 194, 255), outline=(120, 124, 130, 255), width=0.4)
    # Lug nuts on a ring, and the centre cap with the ram
    for i in range(5):
        a = i * 2 * math.pi / 5 + 0.3
        x, y = c + 8.0 * math.sin(a), c - 8.0 * math.cos(a)
        circ(d, x, y, 1.45, fill=(70, 72, 76, 255))
        circ(d, x, y, 1.05, fill=(210, 214, 220, 255))
        circ(d, x, y, 0.4, fill=(60, 62, 66, 255))
    circ(d, c, c, 5.2, fill=(30, 30, 33, 255), outline=(200, 204, 210, 255), width=0.5)
    ram_head(p, c, c - 0.2, 6.6, RAM_CHROME, (30, 30, 33, 255))
    return p.commit()


def tread_ram():
    """All-season block tread, 32 x 16: four circumferential grooves with staggered blocks between."""
    t = hp(32, 16, (34, 34, 36, 255), 5)
    for gx in (8.0, 16.0, 24.0):
        t.d.line([gx, 0, gx, 16], fill=(10, 10, 11, 255), width=1.1)
    for i in range(4):
        x0 = i * 8.0
        for y in (0.0, 8.0):
            yy = y + (4.0 if i % 2 else 0.0)
            t.d.line([x0 + 1.2, yy, x0 + 6.8, yy + 3.2], fill=(10, 10, 11, 255), width=0.8)
            t.d.line([x0 + 1.2, yy + 4.0, x0 + 6.8, yy + 7.2], fill=(10, 10, 11, 255), width=0.5)
    return t.commit()


def ram_cluster_art(lit):
    """Hooded cluster, 38 x 13 cm: speedometer (to 120 mph / 200 km/h) and tachometer (to 6000) as the two big dials, fuel, coolant temperature, oil pressure and voltage in the small ones."""
    face = (30, 30, 32, 255) if lit else (18, 18, 20, 255)
    ink = (255, 190, 90, 255) if lit else (232, 232, 226, 255)
    red = (255, 80, 40, 255) if lit else (226, 50, 40, 255)
    p = hp(38, 13, (8, 8, 9, 255) if not lit else (22, 12, 6, 255), 8)
    d = p.d

    def dial(cx, cy, r, sweep, labels, minor=0, redfrom=None, name=None, sub=None):
        circ(d, cx, cy, r + 0.45, fill=(80, 82, 86, 255) if not lit else (70, 44, 20, 255))
        circ(d, cx, cy, r, fill=face)
        n = len(labels)
        a0, a1 = sweep
        for i, lab in enumerate(labels):
            a = math.radians(a0 + (a1 - a0) * i / max(1, n - 1))
            col = red if redfrom is not None and i >= redfrom else ink
            d.line([cx + (r - 1.0) * math.sin(a), cy - (r - 1.0) * math.cos(a), cx + (r - 0.2) * math.sin(a), cy - (r - 0.2) * math.cos(a)], fill=col, width=0.26)
            if lab:
                ptext(p, cx + (r - 2.2) * math.sin(a), cy - (r - 2.2) * math.cos(a), lab, r * 0.2 if r > 4 else r * 0.3, col)
            if minor and i < n - 1:
                for m in range(1, minor + 1):
                    b = a + math.radians((a1 - a0) / (n - 1) * m / (minor + 1))
                    d.line([cx + (r - 0.7) * math.sin(b), cy - (r - 0.7) * math.cos(b), cx + (r - 0.2) * math.sin(b), cy - (r - 0.2) * math.cos(b)], fill=ink, width=0.12)
        if name:
            ptext(p, cx, cy + r * 0.38, name, r * 0.2, ink)
        if sub:
            ptext(p, cx, cy + r * 0.58, sub, r * 0.15, ink)

    # Two big dials in the middle, the four small ones either side of them
    dial(13.6, 6.6, 5.6, (-135, 135), ["0", "", "40", "", "80", "", "120", "", "160", "", "200"], minor=1, name="km/h", sub="MPH 0-120")
    dial(24.4, 6.6, 5.6, (-135, 135), ["0", "1", "2", "3", "4", "5", "6"], minor=1, redfrom=5, name="x1000", sub="RPM")
    dial(4.6, 4.0, 3.0, (-60, 60), ["E", "", "F"], name="FUEL")
    dial(4.6, 9.6, 3.0, (-60, 60), ["C", "", "H"], redfrom=2, name="TEMP")
    dial(33.4, 4.0, 3.0, (-60, 60), ["0", "", "80"], name="OIL")
    d.line([33.4, 4.0, 34.4, 2.5], fill=(240, 96, 30, 255), width=0.3)
    dial(33.4, 9.6, 3.0, (-60, 60), ["8", "", "18"], name="VOLT")
    d.line([33.4, 9.6, 33.0, 7.4], fill=(240, 96, 30, 255), width=0.3)
    ptext(p, 19.0, 11.8, "DODGE", 1.0, ink)
    for x, col in ((16.2, (226, 50, 40)), (17.4, (230, 170, 30)), (20.4, (40, 200, 60)), (21.6, (40, 120, 230)), (8.6, (230, 170, 30)), (29.4, (226, 50, 40))):
        circ(d, x, 12.0, 0.4, fill=col + (255,) if not lit else (70, 40, 16, 255))
    d.rectangle([15.4, 0.6, 22.6, 1.7], fill=(8, 8, 9, 255) if not lit else (20, 12, 6, 255), outline=(90, 92, 96, 255), width=0.2)
    ptext(p, 19.0, 1.2, "083472", 0.9, ink)
    return p.commit()


def lens_clear(w, h, kind="rib"):
    return lens_art(w, h, (232, 232, 226, 255), kind)


def art_ram(v):
    A = RM
    v["wheel"] = A["wheel"] = wheel_ram()
    v["tread"] = tread_ram()
    b = hp(48, 48, (14, 14, 16, 255), 2)
    circ(b.d, 24, 24, 21, fill=(30, 31, 34, 255))
    circ(b.d, 24, 24, 12, fill=(20, 20, 22, 255))
    v["brake_tex"] = b.commit()
    ART["rotor_r"] = rotor_art(28, 5)
    ART["caliper_r"] = caliper_art("DODGE")
    # Front: crosshair grille with the ram, rectangular lamps, the valance's lamps and slots
    A["grille"] = ram_grille_art()
    A["head_l"], A["head_r"] = ram_head_lamp(True), ram_head_lamp(False)
    A["park"] = lens_art(26, 6, (236, 148, 34, 255), "facet")
    A["marker"] = lens_art(8, 5, (236, 148, 34, 255), "facet")
    f = hp(9, 9, (0, 0, 0, 0), 8)
    circ(f.d, 4.5, 4.5, 4.4, fill=(14, 14, 16, 255))
    circ(f.d, 4.5, 4.5, 3.4, fill=(232, 236, 236, 255), outline=(120, 124, 128, 255), width=0.3)
    circ(f.d, 4.5, 4.5, 1.6, fill=(255, 252, 232, 255))
    A["fog"] = f.commit()
    val = hp(170, 16, (14, 14, 16, 255), 4)
    for x0 in np.arange(6, 62, 3.2):
        val.d.rectangle([x0, 11.0, x0 + 1.4, 14.2], fill=(3, 3, 4, 255))
    for x0 in np.arange(108, 164, 3.2):
        val.d.rectangle([x0, 11.0, x0 + 1.4, 14.2], fill=(3, 3, 4, 255))
    val.d.line([0, 0.3, 169, 0.3], fill=(62, 64, 68, 255), width=0.5)
    A["valance"] = val.commit()
    A["plate_f"] = ram_plate("RAM 1500")
    A["plate_r"] = ram_plate("RAM 1500")
    st = hp(90, 20, (26, 26, 28, 255), 4)
    for x in np.arange(1.5, 89, 2.4):
        st.d.line([x, 1, x, 19], fill=(10, 10, 11, 255), width=0.7)
        st.d.line([x + 0.8, 1, x + 0.8, 19], fill=(58, 58, 62, 255), width=0.3)
    A["step"] = st.commit()
    # Tail
    A["tail_amber"] = lens_art(15, 17, (236, 148, 34, 255), "rib")
    A["tail_red"] = lens_art(15, 18, (192, 28, 26, 255), "rib")
    A["tail_rev"] = lens_clear(15, 12)
    # Badges, the ram, lettering
    A["ram_badge"] = hp(15, 15, (0, 0, 0, 0), 10)
    ram_head(A["ram_badge"], 7.5, 7.5, 14, RAM_CHROME, (30, 30, 33, 255))
    A["ram_badge"].commit()
    A["b_ram1500"] = txt_panel("RAM 1500", 30, 6, 5.0, CHR, 8)
    A["b_v8"] = txt_panel("V8 MAGNUM", 22, 4.4, 3.4, CHR, 10)
    A["b_4x4"] = txt_panel("4x4", 16, 7, 6.4, (226, 226, 220, 255), 8)
    A["b_slt"] = txt_panel("SLT", 10, 4.4, 3.6, CHR, 10)
    A["b_58"] = txt_panel("5.9", 9, 4.4, 3.6, CHR, 10)
    # Tailgate: stamped panel, pull handle and lock, the ram and the name
    g = hp(156, 48, (0, 0, 0, 0), 3)
    d = g.d
    d.rectangle([4, 5, 151, 42], outline=(0, 0, 0, 255), width=0.35)
    d.line([4.4, 5.9, 150.6, 5.9], fill=(255, 255, 255, 255), width=0.35)
    d.rectangle([58, 7, 98, 14], fill=(24, 24, 26, 255), outline=(60, 62, 66, 255), width=0.4)
    d.rectangle([61, 9, 95, 12], fill=(188, 192, 198, 255), outline=(60, 62, 66, 255), width=0.3)
    d.line([61.5, 9.6, 94.5, 9.6], fill=(244, 246, 248, 255), width=0.4)
    circ(d, 108, 10.5, 2.2, fill=(176, 180, 186, 255), outline=(40, 40, 44, 255), width=0.4)
    d.line([108, 9.0, 108, 12.0], fill=(30, 30, 32, 255), width=0.4)
    ptext(g, 78.5, 30.5, "DODGE", 13.5, (40, 40, 44, 255))
    ptext(g, 78, 30, "DODGE", 13.5, (214, 218, 224, 255))
    ram_head(g, 30, 30, 14, (214, 218, 224, 255), (40, 42, 46, 255))
    ram_head(g, 126, 30, 14, (214, 218, 224, 255), (40, 42, 46, 255))
    A["gate"] = g.commit()
    # Load bed
    fl = hp(150, 188, (30, 30, 33, 255), 2)
    for x in np.arange(2, 148, 7.0):
        fl.d.rectangle([x, 0, x + 3.6, 187], fill=(42, 42, 46, 255))
        fl.d.line([x, 0, x, 187], fill=(54, 54, 58, 255), width=0.4)
        fl.d.line([x + 3.6, 0, x + 3.6, 187], fill=(14, 14, 16, 255), width=0.5)
    _noise(fl, (32, 32, 35), 5, 71)
    A["bedfloor"] = v["bed_boards"] = fl.commit()
    bs = hp(187, 51, (74, 77, 82, 255), 3)
    for x in np.arange(6, 182, 22.0):
        bs.d.rectangle([x, 8, x + 12, 44], fill=(60, 63, 68, 255), outline=(92, 95, 100, 255), width=0.5)
    bs.d.rectangle([0, 0, 186, 4], fill=(96, 99, 104, 255))
    bs.d.line([0, 4.6, 186, 4.6], fill=(40, 42, 46, 255), width=0.6)
    for x in (12, 62, 128, 176):
        bs.d.rectangle([x - 2.5, 41, x + 2.5, 47], fill=(22, 22, 24, 255), outline=(150, 154, 160, 255), width=0.5)
    A["bedside"] = bs.commit()
    bk = hp(166, 51, (74, 77, 82, 255), 3)
    for x in np.arange(5, 160, 12.0):
        bk.d.rectangle([x, 6, x + 7, 45], fill=(58, 61, 66, 255), outline=(94, 97, 102, 255), width=0.5)
    bk.d.rectangle([0, 0, 165, 3.5], fill=(96, 99, 104, 255))
    A["bulkhead"] = bk.commit()
    gi = hp(166, 40, (70, 73, 78, 255), 3)
    for x in np.arange(5, 160, 14.0):
        gi.d.rectangle([x, 5, x + 8, 34], fill=(56, 59, 64, 255), outline=(92, 95, 100, 255), width=0.5)
    gi.d.rectangle([76, 2, 90, 7], fill=(30, 30, 33, 255), outline=(120, 124, 130, 255), width=0.4)
    A["gate_in"] = gi.commit()
    sp = hp(6, 10, (24, 24, 26, 255), 8)
    sp.d.rectangle([0.6, 0.8, 4.4, 8.2], fill=(6, 6, 7, 255), outline=(120, 124, 130, 255), width=0.3)
    A["stake"] = sp.commit()
    # Cowl, flank furniture
    cw = hp(130, 10, (22, 22, 24, 255), 3)
    for x in np.arange(1.0, 129, 1.5):
        cw.d.rectangle([x, 1.0, x + 0.75, 9.0], fill=(6, 6, 7, 255))
    cw.d.rectangle([0, 0, 129, 9], outline=(54, 54, 58, 255), width=0.4)
    A["cowl"] = cw.commit()
    fl2 = hp(16, 14, (0, 0, 0, 0), 6)
    fl2.d.rectangle([0.5, 0.5, 14.5, 12.5], outline=(10, 10, 12, 255), width=0.45)
    fl2.d.line([14.2, 3.0, 14.2, 10.0], fill=(190, 194, 200, 255), width=0.5)
    fl2.d.rectangle([11.6, 5.2, 13.4, 7.8], fill=(160, 164, 170, 255), outline=(10, 10, 12, 255), width=0.25)
    A["flap"] = fl2.commit()
    A["lock"] = hp(5, 5, (0, 0, 0, 0), 10)
    circ(A["lock"].d, 2.5, 2.5, 2.1, fill=(186, 190, 196, 255), outline=(40, 40, 44, 255), width=0.3)
    A["lock"].d.line([2.5, 1.2, 2.5, 3.8], fill=(20, 20, 22, 255), width=0.4)
    A["lock"].commit()
    art_ram_interior(v)


def mirrors_ram(v, B):
    """Big trailer-type mirrors on two arms each, body colour, the driver's the larger."""
    z = v["roof"][0][0] - 0.07
    r = B.ring(z)
    for sx, name, k in ((1, "mirror_l", 1.0), (-1, "mirror_r", 0.92)):
        xs = r[2][0] - 0.012
        yb = r[2][1]
        x0 = xs + 0.085
        hx0, hx1 = sorted((sx * x0, sx * (x0 + 0.12 * k)))
        y0, y1 = yb - 0.12, yb + 0.20 * k
        hd = 0.095 * k
        # Arms to the door's skin, housing with a rim, the glass facing back
        for ya in (y0 + 0.05, y1 - 0.05):
            rod(name, (sx * xs, ya - 0.02, z + 0.02), (sx * (x0 + 0.01), ya, z), 0.012, "black", 5)
        box(name, (hx0, y0, z - hd), (hx1, y1, z + hd * 0.55), "paint", skip=("z-",))
        box(name, (hx0 + 0.004, y0 - 0.006, z - hd + 0.01), (hx1 - 0.004, y0 + 0.002, z + hd * 0.5), "plastic", skip=("y+",))
        box(name, (hx0 + 0.004, y1 - 0.002, z - hd + 0.01), (hx1 - 0.004, y1 + 0.006, z + hd * 0.5), "plastic", skip=("y-",))
        xa, xb = (hx1 - 0.012, hx0 + 0.012) if sx > 0 else (hx0 + 0.012, hx1 - 0.012)
        za, zb = (z - hd - 0.002 + (0.025 if sx < 0 else 0.0), z - hd - 0.002 + (0.0 if sx < 0 else 0.025))
        Q(name + "_glass", [V(xa, y0 + 0.014, za), V(xb, y0 + 0.014, zb), V(xb, y1 - 0.014, zb), V(xa, y1 - 0.014, za)],
          [P_MIRROR.uv(0, 0), P_MIRROR.uv(1, 0), P_MIRROR.uv(1, 1), P_MIRROR.uv(0, 1)], (0, 0, -1))


def brake_ram():
    brake_944(0.30, "rotor_r", "caliper_r", "dark_steel")


def hood_ram(v, B):
    """The tall bonnet standing proud of the wings: flat top with a power bulge, steep flanks, shut lines, washer jets, cowl grille."""
    zn = B.z_nose
    z_cowl = v["roof"][0][0]
    prof = [(0.0, 0.140), (0.14, 0.140), (0.21, 0.106), (0.58, 0.106), (0.68, 0.098), (0.775, 0.012)]
    zs = [zn - 0.025 + (z_cowl + 0.09 - zn + 0.025) * i / 8 for i in range(9)]

    def pt(z, x, h):
        return V(x, deck_y(B, z, x) + h, z)
    for sx in (1, -1):
        for (xa, ha), (xb, hb) in zip(prof, prof[1:]):
            # Front face of the bonnet, standing over the grille
            paint("bonnet", [pt(zs[0], sx * xa, 0.0), pt(zs[0], sx * xb, 0.0), pt(zs[0], sx * xb, hb), pt(zs[0], sx * xa, ha)], (0, 0, 1), lining=None)
            for za, zb in zip(zs, zs[1:]):
                paint("bonnet", [pt(za, sx * xa, ha), pt(zb, sx * xa, ha), pt(zb, sx * xb, hb), pt(za, sx * xb, hb)], (0, 1, 0), lining=None)
        # Rear lip
        paint("bonnet", [pt(zs[-1], sx * 0.775, 0.012), pt(zs[-1], sx * 0.0, 0.0), pt(zs[-1], sx * 0.0, 0.140), pt(zs[-1], sx * 0.775, 0.012)], (0, 0, -1), lining=None)
        # Shut line where the flank meets the wing, and the cowl edge
        for za, zb in zip(zs, zs[1:]):
            x0, x1 = sx * 0.775, sx * 0.795
            Q("body", [pt(za, x0, 0.012) + V(0, 0.002, 0), pt(zb, x0, 0.012) + V(0, 0.002, 0), pt(zb, x1, 0.002) + V(0, 0.002, 0), pt(za, x1, 0.002) + V(0, 0.002, 0)], MAT["seam"], (0, 1, 0))
    # Cowl grille between the bonnet and the screen
    zc0, zc1 = z_cowl + 0.085, z_cowl + 0.012
    patch("body", lambda u, w_: V((u - 0.5) * 1.30, deck_y(B, zc0 + (zc1 - zc0) * w_, (u - 0.5) * 1.30) + 0.006, zc0 + (zc1 - zc0) * w_), 8, 1, RM["cowl"], (0, 1, 0))
    # Washer jets and the wipers' spindles
    for sx in (1, -1):
        x, z = sx * 0.30, z_cowl + 0.40
        y = deck_y(B, z, x) + 0.14
        box("bonnet", (x - 0.012, y, z - 0.008), (x + 0.012, y + 0.012, z + 0.008), "black")
        box("bonnet", (x - 0.004, y + 0.012, z - 0.004), (x + 0.004, y + 0.017, z + 0.004), "steel")
    for x, y, z in ANCH["wipers"]:
        cyl("body", (x, y - 0.012, z), 1, 0.017, 0.03, 8, "black")
        cyl("body", (x, y + 0.006, z), 1, 0.008, 0.012, 8, "chrome")


def front_ram(v, B):
    A = RM
    zn = B.z_nose
    f = zn + 0.006
    w = B.width(zn) + 0.015
    # Grille: chrome surround standing out of the nose, the ram at the top of it
    box("body", (-0.41, 0.69, zn - 0.03), (0.41, 1.09, zn + 0.045), "chrome", skip=("z-",), mats={"z+": A["grille"]})
    box("body", (-0.42, 0.682, zn - 0.03), (0.42, 0.69, zn + 0.052), "chrome")
    box("body", (-0.42, 1.09, zn - 0.03), (0.42, 1.10, zn + 0.052), "chrome")
    for sx in (1, -1):
        box("body", (min(sx * 0.41, sx * 0.42), 0.682, zn - 0.03), (max(sx * 0.41, sx * 0.42), 1.10, zn + 0.052), "chrome")
    ram = A["ram_badge"]
    Q("body", [V(0.085, 1.000, zn + 0.0462), V(-0.085, 1.000, zn + 0.0462), V(-0.085, 1.080, zn + 0.0462), V(0.085, 1.080, zn + 0.0462)], ram.corners(), (0, 0, 1))
    # Headlamps in the wings beside it, the amber lamp under each wrapping the corner
    lamp("head", 0.43, 0.745, 0.850, 1.022, f, A["head_l"], sides=(1,))
    lamp("head", 0.43, 0.745, 0.850, 1.022, f, A["head_r"], sides=(-1,))
    lamp("ind", 0.43, 0.745, 0.765, 0.835, f, A["park"])
    for sx in (1, -1):
        for yy, mat in ((1.022, "chrome"), (0.843, "chrome"), (0.757, "black")):
            box("body", (min(sx * 0.425, sx * 0.752), yy, zn - 0.012), (max(sx * 0.425, sx * 0.752), yy + 0.008, zn + 0.014), mat)
    side_lamp("ind", lambda z, y: B.skin(z, y) + 0.004, zn - 0.005, zn - 0.15, 0.765, 0.835, A["marker"])
    beams(0.59, 0.935, f + 0.05)
    # Chrome bumper with its black top strip, the plate, the valance with fog lamps and tow hooks
    fb = bumper("bumper_front", zn, w, 0.455, 0.675, 1, "chrome", depth=0.125, wrap=0.22)
    box("bumper_front", (-w + 0.02, 0.675, zn - 0.04), (w - 0.02, 0.69, zn + 0.095), "black")
    zquad("bumper_front", -0.153, 0.153, 0.490, 0.640, fb + 0.003, A["plate_f"], 1)
    for sx in (1, -1):
        box("bumper_front", (sx * 0.185 - 0.012, 0.525, fb), (sx * 0.185 + 0.012, 0.605, fb + 0.012), "black")
    zquad("bumper_front", -0.80, 0.80, 0.355, 0.455, zn + 0.052, A["valance"], 1)
    box("bumper_front", (-0.80, 0.335, zn - 0.08), (0.80, 0.455, zn + 0.05), "black", skip=("z+",))
    for sx in (1, -1):
        Q("bumper_front", [V(sx * 0.585 - 0.04, 0.365, zn + 0.0531), V(sx * 0.585 + 0.04, 0.365, zn + 0.0531), V(sx * 0.585 + 0.04, 0.445, zn + 0.0531), V(sx * 0.585 - 0.04, 0.445, zn + 0.0531)],
          A["fog"].corners(), (0, 0, 1))
        for dz in (0.0, 0.075):
            rod("bumper_front", (sx * 0.38, 0.39, zn + 0.03 + dz), (sx * 0.38, 0.32, zn + 0.075 + dz * 0.2), 0.011, "black", 5)
    # Fender flanks: park lamp wrap is above; the grille's lower air dam sits under the nose
    box("bumper_front", (-0.60, 0.455, zn - 0.04), (0.60, 0.48, zn + 0.04), "black")


def flanks_ram(v, B):
    A = RM
    zn, zt = B.z_nose, B.z_tail
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    d0, d1 = v["doors"]
    zb0 = v["bed"][0]
    # Bold flares round every arch
    for a in B.arches:
        arch_lip(B, a, "paint", 0.06, 0.028)
    for a in v["axles"][1:]:
        mud_flap(B, a, 0.2)
    # Badges: RAM 1500 on the door, V8 MAGNUM on the wing behind the arch, 4x4 on the bed side
    for i, sx in enumerate((1, -1)):
        door = ("door_l", "door_r")[i]
        side_decal(B, door, d0 - 0.13, d0 - 0.43, 0.955, 1.015, A["b_ram1500"], sx, proud=0.004)
        side_decal(B, "body", 1.07, 0.89, 0.835, 0.875, A["b_v8"], sx, proud=0.004)
        side_decal(B, "body", -2.00, -2.28, 0.98, 1.07, A["b_4x4"], sx, proud=0.004)
    # Door furniture: lock barrels beside the chrome pulls, black frame round the glass
    for i, sx in enumerate((1, -1)):
        door = ("door_l", "door_r")[i]
        zh = d1 + 0.16
        yh = B.ring(zh)[2][1] - 0.15
        side_decal(B, door, zh + 0.145, zh + 0.095, yh - 0.025, yh + 0.025, A["lock"], sx, proud=0.003)
    glass_strip(B, d0 - 0.01, d0 - 0.055, 0.0, 1.0, "black")
    glass_strip(B, d1 + 0.045, d1, 0.0, 1.0, "black")
    glass_strip(B, d1 - 0.0, d1 - 0.055, 0.0, 1.0, "black", part=("body", "body"))
    # The gap between cab and bed, down the flanks and across the top
    B.seam(zb0 + 0.025)
    B.seam(z_base + 0.0)
    B.cross_strip(z_base - 0.003, zb0 + 0.012, "black", k=2, proud=0.002)
    # Fuel filler door on the left of the bed, aerial on the right wing
    side_decal(B, "body", zb0 - 0.16, zb0 - 0.34, 0.95, 1.10, A["flap"], 1, proud=0.0045)
    ax, az = -0.80, 1.20
    ay = ip(az, v["belt"]) + 0.012
    cyl("body", (ax, ay + 0.01, az), 1, 0.013, 0.02, 8, "black")
    rod("body", (ax, ay + 0.02, az), (ax - 0.01, ay + 0.78, az - 0.02), 0.003, "steel", 4)
    # Repeaters
    side_lamp("ind", lambda z, y: B.skin(z, y) + 0.004, zt + 0.32, zt + 0.10, 0.95, 1.00, A["marker"])
    # Roof: drip rails along both sides
    zs = sorted({z_header, z_rh} | {z for z in B.zs if z_rh < z < z_header}, reverse=True)
    for za, zb in zip(zs, zs[1:]):
        for sx in (1, -1):
            ra_, rb_ = B.ring(za)[3], B.ring(zb)[3]
            Q("body", [V(sx * (ra_[0] + 0.006), ra_[1] - 0.02, za), V(sx * (rb_[0] + 0.006), rb_[1] - 0.02, zb), V(sx * (rb_[0] + 0.006), rb_[1] + 0.002, zb), V(sx * (ra_[0] + 0.006), ra_[1] + 0.002, za)], MAT["plastic"], (sx, 0.2, 0))


def cab_back_ram(v, B):
    """The cab's back: a painted panel under a small window, its frame, the two fixed panes and the sliding centre pane (static)."""
    z_rh, z_base = v["roof"][2][0], v["roof"][3][0]
    ytop, ybase = v["roof"][2][1], v["roof"][3][1]
    xb, xt = B.ring(z_base)[3][0], B.ring(z_rh)[3][0]

    def P(t, u, off=-0.004):
        return V(u * (xb + (xt - xb) * t), ybase + (ytop - ybase) * t, z_base + (z_rh - z_base) * t + off)
    # Painted panel under the window and the roof rail over it
    paint("body", [P(0.0, 1.0), P(0.0, -1.0), P(0.40, -1.0), P(0.40, 1.0)], (0, 0, -1), lining=None)
    paint("body", [P(0.40, 0.88), P(0.40, 1.0), P(0.90, 1.0), P(0.90, 0.88)], (0, 0, -1), lining=None)
    paint("body", [P(0.40, -1.0), P(0.40, -0.88), P(0.90, -0.88), P(0.90, -1.0)], (0, 0, -1), lining=None)
    paint("body", [P(0.90, 1.0), P(0.90, -1.0), P(1.0, -1.0), P(1.0, 1.0)], (0, 0, -1), lining=None)
    # Black frame round the opening, the dividers between the panes and the slider's latch
    o = -0.007
    frame = [(0.40, 0.90, 0.88, 0.855), (0.40, 0.90, -0.855, -0.88), (0.40, 0.43, -0.88, 0.88), (0.87, 0.90, -0.88, 0.88),
             (0.40, 0.90, 0.30, 0.318), (0.40, 0.90, -0.318, -0.30), (0.62, 0.64, -0.30, 0.30)]
    for t0, t1, u0, u1 in frame:
        Q("body", [P(t0, u0, o), P(t0, u1, o), P(t1, u1, o), P(t1, u0, o)], MAT["black"], (0, 0, -1))
    Q("body", [P(0.60, -0.04, o - 0.002), P(0.60, 0.04, o - 0.002), P(0.68, 0.04, o - 0.002), P(0.68, -0.04, o - 0.002)], MAT["chrome"], (0, 0, -1))
    # Third brake lamp on the roof rail, high at the back
    box("body", (-0.17, ytop - 0.015, z_rh - 0.045), (0.17, ytop + 0.03, z_rh - 0.01), "black")
    zquad("lt_brake", -0.155, 0.155, ytop - 0.002, ytop + 0.022, z_rh - 0.0455, "glow_red", -1)
    Q("body", [V(-0.155, ytop - 0.002, z_rh - 0.0455), V(0.155, ytop - 0.002, z_rh - 0.0455), V(0.155, ytop + 0.022, z_rh - 0.0455), V(-0.155, ytop + 0.022, z_rh - 0.0455)], MAT["red"], (0, 0, -1))


def bed_ram(v, B):
    A = RM
    wi, rail = v["_bed"]
    zf, zr = v["bed"]
    fl = v["bed_floor"]
    # Pressed inner sides, bulkhead and the inside of the tailgate
    for sx in (1, -1):
        Q("body", [V(sx * (wi - 0.003), fl, zf - 0.002), V(sx * (wi - 0.003), fl, zr + 0.052), V(sx * (wi - 0.003), rail - 0.002, zr + 0.052), V(sx * (wi - 0.003), rail - 0.002, zf - 0.002)],
          A["bedside"].corners(), (-sx, 0, 0))
    Q("body", [V(wi, fl, zf - 0.003), V(-wi, fl, zf - 0.003), V(-wi, rail - 0.002, zf - 0.003), V(wi, rail - 0.002, zf - 0.003)], A["bulkhead"].corners(), (0, 0, -1))
    Q("hatch", [V(wi, fl, zr + 0.047), V(-wi, fl, zr + 0.047), V(-wi, fl + 0.40, zr + 0.047), V(wi, fl + 0.40, zr + 0.047)], A["gate_in"].corners(), (0, 0, 1))
    # Stake pockets in the rail caps and tie-down cleats low on the sides
    wo = B.ring((zf + zr) / 2)[2][0]
    xm = (wi + wo) / 2
    for z in (zf - 0.12, zf - 0.62, zr + 0.60, zr + 0.14):
        for sx in (1, -1):
            Q("body", [V(sx * (xm - 0.022), rail + 0.002, z + 0.04), V(sx * (xm + 0.022), rail + 0.002, z + 0.04), V(sx * (xm + 0.022), rail + 0.002, z - 0.04), V(sx * (xm - 0.022), rail + 0.002, z - 0.04)], A["stake"].corners(), (0, 1, 0))
    for z in (zf - 0.10, zf - 0.78, zr + 0.84, zr + 0.12):
        for sx in (1, -1):
            xa, xb = sorted((sx * wi, sx * (wi - 0.018)))
            box("body", (xa, fl + 0.14, z - 0.03), (xb, fl + 0.165, z + 0.03), "steel")
            for dz in (-0.022, 0.022):
                box("body", (xa, fl + 0.075, z + dz - 0.004), (xb, fl + 0.14, z + dz + 0.004), "steel")
    # Wheel housings: a rounded top edge on each
    for a in v["axles"][1:]:
        for sx in (1, -1):
            xa, xb = sorted((sx * wi, sx * (wi - 0.2)))
            yt = min(rail - 0.05, v["R"] * 2 + 0.1)
            box("body", (xa, yt, a - v["R"] - 0.06), (xb, yt + 0.006, a + v["R"] + 0.06), "dark_steel", skip=("y-",))
    for sx in (1, -1):
        xa, xb = sorted((sx * wi, sx * (wi - 0.03)))
        box("body", (xa, rail - 0.05, zf - 0.0), (xb, rail - 0.02, zr + 0.05), "dark_steel", skip=("y-",))
    ANCH["bed"] = (zf - 0.0, zr + 0.05, fl, rail, wi)


def tail_ram(v, B):
    A = RM
    zt = B.z_tail
    wr = B.width(zt) + 0.015
    r = zt - 0.006
    # Tall vertical lamps on the bed corners: amber indicator over red tail and brake over clear reverse
    lamp("ind", 0.805, 0.945, 1.055, 1.225, r, A["tail_amber"], -1)
    lamp("brake", 0.805, 0.945, 0.875, 1.055, r, A["tail_red"], -1)
    lamp("rev", 0.805, 0.945, 0.755, 0.875, r, A["tail_rev"], -1)
    for sx in (1, -1):
        for yy in (0.75, 1.225):
            box("body", (min(sx * 0.80, sx * 0.95), yy, zt - 0.012), (max(sx * 0.80, sx * 0.95), yy + 0.01, zt + 0.004), "chrome")
    # Tailgate: stamped, handle, lock and the name
    zquad("hatch", -0.78, 0.78, 0.755, 1.235, r - 0.001, A["gate"], -1)
    # Chrome step bumper, black step pad with the tow-ball hole, plate with its lamps
    rf = bumper("bumper_rear", zt, wr, 0.44, 0.64, -1, "chrome", depth=0.14, wrap=0.2)
    box("bumper_rear", (-0.50, 0.64, zt - 0.115), (0.50, 0.655, zt + 0.06), "black", mats={"y+": A["step"]})
    for sx in (1, -1):
        box("bumper_rear", (sx * 0.50 - 0.008, 0.64, zt - 0.115), (sx * 0.50 + 0.008, 0.66, zt + 0.06), "chrome")
    cyl("bumper_rear", (0.0, 0.657, zt - 0.03), 1, 0.026, 0.003, 12, "chrome")
    cyl("bumper_rear", (0.0, 0.658, zt - 0.03), 1, 0.018, 0.003, 12, "black")
    zquad("bumper_rear", -0.153, 0.153, 0.470, 0.620, rf - 0.003, A["plate_r"], -1)
    for sx in (1, -1):
        box("bumper_rear", (sx * 0.20 - 0.025, 0.605, rf - 0.012), (sx * 0.20 + 0.025, 0.635, rf), "black")
    box("bumper_rear", (-0.50, 0.40, zt - 0.10), (0.50, 0.44, zt + 0.02), "black")
    # Receiver hitch
    box("bumper_rear", (-0.04, 0.34, zt - 0.20), (0.04, 0.41, zt - 0.06), "dark_steel")


def under_ram(v, B):
    """What shows under a truck this tall: frame, axles, springs, shocks, drivetrain, tank, spare."""
    R = v["R"]
    zf, zr = v["axles"][0], v["axles"][1]
    zn, zt = B.z_nose, B.z_tail
    xf, xrr = v["track"], v["track_rear"]
    # Ladder frame
    for sx in (1, -1):
        box("body", (sx * 0.355, 0.31, zt + 0.10), (sx * 0.425, 0.44, zn - 0.20), "dark_steel")
    for z in (zn - 0.28, 1.05, 0.40, -0.25, -0.95, -1.80, zt + 0.15):
        box("body", (-0.36, 0.34, z - 0.04), (0.36, 0.42, z + 0.04), "dark_steel")
    # Front axle: diff offset to the driver's side, axle shafts, knuckles, springs, shocks, steering linkage
    cyl("body", (0.0, R, zf), 0, 0.034, 2 * xf - 0.2, 8, "steel", caps=False)
    for sx in (1, -1):
        cyl("body", (sx * (xf - 0.10), R, zf), 0, 0.052, 0.10, 8, "dark_steel")
        cyl("body", (sx * 0.56, 0.47, zf), 1, 0.072, 0.20, 8, "black", cap_mat="dark_steel")
        for dy in (-0.06, -0.02, 0.02, 0.06):
            cyl("body", (sx * 0.56, 0.47 + dy, zf), 1, 0.080, 0.008, 8, "steel", caps=False)
        rod("body", (sx * 0.66, 0.27, zf + 0.20), (sx * 0.60, 0.58, zf + 0.20), 0.020, "black", 5)
        rod("body", (sx * 0.66, 0.27, zf + 0.20), (sx * 0.66, 0.30, zf + 0.20), 0.026, "steel", 5)
        rod("body", (sx * 0.60, R - 0.02, zf - 0.20), (sx * 0.38, 0.40, zf - 0.55), 0.020, "dark_steel", 5)
    rod("body", (-0.70, R + 0.04, zf + 0.17), (0.70, R + 0.04, zf + 0.17), 0.016, "dark_steel", 5)
    # Rear axle with its leaf springs, U-bolts and shocks, the diff cover
    cyl("body", (0.0, R, zr), 0, 0.045, 2 * xrr - 0.1, 8, "dark_steel", caps=False)
    for sx in (1, -1):
        for k, (ln, dy) in enumerate(((1.30, 0.0), (1.04, 0.014), (0.78, 0.028), (0.52, 0.042))):
            box("body", (sx * 0.50 - 0.035, R + 0.05 + dy, zr - ln / 2), (sx * 0.50 + 0.035, R + 0.062 + dy, zr + ln / 2), "dark_steel" if k else "steel")
        for dz in (-0.05, 0.05):
            for dx in (-0.045, 0.045):
                rod("body", (sx * 0.50 + dx, R + 0.03, zr + dz), (sx * 0.50 + dx, R + 0.22, zr + dz), 0.008, "black", 4)
        box("body", (sx * 0.50 - 0.05, R + 0.22, zr - 0.09), (sx * 0.50 + 0.05, R + 0.235, zr + 0.09), "black")
        rod("body", (sx * 0.62, 0.30, zr - 0.16), (sx * 0.52, 0.60, zr - 0.30), 0.020, "black", 5)
        rod("body", (sx * 0.62, 0.30, zr - 0.16), (sx * 0.62, 0.34, zr - 0.16), 0.026, "steel", 5)
    cyl("body", (0.0, R, zr - 0.18), 2, 0.115, 0.03, 12, "steel")
    for k in range(10):
        a = 2 * math.pi * k / 10
        cyl("body", (0.095 * math.cos(a), R + 0.095 * math.sin(a), zr - 0.20), 2, 0.008, 0.01, 6, "dark_steel")
    # Rear drums, in front of each rear brake
    for sx in (1, -1):
        cyl("body", (sx * (xrr + 0.025), R, zr), 0, 0.138, 0.042, 16, "dark_steel", cap_mat="steel")
        for k in range(5):
            a = 2 * math.pi * k / 5
            cyl("body", (sx * (xrr + 0.047), R + 0.075 * math.cos(a), zr + 0.075 * math.sin(a)), 0, 0.011, 0.006, 6, "black")
    # Drivetrain: gearbox, transfer case with its two propshafts, and the tank
    box("body", (-0.17, 0.35, 0.22), (0.17, 0.50, 0.90), "steel")
    box("body", (-0.14, 0.33, -0.38), (0.30, 0.46, 0.22), "dark_steel")
    cyl("body", (0.10, 0.40, -0.15), 2, 0.085, 0.36, 10, "steel")
    rod("body", (0.17, 0.40, 0.20), (0.18, 0.40, zf - 0.12), 0.036, "dark_steel", 8)
    rod("body", (0.10, 0.40, -0.40), (0.0, R + 0.04, zr + 0.14), 0.040, "dark_steel", 8)
    for z, x in ((0.20, 0.17), (zf - 0.12, 0.18), (-0.40, 0.10)):
        cyl("body", (x, 0.40, z), 2, 0.048, 0.05, 8, "steel")
    box("body", (-0.46, 0.33, -0.70), (0.46, 0.55, -1.16), "steel")
    for z in (-0.78, -1.08):
        box("body", (-0.47, 0.32, z - 0.012), (0.47, 0.56, z + 0.012), "black")
    # Spare under the bed, behind the axle
    spare_wheel(v, (0.0, 0.33, -2.05), (0, -1, 0))


def exhaust_ram(v, B):
    """Pipe down the right of the frame, silencer behind the right rear wheel, tail pipe turned out to a chrome tip."""
    zt = B.z_tail
    x = -0.34
    y = 0.37
    zx = zt + 0.07
    cyl("exhaust", (x, y, 0.20), 2, 0.034, 1.20, 8, "dark_steel")
    cyl("exhaust", (x, y, -0.80), 2, 0.034, 1.0, 8, "dark_steel")
    cyl("exhaust", (x, y, -0.50), 2, 0.060, 0.30, 10, "steel")
    cyl("exhaust", (-0.38, 0.34, -1.95), 2, 0.095, 0.82, 10, "steel", cap_mat="dark_steel")
    for z in (-1.70, -2.20):
        cyl("exhaust", (-0.38, 0.34, z), 2, 0.100, 0.014, 10, "dark_steel", caps=False)
    rod("exhaust", (-0.38, 0.34, -2.36), (-0.62, 0.35, -2.40), 0.030, "dark_steel", 8)
    cyl("exhaust", (-0.62, 0.35, zx + 0.07), 2, 0.034, 0.14, 10, "dark_steel")
    cyl("exhaust", (-0.62, 0.35, zx + 0.01), 2, 0.040, 0.06, 10, "chrome")
    for z in (-0.20, -1.40):
        rod("exhaust", (x, y + 0.03, z), (x + 0.04, 0.44, z), 0.006, "black", 4)
    ANCH["exhaust"] = (-0.62, 0.35, zx - 0.03)
    ANCH["exhaust_mount"] = (-0.38, 0.40, -1.60)


def engine_ram(v, B):
    """What lifting the bonnet shows: the radiator, fan, 5.9 V8 with its air cleaner, battery."""
    zn = B.z_nose
    z_cowl = v["roof"][0][0]
    box("body", (-0.45, 0.62, zn - 0.15), (0.45, 1.05, zn - 0.10), "black")
    cyl("body", (0.0, 0.84, zn - 0.30), 2, 0.22, 0.05, 12, "dark_steel")
    for k in range(6):
        a = k * math.pi / 3 + 0.3
        rod("body", (0.0, 0.84, zn - 0.325), (0.20 * math.cos(a), 0.84 + 0.20 * math.sin(a), zn - 0.325), 0.025, "black", 4)
    box("body", (-0.25, 0.55, zn - 0.95), (0.25, 0.92, zn - 0.45), "dark_steel")
    for sx in (1, -1):
        box("body", (sx * 0.20, 0.90, zn - 1.02), (sx * 0.34, 0.98, zn - 0.42), "steel")
    box("body", (-0.13, 0.93, zn - 0.96), (0.13, 1.05, zn - 0.55), "black")
    cyl("body", (0.0, 1.06, zn - 0.75), 1, 0.15, 0.05, 14, "black", cap_mat="dark_steel")
    box("body", (-0.78 + 0.0, 0.62, zn - 0.90), (-0.60, 0.82, zn - 0.62), "black")


def details_ram(v, B):
    """Dodge Ram 1500 (BR/BE, 2000): the tall bonnet and crosshair grille, rectangular lamps, flared arches, separate bed with its tall tail lamps."""
    hood_ram(v, B)
    front_ram(v, B)
    flanks_ram(v, B)
    cab_back_ram(v, B)
    bed_ram(v, B)
    tail_ram(v, B)
    under_ram(v, B)
    exhaust_ram(v, B)
    engine_ram(v, B)


# -- the interior: the 1998-2001 dashboard, split bench, trailer-sized cab --------------------
def art_ram_interior(v):
    A = RM
    A["cluster"] = ram_cluster_art(False)
    A["cluster_lit"] = ram_cluster_art(True)
    swatch("vinyl_r", (92, 94, 100, 255))
    swatch("plastic_r", (62, 64, 68, 255))
    for key, sz, col, seed in (("dash_top", (170, 26, 3), (58, 60, 64), 81), ("carpet", (32, 32, 3), (64, 62, 62), 82), ("headliner", (32, 32, 3), (150, 148, 142), 83)):
        t = hp(sz[0], sz[1], col + (255,), sz[2])
        _noise(t, col, 6, seed)
        A[key] = t
    dt = A["dash_top"]
    # Defroster slots under the screen, the speaker grille in the middle, the airbag door's outline at the passenger's end
    for x0, x1 in ((22, 84), (96, 152)):
        for x in np.arange(x0, x1, 1.8):
            dt.d.rectangle([x, 1.0, x + 0.9, 4.2], fill=(14, 14, 16, 255))
    for yy in range(7, 14, 2):
        dt.d.line([84, yy, 96, yy], fill=(22, 22, 24, 255), width=0.5)
    dt.d.rectangle([84, 6, 96, 14], outline=(80, 82, 86, 255), width=0.3)
    dt.d.rectangle([112, 8, 160, 24], outline=(36, 37, 40, 255), width=0.45)
    dt.d.line([112, 16, 160, 16], fill=(36, 37, 40, 255), width=0.3)
    ptext(dt, 136, 20, "SRS AIRBAG", 1.5, (110, 112, 116, 255))
    circ(dt.d, 10, 10, 1.2, fill=(16, 16, 18, 255), outline=(70, 72, 76, 255), width=0.3)
    dt.commit()
    A["carpet"].commit()
    A["headliner"].commit()
    # Dashboard face, 170 x 36 cm from the driver's end: round vent, headlamp switch, cluster surround, glovebox and the passenger's vent
    f = hp(170, 36, (60, 62, 66, 255), 3)
    _noise(f, (60, 62, 66), 5, 84)
    d = f.d
    for cx in (7.0, 163.0):
        circ(d, cx, 8.0, 4.2, fill=(14, 14, 16, 255), outline=(150, 154, 160, 255), width=0.45)
        for yy in np.arange(5.0, 11.5, 1.1):
            d.line([cx - 3.4, yy, cx + 3.4, yy], fill=(64, 66, 70, 255), width=0.25)
        d.line([cx, 4.0, cx, 12.0], fill=(40, 42, 46, 255), width=0.3)
    d.rectangle([14, 3.0, 28, 12.0], fill=(34, 35, 38, 255), outline=(90, 92, 96, 255), width=0.35)
    circ(d, 21, 7.4, 2.8, fill=(18, 18, 20, 255), outline=(170, 174, 180, 255), width=0.4)
    d.line([21, 7.4, 21, 5.0], fill=(236, 236, 230, 255), width=0.5)
    ptext(f, 21, 10.8, "OFF", 1.3, (190, 190, 186, 255))
    d.rectangle([14, 15, 28, 19], fill=(30, 31, 34, 255), outline=(70, 72, 76, 255), width=0.3)
    ptext(f, 21, 17.3, "FUSES", 1.3, (130, 130, 126, 255))
    d.rectangle([118, 6.0, 162, 33], fill=(52, 54, 58, 255), outline=(30, 31, 34, 255), width=0.6)
    d.rectangle([121, 8.5, 159, 30.5], outline=(70, 72, 76, 255), width=0.3)
    d.rectangle([135, 8.0, 145, 11.2], fill=(120, 124, 130, 255), outline=(30, 30, 32, 255), width=0.3)
    ptext(f, 140, 27.0, "GLOVE BOX", 1.7, (130, 130, 126, 255))
    ptext(f, 86, 33.0, "DODGE", 2.0, (150, 152, 156, 255))
    A["dash_face"] = f.commit()
    # Centre stack, 38 x 43 cm: twin vents, switches, radio with cassette, heater controls, ashtray and the power outlet
    s = hp(38, 43, (46, 48, 52, 255), 6)
    d = s.d
    for x0 in (2.5, 21.5):
        d.rectangle([x0, 1.5, x0 + 14, 8.0], fill=(10, 10, 11, 255), outline=(110, 114, 120, 255), width=0.4)
        for yy in np.arange(2.4, 7.8, 1.0):
            d.line([x0 + 0.8, yy, x0 + 13.2, yy], fill=(48, 50, 54, 255), width=0.3)
    d.rectangle([2, 9.8, 36, 15.0], fill=(26, 27, 30, 255), outline=(80, 82, 86, 255), width=0.3)
    for i in range(6):
        x = 3.6 + i * 5.4
        if i == 2:
            d.polygon([(x + 2.4, 10.6), (x + 0.3, 14.2), (x + 4.5, 14.2)], fill=(210, 40, 36, 255))
        else:
            d.rectangle([x, 10.8, x + 4.2, 14.0], fill=(52, 54, 58, 255), outline=(110, 112, 116, 255), width=0.25)
            d.line([x + 1.0, 12.4, x + 3.2, 12.4], fill=(210, 210, 204, 255), width=0.3)
    d.rectangle([1.5, 16.6, 36.5, 26.4], fill=(16, 16, 18, 255), outline=(130, 134, 140, 255), width=0.4)
    d.rectangle([11, 18.0, 27, 21.4], fill=(22, 70, 52, 255), outline=(60, 62, 66, 255), width=0.3)
    ptext(s, 19, 19.7, "FM 98.7 · CASS", 1.5, (150, 240, 196, 255))
    for cx in (5.4, 32.6):
        circ(d, cx, 20.6, 2.6, fill=(40, 42, 46, 255), outline=(170, 174, 180, 255), width=0.4)
        d.line([cx, 20.6, cx + 0.9, 18.8], fill=(230, 230, 224, 255), width=0.4)
    d.rectangle([8, 23.0, 30, 24.8], fill=(4, 4, 5, 255), outline=(90, 92, 96, 255), width=0.3)
    for x in np.arange(3.0, 36, 3.0):
        d.rectangle([x, 25.4, x + 2.0, 26.0], fill=(160, 164, 170, 255))
    d.rectangle([1.0, 28.0, 37.0, 37.0], fill=(26, 27, 30, 255), outline=(80, 82, 86, 255), width=0.3)
    for cx, lab in ((8.0, "FAN"), (19.0, "MODE"), (30.0, "TEMP")):
        circ(d, cx, 32.0, 3.7, fill=(18, 18, 20, 255), outline=(180, 184, 190, 255), width=0.45)
        circ(d, cx, 32.0, 2.7, fill=(46, 48, 52, 255))
        d.line([cx, 32.0, cx + 1.4, 29.8], fill=(236, 236, 230, 255), width=0.5)
        ptext(s, cx, 36.2, lab, 1.1, (190, 190, 186, 255))
    d.rectangle([3.0, 38.6, 18.0, 41.8], fill=(16, 16, 18, 255), outline=(100, 102, 106, 255), width=0.3)
    ptext(s, 10.5, 40.2, "ASH", 1.6, (150, 150, 146, 255))
    circ(d, 28.0, 40.2, 1.7, fill=(10, 10, 11, 255), outline=(150, 154, 160, 255), width=0.4)
    circ(d, 28.0, 40.2, 0.8, fill=(190, 194, 200, 255))
    ptext(s, 33.5, 40.2, "12V", 1.1, (150, 150, 146, 255))
    A["stack"] = s.commit()
    # Tunnel top: the gaiter's collar, the transfer case's plate
    c = hp(36, 72, (50, 52, 56, 255), 3)
    _noise(c, (50, 52, 56), 5, 85)
    d = c.d
    circ(d, 18, 20, 9.0, fill=(24, 24, 26, 255), outline=(70, 72, 76, 255), width=0.5)
    circ(d, 8.0 + 0, 38.0, 6.2, fill=(24, 24, 26, 255), outline=(70, 72, 76, 255), width=0.5)
    d.rectangle([20, 33, 34, 44], fill=(30, 30, 33, 255), outline=(90, 92, 96, 255), width=0.4)
    ptext(c, 27, 36.0, "4HI", 1.6, (230, 230, 224, 255))
    ptext(c, 27, 39.0, "N", 1.6, (230, 230, 224, 255))
    ptext(c, 27, 42.0, "4LO", 1.6, (230, 230, 224, 255))
    A["console"] = c.commit()
    h = hp(16, 16, (22, 22, 24, 255), 8)
    ram_head(h, 8, 8, 9.5, RAM_CHROME, (22, 22, 24, 255))
    h.d.rectangle([0, 0, 15, 15], outline=(60, 62, 66, 255), width=0.4)
    A["horn"] = h.commit()
    t = hp(10, 10, (0, 0, 0, 0), 10)
    circ(t.d, 5, 5, 4.8, fill=(16, 16, 18, 255), outline=(150, 154, 160, 255), width=0.25)
    for x in (2.7, 5.0, 7.3):
        t.d.line([x, 2.6, x, 7.4], fill=(220, 220, 214, 255), width=0.3)
    t.d.line([2.7, 5.0, 7.3, 5.0], fill=(220, 220, 214, 255), width=0.3)
    for k, (x, y) in {"1": (2.7, 1.9), "3": (5.0, 1.9), "5": (7.3, 1.9), "2": (2.7, 8.1), "4": (5.0, 8.1), "R": (7.3, 8.1)}.items():
        ptext(t, x, y, k, 1.1, (240, 240, 236, 255))
    A["pattern"] = t.commit()
    t = hp(8, 10, (22, 22, 24, 255), 8)
    for y in np.arange(1.0, 10, 1.4):
        t.d.rectangle([0.8, y, 7.2, y + 0.6], fill=(52, 52, 56, 255))
    t.d.rectangle([0, 0, 7, 9], outline=(110, 112, 116, 255), width=0.35)
    A["pedal"] = t.commit()
    t = hp(40, 56, (52, 50, 50, 255), 3)
    _noise(t, (52, 50, 50), 6, 86)
    t.d.rectangle([1, 1, 38, 54], outline=(24, 24, 26, 255), width=0.8)
    for y in np.arange(4, 52, 2.0):
        t.d.line([3, y, 37, y], fill=(40, 38, 38, 255), width=0.3)
    ptext(t, 20, 47, "RAM", 5.0, (110, 108, 108, 255))
    A["mat"] = t.commit()
    tp = hp(80, 8, (150, 154, 160, 255), 3)
    for x in np.arange(2, 78, 2.2):
        tp.d.line([x, 1.5, x, 6.5], fill=(110, 114, 120, 255), width=0.3)
    ptext(tp, 40, 4.2, "DODGE RAM", 3.6, (30, 30, 34, 255))
    A["tread_plate"] = tp.commit()
    # Seats: grey cloth inserts in vinyl bolsters
    for key, w, h_ in (("seat_cush", 40, 50), ("seat_back", 40, 60), ("seat_head", 24, 15), ("armrest", 32, 50)):
        t = hp(w, h_, (108, 110, 116, 255), 3)
        for y in np.arange(0, h_, 1.3):
            t.d.line([0, y, w, y], fill=(100, 102, 110, 255), width=0.3)
        for x in np.arange(0, w, 1.3):
            t.d.line([x, 0, x, h_], fill=(116, 118, 126, 255), width=0.15)
        t.d.rectangle([0, 0, w - 1, h_ - 1], outline=(70, 72, 78, 255), width=1.2)
        if key == "armrest":
            for cy in (14, 36):
                circ(t.d, 9.5, cy, 5.0, fill=(26, 26, 28, 255), outline=(60, 62, 66, 255), width=0.5)
                circ(t.d, 22.5, cy, 5.0, fill=(26, 26, 28, 255), outline=(60, 62, 66, 255), width=0.5)
            t.d.rectangle([13, 2, 19, 6], fill=(50, 52, 56, 255))
        A[key] = t.commit()
    t = hp(24, 15, (60, 62, 68, 255), 3)
    for x in np.arange(0, 24, 1.2):
        t.d.line([x, 0, x, 15], fill=(78, 80, 86, 255), width=0.2)
    t.d.rectangle([0, 0, 23, 14], outline=(40, 40, 46, 255), width=0.5)
    A["pocket"] = t.commit()
    # Cab back: carpeted, two storage lids and speaker grilles; 182 x 72 cm
    t = hp(182, 72, (66, 64, 64, 255), 3)
    _noise(t, (66, 64, 64), 5, 87)
    for x0 in (14, 112):
        t.d.rectangle([x0, 12, x0 + 54, 50], fill=(52, 50, 50, 255), outline=(30, 30, 32, 255), width=0.7)
        t.d.rectangle([x0 + 20, 16, x0 + 34, 20], fill=(24, 24, 26, 255), outline=(90, 92, 96, 255), width=0.4)
        for y in np.arange(26, 48, 2.0):
            t.d.line([x0 + 4, y, x0 + 50, y], fill=(44, 42, 42, 255), width=0.4)
    for x0 in (80, 98):
        t.d.rectangle([x0, 22, x0 + 8, 40], fill=(14, 14, 16, 255), outline=(60, 60, 64, 255), width=0.4)
        for y in np.arange(23, 40, 1.0):
            t.d.line([x0 + 0.6, y, x0 + 7.4, y], fill=(40, 40, 44, 255), width=0.25)
    t.d.rectangle([0, 0, 181, 7], fill=(44, 44, 46, 255))
    A["rearwall"] = t.commit()
    # Door cards, front at the left of the picture: vinyl and cloth, the armrest with its pull cup, switches (driver's), speaker, map pocket
    for key, w, h_, k in (("door_l", 91, 68, 3), ("door_r", 91, 68, 3)):
        t = hp(w, h_, (82, 84, 90, 255), k)
        _noise(t, (82, 84, 90), 5, 88)
        d = t.d
        d.rectangle([0, 0, w - 1, 5], fill=(24, 24, 26, 255))
        d.line([0, 5.5, w, 5.5], fill=(150, 154, 160, 255), width=0.4)
        d.rectangle([4, 10, w - 5, 27], fill=(112, 114, 120, 255), outline=(60, 62, 68, 255), width=0.5)
        for y in np.arange(10.6, 27, 2.4):
            d.line([4, y, w - 5, y], fill=(96, 98, 104, 255), width=0.4)
        d.rectangle([4, 30, w - 5, 41], fill=(70, 72, 78, 255), outline=(34, 34, 38, 255), width=0.5)
        d.rectangle([w * 0.30, 33, w * 0.62, 39], fill=(16, 16, 18, 255), outline=(80, 82, 86, 255), width=0.4)
        if key == "door_l":
            for i, x in enumerate((w * 0.68, w * 0.74, w * 0.80, w * 0.86)):
                d.rectangle([x, 32, x + 4.2, 38], fill=(30, 30, 33, 255), outline=(100, 102, 106, 255), width=0.3)
                d.line([x + 1.0, 35, x + 3.2, 35], fill=(210, 210, 204, 255), width=0.3)
        d.rectangle([w * 0.10, 33, w * 0.22, 38], fill=(180, 184, 190, 255), outline=(40, 40, 44, 255), width=0.3)
        d.rectangle([4, 44, w * 0.60, 60], fill=(60, 62, 68, 255), outline=(30, 30, 34, 255), width=0.5)
        for x in np.arange(5, w * 0.60 - 1, 1.6):
            d.line([x, 45, x, 59], fill=(70, 72, 78, 255), width=0.2)
        d.rectangle([w * 0.66, 45, w - 6, 59], fill=(14, 14, 16, 255), outline=(60, 60, 64, 255), width=0.4)
        for y in np.arange(46.0, 59, 1.1):
            d.line([w * 0.66 + 1, y, w - 7, y], fill=(40, 40, 44, 255), width=0.25)
        d.rectangle([0, 62, w - 1, h_ - 1], fill=(46, 46, 50, 255))
        A[key] = t.commit()


def dash_ram(v, B, sx, belt_y):
    """The wide sweeping dashboard: a padded top, the face with round vents, the hooded cluster over the driver, the stack, the cup holders."""
    A = RM
    Zf = Z_DASH_R
    zc = v["roof"][0][0]
    xe = B.skin(Zf, 0.80) - 0.045
    y0, y1 = 0.80, 1.15
    zb_ = zc - 0.02
    patch("body", lambda u, w: V(xe * (1 - 2 * u), y1 + 0.04 * w, Zf + (zb_ - Zf) * w), 8, 3, A["dash_top"], (0, 1, 0))
    Q("body", [V(xe, y0, Zf), V(-xe, y0, Zf), V(-xe, y1 + 0.001, Zf), V(xe, y1 + 0.001, Zf)], A["dash_face"].corners(), (0, 0, -1))
    Q("body", [V(xe, y0, Zf), V(-xe, y0, Zf), V(-xe, y0, zc - 0.03), V(xe, y0, zc - 0.03)], MAT["black"], (0, -1, 0))
    for sd in (1, -1):
        Q("body", [V(sd * xe, y0, Zf), V(sd * xe, y0, zc - 0.03), V(sd * xe, y1 + 0.04, zb_), V(sd * xe, y1, Zf)], MAT["plastic"], (-sd, 0, 0))
    # The binnacle: cluster in a raised pod, set back under a hood with cheeks
    cy = 1.255
    cz = Zf - 0.008
    cluster_944(V(sx, cy, cz), 12.0, (A["cluster"], A["cluster_lit"]), CL_RAM, 0.19, 0.065, A["horn"])
    hxl, hxr = sx - 0.235, sx + 0.235
    yh = cy + 0.065 + 0.040
    zh0, zh1 = Zf - 0.050, Zf + 0.20
    Q("body", [V(hxr, yh, zh0), V(hxl, yh, zh0), V(hxl, yh + 0.006, zh1), V(hxr, yh + 0.006, zh1)], A["dash_top"].corners(), (0, 1, 0))
    Q("body", [V(hxr, yh - 0.04, zh0), V(hxl, yh - 0.04, zh0), V(hxl, yh, zh0), V(hxr, yh, zh0)], MAT["black"], (0, 0, -1))
    for xx, sd in ((hxr, 1), (hxl, -1)):
        Q("body", [V(xx, y1, zh0 + 0.02), V(xx, yh, zh0), V(xx, yh + 0.006, zh1), V(xx, y1 + 0.02, zh1)], MAT["plastic_r"], (sd, 0, 0))
        Q("body", [V(xx, y1, zh0 + 0.02), V(xx, y1 + 0.02, zh1), V(xx, yh + 0.006, zh1), V(xx, yh, zh0)], MAT["black"], (-sd, 0, 0))
    Q("body", [V(hxr, y1, zh1), V(hxl, y1, zh1), V(hxl, yh + 0.006, zh1), V(hxr, yh + 0.006, zh1)], MAT["plastic_r"], (0, 0, 1))
    # Column cowl under the binnacle, ignition lock on the column
    box("body", (sx - 0.105, 0.78, Zf - 0.12), (sx + 0.105, 0.90, Zf + 0.0), "plastic_r", skip=("z+",))
    cyl("body", (sx + 0.075, 0.855, Zf - 0.124), 2, 0.016, 0.012, 10, "chrome")
    cyl("body", (sx + 0.075, 0.855, Zf - 0.1305), 2, 0.007, 0.002, 8, "black")
    # Centre stack, standing a little out of the face and running down to the tunnel
    sw = 0.19
    box("body", (-sw, 0.62, Zf - 0.022), (sw, y1, zc - 0.05), "plastic_r", skip=("z-",))
    Q("body", [V(sw, 0.72, Zf - 0.0225), V(-sw, 0.72, Zf - 0.0225), V(-sw, 1.15, Zf - 0.0225), V(sw, 1.15, Zf - 0.0225)], A["stack"].corners(), (0, 0, -1))
    # Cup holders pulled out of the dash under the stack
    for dx in (-0.095, 0.095):
        box("body", (dx - 0.085, 0.66, Zf - 0.22), (dx + 0.085, 0.69, Zf - 0.022), "plastic_r", skip=("y+",))
        for dy in (0.0,):
            cyl("body", (dx, 0.69, Zf - 0.12), 1, 0.058, 0.004, 16, "black")
            cyl("body", (dx, 0.693, Zf - 0.12), 1, 0.048, 0.002, 16, "rubber")
            box("body", (dx - 0.085, 0.69, Zf - 0.222), (dx + 0.085, 0.70, Zf - 0.205), "plastic_r")
    # Glovebox handle and the passenger's end
    xg = -0.52
    box("body", (xg - 0.06, 0.955, Zf - 0.014), (xg + 0.06, 0.985, Zf - 0.002), "chrome")
    return xe


def seat_ram(i, x, cushion, z, floor, hw, art):
    """Outer seat of the 40-20-40 bench: cloth inserts, vinyl bolsters, a head restraint on posts."""
    seat_190e(i, x, cushion, z, floor, hw, None, art, "vinyl_r")


def interior_ram(v, B):
    A = RM
    sill = v["sill"]
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    belt_y = ip(z_cowl, v["belt"])
    floor = v["floor"]
    seats = v["seats"]
    sx, scush, sz = seats[0]
    iw = lambda z, y=0.30: B.skin(z, y) - 0.03
    back = -0.465
    d0, d1 = v["doors"]
    zq = sorted({z_cowl - 0.03, back} | {z for z in B.zs if back < z < z_cowl - 0.03}, reverse=True)
    # Floor: carpet with the tunnel running up the middle
    for za, zb in zip(zq, zq[1:]):
        Q("body", [V(-iw(za), floor, za), V(iw(za), floor, za), V(iw(zb), floor, zb), V(-iw(zb), floor, zb)], A["carpet"].corners(), (0, 1, 0))
    ct = floor + 0.13
    box("body", (-0.17, floor, back + 0.02), (0.17, ct, z_cowl - 0.03), "carpet", mats={"y+": A["carpet"]}, skip=("y-", "z-", "z+"))
    for x_ in (sx, -sx):
        flat("body", x_ - 0.20, x_ + 0.20, 0.28, 0.84, floor + 0.004, A["mat"])
    Q("body", [V(-iw(z_cowl - 0.03), floor, z_cowl - 0.03), V(iw(z_cowl - 0.03), floor, z_cowl - 0.03), V(iw(z_cowl - 0.03), belt_y, z_cowl - 0.03), V(-iw(z_cowl - 0.03), belt_y, z_cowl - 0.03)], MAT["black"], (0, 0, -1))
    ybk = ip(back, v["belt"])
    Q("body", [V(iw(back), floor, back), V(-iw(back), floor, back), V(-iw(back), ybk, back), V(iw(back), ybk, back)], A["rearwall"].corners(), (0, 0, 1))
    # Sill plates
    for sd in (1, -1):
        xo = iw((d0 + d1) / 2)
        Q("body", [V(sd * (xo - 0.085), floor + 0.012, d0 - 0.04), V(sd * (xo - 0.085), floor + 0.012, d1 + 0.02), V(sd * (xo + 0.01), floor + 0.012, d1 + 0.02), V(sd * (xo + 0.01), floor + 0.012, d0 - 0.04)],
          A["tread_plate"].corners() if sd > 0 else [A["tread_plate"].corners()[k] for k in (3, 2, 1, 0)], (0, 1, 0))
    # Dashboard, wheel, column and stalks
    xe = dash_ram(v, B, sx, belt_y)
    steering_190e(v.get("wheel_rim", 0.19), A["horn"], ((-6, 0.017, 0.032), (186, 0.017, 0.032), (-60, 0.016, 0.030), (-120, 0.016, 0.030)), (0.095, 0.075))
    steer = V(sx, scush + 0.41, sz + 0.57)
    ANCH["steering"] = tuple(steer)
    ANCH["steering_tilt"] = v.get("steer_tilt", 24.0)
    rod("body", steer + V(0, -0.045, 0.07), (sx, 0.84, Z_DASH_R - 0.09), 0.042, "plastic_r", 10)
    for yy, side in ((0.86, 1), (0.86, -1)):
        rod("body", (sx + side * 0.04, yy - 0.03, steer[2] + 0.11), (sx + side * 0.15, yy - 0.012, steer[2] + 0.085), 0.009, "black", 6)
        cyl("body", (sx + side * 0.155, yy - 0.011, steer[2] + 0.083), 0, 0.013, 0.018, 8, "black")
    pedals_944(v, sx, floor, z_cowl, A["pedal"])
    # Floor shift: gaiter and the long lever with its knob, transfer-case lever to the right of it, the hand brake to the left
    gz = 0.40
    box("body", (-0.17, ct - 0.004, gz - 0.22), (0.17, ct, gz + 0.22), "black", skip=("y-",))
    flat("body", -0.17, 0.17, 0.0, 0.72, ct + 0.003, A["console"])
    box("body", (-0.075, ct, gz - 0.075), (0.075, ct + 0.05, gz + 0.075), "black", skip=("y-",))
    ANCH["gear_pivot"] = (0.0, ct + 0.035, gz)
    ANCH["gear_len"] = v.get("lever_len", 0.30)
    ANCH["gear_pattern"] = (0.045, 0.05, 0.0)
    gp = ANCH["gear_pivot"]
    cyl("body", (gp[0], ct + 0.04, gp[2]), 1, 0.060, 0.045, 14, "black", r1=0.030)
    cyl("body", (gp[0], ct + 0.003, gp[2]), 1, 0.080, 0.006, 14, "chrome")
    L = ANCH["gear_len"]
    cyl("gear_lever", (0, (L - 0.03) / 2, 0), 1, 0.009, L - 0.03, 6, "chrome", caps=False)
    cyl("gear_lever", (0, L - 0.05, 0), 1, 0.021, 0.035, 10, "black", r1=0.030)
    cyl("gear_lever", (0, L - 0.022, 0), 1, 0.030, 0.026, 10, "black", r1=0.027)
    Q("gear_lever", [V(0.027, L - 0.0085, -0.027), V(-0.027, L - 0.0085, -0.027), V(-0.027, L - 0.0085, 0.027), V(0.027, L - 0.0085, 0.027)], A["pattern"].corners(), (0, 1, 0))
    xt = -0.105
    box("body", (xt - 0.05, ct, gz + 0.02), (xt + 0.05, ct + 0.035, gz + 0.12), "black", skip=("y-",))
    rod("body", (xt, ct + 0.03, gz + 0.06), (xt - 0.012, ct + 0.30, gz + 0.02), 0.010, "chrome", 6)
    cyl("body", (xt - 0.014, ct + 0.318, gz + 0.015), 1, 0.026, 0.045, 10, "black", r1=0.020)
    ANCH["handbrake_pivot"] = (0.12, ct + 0.012, 0.26)
    box("handbrake", (-0.006, -0.012, 0.0), (0.006, 0.010, 0.22), "steel")
    box("handbrake", (-0.018, -0.016, 0.19), (0.018, 0.026, 0.285), "black")
    box("handbrake", (-0.013, 0.026, 0.235), (0.013, 0.032, 0.28), "chrome")
    # The bench: two seats and the centre section with the fold-down armrest
    hw = 0.28
    for i, (x, cushion, z) in enumerate(seats):
        seat_ram(i, x, cushion, z, floor, hw, A)
        belt_worn(i, x, cushion, z, hw, top=(x + (1 if x >= 0 else -1) * 0.43, cushion + 0.60, d1 - 0.02))
    cz = seats[0][2]
    cu = seats[0][1]
    box("body", (-0.165, cu - 0.14, cz - 0.24), (0.165, cu - 0.012, cz + 0.26), "vinyl_r", skip=("y+",))
    flat("body", -0.165, 0.165, cz - 0.22, cz + 0.24, cu + 0.001, A["seat_cush"])
    slab("body", (0.0, cu - 0.02, cz - 0.22), (0.0, cu + 0.56, cz - 0.36), 0.165, 0.10, "vinyl_r", A["seat_back"])
    box("body", (-0.16, cu + 0.001, cz - 0.32), (0.16, cu + 0.15, cz + 0.20), "vinyl_r", skip=("y+",))
    flat("body", -0.16, 0.16, cz - 0.32, cz + 0.20, cu + 0.1501, A["armrest"])
    box("body", (-0.17, cu + 0.0, cz - 0.335), (0.17, cu + 0.155, cz - 0.318), "plastic_r")
    # Belt reels low on the B-pillar, and the buckles' stalks
    for sd in (1, -1):
        zr_, yr = d1 - 0.02, 1.00
        xr = sd * (B.skin(zr_, yr) - 0.05)
        box("body", (min(xr, xr - sd * 0.02), yr - 0.08, zr_ - 0.04), (max(xr, xr - sd * 0.02), yr + 0.08, zr_ + 0.04), "black")
        yd = belt_y + 0.12
        xd = sd * (B.skin(zr_, yd) - 0.05)
        box("body", (min(xd, xd - sd * 0.02), yd - 0.025, zr_ - 0.04), (max(xd, xd - sd * 0.02), yd + 0.025, zr_ + 0.04), "black")
    # Door cards: on the doors, and the plain cab sides behind them
    for i, sd in enumerate((1, -1)):
        door = ("door_l", "door_r")[i]
        door_card_190e(B, door, sd, d0 - 0.05, d1 + 0.04, A[("door_l", "door_r")[i]], yb=0.58, nv=6, crank=False)
        door_card_190e(B, "body", sd, d1 - 0.04, back + 0.02, A["door_r"], yb=0.58, nv=6, crank=False)
        xp = sd * (B.skin(d1 + 0.02, 0.9) - 0.040)
        box("body", (min(xp, xp - sd * 0.012), floor + 0.30, d1 - 0.04), (max(xp, xp - sd * 0.012), belt_y + 0.05, d1 + 0.12), "black")
    # Headlining, dome lamp, visors, the grab handle on the passenger's pillar
    za_, zb_ = z_header, z_rh
    zk = sorted({za_, zb_} | {z for z in B.zs if zb_ < z < za_}, reverse=True)
    cx = [-0.76, -0.55, -0.37, -0.18, 0.0, 0.18, 0.37, 0.55, 0.76]
    for za, zb in zip(zk, zk[1:]):
        for a in range(len(cx) - 1):
            pts = [V(cx[a], roof_y(B, za, cx[a]) - 0.03, za), V(cx[a + 1], roof_y(B, za, cx[a + 1]) - 0.03, za), V(cx[a + 1], roof_y(B, zb, cx[a + 1]) - 0.03, zb), V(cx[a], roof_y(B, zb, cx[a]) - 0.03, zb)]
            Q("body", pts, A["headliner"].corners(), (0, -1, 0))
    for sd in (1, -1):
        r = B.ring(z_header)
        xo = r[3][0] * 0.88
        Q("body", [V(sd * 0.76, roof_y(B, za_, 0.76) - 0.03, za_), V(sd * xo, roof_y(B, za_, xo) - 0.03, za_), V(sd * xo, roof_y(B, zb_, xo) - 0.03, zb_), V(sd * 0.76, roof_y(B, zb_, 0.76) - 0.03, zb_)], MAT["lining"], (0, -1, 0))
    yh = roof_y(B, z_header - 0.10, 0.0) - 0.034
    box("body", (-0.80, yh - 0.012, z_header - 0.0), (0.80, yh + 0.012, z_header + 0.06), "plastic")
    for sd, mirror in ((1, False), (-1, True)):
        xa, xb = sorted((sd * 0.10, sd * 0.56))
        yv = roof_y(B, z_header - 0.12, 0.35) - 0.034 - 0.016
        box("body", (xa, yv, z_header - 0.22), (xb, yv + 0.014, z_header - 0.03), "lining", mats={"y-": A["headliner"]})
        if mirror:
            flat("body", xa + 0.05, xb - 0.05, z_header - 0.19, z_header - 0.06, yv - 0.002, P_MIRROR, out=(0, -1, 0))
        rod("body", (sd * 0.72, yv + 0.006, z_header - 0.12), (sd * 0.56, yv + 0.006, z_header - 0.12), 0.007, "chrome", 5)
    yl = roof_y(B, z_header - 0.55, 0.0) - 0.034
    box("body", (-0.07, yl - 0.012, z_header - 0.58), (0.07, yl + 0.0, z_header - 0.49), "plastic")
    Q("body", [V(-0.055, yl - 0.0125, z_header - 0.565), V(0.055, yl - 0.0125, z_header - 0.565), V(0.055, yl - 0.0125, z_header - 0.505), V(-0.055, yl - 0.0125, z_header - 0.505)], MAT["lens"], (0, -1, 0))
    for zz, yy in ((0.62, 1.50), (0.74, 1.72)):
        xx = -(B.skin(zz, yy) - 0.07)
        rod("body", (xx, yy, zz), (xx + 0.045, yy, zz - 0.012), 0.008, "plastic", 5)
    rod("body", (-(B.skin(0.62, 1.50) - 0.07) + 0.045, 1.50, 0.608), (-(B.skin(0.74, 1.72) - 0.07) + 0.045, 1.72, 0.728), 0.010, "plastic", 6)
    # Interior mirror on its stalk
    my = ip(z_header, v["roof"]) - 0.10
    mz = z_header + 0.10
    Q("mirror_in_glass", [V(0.11, my - 0.03, mz + 0.01), V(-0.11, my - 0.03, mz - 0.02), V(-0.11, my + 0.03, mz - 0.025), V(0.11, my + 0.03, mz + 0.005)],
      [P_MIRROR.uv(0, 0), P_MIRROR.uv(1, 0), P_MIRROR.uv(1, 1), P_MIRROR.uv(0, 1)], (0.2, -0.1, -1))
    box("body", (-0.12, my - 0.04, mz + 0.012), (0.12, my + 0.04, mz + 0.03), "black")
    box("body", (-0.122, my - 0.042, mz + 0.01), (0.122, my + 0.042, mz + 0.012), "plastic")
    rod("body", (0.0, my + 0.04, mz + 0.026), (0.0, my + 0.115, mz + 0.06), 0.008, "black", 5)
    ANCH["kmh_max"] = v.get("kmh_max", 200.0)
    ANCH["rpm_max"] = v.get("rpm_max", 6000.0)


VIEWS_RAM = {
    "nose": ((2.0, 1.2, 4.6), (0.1, 0.8, 2.4), 30, 0.0),
    "nose_low": ((1.0, 0.6, 4.4), (0.0, 0.6, 2.4), 30, 0.0),
    "front34": ((3.6, 1.5, 4.4), (0, 0.95, 1.2), 34, 0.0),
    "rear34": ((-3.0, 1.7, -5.2), (0, 0.9, -1.4), 34, 0.0),
    "tail": ((-0.8, 1.2, -4.6), (0, 0.9, -2.5), 30, 0.0),
    "top": ((0.01, 7.0, -0.1), (0, 0.5, -0.1), 30, 0.0),
    "bed": ((1.2, 3.4, -4.2), (0, 0.9, -1.5), 40, 0.0),
    "wheel": ((3.3, 0.40, 1.55), (0.80, 0.38, 1.55), 20, 0.0),
    "side_door": ((3.8, 1.2, 0.3), (0.9, 1.0, 0.3), 30, 0.0),
    "under": ((1.8, 0.10, -3.6), (0, 0.3, -1.4), 55, 0.0),
    "dash": ((0.45, 1.52, -0.12), (0.0, 1.1, 0.8), 62, 0.0),
    "cluster": ((0.45, 1.50, -0.05), (0.45, 1.25, 0.72), 22, 0.0),
    "cabin_r": ((0.45, 1.5, -0.1), (-1.0, 1.1, 0.4), 70, 0.0),
    "cabin_l": ((-0.45, 1.5, -0.1), (1.0, 1.1, 0.4), 70, 0.0),
    "seats": ((0.0, 1.9, -0.9), (0.0, 0.7, 0.1), 70, 0.0),
    "stack": ((0.0, 1.3, 0.1), (0.0, 0.95, 0.75), 40, 0.0),
    "door_l": ((0.05, 1.15, 0.50), (1.0, 0.95, 0.0), 62, 0.0),
    "door_r2": ((-0.05, 1.15, 0.50), (-1.0, 0.95, 0.0), 62, 0.0),
    "rearwall": ((0.0, 1.3, 0.1), (0.0, 1.0, -0.5), 65, 0.0),
    "console": ((0.0, 1.6, -0.2), (0.0, 0.6, 0.45), 55, 0.0),
    "roof_in": ((0.0, 0.9, -0.1), (0.0, 1.9, 0.45), 85, 0.0),
    "under_side": ((4.2, 0.10, -1.0), (0.0, 0.42, -1.0), 38, 0.0),
    "under_side_f": ((4.2, 0.10, 1.2), (0.0, 0.42, 1.2), 38, 0.0),
    "under_rear": ((-0.5, 0.10, -5.2), (0.0, 0.45, -1.8), 45, 0.0),
    "door_r": ((0.3, 1.2, 0.35), (-0.9, 0.95, 0.3), 60, 0.0),
    "cab_back": ((0.0, 1.45, 0.0), (0.0, 1.45, -0.6), 70, 0.0),
    "rear_win": ((0.0, 1.9, -3.4), (0.0, 1.55, -0.5), 28, 0.0),
    "under_up_r": ((0.0, -2.2, -1.2), (0.0, 0.45, -1.3), 62, 0.0),
    "under_up_f": ((0.0, -2.2, 1.0), (0.0, 0.45, 0.9), 62, 0.0),
    "under_f": ((-1.6, 0.10, 3.4), (0, 0.3, 1.2), 55, 0.0),
}

# <<< RAM END


# >>> FLEET DETAIL BEGIN
# ====================================================================== the rest of the fleet in detail =
# What the Volvo, the Defender, the two lorries and the dozer share: art drawn from a description of the cab
# (cabin_art), the cab itself built round the 190 E's seats, door cards and wheel (cabin_fleet), wheels, running gear.
for _n, _c in {"vinyl_blue": (44, 56, 84, 255), "vinyl_black": (30, 30, 33, 255), "vinyl_brown": (78, 60, 44, 255),
               "vinyl_grey": (72, 74, 78, 255), "cat_black": (26, 26, 28, 255)}.items():
    swatch(_n, _c)

CLF = {"speed": (15.8 / 44, 0.5), "rpm": (30.8 / 44, 0.5), "fuel": (4.6 / 44, 1 - 10.1 / 14), "temp": (4.6 / 44, 1 - 3.9 / 14)}


def dial_art(p, lit, cx, cy, r, sweep, labels, minor=0, red=None, size=None):
    """One dial of an instrument panel: ticks and figures round a sweep in degrees clockwise from the top."""
    d = p.d
    face = (40, 26, 12, 255) if lit else (18, 19, 22, 255)
    ink = (255, 196, 100, 255) if lit else (224, 224, 216, 255)
    circ(d, cx, cy, r + 0.5, fill=(60, 40, 18, 255) if lit else (70, 72, 76, 255))
    circ(d, cx, cy, r, fill=face)
    n = len(labels)
    a0, a1 = sweep
    for i, lab in enumerate(labels):
        a = math.radians(a0 + (a1 - a0) * i / max(1, n - 1))
        col = (230, 60, 40, 255) if red is not None and i >= red and not lit else ink
        d.line([cx + (r - 1.1) * math.sin(a), cy - (r - 1.1) * math.cos(a), cx + (r - 0.25) * math.sin(a), cy - (r - 0.25) * math.cos(a)], fill=col, width=0.28)
        if lab:
            ptext(p, cx + (r - 2.3) * math.sin(a), cy - (r - 2.3) * math.cos(a), lab, size or (r * 0.2 if r > 5 else r * 0.3), col)
        if minor and i < n - 1:
            for m in range(1, minor + 1):
                b = a + math.radians((a1 - a0) / (n - 1) * m / (minor + 1))
                d.line([cx + (r - 0.8) * math.sin(b), cy - (r - 0.8) * math.cos(b), cx + (r - 0.25) * math.sin(b), cy - (r - 0.25) * math.cos(b)], fill=ink, width=0.15)
    return ink


def cluster_art_fleet(lit, o):
    """Instrument panel, 44 x 14 cm: temperature over fuel, speedometer, rev counter, a block of warning lamps (table CLF)."""
    p = hp(44, 14, (20, 12, 6, 255) if lit else o.get("panel", (8, 8, 9)) + (255,), 6)
    d = p.d
    ink = dial_art(p, lit, 4.6, 3.9, 3.0, (-60, 60), ["C", "", "H"], red=2)
    dial_art(p, lit, 4.6, 10.1, 3.0, (-60, 60), ["E", "", "F"])
    ptext(p, 4.6, 5.6, "°C", 0.9, ink)
    ptext(p, 4.6, 11.8, o.get("fuel", "FUEL"), 0.9, ink)
    dial_art(p, lit, 15.8, 7.0, 6.3, (-135, 135), o["kmh"], minor=1)
    ptext(p, 15.8, 3.8, "km/h", 1.1, ink)
    ptext(p, 15.8, 2.2, o["brand"], 0.9, ink)
    d.rectangle([13.4, 9.6, 18.0, 11.0], fill=(20, 12, 6, 255) if lit else (8, 8, 9, 255), outline=(90, 92, 96, 255), width=0.2)
    ptext(p, 15.8, 10.4, o.get("odo", "127405"), 1.1, ink)
    dial_art(p, lit, 30.8, 7.0, 6.3, (-135, 135), o["rpm"], minor=1, red=o.get("red"))
    ptext(p, 30.8, 10.2, o.get("rpm_unit", "x100 r/min"), 0.9, ink)
    d.rectangle([38.6, 1.0, 42.8, 12.8], fill=(40, 24, 10, 255) if lit else (22, 22, 24, 255), outline=(70, 72, 76, 255), width=0.25)
    lamps = ((230, 40, 30), (230, 170, 30), (40, 200, 60), (40, 120, 230), (230, 40, 30), (230, 170, 30))
    for i, col in enumerate(lamps):
        circ(d, 39.9 + 2.0 * (i % 2), 3.0 + 3.6 * (i // 2), 0.75, fill=(70, 40, 16, 255) if lit else col + (255,), outline=(8, 8, 9, 255), width=0.15)
    return p.commit()


def wheel_art_fleet(style, tyre, col=(196, 198, 202), n=5, brand="", rim=0.66, k=3):
    """A wheel's face out to the tyre's edge, 96 units across: lettering on the sidewall, the rim, openings onto the brake."""
    p = hp(96, 96, (0, 0, 0, 0), k)
    d = p.d
    c = 48
    rr = 48 * rim
    dark, light = shade_c(col + (255,), 0.72), shade_c(col + (255,), 1.12)
    d.ellipse([0, 0, 95, 95], fill=(24, 24, 25, 255))
    ro = (48 + rr) / 2 + 3.0
    arc_text(p, c, c, ro, tyre, min(3.4, (48 - rr) * 0.24), (96, 96, 100, 255), -170, 5.8 * 43.4 / ro)
    circ(d, c, c, rr + 1.7, fill=(36, 36, 38, 255))
    circ(d, c, c, rr, fill=light)
    circ(d, c, c, rr - 1.3, fill=dark)
    circ(d, c, c, rr - 2.4, fill=col + (255,))
    if style == "cap":
        # A steel wheel under a bright trim ring and a centre cap
        circ(d, c, c, rr - 2.4, fill=(214, 218, 224, 255))
        circ(d, c, c, rr - 6.0, fill=(60, 62, 66, 255))
        for i in range(16):
            a = i * 2 * math.pi / 16
            poly = [(c + (rr - 9.5 + dr) * math.sin(a + da), c - (rr - 9.5 + dr) * math.cos(a + da)) for dr, da in ((-1.6, -0.09), (1.6, -0.075), (1.6, 0.075), (-1.6, 0.09))]
            d.polygon(poly, fill=(0, 0, 0, 0))
        circ(d, c, c, rr - 12.5, fill=(150, 154, 160, 255))
        circ(d, c, c, rr - 13.3, fill=(222, 226, 230, 255))
        circ(d, c, c, rr - 17.0, fill=(196, 200, 206, 255), outline=(140, 144, 150, 255), width=0.3)
        circ(d, c, c, 5.6, fill=(30, 32, 36, 255), outline=(232, 236, 240, 255), width=0.5)
        ptext(p, c, c, brand, 2.2, (232, 236, 240, 255))
    else:
        # A pressed steel disc: hand holes round a raised centre, the studs, the hub
        holes = {"steel": 0.60, "truck": 0.66, "heavy": 0.70}[style]
        hub = {"steel": 0.36, "truck": 0.42, "heavy": 0.46}[style]
        circ(d, c, c, rr * (holes + 0.17), fill=dark)
        circ(d, c, c, rr * (holes + 0.14), fill=col + (255,))
        for i in range(n):
            a = i * 2 * math.pi / n + math.pi / n
            poly = []
            for t in np.linspace(0, 2 * math.pi, 16, endpoint=False):
                r_, w_ = rr * holes + rr * 0.075 * math.cos(t), rr * (0.11 if style != "steel" else 0.085) * math.sin(t)
                poly.append((c + r_ * math.sin(a) + w_ * math.cos(a), c - r_ * math.cos(a) + w_ * math.sin(a)))
            d.polygon(poly, fill=(0, 0, 0, 0))
            d.line(poly + [poly[0]], fill=dark, width=0.4)
        circ(d, c, c, rr * hub + 1.0, fill=dark)
        circ(d, c, c, rr * hub, fill=light)
        circ(d, c, c, rr * hub - 1.2, fill=col + (255,))
        for i in range(n):
            a = i * 2 * math.pi / n
            x, y = c + rr * hub * 0.72 * math.sin(a), c - rr * hub * 0.72 * math.cos(a)
            circ(d, x, y, rr * 0.052, fill=(60, 62, 66, 255))
            circ(d, x, y, rr * 0.032, fill=(176, 180, 186, 255))
        circ(d, c, c, rr * hub * 0.46, fill=(52, 54, 58, 255), outline=dark, width=0.4)
        circ(d, c, c, rr * hub * 0.30, fill=(90, 92, 96, 255) if style != "steel" else light)
        if brand:
            ptext(p, c, c, brand, rr * hub * 0.17, (20, 20, 22, 255))
    return p.commit()


def tread_art(mud=False):
    t = hp(32, 16, (32, 32, 33, 255), 4)
    if mud:
        for x in range(0, 32, 8):
            for y0, dx in ((0.5, 0.0), (8.5, 4.0)):
                t.d.polygon([(x + dx, y0), (x + dx + 5.0, y0), (x + dx + 6.4, y0 + 6.0), (x + dx + 1.4, y0 + 6.0)], fill=(12, 12, 13, 255))
    else:
        for gx in (8.0, 24.0):
            t.d.line([gx, 0, gx, 15], fill=(10, 10, 11, 255), width=1.5)
        for x in range(0, 32, 4):
            t.d.line([x, 0, x + 3, 15.5], fill=(14, 14, 15, 255), width=0.4)
    return t.commit()


def well_art():
    """What is seen through a wheel's openings where there is no disc: the dark of the drum."""
    b = hp(48, 48, (14, 14, 16, 255), 2)
    circ(b.d, 24, 24, 21, fill=(30, 31, 34, 255))
    circ(b.d, 24, 24, 12, fill=(20, 20, 22, 255))
    return b.commit()


def drum_brake(R):
    """A finned brake drum behind a lorry's wheel."""
    cyl("brake", (-0.03, 0, 0), 0, R * 0.50, 0.12, 16, "dark_steel")
    cyl("brake", (-0.03, 0, 0), 0, R * 0.53, 0.02, 16, "steel", caps=False)
    cyl("brake", (0.04, 0, 0), 0, R * 0.22, 0.10, 10, "dark_steel")


def plate_art(text, w=52, h=11, fg=(18, 18, 20, 255), bg=(240, 240, 232, 255), band=None, k=4, size=6.4):
    """A number plate w x h cm; band gives the colour of a national strip at its left."""
    p = hp(w, h, bg, k)
    p.d.rectangle([0, 0, w - 1, h - 1], outline=fg, width=0.45)
    x0 = 0.0
    if band:
        p.d.rectangle([0.5, 0.5, 4.8, h - 1.5], fill=band)
        x0 = 5.0
    ptext(p, x0 + (w - x0) / 2, h / 2 + 0.2, text, size, fg)
    return p.commit()


def strip_art(w, h, base, line, pitch=1.6, edge=None, k=3, across=False):
    """A ribbed strip: a rubbing strip, a grille of slots, a tread plate."""
    p = hp(w, h, base, k)
    if across:
        for y in np.arange(0.6, h - 0.4, pitch):
            p.d.line([0.4, y, w - 0.4, y], fill=line, width=pitch * 0.3)
    else:
        for x in np.arange(0.8, w - 0.4, pitch):
            p.d.line([x, 0.5, x, h - 0.5], fill=line, width=pitch * 0.3)
    if edge:
        p.d.rectangle([0, 0, w - 1, h - 1], outline=edge, width=0.4)
    return p.commit()


def cabin_art(A, o):
    """
    The art of a cab from a description o: brand, colours (dash, card, cloth, cloth2, carpet, head), dial figures
    (kmh, rpm, red), vents ("round" or "square"), wood, radio, seat ("pleat", "check" or "vinyl"), doors (lengths in cm).
    """
    dash, card, cloth_, cloth2 = o["dash"], o["card"], o["cloth"], o["cloth2"]
    seed = o.get("seed", 70)
    kk = o.get("k", 3)       # pixels per centimetre of the larger panels
    bright = (150, 154, 160, 255)
    A["cluster"], A["cluster_lit"] = cluster_art_fleet(False, o), cluster_art_fleet(True, o)
    for key, sz, col in (("dash_top", (150, 22, 2), dash), ("carpet", (32, 32, 3), o["carpet"]), ("headliner", (32, 32, 3), o["head"])):
        t = hp(sz[0], sz[1], col + (255,), sz[2])
        _noise(t, col, 6, seed + len(key))
        A[key] = t
    for x in list(np.arange(16, 60, 1.8)) + list(np.arange(92, 134, 1.8)):
        A["dash_top"].d.rectangle([x, 17.5, x + 0.9, 20.5], fill=(12, 12, 13, 255))
    for key in ("dash_top", "carpet", "headliner"):
        A[key].commit()
    wood = o.get("wood")

    def vent(d, cx, cy, r):
        if o.get("vents", "square") == "round":
            circ(d, cx, cy, r, fill=(14, 14, 16, 255), outline=bright, width=0.4)
            for yy in np.arange(cy - r + 1.0, cy + r - 0.5, 1.0):
                d.line([cx - r * 0.8, yy, cx + r * 0.8, yy], fill=(60, 62, 66, 255), width=0.25)
        else:
            d.rectangle([cx - r * 1.5, cy - r, cx + r * 1.5, cy + r], fill=(10, 10, 11, 255), outline=(90, 92, 96, 255), width=0.3)
            for yy in np.arange(cy - r + 0.9, cy + r, 1.0):
                d.line([cx - r * 1.5 + 0.8, yy, cx + r * 1.5 - 0.8, yy], fill=(48, 50, 54, 255), width=0.3)

    # Dashboard face, 150 x 22 cm from the driver's end to the passenger's
    f = hp(150, 22, dash + (255,), kk)
    _noise(f, dash, 5, seed + 1)
    d = f.d
    for cx in (7.5, 142.5):
        vent(d, cx, 6.5, 3.4)
    for i, lab in enumerate(o.get("switches", ("LIGHTS", "FOG", "HEAT"))):
        x = 17.0 + i * 7.0
        d.rectangle([x, 9.5, x + 4.6, 13.5], fill=(22, 22, 24, 255), outline=(100, 102, 106, 255), width=0.3)
        d.line([x + 1.2, 11.6, x + 3.4, 11.6], fill=(220, 220, 214, 255), width=0.35)
        ptext(f, x + 2.4, 16.0, lab, 1.2, (190, 190, 186, 255))
    d.rectangle([92, 2.0, 138, 20], fill=shade_c(dash + (255,), 1.12), outline=shade_c(dash + (255,), 2.2), width=0.5)
    if wood:
        d.rectangle([92, 0, 138, 4.0], fill=(116, 82, 48, 255))
        for x in np.arange(93, 138, 1.4):
            d.line([x, 0.2, x + 0.4, 3.8], fill=(60, 38, 22, 255) if int(x * 3) % 3 else (150, 112, 70, 255), width=0.25)
    circ(d, 115, 12.5, 1.5, fill=(160, 164, 170, 255), outline=(50, 52, 56, 255), width=0.4)
    ptext(f, 115, 17.5, o["brand"], 1.7, shade_c(dash + (255,), 3.0))
    A["dash_face"] = f.commit()
    # Centre stack, 34 x 55 cm: vents, a row of switches with the hazard triangle, the radio, the heater, an ashtray
    s = hp(34, 55, shade_c(dash + (255,), 0.9), kk + 1)
    d = s.d
    for cx in (9.0, 25.0):
        vent(d, cx, 4.6, 3.0)
    d.rectangle([1.5, 9.5, 32.5, 15.0], fill=(22, 22, 24, 255), outline=(70, 72, 76, 255), width=0.3)
    for i in range(6):
        x = 4.0 + i * 5.0
        if i == 2:
            d.polygon([(x + 2.5, 10.4), (x + 0.4, 14.0), (x + 4.6, 14.0)], fill=(210, 40, 36, 255))
        else:
            d.rectangle([x, 10.6, x + 4.0, 13.8], fill=(44, 46, 50, 255), outline=(100, 102, 106, 255), width=0.25)
            d.line([x + 1.0, 12.2, x + 3.0, 12.2], fill=(200, 200, 194, 255), width=0.3)
    d.rectangle([1.0, 17.0, 33.0, 28.5], fill=(16, 16, 18, 255), outline=(120, 124, 130, 255), width=0.4)
    d.rectangle([9.5, 18.5, 24.5, 22.5], fill=(34, 74, 58, 255), outline=(60, 62, 66, 255), width=0.3)
    ptext(s, 17.0, 20.6, o.get("radio", "FM 93.4"), 1.6, (150, 236, 196, 255))
    for cx in (4.8, 29.2):
        circ(d, cx, 20.5, 2.2, fill=(40, 42, 46, 255), outline=bright, width=0.3)
    d.rectangle([5.0, 24.6, 29.0, 26.4], fill=(4, 4, 5, 255), outline=(80, 82, 86, 255), width=0.3)
    d.rectangle([1.0, 30.0, 33.0, 41.0], fill=(24, 24, 26, 255), outline=(70, 72, 76, 255), width=0.3)
    if o.get("heater", "knobs") == "knobs":
        for cx in (6.5, 17.0, 27.5):
            circ(d, cx, 35.0, 3.6, fill=(18, 18, 20, 255), outline=(170, 174, 180, 255), width=0.4)
            circ(d, cx, 35.0, 2.6, fill=(40, 42, 46, 255))
            d.line([cx, 35.0, cx + 1.2, 32.8], fill=(230, 230, 224, 255), width=0.5)
    else:
        for i, (yy, col) in enumerate(((32.2, (200, 50, 40)), (35.5, (60, 110, 210)), (38.8, (220, 220, 214)))):
            d.rectangle([4.0, yy - 0.4, 30.0, yy + 0.4], fill=(6, 6, 7, 255))
            d.rectangle([9.0 + i * 6.5, yy - 1.2, 11.4 + i * 6.5, yy + 1.2], fill=col + (255,), outline=(20, 20, 22, 255), width=0.2)
    if wood:
        d.rectangle([0, 42.5, 33, 45.5], fill=(116, 82, 48, 255))
    d.rectangle([5.0, 47.0, 29.0, 53.0], fill=(18, 18, 20, 255), outline=(100, 102, 106, 255), width=0.3)
    circ(d, 28.0, 50.0, 1.3, fill=(60, 62, 66, 255), outline=bright, width=0.3)
    A["stack"] = s.commit()
    # The wheel's centre, the shift pattern, a pedal's rubber, a floor mat, the sill plate
    h = hp(14, 14, (14, 14, 16, 255), 6)
    circ(h.d, 7, 7, 6.4, outline=(120, 124, 130, 255), width=0.3)
    ptext(h, 7, 7, o.get("horn", o["brand"]), o.get("horn_size", 2.0), (214, 218, 224, 255))
    A["horn"] = h.commit()
    t = hp(10, 10, (0, 0, 0, 0), 8)
    circ(t.d, 5, 5, 4.8, fill=(16, 16, 18, 255), outline=bright, width=0.25)
    gates = o.get("gates", {"1": (2.7, 1.9), "3": (5.0, 1.9), "5": (7.3, 1.9), "2": (2.7, 8.1), "4": (5.0, 8.1), "R": (7.3, 8.1)})
    for x in sorted({g[0] for g in gates.values()}):
        ys = [g[1] for g in gates.values() if g[0] == x]
        t.d.line([x, 2.6 if min(ys) < 5 else 5.0, x, 7.4 if max(ys) > 5 else 5.0], fill=(220, 220, 214, 255), width=0.3)
    t.d.line([min(g[0] for g in gates.values()), 5.0, max(g[0] for g in gates.values()), 5.0], fill=(220, 220, 214, 255), width=0.3)
    for key, (x, y) in gates.items():
        ptext(t, x, y, key, 1.1, (240, 240, 236, 255))
    A["pattern"] = t.commit()
    A["pedal"] = strip_art(8, 10, (22, 22, 24, 255), (52, 52, 56, 255), 1.4, (110, 112, 116, 255), k=6, across=True)
    t = hp(40, 56, o["carpet"] + (255,), kk)
    _noise(t, shade_c(o["carpet"] + (255,), 0.85)[:3], 6, seed + 2)
    if o.get("rubber_mat"):
        for y in np.arange(3, 54, 2.0):
            t.d.line([3, y, 36, y], fill=(14, 14, 15, 255), width=0.5)
    t.d.rectangle([1, 1, 38, 54], outline=(80, 80, 84, 255), width=0.5)
    ptext(t, 20, 47, o["brand"], 3.2, (170, 170, 166, 255))
    A["mat"] = t.commit()
    tp = hp(80, 8, bright, 3)
    for x in np.arange(2, 78, 2.2):
        tp.d.line([x, 1.5, x, 6.5], fill=(110, 114, 120, 255), width=0.3)
    ptext(tp, 40, 4.2, o["brand"], 3.6, (30, 30, 34, 255))
    A["tread_plate"] = tp.commit()
    # Seats
    style = o.get("seat", "pleat")
    for key, w, h_ in (("seat_cush", 35, 46), ("seat_back", 35, 55), ("seat_head", 24, 15)):
        t = hp(w, h_, cloth_ + (255,), kk)
        if style == "vinyl":
            _noise(t, cloth_, 4, seed + 3)
            for x in np.arange(5.0, w, 6.0):
                t.d.line([x, 0, x, h_], fill=cloth2 + (255,), width=0.35)
            t.d.rectangle([0, 0, w - 1, h_ - 1], outline=cloth2 + (255,), width=0.6)
        elif style == "check":
            for y in np.arange(0, h_, 3.0):
                t.d.line([0, y, w, y], fill=cloth2 + (255,), width=0.5)
            for x in np.arange(0, w, 3.0):
                t.d.line([x, 0, x, h_], fill=cloth2 + (255,), width=0.5)
                t.d.line([x + 1.5, 0, x + 1.5, h_], fill=shade_c(cloth_ + (255,), 1.25), width=0.15)
        else:
            for y in np.arange(0, h_, 2.4):
                t.d.line([0, y, w, y], fill=cloth2 + (255,), width=0.5)
                t.d.line([0, y + 0.6, w, y + 0.6], fill=shade_c(cloth_ + (255,), 1.25), width=0.3)
            for x in np.arange(0, w, 3.0):
                t.d.line([x, 0, x, h_], fill=shade_c(cloth_ + (255,), 0.9), width=0.12)
        A[key] = t.commit()
    A["pocket"] = strip_art(24, 15, shade_c(card + (255,), 0.75), shade_c(card + (255,), 1.2), 1.2, shade_c(card + (255,), 1.4))
    # Door cards, front at the left of the picture, 68 units for the height between floor and waist
    for key, w in zip(("door_f", "door_r"), o.get("doors", (90,))):
        t = hp(w, 68, card + (255,), kk)
        _noise(t, card, 5, seed + 4)
        d = t.d
        d.rectangle([0, 0, w - 1, 5], fill=shade_c(card + (255,), 0.5))
        d.line([0, 5.5, w, 5.5], fill=(190, 194, 200, 255) if o.get("bright_trim", True) else shade_c(card + (255,), 0.4), width=0.4)
        if wood:
            d.rectangle([2, 10, w - 3, 14.5], fill=(116, 82, 48, 255))
        else:
            d.rectangle([2, 9, w - 3, 22], fill=cloth_ + (255,), outline=shade_c(card + (255,), 0.6), width=0.4)
            for x in np.arange(4, w - 4, 2.4):
                d.line([x, 9.5, x, 21.5], fill=cloth2 + (255,), width=0.3)
        d.rectangle([4, 24, w - 5, 40], fill=shade_c(card + (255,), 0.88), outline=shade_c(card + (255,), 0.6), width=0.4)
        d.rectangle([w * 0.30, 28, w * 0.58, 35], fill=(14, 14, 16, 255), outline=(70, 72, 76, 255), width=0.4)
        d.rectangle([w * 0.66, 30, w * 0.74, 33], fill=(186, 190, 196, 255), outline=(40, 40, 44, 255), width=0.3)
        d.rectangle([4, 43, w * 0.62, 59], fill=shade_c(card + (255,), 0.72), outline=shade_c(card + (255,), 0.4), width=0.5)
        d.line([4, 45.5, w * 0.62, 45.5], fill=shade_c(card + (255,), 1.5), width=0.5)
        d.rectangle([w * 0.68, 44, w - 6, 58], fill=(14, 14, 16, 255), outline=(60, 60, 64, 255), width=0.4)
        for y in np.arange(45.0, 58, 1.1):
            d.line([w * 0.68 + 1, y, w - 7, y], fill=(40, 40, 44, 255), width=0.25)
        d.rectangle([0, 62, w - 1, 67], fill=shade_c(card + (255,), 0.8))
        A[key] = t.commit()
    return A


def glass_clear(B, z, y):
    """How far the windscreen stands above height y at station z (negative: y is outside the glass)."""
    return ip(z, B.v["roof"]) - y


def cabin_fleet(v, B, A, o=None):
    """
    A cab in detail from the art of cabin_art: carpet, dashboard with a hooded binnacle and the centre stack, wheel,
    pedals, console with the lever and handbrake, the 190 E's seats and door cards, headlining, visors and mirror.
    o: vinyl, seat_hw, rear_doors (z front, z rear), wall, load (z of the tailgate), spokes, hub, column ("dash" or "floor").
    """
    o = o or {}
    sill = v["sill"]
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    belt_y = ip(z_cowl, v["belt"])
    floor = v.get("floor", sill + 0.05)
    seats = v["seats"]
    sx, scush, sz = seats[0]
    hw = o.get("seat_hw", 0.235)
    vin = o.get("vinyl", "vinyl_black")
    d0, d1 = v["doors"]
    back = min(s[2] for s in seats) - 0.42
    if o.get("wall", True):
        back = max(back, z_base + 0.03)
    iw = lambda z, y=None: B.skin(z, floor + 0.10 if y is None else y) - 0.03
    zw = z_cowl - 0.03
    zq = sorted({zw, back} | {z for z in B.zs if back < z < zw}, reverse=True)
    for za, zb in zip(zq, zq[1:]):
        Q("body", [V(-iw(za), floor, za), V(iw(za), floor, za), V(iw(zb), floor, zb), V(-iw(zb), floor, zb)], A["carpet"].corners(), (0, 1, 0))
    for sd in (1, -1):
        flat("body", sd * sx - 0.20, sd * sx + 0.20, sz - 0.06, min(sz + 0.50, zw - 0.12), floor + 0.004, A["mat"])
    Q("body", [V(-iw(zw), floor, zw), V(iw(zw), floor, zw), V(iw(zw), belt_y, zw), V(-iw(zw), belt_y, zw)], MAT["black"], (0, 0, -1))
    ybk = ip(back, v["belt"])
    Q("body", [V(-iw(back), floor, back), V(iw(back), floor, back), V(iw(back), ybk, back), V(-iw(back), ybk, back)], MAT[o.get("wall_mat", "trim")], (0, 0, 1))
    # Sill tread plates under the doors
    for sd in (1, -1):
        for za, zb in [(d0 - 0.05, d1 + 0.02)] + ([o["rear_doors"]] if o.get("rear_doors") else []):
            xo = iw((za + zb) / 2)
            c = A["tread_plate"].corners()
            Q("body", [V(sd * (xo - 0.085), floor + 0.012, za), V(sd * (xo - 0.085), floor + 0.012, zb), V(sd * (xo + 0.01), floor + 0.012, zb), V(sd * (xo + 0.01), floor + 0.012, za)],
              c if sd > 0 else [c[k] for k in (3, 2, 1, 0)], (0, 1, 0))
    # Dashboard: padded top, the face, the soffit under it
    Zf = o.get("dash_z", z_cowl - 0.24)
    y1 = belt_y - 0.015
    y0 = y1 - o.get("dash_h", 0.215)
    xe = B.skin(Zf, y1 - 0.10) - 0.045
    zb_ = z_cowl - 0.02
    patch("body", lambda u, w: V(xe * (1 - 2 * u), y1 + 0.012 * w, Zf + (zb_ - Zf) * w), 6, 3, A["dash_top"], (0, 1, 0))
    Q("body", [V(xe, y0, Zf), V(-xe, y0, Zf), V(-xe, y1 + 0.001, Zf), V(xe, y1 + 0.001, Zf)], A["dash_face"].corners(), (0, 0, -1))
    Q("body", [V(xe, y0, Zf), V(-xe, y0, Zf), V(-xe, y0, zw), V(xe, y0, zw)], MAT["black"], (0, -1, 0))
    for sd in (1, -1):
        Q("body", [V(sd * xe, y0, Zf), V(sd * xe, y0, zw), V(sd * xe, y1 + 0.012, zb_), V(sd * xe, y1, Zf)], MAT["plastic"], (-sd, 0, 0))
    # Instrument binnacle under a hood that stops short of the glass
    steer = V(sx, scush + 0.47, sz + 0.60)
    cy = o.get("cluster_y", max(belt_y + 0.025, min(steer[1] + 0.065, belt_y + 0.09)))
    cluster_944(V(sx, cy, Zf - 0.008), 12.0, (A["cluster"], A["cluster_lit"]), CLF, 0.22, 0.07, A["horn"])
    hxl, hxr = sx - 0.245, sx + 0.245
    yh = cy + 0.104
    zh0, zh1 = Zf - 0.045, Zf + 0.17
    while zh1 > Zf + 0.02 and glass_clear(B, zh1, yh) < 0.03:
        zh1 -= 0.01
    Q("body", [V(hxr, yh, zh0), V(hxl, yh, zh0), V(hxl, yh + 0.004, zh1), V(hxr, yh + 0.004, zh1)], MAT["plastic"], (0, 1, 0))
    Q("body", [V(hxr, yh - 0.03, zh0), V(hxl, yh - 0.03, zh0), V(hxl, yh, zh0), V(hxr, yh, zh0)], MAT["black"], (0, 0, -1))
    for xx, sd in ((hxr, 1), (hxl, -1)):
        Q("body", [V(xx, y1, zh0 + 0.02), V(xx, yh, zh0), V(xx, yh + 0.004, zh1), V(xx, y1, zh1)], MAT["plastic"], (sd, 0, 0))
        Q("body", [V(xx, y1, zh0 + 0.02), V(xx, y1, zh1), V(xx, yh + 0.004, zh1), V(xx, yh, zh0)], MAT["black"], (-sd, 0, 0))
    Q("body", [V(hxr, y1, zh1), V(hxl, y1, zh1), V(hxl, yh + 0.004, zh1), V(hxr, yh + 0.004, zh1)], MAT["plastic"], (0, 0, 1))
    Q("body", [V(hxr, y1, Zf - 0.006), V(hxl, y1, Zf - 0.006), V(hxl, cy - 0.078, Zf - 0.006), V(hxr, cy - 0.078, Zf - 0.006)], MAT["black"], (0, 0, -1))
    box("body", (sx - 0.095, y0, Zf - 0.075), (sx + 0.095, y0 + 0.095, Zf + 0.002), "plastic", skip=("z+",))
    cyl("body", (sx - 0.115, y0 + 0.075, Zf - 0.006), 2, 0.016, 0.012, 10, "chrome")
    # Centre stack down to the tunnel
    tunnel = v.get("tunnel", 0.12)
    tx = v.get("lever_x", 0.0)
    ct = floor + tunnel
    sw = 0.17
    ys = max(ct, y1 - 0.55)
    box("body", (-sw, ys, Zf - 0.012), (sw, y1, zw - 0.02), "plastic", skip=("z-",))
    Q("body", [V(sw, ys, Zf - 0.0125), V(-sw, ys, Zf - 0.0125), V(-sw, y1, Zf - 0.0125), V(sw, y1, Zf - 0.0125)], A["stack"].corners(), (0, 0, -1))
    # Wheel, column and stalks
    steering_190e(v.get("wheel_rim", 0.185), A["horn"], o.get("spokes"), o.get("hub", (0.082, 0.066)))
    ANCH["steering"] = tuple(steer)
    ANCH["steering_tilt"] = v.get("steer_tilt", 22.0)
    st = math.radians(ANCH["steering_tilt"])
    axis = V(0, -math.sin(st), math.cos(st))
    if o.get("column") == "floor":
        t_ = (steer[1] - floor) / max(0.2, math.sin(st))
        foot = steer + axis * t_
        foot[2] = min(foot[2], zw - 0.02)
        rod("body", steer + axis * 0.03, foot, 0.035, "plastic", 8)
    else:
        rod("body", steer + V(0, -0.045, 0.07), (sx, y0 + 0.045, Zf - 0.04), 0.040, "plastic", 10)
    for sd in (1, -1):
        s0 = steer + axis * 0.07
        rod("body", s0 + V(sd * 0.04, 0, 0), s0 + V(sd * 0.15, 0.015, -0.03), 0.009, "black", 6)
    pedals_944(v, sx, floor, z_cowl, A["pedal"])
    # Tunnel and console, the gaiter, the lever with its pattern, the handbrake
    box("body", (tx - 0.115, floor, back + 0.02), (tx + 0.115, ct, zw), "carpet", mats={"y+": A["carpet"]}, skip=("y-", "z-", "z+"))
    ANCH["gear_pivot"] = (tx, ct, sz + 0.34)
    ANCH["gear_len"] = v.get("lever_len", 0.24)
    ANCH["gear_pattern"] = (0.045, 0.05, 0.0)
    gp = ANCH["gear_pivot"]
    cyl("body", (gp[0], ct + 0.018, gp[2]), 1, 0.062, 0.036, 14, "black", r1=0.030)
    cyl("body", (gp[0], ct + 0.003, gp[2]), 1, 0.074, 0.006, 14, o.get("gaiter_ring", "chrome"))
    L = ANCH["gear_len"]
    cyl("gear_lever", (0, (L - 0.03) / 2, 0), 1, 0.008, L - 0.03, 6, "chrome", caps=False)
    cyl("gear_lever", (0, L - 0.045, 0), 1, 0.020, 0.03, 10, "black", r1=0.029)
    cyl("gear_lever", (0, L - 0.02, 0), 1, 0.029, 0.022, 10, "black", r1=0.026)
    Q("gear_lever", [V(0.026, L - 0.0085, -0.026), V(-0.026, L - 0.0085, -0.026), V(-0.026, L - 0.0085, 0.026), V(0.026, L - 0.0085, 0.026)], A["pattern"].corners(), (0, 1, 0))
    ANCH["handbrake_pivot"] = (tx + 0.05, ct + 0.01, sz - 0.25)
    box("handbrake", (-0.006, -0.012, 0.0), (0.006, 0.01, 0.20), "steel")
    box("handbrake", (-0.016, -0.014, 0.17), (0.016, 0.024, 0.275), "black")
    box("handbrake", (-0.012, 0.024, 0.22), (0.012, 0.030, 0.265), "chrome")
    # Seats on their rails, or on a pedestal where the floor is far below
    for i, (x, cushion, z) in enumerate(seats[:2]):
        base = max(floor, cushion - 0.30)
        if base > floor + 0.02:
            box("body", (x - 0.19, floor, z - 0.20), (x + 0.19, base, z + 0.20), "dark_steel", skip=("y-",))
        seat_190e(i, x, cushion, z, base, hw, art=A, vin=vin)
        belt_worn(i, x, cushion, z, hw)
    if len(seats) > 2:
        xr_, cr_, zr_ = seats[2]
        seat_190e(2, xr_, cr_, zr_, max(floor, cr_ - 0.30), hw, wide=(-abs(xr_) - hw, abs(xr_) + hw), art=A, vin=vin)
        for i in (2, 3):
            x, cushion, z = seats[i]
            belt_worn(i, x, cushion, z, hw)
    # Door cards: on the doors, and on the body where there are rear doors
    for i, sd in enumerate((1, -1)):
        door_card_190e(B, ("door_l", "door_r")[i], sd, d0 - 0.05, d1 + 0.04, A["door_f"], yb=floor + 0.01, crank=o.get("crank", True))
        if o.get("rear_doors"):
            door_card_190e(B, "body", sd, o["rear_doors"][0], o["rear_doors"][1], A["door_r"], yb=floor + 0.01, crank=o.get("crank", True))
        xp = sd * (B.skin(d1 + 0.02, belt_y - 0.3) - 0.040)
        box("body", (min(xp, xp - sd * 0.012), floor + 0.30, d1 - 0.04), (max(xp, xp - sd * 0.012), belt_y + 0.05, d1 + 0.12), "black")
        xr = sd * (B.skin(d1 - 0.02, floor + 0.4) - 0.05)
        box("body", (min(xr, xr - sd * 0.02), floor + 0.33, d1 - 0.03), (max(xr, xr - sd * 0.02), floor + 0.47, d1 + 0.03), "black")
    # Headlining with the roof lamp, visors, the mirror on its stalk
    zl0, zl1 = z_header, max(z_rh, back - 0.05) if not o.get("load") else z_rh
    zk = sorted({zl0, zl1} | {z for z in B.zs if zl1 < z < zl0}, reverse=True)
    if len(zk) > 7:
        zk = [zk[int(round(i * (len(zk) - 1) / 6.0))] for i in range(7)]
    xo = min(B.ring(z)[3][0] for z in (zl0, zl1)) * 0.88
    cx = [xo * f for f in (-1, -0.66, -0.33, 0, 0.33, 0.66, 1)]
    for za, zb in zip(zk, zk[1:]):
        for a in range(len(cx) - 1):
            pts = [V(cx[a], roof_y(B, za, cx[a]) - 0.03, za), V(cx[a + 1], roof_y(B, za, cx[a + 1]) - 0.03, za), V(cx[a + 1], roof_y(B, zb, cx[a + 1]) - 0.03, zb), V(cx[a], roof_y(B, zb, cx[a]) - 0.03, zb)]
            Q("body", pts, A["headliner"].corners(), (0, -1, 0))
    yh_ = roof_y(B, z_header - 0.10, 0.0) - 0.034
    box("body", (-xo, yh_ - 0.012, z_header - 0.0), (xo, yh_ + 0.012, z_header + 0.06), "plastic")
    for sd, mirror in ((1, False), (-1, True)):
        xa, xb = sorted((sd * 0.12, sd * min(0.58, xo - 0.03)))
        yv = roof_y(B, z_header - 0.12, 0.35) - 0.034 - 0.016
        box("body", (xa, yv, z_header - 0.20), (xb, yv + 0.014, z_header - 0.04), "lining", mats={"y-": A["headliner"]})
        if mirror:
            flat("body", xa + 0.06, xb - 0.06, z_header - 0.17, z_header - 0.07, yv - 0.002, P_MIRROR, out=(0, -1, 0))
    zl = max(z_header - 0.60, (zl0 + zl1) / 2)
    yl = roof_y(B, zl, 0.0) - 0.034
    box("body", (-0.06, yl - 0.012, zl - 0.04), (0.06, yl + 0.0, zl + 0.04), "plastic")
    Q("body", [V(-0.045, yl - 0.0125, zl - 0.02), V(0.045, yl - 0.0125, zl - 0.02), V(0.045, yl - 0.0125, zl + 0.02), V(-0.045, yl - 0.0125, zl + 0.02)], MAT["lens"], (0, -1, 0))
    my = ip(z_header, v["roof"]) - 0.10
    mz = z_header + 0.10
    Q("mirror_in_glass", [V(0.10, my - 0.03, mz + 0.01), V(-0.10, my - 0.03, mz - 0.02), V(-0.10, my + 0.03, mz - 0.025), V(0.10, my + 0.03, mz + 0.005)],
      [P_MIRROR.uv(0, 0), P_MIRROR.uv(1, 0), P_MIRROR.uv(1, 1), P_MIRROR.uv(0, 1)], (0.2, -0.1, -1))
    box("body", (-0.11, my - 0.04, mz + 0.012), (0.11, my + 0.04, mz + 0.03), "black")
    rod("body", (0.0, my + 0.04, mz + 0.026), (0.0, my + 0.115, mz + 0.06), 0.008, "black", 5)
    ANCH["kmh_max"] = v.get("kmh_max", 220.0)
    ANCH["rpm_max"] = v.get("rpm_max", 7000.0)
    return SimpleNamespace(floor=floor, back=back, iw=iw, dash_z=Zf, belt_y=belt_y, tunnel_top=ct)


def leaf_spring(x, y, z, length, part="body", leaves=3, shackle=True):
    """A leaf spring along the car under an axle at (x, y, z), hung from the frame at both ends."""
    for k in range(leaves):
        half = length / 2 * (1 - 0.22 * k)
        yy = y - 0.018 * k
        for sg in (1, -1):
            sbox(part, (x, yy, z), (x, yy + 0.05 * (half / (length / 2)) ** 2, z + sg * half), 0.035, 0.014, "dark_steel")
    if shackle:
        for sg in (1, -1):
            rod(part, (x, y + 0.05, z + sg * length / 2), (x, y + 0.14, z + sg * length / 2), 0.012, "dark_steel", 5)


def damper(a, b, part="body", r=0.022):
    a, b = V(*a), V(*b)
    m = a + (b - a) * 0.55
    rod(part, a, m, r, "black", 6)
    rod(part, m, b, r * 0.5, "chrome", 5)


def silencer(c, r, length, pipe_to=None, part="exhaust", axis=2):
    """A silencer box and the pipe that runs into it."""
    cyl(part, c, axis, r, length, 10, "steel")
    for s_ in (-1, 1):
        e = list(c)
        e[axis] += s_ * length * 0.36
        cyl(part, tuple(e), axis, r + 0.006, 0.02, 10, "dark_steel", caps=False)
    if pipe_to is not None:
        e = list(c)
        e[axis] += length / 2 * (1 if pipe_to[axis] > c[axis] else -1)
        rod(part, tuple(e), pipe_to, r * 0.4, "dark_steel", 6)


def badge(part, x0, x1, y0, y1, z, txt, sgn, size=4.6, fill=CHR, k=8):
    """Lettering on the nose or tail, sized from the space given to it."""
    zquad(part, x0, x1, y0, y1, z, txt_panel(txt, abs(x1 - x0) * 100, (y1 - y0) * 100, size, fill, k), sgn)


# ---------------------------------------------------------------- Volvo 240 estate (245) ----
VO = {}                   # the Volvo's art


def art_240(v):
    A = VO
    A["wheel"] = v["wheel"] = wheel_art_fleet("cap", "MICHELIN MXL · 185/70 R 14 88 T · TUBELESS", brand="VOLVO")
    v["tread"] = tread_art()
    v["brake_tex"] = well_art()
    ART["rotor_v"] = rotor_art(20, 5)
    ART["caliper_v"] = caliper_art("GIRLING")
    # Grille, 73 x 25 cm: black egg-crate in a bright frame, the diagonal bar with the badge on it
    g = hp(73, 25, (14, 14, 16, 255), 4)
    for x in np.arange(2.0, 72, 2.4):
        g.d.line([x, 1.5, x, 23.5], fill=(52, 54, 58, 255), width=0.45)
    for y in np.arange(2.2, 24, 2.4):
        g.d.line([1.5, y, 71.5, y], fill=(52, 54, 58, 255), width=0.45)
    g.d.line([2.0, 23.0, 71.0, 2.0], fill=CHR, width=1.5)
    circ(g.d, 36.5, 12.5, 5.0, fill=(24, 34, 78, 255), outline=CHR, width=0.7)
    g.d.rectangle([30.5, 11.2, 41.5, 13.4], fill=(24, 34, 78, 255), outline=CHR, width=0.3)
    ptext(g, 36.5, 12.6, "VOLVO", 2.0, CHR)
    g.d.line([40.0, 9.0, 43.0, 6.0], fill=CHR, width=0.6)
    g.d.rectangle([0, 0, 72, 24], outline=CHR, width=1.2)
    A["grille"] = g.commit()
    A["head"] = lamp_front_art(30, 21, "head")
    # The corner lamp: the side lamp over the indicator
    c = lens_art(11, 21, (236, 148, 34, 255), "facet")
    c.d.rectangle([0.7, 0.7, 9.3, 6.0], fill=(232, 232, 226, 255))
    for x in np.arange(1.6, 9.5, 1.3):
        c.d.line([x, 0.9, x, 5.9], fill=(190, 192, 190, 255), width=0.25)
    A["ind_f"] = c.commit()
    A["ind_s"] = lens_art(17, 20, (236, 148, 34, 255), "facet")
    A["rep"] = lens_art(6, 3, (236, 148, 34, 255), "facet")
    A["plate_f"] = plate_art("PKX 240")
    A["plate_r"] = plate_art("PKX 240")
    A["bright"] = strip_art(124, 3, (206, 210, 216, 255), (238, 241, 244, 255), 1.6, (120, 124, 130, 255), across=True)
    A["rub"] = strip_art(124, 6, (22, 22, 24, 255), (10, 10, 11, 255), 1.6, (70, 72, 76, 255))
    A["apron"] = strip_art(120, 12, (16, 16, 18, 255), (4, 4, 5, 255), 3.0, (40, 40, 44, 255), across=True)
    A["scuttle"] = strip_art(124, 8, (20, 20, 22, 255), (6, 6, 7, 255), 1.4, (54, 54, 58, 255))
    h = hp(24, 8, (0, 0, 0, 0), 8)
    h.d.rectangle([0, 0, 23, 7], fill=(16, 16, 18, 255), outline=(60, 62, 66, 255), width=0.3)
    h.d.rectangle([2.0, 2.0, 21.0, 5.0], fill=(34, 34, 37, 255), outline=(8, 8, 9, 255), width=0.3)
    circ(h.d, 20.0, 6.0, 0.9, fill=(190, 194, 200, 255))
    A["handle"] = h.commit()
    fl = hp(16, 16, (0, 0, 0, 0), 5)
    fl.d.rectangle([0, 0, 15, 15], outline=(12, 12, 14, 255), width=0.4)
    fl.d.rectangle([12.4, 6.0, 13.6, 10.0], fill=(12, 12, 14, 255))
    A["flap"] = fl.commit()
    # Tail: the tall cluster of six lenses, badges, the tailgate's handle
    A["tail_amber"] = lens_art(13, 9, (236, 148, 34, 255), "rib")
    A["tail_red"] = lens_art(13, 12, (192, 28, 26, 255), "rib")
    A["tail_rev"] = lens_art(13, 6, (232, 232, 226, 255), "rib")
    A["tail_fog"] = lens_art(13, 7, (170, 20, 20, 255), "facet")
    A["b_volvo"] = txt_panel("VOLVO", 26, 6, 5.0, CHR)
    A["b_240"] = txt_panel("240 GL", 24, 6, 5.0, CHR)
    t = hp(30, 6, (0, 0, 0, 0), 6)
    t.d.rectangle([0, 0, 29, 5], fill=(18, 18, 20, 255), outline=(70, 72, 76, 255), width=0.3)
    t.d.rectangle([9.0, 1.4, 21.0, 3.8], fill=(6, 6, 7, 255))
    circ(t.d, 26.0, 2.8, 1.2, fill=(190, 194, 200, 255), outline=(60, 62, 66, 255), width=0.25)
    A["gate_handle"] = t.commit()
    # Interior
    cabin_art(A, dict(brand="VOLVO", dash=(28, 30, 36), card=(44, 56, 84), cloth=(54, 70, 104), cloth2=(40, 54, 84), carpet=(34, 42, 62),
                      head=(196, 192, 180), kmh=["0", "", "40", "", "80", "", "120", "", "160", "", "200"], rpm=["0", "10", "20", "30", "40", "50", "60", "70"], red=6,
                      vents="square", radio="P3 99.6  VOLVO", heater="sliders", seat="pleat", doors=(90, 88), switches=("LIGHTS", "FOG", "REAR"), seed=70))
    t = hp(110, 34, (40, 46, 62, 255), 2)
    _noise(t, (40, 46, 62), 6, 77)
    for y in (5.0, 28.0):
        t.d.rectangle([4, y, 105, y + 0.8], fill=(170, 174, 180, 255))
    A["load"] = t.commit()
    t = hp(110, 40, (44, 56, 84, 255), 2)
    _noise(t, (44, 56, 84), 5, 78)
    t.d.rectangle([0, 0, 109, 4], fill=(24, 30, 46, 255))
    t.d.rectangle([34, 14, 76, 34], fill=(36, 46, 70, 255), outline=(24, 30, 46, 255), width=0.6)
    t.d.rectangle([84, 8, 104, 22], fill=(14, 14, 16, 255), outline=(60, 60, 64, 255), width=0.5)
    for y in np.arange(9.5, 22, 1.4):
        t.d.line([85.5, y, 103, y], fill=(40, 40, 44, 255), width=0.3)
    A["load_side"] = t.commit()
    t = hp(120, 40, (44, 56, 84, 255), 2)
    _noise(t, (44, 56, 84), 5, 79)
    t.d.rectangle([4, 4, 115, 35], outline=(24, 30, 46, 255), width=0.6)
    t.d.rectangle([50, 6, 70, 10], fill=(18, 18, 20, 255), outline=(90, 92, 96, 255), width=0.4)
    A["gate_in"] = t.commit()


def brake_240():
    brake_944(0.315, "rotor_v", "caliper_v", "dark_steel")


def details_240(v, B):
    """Volvo 240 estate: egg-crate grille with the diagonal bar, big square lamps, deep black bumpers, tall tail lamps, roof rails."""
    A = VO
    zn, zt = B.z_nose, B.z_tail
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    d0, d1 = v["doors"]
    f = zn + 0.006
    w = B.width(zn) + 0.03
    skin = lambda z, y: B.skin(z, y) + 0.004
    # Nose: the grille standing proud in its frame, lamp units with bright surrounds, the corner lamps wrapped round
    box("body", (-0.365, 0.555, zn - 0.02), (0.365, 0.805, zn + 0.024), "chrome", skip=("z-",), mats={"z+": A["grille"]})
    lamp("head", 0.37, 0.67, 0.58, 0.79, f, A["head"])
    lamp("ind", 0.67, 0.775, 0.58, 0.79, f, A["ind_f"])
    for sx in (1, -1):
        xa, xb = sorted((sx * 0.368, sx * 0.78))
        box("body", (xa, 0.79, zn - 0.01), (xb, 0.802, zn + 0.014), "chrome")
        box("body", (xa, 0.568, zn - 0.01), (xb, 0.58, zn + 0.014), "chrome")
    side_lamp("ind", skin, zn - 0.005, zn - 0.17, 0.58, 0.78, A["ind_s"])
    side_lamp("ind", skin, 1.88, 1.82, 0.66, 0.69, A["rep"])
    beams(0.52, 0.685, f + 0.05)
    # Bumpers: deep black mouldings with a bright strip, the plate, the air dam with its slots under the front one
    fb = bumper("bumper_front", zn, w, 0.36, 0.53, 1, "plastic", depth=0.15, wrap=0.3, plate_tex=A["plate_f"])
    zquad("bumper_front", -w + 0.02, w - 0.02, 0.490, 0.512, fb + 0.002, A["bright"], 1)
    for x0, x1 in ((-w + 0.05, -0.30), (0.30, w - 0.05)):
        zquad("bumper_front", x0, x1, 0.40, 0.46, fb + 0.002, A["rub"], 1)
    box("bumper_front", (-0.62, 0.22, zn - 0.06), (0.62, 0.36, zn + 0.03), "black", mats={"z+": A["apron"]})
    for sx in (1, -1):
        box("bumper_front", (sx * 0.50 - 0.02, 0.19, zn - 0.02), (sx * 0.50 + 0.02, 0.24, zn + 0.035), "dark_steel")
    rb = bumper("bumper_rear", zt, w, 0.36, 0.53, -1, "plastic", depth=0.15, wrap=0.3)
    zquad("bumper_rear", -w + 0.02, w - 0.02, 0.490, 0.512, rb - 0.002, A["bright"], -1)
    zquad("bumper_rear", -w + 0.05, w - 0.05, 0.40, 0.46, rb - 0.002, A["rub"], -1)
    box("bumper_rear", (-0.55, 0.24, zt - 0.06), (0.55, 0.36, zt + 0.06), "black")
    # Bonnet: the raised centre, washer jets, the grille under the screen, the wiper spindles
    z0, z1 = zn - 0.05, z_cowl + 0.18
    zs = [z0 + (z1 - z0) * i / 6 for i in range(7)]
    for sx in (1, -1):
        for (xa, ha), (xb, hb) in (((0.0, 0.014), (0.26, 0.014)), ((0.26, 0.014), (0.33, 0.0))):
            for za, zb in zip(zs, zs[1:]):
                pts = [V(sx * xa, deck_y(B, za, xa) + ha, za), V(sx * xa, deck_y(B, zb, xa) + ha, zb), V(sx * xb, deck_y(B, zb, xb) + hb, zb), V(sx * xb, deck_y(B, za, xb) + hb, za)]
                paint("bonnet", pts, (0, 1, 0), lining=None)
        x, z = sx * 0.40, z_cowl + 0.24
        y = deck_y(B, z, x)
        box("bonnet", (x - 0.012, y, z - 0.008), (x + 0.012, y + 0.012, z + 0.008), "black")
    zc0, zc1 = z_cowl + 0.075, z_cowl + 0.012
    patch("body", lambda u, w_: V((u - 0.5) * 1.24, deck_y(B, zc0 + (zc1 - zc0) * w_, (u - 0.5) * 1.24) + 0.007, zc0 + (zc1 - zc0) * w_), 8, 1, A["scuttle"], (0, 1, 0))
    for x, y, z in ANCH["wipers"]:
        cyl("body", (x, y - 0.012, z), 1, 0.017, 0.03, 8, "black")
    # Flanks: the rubbing strip with its bright insert, handles in their recesses, bright window surrounds, the filler flap
    side_strip(B, 0.515, 0.575, zn - 0.2, zt + 0.2, "plastic", proud=0.014)
    side_strip(B, 0.538, 0.552, zn - 0.2, zt + 0.2, "chrome", proud=0.017)
    side_strip(B, 0.205, 0.245, v["axles"][0] - 0.42, v["axles"][1] + 0.42, "black", proud=0.006)
    side_strip(B, 0.905, 0.925, z_cowl - 0.05, zt + 0.1, "chrome", proud=0.006)
    for zh in (d1 + 0.16, -0.87):
        yh = B.ring(zh)[2][1] - 0.15
        for i, sx in enumerate((1, -1)):
            side_decal(B, B.side_part(zh)[i], zh + 0.14, zh - 0.10, yh - 0.04, yh + 0.04, A["handle"], sx, proud=0.0035)
    glass_strip(B, d1 - 0.005, d1 - 0.05, 0.0, 1.0, "black")
    side_decal(B, "body", -1.86, -2.02, 0.70, 0.86, A["flap"], -1, proud=0.0062)
    for a in B.arches:
        arch_lip(B, a, "chrome", 0.014, 0.006)
    for a in v["axles"]:
        mud_flap(B, a, 0.22)
    # Roof: drip rails, the pressed ribs, the load rails on their feet
    zr_ = sorted({z_header, z_rh} | {z for z in B.zs if z_rh < z < z_header}, reverse=True)
    for za, zb in zip(zr_, zr_[1:]):
        for sx in (1, -1):
            ra_, rb_ = B.ring(za)[3], B.ring(zb)[3]
            Q("body", [V(sx * (ra_[0] + 0.006), ra_[1] - 0.02, za), V(sx * (rb_[0] + 0.006), rb_[1] - 0.02, zb), V(sx * (rb_[0] + 0.006), rb_[1] + 0.002, zb), V(sx * (ra_[0] + 0.006), ra_[1] + 0.002, za)], MAT["chrome"], (sx, 0.2, 0))
    zrib = [0.25 - 2.3 * i / 5 for i in range(6)]
    for xr in (-0.42, -0.14, 0.14, 0.42):
        for za, zb in zip(zrib, zrib[1:]):
            Q("body", [V(xr - 0.012, roof_y(B, za, xr) + 0.006, za), V(xr + 0.012, roof_y(B, za, xr) + 0.006, za), V(xr + 0.012, roof_y(B, zb, xr) + 0.006, zb), V(xr - 0.012, roof_y(B, zb, xr) + 0.006, zb)], MAT["seam"], (0, 1, 0))
    top = v["roof"][1][1]
    for sx in (1, -1):
        x = sx * (B.ring(-1.0)[3][0] - 0.10)
        rod("body", (x, top + 0.058, -2.15), (x, top + 0.058, 0.15), 0.012, "chrome", 6)
        for z in (0.1, -1.0, -2.1):
            box("body", (x - 0.014, top, z - 0.035), (x + 0.014, top + 0.05, z + 0.035), "black")
    # Tail: the tall lamp clusters, the plate between its lamps, badges, the handle and the wiper on the tailgate
    r = zt - 0.006
    for sx in (1, -1):
        xa, xb = sorted((sx * 0.64, sx * 0.785))
        box("body", (xa, 0.55, zt - 0.01), (xb, 0.905, zt + 0.004), "black", skip=("z+",))
    lamp("ind", 0.65, 0.775, 0.81, 0.895, r, A["tail_amber"], -1)
    lamp("brake", 0.65, 0.775, 0.69, 0.81, r, A["tail_red"], -1)
    lamp("rev", 0.65, 0.775, 0.63, 0.69, r, A["tail_rev"], -1)
    lamp("tail", 0.65, 0.775, 0.56, 0.63, r, A["tail_fog"], -1)
    zquad("hatch", -0.30, 0.30, 0.585, 0.735, r + 0.002, "black", -1)
    zquad("hatch", -0.26, 0.26, 0.60, 0.72, r, A["plate_r"], -1)
    zquad("hatch", 0.30, 0.56, 0.80, 0.86, r, A["b_volvo"], -1)
    zquad("hatch", -0.58, -0.34, 0.80, 0.86, r, A["b_240"], -1)
    zquad("hatch", -0.15, 0.15, 0.76, 0.82, r, A["gate_handle"], -1)
    for sx in (1, -1):
        box("hatch", (sx * 0.20 - 0.03, 0.735, zt - 0.014), (sx * 0.20 + 0.03, 0.755, zt + 0.004), "chrome")
    cyl("hatch", (0.0, 0.965, zt - 0.012), 2, 0.022, 0.03, 8, "black")
    sbox("hatch", (0.0, 0.965, zt - 0.02), (0.30, 1.0, zt - 0.02), 0.008, 0.012, "black")
    rod("hatch", (0.0, 0.965, zt - 0.025), (0.0, 1.30, zt + 0.105), 0.007, "black", 5)
    rod("hatch", (0.0, 1.02, zt - 0.03), (0.0, 1.30, zt + 0.095), 0.011, "rubber", 4)
    # Underneath: the exhaust with two boxes, propshaft, tank, the live axle on its arms and Panhard rod, the front crossmember
    fl, R = v["sill"], v["R"]
    fa, ra = v["axles"][0], v["axles"][1]
    exhaust_pipe(v, zt, x=-0.5)
    rod("exhaust", (-0.5, fl - 0.03, zt), (-0.5, fl - 0.07, zt - 0.09), 0.034, "chrome", 8)
    rod("exhaust", (-0.5, fl - 0.03, zt + 1.05), (-0.26, fl - 0.03, ra + 0.5), 0.03, "dark_steel", 6)
    silencer((-0.26, fl - 0.04, 0.1), 0.07, 0.55, pipe_to=(-0.26, fl - 0.03, ra + 0.5))
    rod("exhaust", (-0.26, fl - 0.04, 0.37), (-0.2, fl + 0.02, fa - 0.1), 0.03, "dark_steel", 6)
    cyl("body", (0.0, fl - 0.02, -0.1), 2, 0.032, 2.2, 8, "dark_steel")
    box("body", (-0.40, fl - 0.10, ra - 0.80), (0.40, fl, ra - 0.34), "dark_steel")
    cyl("body", (0.0, R, ra), 2, 0.11, 0.22, 10, "steel")
    for sx in (1, -1):
        rod("body", (sx * 0.52, R - 0.03, ra), (sx * 0.50, fl - 0.02, ra + 0.62), 0.022, "dark_steel", 5)
        rod("body", (sx * 0.30, fl - 0.04, fa), (sx * 0.66, R - 0.09, fa), 0.022, "dark_steel", 5)
    rod("body", (0.56, R + 0.04, ra - 0.10), (-0.52, fl - 0.01, ra - 0.10), 0.014, "dark_steel", 5)
    box("body", (-0.55, fl - 0.07, fa - 0.08), (0.55, fl - 0.01, fa + 0.08), "dark_steel")
    box("body", (-0.16, fl - 0.09, fa + 0.04), (0.16, fl, fa + 0.44), "steel")
    rod("body", (0.60, R - 0.02, fa - 0.14), (-0.60, R - 0.02, fa - 0.14), 0.012, "steel", 5)


def interior_240(v, B):
    """The 245's cab and its load bay: carpeted floor with tie rails, trimmed sides over the wheel boxes, the tailgate's card."""
    A = VO
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    C = cabin_fleet(v, B, A, dict(vinyl="vinyl_blue", rear_doors=(v["doors"][1] - 0.04, -1.01), wall=False, load=True, gaiter_ring="black"))
    yl = C.floor + 0.22
    back, gate = C.back, z_base + 0.05
    xw = lambda z, y: B.skin(z, y) - 0.045
    zq = sorted({back, gate} | {z for z in B.zs if gate < z < back}, reverse=True)
    for za, zb in zip(zq, zq[1:]):
        ua, ub = (back - za) / (back - gate), (back - zb) / (back - gate)
        Q("body", [V(-xw(za, yl), yl, za), V(xw(za, yl), yl, za), V(xw(zb, yl), yl, zb), V(-xw(zb, yl), yl, zb)],
          [A["load"].uv(0, 1 - ua), A["load"].uv(1, 1 - ua), A["load"].uv(1, 1 - ub), A["load"].uv(0, 1 - ub)], (0, 1, 0))
        for sd in (1, -1):
            yt = lambda z: B.ring(z)[2][1] - 0.025
            fa_, fb_ = (ua, ub) if sd < 0 else (1 - ua, 1 - ub)
            Q("body", [V(sd * xw(za, yl), yl, za), V(sd * xw(zb, yl), yl, zb), V(sd * xw(zb, yt(zb)), yt(zb), zb), V(sd * xw(za, yt(za)), yt(za), za)],
              [A["load_side"].uv(fa_, 0), A["load_side"].uv(fb_, 0), A["load_side"].uv(fb_, 1), A["load_side"].uv(fa_, 1)], (-sd, 0, 0))
    ra = v["axles"][1]
    for sd in (1, -1):
        xa, xb = sorted((sd * (xw(ra, yl) + 0.01), sd * (xw(ra, yl) - 0.17)))
        box("body", (xa, yl, ra - 0.36), (xb, yl + 0.17, ra + 0.36), "vinyl_blue", skip=("y-",))
    xg = xw(gate, 0.7) - 0.02
    Q("hatch", [V(-xg, yl, gate), V(xg, yl, gate), V(xg, 0.90, gate), V(-xg, 0.90, gate)], A["gate_in"].corners(), (0, 0, 1))
    Q("body", [V(-xg, C.floor, gate - 0.005), V(xg, C.floor, gate - 0.005), V(xg, yl, gate - 0.005), V(-xg, yl, gate - 0.005)], MAT["black"], (0, 0, 1))
    # The load cover's cassette behind the seat back
    cyl("body", (0.0, 0.90, back - 0.06), 0, 0.035, 2 * xw(back, 0.9) - 0.06, 8, "vinyl_blue")


# ---------------------------------------------------------------- Land Rover Defender 130 ----
LR = {}                   # the Defender's art


def round_lens(color, px=12, k=8, bezel=(40, 40, 42, 255)):
    """A small round lamp: its lens in a black rubber bezel, with a screw at the centre."""
    p = hp(px, px, (0, 0, 0, 0), k)
    c = px / 2.0
    circ(p.d, c, c, c - 0.2, fill=bezel)
    circ(p.d, c, c, c - 1.2, fill=color)
    for r in np.arange(1.6, c - 1.2, 1.1):
        circ(p.d, c, c, r, outline=shade_c(color, 0.72), width=0.2)
    circ(p.d, c, c, 0.7, fill=shade_c(color, 0.5))
    return p.commit()


def head_round_art(px=20, k=6):
    """A seven-inch sealed-beam headlamp behind its fluted glass."""
    p = hp(px, px, (0, 0, 0, 0), k)
    c = px / 2.0
    circ(p.d, c, c, c - 0.1, fill=(30, 30, 32, 255))
    circ(p.d, c, c, c - 1.0, fill=(206, 210, 216, 255))
    circ(p.d, c, c, c - 1.8, fill=(226, 232, 236, 255))
    for x in np.arange(2.6, px - 2.0, 1.3):
        hy = math.sqrt(max(0.0, (c - 2.0) ** 2 - (x - c) ** 2))
        p.d.line([x, c - hy, x, c + hy], fill=(186, 194, 200, 255), width=0.25)
    circ(p.d, c, c, 3.2, fill=(246, 246, 240, 255), outline=(150, 156, 162, 255), width=0.3)
    circ(p.d, c, c, 1.3, fill=(255, 250, 220, 255))
    return p.commit()


def oval_badge(text, w=18, h=9, k=8, bg=(24, 74, 44, 255), fg=(214, 206, 160, 255)):
    p = hp(w, h, (0, 0, 0, 0), k)
    p.d.ellipse([0, 0, w - 1, h - 1], fill=bg, outline=fg, width=0.4)
    ptext(p, w / 2, h / 2, text, h * 0.24, fg)
    return p.commit()


def chequer_art(w, h, k=3):
    """Aluminium chequer plate."""
    p = hp(w, h, (176, 180, 184, 255), k)
    for i, y in enumerate(np.arange(0.8, h, 1.6)):
        for x in np.arange(0.8 + (i % 2) * 1.6, w, 3.2):
            p.d.line([x - 0.6, y - 0.4, x + 0.6, y + 0.4] if i % 2 else [x - 0.6, y + 0.4, x + 0.6, y - 0.4], fill=(214, 218, 222, 255), width=0.35)
    p.d.rectangle([0, 0, w - 1, h - 1], outline=(120, 124, 128, 255), width=0.3)
    return p.commit()


def art_defender(v):
    A = LR
    A["wheel"] = v["wheel"] = wheel_art_fleet("steel", "BFGOODRICH MUD-TERRAIN T/A · 7.50 R 16 LT", (214, 210, 190), 5)
    v["tread"] = tread_art(mud=True)
    v["brake_tex"] = well_art()
    ART["rotor_d"] = rotor_art(16, 5)
    ART["caliper_d"] = caliper_art("LOCKHEED")
    g = hp(72, 34, (18, 18, 20, 255), 3)
    for x in np.arange(1.5, 72, 2.0):
        g.d.line([x, 1, x, 33], fill=(50, 52, 54, 255), width=0.35)
    for y in np.arange(1.5, 34, 2.0):
        g.d.line([1, y, 71, y], fill=(50, 52, 54, 255), width=0.35)
    g.d.rectangle([0, 0, 71, 33], outline=(34, 34, 36, 255), width=1.4)
    A["grille"] = g.commit()
    A["oval"] = oval_badge("LAND ROVER", 18, 9)
    A["head"] = head_round_art()
    A["amber"], A["red"], A["white"] = round_lens((236, 148, 34, 255)), round_lens((192, 28, 26, 255)), round_lens((232, 232, 226, 255))
    A["rep"] = lens_art(6, 3, (236, 148, 34, 255), "facet")
    A["plate_f"] = plate_art("H130 LRD", band=None)
    A["plate_r"] = plate_art("H130 LRD", bg=(236, 196, 40, 255))
    A["name"] = txt_panel("LAND ROVER", 80, 12, 9.0, (226, 224, 212, 255), k=4)
    A["d130"] = txt_panel("DEFENDER 130", 40, 6, 4.2, (226, 224, 212, 255), k=6)
    A["tdi"] = txt_panel("200 Tdi", 20, 5, 3.8, (226, 224, 212, 255), k=8)
    A["chequer"] = chequer_art(48, 24)
    A["vent"] = strip_art(42, 5, (16, 16, 18, 255), (60, 62, 66, 255), 1.4, (90, 92, 96, 255), k=4)
    A["wing_vent"] = strip_art(30, 12, (20, 20, 22, 255), (70, 72, 76, 255), 2.0, (100, 102, 106, 255), k=4, across=True)
    h = hp(14, 9, (0, 0, 0, 0), 8)
    h.d.rectangle([0, 0, 13, 8], fill=(20, 20, 22, 255), outline=(70, 72, 76, 255), width=0.3)
    h.d.rectangle([2.0, 3.0, 11.0, 5.4], fill=(44, 44, 47, 255))
    circ(h.d, 11.6, 6.6, 0.8, fill=(190, 194, 200, 255))
    A["handle"] = h.commit()
    f = hp(26, 34, (22, 22, 24, 255), 3)
    for y in np.arange(22, 33, 1.6):
        f.d.line([1, y, 25, y], fill=(40, 40, 43, 255), width=0.4)
    f.d.ellipse([5, 6, 20, 13], fill=(24, 74, 44, 255), outline=(214, 206, 160, 255), width=0.4)
    A["flap"] = f.commit()
    cabin_art(A, dict(brand="LAND ROVER", horn_size=1.4, dash=(34, 35, 37), card=(60, 62, 64), cloth=(84, 86, 88), cloth2=(60, 62, 66), carpet=(26, 26, 28),
                      head=(206, 204, 196), kmh=["0", "20", "40", "60", "80", "100", "120", "140", "160"], rpm=["0", "10", "20", "30", "40", "50"], red=4,
                      vents="square", radio="LW 198  R4", heater="sliders", seat="check", doors=(84, 76), switches=("LIGHTS", "FOG", "HEAT"),
                      rubber_mat=True, bright_trim=False, k=2, seed=90, fuel="DIESEL",
                      gates={"1": (2.7, 1.9), "3": (5.0, 1.9), "5": (7.3, 1.9), "2": (2.7, 8.1), "4": (5.0, 8.1), "R": (1.2, 5.0)}))
    t = hp(110, 24, (60, 62, 64, 255), 2)
    _noise(t, (60, 62, 64), 5, 97)
    t.d.rectangle([2, 2, 107, 21], outline=(40, 42, 44, 255), width=0.6)
    for x in (20, 55, 90):
        circ(t.d, x, 6, 1.2, fill=(150, 154, 160, 255))
    A["wall"] = t.commit()


def brake_defender():
    brake_944(0.40, "rotor_d", "caliper_d", "dark_steel")


def round_lamp(kind, x, y, z, r, art, sgn=1, part="body", depth=0.03):
    """A round lamp standing proud of the panel on both sides of the car, with the overlays that light it."""
    for sx in (1, -1):
        cyl(part, (sx * x, y, z - sgn * depth / 2), 2, r, depth, 10, "black", caps=False)
        disc(part, (sx * x, y, z + sgn * 0.001), 2, r, art, sgn, 10)
        for name, col in OVERLAYS[kind]:
            if name == "IND":
                name = "lt_left" if sx > 0 else "lt_right"
            Q(name, [V(sx * x - r, y - r, z + sgn * 0.005), V(sx * x + r, y - r, z + sgn * 0.005), V(sx * x + r, y + r, z + sgn * 0.005), V(sx * x - r, y + r, z + sgn * 0.005)],
              RGLOW[col].corners(), (0, 0, sgn))


def coil_spring(x, y0, y1, z, r=0.07, part="body"):
    cyl(part, (x, (y0 + y1) / 2, z), 1, r, y1 - y0, 8, "dark_steel", caps=False)
    for k in range(1, 5):
        cyl(part, (x, y0 + (y1 - y0) * k / 5, z), 1, r + 0.008, 0.012, 8, "steel", caps=False)


def ladder_frame(v, z0, z1, top, half=0.36, depth=0.14, rungs=4):
    """The chassis under a body-on-frame vehicle: two rails and their cross-members."""
    for sx in (1, -1):
        box("body", (sx * half - 0.035, top - depth, z1), (sx * half + 0.035, top, z0), "dark_steel")
    for k in range(rungs):
        z = z1 + 0.15 + (z0 - z1 - 0.3) * k / max(1, rungs - 1)
        box("body", (-half, top - depth + 0.02, z - 0.035), (half, top - 0.02, z + 0.035), "dark_steel")


def details_defender(v, B):
    """Land Rover Defender 130: flat panels, round lamps in the wing fronts, a set-back grille, exposed hinges, galvanised cappings."""
    A = LR
    zn, zt = B.z_nose, B.z_tail
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    d0, d1 = v["doors"]
    f = zn + 0.006
    R = v["R"]
    # Bonnet: the raised centre between the wings, its hinges, chequer plate on the wing tops, the wing vents
    box("bonnet", (-0.52, 1.0, z_cowl + 0.02), (0.52, 1.085, zn - 0.03), "paint", skip=("y-",))
    for sx in (1, -1):
        box("bonnet", (sx * 0.36 - 0.05, 1.085, z_cowl + 0.03), (sx * 0.36 + 0.05, 1.10, z_cowl + 0.09), "galv")
        xa, xb = sorted((sx * 0.56, sx * 0.82))
        flat("body", xa, xb, zn - 0.62, zn - 0.10, deck_y(B, zn - 0.36, 0.69) + 0.006, A["chequer"])
        side_decal(B, "body", z_cowl + 0.42, z_cowl + 0.12, 0.84, 0.96, A["wing_vent"], sx, proud=0.006)
    cyl("bonnet", (0.0, 1.10, zn - 0.30), 1, 0.05, 0.03, 8, "black")
    # Nose: the grille set back between the wings with the oval on it, lamps in the wing fronts
    box("body", (-0.37, 0.65, zn - 0.03), (0.37, 1.0, zn + 0.004), "black", skip=("z-",), mats={"z+": A["grille"]})
    zquad("body", 0.12, 0.30, 0.89, 0.98, f + 0.002, A["oval"], 1)
    for sx in (1, -1):
        xa, xb = sorted((sx * 0.40, sx * 0.80))
        box("body", (xa, 0.63, zn - 0.01), (xb, 1.0, zn + 0.003), "plastic", skip=("z-",))
    round_lamp("head", 0.60, 0.88, f + 0.012, 0.105, A["head"], depth=0.05)
    round_lamp("park", 0.48, 0.70, f + 0.008, 0.042, A["white"])
    round_lamp("ind", 0.72, 0.70, f + 0.008, 0.042, A["amber"])
    side_lamp("ind", lambda z, y: B.skin(z, y) + 0.004, zn - 0.28, zn - 0.34, 0.86, 0.89, A["rep"])
    beams(0.60, 0.88, f + 0.05)
    w = B.width(zn) + 0.01
    fb = bumper("bumper_front", zn, w, 0.50, 0.62, 1, "galv", depth=0.13, wrap=0, plate_tex=A["plate_f"])
    for sx in (1, -1):
        box("bumper_front", (sx * 0.52 - 0.03, 0.44, zn + 0.04), (sx * 0.52 + 0.03, 0.50, zn + 0.12), "dark_steel")
        cyl("bumper_front", (sx * 0.74, 0.56, fb + 0.004), 2, 0.035, 0.012, 8, "black")
    # Steering guard under the nose
    Q("bumper_front", [V(-0.42, 0.50, zn + 0.10), V(0.42, 0.50, zn + 0.10), V(0.36, 0.36, zn - 0.30), V(-0.36, 0.36, zn - 0.30)], MAT["galv"], (0, -1, 0.5))
    # Screen: hinges at its foot, the two flap vents under it, the bulkhead capping
    head_y = v["roof"][0][1]
    for sx in (1, -1):
        box("body", (sx * 0.55 - 0.03, head_y - 0.01, z_cowl - 0.01), (sx * 0.55 + 0.03, head_y + 0.05, z_cowl + 0.03), "galv")
        xa, xb = sorted((sx * 0.20, sx * 0.62))
        zquad("body", xa, xb, head_y - 0.06, head_y - 0.01, z_cowl + 0.014, A["vent"], 1)
    box("body", (-B.width(z_cowl) + 0.04, head_y - 0.07, z_cowl - 0.005), (B.width(z_cowl) - 0.04, head_y, z_cowl + 0.01), "paint", skip=("z-", "y-"))
    # Flanks: eyebrows over the wheels, the sill, hinges and handles on all four doors, galvanised cappings, the filler
    for a in B.arches:
        arch_lip(B, a, "plastic", 0.07, 0.035)
    for z in (d0, v["seams"][0] + 0.80):
        for sx in (1, -1):
            for y in (0.72, 1.02):
                x = B.skin(z, y)
                xa, xb = sorted((sx * x, sx * (x + 0.025)))
                box("body", (xa, y - 0.03, z - 0.05), (xb, y + 0.03, z + 0.05), "galv")
    for zh in (d1 + 0.16, v["handles"][0]):
        yh = B.ring(zh)[2][1] - 0.15
        for i, sx in enumerate((1, -1)):
            side_decal(B, B.side_part(zh)[i], zh + 0.07, zh - 0.07, yh - 0.045, yh + 0.045, A["handle"], sx, proud=0.012)
    side_strip(B, 0.525, 0.60, z_cowl + 0.02, v["bed"][0] + 0.02, "black", proud=0.008)
    side_strip(B, 1.085, 1.115, z_cowl - 0.02, z_base, "galv", proud=0.012)
    side_strip(B, 1.215, 1.245, v["bed"][0] - 0.01, zt + 0.02, "galv", proud=0.012)
    for sx in (1, -1):
        for zc in (v["bed"][0] - 0.03, zt + 0.03):
            x = B.skin(zc, 0.9)
            xa, xb = sorted((sx * x, sx * (x + 0.012)))
            box("body", (xa, 0.60, zc - 0.025), (xb, 1.245, zc + 0.025), "galv")
    side_decal(B, "body", -1.30, -1.46, 1.00, 1.14, VO["flap"], -1, proud=0.0062)
    for i, sx in enumerate((1, -1)):
        side_decal(B, "body", zn - 0.72, zn - 1.12, 0.93, 0.99, A["d130"], sx, proud=0.006)
    # Roof gutters
    zr_ = sorted({z_header, z_rh} | {z for z in B.zs if z_rh < z < z_header}, reverse=True)
    for za, zb in zip(zr_, zr_[1:]):
        for sx in (1, -1):
            ra_, rb_ = B.ring(za)[3], B.ring(zb)[3]
            Q("body", [V(sx * (ra_[0] + 0.012), ra_[1] - 0.03, za), V(sx * (rb_[0] + 0.012), rb_[1] - 0.03, zb), V(sx * (rb_[0] + 0.012), rb_[1] - 0.005, zb), V(sx * (ra_[0] + 0.012), ra_[1] - 0.005, za)], MAT["limestone"], (sx, 0.2, 0))
    # Tail: round lamps stacked on the corners of the load body, the name pressed across the tailgate, a step and the tow ball
    r = zt - 0.006
    round_lamp("ind", 0.785, 1.105, r - 0.006, 0.045, A["amber"], -1)
    round_lamp("brake", 0.785, 0.985, r - 0.006, 0.045, A["red"], -1)
    round_lamp("rev", 0.785, 0.865, r - 0.006, 0.045, A["white"], -1)
    zquad("hatch", -0.40, 0.40, 0.99, 1.11, r, A["name"], -1)
    zquad("hatch", 0.50, 0.70, 0.76, 0.81, r, A["tdi"], -1)
    zquad("hatch", -0.26, 0.26, 0.74, 0.86, r, A["plate_r"], -1)
    for sx in (1, -1):
        box("hatch", (sx * 0.62 - 0.04, 1.16, zt - 0.02), (sx * 0.62 + 0.04, 1.22, zt + 0.004), "galv")
        rod("hatch", (sx * 0.66, 1.20, zt - 0.012), (sx * 0.74, 1.08, zt - 0.012), 0.006, "steel", 4)
    box("bumper_rear", (-0.5, 0.48, zt - 0.02), (0.5, 0.58, zt + 0.1), "galv")
    box("bumper_rear", (-0.05, 0.36, zt - 0.1), (0.05, 0.48, zt + 0.02), "dark_steel")
    cyl("bumper_rear", (0.0, 0.50, zt - 0.07), 1, 0.028, 0.05, 8, "chrome")
    box("bumper_rear", (-0.30, 0.58, zt - 0.10), (0.30, 0.60, zt - 0.02), "galv", mats={"y+": A["chequer"]})
    # The spare stands in the load bed against the cab; the bed is where the workshop puts its gear
    wi, rail = v["_bed"]
    ANCH["bed"] = (v["bed"][0], v["bed"][1], v["bed_floor"], rail, wi)
    spare_wheel(v, (0.0, v["bed_floor"] + v["R"], v["bed"][0] - 0.16), (0, 0, -1))
    for a in v["axles"][:2]:
        mud_flap(B, a, 0.26, 0.28)
        for sx in (1, -1):
            x = sx * (B.width(a - B.Ra - 0.02) - 0.16)
            Q("body", [V(x + 0.08, 0.36, a - B.Ra - 0.034), V(x - 0.08, 0.36, a - B.Ra - 0.034), V(x - 0.08, 0.44, a - B.Ra - 0.034), V(x + 0.08, 0.44, a - B.Ra - 0.034)], A["oval"].corners(), (0, 0, -1))
    # Underneath: the ladder chassis, beam axles on coil springs with their dampers, both propshafts, the tank and the exhaust
    fa, ra = v["axles"][0], v["axles"][1]
    top = v["sill"] + 0.06
    ladder_frame(v, zn - 0.05, zt + 0.10, top, half=0.38, depth=0.15, rungs=6)
    for a in (fa, ra):
        for sx in (1, -1):
            coil_spring(sx * 0.42, R + 0.06, top + 0.10, a)
            damper((sx * 0.50, R - 0.02, a - 0.10), (sx * 0.47, top + 0.16, a - 0.16))
            rod("body", (sx * 0.38, R, a), (sx * 0.38, top - 0.12, a + (-0.8 if a == fa else 0.8)), 0.025, "dark_steel", 5)
    box("body", (-0.14, top - 0.26, 0.15), (0.16, top - 0.02, 0.55), "steel")
    rod("body", (0.06, top - 0.16, 0.55), (0.0, R + 0.05, fa - 0.12), 0.028, "dark_steel", 6)
    rod("body", (0.0, top - 0.16, 0.15), (0.0, R + 0.05, ra + 0.14), 0.032, "dark_steel", 6)
    box("body", (-0.34, top - 0.30, zt + 0.16), (0.34, top - 0.16, zt + 0.66), "dark_steel")
    exhaust_pipe(v, ra + 1.1, x=-0.55, y=0.5)
    rod("exhaust", (-0.55, 0.5, ra + 2.15), (-0.30, 0.52, fa - 0.45), 0.03, "dark_steel", 6)
    rod("exhaust", (-0.55, 0.5, ra + 1.08), (-0.86, 0.46, ra + 0.98), 0.032, "dark_steel", 6)
    ANCH["exhaust"] = (-0.88, 0.46, ra + 0.97)
    rod("body", (0.60, R + 0.02, fa + 0.16), (-0.60, R + 0.02, fa + 0.16), 0.014, "steel", 5)


def interior_defender(v, B):
    """The crew cab: a flat dashboard with a grab handle, check cloth, rubber mats, the transfer lever beside the gear lever."""
    A = LR
    C = cabin_fleet(v, B, A, dict(vinyl="vinyl_grey", rear_doors=(v["doors"][1] - 0.06, v["seams"][0] + 0.03), wall_mat="trim", gaiter_ring="black",
                                  spokes=((0, 0.016, 0.030), (180, 0.016, 0.030)), hub=(0.07, 0.07), crank=True))
    sx, scush, sz = v["seats"][0]
    # Grab handle in front of the passenger, the transfer lever, the bulkhead behind the bench
    y = C.belt_y - 0.06
    rod("body", (-sx - 0.13, y, C.dash_z - 0.035), (-sx + 0.13, y, C.dash_z - 0.035), 0.011, "black", 6)
    for dx in (-0.13, 0.13):
        rod("body", (-sx + dx, y, C.dash_z - 0.035), (-sx + dx, y, C.dash_z), 0.011, "black", 5)
    gz = sz + 0.34
    rod("body", (0.07, C.tunnel_top, gz - 0.10), (0.075, C.tunnel_top + 0.17, gz - 0.13), 0.007, "steel", 5)
    cyl("body", (0.075, C.tunnel_top + 0.185, gz - 0.132), 1, 0.017, 0.03, 8, "hazard")
    xw = C.iw(C.back, C.belt_y - 0.2)
    Q("body", [V(-xw, C.floor + 0.05, C.back + 0.004), V(xw, C.floor + 0.05, C.back + 0.004), V(xw, C.belt_y - 0.03, C.back + 0.004), V(-xw, C.belt_y - 0.03, C.back + 0.004)], A["wall"].corners(), (0, 0, 1))


VIEWS_DEFENDER = {
    "nose": ((1.7, 1.3, 4.6), (0.1, 0.85, 2.4), 30, 0.0),
    "front34": ((3.6, 1.7, 4.8), (0, 1.0, 0.6), 34, 0.0),
    "rear34": ((-3.2, 1.9, -5.8), (0, 0.95, -1.2), 34, 0.0),
    "tail": ((-0.9, 1.25, -4.9), (0, 0.9, -2.7), 30, 0.0),
    "top": ((0.01, 8.0, -0.1), (0, 0.5, -0.1), 30, 0.0),
    "bed": ((1.2, 3.2, -4.4), (0, 0.9, -1.8), 40, 0.0),
    "wheel": ((3.3, 0.42, 1.75), (0.75, 0.40, 1.75), 20, 0.0),
    "side_door": ((3.8, 1.3, 0.4), (0.8, 1.05, 0.4), 30, 0.0),
    "under": ((1.9, 0.12, -3.9), (0, 0.4, -1.2), 55, 0.0),
    "dash": ((0.42, 1.62, 0.05), (0.0, 1.2, 0.8), 62, 0.0),
    "cabin_r": ((0.42, 1.6, 0.05), (-1.0, 1.1, 0.3), 70, 0.0),
    "rearseat": ((0.0, 1.6, 0.25), (0.0, 1.0, -0.7), 70, 0.0),
    "door_l": ((-0.1, 1.4, 0.5), (1.0, 1.0, 0.45), 62, 0.0),
    "seats": ((0.0, 1.9, -0.3), (0.0, 0.8, 0.0), 75, 0.0),
}


# ---------------------------------------------------------------- Mercedes-Benz 814 (LK) ----
LK = {}                   # the 814's art


def art_814(v):
    A = LK
    tyre = "CONTINENTAL LSR · 215/75 R 17.5 · REGROOVABLE"
    A["wheel"] = v["wheel"] = wheel_art_fleet("truck", tyre, (200, 202, 204), 6)
    A["wheel_rear"] = v["wheel_rear"] = wheel_art_fleet("truck", tyre, (188, 190, 192), 6, k=2)
    v["tread"] = tread_art()
    v["brake_tex"] = well_art()
    g = hp(164, 44, (20, 20, 22, 255), 2)
    for y in np.arange(4.0, 44, 5.0):
        g.d.rectangle([3, y, 160, y + 1.6], fill=(46, 48, 52, 255))
        g.d.line([3, y, 160, y], fill=(72, 74, 78, 255), width=0.4)
    g.d.ellipse([70, 10, 93, 33], fill=(20, 20, 22, 255))
    star(g.d, 81.5, 21.5, 11, CHR, 1.6)
    g.d.rectangle([0, 0, 163, 43], outline=(40, 41, 44, 255), width=1.5)
    A["grille"] = g.commit()
    A["b814"] = txt_panel("814", 20, 6, 5.0, CHR, k=8)
    A["head"] = lamp_front_art(28, 16, "head")
    A["ind_f"] = lens_art(16, 16, (236, 148, 34, 255), "facet")
    A["ind_s"] = lens_art(8, 8, (236, 148, 34, 255), "facet")
    A["marker"] = lens_art(10, 6, (236, 148, 34, 255), "rib")
    A["tail_amber"] = lens_art(16, 10, (236, 148, 34, 255), "rib")
    A["tail_red"] = lens_art(18, 10, (192, 28, 26, 255), "rib")
    A["tail_rev"] = lens_art(12, 10, (232, 232, 226, 255), "rib")
    A["plate"] = plate_art("HH·LK 814", band=(24, 58, 150, 255))
    A["chequer"] = chequer_art(34, 8, k=4)
    h = hp(16, 8, (0, 0, 0, 0), 6)
    h.d.rectangle([0, 0, 15, 7], fill=(18, 18, 20, 255), outline=(70, 72, 76, 255), width=0.3)
    h.d.rectangle([2.0, 2.4, 13.0, 5.0], fill=(40, 40, 43, 255))
    A["handle"] = h.commit()
    # The box: the haulier's name down each side, the roller shutter with its strap and lock at the back
    t = hp(200, 44, (0, 0, 0, 0), 2)
    t.d.rectangle([0, 30, 199, 36], fill=(24, 70, 140, 255))
    t.d.rectangle([0, 38, 199, 40], fill=(214, 60, 40, 255))
    ptext(t, 100, 14, "NORDFRACHT", 20, (24, 70, 140, 255))
    ptext(t, 160, 33.2, "HAMBURG · 040 / 81 40 81", 4.4, (236, 236, 230, 255))
    A["name"] = t.commit()
    sh = hp(116, 100, (206, 208, 206, 255), 2)
    for y in np.arange(2.0, 100, 4.0):
        sh.d.line([0, y, 116, y], fill=(150, 154, 156, 255), width=0.6)
        sh.d.line([0, y + 0.8, 116, y + 0.8], fill=(232, 234, 232, 255), width=0.4)
    sh.d.rectangle([54, 84, 62, 99], fill=(30, 30, 32, 255))
    sh.d.rectangle([44, 92, 72, 97], fill=(150, 154, 160, 255), outline=(60, 62, 66, 255), width=0.5)
    ptext(sh, 58, 20, "NORDFRACHT", 9, (24, 70, 140, 255))
    sh.d.rectangle([0, 0, 115, 99], outline=(120, 124, 128, 255), width=1.0)
    A["shutter"] = sh.commit()
    A["reflect"] = strip_art(60, 5, (214, 60, 40, 255), (240, 240, 236, 255), 10.0, (60, 20, 16, 255), k=3)
    cabin_art(A, dict(brand="MERCEDES-BENZ", horn_size=1.1, dash=(40, 38, 36), card=(66, 58, 50), cloth=(74, 62, 50), cloth2=(52, 44, 36), carpet=(30, 29, 28),
                      head=(190, 186, 176), kmh=["0", "", "20", "", "40", "", "60", "", "80", "", "100", "", "120"], rpm=["0", "5", "10", "15", "20", "25", "30"], red=5,
                      vents="square", radio="NDR 2  87.6", heater="sliders", seat="pleat", doors=(104,), switches=("LIGHTS", "FOG", "PTO"),
                      rubber_mat=True, bright_trim=False, k=2, seed=110, fuel="DIESEL", odo="418220", rpm_unit="x100 1/min",
                      gates={"1": (5.0, 8.1), "2": (5.0, 1.9), "4": (7.3, 1.9), "3": (2.7, 1.9), "5": (7.3, 8.1), "R": (2.7, 8.1)}))
    t = hp(120, 40, (96, 60, 44, 255), 2)
    for y in np.arange(0, 40, 5.0):
        t.d.rectangle([0, y, 119, y + 2.0], fill=(120, 76, 52, 255))
    t.d.rectangle([0, 0, 30, 39], fill=(214, 210, 198, 255), outline=(150, 146, 136, 255), width=0.6)
    A["bunk"] = t.commit()


def brake_814():
    drum_brake(0.385)


def lorry_gear(v, top, z_cab, z_tail, half=0.42, tank=None, boxes=()):
    """Under a lorry: leaf springs and dampers on every axle, the tank on its straps, battery and air tanks on the frame."""
    R = v["R"]
    for k, a in enumerate(v["axles"]):
        x = (v["track"] if k == 0 else v.get("track_rear", v["track"])) - (0.30 if k else 0.26) - (v["tw"] if k and v.get("twin") else 0.0)
        for sx in (1, -1):
            leaf_spring(sx * max(half, x), R + 0.10, a, 1.25 if k else 1.05, leaves=4 if k else 3)
            damper((sx * (max(half, x) - 0.07), R, a + 0.10), (sx * (half + 0.02), top - 0.02, a + 0.26), r=0.026)
    for x, y, z, sx_, sy, sz_, mat in boxes:
        box("body", (x - sx_ / 2, y - sy / 2, z - sz_ / 2), (x + sx_ / 2, y + sy / 2, z + sz_ / 2), mat)
        for dz in (-sz_ * 0.3, sz_ * 0.3):
            box("body", (x - sx_ / 2 - 0.006, y - sy / 2 - 0.006, z + dz - 0.02), (x + sx_ / 2 + 0.006, y + sy / 2 + 0.006, z + dz + 0.02), "dark_steel")


def details_814(v, B):
    """Mercedes-Benz 814 (LK): black grille panel with the star, lamps in the bumper, a signwritten box body on a ladder frame."""
    A = LK
    zn, zt = B.z_nose, B.z_tail
    d0, d1 = v["doors"]
    f = zn + 0.006
    R = v["R"]
    zquad("body", -0.82, 0.82, 0.92, 1.36, f, A["grille"], 1)
    zquad("body", 0.58, 0.78, 1.37, 1.43, f, A["b814"], 1)
    w = B.width(zn) + 0.02
    bf = bumper("bumper_front", zn, w, 0.50, 0.82, 1, "plastic", depth=0.10, wrap=0.28, plate_tex=A["plate"])
    lamp("head", 0.60, 0.88, 0.60, 0.76, bf + 0.002, A["head"], part="bumper_front")
    lamp("ind", 0.88, 1.04, 0.60, 0.76, bf + 0.002, A["ind_f"], part="bumper_front")
    beams(0.74, 0.68, bf + 0.05)
    for sx in (1, -1):
        # A step let into the bumper's end, the towing pin in the middle
        xa, xb = sorted((sx * 0.30, sx * 0.52))
        box("bumper_front", (xa, 0.52, bf - 0.02), (xb, 0.585, bf + 0.004), "black", skip=("z-",))
    cyl("bumper_front", (0.0, 0.56, bf - 0.016), 2, 0.03, 0.03, 8, "dark_steel")
    # Cab: steps with their tread plates, the sun visor, repeaters, door handles, the air intake stack behind it
    for sx in (1, -1):
        xa, xb = sorted((sx * (w - 0.3), sx * w))
        box("body", (xa, 0.40, 0.72), (xb, 0.46, 1.05), "dark_steel", mats={"y+": A["chequer"]})
        for z in (0.74, 1.03):
            box("body", (min(sx * (w - 0.03), sx * w), 0.46, z - 0.015), (max(sx * (w - 0.03), sx * w), 0.56, z + 0.015), "dark_steel")
    head_z, head_y = v["roof"][1][0], v["roof"][1][1]
    sbox("body", (0.0, head_y - 0.02, head_z + 0.02), (0.0, head_y - 0.10, head_z + 0.22), 0.95, 0.02, "black")
    side_lamp("ind", lambda z, y: B.skin(z, y) + 0.004, 0.86, 0.94, 1.06, 1.14, A["ind_s"])
    zh = d1 + 0.16
    yh = B.ring(zh)[2][1] - 0.15
    for i, sx in enumerate((1, -1)):
        side_decal(B, B.side_part(zh)[i], zh + 0.08, zh - 0.08, yh - 0.04, yh + 0.04, A["handle"], sx, proud=0.01)
        # Grab rail behind the door
        x = B.skin(d1 - 0.06, 1.7) + 0.03
        rod("body", (sx * x, 1.40, d1 - 0.06), (sx * x, 2.05, d1 - 0.06), 0.012, "black", 5)
    side_strip(B, 0.56, 0.62, zn - 0.30, zt + 0.02, "black", proud=0.008)
    rod("body", (-1.0, 1.2, zt - 0.06), (-1.0, 2.75, zt - 0.06), 0.06, "black", 8)
    cyl("body", (-1.0, 2.80, zt - 0.06), 1, 0.09, 0.10, 10, "black")
    # Frame, tank, battery box, air tanks, the spare under the overhang
    top = v["frame"]
    half, z0, z1, roof_y = v["box_w"], zt - 0.12, v["tail"], v["box_top"]
    chassis(v, zt + 0.2, z1, top, tank=(0.78, top - 0.26, zt - 0.9, 0.24, 0.85))
    lorry_gear(v, top, zt, z1, boxes=((-0.75, top - 0.26, zt - 1.6, 0.40, 0.32, 0.60, "black"),))
    for z in (zt - 2.2, zt - 2.6):
        cyl("body", (-0.72, top - 0.30, z), 0, 0.10, 0.5, 10, "dark_steel")
    spare_wheel(v, (0.0, top - 0.36, z1 + 0.62), (0, -1, 0))
    box("body", (-0.30, 0.70, 0.55), (0.30, 0.92, 1.25), "dark_steel")
    box("body", (-0.20, 0.58, 0.70), (0.20, 0.70, 1.10), "steel")
    # The box body: aluminium frame, ribbed sides with the haulier's name, the shutter, marker lamps and reflectors
    floor = top + 0.06
    box("body", (-half, floor, z1), (half, roof_y, z0), "box", mats={"y-": "under", "z-": A["shutter"]})
    for z in (z0 - 0.025, z1 + 0.025):
        for sx in (1, -1):
            box("body", (sx * half - 0.035, floor - 0.02, z - 0.035), (sx * half + 0.035, roof_y + 0.012, z + 0.035), "alu")
    cuts = np.linspace(z0 - 0.06, z1 + 0.06, 6)
    zl0, zl1 = z0 - 0.35, z1 + 0.35
    yn0, yn1 = floor + 0.95, floor + 0.95 + (zl0 - zl1) * 44 / 200.0
    for sx in (1, -1):
        for za_, zb_ in zip(cuts, cuts[1:]):
            x = sx * (half + 0.003)
            Q("body", [V(x, floor + 0.07, za_), V(x, floor + 0.07, zb_), V(x, roof_y - 0.07, zb_), V(x, roof_y - 0.07, za_)], P_BOXSIDE.corners(), (sx, 0, 0))
        x = sx * (half + 0.006)
        c = A["name"].corners()
        Q("body", [V(x, yn0, zl0), V(x, yn0, zl1), V(x, yn1, zl1), V(x, yn1, zl0)], c if sx > 0 else [c[1], c[0], c[3], c[2]], (sx, 0, 0))
        c = A["reflect"].corners()
        for zc in (z0 - 0.5, (z0 + z1) / 2, z1 + 0.5):
            Q("body", [V(x, floor + 0.09, zc + 0.3), V(x, floor + 0.09, zc - 0.3), V(x, floor + 0.14, zc - 0.3), V(x, floor + 0.14, zc + 0.3)], c, (sx, 0, 0))
    for xa_, xb_ in zip(np.linspace(-half + 0.04, half - 0.04, 3), np.linspace(-half + 0.04, half - 0.04, 3)[1:]):
        Q("body", [V(xa_, floor + 0.07, z0 + 0.003), V(xb_, floor + 0.07, z0 + 0.003), V(xb_, roof_y - 0.07, z0 + 0.003), V(xa_, roof_y - 0.07, z0 + 0.003)], P_BOXSIDE.corners(), (0, 0, 1))
    for sx in (1, -1):
        xa, xb = sorted((sx * half, sx * (half + 0.012)))
        box("body", (xa, floor - 0.03, z1), (xb, floor + 0.07, z0), "alu")
        box("body", (xa, roof_y - 0.07, z1), (xb, roof_y + 0.012, z0), "alu")
        for z in np.linspace(z0 - 0.5, z1 + 0.5, 4):
            side_lamp("park", sx * (half + 0.014) * sx, z - 0.05, z + 0.05, floor - 0.01, floor + 0.05, A["marker"], sides=(sx,))
        for y in (0.55, 0.78):
            box("body", (min(sx * (half - 0.04), sx * half), y, v["axles"][1] + 0.75), (max(sx * (half - 0.04), sx * half), y + 0.09, v["axles"][0] - 0.85), "alu")
        for z in (v["axles"][1] + 0.9, (v["axles"][1] + v["axles"][0]) / 2, v["axles"][0] - 1.0):
            box("body", (min(sx * (half - 0.05), sx * (half - 0.01)), 0.55, z - 0.025), (max(sx * (half - 0.05), sx * (half - 0.01)), top - 0.05, z + 0.025), "dark_steel")
    box("body", (-half, floor - 0.02, z1 - 0.012), (half, floor + 0.07, z1), "alu")
    box("body", (-half, roof_y - 0.07, z1 - 0.012), (half, roof_y + 0.012, z1), "alu")
    for sx in (1, -1):
        # Top corner markers on the back of the box
        zquad("body", sx * (half - 0.16), sx * (half - 0.04), roof_y - 0.135, roof_y - 0.085, z1 - 0.004, "red", -1)
        zquad("lt_park", sx * (half - 0.16), sx * (half - 0.04), roof_y - 0.135, roof_y - 0.085, z1 - 0.008, "glow_dim", -1)
    # Mudguards over the twin wheels, the underrun bar with the lamps
    for z in v["axles"][1:]:
        for sx in (1, -1):
            xa, xb = sorted((sx * (half - 0.62), sx * half))
            box("body", (xa, 2 * R + 0.07, z - R - 0.14), (xb, 2 * R + 0.11, z + R + 0.14), "plastic")
            box("body", (xa, R * 0.5, z - R - 0.16), (xb, 2 * R + 0.11, z - R - 0.12), "rubber")
            box("body", (xa, 2 * R - 0.12, z + R + 0.12), (xb, 2 * R + 0.11, z + R + 0.16), "plastic")
    box("bumper_rear", (-half, 0.50, z1 + 0.02), (half, 0.62, z1 + 0.14), "alu")
    for sx in (1, -1):
        box("bumper_rear", (sx * 0.43 - 0.04, 0.62, z1 + 0.04), (sx * 0.43 + 0.04, top - 0.2, z1 + 0.12), "dark_steel")
    r = z1 + 0.014
    lamp("ind", 0.98, 1.14, 0.66, 0.76, r, A["tail_amber"], -1)
    lamp("brake", 0.80, 0.98, 0.66, 0.76, r, A["tail_red"], -1)
    lamp("rev", 0.68, 0.80, 0.66, 0.76, r, A["tail_rev"], -1)
    box("body", (-1.16, 0.64, z1 + 0.02), (-0.66, 0.78, z1 + 0.08), "black", skip=("z-",))
    box("body", (0.66, 0.64, z1 + 0.02), (1.16, 0.78, z1 + 0.08), "black", skip=("z-",))
    zquad("body", -0.26, 0.26, 0.64, 0.76, z1 + 0.016, A["plate"], -1)
    exhaust_pipe(v, zt - 1.2, x=-0.7, y=top - 0.37)
    ANCH["exhaust"] = (-half + 0.1, top - 0.37, zt - 1.25)


def interior_814(v, B):
    """The LK's cab: a big two-spoke wheel on a steep column, seats on pedestals either side of the engine cover, a bunk behind them."""
    A = LK
    C = cabin_fleet(v, B, A, dict(vinyl="vinyl_brown", column="floor", spokes=((0, 0.018, 0.034), (180, 0.018, 0.034)), hub=(0.085, 0.07), gaiter_ring="black", seat_hw=0.25))
    z0, z1 = C.back + 0.02, min(s[2] for s in v["seats"]) - 0.44
    xw = C.iw((z0 + z1) / 2, C.floor + 0.4) - 0.02
    box("body", (-xw, C.floor, z0), (xw, C.floor + 0.42, z1), "vinyl_brown", skip=("y-",))
    box("body", (-xw, C.floor + 0.42, z0), (xw, C.floor + 0.50, z1), "vinyl_brown", mats={"y+": A["bunk"]}, skip=("y-",))
    # The tachograph in the dash and the engine cover's quilted top
    sx = v["seats"][0][0]
    cyl("body", (sx - 0.34, C.belt_y - 0.10, C.dash_z - 0.004), 2, 0.055, 0.012, 14, "black")
    cyl("body", (sx - 0.34, C.belt_y - 0.10, C.dash_z - 0.011), 2, 0.042, 0.002, 14, "white")
    flat("body", -0.11, 0.11, z1 + 0.10, C.dash_z - 0.10, C.tunnel_top + 0.003, A["pocket"])


def box_truck(v):
    B = loft(v)
    v.get("interior_fn", interior)(v, B)
    screen_and_wipers(v, B)
    mirrors(v, B)
    wheels(v)
    details_814(v, B)


VIEWS_814 = {
    "front34": ((4.2, 2.4, 5.4), (0, 1.5, -1.2), 38, 0.0),
    "nose": ((1.6, 1.4, 4.2), (0.1, 1.0, 1.6), 34, 0.0),
    "rear34": ((-4.2, 2.6, -9.2), (0, 1.5, -2.0), 36, 0.0),
    "side": ((8.5, 1.8, -1.7), (0, 1.6, -1.7), 34, 0.0),
    "wheel_rear": ((3.6, 0.5, -3.35), (0.9, 0.4, -3.35), 20, 0.0),
    "under": ((2.2, 0.15, -6.4), (0, 0.6, -2.4), 55, 0.0),
    "under_side": ((5.0, 0.2, -1.6), (0, 0.6, -1.6), 40, 0.0),
    "dash": ((0.60, 1.88, 0.55), (0.1, 1.5, 1.4), 64, 0.0),
    "cabin_r": ((0.60, 1.9, 0.6), (-1.0, 1.3, 0.8), 72, 0.0),
    "door_l": ((0.0, 1.7, 0.7), (1.0, 1.3, 0.65), 64, 0.0),
    "bunk": ((0.0, 2.1, 1.0), (0.0, 1.0, -0.1), 75, 0.0),
}


# ---------------------------------------------------------------- KrAZ-256B ----
KZ = {}                   # the KrAZ's art


def art_kraz(v):
    A = KZ
    A["wheel"] = v["wheel"] = v["wheel_rear"] = wheel_art_fleet("heavy", "YaShZ I-68A · 12.00 R 20 · 18 PR", (120, 124, 120), 10, rim=0.6)
    v["tread"] = tread_art(mud=True)
    v["brake_tex"] = well_art()
    A["plate"] = plate_art("25-60 KPA", w=60, h=12, fg=(236, 236, 230, 255), bg=(20, 20, 22, 255))
    A["name"] = txt_panel("KrAZ", 40, 10, 8.0, (226, 224, 214, 255), k=6)
    A["works"] = oval_badge("KrAZ", 16, 9, bg=(150, 30, 26, 255), fg=(232, 228, 214, 255))
    h = hp(14, 8, (0, 0, 0, 0), 6)
    h.d.rectangle([0, 3.0, 13, 5.0], fill=(26, 26, 28, 255), outline=(90, 92, 96, 255), width=0.3)
    circ(h.d, 2.2, 4.0, 2.0, fill=(40, 40, 43, 255), outline=(110, 112, 116, 255), width=0.3)
    A["handle"] = h.commit()
    A["latch"] = strip_art(10, 5, (30, 30, 32, 255), (120, 124, 128, 255), 3.0, (90, 92, 96, 255), k=6)
    A["chequer"] = chequer_art(40, 14, k=3)
    A["reflect"] = strip_art(60, 5, (214, 60, 40, 255), (240, 240, 236, 255), 10.0, (60, 20, 16, 255), k=2)
    cabin_art(A, dict(brand="KrAZ", horn_size=2.4, dash=(70, 84, 76), card=(84, 62, 44), cloth=(88, 64, 44), cloth2=(60, 42, 28), carpet=(28, 28, 27),
                      head=(170, 162, 140), kmh=["0", "10", "20", "30", "40", "50", "60", "70", "80", "90", "100"], rpm=["0", "5", "10", "15", "20", "25", "30"], red=5,
                      vents="round", radio="MAYAK 549", heater="knobs", seat="vinyl", doors=(118,), switches=("LIGHTS", "FAN", "PTO"),
                      rubber_mat=True, bright_trim=False, k=2, seed=130, fuel="DIESEL", odo="096318", rpm_unit="x100 rpm", panel=(30, 36, 32),
                      gates={"1": (2.7, 1.9), "2": (2.7, 8.1), "3": (5.0, 1.9), "4": (5.0, 8.1), "5": (7.3, 1.9), "R": (7.3, 8.1)}))


def brake_kraz():
    drum_brake(0.56)


def details_kraz(v, B):
    """What the 256B has beyond its outline: bonnet furniture, the air cleaner, door handles, springs, the body's tipping gear."""
    A = KZ
    zn, zt = B.z_nose, B.z_tail
    z_cowl = v["roof"][0][0]
    d0, d1 = v["doors"]
    R, top = v["R"], v["frame"]
    fz = v["axles"][0]
    # Radiator cap and the works' badge, bonnet latches, the horn under the left lamp
    cyl("body", (0.0, ip(zn - 0.06, v["belt"]) + 0.09, zn - 0.07), 1, 0.035, 0.04, 8, "chrome")
    zquad("body", -0.08, 0.08, 1.68, 1.77, zn + 0.012, A["works"], 1)
    for sx in (1, -1):
        for z in (zn - 0.35, z_cowl + 0.35):
            side_decal(B, "body", z + 0.05, z - 0.05, 1.50, 1.55, A["latch"], sx, proud=0.01)
        rod("body", (sx * 0.92, 1.36, fz + 0.52), (sx * 0.92, R + (R + 0.14) * 0.95, fz + 0.52), 0.02, "black", 5)
    cyl("body", (0.72, 1.20, fz + 0.62), 2, 0.06, 0.10, 10, "black", r1=0.09)
    # Oil-bath air cleaner on the right of the bonnet, its pipe into the side panel
    cyl("body", (-0.74, 1.42, z_cowl + 0.55), 1, 0.13, 0.42, 12, "black", cap_mat="dark_steel")
    cyl("body", (-0.74, 1.66, z_cowl + 0.55), 1, 0.15, 0.05, 12, "dark_steel")
    rod("body", (-0.74, 1.50, z_cowl + 0.55), (-0.55, 1.50, z_cowl + 0.55), 0.045, "black", 6)
    # Doors: handles, the step plates under them, grab rails on the cab's rear corners, marker lamps on the roof
    zh = d1 + 0.14
    yh = B.ring(zh)[2][1] - 0.18
    for i, sx in enumerate((1, -1)):
        side_decal(B, B.side_part(zh)[i], zh + 0.07, zh - 0.07, yh - 0.04, yh + 0.04, A["handle"], sx, proud=0.012)
        xa, xb = sorted((sx * 1.0, sx * 1.28))
        flat("body", xa, xb, 0.3, 0.9, 0.662, A["chequer"])
        x = B.skin(d1 - 0.07, 2.1) + 0.03
        rod("body", (sx * x, 1.90, d1 - 0.07), (sx * x, 2.40, d1 - 0.07), 0.012, "black", 5)
        hx = B.ring(v["roof"][1][0] - 0.1)[3][0] * 0.78
        hy = roof_y(B, v["roof"][1][0] - 0.1, hx)
        box("body", (sx * hx - 0.04, hy, v["roof"][1][0] - 0.14), (sx * hx + 0.04, hy + 0.04, v["roof"][1][0] - 0.06), "amber")
    # Springs, dampers and the tanks' straps; mud flaps behind the bogie; reflectors along the body
    lorry_gear(v, top, zt, v["tail"], half=0.43)
    for sx in (1, -1):
        xa, xb = sorted((sx * 0.62, sx * 1.22))
        box("body", (xa, R * 0.55, v["axles"][2] - R - 0.20), (xb, top - 0.05, v["axles"][2] - R - 0.17), "rubber")
        c = A["reflect"].corners()
        x = sx * (v["box_w"] + 0.031)
        for zc in (zt - 1.0, v["tail"] + 1.6):
            Q("tool", [V(x, top + 0.22, zc + 0.3), V(x, top + 0.22, zc - 0.3), V(x, top + 0.27, zc - 0.3), V(x, top + 0.27, zc + 0.3)], c, (sx, 0, 0))
        # Hinge brackets of the body on the frame's tail, and the prop that holds it up
        box("body", (sx * 0.43 - 0.07, top - 0.02, v["axles"][2] - 0.32), (sx * 0.43 + 0.07, top + 0.10, v["axles"][2] - 0.08), "dark_steel")
    rod("body", (0.30, top + 0.02, zt - 0.5), (0.30, top + 0.02, zt - 1.6), 0.02, "hazard", 5)
    # The ram's base and its hoses
    box("body", (-0.16, top - 0.10, zt - 1.35), (0.16, top + 0.02, zt - 1.05), "dark_steel")
    rod("body", (0.10, top - 0.04, zt - 1.05), (0.36, top - 0.10, zt - 0.4), 0.012, "black", 4)


def interior_kraz(v, B):
    """The 256B's cab: a painted steel dashboard with round dials, a big three-spoke wheel, brown vinyl, levers on the floor."""
    A = KZ
    C = cabin_fleet(v, B, A, dict(vinyl="vinyl_brown", column="floor", spokes=((-12, 0.016, 0.03), (192, 0.016, 0.03), (-90, 0.016, 0.03)), hub=(0.07, 0.07),
                                  gaiter_ring="black", seat_hw=0.26, wall_mat="trim"))
    sx, scush, sz = v["seats"][0]
    # The tipping lever and the range lever beside the gear lever, a fire extinguisher on the back wall
    for dx, mat, h in ((0.10, "red", 0.26), (-0.10, "black", 0.20)):
        rod("body", (dx, C.tunnel_top, sz + 0.22), (dx * 1.1, C.tunnel_top + h, sz + 0.18), 0.008, "steel", 5)
        cyl("body", (dx * 1.1, C.tunnel_top + h + 0.015, sz + 0.178), 1, 0.018, 0.035, 8, mat)
    cyl("body", (-0.25, C.floor + 0.45, C.back + 0.08), 1, 0.06, 0.36, 10, "red", cap_mat="black")


VIEWS_KRAZ = {
    "front34": ((4.6, 2.6, 6.4), (0, 1.5, -0.6), 38, 0.0),
    "nose": ((1.8, 1.8, 5.2), (0.1, 1.3, 2.4), 34, 0.0),
    "rear34": ((-4.6, 2.9, -9.4), (0, 1.4, -2.2), 36, 0.0),
    "side": ((9.0, 1.8, -1.4), (0, 1.5, -1.4), 34, 0.0),
    "wheel_rear": ((4.0, 0.7, -3.0), (1.0, 0.6, -3.0), 26, 0.0),
    "under_side": ((5.4, 0.25, -1.6), (0, 0.8, -1.6), 42, 0.0),
    "dash": ((0.55, 2.28, -0.05), (0.1, 1.9, 0.8), 64, 0.0),
    "cabin_r": ((0.55, 2.3, 0.0), (-1.0, 1.7, 0.2), 72, 0.0),
    "door_l": ((0.0, 2.1, 0.15), (1.0, 1.7, 0.1), 64, 0.0),
    "seats": ((0.0, 2.5, 0.5), (0.0, 1.4, -0.1), 75, 0.0),
}


CT = {}                   # the D7G's art


def art_d7g(v):
    A = CT
    yel, dk, ink, iron = (229, 168, 18, 255), (150, 108, 10, 255), (20, 20, 20, 255), (60, 62, 66, 255)
    # Radiator guard: slats in a bolted frame under the maker's name
    p = hp(50, 49, yel, 3)
    p.d.rectangle([0, 0, 49.7, 48.7], outline=dk, width=0.6)
    p.d.rectangle([4, 9, 46, 46], fill=(24, 24, 26, 255), outline=dk, width=0.5)
    for y in np.arange(11.0, 45.0, 3.0):
        p.d.rectangle([4.5, y, 45.5, y + 1.6], fill=yel)
        p.d.line([4.5, y + 1.7, 45.5, y + 1.7], fill=dk, width=0.3)
    p.d.rectangle([24, 9, 26, 46], fill=yel, outline=dk, width=0.3)
    ptext(p, 25, 4.6, "CATERPILLAR", 4.2, ink)
    for x, y in ((2, 2), (48, 2), (2, 47), (48, 47), (2, 24), (48, 24)):
        circ(p.d, x, y, 0.7, fill=iron)
    A["guard"] = p.commit()
    # Engine doors: two a side, hinged at the top, a latch low on each
    p = hp(74, 45, (0, 0, 0, 0), 3)
    for x in (1, 38):
        p.d.rectangle([x, 1, x + 35, 44], outline=dk, width=0.4)
        for hx in (x + 5, x + 26):
            p.d.rectangle([hx, 0.3, hx + 4, 1.8], fill=iron)
        p.d.rectangle([x + 15, 39.5, x + 20, 41.5], fill=(30, 30, 32, 255), outline=(110, 112, 116, 255), width=0.2)
    A["doors"] = p.commit()
    # Tread plate of the platform and the fenders
    p = hp(40, 40, (64, 66, 70, 255), 3)
    for i, y in enumerate(np.arange(0.8, 40, 1.6)):
        for x in np.arange(0.8 + (i % 2) * 1.6, 40, 3.2):
            p.d.line([x - 0.6, y - 0.4, x + 0.6, y + 0.4] if i % 2 else [x - 0.6, y + 0.4, x + 0.6, y - 0.4], fill=(104, 106, 110, 255), width=0.35)
    A["tread"] = p.commit()
    # Final drive cover: a ring of bolts round a plug
    p = hp(16, 16, (0, 0, 0, 0), 6)
    circ(p.d, 8, 8, 7.8, fill=yel, outline=dk, width=0.4)
    for i in range(12):
        a = i * math.pi / 6
        circ(p.d, 8 + 6.3 * math.cos(a), 8 + 6.3 * math.sin(a), 0.55, fill=iron)
    circ(p.d, 8, 8, 3.4, fill=yel, outline=dk, width=0.4)
    circ(p.d, 8, 8, 1.0, fill=iron)
    A["drive"] = p.commit()
    # The moldboard: scoured bright where the earth runs, paint left under the top rail
    p = hp(92, 32, (132, 136, 142, 255), 2)
    p.d.rectangle([0, 0, 92, 4.5], fill=(196, 146, 20, 255))
    p.d.rectangle([0, 4.5, 92, 8], fill=(118, 112, 104, 255))
    rs = np.random.RandomState(7)
    for i in range(260):
        x, y0, c = rs.uniform(0, 92), rs.uniform(3, 30), int(rs.uniform(108, 176))
        p.d.line([x, y0, x + rs.uniform(-0.6, 0.6), min(31.5, y0 + rs.uniform(2, 12))], fill=(c, c + 3, c + 8, 255), width=0.5)
    for i in range(40):
        x, y0 = rs.uniform(0, 90), rs.uniform(0.5, 7)
        p.d.rectangle([x, y0, x + rs.uniform(0.5, 2.5), y0 + rs.uniform(0.5, 1.5)], fill=(104, 82, 60, 255))
    A["blade"] = p.commit()
    p = hp(92, 3, iron, 2)
    for x in np.arange(2.0, 92, 4.0):
        circ(p.d, x, 1.5, 0.7, fill=(150, 154, 160, 255))
    for x in (23, 46, 69):
        p.d.line([x, 0, x, 3], fill=(20, 20, 22, 255), width=0.5)
    A["edge"] = p.commit()
    # Switch panel under the dials: key, lamp switches, the hour meter
    p = hp(40, 20, (26, 26, 28, 255), 5)
    p.d.rectangle([0.3, 0.3, 39.5, 19.5], outline=(90, 92, 96, 255), width=0.3)
    circ(p.d, 6, 9, 2.6, fill=(150, 154, 160, 255), outline=(60, 62, 66, 255), width=0.3)
    p.d.rectangle([5.6, 7.4, 6.4, 10.6], fill=(20, 20, 22, 255))
    ptext(p, 6, 4.4, "OFF · ON · START", 1.3, (220, 220, 214, 255))
    for i, name in enumerate(("LAMPS", "REAR", "PANEL")):
        cx = 15 + i * 5.2
        p.d.rectangle([cx - 0.9, 7.2, cx + 0.9, 10.8], fill=(12, 12, 13, 255), outline=(110, 112, 116, 255), width=0.2)
        p.d.rectangle([cx - 0.45, 6.2, cx + 0.45, 9.0], fill=(190, 194, 198, 255))
        ptext(p, cx, 12.6, name, 1.2, (220, 220, 214, 255))
    p.d.rectangle([29.5, 6.4, 38, 10.4], fill=(8, 8, 9, 255), outline=(150, 154, 160, 255), width=0.3)
    ptext(p, 33.8, 8.5, "04217.3", 1.9, (236, 236, 228, 255))
    ptext(p, 33.8, 12.6, "HOURS", 1.2, (220, 220, 214, 255))
    for i, col in enumerate(((230, 40, 30), (230, 170, 30), (40, 200, 60))):
        circ(p.d, 15 + i * 5.2, 16.4, 0.8, fill=col + (255,), outline=(8, 8, 9, 255), width=0.15)
    ptext(p, 33.8, 16.4, "HORN", 1.2, (220, 220, 214, 255))
    circ(p.d, 28.4, 16.4, 1.1, fill=(170, 22, 20, 255))
    A["panel"] = p.commit()
    p = hp(20, 8, (229, 168, 18, 255), 5)
    p.d.rectangle([0.3, 0.3, 19.5, 7.5], outline=ink, width=0.3)
    ptext(p, 10, 2.5, "WARNING", 2.2, ink)
    ptext(p, 10, 5.6, "FASTEN SEAT BELT", 1.4, ink)
    A["warn"] = p.commit()
    p = hp(11, 22, (30, 30, 32, 255), 5)
    p.d.rectangle([0.3, 0.3, 10.5, 21.5], outline=(150, 154, 160, 255), width=0.3)
    for i, t in enumerate(("F", "N", "R")):
        ptext(p, 2.6, 4 + i * 7, t, 2.4, (236, 236, 228, 255))
    for i, t in enumerate(("1", "2", "3")):
        ptext(p, 8.4, 4 + i * 7, t, 2.4, (229, 168, 18, 255))
    p.d.line([5.5, 2, 5.5, 20], fill=(8, 8, 9, 255), width=0.8)
    A["gate"] = p.commit()
    A["vinyl"] = strip_art(30, 30, (30, 30, 32, 255), (16, 16, 18, 255), 3.6, k=3)
    A["fuel"] = txt_panel("DIESEL FUEL", 30, 6, 3.2, ink, k=4)
    A["oil"] = txt_panel("HYDRAULIC OIL", 34, 6, 3.2, ink, k=4)
    h = hp(4, 4, (0, 0, 0, 0), 6)
    circ(h.d, 2, 2, 1.9, fill=(20, 20, 22, 255))
    A["horn"] = h.commit()
    o = dict(brand="CAT", kmh=[str(i) for i in range(0, 21, 2)], rpm=["0", "5", "10", "15", "20", "25"], red=4, fuel="DIESEL", odo="04217",
             rpm_unit="x100 rpm", panel=(26, 26, 28))
    A["cluster"], A["cluster_lit"] = cluster_art_fleet(False, o), cluster_art_fleet(True, o)


def details_d7g(v, G):
    """What the D7G has beyond its outline: final drives, guards, tanks on the fenders, the ROPS frame, a dressed blade."""
    A = CT
    R, tx, tw = v["R"], v["track"], v["tw"]
    zf, zr = v["axles"]
    inner, hz0, hz1, hy, cab0, cab1, floor = G
    yellow = "paint"
    px = inner - 0.05
    for sx in (1, -1):
        # Final drive cover over the sprocket, the idler's hub cap, roller guards, carrier roller brackets
        for z, r, mat in ((zr, 0.19, yellow), (zf, 0.11, "dark_steel")):
            cyl("body", (sx * (tx + tw * 0.26 + 0.03), R, z), 0, r, 0.06, 12, mat, caps=False)
            disc("body", (sx * (tx + tw * 0.26 + 0.061), R, z), 0, r, A["drive"], sx)
        xa, xb = sorted((sx * (tx + tw * 0.3), sx * (tx + tw * 0.3 + 0.025)))
        box("body", (xa, 0.08, zr + 0.3), (xb, 0.26, zf - 0.3), "dark_steel")
        for z in (zr + 0.9, zf - 0.9):
            box("body", (sx * tx - 0.03, R + 0.12, z - 0.04), (sx * tx + 0.03, 2 * R - 0.2, z + 0.04), yellow)
        # Tread plate on the fender beside the platform, a grab rail on the front post
        xa, xb = sorted((sx * (tx - tw / 2), sx * (tx + tw / 2 + 0.02)))
        flat("body", xa, xb, -0.8, cab0 - 0.02, 2 * R + 0.123, A["tread"])
        rod("body", (sx * (px + 0.11), 1.55, cab0 - 0.12), (sx * (px + 0.11), 2.10, cab0 - 0.12), 0.014, "black", 5)
        for y in (1.55, 2.10):
            box("body", (sx * (px + 0.085) - 0.03, y - 0.012, cab0 - 0.132), (sx * (px + 0.085) + 0.03, y + 0.012, cab0 - 0.108), "black")
        # ROPS: rails under the roof, gussets and feet on the posts, lifting lugs
        box("body", (sx * px - 0.05, 3.04, cab1 + 0.26), (sx * px + 0.05, 3.14, cab0 - 0.18), yellow)
        for z, dz in ((cab0 - 0.12, -1), (cab1 + 0.2, 1)):
            sbox("body", (sx * px, 2.78, z + dz * 0.06), (sx * px, 3.06, z + dz * 0.36), 0.02, 0.05, yellow)
            box("body", (sx * px - 0.1, floor, z - 0.1), (sx * px + 0.1, floor + 0.04, z + 0.1), "dark_steel")
            box("body", (sx * (px - 0.1) - 0.04, 3.24, z - 0.02), (sx * (px - 0.1) + 0.04, 3.30, z + 0.02), "dark_steel")
        # Engine doors, hood handles, the lift cylinders' yokes on the guard and their hoses
        xd = sx * 0.5035
        c = A["doors"].corners()
        Q("body", [V(xd, 1.02, hz0 - 0.14), V(xd, 1.02, hz1 + 0.02), V(xd, 1.92, hz1 + 0.02), V(xd, 1.92, hz0 - 0.14)], c if sx > 0 else [c[1], c[0], c[3], c[2]], (sx, 0, 0))
        for z in (hz1 + 0.3, hz0 - 0.3):
            box("bonnet", (sx * 0.3 - 0.06, hy, z - 0.012), (sx * 0.3 + 0.06, hy + 0.035, z + 0.012), "black")
        xa, xb = sorted((sx * 0.56, sx * 0.74))
        box("body", (xa, 1.66, hz0 - 0.16), (xb, 1.94, hz0 - 0.04), yellow)
        cyl("body", (sx * 0.66, 1.80, hz0 - 0.10), 0, 0.03, 0.22, 8, "chrome")
        rod("body", (sx * 0.54, 1.90, hz1 + 0.15), (sx * 0.54, 1.90, hz0 - 0.25), 0.018, "black", 5)
        rod("body", (sx * 0.54, 1.90, hz0 - 0.25), (sx * 0.62, 1.95, hz0 - 0.12), 0.018, "black", 5)
        # Straps round the fuel tank
        box("body", (sx * 0.42 - 0.03, floor, cab1 - 0.004), (sx * 0.42 + 0.03, floor + 0.954, cab1 + 0.504), "dark_steel")
    # Battery box on the left fender, hydraulic tank on the right with its cap, gauge and lines forward
    box("body", (0.74, 0.92, -1.60), (1.26, 1.24, -1.00), yellow)
    box("body", (0.735, 1.165, -1.605), (1.265, 1.18, -0.995), "dark_steel")
    box("body", (1.26, 1.10, -1.34), (1.275, 1.20, -1.26), "black")
    box("body", (-1.26, 0.92, -1.60), (-0.74, 1.46, -0.85), yellow)
    cyl("body", (-1.0, 1.48, -1.2), 1, 0.06, 0.04, 10, "black")
    box("body", (-1.268, 1.05, -1.25), (-1.26, 1.36, -1.21), "chrome")
    c = A["oil"].corners()
    Q("body", [V(-1.262, 1.20, -1.52), V(-1.262, 1.20, -0.93), V(-1.262, 1.31, -0.93), V(-1.262, 1.31, -1.52)], c, (-1, 0, 0))
    for y in (0.96, 1.01):
        rod("body", (-0.73, y, -0.85), (-0.73, y, hz1 + 0.05), 0.018, "black", 5)
        rod("body", (-0.73, y, hz1 + 0.05), (-0.54, 1.90, hz1 + 0.15), 0.018, "black", 5)
    # Hood: the hinge down its middle, the guard's face and cap, the nose plate and belly guard, a pull hook
    rod("bonnet", (0, hy + 0.004, hz1 + 0.05), (0, hy + 0.004, hz0 - 0.2), 0.014, "dark_steel", 5)
    zquad("body", -0.5, 0.5, 1.0, 1.98, hz0 + 0.003, A["guard"], 1)
    box("body", (-0.59, hy + 0.04, hz0 - 0.17), (0.59, hy + 0.085, hz0 + 0.015), yellow)
    sbox("body", (0, 0.40, zf + 0.25), (0, 0.97, hz0 - 0.03), 0.52, 0.03, yellow)
    box("body", (-inner + 0.06, 0.34, zr + 0.2), (inner - 0.06, 0.40, zf + 0.25), "dark_steel")
    box("body", (-0.06, 0.50, zf + 0.34), (0.06, 0.58, zf + 0.50), "dark_steel")
    # Fuel tank: filler cap, its lettering, the back-up alarm; rear lamp under the roof
    cyl("body", (0.5, floor + 0.97, cab1 + 0.26), 1, 0.07, 0.04, 10, "black")
    flat("body", -0.3, 0.3, cab1 + 0.14, cab1 + 0.26, floor + 0.953, A["fuel"])
    box("body", (-0.09, 1.52, cab1 - 0.06), (0.09, 1.64, cab1), "black")
    box("body", (-0.12, 2.96, cab1 - 0.1), (0.12, 3.14, cab1), "black")
    zquad("body", -0.1, 0.1, 2.98, 3.12, cab1 - 0.102, P_LAMP, -1)
    # Rear case cover, the drawbar's jaws and pin
    box("body", (-0.42, 0.50, zr - 0.29), (0.42, 0.96, zr - 0.25), "dark_steel")
    for y in (0.46, 0.62):
        box("body", (-0.15, y, zr - 0.50), (0.15, y + 0.04, zr - 0.30), "dark_steel")
    cyl("body", (0, 0.56, zr - 0.44), 1, 0.03, 0.30, 8, "chrome")
    # Silencer under the stack and its clamps
    cyl("exhaust", (-0.22, hy + 0.24, hz0 - 0.75), 1, 0.09, 0.42, 10, "dark_steel")
    for y in (hy + 0.52, hy + 0.90):
        cyl("exhaust", (-0.22, y, hz0 - 0.75), 1, 0.066, 0.03, 8, "steel")
    # Blade: the worn face, bolted cutting edge and end bits, top rail and end plates, trunnions, the tilt cylinder
    bz, bw, bh = v["blade_z"], v["blade_w"], v["blade_h"]
    prof = [(0.0, 0.14), (0.3, 0.0), (0.7, -0.05), (1.05, 0.03), (bh, 0.22)]
    P = A["blade"]
    for (y0, d0), (y1, d1) in zip(prof, prof[1:]):
        Q("tool", [V(-bw, y0, bz + d0 + 0.003), V(bw, y0, bz + d0 + 0.003), V(bw, y1, bz + d1 + 0.003), V(-bw, y1, bz + d1 + 0.003)],
          [P.uv(0, y0 / bh), P.uv(1, y0 / bh), P.uv(1, y1 / bh), P.uv(0, y1 / bh)], (0, 0, 1))
    zquad("tool", -bw, bw, 0.008, 0.062, bz + 0.183, A["edge"], 1)
    box("tool", (-bw, bh - 0.02, bz + 0.15), (bw, bh + 0.035, bz + 0.235), yellow)
    box("tool", (-bw + 0.05, 0.10, bz - 0.2), (bw - 0.05, 0.30, bz - 0.06), yellow)
    for sx in (1, -1):
        xa, xb = sorted((sx * (bw - 0.3), sx * (bw + 0.02)))
        box("tool", (xa, 0.0, bz + 0.065), (xb, 0.11, bz + 0.20), "steel")
        xa, xb = sorted((sx * bw, sx * (bw + 0.035)))
        box("tool", (xa, 0.11, bz - 0.07), (xb, bh, bz + 0.23), yellow)
        x = sx * (tx + tw / 2 + 0.14)
        cyl("tool", (x, 0.36, bz - 0.14), 0, 0.10, 0.20, 10, "dark_steel")
        cyl("tool", (x, 0.62, 0.1), 0, 0.11, 0.16, 10, "dark_steel")
        box("tool", (sx * 0.66 - 0.06, 0.60, bz - 0.22), (sx * 0.66 + 0.06, 0.80, bz - 0.06), "dark_steel")
    a, b = (tx + tw / 2 + 0.14, 0.5, bz - 0.9), (bw - 0.5, bh - 0.25, bz - 0.14)
    rod("tool", a, tuple(p + (q - p) * 0.6 for p, q in zip(a, b)), 0.07, yellow, 8)


def station_d7g(v, floor, front):
    """The D7G's platform: a sprung vinyl seat between two consoles, dials on a tower, steering clutches, blade and gear levers."""
    A = CT
    x, cushion, z = v["seats"][0]
    vin = A["vinyl"]
    flat("body", -0.385, 0.385, z - 0.4, front - 0.16, floor + 0.003, A["tread"])
    # Seat on its sprung pedestal, armrests, the belt and its buckle
    box("body", (x - 0.2, floor, z - 0.15), (x + 0.2, cushion - 0.22, z + 0.15), "black")
    box("body", (x - 0.16, cushion - 0.22, z - 0.12), (x + 0.16, cushion - 0.14, z + 0.12), "rubber")
    box("body", (x - 0.26, cushion - 0.14, z - 0.24), (x + 0.26, cushion, z + 0.22), vin)
    cyl("body", (x, cushion - 0.07, z + 0.22), 0, 0.07, 0.52, 8, vin)
    sbox("body", (x, cushion - 0.02, z - 0.22), (x, cushion + 0.62, z - 0.36), 0.26, 0.10, vin)
    for sx in (1, -1):
        box("body", (x + sx * 0.3 - 0.045, cushion + 0.16, z - 0.25), (x + sx * 0.3 + 0.045, cushion + 0.20, z + 0.2), "black")
        box("body", (x + sx * 0.3 - 0.04, cushion + 0.20, z - 0.2), (x + sx * 0.3 + 0.04, cushion + 0.235, z + 0.18), vin)
        rod("body", (x + sx * 0.3, cushion - 0.1, z - 0.2), (x + sx * 0.3, cushion + 0.16, z - 0.2), 0.014, "black", 5)
        # The consoles' pads
        xa, xb = sorted((sx * 0.42, sx * 0.64))
        box("body", (xa, floor + 0.5, z - 0.4), (xb, floor + 0.535, z - 0.05), vin)
    Q("belt_worn_0", [V(x - 0.26, cushion + 0.05, z - 0.05), V(x - 0.26, cushion + 0.05, z + 0.02), V(x + 0.26, cushion + 0.05, z + 0.02), V(x + 0.26, cushion + 0.05, z - 0.05)], MAT["black"])
    box("body", (x + 0.262, cushion - 0.04, z - 0.04), (x + 0.285, cushion + 0.04, z + 0.02), "red")
    # The instrument tower: dials, the switch panel, a warning plate
    box("body", (x - 0.32, floor, front - 0.16), (x + 0.32, floor + 0.84, front - 0.02), P_DASH)
    cluster_944(V(x, floor + 0.70, front - 0.182), 12.0, (A["cluster"], A["cluster_lit"]), CLF, 0.22, 0.07, A["horn"])
    wall_z("body", x - 0.2, x + 0.2, floor + 0.38, floor + 0.58, front - 0.162, A["panel"])
    wall_z("body", x - 0.1, x + 0.1, floor + 0.25, floor + 0.33, front - 0.162, A["warn"])
    # Steering clutch levers and the brake pedals
    for sx in (1, -1):
        box("body", (x + sx * 0.1 - 0.035, floor, front - 0.34), (x + sx * 0.1 + 0.035, floor + 0.03, front - 0.26), "rubber")
        rod("body", (x + sx * 0.1, floor, front - 0.3), (x + sx * 0.1, floor + 0.6, front - 0.42), 0.012, "chrome", 5)
        cyl("body", (x + sx * 0.1, floor + 0.64, front - 0.428), 1, 0.02, 0.09, 8, "black")
    py = floor + 0.36
    for name, dx in (("clutch", 0.22), ("brake", -0.22)):
        ANCH["pedal_%s_pivot" % name] = (x + dx, py, front - 0.18)
        box("pedal_" + name, (-0.008, -0.28, -0.008), (0.008, 0, 0.008), "dark_steel")
        box("pedal_" + name, (-0.05, -0.32, -0.02), (0.05, -0.25, -0.005), "rubber")
    ANCH["pedal_throttle_pivot"] = (x - 0.34, floor + 0.02, front - 0.22)
    box("pedal_throttle", (-0.03, 0, -0.012), (0.03, 0.2, 0.0), "rubber")
    ANCH["gear_pivot"] = (x + 0.4, floor + 0.05, z + 0.25)
    ANCH["gear_len"] = 0.5
    ANCH["gear_pattern"] = (0.06, 0.07, 0.0)
    box("gear_lever", (-0.01, 0, -0.01), (0.01, 0.47, 0.01), "chrome")
    box("gear_lever", (-0.028, 0.46, -0.028), (0.028, 0.52, 0.028), "black")
    flat("body", x + 0.39, x + 0.50, z + 0.14, z + 0.36, floor + 0.503, A["gate"])
    ANCH["handbrake_pivot"] = (x - 0.4, floor + 0.3, z + 0.05)
    box("handbrake", (-0.016, -0.012, 0), (0.016, 0.02, 0.3), "hazard")
    # Blade and ripper levers on the right console, the governor lever on the left, an extinguisher on the tank
    for lx, lz, h, mat in ((-0.54, z + 0.36, 0.30, "black"), (-0.45, z + 0.40, 0.22, "black"), (0.56, z + 0.52, 0.20, "red")):
        box("body", (lx - 0.035, floor + 0.5, lz - 0.035), (lx + 0.035, floor + 0.525, lz + 0.035), "rubber")
        rod("body", (lx, floor + 0.5, lz), (lx, floor + 0.5 + h, lz + 0.05), 0.011, "chrome", 5)
        cyl("body", (lx, floor + 0.52 + h, lz + 0.053), 1, 0.022, 0.045, 8, mat)
    cyl("body", (0.5, floor + 1.14, z - 0.66), 1, 0.055, 0.34, 10, "red", cap_mat="black")
    ANCH["kmh_max"] = v.get("kmh_max", 20.0)
    ANCH["rpm_max"] = v.get("rpm_max", 2500.0)


VIEWS_D7G = {
    "front34": ((5.4, 3.3, 7.6), (0, 1.4, 0.6), 36, 0.0),
    "rear34": ((-5.2, 3.5, -6.8), (0, 1.5, -0.2), 36, 0.0),
    "side": ((10.0, 1.8, 0.6), (0, 1.5, 0.6), 34, 0.0),
    "station": ((0.0, 2.85, -1.05), (0.0, 1.8, 0.4), 80, 0.0),
    "dash": ((0.0, 2.35, -0.55), (0.0, 1.75, 0.3), 60, 0.0),
    "seat": ((0.15, 2.95, 0.25), (0, 1.6, -0.8), 74, 0.0),
    "blade_back": ((3.4, 2.4, 0.4), (0.8, 0.8, 2.6), 52, 0.0),
}


VIEWS_240 = {
    "nose": ((1.5, 0.95, 4.1), (0.2, 0.6, 2.3), 30, 0.0),
    "front34": ((3.4, 1.4, 4.4), (0, 0.7, 0.6), 34, 0.0),
    "rear34": ((-2.8, 1.5, -5.4), (0, 0.7, -1.6), 34, 0.0),
    "tail": ((-0.7, 0.95, -4.5), (0, 0.72, -2.5), 30, 0.0),
    "top": ((0.01, 7.0, -0.1), (0, 0.5, -0.1), 30, 0.0),
    "wheel": ((3.3, 0.35, 1.36), (0.72, 0.31, 1.36), 18, 0.0),
    "side_door": ((3.6, 1.0, 0.3), (0.8, 0.8, 0.3), 28, 0.0),
    "under": ((1.6, 0.10, -3.6), (0, 0.2, -1.4), 45, 0.0),
    "dash": ((0.38, 1.10, -0.05), (0.0, 0.72, 0.65), 62, 0.0),
    "cabin_r": ((0.38, 1.10, 0.0), (-1.0, 0.6, 0.05), 70, 0.0),
    "rearseat": ((0.0, 1.12, -0.15), (0.0, 0.6, -1.05), 70, 0.0),
    "door_l": ((-0.15, 0.95, 0.25), (1.0, 0.6, 0.2), 62, 0.0),
    "load": ((0.0, 1.25, -1.15), (0.0, 0.55, -2.2), 70, 0.0),
    "seats": ((0.0, 1.38, -0.5), (0.0, 0.4, -0.2), 75, 0.0),
    "console": ((0.0, 1.25, -0.45), (0.0, 0.4, 0.45), 60, 0.0),
}


FLEET = [
    dict(id="saloon", build=car, rear_doors=True, details=details_190e,
         name="Mercedes-Benz 190 E", name_ru="Mercedes-Benz 190 E",
         tip="2.0 l · 122 PS · rear-wheel drive, 5-speed", tip_ru="2,0 л · 122 л.с. · задний привод, 5 передач",
         W=0.839, sill=0.19, R=0.305, tw=0.185, track=0.718, track_rear=0.709, axles=[1.40, -1.265], taper=0.05, crease=0.56,
         round=0.045, bow=0.07, bow_rear=0.05, rake=0.10, rake_rear=0.05, crown=0.045, deck_crown=0.028, window_trim="chrome",
         belt=[(2.17, 0.78), (0.90, 0.93), (-1.50, 0.93), (-1.60, 0.975), (-2.25, 0.955)],
         roof=[(0.90, 0.93), (0.28, 1.375), (-1.08, 1.365), (-1.60, 0.975)], tumble=0.13,
         pillars=[(-0.12, -0.20)], pillar_mat="black", doors=(0.82, -0.16), seams=(-1.02,), handles=(-0.86,), hatch_z=-1.60, shelf=True, bench=True,
         seats=[(0.37, 0.42, -0.05), (-0.37, 0.42, -0.05), (0.37, 0.44, -0.95), (-0.37, 0.44, -0.95)],
         wheel=("holes15", (190, 194, 200)), fabric=((70, 72, 78), (52, 54, 60, 255), 6, True), kmh_max=220, rpm_max=7000,
         art=art_190e, interior_fn=interior_190e, brake_fn=brake_190e, mirrors_fn=mirrors_190e, polar_wall=True, views=VIEWS_190E,
         spec=dict(mass=1110, idle=800, redline=6200, curve=[[0, 90], [800, 130], [2000, 162], [3500, 178], [4500, 172], [5100, 168.5], [6000, 140], [6500, 100]],
                   ratios=[3.91, 2.17, 1.37, 1.00, 0.78], reverse=4.27, final_drive=3.46, tire=0.300, cd_a=0.63, turn=5.3,
                   drive="rear", share=0.47, tank=55, color=0xA9ADB0, trunk=3, litres=2.0, diesel=False, box=(1.9, 1.6),
                   # Where the shell parts: ahead of the doors, behind the rear doors, the waist, the lining
                   cuts=[1.10, -1.38, 1.10, 1.56])),
    dict(id="estate", build=car, rear_doors=True, details=details_240,
         name="Volvo 240 Estate", name_ru="Volvo 240 универсал",
         tip="2.3 l · 116 PS · rear-wheel drive, 45-slot load bay", tip_ru="2,3 л · 116 л.с. · задний привод, багажник на 45 ячеек",
         W=0.855, sill=0.20, R=0.315, tw=0.185, track=0.71, track_rear=0.675, axles=[1.36, -1.28], taper=0.04, taper_len=0.16, crease=0.60, crown=0.03,
         round=0.03, bow=0.035, bow_rear=0.025, rake=0.03, deck_crown=0.022,
         belt=[(2.29, 0.84), (0.95, 0.93), (-2.495, 0.93)],
         roof=[(0.95, 0.93), (0.45, 1.44), (-2.28, 1.44), (-2.47, 0.93)], tumble=0.10,
         pillars=[(-0.04, -0.12), (-0.98, -1.07)], doors=(0.88, -0.08), seams=(-1.03,), handles=(-0.87,), hatch_z=-2.28, hatch_cap=True, load_floor=True, bench=True,
         seats=[(0.38, 0.43, 0.0), (-0.38, 0.43, 0.0), (0.38, 0.45, -0.90), (-0.38, 0.45, -0.90)], cab_wall=False,
         art=art_240, interior_fn=interior_240, mirrors_fn=mirrors_190e, brake_fn=brake_240, polar_wall=True, views=VIEWS_240, kmh_max=200, rpm_max=7000,
         spec=dict(mass=1370, idle=850, redline=6000, curve=[[0, 100], [850, 150], [2000, 178], [2750, 185], [4000, 175], [5400, 150.3], [6000, 125], [6500, 90]],
                   ratios=[4.03, 2.16, 1.37, 1.00, 0.82], reverse=3.68, final_drive=3.73, tire=0.307, cd_a=0.88, turn=4.9,
                   drive="rear", share=0.48, tank=60, color=0x24375E, trunk=5, litres=2.3, diesel=False, tough=1.25, box=(1.9, 1.7),
                   cuts=[1.16, -1.42, 1.10, 1.62])),
    dict(id="coupe", build=car, details=details_944,
         name="Porsche 944 S2", name_ru="Porsche 944 S2",
         tip="3.0 l · 211 PS · rear transaxle, pop-up headlamps", tip_ru="3,0 л · 211 л.с. · трансэксл, подъёмные фары",
         W=0.8675, sill=0.16, R=0.316, tw=0.215, track=0.738, track_rear=0.725, axles=[1.27, -1.13], taper=0.06, taper_len=0.40, crease=0.50, nose_lift=0.03,
         round=0.07, bow=0.16, bow_rear=0.09, rake_rear=0.04, bow_len=0.85, crown=0.05, deck_crown=0.04, dish=0.3,
         belt=[(2.12, 0.56), (1.30, 0.73), (0.55, 0.86), (-0.90, 0.92), (-1.82, 0.93), (-2.11, 0.87)],
         roof=[(0.55, 0.86), (-0.05, 1.25), (-0.70, 1.24), (-1.82, 0.93)], tumble=0.17,
         doors=(0.48, -0.62), hatch_z=-0.70, quarter_glass=True, handle_mat="black",
         seats=[(0.37, 0.33, -0.42), (-0.37, 0.33, -0.42)],
         art=art_944, interior_fn=interior_944, mirrors_fn=mirrors_944, brake_fn=brake_944, polar_wall=True, kmh_max=260, rpm_max=7000,
         views=VIEWS_944,
         spec=dict(mass=1310, idle=840, redline=6500, curve=[[0, 140], [840, 200], [2000, 245], [3000, 268], [4100, 280], [5000, 272], [5800, 255.2], [6500, 215], [7000, 150]],
                   ratios=[3.500, 2.059, 1.400, 1.034, 0.829], reverse=3.500, final_drive=3.875, tire=0.316, cd_a=0.62, turn=5.15,
                   drive="rear", share=0.51, tank=80, color=0xE9E7E1, trunk=2, litres=3.0, diesel=False, box=(1.9, 1.45),
                   # Where the shell parts: behind the bonnet, behind the doors, the waist under the glass, the lining
                   cuts=[0.62, -0.80, 1.00, 1.38])),
    dict(id="pickup", build=car, details=details_ram,
         name="Dodge Ram 1500", name_ru="Dodge Ram 1500",
         tip="5.9 l V8 · 245 hp · four-wheel drive, open load bed", tip_ru="5,9 л V8 · 245 л.с. · полный привод, открытый кузов",
         W=0.975, sill=0.42, R=0.387, tw=0.245, track=0.865, track_rear=0.86, axles=[1.55, -1.47], taper=0.02, taper_len=0.22, crease=0.80,
         arch_gap=0.08, front_diff=True, round=0.03, bow=0.03, rake=0.03, deck_crown=0.02, crown=0.03,
         belt=[(2.45, 1.04), (1.55, 1.10), (1.02, 1.19), (0.86, 1.27), (-2.52, 1.27)],
         roof=[(0.98, 1.22), (0.54, 1.885), (-0.45, 1.885), (-0.52, 1.27)], tumble=0.07,
         doors=(0.86, -0.14), pillars=[(-0.14, -0.52)], bed=(-0.58, -2.52), bed_floor=0.78, hatch_cap=True, handle_mat="chrome",
         seats=[(0.45, 0.80, -0.05), (-0.45, 0.80, -0.05)], floor=0.55, lever_len=0.30, steer_tilt=24.0,
         rim_r=0.215, dish=0.28, polar_wall=True, art=art_ram, interior_fn=interior_ram, mirrors_fn=mirrors_ram, brake_fn=brake_ram, views=VIEWS_RAM,
         kmh_max=200, rpm_max=6000,
         spec=dict(mass=2140, idle=650, redline=5000, curve=[[0, 200], [650, 330], [1200, 405], [2000, 440], [3200, 454], [4000, 436], [4600, 372], [5000, 312], [5250, 150]],
                   ratios=[4.02, 2.32, 1.40, 1.00, 0.73], reverse=3.55, final_drive=3.55, tire=0.387, cd_a=1.45, turn=6.2,
                   drive="all", share=1.0, tank=98, color=0xB21E23, trunk=4, litres=5.9, diesel=False, tough=1.35, offroad=0.6, box=(2.2, 2.25),
                   # Where the shell parts: the bonnet, the cab's back wall (the bed goes), the waist, the lining
                   cuts=[1.22, -0.85, 1.45, 2.12])),
    dict(id="crew_pickup", build=car, rear_doors=True, details=details_defender,
         name="Land Rover Defender 130", name_ru="Land Rover Defender 130",
         tip="2.5 l turbodiesel · 107 PS · permanent four-wheel drive", tip_ru="2,5 л турбодизель · 107 л.с. · постоянный полный привод",
         W=0.875, sill=0.52, R=0.40, tw=0.20, track=0.743, axles=[1.75, -1.476], taper=0.015, taper_len=0.1, crease=0.80, tuck=0.015, shoulder=0.02,
         nose_lift=0.0, tail_lift=0.0, crown=0.015, deck_crown=0.0, arch_gap=0.09, front_diff=True, round=0.015,
         belt=[(2.41, 1.00), (1.02, 1.10), (-1.0, 1.10), (-1.05, 1.24), (-2.72, 1.24)],
         roof=[(1.02, 1.10), (0.88, 1.95), (-0.92, 1.97), (-0.98, 1.10)], tumble=0.07, roof_mat="limestone", glass_top=0.82,
         pillars=[(0.10, 0.0), (-0.80, -0.92)], doors=(0.92, 0.05), seams=(-0.80,), handles=(-0.66,), handle_mat="black",
         bed=(-1.05, -2.72), bed_floor=0.92, hatch_cap=True, floor=0.70, floor_mat="rubber", tread=P_TREAD_MUD,
         seats=[(0.42, 0.86, 0.07), (-0.42, 0.86, 0.07), (0.42, 0.88, -0.50), (-0.42, 0.88, -0.50)], bench=True, lever_len=0.36, wheel_spokes=2, steer_tilt=30.0,
         art=art_defender, interior_fn=interior_defender, brake_fn=brake_defender, polar_wall=True, views=VIEWS_DEFENDER, kmh_max=160, rpm_max=5000,
         mirror_arm=0.08, mirror_mat="paint", mirror_h=0.16, mirror_w=0.11, mirror_up=0.10,
         spec=dict(mass=2090, idle=750, redline=4300, curve=[[0, 120], [750, 180], [1200, 225], [1800, 255], [2500, 245], [3200, 222], [3900, 196], [4300, 150], [4700, 80]],
                   ratios=[3.692, 2.132, 1.397, 1.000, 0.770], reverse=3.429, final_drive=4.99, tire=0.395, cd_a=1.75, turn=7.55,
                   drive="all", share=1.0, tank=75, color=0x2F4A37, trunk=4, litres=2.5, diesel=True, tough=1.4, offroad=0.7, box=(2.0, 2.35),
                   cuts=[1.26, -1.36, 1.35, 2.2])),
    dict(id="box_truck", build=box_truck,
         name="Mercedes-Benz 814", name_ru="Mercedes-Benz 814",
         tip="4.0 l turbodiesel · 136 PS · 7.5 t box lorry, 54 slots", tip_ru="4,0 л турбодизель · 136 л.с. · фургон 7,5 т, 54 ячейки",
         W=1.13, sill=0.55, R=0.385, tw=0.215, track=0.93, track_rear=0.99, axles=[0.35, -3.35], twin=True, bonnet=False, crease=0.95,
         belt=[(1.61, 1.45), (-0.35, 1.45)], nose_lift=0.0, tail_lift=0.0, taper=0.05, taper_len=0.14, arch_gap=0.10, round=0.035, bow=0.05, bow_len=0.5,
         roof=[(1.58, 1.45), (1.36, 2.50), (-0.25, 2.52), (-0.33, 1.45)], tumble=0.05, crown=0.03,
         doors=(1.22, 0.10), frame=1.02, tail=-5.05, box_w=1.20, box_top=3.25, steer_tilt=40.0, wheel_rim=0.22, wheel_spokes=2, handle_mat="black",
         seats=[(0.60, 1.10, 0.60), (-0.60, 1.10, 0.60)], floor=0.84, mirror_h=0.32, mirror_w=0.16, mirror_arm=0.14, mirror_up=0.25, lever_len=0.40, tunnel=0.25,
         dish=0.10, art=art_814, interior_fn=interior_814, brake_fn=brake_814, polar_wall=True, views=VIEWS_814, kmh_max=125, rpm_max=3000,
         spec=dict(mass=4300, idle=650, redline=2800, curve=[[0, 200], [650, 300], [1000, 370], [1400, 402], [1600, 402], [2100, 385], [2600, 367.3], [2800, 300], [3050, 100]],
                   ratios=[5.72, 2.94, 1.61, 1.00, 0.76], reverse=5.24, final_drive=4.78, tire=0.37, cd_a=5.6, turn=7.0,
                   drive="rear", share=0.50, tank=125, color=0xE6E3DA, trunk=6, litres=4.0, diesel=True, tough=2.2, box=(2.5, 3.0),
                   # Where the shell parts: the cab's nose, the cab's back wall (the box and frame go), the waist, the lining
                   cuts=[1.62, -0.55, 1.75, 2.95])),
    dict(id="dump_truck", build=dump_truck,
         name="KrAZ-256B", name_ru="КрАЗ-256Б",
         tip="14.9 l V8 diesel · 240 hp · 6x4, 12 t rock body", tip_ru="14,9 л V8 дизель · 240 л.с. · 6x4, самосвал на 12 т",
         W=1.15, sill=1.0, R=0.56, tw=0.30, track=0.975, track_rear=0.96, axles=[1.75, -2.33, -3.73], twin=True, arch_axles=[], crease=1.4,
         wprof=[(2.62, 0.50), (1.02, 0.56), (0.97, 1.15), (-0.55, 1.15)], taper=0.03, taper_len=0.1, nose_lift=0.0, tail_lift=0.0, tuck=0.02,
         round=0.06, deck_crown=0.075,
         belt=[(2.62, 1.74), (0.95, 1.86), (-0.55, 1.86)],
         roof=[(0.95, 1.86), (0.80, 2.60), (-0.48, 2.62), (-0.55, 1.86)], tumble=0.06, crown=0.04, bonnet_z=0.97,
         doors=(0.85, -0.42), frame=1.22, tail=-5.35, box_w=1.22, box_top=2.10, steer_tilt=36.0, wheel_rim=0.24, wheel_spokes=3, handle_mat="black",
         seats=[(0.55, 1.50, 0.0), (-0.55, 1.50, 0.0)], floor=1.22, mirror_h=0.30, mirror_w=0.15, mirror_arm=0.16, mirror_up=0.2, lever_len=0.45, tunnel=0.2, headrests=False,
         dish=0.25, rim_r=0.56 * 0.6, kmh_max=100, rpm_max=3000, floor_mat="rubber",
         art=art_kraz, interior_fn=interior_kraz, brake_fn=brake_kraz, extras=details_kraz, polar_wall=True, views=VIEWS_KRAZ,
         spec=dict(mass=11000, idle=550, redline=2275, curve=[[0, 450], [550, 650], [1000, 830], [1500, 883], [1800, 850], [2100, 802.6], [2275, 600], [2450, 150]],
                   ratios=[5.26, 2.90, 1.52, 1.00, 0.664], reverse=5.48, final_drive=10.10, tire=0.535, cd_a=6.6, turn=13.0,
                   drive="rear", share=0.62, tank=165, color=0xD86A1C, trunk=6, litres=14.86, diesel=True, tough=4.0, offroad=0.35, tool="tipper", rear_axle=-3.03, box=(2.7, 3.1),
                   # The bonnet and wings, the tail of the frame behind the bogie (the tipper stays), the waist, the lining
                   cuts=[1.22, -5.2, 2.25, 3.05])),
    dict(id="bulldozer", build=bulldozer,
         art=art_d7g, interior_fn=station_d7g, extras=details_d7g, views=VIEWS_D7G,
         name="Caterpillar D7G", name_ru="Caterpillar D7G",
         tip="10.5 l diesel · 200 hp · 20 t crawler, lower the blade to cut earth", tip_ru="10,5 л дизель · 200 л.с. · 20 т, опустите отвал, чтобы срезать грунт",
         W=1.25, sill=0.40, R=0.40, tw=0.51, track=0.99, axles=[1.36, -1.36], blade_w=1.84, blade_h=1.27, blade_z=2.86,
         seats=[(0.0, 1.62, -0.75)], kmh_max=20, rpm_max=2500,
         spec=dict(mass=20500, idle=700, redline=2200, curve=[[0, 500], [700, 760], [1000, 880], [1300, 925], [1700, 820], [2000, 711.4], [2200, 450], [2350, 100]],
                   ratios=[4.075, 2.325, 1.50], reverse=3.35, final_drive=20.0, tire=0.40, cd_a=7.0, turn=3.0,
                   drive="all", share=1.0, tank=435, color=0xE5A812, trunk=1, litres=10.5, diesel=True, tough=7.0, offroad=0.95, tool="blade", tracked=True,
                   nose=2.45, half_width=1.84, box=(2.7, 3.6),
                   # The engine hood, a strip of tail, the canopy; the hull itself does not tear
                   cuts=[0.80, -1.85, 2.60, 3.55])),
]

# The newest vehicles live in their own module
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_newvehicles
FLEET += gen_newvehicles.fleet(sys.modules[__name__])


def prepare(v):
    """Turns the shorthand in a FLEET entry into textures."""
    if v.get("art"):
        v["art"](v)
    if isinstance(v.get("wheel"), tuple):
        v["wheel"] = wheel_face(*v["wheel"])
    if v.get("twin") and v["id"] == "box_truck" and "wheel_rear" not in v:
        v["wheel_rear"] = wheel_face("steel", (200, 202, 204), 8)
    if isinstance(v.get("fabric"), tuple):
        base, stripe, period, check = v["fabric"]
        v["fabric"] = cloth(base, stripe, period, check=check)


def bounds(names):
    pts = [p for n in names for quad in parts.get(n, []) for p in quad[0]]
    if not pts:
        return None
    a = np.array(pts)
    return a.min(0), a.max(0)


def split_quad(quad, c):
    """A quad cut across at z = c into the piece below and the piece above; None if the cut does not leave two quads."""
    p, uv, n = quad
    for k in range(4):
        a, b, d, e = k, (k + 1) % 4, (k + 2) % 4, (k + 3) % 4
        # The cut must cross the edges a-b and d-e
        if (p[a][2] - c) * (p[b][2] - c) < 0 and (p[d][2] - c) * (p[e][2] - c) < 0 and (p[a][2] - c) * (p[e][2] - c) > 0:
            t0 = (c - p[a][2]) / (p[b][2] - p[a][2])
            t1 = (c - p[e][2]) / (p[d][2] - p[e][2])
            m0, m1 = p[a] + (p[b] - p[a]) * t0, p[e] + (p[d] - p[e]) * t1
            u0 = tuple(uv[a][i] + (uv[b][i] - uv[a][i]) * t0 for i in range(2))
            u1 = tuple(uv[e][i] + (uv[d][i] - uv[e][i]) * t1 for i in range(2))
            one = ([p[a], m0, m1, p[e]], [uv[a], u0, u1, uv[e]], n)
            two = ([m0, p[b], p[d], m1], [u0, uv[b], uv[d], u1], n)
            return (one, two) if p[a][2] < c else (two, one)
    return None


def split_rear_doors(v):
    """
    The back doors of a four-door car as parts of their own (door_rl, door_rr): whatever of the shell, its trim and
    its glass lies within them, as deep and as tall as the front doors, cut at the shut lines.
    """
    if not v.get("rear_doors"):
        return
    z_front, z_back = v["doors"][1], v["seams"][0]
    eps = 1e-4
    for sx, front, name in ((1, "door_l", "door_rl"), (-1, "door_r", "door_rr")):
        b = bounds((front, front + "_paint", front + "_glass"))
        inner = b[0][0] if sx > 0 else -b[1][0]
        y_lo, y_hi = b[0][1], b[1][1]
        for src, dst in (("body", name), ("body_paint", name + "_paint"), ("glass", name + "_glass")):
            todo, keep = list(parts.get(src, [])), []
            while todo:
                quad = todo.pop()
                p = quad[0]
                zs = [q[2] for q in p]
                if not all(sx * q[0] >= inner - eps and y_lo - eps <= q[1] <= y_hi + eps for q in p) or max(zs) <= z_back + eps or min(zs) >= z_front - eps:
                    keep.append(quad)
                elif min(zs) >= z_back - eps and max(zs) <= z_front + eps:
                    parts[dst].append(quad)
                else:
                    cut = split_quad(quad, z_back if min(zs) < z_back - eps else z_front)
                    if cut:
                        todo += cut
                    else:
                        keep.append(quad)
            parts[src][:] = keep[::-1]


def finish_anchors(v):
    split_rear_doors(v)
    for pn in ("bonnet", "bumper_front", "bumper_rear", "door_l", "door_r", "door_rl", "door_rr", "hatch"):
        b = bounds((pn, pn + "_paint", pn + "_glass"))
        if b:
            ANCH[pn + "_center"] = tuple((b[0] + b[1]) / 2)
    for pn in ("mirror_l", "mirror_r", "exhaust"):
        b = bounds((pn,))
        if b:
            ANCH[pn + "_center"] = tuple((b[0] + b[1]) / 2)
    b = bounds(("bonnet_paint",))
    if b:
        ANCH["bonnet_hinge"] = (0.0, b[1][1], b[0][2])
    b = bounds(("hatch_paint", "hatch"))
    if b:
        # A boot lid or tailgate swings up from its front edge, a pickup's drop tailgate hangs on
        ANCH["hatch_hinge"] = (0.0, b[1][1], b[1][2])
    for pn, sx in (("door_l", 1), ("door_r", -1), ("door_rl", 1), ("door_rr", -1)):
        b = bounds((pn + "_paint",))
        if b:
            ANCH[pn + "_hinge"] = (sx * max(abs(b[0][0]), abs(b[1][0])), (b[0][1] + b[1][1]) / 2, b[1][2])
    if v.get("roof"):
        ANCH["pane_split"] = (v["roof"][1][0] + v["roof"][2][0]) / 2
    body = bounds(("body_paint", "bumper_front", "bumper_rear", "body"))
    ANCH["crumple"] = (v.get("crumple_front", v["axles"][0] - 0.55), v.get("crumple_rear", v["axles"][1] + 0.1), ip(0, v["belt"]) + 0.02 if v.get("belt") else 1.6)
    # No indicators in the bumper to go dark with it
    ANCH["bumper_lamp_z"] = 99.0
    return body


def export(v):
    out = {"scale": S, "texture": "fleet", "parts": {}, "anchors": {}}
    for name, quads in parts.items():
        flat = []
        for p, uv, n in quads:
            for vert, t in zip(p, uv):
                flat += [round(float(c) * S, 4) for c in vert] + [round(float(t[0]), 5), round(float(t[1]), 5)]
            flat += [round(float(c), 3) for c in n]
        if flat:
            out["parts"][name] = flat
    unscaled = {"steering_tilt", "dial_tilt", "wiper_tilt", "tool_rest", "tool_active", "pod_angle", "kmh_max", "rpm_max"}
    for k, val in ANCH.items():
        if k in unscaled:
            out["anchors"][k] = val
        elif isinstance(val, list):
            out["anchors"][k] = [[round(float(c) * S, 4) for c in p] for p in val]
        elif isinstance(val, (tuple, np.ndarray)):
            out["anchors"][k] = [round(float(c) * S, 4) for c in val]
        else:
            out["anchors"][k] = round(float(val) * S, 4)
    os.makedirs(os.path.join(ASSETS, "models/entity"), exist_ok=True)
    with open(os.path.join(ASSETS, "models/entity/%s.json" % v["id"]), "w") as f:
        json.dump(out, f, separators=(",", ":"))
    return out


# The Golf steers 1.54 times tighter than its real turning circle, scaled; the fleet is given the same help
STEER_HELP = S / 1.54


def spec_of(v, mesh, body):
    """What the entity needs to know of a vehicle, in world units."""
    s = dict(v["spec"])
    if v.get("rear_doors"):
        s["rear_doors"] = True
    a = mesh["anchors"]
    seats = [[round(x * S, 3), round(c * S - 0.13, 3), round(z * S, 3)] for x, c, z in v["seats"]]
    nose = s.pop("nose", float(body[1][2])) * S
    tail = float(body[0][2]) * S
    half = s.pop("half_width", float(max(abs(body[0][0]), body[1][0]))) * S
    width, height = s.pop("box")
    roof = max(p[1] for p in v["roof"]) if v.get("roof") else 3.24
    rear = s.pop("rear_axle", v["axles"][1])
    wheelbase = (v["axles"][0] - rear) * S
    steer = math.degrees(math.atan(wheelbase / (s["turn"] * STEER_HELP)))
    diesel = s["diesel"]
    return {
        "id": v["id"], "width": width, "height": height,
        "mass": s["mass"], "idle": s["idle"], "redline": s["redline"], "curve": s["curve"],
        "ratios": s["ratios"], "reverse": s["reverse"], "final_drive": s["final_drive"],
        # Drag force per (m/s)^2: half the air density times the drag area
        "tire": s["tire"], "drag": round(0.6 * s["cd_a"], 3), "steer": round(min(42.0, steer), 1), "drive": s["drive"], "share": s["share"],
        "fuel_idle": round(s["litres"] / 1.8 * (0.55 if diesel else 1.0), 2), "fuel_power": 0.68 if diesel else 1.0,
        "tank": s["tank"], "color": s["color"], "trunk_rows": s["trunk"], "tough": s.get("tough", 1.0), "offroad": s.get("offroad", 0.0),
        "tool": s.get("tool", "none"), "tracked": bool(s.get("tracked", False)),
        "front_axle": round(v["axles"][0] * S, 3), "rear_axle": round(rear * S, 3), "track": round(v["track"] * S, 3),
        "wheel_radius": round(v["R"] * S, 4), "seats": seats, "exhaust": a["exhaust"],
        "nose": round(nose, 3), "tail": round(tail, 3), "half_width": round(half, 3),
        "roll_pivot": round(roof * S * 0.52, 3), "headroom": round((roof - 0.05) * S, 3), "door_x": round(half + 0.75, 3),
        # Where along the car its back doors are, if it has any
        **({"rear_door": round(a["door_rl_center"][2], 3)} if "door_rl_center" in a else {}),
        # A shell that tears into sections (see VehicleSpec.tears)
        **({"cuts": s["cuts"]} if "cuts" in s else {}),
        # Class-specific switches the vehicle's own entry names (passenger_doors, loose_grip, anti_lag, bike)
        **s.get("extra", {}),
    }


# ---------------------------------------------------------------- preview --
def _look(eye, target):
    f = np.array(target, float) - np.array(eye, float)
    f /= np.linalg.norm(f)
    r = np.cross(f, (0, 1, 0))
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return r, u, f


def _instances(mesh, steer=0.0, tool=None, pods=0.0):
    """(part, 4x4 matrix) for a parked vehicle."""
    eye = np.eye(4)
    a = mesh["anchors"]
    inst = [(n, eye) for n in mesh["parts"] if n.endswith("_paint") and not n.startswith("tool") and not n.startswith("pod")]
    inst += [(n, eye) for n in ("body", "bonnet", "bumper_front", "bumper_rear", "door_l", "door_r", "door_rl", "door_rr", "hatch", "mirror_l", "mirror_r", "exhaust") if n in mesh["parts"]]

    def T(x, y, z):
        m = np.eye(4)
        m[:3, 3] = (x, y, z)
        return m

    def RX(deg):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        m = np.eye(4)
        m[1, 1], m[1, 2], m[2, 1], m[2, 2] = c, -s, s, c
        return m

    def RY(deg):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        m = np.eye(4)
        m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
        return m

    def RZ(deg):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        m = np.eye(4)
        m[0, 0], m[0, 1], m[1, 0], m[1, 1] = c, -s, s, c
        return m

    if "wheel" in mesh["parts"]:
        for i, w in enumerate(a["wheels"]):
            m = T(*w)
            if i < 2:
                m = m @ RY(steer)
            if w[0] < 0:
                m = m @ RY(180)
            inst.append(("wheel_rear" if i >= 2 and "wheel_rear" in mesh["parts"] else "wheel", m))
    if "track" in a:
        x, y, zf, zr, r = a["track"]
        pitch = a["track_pitch"]
        d = zf - zr
        loop = 2 * d + 2 * math.pi * r
        n = round(loop / pitch)
        for sx in (1, -1):
            for i in range(n):
                s = i * loop / n
                if s < d:
                    py, pz, ang = y - r, zf - s, 0.0
                elif s < d + math.pi * r:
                    t = (s - d) / r
                    py, pz, ang = y - r * math.cos(t), zr - r * math.sin(t), math.degrees(t)
                elif s < 2 * d + math.pi * r:
                    py, pz, ang = y + r, zr + (s - d - math.pi * r), 180.0
                else:
                    t = (s - 2 * d - math.pi * r) / r
                    py, pz, ang = y + r * math.cos(t), zf + r * math.sin(t), 180.0 + math.degrees(t)
                inst.append(("track_pad", T(sx * x, py, pz) @ RX(ang)))
    if "tool" in mesh["parts"]:
        p = a["tool_pivot"]
        deg = a["tool_rest"] if tool is None else tool
        m = T(*p) @ RX(-deg) @ T(-p[0], -p[1], -p[2])
        inst += [("tool", m)] + ([("tool_paint", m)] if "tool_paint" in mesh["parts"] else [])
    if "pod" in mesh["parts"]:
        p = a["pod_hinge"]
        m = T(*p) @ RX(-a["pod_angle"] * pods) @ T(-p[0], -p[1], -p[2])
        inst += [("pod_paint", m), ("pod", m)]
    if "steering" in mesh["parts"]:
        inst.append(("steering", T(*a["steering"]) @ RX(a["steering_tilt"])))
    if "needle_speed" in mesh["parts"]:
        for key, deg in (("speed", -135), ("rpm", -100), ("fuel", 10), ("temp", -20)):
            inst.append(("needle_" + key, T(*a["dial_" + key]) @ RX(a["dial_tilt"]) @ RZ(deg)))
        inst.append(("gear_lever", T(*a["gear_pivot"])))
        inst.append(("handbrake", T(*a["handbrake_pivot"]) @ RX(-12)))
        for k in ("clutch", "brake", "throttle"):
            inst.append(("pedal_" + k, T(*a["pedal_%s_pivot" % k])))
    if "wiper" in mesh["parts"]:
        for w in a["wipers"]:
            inst.append(("wiper", T(*w) @ RX(a["wiper_tilt"]) @ RZ(86)))
    inst += [(n, eye) for n in ("glass", "door_l_glass", "door_r_glass", "door_rl_glass", "door_rr_glass", "hatch_glass", "mirror_l_glass", "mirror_r_glass", "mirror_in_glass") if n in mesh["parts"]]
    return inst


def render(mesh, eye, target, tint, W=720, H=440, fov=32, bg=(150, 176, 204), tool=None, pods=0.0, alpha_bg=False):
    """A small z-buffered software render, good enough to judge shapes and to cut item icons from."""
    T = np.asarray(tex, float) / 255.0
    Pm = np.asarray(pnt, float) / 255.0
    r, u, f = _look(eye, target)
    color = np.zeros((H, W, 4))
    color[..., :3] = np.array(bg) / 255.0
    color[..., 3] = 0.0 if alpha_bg else 1.0
    depth = np.full((H, W), np.inf)
    scale = (H / 2) / math.tan(math.radians(fov) / 2)
    sun = np.array((0.35, 0.8, 0.45))
    sun /= np.linalg.norm(sun)
    tint = np.array([(tint >> 16 & 255), (tint >> 8 & 255), tint & 255]) / 255.0
    for name, m in _instances(mesh, tool=tool, pods=pods):
        data = np.array(mesh["parts"][name]).reshape(-1, 23)
        glass = name.endswith("glass") and "mirror" not in name
        is_paint = name.endswith("_paint")
        for q in data:
            vs = q[:20].reshape(4, 5)
            pos = (m[:3, :3] @ vs[:, :3].T).T + m[:3, 3]
            nrm = m[:3, :3] @ q[20:23]
            rel = pos - np.array(eye)
            cam = np.stack([rel @ r, rel @ u, rel @ f], 1)
            if (cam[:, 2] < 0.1).any():
                continue
            sx = W / 2 + cam[:, 0] / cam[:, 2] * scale
            sy = H / 2 - cam[:, 1] / cam[:, 2] * scale
            shade = 0.5 + 0.5 * abs(float(nrm @ sun)) if not is_paint else 0.45 + 0.55 * max(0.0, float(nrm @ sun)) + 0.12 * max(0.0, -float(nrm @ sun))
            for tri in ((0, 1, 2), (0, 2, 3)):
                x0, x1 = int(max(0, math.floor(sx[list(tri)].min()))), int(min(W - 1, math.ceil(sx[list(tri)].max())))
                y0, y1 = int(max(0, math.floor(sy[list(tri)].min()))), int(min(H - 1, math.ceil(sy[list(tri)].max())))
                if x1 < x0 or y1 < y0:
                    continue
                a, b, c = tri
                den = (sy[b] - sy[c]) * (sx[a] - sx[c]) + (sx[c] - sx[b]) * (sy[a] - sy[c])
                if abs(den) < 1e-9:
                    continue
                gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
                wa = ((sy[b] - sy[c]) * (gx - sx[c]) + (sx[c] - sx[b]) * (gy - sy[c])) / den
                wb = ((sy[c] - sy[a]) * (gx - sx[c]) + (sx[a] - sx[c]) * (gy - sy[c])) / den
                wc = 1 - wa - wb
                inside = (wa >= 0) & (wb >= 0) & (wc >= 0)
                z = wa * cam[a, 2] + wb * cam[b, 2] + wc * cam[c, 2]
                sub_d = depth[y0:y1 + 1, x0:x1 + 1]
                ok = inside & (z < sub_d)
                if not ok.any():
                    continue
                uu = np.clip(((wa * vs[a, 3] + wb * vs[b, 3] + wc * vs[c, 3]) * ATLAS).astype(int), 0, ATLAS - 1)
                vv = np.clip(((wa * vs[a, 4] + wb * vs[b, 4] + wc * vs[c, 4]) * ATLAS_H).astype(int), 0, ATLAS_H - 1)
                if is_paint:
                    texel = Pm[vv, uu].copy()
                    texel[..., :3] *= tint
                else:
                    texel = T[vv, uu]
                sub_c = color[y0:y1 + 1, x0:x1 + 1]
                if glass:
                    mix = 0.55
                    sub_c[ok, :3] = sub_c[ok, :3] * (1 - mix) + np.array((0.18, 0.24, 0.28)) * mix
                    sub_c[ok, 3] = 1.0
                else:
                    ok &= texel[..., 3] > 0.1
                    sub_c[ok, :3] = texel[ok, :3] * shade
                    sub_c[ok, 3] = 1.0
                    sub_d[ok] = z[ok]
    return Image.fromarray((np.clip(color, 0, 1) * 255).astype(np.uint8), "RGBA")


def previews(v, mesh, spec):
    h = spec["height"]
    L = max(spec["nose"] - spec["tail"], 2.2 * h)
    mid = (spec["nose"] + spec["tail"]) / 2
    views = {
        "front": ((L * 0.75, h * 1.0 + 0.6, mid + L * 1.05), (0, h * 0.42, mid)),
        "rear": ((-L * 0.8, h * 1.1 + 0.8, mid - L * 1.0), (0, h * 0.42, mid)),
        "side": ((L * 1.55, h * 0.5, mid), (0, h * 0.45, mid)),
    }
    os.makedirs(OUT, exist_ok=True)
    wanted = [a[8:].split(",") for a in sys.argv if a.startswith("--views=")]
    extra = v.get("views", {})
    if wanted:
        # Named close-ups of a vehicle's own views (metres, not exported units) instead of the standard four
        for name in wanted[0]:
            eye, target, fov, pods = extra[name]
            render(mesh, tuple(c * S for c in eye), tuple(c * S for c in target), spec["color"], fov=fov, pods=pods).convert("RGB").save(os.path.join(OUT, "fleet_%s_%s.png" % (v["id"], name)))
        return
    for name, (eye, target) in views.items():
        tool = None if name != "rear" or "tool_active" not in mesh["anchors"] else mesh["anchors"]["tool_active"]
        render(mesh, eye, target, spec["color"], tool=tool, pods=1.0 if name == "front" else 0.0).convert("RGB").save(os.path.join(OUT, "fleet_%s_%s.png" % (v["id"], name)))
    x, c, z = v["seats"][0]
    render(mesh, (x * S, (c + 0.72) * S, (z - 0.05) * S), (x * S * 0.6, (c + 0.55) * S, (z + 2.0) * S), spec["color"], fov=70).convert("RGB").save(
        os.path.join(OUT, "fleet_%s_cockpit.png" % v["id"]))


def icon(v, mesh, spec):
    L = spec["nose"] - spec["tail"]
    mid = (spec["nose"] + spec["tail"]) / 2
    h = spec["height"]
    img = render(mesh, (L * 1.5, h * 0.9 + L * 0.35, mid + L * 1.35), (0, h * 0.38, mid), spec["color"], W=384, H=384, fov=24, alpha_bg=True)
    box_ = img.getbbox()
    if box_:
        img = img.crop(box_)
    side = max(img.size)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(img, ((side - img.size[0]) // 2, (side - img.size[1]) // 2))
    canvas = canvas.resize((60, 60), Image.LANCZOS)
    out = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    out.paste(canvas, (2, 2))
    a = np.asarray(out).copy()
    a[..., 3] = np.where(a[..., 3] > 110, 255, 0)
    Image.fromarray(a, "RGBA").save(os.path.join(ASSETS, "textures/item/%s.png" % v["id"]))


RECIPES = {
    "saloon": (["IGI", "BPB", "LRL"], {"I": "iron_ingot", "G": "glass", "B": "iron_block", "P": "piston", "L": "leather", "R": "redstone_block"}),
    "estate": (["IGG", "BPB", "LRC"], {"I": "iron_ingot", "G": "glass", "B": "iron_block", "P": "piston", "L": "leather", "R": "redstone_block", "C": "chest"}),
    "coupe": (["IGI", "BPB", "DRD"], {"I": "iron_ingot", "G": "glass_pane", "B": "iron_block", "P": "piston", "D": "diamond", "R": "redstone_block"}),
    "pickup": (["IG ", "BPC", "LRL"], {"I": "iron_ingot", "G": "glass_pane", "B": "iron_block", "P": "piston", "C": "chest", "L": "leather", "R": "redstone_block"}),
    "crew_pickup": (["IGG", "BPC", "BRB"], {"I": "iron_ingot", "G": "glass_pane", "B": "iron_block", "P": "piston", "C": "chest", "R": "redstone_block"}),
    "box_truck": (["GCC", "BPB", "BRB"], {"G": "glass", "C": "chest", "B": "iron_block", "P": "piston", "R": "redstone_block"}),
    "dump_truck": (["GHH", "BPB", "BRB"], {"G": "glass", "H": "hopper", "B": "iron_block", "P": "piston", "R": "redstone_block"}),
    "bulldozer": (["B I", "BPB", "ORO"], {"B": "iron_block", "I": "iron_bars", "P": "piston", "O": "obsidian", "R": "redstone_block"}),
}


RECIPES.update(gen_newvehicles.RECIPES)


def write_item_files(v):
    with open(os.path.join(ASSETS, "models/item/%s.json" % v["id"]), "w") as f:
        json.dump({"parent": "minecraft:item/generated", "textures": {"layer0": "golfgti:item/%s" % v["id"]}}, f, indent=2)
        f.write("\n")
    pattern, key = RECIPES[v["id"]]
    recipe = {"type": "minecraft:crafting_shaped", "category": "misc", "pattern": pattern,
              "key": {k: {"item": "minecraft:" + item} for k, item in key.items()}, "result": {"id": "golfgti:" + v["id"], "count": 1}}
    with open(os.path.join(DATA, "recipe/%s.json" % v["id"]), "w") as f:
        json.dump(recipe, f, indent=2)
        f.write("\n")


def write_lang():
    """Names, tooltips and messages for the fleet, merged into the language files."""
    extra = {
        "en_us": {"itemGroup.golfgti.main": "Golf GTI Mk2 & Fleet", "key.golfgti.tool": "Lower Blade / Tip Body",
                  "golfgti.msg.blade_on": "Blade lowered: drive forward to cut earth", "golfgti.msg.blade_off": "Blade raised",
                  "golfgti.msg.tipper_on": "Body raised: the load is tipped out behind", "golfgti.msg.tipper_off": "Body lowered"},
        "ru_ru": {"itemGroup.golfgti.main": "Golf GTI Mk2 и автопарк", "key.golfgti.tool": "Опустить отвал / поднять кузов",
                  "golfgti.msg.blade_on": "Отвал опущен: двигайтесь вперёд, чтобы срезать грунт", "golfgti.msg.blade_off": "Отвал поднят",
                  "golfgti.msg.tipper_on": "Кузов поднят: груз высыпается назад", "golfgti.msg.tipper_off": "Кузов опущен"},
    }
    for lang, suffix in (("en_us", ""), ("ru_ru", "_ru")):
        path = os.path.join(ASSETS, "lang/%s.json" % lang)
        with open(path, encoding="utf-8") as f:
            table = json.load(f)
        table.update(extra[lang])
        for v in FLEET:
            table["entity.golfgti." + v["id"]] = v["name" + suffix]
            table["item.golfgti." + v["id"]] = v["name" + suffix]
            table["item.golfgti.%s.tooltip.1" % v["id"]] = v["tip" + suffix]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(table, f, ensure_ascii=False, indent=2)
            f.write("\n")


def main():
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    preview = "--no-preview" not in sys.argv
    specs = []
    for v in FLEET:
        parts.clear()
        ANCH.clear()
        HEIGHT[0] = max([p[1] for p in v.get("roof", [(0, 3.2)])]) + 0.05
        prepare(v)
        v["build"](v)
        warp(v)
        body = finish_anchors(v)
        mesh = export(v)
        spec = spec_of(v, mesh, body)
        specs.append(spec)
        quads = sum(len(q) for q in parts.values())
        print("%-12s %5d quads  nose %.2f tail %.2f half %.2f steer %.1f" % (v["id"], quads, spec["nose"], spec["tail"], spec["half_width"], spec["steer"]))
        if only and v["id"] not in only:
            continue
        write_item_files(v)
        icon(v, mesh, spec)
        if preview:
            previews(v, mesh, spec)
    assert _shelf[1] + _shelf[2] < PACK_Y0, "the fleet's shelf has grown into the 944's art"
    free = 100.0 * (1 - _PACKED[0] / float((ATLAS - 4) * (ATLAS_H - 2 - PACK_Y0)))
    print("atlas %dx%d: shelf to row %d, 944, 190 E and Ram art packed in rows %d-%d (%.0f%% of that block free)" % (ATLAS, ATLAS_H, _shelf[1] + _shelf[2], PACK_Y0, ATLAS_H, free))
    tex.save(os.path.join(ASSETS, "textures/entity/fleet.png"))
    pnt.save(os.path.join(ASSETS, "textures/entity/fleet_paint.png"))
    write_lang()
    with open(os.path.join(DATA, "fleet.json"), "w") as f:
        json.dump({"vehicles": specs}, f, indent=1)
        f.write("\n")


if __name__ == "__main__":
    main()
