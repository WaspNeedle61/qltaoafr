#!/usr/bin/env python3
"""Procedurally builds the Golf GTI Mk2 mesh, textures, GUI art and icons.

Run from the repository root:  python3 tools/gen_assets.py
Geometry is authored in real metres and exported scaled by S so the car fits
Minecraft player proportions. Previews are written to tools/out/.
"""
import json, math, os, sys
from collections import defaultdict
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "src/main/resources/assets/golfgti")
OUT = os.path.join(ROOT, "tools/out")
S = 1.2            # world scale
ATLAS = 1024
SS = 4             # texture supersampling

# ---------------------------------------------------------------- atlas ----
_shelf = {"x": 0, "y": 0, "h": 0}
panels = []


def alloc(w, h):
    if _shelf["x"] + w > ATLAS:
        _shelf["x"] = 0
        _shelf["y"] += _shelf["h"]
        _shelf["h"] = 0
    x, y = _shelf["x"], _shelf["y"]
    _shelf["x"] += w
    _shelf["h"] = max(_shelf["h"], h)
    assert y + h <= ATLAS, "atlas full"
    return x, y


class Panel:
    PAD = 2

    def __init__(self, w, h, base=(0, 0, 0, 0), mode="cutout"):
        self.w, self.h = w, h
        self.x, self.y = alloc(w, h)
        self.mode = mode
        self.det = Image.new("RGBA", (w * SS, h * SS), base)
        self.sh = Image.new("L", (w * SS, h * SS), 255)
        self.dd = ImageDraw.Draw(self.det)
        self.ds = ImageDraw.Draw(self.sh)
        self.map(0, 1, 0, 1)
        panels.append(self)

    def map(self, a0, a1, b0, b1, flip=False):
        self.a0, self.a1, self.b0, self.b1, self.flip = a0, a1, b0, b1, flip
        return self

    def _n(self, a, b):
        u = (a - self.a0) / (self.a1 - self.a0)
        if self.flip:
            u = 1 - u
        v = (self.b1 - b) / (self.b1 - self.b0)
        p = self.PAD
        return p + u * (self.w - 2 * p), p + v * (self.h - 2 * p)

    def pix(self, a, b):
        x, y = self._n(a, b)
        return x * SS, y * SS

    def uv(self, a, b):
        x, y = self._n(a, b)
        return (self.x + x) / ATLAS, (self.y + y) / ATLAS

    def q(self):
        """uv corners (bl, br, tr, tl) of the whole panel."""
        return [self.uv(self.a0, self.b0), self.uv(self.a1, self.b0), self.uv(self.a1, self.b1), self.uv(self.a0, self.b1)]

    def ppm(self):
        return (self.w - 2 * self.PAD) * SS / abs(self.a1 - self.a0)

    # drawing helpers in panel world units; layer 'd' = detail, 's' = paint shade
    def _dr(self, layer):
        return self.dd if layer == "d" else self.ds

    def rect(self, a0, b0, a1, b1, fill, layer="d", outline=None, width=1):
        x0, y0 = self.pix(a0, b0)
        x1, y1 = self.pix(a1, b1)
        self._dr(layer).rectangle([min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)], fill=fill, outline=outline, width=width)

    def rrect(self, a0, b0, a1, b1, r, fill, layer="d", outline=None, width=1):
        x0, y0 = self.pix(a0, b0)
        x1, y1 = self.pix(a1, b1)
        self._dr(layer).rounded_rectangle([min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)], radius=r * self.ppm(), fill=fill, outline=outline, width=width)

    def poly(self, pts, fill, layer="d"):
        self._dr(layer).polygon([self.pix(a, b) for a, b in pts], fill=fill)

    def line(self, pts, fill, w=0.008, layer="d"):
        self._dr(layer).line([self.pix(a, b) for a, b in pts], fill=fill, width=max(1, int(round(w * self.ppm()))), joint="curve")

    def circle(self, a, b, r, fill, layer="d", outline=None, width=1):
        x, y = self.pix(a, b)
        rr = r * self.ppm()
        self._dr(layer).ellipse([x - rr, y - rr, x + rr, y + rr], fill=fill, outline=outline, width=width)

    def text(self, a, b, s, size, fill, layer="d", anchor="mm"):
        x, y = self.pix(a, b)
        self._dr(layer).text((x, y), s, font=font(size * self.ppm()), fill=fill, anchor=anchor)

    def vgrad(self, stops):
        """Vertical paint-shade gradient; stops = [(b, level)], b in panel units."""
        arr = np.asarray(self.sh).copy()
        H = arr.shape[0]
        ys = np.array([self.pix(self.a0, b)[1] for b, _ in stops])
        ls = np.array([l for _, l in stops], float)
        o = np.argsort(ys)
        col = np.interp(np.arange(H), ys[o], ls[o])
        arr[:] = col[:, None].astype(np.uint8)
        self.sh = Image.fromarray(arr)
        self.ds = ImageDraw.Draw(self.sh)


def font(px):
    return ImageFont.load_default(size=max(6, int(px)))


def swatch(color, size=16, mode="cutout"):
    p = Panel(size, size, base=color, mode=mode)
    return p


# ---------------------------------------------------------------- mesh -----
parts = defaultdict(list)


def V(*a):
    return np.array(a, float)


def lerp(a, b, t):
    return a + (b - a) * t


def quad(part, pts, uvs, out=None):
    p = [np.array(v, float) for v in pts]
    n = np.cross(p[1] - p[0], p[2] - p[0])
    if np.linalg.norm(n) < 1e-9:
        n = np.cross(p[2] - p[0], p[3] - p[0])
    n = n / (np.linalg.norm(n) + 1e-12)
    uvs = [tuple(u) for u in uvs]
    if out is not None and np.dot(n, np.array(out, float)) < 0:
        # keep the winding counter-clockwise seen from outside so culled layers work
        n, p, uvs = -n, p[::-1], uvs[::-1]
    parts[part].append((p, uvs, n))
    return n


def box(part, lo, hi, mat, mats=None):
    """Axis-aligned box. mat = Panel used for all faces; mats overrides per face key (+x,-x,+y,-y,+z,-z)."""
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    faces = {
        "+x": ([(x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)], (1, 0, 0)),
        "-x": ([(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)], (-1, 0, 0)),
        "+y": ([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], (0, 1, 0)),
        "-y": ([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], (0, -1, 0)),
        "+z": ([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], (0, 0, 1)),
        "-z": ([(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)], (0, 0, -1)),
    }
    for k, (pts, n) in faces.items():
        m = (mats or {}).get(k, mat)
        if m is None:
            continue
        quad(part, pts, m.q(), n)


def pl(points, z):
    pts = sorted(points)
    return float(np.interp(z, [p[0] for p in pts], [p[1] for p in pts]))


def bil(q, s, t):
    bl, br, tr, tl = [np.array(v, float) for v in q]
    return lerp(lerp(bl, br, s), lerp(tl, tr, s), t)


# ------------------------------------------------------------ dimensions ---
HW = 0.8325        # half width of lower body
GB, GT = 0.79, 0.60  # greenhouse half width at belt / roof
BELT, ROOF = 0.94, 1.40
WZF, WZR, WY, WR = 1.19, -1.285, 0.29, 0.29
WX = 0.715
TW = 0.0925        # half tyre width
RA = 0.37          # arch radius
XIN = 0.56         # inner arch wall
SILL = 0.20
A_BASE, A_TOP = 0.95, 0.30     # windscreen z at belt / roof
H_TOP, H_BASE = -1.35, -1.80   # hatch z at roof / belt

FRONT = [(0.22, 1.95), (0.30, 1.99), (0.52, 1.99), (0.54, 1.96), (0.80, 1.94), (0.84, 1.90)]   # (y, z)
REAR = [(0.22, -1.94), (0.30, -1.99), (0.52, -1.99), (0.55, -1.97), (0.93, -1.86), (0.94, -1.80)]


def arch(wz, n=10):
    # near-vertical drops at both ends keep the lower edge a function of z
    pts = [(wz + RA * math.cos(a), WY + RA * math.sin(a)) for a in np.linspace(0, math.pi, n + 1)]
    return [(wz + RA + 0.002, SILL)] + pts + [(wz - RA - 0.002, SILL)]


ARCH_F, ARCH_R = arch(WZF), arch(WZR)
TOP = [(1.99, 0.52), (1.96, 0.54), (1.94, 0.80), (1.90, 0.84), (A_BASE, BELT), (H_BASE, BELT), (-1.86, 0.93), (-1.97, 0.55), (-1.99, 0.52)]
BOT = [(1.99, 0.30), (1.95, 0.22)] + ARCH_F + ARCH_R + [(-1.94, 0.22), (-1.99, 0.30)]

SEATS = [(0.38, 0.275, -0.15), (-0.38, 0.275, -0.15), (0.36, 0.30, -1.05), (-0.36, 0.30, -1.05)]
STEER_PIVOT = (0.38, 0.85, 0.50)
STEER_TILT = 22.0
WS_DIR = V(0, ROOF - BELT, A_TOP - A_BASE)
WS_LEN = np.linalg.norm(WS_DIR)
WS_DIR = WS_DIR / WS_LEN
WS_N = V(0, -WS_DIR[2], WS_DIR[1])
WIPER_TILT = math.degrees(math.atan2(WS_DIR[2], WS_DIR[1]))
WIPER_PIVOTS = [tuple(V(x, BELT, A_BASE) + WS_DIR * 0.035 + WS_N * 0.012) for x in (0.55, -0.05)]
EXHAUST = (-0.45, 0.24, -2.02)

# ---------------------------------------------------------------- panels ---
P_SIDE = {1: Panel(660, 140).map(-1.99, 1.99, 0.18, 0.96, flip=True), -1: Panel(660, 140).map(-1.99, 1.99, 0.18, 0.96)}
P_FRONT = Panel(300, 124).map(-HW, HW, 0.20, 0.86)
P_REAR = Panel(300, 140).map(-HW, HW, 0.20, 0.96, flip=True)
P_HOOD = Panel(290, 170).map(-HW, HW, A_BASE, 1.90)
P_ROOF = Panel(210, 290).map(-GT, GT, H_TOP, A_TOP)
P_DASH = Panel(400, 96, base=(26, 26, 28, 255)).map(-0.78, 0.78, 0.62, 0.97, flip=True)
P_WHEEL = Panel(128, 128, base=(16, 16, 17, 255)).map(-WR, WR, -WR, WR)
P_HUB_IN = Panel(64, 64, base=(16, 16, 17, 255)).map(-WR, WR, -WR, WR)
P_TREAD = Panel(32, 64, base=(22, 22, 23, 255))
P_GLASS = Panel(64, 64, base=(0, 0, 0, 0), mode="translucent")
P_TARTAN = Panel(64, 64, base=(38, 38, 42, 255))
P_BEAM = Panel(64, 128, base=(0, 0, 0, 255), mode="emissive")
P_GLOW_R = Panel(48, 48, base=(0, 0, 0, 255), mode="emissive")     # radial white
P_GLOW_A = Panel(32, 32, base=(0, 0, 0, 255), mode="emissive")     # amber
P_GLOW_RED = Panel(32, 32, base=(0, 0, 0, 255), mode="emissive")
P_GLOW_W = Panel(32, 32, base=(0, 0, 0, 255), mode="emissive")
P_SWHEEL = Panel(64, 64, base=(0, 0, 0, 0)).map(-0.2, 0.2, -0.2, 0.2)
M_PAINT = swatch((0, 0, 0, 0))
M_BLACK = swatch((27, 27, 29, 255))
M_RUBBER = swatch((14, 14, 15, 255))
M_UNDER = swatch((20, 20, 21, 255))
M_CARPET = swatch((34, 33, 36, 255))
M_TRIM = swatch((44, 44, 48, 255))
M_HEAD = swatch((196, 192, 182, 255))
M_CHROME = swatch((196, 200, 206, 255))
M_SEATSIDE = swatch((30, 30, 33, 255))
M_KNOB = swatch((236, 236, 230, 255))
M_MIRROR = swatch((120, 150, 180, 255))


# ---------------------------------------------------------------- painting -
def noise_overlay(panel, amount, seed):
    rng = np.random.default_rng(seed)
    arr = np.asarray(panel.det).astype(np.int16)
    n = rng.integers(-amount, amount + 1, size=(arr.shape[0] // SS, arr.shape[1] // SS, 1))
    n = np.repeat(np.repeat(n, SS, 0), SS, 1)
    arr[..., :3] = np.clip(arr[..., :3] + n, 0, 255)
    panel.det = Image.fromarray(arr.astype(np.uint8), "RGBA")
    panel.dd = ImageDraw.Draw(panel.det)


BLK = (25, 25, 27, 255)
BLK_HI = (52, 52, 56, 255)
CHR = (200, 204, 210, 255)
AMBER = (214, 120, 22, 255)
AMBER_HI = (240, 160, 60, 255)
RED = (150, 16, 18, 255)
RED_HI = (196, 40, 36, 255)
SEAM = 95


def paint_side(sgn):
    p = P_SIDE[sgn]
    p.vgrad([(0.96, 250), (0.90, 255), (0.83, 236), (0.80, 218), (0.78, 244), (0.55, 226), (0.30, 196), (0.18, 170)])
    seam = dict(fill=SEAM, w=0.011, layer="s")
    # door, bonnet and hatch shut lines
    p.line([(0.78, 0.94), (0.78, 0.30), (0.74, 0.27), (-0.36, 0.27), (-0.40, 0.31), (-0.40, 0.94)], **seam)
    p.line([(1.90, 0.835), (0.95, 0.925)], fill=SEAM, w=0.009, layer="s")
    p.line([(-1.80, 0.94), (-1.84, 0.90), (-1.93, 0.57)], **seam)
    p.line([(1.60, 0.54), (1.99, 0.54)], **seam)
    if sgn < 0:   # fuel filler flap
        p.rrect(-1.47, 0.70, -1.33, 0.83, 0.02, None, layer="s", outline=SEAM, width=3)
    # bumpers wrap round to the arches
    p.poly([(1.99, 0.30), (1.99, 0.52), (1.96, 0.535), (1.53, 0.535), (1.50, 0.30)], BLK)
    p.poly([(-1.99, 0.30), (-1.99, 0.52), (-1.97, 0.545), (-1.63, 0.545), (-1.60, 0.30)], BLK)
    p.line([(1.99, 0.515), (1.52, 0.515)], BLK_HI, 0.012)
    p.line([(-1.99, 0.515), (-1.62, 0.515)], BLK_HI, 0.012)
    p.poly([(1.99, 0.18), (1.99, 0.30), (1.50, 0.30), (1.50, 0.18)], BLK)
    # sills, rubbing strip
    p.rect(0.86, 0.18, -0.95, 0.262, BLK)
    p.rect(0.84, 0.50, -0.93, 0.537, BLK)
    p.line([(0.84, 0.531), (-0.93, 0.531)], BLK_HI, 0.007)
    # arch flares
    for wz in (WZF, WZR):
        outer = [(wz + (RA + 0.045) * math.cos(a), WY + (RA + 0.045) * math.sin(a)) for a in np.linspace(-0.35, math.pi + 0.35, 40)]
        inner = [(wz + (RA - 0.01) * math.cos(a), WY + (RA - 0.01) * math.sin(a)) for a in np.linspace(math.pi + 0.35, -0.35, 40)]
        p.poly(outer + inner, BLK)
        hi = [(wz + (RA + 0.036) * math.cos(a), WY + (RA + 0.036) * math.sin(a)) for a in np.linspace(0.2, math.pi - 0.2, 30)]
        p.line(hi, BLK_HI, 0.007)
    # door handle, lock, repeater, mirror base
    p.rrect(-0.33, 0.795, -0.17, 0.835, 0.012, BLK)
    p.rect(-0.31, 0.808, -0.21, 0.822, CHR)
    p.circle(-0.14, 0.80, 0.011, CHR)
    p.rrect(0.83, 0.715, 0.90, 0.75, 0.008, AMBER)
    p.rect(0.84, 0.735, 0.89, 0.745, AMBER_HI)


def lamp(p, x, y, r):
    p.circle(x, y, r + 0.012, (16, 16, 17, 255))
    p.circle(x, y, r, CHR)
    p.circle(x, y, r - 0.01, (150, 160, 170, 255))
    p.circle(x, y, r - 0.018, (206, 214, 222, 255))
    for i in range(-3, 4):
        dx = i * r * 0.22
        hgt = math.sqrt(max(0.0, (r - 0.02) ** 2 - dx * dx))
        p.line([(x + dx, y - hgt), (x + dx, y + hgt)], (176, 186, 196, 255), 0.004)
    p.circle(x - r * 0.1, y - r * 0.05, r * 0.3, (238, 240, 236, 255))
    p.circle(x + r * 0.3, y + r * 0.35, r * 0.14, (250, 250, 250, 255))


def plate(p, x, y, txt):
    p.rrect(x - 0.26, y - 0.056, x + 0.26, y + 0.056, 0.008, (236, 236, 228, 255), outline=(20, 20, 20, 255), width=2)
    p.rect(x - 0.255, y - 0.05, x - 0.215, y + 0.05, (28, 60, 160, 255))
    p.text(x + 0.02, y, txt, 0.085, (18, 18, 18, 255))


def paint_front():
    p = P_FRONT
    p.vgrad([(0.86, 255), (0.80, 232), (0.2, 200)])
    p.rect(-HW, 0.20, HW, 0.80, BLK)
    # grille with slats and the red GTI surround
    for i in range(7):
        y = 0.565 + i * 0.033
        p.line([(-0.78, y), (0.78, y)], (50, 50, 54, 255), 0.01)
        p.line([(-0.78, y - 0.011), (0.78, y - 0.011)], (10, 10, 11, 255), 0.008)
    p.rrect(-0.80, 0.548, 0.80, 0.792, 0.012, None, outline=(206, 28, 30, 255), width=4)
    for sx in (1, -1):
        lamp(p, sx * 0.63, 0.672, 0.088)
        lamp(p, sx * 0.415, 0.672, 0.068)
    p.circle(0, 0.672, 0.062, (20, 20, 22, 255), outline=CHR, width=4)
    p.line([(-0.03, 0.70), (0, 0.645), (0.03, 0.70)], CHR, 0.011)
    p.line([(-0.04, 0.668), (-0.02, 0.636), (0, 0.668), (0.02, 0.636), (0.04, 0.668)], CHR, 0.009)
    p.text(-0.235, 0.762, "GTI", 0.05, (220, 32, 34, 255))
    # bumper
    p.rect(-HW, 0.30, HW, 0.53, (30, 30, 32, 255))
    p.line([(-HW, 0.52), (HW, 0.52)], BLK_HI, 0.014)
    p.line([(-HW, 0.305), (HW, 0.305)], (12, 12, 13, 255), 0.012)
    for sx in (1, -1):
        p.rrect(sx * 0.52, 0.395, sx * 0.72, 0.462, 0.008, AMBER, outline=(16, 16, 16, 255), width=2)
        p.rect(sx * 0.54, 0.44, sx * 0.70, 0.452, AMBER_HI)
    plate(p, 0, 0.412, "GTI 1987")
    # valance with intake slots
    for i in range(-3, 4):
        p.rrect(i * 0.17 - 0.06, 0.232, i * 0.17 + 0.06, 0.272, 0.006, (8, 8, 9, 255))


def paint_rear():
    p = P_REAR
    p.vgrad([(0.96, 252), (0.93, 255), (0.75, 232), (0.55, 208), (0.2, 190)])
    p.line([(-0.76, 0.94), (-0.76, 0.60), (-0.72, 0.575), (0.72, 0.575), (0.76, 0.60), (0.76, 0.94)], fill=SEAM, w=0.011, layer="s")
    p.rect(-HW, 0.20, HW, 0.30, BLK)
    p.rect(-HW, 0.30, HW, 0.545, (30, 30, 32, 255))
    p.line([(-HW, 0.525), (HW, 0.525)], BLK_HI, 0.014)
    p.line([(-HW, 0.305), (HW, 0.305)], (12, 12, 13, 255), 0.012)
    for sx in (1, -1):
        p.rrect(sx * 0.49, 0.645, sx * 0.815, 0.855, 0.012, (16, 16, 17, 255))
        p.rect(sx * 0.70, 0.66, sx * 0.80, 0.84, AMBER)
        p.rect(sx * 0.60, 0.66, sx * 0.695, 0.84, RED)
        p.rect(sx * 0.505, 0.66, sx * 0.595, 0.745, (214, 214, 208, 255))
        p.rect(sx * 0.505, 0.75, sx * 0.595, 0.84, RED)
        for i in range(5):
            y = 0.675 + i * 0.036
            p.line([(sx * 0.505, y), (sx * 0.80, y)], (255, 255, 255, 40), 0.004)
        p.rect(sx * 0.70, 0.80, sx * 0.80, 0.825, AMBER_HI)
        p.rect(sx * 0.60, 0.80, sx * 0.695, 0.825, RED_HI)
    p.rrect(-0.30, 0.60, 0.30, 0.735, 0.01, (20, 20, 22, 255))
    plate(p, 0, 0.667, "MK2 GTI")
    p.circle(0, 0.81, 0.052, (20, 20, 22, 255), outline=CHR, width=4)
    p.line([(-0.025, 0.835), (0, 0.79), (0.025, 0.835)], CHR, 0.01)
    p.text(-0.40, 0.60, "GTI", 0.05, (220, 32, 34, 255))
    p.text(0.40, 0.60, "Golf", 0.046, CHR)
    p.rrect(-0.53, 0.205, -0.37, 0.275, 0.02, (6, 6, 6, 255))


def paint_hood():
    p = P_HOOD
    arr = np.asarray(p.sh).copy()
    h, w = arr.shape
    xs = np.abs(np.linspace(-1, 1, w))
    arr[:] = (255 - 26 * np.clip((xs - 0.55) / 0.45, 0, 1) ** 1.5)[None, :].astype(np.uint8)
    p.sh = Image.fromarray(arr)
    p.ds = ImageDraw.Draw(p.sh)
    for sx in (1, -1):
        p.line([(sx * 0.56, A_BASE), (sx * 0.50, 1.90)], fill=214, w=0.012, layer="s")
        p.line([(sx * 0.585, A_BASE), (sx * 0.525, 1.90)], fill=255, w=0.012, layer="s")
        p.line([(sx * 0.80, 1.05), (sx * 0.80, 1.90)], fill=SEAM, w=0.01, layer="s")
        p.rrect(sx * 0.30 - 0.02, 1.12, sx * 0.30 + 0.02, 1.14, 0.004, BLK)
    p.rect(-HW, A_BASE, HW, 1.035, BLK)
    for i in range(-18, 19):
        p.line([(i * 0.042, 0.962), (i * 0.042, 1.024)], (8, 8, 9, 255), 0.014)
    p.line([(-HW, 1.89), (HW, 1.89)], fill=SEAM, w=0.012, layer="s")


def paint_roof():
    p = P_ROOF
    p.vgrad([(A_TOP, 238), (A_TOP - 0.2, 255), (H_TOP + 0.2, 255), (H_TOP, 236)])
    p.rrect(-0.37, -0.52, 0.37, 0.12, 0.03, None, layer="s", outline=SEAM, width=4)
    for sx in (1, -1):
        p.line([(sx * 0.565, A_TOP), (sx * 0.565, H_TOP)], fill=150, w=0.016, layer="s")
        p.line([(sx * 0.545, A_TOP), (sx * 0.545, H_TOP)], fill=255, w=0.01, layer="s")


def dial(p, x, y, r, n, needle_deg):
    p.circle(x, y, r + 0.008, (60, 60, 64, 255))
    p.circle(x, y, r, (8, 8, 9, 255))
    for i in range(n + 1):
        a = math.radians(-130 + 260 * i / n)
        p.line([(x - (r - 0.006) * math.sin(a), y + (r - 0.006) * math.cos(a)), (x - (r - 0.022) * math.sin(a), y + (r - 0.022) * math.cos(a))], (235, 235, 230, 255), 0.006)
    a = math.radians(needle_deg)
    p.line([(x, y), (x - (r - 0.012) * math.sin(a), y + (r - 0.012) * math.cos(a))], (235, 60, 40, 255), 0.008)
    p.circle(x, y, 0.012, (40, 40, 42, 255))


def paint_dash():
    p = P_DASH
    p.rect(-0.78, 0.93, 0.78, 0.97, (34, 34, 37, 255))
    p.line([(-0.78, 0.928), (0.78, 0.928)], (12, 12, 13, 255), 0.008)
    # binnacle (driver sits at +x)
    p.rrect(0.12, 0.70, 0.64, 0.945, 0.03, (14, 14, 15, 255), outline=(48, 48, 52, 255), width=3)
    dial(p, 0.49, 0.825, 0.095, 11, -120)
    dial(p, 0.27, 0.825, 0.095, 7, -112)
    p.rect(0.355, 0.74, 0.405, 0.765, (30, 80, 40, 255))
    for i, c in enumerate([(200, 40, 30), (40, 170, 60), (40, 90, 220), (220, 160, 30)]):
        p.rect(0.345 + i * 0.019, 0.90, 0.358 + i * 0.019, 0.915, c + (255,))
    # centre stack: vents, radio, heater
    for x0 in (-0.15, 0.0):
        p.rrect(x0 - 0.065 + 0.005, 0.855, x0 + 0.07, 0.92, 0.006, (10, 10, 11, 255))
        for i in range(4):
            p.line([(x0 - 0.055, 0.868 + i * 0.014), (x0 + 0.065, 0.868 + i * 0.014)], (46, 46, 50, 255), 0.005)
    p.rrect(-0.20, 0.755, 0.06, 0.835, 0.006, (54, 54, 58, 255))
    p.rect(-0.15, 0.775, -0.03, 0.815, (26, 60, 34, 255))
    p.circle(-0.18, 0.795, 0.014, (16, 16, 17, 255))
    p.circle(0.03, 0.795, 0.014, (16, 16, 17, 255))
    p.rrect(-0.20, 0.665, 0.06, 0.735, 0.006, (16, 16, 17, 255))
    for i in range(3):
        p.line([(-0.18, 0.682 + i * 0.019), (0.04, 0.682 + i * 0.019)], (70, 70, 74, 255), 0.004)
        p.rect(-0.16 + i * 0.07, 0.675 + i * 0.019, -0.14 + i * 0.07, 0.689 + i * 0.019, (200, 60, 40, 255) if i == 0 else (190, 190, 186, 255))
    # glovebox + outer vents
    p.rrect(-0.72, 0.66, -0.27, 0.84, 0.012, None, outline=(10, 10, 11, 255), width=3)
    p.rect(-0.52, 0.80, -0.47, 0.815, (60, 60, 64, 255))
    for sx in (-0.70, 0.705):
        p.rrect(sx - 0.05, 0.86, sx + 0.05, 0.92, 0.006, (10, 10, 11, 255))
    noise_overlay(p, 3, 5)


def paint_wheel():
    p = P_WHEEL
    p.circle(0, 0, WR, (17, 17, 18, 255))
    p.circle(0, 0, WR - 0.012, (26, 26, 28, 255))
    p.circle(0, 0, WR - 0.03, (19, 19, 20, 255))
    p.circle(0, 0, 0.212, (30, 30, 32, 255))
    p.circle(0, 0, 0.198, (178, 182, 188, 255))            # rim lip
    p.circle(0, 0, 0.186, (120, 124, 130, 255))
    p.circle(0, 0, 0.176, (204, 208, 214, 255))            # face
    for i in range(9):                                     # teardrop slots
        a = 2 * math.pi * i / 9
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for r, wdt in ((0.085, 0.012), (0.125, 0.026), (0.158, 0.02)):
            pts.append((ca * r - sa * wdt, sa * r + ca * wdt))
        for r, wdt in ((0.158, 0.02), (0.125, 0.026), (0.085, 0.012)):
            pts.append((ca * r + sa * wdt, sa * r - ca * wdt))
        p.poly(pts, (30, 30, 33, 255))
        p.circle(ca * 0.158, sa * 0.158, 0.02, (30, 30, 33, 255))
    p.circle(0, 0, 0.062, (150, 154, 160, 255))
    p.circle(0, 0, 0.046, (36, 36, 38, 255))
    for i in range(4):
        a = math.pi / 4 + i * math.pi / 2
        p.circle(0.031 * math.cos(a), 0.031 * math.sin(a), 0.008, (180, 184, 190, 255))
    # sidewall lettering ticks
    for i in range(40):
        if i % 10 < 6:
            a = 2 * math.pi * i / 40
            p.line([(0.245 * math.cos(a), 0.245 * math.sin(a)), (0.262 * math.cos(a), 0.262 * math.sin(a))], (58, 58, 60, 255), 0.006)
    q = P_HUB_IN
    q.circle(0, 0, WR, (16, 16, 17, 255))
    q.circle(0, 0, 0.19, (46, 46, 50, 255))
    q.circle(0, 0, 0.13, (70, 68, 66, 255))
    q.circle(0, 0, 0.05, (30, 30, 32, 255))
    t = P_TREAD.map(0, 1, 0, 1)
    for i in range(8):
        y = i / 8
        t.line([(0.0, y), (0.5, y + 0.07), (1.0, y)], (8, 8, 9, 255), 0.03)
    for x in (0.27, 0.5, 0.73):
        t.line([(x, 0), (x, 1)], (6, 6, 7, 255), 0.05)


def paint_misc():
    g = P_GLASS.map(0, 1, 0, 1)
    arr = np.zeros((g.h * SS, g.w * SS, 4), np.uint8)
    yy, xx = np.mgrid[0:arr.shape[0], 0:arr.shape[1]] / arr.shape[0]
    arr[..., 0], arr[..., 1], arr[..., 2] = 150, 190, 205
    streak = np.exp(-(((xx - yy) * 2 % 1.6) - 0.3) ** 2 / 0.03) * 26
    arr[..., 3] = np.clip(74 + 28 * (1 - yy) + streak, 0, 255).astype(np.uint8)
    arr[..., :3] = np.clip(arr[..., :3] + streak[..., None] * 1.2, 0, 255).astype(np.uint8)
    g.det = Image.fromarray(arr, "RGBA")
    t = P_TARTAN.map(0, 1, 0, 1)
    for i in range(4):
        c = i / 4
        for o, col, w in ((0.03, (64, 64, 70, 255), 0.06), (0.125, (200, 30, 34, 255), 0.022), (0.17, (214, 214, 210, 255), 0.012), (0.20, (20, 20, 22, 255), 0.03)):
            t.line([(c + o, 0), (c + o, 1)], col, w)
            t.line([(0, c + o), (1, c + o)], col, w)
    noise_overlay(t, 6, 2)
    # emissive sprites
    b = P_BEAM
    arr = np.zeros((b.h * SS, b.w * SS, 4), np.uint8)
    yy, xx = np.mgrid[0:arr.shape[0], 0:arr.shape[1]]
    v = 1 - yy / arr.shape[0]            # 0 far end (top) -> 1 at the lamp (bottom)
    u = np.abs(xx / arr.shape[1] * 2 - 1)
    inten = (v ** 1.6) * np.clip(1 - u, 0, 1) ** 1.4 * np.clip(yy / (arr.shape[0] * 0.12), 0, 1)
    edge = np.clip(np.minimum(yy, arr.shape[0] - 1 - yy) / (3.0 * SS), 0, 1)
    inten = inten * edge
    arr[..., 0], arr[..., 1], arr[..., 2] = (255 * inten), (244 * inten), (214 * inten)
    arr[..., 3] = 255
    b.det = Image.fromarray(arr, "RGBA")
    for pan, col, kind in ((P_GLOW_R, (255, 246, 222), "radial"), (P_GLOW_A, (255, 150, 24), "soft"), (P_GLOW_RED, (255, 34, 24), "soft"), (P_GLOW_W, (255, 255, 244), "soft")):
        arr = np.zeros((pan.h * SS, pan.w * SS, 4), np.uint8)
        yy, xx = np.mgrid[0:arr.shape[0], 0:arr.shape[1]]
        nx, ny = xx / arr.shape[1] * 2 - 1, yy / arr.shape[0] * 2 - 1
        if kind == "radial":
            inten = np.clip(1.15 - np.sqrt(nx * nx + ny * ny) * 1.25, 0, 1) ** 1.2
        else:
            inten = np.clip((1 - np.abs(nx) ** 4) * (1 - np.abs(ny) ** 4), 0, 1)
            inten = inten * np.clip(np.minimum(np.minimum(xx, arr.shape[1] - 1 - xx), np.minimum(yy, arr.shape[0] - 1 - yy)) / (3.0 * SS), 0, 1)
        for i in range(3):
            arr[..., i] = col[i] * inten
        arr[..., 3] = 255
        pan.det = Image.fromarray(arr, "RGBA")
    # steering wheel: rim, three spokes, hub
    s = P_SWHEEL
    s.circle(0, 0, 0.19, (22, 22, 24, 255))
    s.circle(0, 0, 0.158, (0, 0, 0, 0))
    for a in (0, 180, 270):
        ra = math.radians(a)
        s.line([(0, 0), (0.17 * math.cos(ra), 0.17 * math.sin(ra))], (30, 30, 33, 255), 0.045)
    s.rrect(-0.07, -0.06, 0.07, 0.05, 0.02, (36, 36, 39, 255))
    s.circle(0, -0.005, 0.022, (150, 154, 160, 255))
    noise_overlay(M_CARPET, 7, 3)
    noise_overlay(M_HEAD, 4, 4)
    noise_overlay(M_BLACK, 3, 6)
    noise_overlay(M_TRIM, 4, 7)


# ---------------------------------------------------------------- geometry -
def build_shell():
    for sgn in (1, -1):
        x = sgn * HW
        sp = P_SIDE[sgn]
        zs = sorted(set(z for z, _ in TOP + BOT), reverse=True)
        for z0, z1 in zip(zs, zs[1:]):
            pts = [(x, pl(BOT, z0), z0), (x, pl(BOT, z1), z1), (x, pl(TOP, z1), z1), (x, pl(TOP, z0), z0)]
            quad("body_paint", pts, [sp.uv(q[2], q[1]) for q in pts], (sgn, 0, 0))
        # arch liners and inner arch walls
        for arc, wz in ((ARCH_F, WZF), (ARCH_R, WZR)):
            for (z0, y0), (z1, y1) in zip(arc, arc[1:]):
                quad("body", [(sgn * XIN, y0, z0), (x, y0, z0), (x, y1, z1), (sgn * XIN, y1, z1)], M_UNDER.q(), (0, WY - (y0 + y1) / 2, wz - (z0 + z1) / 2))
                quad("body", [(sgn * XIN, SILL, z0), (sgn * XIN, SILL, z1), (sgn * XIN, y1, z1), (sgn * XIN, y0, z0)], M_UNDER.q(), (sgn, 0, 0))
        # shoulder ledge between body side and greenhouse
        quad("body_paint", [(x, BELT, A_BASE), (x, BELT, H_BASE), (sgn * GB, BELT, H_BASE), (sgn * GB, BELT, A_BASE)], M_PAINT.q(), (0, 1, 0))
        # door cards
        xi = sgn * (HW - 0.035)
        quad("body", [(xi, 0.215, A_BASE), (xi, 0.215, H_BASE), (xi, BELT, H_BASE), (xi, BELT, A_BASE)], M_TRIM.q(), (-sgn, 0, 0))
        quad("body", [(xi, 0.55, 0.74), (xi, 0.55, -0.36), (xi, 0.80, -0.36), (xi, 0.80, 0.74)], P_TARTAN.q(), (-sgn, 0, 0))
        # underbody outside the arches
        for za, zb in ((1.95, ARCH_F[0][0]), (ARCH_F[-1][0], ARCH_R[0][0]), (ARCH_R[-1][0], -1.94)):
            quad("body", [(sgn * XIN, SILL, za), (x, SILL, za), (x, SILL, zb), (sgn * XIN, SILL, zb)], M_UNDER.q(), (0, -1, 0))
    quad("body", [(-XIN, SILL, 1.95), (XIN, SILL, 1.95), (XIN, SILL, -1.94), (-XIN, SILL, -1.94)], M_UNDER.q(), (0, -1, 0))

    def band(prof, panel, part, out):
        for (y0, z0), (y1, z1) in zip(prof, prof[1:]):
            pts = [(-HW, y0, z0), (HW, y0, z0), (HW, y1, z1), (-HW, y1, z1)]
            quad(part, pts, [panel.uv(q[0], q[1]) for q in pts], out)

    band(FRONT, P_FRONT, "body_paint", (0, 0.2, 1))
    band(REAR, P_REAR, "body_paint", (0, 0.2, -1))
    pts = [(-HW, 0.84, 1.90), (HW, 0.84, 1.90), (HW, BELT, A_BASE), (-HW, BELT, A_BASE)]
    quad("body_paint", pts, [P_HOOD.uv(q[0], q[2]) for q in pts], (0, 1, 0))
    # exhaust tip, mirrors, aerial
    box("body", (EXHAUST[0] - 0.035, 0.215, -2.03), (EXHAUST[0] + 0.035, 0.265, -1.93), M_CHROME, {"-z": M_RUBBER})
    for sgn in (1, -1):
        cx = sgn * (GB + 0.085)
        box("body", (cx - 0.075, 0.95, 0.78), (cx + 0.075, 1.06, 0.85), M_BLACK, {"-z": M_MIRROR})
        box("body", (sgn * GB - 0.02, 0.96, 0.80), (sgn * GB + 0.02, 0.99, 0.84), M_BLACK)
    for a in (0, 1):
        d = (0.006, 0) if a == 0 else (0, 0.006)
        quad("body", [(-d[0], ROOF, 0.16 - d[1]), (d[0], ROOF, 0.16 + d[1]), (d[0], ROOF + 0.50, -0.14 + d[1]), (-d[0], ROOF + 0.50, -0.14 - d[1])], M_RUBBER.q())
    box("body", (-0.02, ROOF, 0.14), (0.02, ROOF + 0.02, 0.18), M_BLACK)


def seal(q, n, w=0.02):
    c = sum(np.array(v, float) for v in q) / 4
    q = [np.array(v, float) + n * 0.004 for v in q]
    inner = [v + (c + n * 0.004 - v) / np.linalg.norm(c - v + n * 0.004 + 1e-9) * w * 1.3 for v in q]
    for i in range(4):
        j = (i + 1) % 4
        quad("body", [q[i], q[j], inner[j], inner[i]], M_RUBBER.q(), n)


def opaque(pts, out, mat=M_PAINT, part="body_paint", inner=M_HEAD):
    n = quad(part, pts, mat.q(), out)
    if inner is not None:
        quad("body", [np.array(v, float) - n * 0.022 for v in pts], inner.q(), -n)
    return n


def window(q, ml, mr, mb, mt, out):
    ss = [0, ml, 1 - mr, 1]
    ts = [0, mb, 1 - mt, 1]
    for i in range(3):
        for j in range(3):
            c = [bil(q, ss[i], ts[j]), bil(q, ss[i + 1], ts[j]), bil(q, ss[i + 1], ts[j + 1]), bil(q, ss[i], ts[j + 1])]
            if i == 1 and j == 1:
                n = quad("glass", c, P_GLASS.q(), out)
                seal(c, n)
            else:
                opaque(c, out)


def build_greenhouse():
    window([(GB, BELT, A_BASE), (-GB, BELT, A_BASE), (-GT, ROOF, A_TOP), (GT, ROOF, A_TOP)], 0.045, 0.045, 0.06, 0.07, (0, 1, 1))
    window([(-GB, BELT, H_BASE), (GB, BELT, H_BASE), (GT, ROOF, H_TOP), (-GT, ROOF, H_TOP)], 0.07, 0.07, 0.16, 0.10, (0, 1, -1))
    pts = [(-GT, ROOF, A_TOP), (GT, ROOF, A_TOP), (GT, ROOF, H_TOP), (-GT, ROOF, H_TOP)]
    quad("body_paint", pts, [P_ROOF.uv(q[0], q[2]) for q in pts], (0, 1, 0))
    quad("body", [(x, ROOF - 0.022, z) for x, _, z in pts], M_HEAD.q(), (0, -1, 0))
    zf = lambda t: lerp(A_BASE, A_TOP, t)
    zr = lambda t: lerp(H_BASE, H_TOP, t)
    for sgn in (1, -1):
        pt = lambda z, t: (sgn * lerp(GB, GT, t), lerp(BELT, ROOF, t), z)
        out = (sgn, 0.4, 0)

        def piece(za, zb, t0, t1, kind):
            c = [pt(za(t0), t0), pt(zb(t0), t0), pt(zb(t1), t1), pt(za(t1), t1)]
            if kind == "glass":
                n = quad("glass", c, P_GLASS.q(), out)
                seal(c, n)
            elif kind == "black":
                opaque(c, out, M_BLACK, "body", M_BLACK)
            else:
                opaque(c, out)

        t0, t1 = 0.09, 0.90
        piece(zf, zr, 0, t0, "paint")
        piece(zf, zr, t1, 1, "paint")
        piece(zf, lambda t: zf(t) - 0.10, t0, t1, "paint")
        piece(lambda t: zf(t) - 0.10, lambda t: -0.33, t0, t1, "glass")
        piece(lambda t: -0.33, lambda t: -0.44, t0, t1, "black")
        piece(lambda t: -0.44, lambda t: zr(t) + 0.40, t0, t1, "glass")
        piece(lambda t: zr(t) + 0.40, zr, t0, t1, "paint")


def build_interior():
    quad("body", [(-GB, 0.215, A_BASE), (GB, 0.215, A_BASE), (GB, 0.215, H_BASE), (-GB, 0.215, H_BASE)], M_CARPET.q(), (0, 1, 0))
    quad("body", [(-GB, 0.215, A_BASE - 0.01), (GB, 0.215, A_BASE - 0.01), (GB, BELT, A_BASE - 0.01), (-GB, BELT, A_BASE - 0.01)], M_BLACK.q(), (0, 0, -1))
    quad("body", [(-GB, 0.215, H_BASE + 0.03), (GB, 0.215, H_BASE + 0.03), (GB, BELT - 0.03, H_BASE + 0.03), (-GB, BELT - 0.03, H_BASE + 0.03)], M_TRIM.q(), (0, 0, 1))
    quad("body", [(-GB, 0.90, -1.33), (GB, 0.90, -1.33), (GB, 0.90, H_BASE + 0.03), (-GB, 0.90, H_BASE + 0.03)], M_BLACK.q(), (0, 1, 0))
    # dashboard
    box("body", (-0.795, 0.62, 0.60), (0.795, 0.97, A_BASE - 0.01), M_BLACK, {"-z": None, "+z": None})
    pts = [(0.78, 0.62, 0.60), (-0.78, 0.62, 0.60), (-0.78, 0.97, 0.60), (0.78, 0.97, 0.60)]
    quad("body", pts, [P_DASH.uv(q[0], q[1]) for q in pts], (0, 0, -1))
    box("body", (0.14, 0.97, 0.62), (0.62, 1.01, 0.80), M_BLACK)                  # binnacle hood
    box("body", (STEER_PIVOT[0] - 0.035, 0.74, 0.50), (STEER_PIVOT[0] + 0.035, 0.81, 0.62), M_BLACK)  # column shroud
    box("body", (STEER_PIVOT[0] - 0.20, 0.79, 0.54), (STEER_PIVOT[0] - 0.04, 0.805, 0.57), M_BLACK)   # indicator stalk
    # centre console, gear lever with golf-ball knob, handbrake
    box("body", (-0.10, 0.215, -0.45), (0.10, 0.40, 0.60), M_TRIM)
    box("body", (-0.012, 0.40, 0.17), (0.012, 0.56, 0.19), M_RUBBER)
    box("body", (-0.03, 0.56, 0.15), (0.03, 0.62, 0.21), M_KNOB)
    box("body", (-0.02, 0.40, -0.32), (0.02, 0.45, -0.08), M_BLACK)
    # front seats
    for sgn in (1, -1):
        cx = sgn * 0.38
        top = {"+y": P_TARTAN}
        box("body", (cx - 0.25, 0.215, -0.33), (cx + 0.25, 0.275, 0.14), M_SEATSIDE, top)
        box("body", (cx - 0.25, 0.275, -0.45), (cx + 0.25, 0.96, -0.34), M_SEATSIDE, {"+z": P_TARTAN})
        box("body", (cx - 0.12, 0.99, -0.44), (cx + 0.12, 1.15, -0.36), M_SEATSIDE)
        box("body", (cx - 0.015, 0.96, -0.41), (cx + 0.015, 0.99, -0.39), M_CHROME)
    box("body", (-0.74, 0.215, -1.30), (0.74, 0.30, -0.82), M_SEATSIDE, {"+y": P_TARTAN})
    box("body", (-0.74, 0.30, -1.36), (0.74, 0.92, -1.27), M_SEATSIDE, {"+z": P_TARTAN})


def build_dynamic():
    # wheel: axis = X, outer face at +X, centred on the origin
    n = 20
    ring = [(WR * math.cos(2 * math.pi * i / n), WR * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
    tq = P_TREAD.map(0, 1, 0, 1)
    for i in range(n):
        (z0, y0), (z1, y1) = ring[i], ring[i + 1]
        v0, v1 = (i % 4) / 4, (i % 4 + 1) / 4
        quad("wheel", [(-TW, y0, z0), (TW, y0, z0), (TW, y1, z1), (-TW, y1, z1)],
             [tq.uv(0, v0), tq.uv(1, v0), tq.uv(1, v1), tq.uv(0, v1)], (0, y0 + y1, z0 + z1))
        for x, pan, s in ((TW, P_WHEEL, 1), (-TW, P_HUB_IN, -1)):
            pts = [(x, 0, 0), (x, y0, z0), (x, y1, z1), (x, 0, 0)]
            quad("wheel", pts, [pan.uv(-q[2] * s, q[1]) for q in pts], (s, 0, 0))
    # steering wheel: lies in XY, faces -Z
    r = 0.2
    quad("steering", [(r, -r, 0), (-r, -r, 0), (-r, r, 0), (r, r, 0)], [P_SWHEEL.uv(-q[0], q[1]) for q in [(r, -r), (-r, -r), (-r, r), (r, r)]], (0, 0, -1))
    quad("steering", [(r, -r, 0.012), (-r, -r, 0.012), (-r, r, 0.012), (r, r, 0.012)], [P_SWHEEL.uv(-q[0], q[1]) for q in [(r, -r), (-r, -r), (-r, r), (r, r)]], (0, 0, 1))
    # wiper: arm along +Y in the windscreen plane (XY), +Z = out of the glass
    quad("wiper", [(-0.008, 0, 0.004), (0.008, 0, 0.004), (0.008, 0.30, 0.004), (-0.008, 0.30, 0.004)], M_BLACK.q(), (0, 0, 1))
    quad("wiper", [(-0.012, 0.10, 0), (0.012, 0.10, 0), (0.012, 0.52, 0), (-0.012, 0.52, 0)], M_RUBBER.q(), (0, 0, 1))
    box("wiper", (-0.018, -0.018, -0.01), (0.018, 0.018, 0.008), M_BLACK)


def glow(part, c, hu, hv, pan, n):
    c, hu, hv = V(*c), V(*hu), V(*hv)
    quad(part, [c - hu - hv, c + hu - hv, c + hu + hv, c - hu + hv], pan.q(), n)


def build_lights():
    zf = lambda y: 1.96 - (y - 0.54) * 0.02 / 0.26 + 0.006
    zt = lambda y: -1.97 + (y - 0.55) * 0.11 / 0.38 - 0.006
    for sx, side in ((1, "lt_left"), (-1, "lt_right")):
        y = 0.672
        glow("lt_low", (sx * 0.63, y, zf(y)), (0.10, 0, 0), (0, 0.10, 0), P_GLOW_R, (0, 0, 1))
        glow("lt_park", (sx * 0.63, y, zf(y) + 0.001), (0.045, 0, 0), (0, 0.045, 0), P_GLOW_R, (0, 0, 1))
        glow("lt_high", (sx * 0.415, y, zf(y)), (0.08, 0, 0), (0, 0.08, 0), P_GLOW_R, (0, 0, 1))
        glow(side, (sx * 0.62, 0.428, 1.996), (0.10, 0, 0), (0, 0.034, 0), P_GLOW_A, (0, 0, 1))
        glow(side, (sx * (HW + 0.005), 0.7325, 0.865), (0, 0, 0.038), (0, 0.02, 0), P_GLOW_A, (sx, 0, 0))
        y = 0.75
        glow(side, (sx * 0.75, y, zt(y)), (0.05, 0, 0), (0, 0.09, 0.026), P_GLOW_A, (0, 0, -1))
        glow("lt_park", (sx * 0.6475, y, zt(y)), (0.048, 0, 0), (0, 0.09, 0.026), P_GLOW_RED, (0, 0, -1))
        glow("lt_brake", (sx * 0.6475, y, zt(y) - 0.001), (0.048, 0, 0), (0, 0.09, 0.026), P_GLOW_RED, (0, 0, -1))
        glow("lt_brake", (sx * 0.55, 0.795, zt(0.795) - 0.001), (0.045, 0, 0), (0, 0.045, 0.013), P_GLOW_RED, (0, 0, -1))
        glow("lt_rev", (sx * 0.55, 0.7025, zt(0.7025)), (0.045, 0, 0), (0, 0.042, 0.012), P_GLOW_W, (0, 0, -1))
        # beams: sloping wedge that lands on the road
        for part, lx, length, spread, drop in (("beam_low", 0.63, 9.0, 1.7, 0.60), ("beam_high", 0.415, 20.0, 2.6, 0.45)):
            z0 = zf(y) + 0.05
            pts = [(sx * lx - 0.10, 0.672, z0), (sx * lx + 0.10, 0.672, z0), (sx * lx * 1.4 + spread, 0.672 - drop, z0 + length), (sx * lx * 1.4 - spread, 0.672 - drop, z0 + length)]
            b = P_BEAM.map(0, 1, 0, 1)
            quad(part, pts, [b.uv(0.47, 0), b.uv(0.53, 0), b.uv(1, 1), b.uv(0, 1)], (0, 1, 0))
            pts = [(sx * lx, 0.60, z0), (sx * lx, 0.74, z0), (sx * lx * 1.4, 0.672 - drop + 0.9, z0 + length), (sx * lx * 1.4, 0.672 - drop - 0.2, z0 + length)]
            quad(part, pts, [b.uv(0.47, 0), b.uv(0.53, 0), b.uv(1, 1), b.uv(0, 1)], (sx, 0, 0))
    pts = [(0.64, 0.70, 0.598), (0.12, 0.70, 0.598), (0.12, 0.945, 0.598), (0.64, 0.945, 0.598)]
    quad("lt_dash", pts, [P_DASH.uv(q[0], q[1]) for q in pts], (0, 0, -1))


# ---------------------------------------------------------------- export ---
def compose_atlas():
    det = np.zeros((ATLAS, ATLAS, 4), np.uint8)
    paint = np.full((ATLAS, ATLAS, 4), 255, np.uint8)
    for p in panels:
        a = np.asarray(p.det).astype(np.float64)
        al = a[..., 3:4] / 255.0
        pre = (a[..., :3] * al).reshape(p.h, SS, p.w, SS, 3).mean((1, 3))
        alm = al.reshape(p.h, SS, p.w, SS, 1).mean((1, 3))
        rgb = np.where(alm > 1e-6, pre / np.maximum(alm, 1e-6), 0)
        if p.mode == "cutout":
            alpha = np.where(alm >= 0.5, 255, 0)
        else:
            alpha = alm * 255
        det[p.y:p.y + p.h, p.x:p.x + p.w, :3] = np.clip(rgb, 0, 255)
        det[p.y:p.y + p.h, p.x:p.x + p.w, 3:4] = alpha
        sh = np.asarray(p.sh).astype(np.float64).reshape(p.h, SS, p.w, SS).mean((1, 3))
        paint[p.y:p.y + p.h, p.x:p.x + p.w, :3] = sh[..., None]
    return det, paint


def export_mesh():
    out = {"scale": S, "parts": {}, "anchors": {}}
    for name, quads in parts.items():
        flat = []
        for p, uv, n in quads:
            for v, t in zip(p, uv):
                flat += [round(float(c) * S, 4) for c in v] + [round(float(t[0]), 5), round(float(t[1]), 5)]
            flat += [round(float(c), 4) for c in n]
        out["parts"][name] = flat
    sc = lambda v: [round(c * S, 4) for c in v]
    out["anchors"] = {
        "wheels": [sc((WX, WY, WZF)), sc((-WX, WY, WZF)), sc((WX, WY, WZR)), sc((-WX, WY, WZR))],
        "steering": sc(STEER_PIVOT), "steering_tilt": STEER_TILT,
        "wipers": [sc(p) for p in WIPER_PIVOTS], "wiper_tilt": round(WIPER_TILT, 3),
        "exhaust": sc(EXHAUST), "seats": [sc(s) for s in SEATS],
        "wheel_radius": round(WR * S, 4),
    }
    os.makedirs(os.path.join(ASSETS, "models/entity"), exist_ok=True)
    with open(os.path.join(ASSETS, "models/entity/golf_gti.json"), "w") as f:
        json.dump(out, f, separators=(",", ":"))
    return out


# ---------------------------------------------------------------- preview --
def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]], float)


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1]], float)


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], float)


def trans(v):
    m = np.eye(4)
    m[:3, 3] = v
    return m


def scene(steer=0.0, wiper=85.0, lights=()):
    """Returns [(pass, quads)] with instanced parts placed like the in-game renderer does."""
    I = np.eye(4)
    inst = defaultdict(list)

    def add(layer, part, M=I):
        for p, uv, n in parts[part]:
            pp = [(M @ np.append(v, 1))[:3] for v in p]
            nn = M[:3, :3] @ n
            inst[layer].append((pp, uv, nn))

    add("paint", "body_paint")
    add("opaque", "body_paint")
    add("opaque", "body")
    for i, (sx, wz) in enumerate(((1, WZF), (-1, WZF), (1, WZR), (-1, WZR))):
        M = trans((sx * WX, WY, wz))
        if wz > 0:
            M = M @ rot_y(math.radians(steer * 30))
        if sx < 0:
            M = M @ rot_y(math.pi)
        add("opaque", "wheel", M @ rot_x(0.3 * i))
    add("opaque", "steering", trans(STEER_PIVOT) @ rot_x(math.radians(STEER_TILT)) @ rot_z(math.radians(steer * 120)))
    for pv in WIPER_PIVOTS:
        add("opaque", "wiper", trans(pv) @ rot_x(math.radians(WIPER_TILT)) @ rot_z(math.radians(wiper)))
    add("glass", "glass")
    for l in lights:
        add("add", l)
    return inst


def render(inst, det, paint, eye, target, fov=35, W=900, H=560, tint=(0.80, 0.07, 0.07), bg=(150, 185, 225), amb=1.0):
    eye, target = V(*eye), V(*target)
    f = target - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, V(0, 1, 0))
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    fl = (H / 2) / math.tan(math.radians(fov) / 2)
    img = np.zeros((H, W, 3), float)
    img[:] = np.array(bg) * amb
    gy = np.linspace(0, 1, H)[:, None]
    img *= (1 - 0.25 * gy)[..., None]
    zb = np.full((H, W), np.inf)
    L = V(0.35, 0.85, 0.4)
    L /= np.linalg.norm(L)
    detf = det.astype(float) / 255.0
    paintf = paint.astype(float) / 255.0

    def proj(v):
        d = v - eye
        z = d @ f
        return np.array([W / 2 + (d @ r) / z * fl, H / 2 - (d @ u) / z * fl, z]) if z > 0.05 else None

    def tri(layer, P, T, n):
        if any(p is None for p in P):
            return
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = P
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-9:
            return
        xa, xb = int(max(0, math.floor(min(x0, x1, x2)))), int(min(W - 1, math.ceil(max(x0, x1, x2))))
        ya, yb = int(max(0, math.floor(min(y0, y1, y2)))), int(min(H - 1, math.ceil(max(y0, y1, y2))))
        if xa > xb or ya > yb:
            return
        yy, xx = np.mgrid[ya:yb + 1, xa:xb + 1] + 0.5
        w0 = ((x1 - xx) * (y2 - yy) - (x2 - xx) * (y1 - yy)) / area
        w1 = ((x2 - xx) * (y0 - yy) - (x0 - xx) * (y2 - yy)) / area
        w2 = 1 - w0 - w1
        m = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        iz = w0 / z0 + w1 / z1 + w2 / z2
        z = 1 / np.maximum(iz, 1e-9)
        tu = (w0 * T[0][0] / z0 + w1 * T[1][0] / z1 + w2 * T[2][0] / z2) * z
        tv = (w0 * T[0][1] / z0 + w1 * T[1][1] / z1 + w2 * T[2][1] / z2) * z
        ix = np.clip((tu * ATLAS).astype(int), 0, ATLAS - 1)
        iy = np.clip((tv * ATLAS).astype(int), 0, ATLAS - 1)
        sub_z = zb[ya:yb + 1, xa:xb + 1]
        sub = img[ya:yb + 1, xa:xb + 1]
        shade = (0.55 + 0.45 * abs(float(n @ L))) * amb
        if layer == "paint":
            m &= z <= sub_z
            col = paintf[iy, ix, :3] * np.array(tint) * 255 * shade
            sub[m] = col[m]
            sub_z[m] = z[m]
        elif layer == "opaque":
            c = detf[iy, ix]
            m &= (z <= sub_z + 1e-6) & (c[..., 3] > 0.5)
            sub[m] = (c[..., :3] * 255 * shade)[m]
            sub_z[m] = z[m]
        elif layer == "glass":
            c = detf[iy, ix]
            m &= z <= sub_z
            a = c[..., 3:4]
            sub[m] = (sub * (1 - a) + c[..., :3] * 255 * shade * a)[m]
        else:
            c = detf[iy, ix]
            m &= z <= sub_z + 1e-6
            sub[m] = np.clip(sub + c[..., :3] * 255 * (0.35 if layer == "beam" else 1.0), 0, 255)[m]

    for layer in ("paint", "opaque", "glass", "add", "beam"):
        for p, uv, n in inst.get(layer, []):
            P = [proj(v) for v in p]
            tri(layer, [P[0], P[1], P[2]], [uv[0], uv[1], uv[2]], n)
            tri(layer, [P[0], P[2], P[3]], [uv[0], uv[2], uv[3]], n)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


# ---------------------------------------------------------------- GUI art --
def gen_cluster():
    """256x256 HUD sheet: instrument cluster at (0,0,256,112), lamp sprites in a row at y=128 (24px each)."""
    K = 4
    im = Image.new("RGBA", (256 * K, 256 * K), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([2 * K, 2 * K, 254 * K, 110 * K], radius=16 * K, fill=(16, 16, 18, 236), outline=(70, 70, 76, 255), width=2 * K)

    def face(cx, cy, r, vmax, step, label, red_from=None, fmt=lambda v: str(int(v))):
        d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], fill=(6, 6, 7, 255), outline=(96, 96, 104, 255), width=K)
        n = int(vmax / step)
        for i in range(n * 2 + 1):
            v = i * step / 2
            a = math.radians(-135 + 270 * v / vmax)
            major = i % 2 == 0
            r0 = r - (9 if major else 6)
            col = (235, 60, 44, 255) if (red_from is not None and v >= red_from) else (236, 236, 230, 255)
            d.line([((cx + math.sin(a) * r0) * K, (cy - math.cos(a) * r0) * K), ((cx + math.sin(a) * (r - 3)) * K, (cy - math.cos(a) * (r - 3)) * K)], fill=col, width=int((1.6 if major else 0.8) * K))
            if major:
                d.text(((cx + math.sin(a) * (r - 16)) * K, (cy - math.cos(a) * (r - 16)) * K), fmt(v), font=font(6.5 * K), fill=col, anchor="mm")
        d.text((cx * K, (cy + r * 0.48) * K), label, font=font(6 * K), fill=(170, 170, 176, 255), anchor="mm")

    face(58, 56, 50, 7, 1, "x1000 rpm", red_from=6.5)
    face(198, 56, 50, 220, 20, "km/h")
    # fuel gauge arc in the middle
    cx, cy, r = 128, 84, 22
    for i in range(9):
        a = math.radians(-60 + 120 * i / 8)
        col = (235, 60, 44, 255) if i == 0 else (236, 236, 230, 255)
        d.line([((cx + math.sin(a) * (r - 5)) * K, (cy - math.cos(a) * (r - 5)) * K), ((cx + math.sin(a) * r) * K, (cy - math.cos(a) * r) * K)], fill=col, width=int((1.4 if i % 4 == 0 else 0.8) * K))
    d.text(((cx - 21) * K, (cy - 3) * K), "E", font=font(6.5 * K), fill=(235, 60, 44, 255), anchor="mm")
    d.text(((cx + 21) * K, (cy - 3) * K), "F", font=font(6.5 * K), fill=(236, 236, 230, 255), anchor="mm")

    # lamp sprites, 24x24 each at y=128
    def cell(i):
        return (i * 24 + 12) * K, (128 + 12) * K

    g, b, rcol, amber = (60, 220, 90, 255), (70, 130, 255, 255), (240, 50, 40, 255), (250, 170, 30, 255)
    x, y = cell(0)   # left arrow
    d.polygon([(x - 9 * K, y), (x, y - 8 * K), (x, y - 3 * K), (x + 8 * K, y - 3 * K), (x + 8 * K, y + 3 * K), (x, y + 3 * K), (x, y + 8 * K)], fill=g)
    x, y = cell(1)   # right arrow
    d.polygon([(x + 9 * K, y), (x, y - 8 * K), (x, y - 3 * K), (x - 8 * K, y - 3 * K), (x - 8 * K, y + 3 * K), (x, y + 3 * K), (x, y + 8 * K)], fill=g)
    for i, col in ((2, b), (3, g)):   # high beam / dipped beam
        x, y = cell(i)
        d.pieslice([x - 8 * K, y - 7 * K, x + 6 * K, y + 7 * K], -90, 90, fill=col)
        for k in range(-2, 3):
            dy = k * 3 * K + (k * K if i == 3 else 0)
            d.line([(x - 9 * K, y + k * 3 * K), (x - 2 * K, y + dy)], fill=col, width=int(1.2 * K))
    x, y = cell(4)   # handbrake (!)
    d.ellipse([x - 7 * K, y - 7 * K, x + 7 * K, y + 7 * K], outline=rcol, width=int(1.6 * K))
    d.arc([x - 10 * K, y - 10 * K, x + 10 * K, y + 10 * K], 130, 230, fill=rcol, width=int(1.4 * K))
    d.arc([x - 10 * K, y - 10 * K, x + 10 * K, y + 10 * K], -50, 50, fill=rcol, width=int(1.4 * K))
    d.text((x, y), "!", font=font(10 * K), fill=rcol, anchor="mm")
    x, y = cell(5)   # low fuel pump
    d.rectangle([x - 6 * K, y - 7 * K, x + 2 * K, y + 8 * K], fill=amber)
    d.rectangle([x - 4 * K, y - 5 * K, x, y - 1 * K], fill=(16, 16, 18, 255))
    d.line([(x + 2 * K, y - 2 * K), (x + 6 * K, y), (x + 6 * K, y + 6 * K)], fill=amber, width=int(1.5 * K))
    x, y = cell(6)   # battery / ignition
    d.rectangle([x - 8 * K, y - 4 * K, x + 8 * K, y + 6 * K], outline=rcol, width=int(1.5 * K))
    d.rectangle([x - 6 * K, y - 7 * K, x - 3 * K, y - 4 * K], fill=rcol)
    d.rectangle([x + 3 * K, y - 7 * K, x + 6 * K, y - 4 * K], fill=rcol)
    d.text((x - 4 * K, y + 1 * K), "-", font=font(8 * K), fill=rcol, anchor="mm")
    d.text((x + 4 * K, y + 1 * K), "+", font=font(8 * K), fill=rcol, anchor="mm")
    x, y = cell(7)   # hazard triangle
    d.polygon([(x, y - 8 * K), (x + 9 * K, y + 7 * K), (x - 9 * K, y + 7 * K)], outline=rcol, width=int(1.6 * K))
    d.polygon([(x, y - 2 * K), (x + 4 * K, y + 4 * K), (x - 4 * K, y + 4 * K)], outline=rcol, width=int(1.0 * K))
    x, y = cell(8)   # wipers
    d.arc([x - 9 * K, y - 6 * K, x + 9 * K, y + 12 * K], 200, 340, fill=g, width=int(1.4 * K))
    d.line([(x, y + 8 * K), (x + 5 * K, y - 5 * K)], fill=g, width=int(1.4 * K))
    im = im.resize((256, 256), Image.LANCZOS)
    os.makedirs(os.path.join(ASSETS, "textures/gui"), exist_ok=True)
    im.save(os.path.join(ASSETS, "textures/gui/cluster.png"))


def gen_item_icons(det, paint):
    os.makedirs(os.path.join(ASSETS, "textures/item"), exist_ok=True)
    # two backgrounds: pixels that follow the background are outside the car
    shots = [np.asarray(render(scene(steer=0.5), det, paint, (5.2, 2.4, 5.6), (0, 0.55, 0), fov=24, W=512, H=512, bg=bg)).astype(int)
             for bg in ((150, 185, 225), (255, 0, 255))]
    a = shots[0]
    grad = (1 - 0.25 * np.linspace(0, 1, 512))[:, None]
    m = shots[1]
    key = (np.abs(m[..., 0] - 255 * grad) < 3) & (m[..., 1] < 2) & (np.abs(m[..., 2] - 255 * grad) < 3)
    rgba = np.dstack([a, np.where(key, 0, 255)]).astype(np.uint8)
    ys, xs = np.where(~key)
    box_ = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
    crop = Image.fromarray(rgba, "RGBA").crop(box_)
    side = max(crop.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(crop, ((side - crop.size[0]) // 2, (side - crop.size[1]) // 2))
    arr = np.asarray(sq).astype(float)
    k = side // 64 + 1
    pad = k * 64 - side
    arr = np.pad(arr, ((pad // 2, pad - pad // 2), (pad // 2, pad - pad // 2), (0, 0)))
    al = arr[..., 3:4] / 255
    pre = (arr[..., :3] * al).reshape(64, k, 64, k, 3).mean((1, 3))
    alm = al.reshape(64, k, 64, k, 1).mean((1, 3))
    rgb = np.where(alm > 0, pre / np.maximum(alm, 1e-6), 0)
    out = np.dstack([rgb, np.where(alm >= 0.5, 255, 0)]).astype(np.uint8)
    Image.fromarray(out, "RGBA").save(os.path.join(ASSETS, "textures/item/golf_gti.png"))
    Image.fromarray(out, "RGBA").resize((128, 128), Image.NEAREST).save(os.path.join(ASSETS, "icon.png"))
    # jerry can, drawn at 16x16 then kept crisp
    px = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(px)
    R1, R2, R3 = (176, 30, 28, 255), (214, 52, 44, 255), (118, 16, 18, 255)
    d.rectangle([3, 4, 12, 14], fill=R1, outline=R3)
    d.rectangle([4, 5, 5, 13], fill=R2)
    d.line([(6, 7), (10, 11)], fill=R3)
    d.line([(10, 7), (6, 11)], fill=R3)
    d.rectangle([4, 2, 8, 3], fill=R3)
    d.rectangle([5, 1, 7, 1], fill=R1)
    d.rectangle([10, 2, 12, 3], fill=(40, 40, 44, 255))
    d.point((11, 1), fill=(210, 190, 60, 255))
    px.save(os.path.join(ASSETS, "textures/item/fuel_canister.png"))
    # exhaust / tyre smoke puff frames
    os.makedirs(os.path.join(ASSETS, "textures/particle"), exist_ok=True)
    rng = np.random.default_rng(11)
    for i in range(4):
        n = 16
        yy, xx = np.mgrid[0:n, 0:n]
        dist = np.sqrt((xx - 7.5) ** 2 + (yy - 7.5) ** 2) + rng.normal(0, 0.9, (n, n))
        rad = 4.2 + i * 1.1
        a = np.clip((rad - dist) / 2.5, 0, 1) * (230 - i * 45)
        shade = 220 + rng.integers(-18, 18, (n, n))
        im = np.dstack([shade, shade, shade, a]).astype(np.uint8)
        Image.fromarray(im, "RGBA").save(os.path.join(ASSETS, f"textures/particle/smoke_{i}.png"))


def main():
    for sgn in (1, -1):
        paint_side(sgn)
    paint_front()
    paint_rear()
    paint_hood()
    paint_roof()
    paint_dash()
    paint_wheel()
    paint_misc()
    build_shell()
    build_greenhouse()
    build_interior()
    build_dynamic()
    build_lights()
    det, paint = compose_atlas()
    os.makedirs(os.path.join(ASSETS, "textures/entity"), exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    Image.fromarray(det, "RGBA").save(os.path.join(ASSETS, "textures/entity/golf_gti.png"))
    Image.fromarray(paint, "RGBA").save(os.path.join(ASSETS, "textures/entity/golf_gti_paint.png"))
    mesh = export_mesh()
    print("quads:", {k: len(v) // 23 for k, v in mesh["parts"].items()})
    print("anchors:", json.dumps(mesh["anchors"]))
    gen_cluster()
    gen_item_icons(det, paint)
    if "--no-preview" in sys.argv:
        return
    day = scene(steer=0.6)
    render(day, det, paint, (5.0, 2.2, 5.6), (0, 0.6, 0)).save(os.path.join(OUT, "preview_front.png"))
    render(scene(), det, paint, (-5.2, 2.4, -5.4), (0, 0.6, 0), tint=(0.1, 0.25, 0.7)).save(os.path.join(OUT, "preview_rear.png"))
    render(scene(), det, paint, (7.5, 0.75, 0), (0, 0.7, 0), fov=30).save(os.path.join(OUT, "preview_side.png"))
    night = scene(lights=("lt_park", "lt_low", "lt_high", "lt_left", "lt_brake", "lt_rev", "lt_dash"))
    night["beam"] = scene(lights=("beam_low", "beam_high"))["add"]
    render(night, det, paint, (5.0, 2.0, 5.6), (0, 0.5, 1.0), bg=(8, 10, 22), amb=0.28).save(os.path.join(OUT, "preview_night.png"))
    render(night, det, paint, (-4.6, 1.8, -5.2), (0, 0.6, 0), bg=(8, 10, 22), amb=0.28).save(os.path.join(OUT, "preview_night_rear.png"))
    render(scene(steer=0.3, wiper=30), det, paint, (SEATS[0][0], 1.13, -0.20), (0.2, 0.95, 2.0), fov=85).save(os.path.join(OUT, "preview_cockpit.png"))


if __name__ == "__main__":
    main()
