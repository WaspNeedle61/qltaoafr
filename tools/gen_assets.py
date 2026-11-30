#!/usr/bin/env python3
"""Procedurally builds the Golf GTI Mk2 mesh, textures, GUI art and icons.

Run from the repository root:  python3 tools/gen_assets.py   (add --no-preview to skip renders)
Geometry is authored in real metres and exported scaled by S so the car fits
Minecraft player proportions. Previews are written to tools/out/.
Axes: +x = car's left (driver side), +y up, +z forward.

Crash model: bonnet, bumper_front, bumper_rear, door_l, door_r and hatch are separate parts (P_paint = painted skin,
P = trim + inner skin, P_glass) with a P_center anchor, and the body behind them is finished (engine bay, valance and
crash bars, door jambs, boot aperture). wheel_bare is the rim without its tyre, brake the disc and hub.
--stripped regenerates only the model, atlases and the stripped-car / per-panel previews.
"""
import json, math, os, sys
from collections import defaultdict
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "src/main/resources/assets/golfgti")
OUT = os.path.join(ROOT, "tools/out")
S = 1.2            # world scale
ATLAS = 2048
SS = 3             # texture supersampling

# ---------------------------------------------------------------- atlas ----
panels = []


def pack():
    """MaxRects (best short side fit) packing of every panel; call once all panels exist."""
    free = [(0, 0, ATLAS, ATLAS)]
    used = 0
    for p in sorted(panels, key=lambda q: -q.w * q.h):
        best = None
        for fx, fy, fw, fh in free:
            if p.w <= fw and p.h <= fh:
                s = (min(fw - p.w, fh - p.h), max(fw - p.w, fh - p.h))
                if best is None or s < best[0]:
                    best = (s, fx, fy)
        assert best is not None, "atlas full at %dx%d (used %.0f%%)" % (p.w, p.h, 100 * used / ATLAS ** 2)
        p.x, p.y = best[1], best[2]
        used += p.w * p.h
        x0, y0, x1, y1 = p.x, p.y, p.x + p.w, p.y + p.h
        new = []
        for fx, fy, fw, fh in free:
            if x0 >= fx + fw or x1 <= fx or y0 >= fy + fh or y1 <= fy:
                new.append((fx, fy, fw, fh))
                continue
            if x0 > fx:
                new.append((fx, fy, x0 - fx, fh))
            if x1 < fx + fw:
                new.append((x1, fy, fx + fw - x1, fh))
            if y0 > fy:
                new.append((fx, fy, fw, y0 - fy))
            if y1 < fy + fh:
                new.append((fx, y1, fw, fy + fh - y1))
        free = [r for i, r in enumerate(new) if not any(j != i and new[j][0] <= r[0] and new[j][1] <= r[1] and new[j][0] + new[j][2] >= r[0] + r[2] and new[j][1] + new[j][3] >= r[1] + r[3] and (new[j] != r or j < i) for j in range(len(new)))]
    print("atlas fill: %.0f%%" % (100 * used / ATLAS ** 2))



class Panel:
    PAD = 2

    def __init__(self, w, h, base=(0, 0, 0, 0), mode="cutout"):
        self.w, self.h = int(w), int(h)
        w, h = self.w, self.h
        self.x = self.y = 0
        self.mode = mode
        self.det = Image.new("RGBA", (w * SS, h * SS), base)
        self.sh = Image.new("L", (w * SS, h * SS), 255)
        self.dd = ImageDraw.Draw(self.det)
        self.ds = ImageDraw.Draw(self.sh)
        self.map(0, 1, 0, 1)
        panels.append(self)

    @classmethod
    def metric(cls, wm, hm, ppm, a0, a1, b0, b1, flip=False, **kw):
        """Panel covering [a0,a1]x[b0,b1] world units at ppm pixels per metre."""
        p = cls(round(wm * ppm) + 2 * cls.PAD, round(hm * ppm) + 2 * cls.PAD, **kw)
        return p.map(a0, a1, b0, b1, flip)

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

    def c(self):
        return self.uv((self.a0 + self.a1) / 2, (self.b0 + self.b1) / 2)

    def ppm(self):
        return (self.w - 2 * self.PAD) * SS / abs(self.a1 - self.a0)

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
        self._dr(layer).ellipse([x - rr, y - rr, x + rr, y + rr], fill=fill, outline=outline, width=max(1, int(width)))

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


_fonts = {}


def font(px):
    px = max(6, int(px))
    if px not in _fonts:
        _fonts[px] = ImageFont.load_default(size=px)
    return _fonts[px]


def swatch(color, size=8, mode="cutout"):
    return Panel(size, size, base=color, mode=mode)


def noise_overlay(panel, amount, seed, grain=1):
    rng = np.random.default_rng(seed)
    arr = np.asarray(panel.det).astype(np.int16)
    n = rng.integers(-amount, amount + 1, size=(arr.shape[0] // (SS * grain) + 1, arr.shape[1] // (SS * grain) + 1, 1))
    n = np.repeat(np.repeat(n, SS * grain, 0), SS * grain, 1)[:arr.shape[0], :arr.shape[1]]
    arr[..., :3] = np.clip(arr[..., :3] + n, 0, 255)
    panel.det = Image.fromarray(arr.astype(np.uint8), "RGBA")
    panel.dd = ImageDraw.Draw(panel.det)


# ---------------------------------------------------------------- mesh -----
parts = defaultdict(list)

# Removable panels: P_paint (painted skin, culled), P (trim and inner skin), P_glass.
PANELS = ("bonnet", "bumper_front", "bumper_rear", "door_l", "door_r", "hatch")
SPLIT_KINDS = {"body_paint": "_paint", "body": "", "glass": "_glass"}


def mark():
    return {k: len(parts[k]) for k in SPLIT_KINDS}


def claim(m, panel, pred=None, kinds=None):
    """Move quads appended since mark m (optionally those passing pred(centroid, quad)) into the panel's parts."""
    for k in (kinds or SPLIT_KINDS):
        keep, moved = [], []
        for q in parts[k][m[k]:]:
            (moved if pred is None or pred(sum(q[0]) / 4, q) else keep).append(q)
        parts[k][m[k]:] = keep
        if moved:
            parts[panel + SPLIT_KINDS[k]].extend(moved)


def _vkey(v):
    return tuple(int(round(float(c) * 5000)) for c in v)


def shell(quads, depth, mat, part, skip_edge=None, tweak=None):
    """Inner skin `depth` behind outward-wound quads, plus a lip along every open edge."""
    acc = {}
    for p, uv, n in quads:
        for v in p:
            acc[_vkey(v)] = acc.get(_vkey(v), 0) + n
    off = {k: -(v / (np.linalg.norm(v) + 1e-9)) * depth for k, v in acc.items()}
    if tweak:
        off = {_vkey(p[i]): tweak(p[i], off[_vkey(p[i])]) for p, uv, n in quads for i in range(4)}
    edges = {}
    for p, uv, n in quads:
        o = [off[_vkey(v)] for v in p]
        quad(part, [p[i] + o[i] for i in (3, 2, 1, 0)], [mat.c()] * 4, -n)
        for i in range(4):
            a, b = p[i], p[(i + 1) % 4]
            ka, kb = _vkey(a), _vkey(b)
            if ka == kb:
                continue
            e = (min(ka, kb), max(ka, kb))
            edges.setdefault(e, [0, a, b])[0] += 1
    for cnt, a, b in edges.values():
        if cnt != 1 or (skip_edge and skip_edge(a, b)):
            continue
        oa, ob = off[_vkey(a)], off[_vkey(b)]
        quad(part, [a, b, b + ob, a + oa], [mat.c()] * 4)


def V(*a):
    return np.array(a, float)


def lerp(a, b, t):
    return a + (b - a) * t


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def smooth(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ip(x, xs, ys):
    return float(np.interp(x, xs, ys))


def quad(part, pts, uvs, out=None):
    p = [np.array(v, float) for v in pts]
    n = np.cross(p[1] - p[0], p[2] - p[0])
    if np.linalg.norm(n) < 1e-8:
        n = np.cross(p[2] - p[0], p[3] - p[0])
    if np.linalg.norm(n) < 1e-8:
        return None
    n = n / np.linalg.norm(n)
    uvs = [tuple(u) for u in uvs]
    if callable(out):
        out = out(sum(p) / 4)
    if out is not None and np.dot(n, np.array(out, float)) < 0:
        n, p, uvs = -n, p[::-1], uvs[::-1]
    parts[part].append((p, uvs, n))
    return n


def uvc(mat):
    c = mat.c()
    return lambda p: c


def proj(panel, a, b):
    """uv function projecting a point onto a panel using two axes ('x','y','z', or callables)."""
    idx = {"x": 0, "y": 1, "z": 2}
    fa = (lambda p: p[idx[a]]) if isinstance(a, str) else a
    fb = (lambda p: p[idx[b]]) if isinstance(b, str) else b
    return lambda p: panel.uv(fa(p), fb(p))


def grid(part, P, uvf, out=None, skip=None, rev=False, sel=None):
    """Quads over a (rows x cols) array of points. uvf(point)->uv, or a Panel/swatch."""
    if isinstance(uvf, Panel):
        uvf = uvc(uvf)
    nj, ni = len(P), len(P[0])
    for j in range(nj - 1):
        for i in range(ni - 1):
            if skip and skip(j, i):
                continue
            pts = [P[j][i], P[j][i + 1], P[j + 1][i + 1], P[j + 1][i]]
            if rev:
                pts = pts[::-1]
            uf = uvf
            if sel:
                uf = sel(sum(pts) / 4)
                uf = uvc(uf) if isinstance(uf, Panel) else uf
            quad(part, pts, [uf(p) for p in pts], out)


def poly(part, pts, uvf, out=None):
    """Quad (or triangle as a degenerate quad)."""
    if isinstance(uvf, Panel):
        uvf = uvc(uvf)
    if len(pts) == 3:
        pts = [pts[0], pts[1], pts[2], pts[2]]
    quad(part, pts, [uvf(p) for p in pts], out)


def fan(part, centre, ring, uvf, out=None, closed=True):
    if isinstance(uvf, Panel):
        uvf = uvc(uvf)
    n = len(ring)
    for i in range(n if closed else n - 1):
        a, b = ring[i], ring[(i + 1) % n]
        quad(part, [centre, a, b, b], [uvf(centre), uvf(a), uvf(b), uvf(b)], out)


def bridge(part, r0, r1, uvf, out=None, closed=True):
    """Quads between two equal-length rings."""
    if isinstance(uvf, Panel):
        uvf = uvc(uvf)
    n = len(r0)
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        pts = [r0[i], r0[j], r1[j], r1[i]]
        quad(part, pts, [uvf(p) for p in pts], out)


def box(part, lo, hi, mat, mats=None, skip=()):
    """Axis-aligned box. mat is a Panel/uv function; mats overrides per face key (+x,-x,+y,-y,+z,-z)."""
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
        if k in skip:
            continue
        m = (mats or {}).get(k, mat)
        if m is None:
            continue
        uf = uvc(m) if isinstance(m, Panel) else m
        quad(part, pts, [uf(p) for p in pts], n)


def cyl(part, c, axis, r0, r1, h, n, mat, caps=(True, True), phase=0.0, out_in=False):
    """Frustum along axis ('x','y','z') from c: radius r0 at 0 to r1 at +h."""
    ax = {"x": 0, "y": 1, "z": 2}[axis]
    a1, a2 = [i for i in range(3) if i != ax]
    c = np.array(c, float)

    def ring(r, off):
        pts = []
        for k in range(n):
            a = phase + 2 * math.pi * k / n
            p = c.copy()
            p[ax] += off
            p[a1] += r * math.cos(a)
            p[a2] += r * math.sin(a)
            pts.append(p)
        return pts

    r_a, r_b = ring(r0, 0), ring(r1, h)
    sgn = -1 if out_in else 1
    uf = uvc(mat) if isinstance(mat, Panel) else mat
    for i in range(n):
        j = (i + 1) % n
        pts = [r_a[i], r_a[j], r_b[j], r_b[i]]
        mid = sum(pts) / 4
        o = mid - c
        o[ax] = 0
        quad(part, pts, [uf(p) for p in pts], sgn * o)
    for flag, rr, sgn2 in ((caps[0], r_a, -1), (caps[1], r_b, 1)):
        if flag:
            ctr = c.copy()
            ctr[ax] += 0 if sgn2 < 0 else h
            o = np.zeros(3)
            o[ax] = sgn2
            fan(part, ctr, rr, uf, o)


def disc_pts(c, ax, r, n, phase=0.0):
    a1, a2 = [i for i in range(3) if i != ax]
    out = []
    for k in range(n):
        a = phase + 2 * math.pi * k / n
        p = np.array(c, float)
        p[a1] += r * math.cos(a)
        p[a2] += r * math.sin(a)
        out.append(p)
    return out


# ------------------------------------------------------------ dimensions ---
HW = 0.8325        # max half width
WZF, WZR, WY, WR = 1.19, -1.285, 0.29, 0.29      # axle z, wheel centre height, tyre radius
WX = 0.715         # wheel centre x
TW = 0.0925        # half tyre width
RA = 0.365         # arch radius
XIN = 0.56         # inner wheel-well wall
SILL = 0.20        # underside / sill bottom
N_ARCH = 14        # segments in each wheel-arch circle
BELT = 0.935       # belt line height
ROOFE = 1.375      # roof edge height
ROOFC = 1.405      # roof crown
ZS0, ZS1 = -1.76, 1.75      # end of the straight side wall
XE_F, XE_R = 0.69, 0.70     # half width of the flat nose / tail faces
FACE_Z_F, FACE_Z_R = 1.995, -1.995

SEATS = [(0.38, 0.275, -0.15), (-0.38, 0.275, -0.15), (0.36, 0.30, -1.05), (-0.36, 0.30, -1.05)]
STEER_PIVOT = (0.38, 0.85, 0.50)
STEER_TILT = 22.0
EXHAUST = (-0.45, 0.24, -2.02)

W_Y = [0.20, 0.26, 0.34, 0.50, 0.70, 0.77, 0.79, 0.82, 0.86, 0.935, 1.0]
W_X = [0.770, 0.808, 0.822, 0.8285, 0.8325, 0.8325, 0.8290, 0.8200, 0.8090, 0.7950, 0.775]


def w_prof(y):
    """half width of the lower body at height y (crease at 0.77-0.79)."""
    return ip(y, W_Y, W_X)


YT_Z = [-1.99, -1.86, -1.80, 0.60, 0.95, 1.5, 1.95, 2.0]
YT_Y = [0.915, 0.935, BELT, BELT, BELT, 0.848, 0.805, 0.80]


def yt(z):
    """height of the shoulder line (top edge of the lower body) at z."""
    return ip(z, YT_Z, YT_Y)


FRONT_Y = [0.20, 0.26, 0.30, 0.52, 0.545, 0.60, 0.75, 0.80, 0.85]
FRONT_Z = [1.955, 1.985, 1.995, 1.995, 1.967, 1.963, 1.953, 1.945, 1.935]
REAR_Y = [0.20, 0.26, 0.30, 0.52, 0.545, 0.60, 0.93, 0.94]
REAR_Z = [-1.955, -1.985, -1.995, -1.995, -1.975, -1.972, -1.865, -1.86]


def zf_prof(y):
    return ip(y, FRONT_Y, FRONT_Z)


def zr_prof(y):
    return ip(y, REAR_Y, REAR_Z)


def bump_x(y, z):
    """bumpers stand 12 mm proud and wrap round to the arches; sills and the rubbing strip stand a few mm proud."""
    bumper = 0.012 * smooth((abs(z) - 1.50) / 0.25) * (1 - smooth((y - 0.50) / 0.04))
    sill = 0.008 * (1 - smooth((y - 0.29) / 0.05)) * smooth((z - (WZR + RA)) / 0.06) * smooth(((WZF - RA) - z) / 0.06)
    strip = 0.004 * smooth((y - 0.520) / 0.01) * (1 - smooth((y - 0.595) / 0.005))
    return bumper + sill + strip


def arch_ybot(z):
    for wz in (WZF, WZR):
        dz = z - wz
        if abs(dz) < RA:
            return WY + math.sqrt(RA * RA - dz * dz)
    return SILL


# A / C pillar silhouette (z as function of height on the side glasshouse)
def zA(y):
    return 0.95 - (y - BELT) / (ROOFE - BELT) * 0.65


def zC(y):
    return -1.80 + (y - BELT) / (ROOFE - BELT) * 0.45


def xs(y):
    """half width of the glasshouse side at height y (tumblehome)."""
    t = clamp((y - BELT) / (ROOFE - BELT), 0, 1)
    return 0.783 - 0.183 * (0.35 * t + 0.65 * t * t)


def roof_y(x, z=0.0):
    return ROOFE + (ROOFC - ROOFE) * (1 - (x / 0.60) ** 2)


# ---------------------------------------------------------------- panels ---
def swp(color):
    return swatch(color)


P_SIDE = Panel.metric(3.98, 1.20, 420, -1.99, 1.99, 0.19, 1.39)
P_FRONT = Panel.metric(1.40, 0.68, 520, -0.70, 0.70, 0.19, 0.87)
P_REAR = Panel.metric(1.40, 0.78, 520, -0.70, 0.70, 0.19, 0.97, flip=True)
P_HOOD = Panel.metric(1.67, 1.07, 340, -0.835, 0.835, 0.90, 1.97)
P_ROOF = Panel.metric(1.24, 1.78, 340, -0.62, 0.62, -1.46, 0.32)
M_PAINT = swp((0, 0, 0, 0))
M_BLACK = swp((26, 26, 28, 255))
M_RUBBER = swp((12, 12, 13, 255))
M_UNDER = swp((18, 18, 19, 255))
M_CARPET = swp((36, 35, 38, 255))
M_TRIM = swp((44, 44, 48, 255))
M_CHROME = swp((196, 200, 206, 255))
M_DARKCH = swp((120, 124, 130, 255))
M_KNOB = swp((236, 236, 230, 255))
M_RED = swp((170, 20, 22, 255))
M_SEATSIDE = swp((30, 30, 33, 255))
M_ALLOY = swp((178, 182, 188, 255))
M_GREY = swp((74, 74, 78, 255))
M_LGREY = swp((120, 120, 124, 255))
M_HEADL = swp((78, 78, 82, 255))
P_GLASS = Panel(16, 16, base=(0, 0, 0, 0), mode="translucent")
P_MIRRORG = Panel.metric(0.16, 0.10, 400, 0, 1, 0, 1, base=(110, 135, 160, 255))
P_BEAM = Panel(64, 128, base=(0, 0, 0, 255), mode="emissive")
P_GLOW_R = Panel(64, 64, base=(0, 0, 0, 255), mode="emissive")      # radial white
P_GLOW_A = Panel(32, 32, base=(0, 0, 0, 255), mode="emissive")      # amber
P_GLOW_RED = Panel(32, 32, base=(0, 0, 0, 255), mode="emissive")
P_GLOW_W = Panel(32, 32, base=(0, 0, 0, 255), mode="emissive")


P_SIDE.flip = True    # image shows the left flank as seen from outside; the right flank reuses it at the same z


def uv_sidep(p):
    return P_SIDE.uv(p[2], p[1])


P_WHEEL = Panel.metric(0.58, 0.58, 480, -0.29, 0.29, -0.29, 0.29, base=(14, 14, 15, 255))
P_TREAD = Panel(96, 64, base=(20, 20, 21, 255)).map(0, 1, 0, 1)
P_BRAKE = Panel.metric(0.28, 0.28, 400, -0.14, 0.14, -0.14, 0.14, base=(110, 108, 106, 255))
P_HUB = Panel.metric(0.044, 0.044, 1000, -0.022, 0.022, -0.022, 0.022, base=(196, 200, 206, 255))
P_LAMP = Panel.metric(0.12, 0.12, 700, -0.06, 0.06, -0.06, 0.06, base=(60, 60, 64, 255))
P_ROUNDEL = Panel.metric(0.08, 0.08, 900, -0.04, 0.04, -0.04, 0.04, base=(30, 60, 120, 255))
P_PLATE_F = Panel.metric(0.52, 0.11, 900, -0.26, 0.26, 0.0, 0.11, base=(235, 235, 225, 255))
P_PLATE_R = Panel.metric(0.52, 0.11, 900, -0.26, 0.26, 0.0, 0.11, base=(235, 200, 40, 255))
P_TAIL = Panel.metric(0.27, 0.22, 800, 0.43, 0.70, 0.64, 0.86, base=(120, 10, 14, 255))
M_AMBER = swp((220, 130, 20, 255))
M_AMBERD = swp((170, 95, 16, 255))

# interior panels
P_CLUSTER = Panel.metric(0.40, 0.18, 900, -0.20, 0.20, -0.09, 0.09, flip=True, base=(8, 8, 9, 255))
P_CLUSTER_G = Panel.metric(0.40, 0.18, 900, -0.20, 0.20, -0.09, 0.09, flip=True, base=(0, 0, 0, 255), mode="emissive")
P_RADIO = Panel.metric(0.34, 0.30, 600, -0.17, 0.17, 0.0, 0.30, flip=True, base=(24, 24, 26, 255))
P_GLOVE = Panel.metric(0.46, 0.20, 420, -0.23, 0.23, 0.0, 0.20, flip=True, base=(38, 38, 41, 255))
P_DASHTOP = Panel.metric(1.58, 0.36, 300, -0.79, 0.79, 0.58, 0.94, flip=True, base=(34, 34, 37, 255))
P_DASHFACE = Panel.metric(1.58, 0.50, 320, -0.79, 0.79, 0.40, 0.96, flip=True, base=(38, 38, 41, 255))
P_TARTAN = Panel.metric(0.48, 0.60, 350, -0.24, 0.24, -0.30, 0.30, base=(40, 40, 44, 255))
P_DOOR = Panel.metric(1.44, 0.70, 300, -0.62, 0.82, 0.25, 0.95, base=(36, 36, 40, 255))
P_CARPET = Panel(144, 256, base=(34, 33, 36, 255)).map(-0.8, 0.8, -1.9, 1.0)
P_HEADL = Panel(96, 96, base=(92, 90, 86, 255))
P_GRILLE = Panel(64, 64, base=(24, 24, 26, 255))
P_KNOB = Panel.metric(0.044, 0.044, 1400, -0.022, 0.022, -0.022, 0.022, base=(236, 236, 230, 255))
M_DASH = swp((38, 38, 41, 255))
M_PLAS = swp((30, 30, 33, 255))
M_PLAS2 = swp((52, 52, 56, 255))
M_BELT = swp((22, 22, 24, 255))
M_REDB = swp((190, 24, 28, 255))
M_LEATHER = swp((22, 22, 23, 255))
M_VISOR = swp((70, 68, 64, 255))
M_ORANGE = swp((240, 90, 20, 255))
M_PILLAR = swp((44, 44, 48, 255))
M_PRIMER = swp((62, 62, 66, 255))        # inner skins of the removable panels
M_PRIMERL = swp((104, 102, 100, 255))    # crash bars, brackets, bare metal
M_ENG = swp((126, 124, 120, 255))        # engine block / gearbox casting
M_ENGD = swp((52, 50, 48, 255))
M_BATT = swp((24, 34, 54, 255))
M_HOSE = swp((16, 16, 18, 255))
M_COOLANT = swp((190, 196, 205, 255))
M_RAD = swp((30, 30, 33, 255))
M_ORANGEH = swp((200, 110, 24, 255))


# ================================================================ BODY ====
def inset(y, z):
    return 0.012 * smooth((y - (yt(z) - 0.045)) / 0.045)


def side_pt(z, yrow):
    y = clamp(yrow, arch_ybot(z), yt(z))
    return V(w_prof(y) + bump_x(y, z) - inset(y, z), y, z)


def corner_pt(front, phi, yrow):
    zend = zf_prof if front else zr_prof
    xe = XE_F if front else XE_R
    zs = ZS1 if front else ZS0
    z = zs + (zend(yrow) - zs) * math.sin(phi)
    y = clamp(yrow, SILL, yt(z))
    z = zs + (zend(y) - zs) * math.sin(phi)
    w = w_prof(y) + bump_x(y, z) - inset(y, z)
    return V(xe + (w - xe) * math.cos(phi), y, z)


def arch_ticks(wz, n=N_ARCH):
    ts = [wz - RA - 0.003]
    for k in range(n + 1):
        ts.append(wz + RA * math.cos(math.pi - math.pi * k / n))
    ts.append(wz + RA + 0.003)
    return ts


DOOR_Z0, DOOR_Z1 = -0.56, 0.80      # door shut lines (rear, front); door bottom edge at y = DOOR_Y0
DOOR_Y0 = 0.322
BUMP_Y = 0.545                      # top of both bumpers
BUMP_ZF, BUMP_ZR = WZF + RA + 0.003, WZR - RA - 0.003     # where the bumper wrap meets the wheel arches
TUB_Y = [0.20, 0.235, 0.29, 0.322, 0.40, 0.52, 0.53, 0.545, 0.595, 0.60, 0.70, 0.77, 0.80, 0.86, 0.935]
# greenhouse side breakpoints (z) per row y: A, A-in, glass, door-glass end, B, B-in, quarter start, quarter end, C-in, C
YG = [BELT, 0.962, 0.985, 1.07, 1.16, 1.25, 1.32, 1.345, ROOFE]
ROWD = [0, 0, 1, 1, 1, 1, 1, 0, 0]
GLASS_D = 0.012


def side_breaks(y):
    a = zA(y)
    c = zC(y)
    return [a, a - 0.045, a - 0.060, -0.520, -0.535, -0.705, -0.720, c + 0.20, c + 0.185, c]


COLD = [0, 0, 1, 1, 0, 0, 1, 1, 0, 0]
SIDE_CLS = {
    "mid": "PSGSKSGSP",
    "seal": "PSSSKSSSP",
    "paint": "PPPPKPPPP",
}
BAND_CLS = ["paint", "seal", "mid", "mid", "mid", "mid", "seal", "paint"]


def tub_z_ticks():
    zs = list(np.linspace(ZS0, WZR - RA - 0.003, 4))[:-1]
    zs += arch_ticks(WZR)
    zs += [-0.72, -0.705, -0.535, -0.52]
    zs += arch_ticks(WZF)
    zs += [0.89, 0.905, 0.95, -1.60, -1.615, -1.80, DOOR_Z0, DOOR_Z1]
    zs += list(np.linspace(WZF + RA + 0.003, ZS1, 4))[1:]
    zs = sorted(zs)
    out = [zs[0]]
    for z in zs[1:]:
        if z - out[-1] > 0.0009:
            out.append(z)
    return out


def tub_out(c):
    return V(c[0] - clamp(c[0], -0.5, 0.5), 0.0, c[2] - clamp(c[2], ZS0, ZS1))


def build_tub():
    cols = []
    for k in range(7):
        cols.append(("cr", math.pi / 2 * (1 - k / 6)))      # rear arc: phi 90 .. 0  (face end -> side)
    for z in tub_z_ticks():
        cols.append(("s", z))
    for k in range(1, 7):
        cols.append(("cf", math.pi / 2 * (k / 6)))          # front arc: phi 0 .. 90 (side -> face end)
    # note: arc index 0 (phi=90) is the face end; rear arc runs phi 90 -> 0 so z increases towards the side
    def vtx(col, y):
        kind, p = col
        if kind == "s":
            return side_pt(p, y)
        return corner_pt(kind == "cf", p, y)

    P = [[vtx(c, y) for c in cols] for y in TUB_Y]
    for sgn in (1, -1):
        Q = [[V(sgn * v[0], v[1], v[2]) for v in row] for row in P]
        grid("body_paint", Q, uv_sidep, out=tub_out)
    return P


def bulge(x, xe):
    return 0.015 * (1 - (x / xe) ** 2)


def rbox(x, y, x0, x1, y0, y1, d, r):
    t = min(x - x0, x1 - x, y - y0, y1 - y) / r
    return d * clamp(t, 0.0, 1.0)


def face_disp_front(x, y):
    x = abs(x)
    d = 0.0
    d -= rbox(x, y, -9, 0.40, 0.40, 0.47, 0.024, 0.01)                 # lower intake
    d -= rbox(x, y, 0.39, 0.51, 0.63, 0.75, 0.04, 0.01)                # inner lamp pocket
    d -= rbox(x, y, 0.525, 0.645, 0.63, 0.75, 0.04, 0.01)              # outer lamp pocket
    d -= rbox(x, y, -9, 0.31, 0.63, 0.75, 0.03, 0.01)                  # grille
    return d


FRONT_XT = [0.0, 0.15, 0.30, 0.31, 0.39, 0.40, 0.50, 0.51, 0.525, 0.535, 0.635, 0.645, XE_F]
FRONT_YT = [0.20, 0.26, 0.30, 0.40, 0.41, 0.46, 0.47, 0.52, 0.545, 0.63, 0.64, 0.74, 0.75, 0.805]


def build_face(front):
    xe = XE_F if front else XE_R
    xt = FRONT_XT if front else REAR_XT
    yt_ = FRONT_YT if front else REAR_YT
    sgn_z = 1 if front else -1
    xs_ = sorted(set([-x for x in xt] + list(xt)))
    ytop = yt(zf_prof(0.8)) if front else 0.935
    zprof = zf_prof if front else zr_prof
    dispf = face_disp_front if front else face_disp_rear
    P = []
    for y in yt_:
        y2 = min(y, ytop)
        P.append([V(x, y2, zprof(y2) - sgn_z * (bulge(x, xe) - dispf(x, y2))) for x in xs_])
    uvp = proj(P_FRONT if front else P_REAR, "x", "y")
    grid("body_paint", P, uvp, out=(0, 0, sgn_z))
    return P


def face_disp_rear(x, y):
    x = abs(x)
    d = 0.0
    d -= rbox(x, y, 0.43, 0.70, 0.64, 0.86, 0.03, 0.01)                # tail lamp pocket
    d -= rbox(x, y, -9, 0.26, 0.605, 0.695, 0.015, 0.01)               # plate recess
    return d


REAR_XT = [0.0, 0.25, 0.26, 0.43, 0.44, XE_R]
REAR_YT = [0.20, 0.26, 0.30, 0.52, 0.545, 0.605, 0.615, 0.685, 0.695, 0.64, 0.65, 0.85, 0.86, 0.935]
REAR_YT = sorted(set(REAR_YT))


def bonnet_rows():
    rows = []
    for k in range(7):
        phi = math.pi / 2 * (1 - k / 6)
        v = corner_pt(True, phi, yt(1.9))
        rows.append((v[2], v[0], v[1]))
    for z in (1.6, 1.45, 1.3, 1.15, 1.0, 0.95):
        y = yt(z)
        rows.append((z, w_prof(y) + bump_x(y, z) - inset(y, z), y))
    return rows


def build_bonnet():
    rows = bonnet_rows()
    cs = [-1 + 2 * i / 10 for i in range(11)]
    P = []
    for z, xb, y0 in rows:
        cr = ip(z, [0.95, 1.5], [0.010, 0.028]) * smooth((rows[0][0] - z) / 0.06)
        P.append([V(c * xb, y0 + cr * (1 - c * c), z) for c in cs])
    grid("body_paint", P, proj(P_HOOD, "x", "z"), out=(0, 1, 0))
    return P


def build_cowl():
    # black plenum strip between bonnet and windscreen
    z0, z1 = 0.95, 0.905
    cs = [-1 + 2 * i / 10 for i in range(11)]
    P = []
    for z in (z0, z1):
        y = BELT + 0.010
        P.append([V(c * 0.783, y + 0.01 * (1 - c * c), z) for c in cs])
    grid("body", P, M_BLACK, out=(0, 1, 0))


# ============================================================ GLASSHOUSE ==
def window_grid(B, cls_rows, rowd, cold, inward, outward, pu, paint_part="body_paint"):
    """B[j][k]: surface points. cls_rows[b]: string of cell classes P(aint) S(eal) G(lass) K(black) per column.
    Rows/cols flagged in rowd/cold are recessed by GLASS_D along `inward`."""
    nj, nk = len(B), len(B[0])
    Q = [[B[j][k] + inward * (GLASS_D * rowd[j] * cold[k]) for k in range(nk)] for j in range(nj)]
    for b in range(nj - 1):
        for c in range(nk - 1):
            cl = cls_rows[b][c]
            pts = [Q[b][c], Q[b][c + 1], Q[b + 1][c + 1], Q[b + 1][c]]
            if cl == "P":
                quad(paint_part, pts, [pu(p) for p in pts], outward)
                quad("body", [p + inward * 0.03 for p in pts], [M_PILLAR.c()] * 4, -outward)
            elif cl == "G":
                quad("glass", pts, [P_GLASS.c()] * 4, outward)
            elif cl == "S":
                quad("body", pts, [M_RUBBER.c()] * 4, outward)
            else:
                quad("body", pts, [M_BLACK.c()] * 4, outward)


def build_side_glasshouse():
    for sgn in (1, -1):
        B = []
        for y in YG:
            B.append([V(sgn * xs(y), y, z) for z in side_breaks(y)])
        cls = [SIDE_CLS[b] for b in BAND_CLS]
        window_grid(B, cls, ROWD, COLD, V(-sgn, 0, 0), V(sgn, 0.2, 0), uv_sidep)


def edge_cols(xe, pw1=0.045, pw2=0.06, ng=9):
    a1 = 1 - pw1 / xe
    a2 = 1 - pw2 / xe
    g = [-a2 + 2 * a2 * i / ng for i in range(ng + 1)]
    return [-1, -a1] + g + [a1, 1]


def build_windscreen(front=True):
    rows = []
    for j, y in enumerate(YG):
        s = (y - BELT) / (ROOFE - BELT)
        xe = xs(y)
        zedge = zA(y) if front else zC(y)
        row = []
        for c in edge_cols(xe):
            cr = (0.010 + 0.020 * s) * (1 - c * c)
            bul = 0.035 * (1 - c * c) * (0.5 + 0.5 * s)
            z = zedge + bul if front else zedge - bul
            row.append(V(c * xe, y + cr, z))
        rows.append(row)
    ng = len(rows[0])
    colflags = [0, 0] + [1] * (ng - 4) + [0, 0]
    cl_mid = "P" + "S" + "G" * (ng - 5) + "S" + "P"
    cl_seal = "P" + "S" * (ng - 3) + "P"
    if front:
        cls = ["K" * (ng - 1), cl_seal, cl_mid, cl_mid, cl_mid, cl_mid, cl_seal, "P" * (ng - 1)]
        outward = V(0, 0.83, 0.56)
    else:
        cls = ["P" * (ng - 1), cl_seal, cl_mid, cl_mid, cl_mid, cl_mid, cl_seal, "P" * (ng - 1)]
        outward = V(0, 0.72, -0.69)
    window_grid(rows, cls, ROWD, colflags, -outward / np.linalg.norm(outward), outward, uv_sidep)
    return rows


def roof_z(x, front):
    c = 1 - (x / 0.60) ** 2
    return (0.30 + 0.035 * c) if front else (-1.35 - 0.035 * c)


def build_roof():
    cs = [-1 + 2 * i / 10 for i in range(11)]
    us = [0, 0.04, 0.2, 0.4, 0.6, 0.8, 0.96, 1.0]
    P = []
    for u in us:
        row = []
        for c in cs:
            x = c * 0.60
            z = lerp(roof_z(x, True), roof_z(x, False), u)
            row.append(V(x, roof_y(x), z))
        P.append(row)
    grid("body_paint", P, proj(P_ROOF, "x", "z"), out=(0, 1, 0))
    return P


def build_deck_strips():
    cs = [-1 + 2 * i / 12 for i in range(13)]
    P = []
    for z in (-1.862, -1.80):
        P.append([V(c * 0.783, BELT + 0.004 * (1 - c * c), z) for c in cs])
    grid("body_paint", P, uv_sidep, out=(0, 1, 0))


# ====================================================== UNDERBODY / WHEELS =
def tub_xb(z, y=SILL):
    """x of the lower body outline at height y and position z."""
    if ZS0 <= z <= ZS1:
        return side_pt(z, y)[0]
    front = z > ZS1
    zs = ZS1 if front else ZS0
    xe = XE_F if front else XE_R
    zend = zf_prof(y) if front else zr_prof(y)
    s = clamp((z - zs) / (zend - zs), 0, 1)
    ph = math.asin(s)
    w = w_prof(y) + bump_x(y, z)
    return xe + (w - xe) * math.cos(ph)


def build_underbody():
    zt = sorted(set([-1.88, -1.80] + arch_ticks(WZR, 8) + [-0.6, -0.2, 0.2, 0.6] + arch_ticks(WZF, 8) + [1.80, 1.88]))
    # central pan across the full length
    for sgn in (1, -1):
        P = []
        for z in zt:
            xb = tub_xb(z)
            xi = XIN if (abs(z - WZF) < RA or abs(z - WZR) < RA) else xb
            xi = min(xi, xb)
            P.append([V(0.0, SILL, z), V(sgn * xi * 0.5, SILL, z), V(sgn * xi, SILL, z)])
        grid("body", P, M_UNDER, out=(0, -1, 0))
        # sill undersides in front of / between / behind the arches
        for z0, z1 in ((-1.88, WZR - RA), (WZR + RA, WZF - RA), (WZF + RA, 1.88)):
            zs = [z0 + (z1 - z0) * k / 2 for k in range(3)]
            P = [[V(sgn * XIN, SILL, z), V(sgn * tub_xb(z), SILL, z)] for z in zs]
            grid("body", P, M_UNDER, out=(0, -1, 0))
    # wheel wells
    for wz in (WZF, WZR):
        angs = [math.pi * k / 10 for k in range(11)]
        for sgn in (1, -1):
            P = []
            for xr in (0.0, 1.0):
                row = []
                for a in angs:
                    z = wz + RA * math.cos(a)
                    y = WY + RA * math.sin(a)
                    xo = tub_xb(z, max(y, SILL))
                    row.append(V(sgn * lerp(xo, XIN, xr), y, z))
                P.append(row)
            grid("body", P, M_UNDER, out=lambda c, wz=wz: V(0, WY, wz) - c)
            # inner wall
            zsx = [wz + RA * math.cos(a) for a in angs]
            W = []
            for t in (0.0, 0.5, 1.0):
                W.append([V(sgn * XIN, lerp(SILL, arch_ybot(z), t) if abs(z - wz) < RA else SILL, z) for z in zsx])
            grid("body", W, M_UNDER, out=(-sgn, 0, 0))
            # splash-guard lip at the front/back of the well down to the sill
            for ze in (wz - RA - 0.003, wz + RA + 0.003):
                P = [[V(sgn * XIN, SILL, ze), V(sgn * tub_xb(ze), SILL, ze)],
                     [V(sgn * XIN, WY, ze), V(sgn * tub_xb(ze), WY, ze)]]
                grid("body", P, M_UNDER, out=(0, 0, 1 if ze > wz else -1))


def build_flares():
    """Black GTI arch extensions standing proud of the wing."""
    prof = [(0.045, 0.0), (0.004, 0.022), (-0.004, 0.016), (-0.004, 0.0)]
    for wz in (WZF, WZR):
        angs = [math.pi - math.pi * k / N_ARCH for k in range(N_ARCH + 1)]
        for sgn in (1, -1):
            P = []
            for off, dx in prof:
                row = []
                for a in angs:
                    r = RA + off
                    z = wz + r * math.cos(a)
                    y = WY + r * math.sin(a)
                    row.append(V(sgn * (tub_xb(z, clamp(y, SILL + 0.02, 0.9)) + dx), y, z))
                P.append(row)
            grid("body", P, M_BLACK, out=lambda c, sgn=sgn: V(sgn, 0.3, 0))

# ------------------------------------------------------------------- wheel --
def lathe(part, prof, n, uvf, out_sign=1):
    """Revolve an (x, r) profile about the x axis; uvf(point, ring, k, dk, n) -> uv."""
    rings = []
    for x, r in prof:
        rings.append([V(x, r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)) for k in range(n)])
    for i in range(len(rings) - 1):
        a, b = rings[i], rings[i + 1]
        (xa, ra), (xb, rb) = prof[i], prof[i + 1]
        for k in range(n):
            j = (k + 1) % n
            pts = [a[k], a[j], b[j], b[k]]
            mid = sum(pts) / 4
            radial = V(0, mid[1], mid[2])
            radial = radial / (np.linalg.norm(radial) + 1e-9)
            nv = V(1.0, 0, 0) * (rb - ra) + radial * (-(xb - xa))
            quad(part, pts, [uvf(p, i, k, dk, n) for p, dk in zip(pts, (0, 1, 1, 0))], nv * out_sign)


def build_wheel():
    n = 20
    sw = lambda p, i, k, dk, nn: P_WHEEL.uv(p[2], p[1])
    flat = lambda m: (lambda p, i, k, dk, nn: m.c())

    def tread_uv(p, i, k, dk, nn):
        u = (k % 4 + dk) / 4.0
        return P_TREAD.uv(u, clamp(p[0] / 0.075, -1, 1) * 0.5 + 0.5)

    half = [(0.074, 0.188), (0.088, 0.203), (0.0925, 0.232), (0.089, 0.262), (0.078, 0.282), (0.060, 0.290)]
    lathe("wheel", half[:5], n, sw)
    lathe("wheel", [half[4], half[5], (0.0, 0.290), (-0.060, 0.290), (-0.078, 0.282)], n, tread_uv)
    lathe("wheel", [(-0.078, 0.282), (-0.0925, 0.232), (-0.074, 0.188)], n, sw)
    n_tyre = len(parts["wheel"])
    # rim lip, barrel and dish
    lathe("wheel", [(0.074, 0.188), (0.083, 0.178), (0.060, 0.168)], n, flat(M_ALLOY), -1)
    lathe("wheel", [(0.060, 0.168), (-0.074, 0.180), (-0.074, 0.188)], n, flat(M_DARKCH), -1)
    lathe("wheel", [(-0.030, 0.170), (-0.030, 0.060)], n, flat(M_GREY), -1)
    # vented, drilled brake disc with its hat
    n_disc0 = len(parts["wheel"])
    lathe("wheel", [(0.008, 0.140), (0.008, 0.075)], n, lambda p, i, k, dk, nn: P_BRAKE.uv(p[2], p[1]), -1)
    lathe("wheel", [(0.008, 0.140), (-0.010, 0.140)], n, flat(M_DARKCH))
    lathe("wheel", [(-0.010, 0.075), (0.030, 0.058), (0.030, 0.045)], 10, flat(M_GREY))
    n_disc1 = len(parts["wheel"])
    # five twin alloy spokes
    for s in range(5):
        a0 = 2 * math.pi * s / 5 + math.pi / 2
        d = V(0, math.cos(a0), math.sin(a0))
        t = V(0, -math.sin(a0), math.cos(a0))
        for off in (-0.017, 0.017):
            r0, r1, w0, w1 = 0.050, 0.176, 0.016, 0.022
            c0 = d * r0 + t * off * 1.4
            c1 = d * r1 + t * off * 1.1
            xt0, xt1, xb0, xb1 = 0.052, 0.066, 0.030, 0.050
            top = [c0 - t * w0 + V(xt0, 0, 0), c0 + t * w0 + V(xt0, 0, 0), c1 + t * w1 + V(xt1, 0, 0), c1 - t * w1 + V(xt1, 0, 0)]
            quad("wheel", top, [M_ALLOY.c()] * 4, (1, 0, 0))
            for st in (-1, 1):
                side = [c0 + t * w0 * st + V(xt0, 0, 0), c1 + t * w1 * st + V(xt1, 0, 0), c1 + t * w1 * st + V(xb1, 0, 0), c0 + t * w0 * st + V(xb0, 0, 0)]
                quad("wheel", side, [M_DARKCH.c()] * 4, t * st)
    # centre cap with VW roundel, wheel nuts
    lathe("wheel", [(0.052, 0.050), (0.074, 0.040), (0.078, 0.0)], 10, flat(M_CHROME), -1)
    r = 0.022
    quad("wheel", [V(0.0785, -r, -r), V(0.0785, -r, r), V(0.0785, r, r), V(0.0785, r, -r)],
         [P_HUB.uv(-r, -r), P_HUB.uv(r, -r), P_HUB.uv(r, r), P_HUB.uv(-r, r)], (1, 0, 0))
    for k in range(5):
        a = 2 * math.pi * k / 5 + 0.3
        cyl("wheel", V(0.052, 0.060 * math.cos(a), 0.060 * math.sin(a)), "x", 0.008, 0.008, 0.012, 5, M_DARKCH, caps=(False, True))
    # rim without its tyre, and the disc / hub left behind when a wheel is torn off
    parts["wheel_bare"] = list(parts["wheel"][n_tyre:])
    parts["tyre"] = list(parts["wheel"][:n_tyre])
    parts["brake"] = list(parts["wheel"][n_disc0:n_disc1])
    lathe("brake", [(0.030, 0.045), (0.036, 0.040), (0.036, 0.0)], 10, flat(M_DARKCH), -1)
    for k in range(5):
        a = 2 * math.pi * k / 5 + 0.3
        cyl("brake", V(0.036, 0.030 * math.cos(a), 0.030 * math.sin(a)), "x", 0.006, 0.006, 0.026, 5, M_CHROME, caps=(False, True))


# ======================================================== EXTERIOR DETAIL ==
def face_z(front, x, y):
    xe = XE_F if front else XE_R
    if front:
        return zf_prof(y) - (bulge(x, xe) - face_disp_front(x, y))
    return zr_prof(y) + (bulge(x, xe) - face_disp_rear(x, y))


def dome(part, cx, cy, z0, r, depth, nr, ns, uvf, sgn=1, zoff=0.0, out=None):
    """Shallow dome facing +z (sgn=1) or -z; z0 is the rim height."""
    rings = []
    for i in range(1, nr + 1):
        rr = r * i / nr
        z = z0 + sgn * (depth * (1 - (rr / r) ** 2) + zoff)
        rings.append([V(cx + rr * math.cos(2 * math.pi * k / ns), cy + rr * math.sin(2 * math.pi * k / ns), z) for k in range(ns)])
    centre = V(cx, cy, z0 + sgn * (depth + zoff))
    o = (0, 0, sgn)
    fan(part, centre, rings[0], uvf, o)
    for i in range(nr - 1):
        bridge(part, rings[i], rings[i + 1], uvf, o)
    return rings[-1]


def ring_flat(part, cx, cy, z, r0, r1, ns, mat, sgn=1, z1=None):
    a = [V(cx + r0 * math.cos(2 * math.pi * k / ns), cy + r0 * math.sin(2 * math.pi * k / ns), z) for k in range(ns)]
    b = [V(cx + r1 * math.cos(2 * math.pi * k / ns), cy + r1 * math.sin(2 * math.pi * k / ns), z if z1 is None else z1) for k in range(ns)]
    bridge(part, a, b, mat, (0, 0, sgn))


def build_headlamps():
    yc = 0.69
    for sgn in (1, -1):
        for xc, kind in ((0.585, "outer"), (0.45, "inner")):
            x = sgn * xc
            zb = face_z(True, xc, yc)
            uvl = lambda p, x=x: P_LAMP.uv(p[0] - x, p[1] - yc)
            dome("body", x, yc, zb + 0.026, 0.050, 0.010, 2, 12, uvl)
            ring_flat("body", x, yc, zb + 0.033, 0.050, 0.060, 12, M_DARKCH, 1, z1=zb + 0.028)
            glow_uv = lambda p, x=x: P_GLOW_R.uv((p[0] - x) / 0.05, (p[1] - yc) / 0.05)
            if kind == "outer":
                dome("lt_low", x, yc, zb + 0.026, 0.050, 0.010, 2, 12, glow_uv, 1, 0.003)
                dome("lt_park", x, yc - 0.03, zb + 0.026 + 0.0095, 0.012, 0.001, 1, 8, lambda p, x=x: P_GLOW_R.uv((p[0] - x) / 0.012, (p[1] - yc + 0.03) / 0.012), 1, 0.004)
            else:
                dome("lt_high", x, yc, zb + 0.026, 0.050, 0.010, 2, 12, glow_uv, 1, 0.003)


def build_grille_badge():
    zg = face_z(True, 0.0, 0.69)
    r = 0.036
    ring = disc_pts((0, 0.692, zg + 0.008), 2, r, 16)
    c = V(0, 0.692, zg + 0.008)
    uvr = lambda p: P_ROUNDEL.uv(p[0], p[1] - 0.692)
    fan("body", c, ring, uvr, (0, 0, 1))
    ring_b = disc_pts((0, 0.692, zg), 2, r + 0.004, 16)
    bridge("body", ring_b, ring, M_CHROME, (0, 0, 1))
    # GTI badge bar on the grille's right-hand end
    box("body", (-0.255, 0.672, zg), (-0.185, 0.707, zg + 0.005), M_BLACK)


def build_front_extras():
    # indicator lenses in the bumper ends, number plate
    for sgn in (1, -1):
        for part, mat, uvg in (("body", M_AMBER, None),):
            x0, x1 = 0.50, 0.65
            y0, y1 = 0.405, 0.465
            zc = face_z(True, 0.58, 0.43)
            P = []
            for y in (y0, (y0 + y1) / 2, y1):
                P.append([V(sgn * x, y, face_z(True, x, y) + 0.007 + 0.003 * (1 - abs(2 * (y - y0) / (y1 - y0) - 1) ** 2)) for x in (x0, (x0 + x1) / 2, x1)])
            grid("body", P, M_AMBER, out=(0, 0, 1))
            gl = [[p + V(0, 0, 0.003) for p in row] for row in P]
            grid("lt_left" if sgn > 0 else "lt_right", gl, lambda p: P_GLOW_A.c(), out=(0, 0, 1))
            box("body", (min(sgn * x0, sgn * x1) - 0.005, y0 - 0.006, zc - 0.012), (max(sgn * x0, sgn * x1) + 0.005, y1 + 0.006, zc + 0.002), M_BLACK, skip=("+z",))
    # plate
    P = [[V(x, y, face_z(True, x, y) + 0.006) for x in (-0.26, 0, 0.26)] for y in (0.285, 0.395)]
    P_PLATE_F.map(-0.26, 0.26, 0.285, 0.395)
    grid("body", P, proj(P_PLATE_F, "x", "y"), out=(0, 0, 1))
    grid("body", [[p + V(0, 0, -0.003) for p in row] for row in P], M_BLACK, out=(0, 0, -1))
    # side repeaters on the front wings
    for sgn in (1, -1):
        for part in ("body",):
            xw = side_pt(0.87, 0.73)[0]
            box("body", (sgn * xw - (0.0 if sgn > 0 else 0.006), 0.718, 0.845), (sgn * xw + (0.006 if sgn > 0 else 0.0), 0.742, 0.895), M_AMBER)
        xw = side_pt(0.87, 0.73)[0] + 0.0085
        poly("lt_left" if sgn > 0 else "lt_right", [V(sgn * xw, 0.718, 0.845), V(sgn * xw, 0.718, 0.895), V(sgn * xw, 0.742, 0.895), V(sgn * xw, 0.742, 0.845)], lambda p: P_GLOW_A.c(), (sgn, 0, 0))


def build_tail_lamps():
    P_TAIL.map(0.43, 0.70, 0.64, 0.86)
    comps = [
        # x0, x1, y0, y1, glow part, glow panel
        (0.43, 0.70, 0.775, 0.860, "lt_amber", P_GLOW_A),
        (0.43, 0.70, 0.675, 0.775, "lt_brake", P_GLOW_RED),
        (0.43, 0.555, 0.640, 0.675, "lt_rev", P_GLOW_W),
        (0.555, 0.70, 0.640, 0.675, "lt_brake", P_GLOW_RED),
    ]
    for sgn in (1, -1):
        for x0, x1, y0, y1, gpart, gp in comps:
            P = []
            nx, ny = 2, 2
            for j in range(ny + 1):
                y = lerp(y0, y1, j / ny)
                row = []
                for i in range(nx + 1):
                    x = lerp(x0, x1, i / nx)
                    z = zr_prof(y) + bulge(x, XE_R) + 0.002 - 0.005 * (1 - (2 * j / ny - 1) ** 2)
                    row.append(V(sgn * x, y, z))
                P.append(row)
            uvt = lambda p, s=sgn: P_TAIL.uv(abs(p[0]), p[1])
            grid("body", P, uvt, out=(0, 0, -1))
            gl = [[p + V(0, 0, -0.003) for p in row] for row in P]
            gname = {"lt_amber": "lt_left" if sgn > 0 else "lt_right", "lt_brake": "lt_brake", "lt_rev": "lt_rev"}[gpart]
            grid(gname, gl, lambda p, gp=gp: gp.c(), out=(0, 0, -1))
            if gpart == "lt_brake":
                grid("lt_park", [[p + V(0, 0, -0.002) for p in row] for row in P], lambda p: P_GLOW_RED.uv(0.5, 0.5), out=(0, 0, -1))
    # number plate and badge
    P_PLATE_R.map(-0.26, 0.26, 0.615, 0.685)
    P = [[V(x, y, face_z(False, 0.0, 0.65) - 0.004) for x in (-0.26, 0, 0.26)] for y in (0.610, 0.690)]
    P_PLATE_R.map(-0.26, 0.26, 0.610, 0.690)
    grid("body", P, lambda p: P_PLATE_R.uv(-p[0], p[1]), out=(0, 0, -1))
    grid("body", [[p + V(0, 0, 0.003) for p in row] for row in P], M_BLACK, out=(0, 0, 1))
    # hatch handle and wiper
    zt = face_z(False, 0.0, 0.91)
    box("body", (-0.075, 0.885, zt - 0.022), (0.075, 0.925, zt + 0.004), M_BLACK)
    # VW roundel (rear)
    zr = face_z(False, 0.0, 0.80)
    ring = disc_pts((0, 0.80, zr - 0.005), 2, 0.034, 16)
    fan("body", V(0, 0.80, zr - 0.005), ring, lambda p: P_ROUNDEL.uv(-p[0], p[1] - 0.80), (0, 0, -1))
    bridge("body", disc_pts((0, 0.80, zr), 2, 0.038, 16), ring, M_CHROME, (0, 0, -1))
    # exhaust tailpipe
    ex = V(*EXHAUST)
    for dx in (0.0, 0.11):
        cyl("exhaust", V(ex[0] + dx, ex[1], -1.90), "z", 0.028, 0.028, -0.13, 12, M_CHROME, caps=(False, False))
        ring_flat("exhaust", ex[0] + dx, ex[1], -2.03, 0.028, 0.022, 12, M_DARKCH, -1)
    # tow-eye cover on the rear valance
    box("body", (0.40, 0.215, -1.99), (0.46, 0.245, -1.97), M_BLACK)


DRIVER_EYE = V(SEATS[0][0], SEATS[0][1] + 0.85, SEATS[0][2])


def mirror_glass(part, centre, target, hw, hh, recess=None):
    """A mirror turned so that the driver sees `target` (a direction) in its middle. Returns the centre and its axes."""
    to_eye = DRIVER_EYE - centre
    n = to_eye / np.linalg.norm(to_eye) + target / np.linalg.norm(target)
    n = n / np.linalg.norm(n)
    u = np.cross(V(0, 1, 0), n)
    u = u / np.linalg.norm(u)
    v = np.cross(n, u)
    if recess is not None:
        # sunk into a housing that opens towards -z: its nearest corner stays behind the rim
        centre = centre + V(0, 0, recess + hw * abs(u[2]) + hh * abs(v[2]))
    pts = [centre - u * hw - v * hh, centre + u * hw - v * hh, centre + u * hw + v * hh, centre - u * hw + v * hh]
    quad(part, pts, [P_MIRRORG.uv(0, 0), P_MIRRORG.uv(1, 0), P_MIRRORG.uv(1, 1), P_MIRRORG.uv(0, 1)], n)
    return centre, u, v, n


def build_mirrors():
    for sgn in (1, -1):
        side = "l" if sgn > 0 else "r"
        xc, yc = 0.885, 1.022
        z_rim = 0.565
        # housing: a rounded shell open to the rear, tapering to a blunt nose
        rings = []
        for z, hx, hy, r in ((z_rim, 0.086, 0.054, 0.016), (z_rim + 0.012, 0.089, 0.056, 0.018), (0.655, 0.086, 0.054, 0.022), (0.688, 0.070, 0.043, 0.026), (0.704, 0.046, 0.027, 0.020)):
            pts = []
            for k in range(12):
                corner = k // 3
                cx_, cy_ = ((1, -1), (1, 1), (-1, 1), (-1, -1))[corner]
                ang = math.radians(-90 + 90 * corner + 45 * (k % 3))
                pts.append(V(sgn * (xc + cx_ * (hx - r) + r * math.cos(ang)), yc + cy_ * (hy - r) + r * math.sin(ang), z))
            rings.append(pts if sgn > 0 else pts[::-1])
        for i in range(len(rings) - 1):
            bridge("body", rings[i], rings[i + 1], M_BLACK, lambda c, sgn=sgn: V(c[0] - sgn * xc, c[1] - yc, 0.02))
        fan("body", V(sgn * xc, yc, 0.708), rings[-1], M_BLACK, (0, 0, 1))
        # the glass, turned in towards the driver, on a black backing that fills the shell
        centre, u, v, n = mirror_glass("mirror_%s_glass" % side, V(sgn * xc, yc, z_rim), V(sgn * 0.05, -0.03, -1.0), 0.074, 0.043, recess=0.008)
        back = centre - n * 0.004
        hw, hh = 0.083, 0.052
        quad("body", [back - u * hw - v * hh, back + u * hw - v * hh, back + u * hw + v * hh, back - u * hw + v * hh], [M_BLACK.c()] * 4, n)
        # foot on the door skin
        x0, x1 = 0.765, xc - 0.07
        box("body", (min(sgn * x0, sgn * x1), 0.992, 0.590), (max(sgn * x0, sgn * x1), 1.040, 0.668), M_BLACK)
        box("body", (min(sgn * 0.765, sgn * 0.785), 0.972, 0.565), (max(sgn * 0.765, sgn * 0.785), 1.052, 0.690), M_BLACK)


def build_door_furniture():
    for sgn in (1, -1):
        xw = side_pt(-0.40, 0.86)[0]
        lo = (sgn * xw - (0.0 if sgn > 0 else 0.024), 0.845, -0.465)
        hi = (sgn * xw + (0.024 if sgn > 0 else 0.0), 0.880, -0.335)
        box("body", lo, hi, M_BLACK)
        cyl("body", V(sgn * (xw + (0.001 if sgn > 0 else -0.001)), 0.832, -0.27), "x", 0.011, 0.011, sgn * 0.004, 10, M_DARKCH)
    # fuel flap on the right-hand (-x) rear quarter
    zc, yc, rr = -1.50, 0.80, 0.07
    xw = side_pt(zc, yc)[0]
    for r_, off, part, mat in ((rr + 0.008, 0.0025, "body", M_BLACK), (rr, 0.0045, "body_paint", None)):
        ring = [V(-(xw + off), yc + r_ * math.sin(2 * math.pi * k / 14), zc + r_ * math.cos(2 * math.pi * k / 14)) for k in range(14)]
        c = V(-(xw + off), yc, zc)
        if mat is not None:
            fan(part, c, ring, mat, (-1, 0, 0))
        else:
            fan(part, c, ring, uv_sidep, (-1, 0, 0))
    # roof aerial
    base = V(-0.40, roof_y(0.40) - 0.002, 0.05)
    cyl("body", base, "y", 0.012, 0.007, 0.022, 8, M_BLACK)
    tip = base + V(0, 0.55, -0.12)
    ring0 = disc_pts(base + V(0, 0.022, 0), 1, 0.0035, 4)
    ring1 = disc_pts(tip, 1, 0.0022, 4)
    bridge("body", ring0, ring1, M_BLACK, lambda c: V(c[0] + 0.4, 0, c[2]))
    # rain gutters
    for sgn in (1, -1):
        P = [[V(sgn * 0.598, ROOFE - 0.001, roof_z(0.6, True) - 0.01), V(sgn * 0.612, ROOFE - 0.004, roof_z(0.6, True) - 0.01)],
             [V(sgn * 0.598, ROOFE - 0.001, roof_z(0.6, False) + 0.01), V(sgn * 0.612, ROOFE - 0.004, roof_z(0.6, False) + 0.01)]]
        grid("body", P, M_BLACK, out=(sgn, 1, 0))
        box("body", (sgn * 0.595 - (0.0 if sgn > 0 else 0.004), ROOFE - 0.007, roof_z(0.6, False) + 0.01),
            (sgn * 0.595 + (0.004 if sgn > 0 else 0.0), ROOFE + 0.001, roof_z(0.6, True) - 0.01), M_BLACK)
    # roof spoiler above the hatch glass
    box("body", (-0.48, 1.384, -1.455), (0.48, 1.397, -1.36), M_BLACK)
    box("body", (-0.48, 1.397, -1.455), (0.48, 1.409, -1.440), M_BLACK)
    # rear wiper parked along the bottom of the hatch glass
    q0 = screen_pt(False, -0.30, 1.03) + V(0, 0.011, -0.011)
    q1 = screen_pt(False, 0.45, 1.03) + V(0, 0.011, -0.011)
    obox("body", q0, q1, 0.016, 0.008, V(0, 1, 0), M_RUBBER)
    obox("body", q1 + V(0, 0, 0), q1 + V(0, -0.03, 0.02), 0.012, 0.01, V(1, 0, 0), M_BLACK)


def screen_pt(front, c, y):
    s = (y - BELT) / (ROOFE - BELT)
    xe = xs(y)
    zedge = zA(y) if front else zC(y)
    cr = (0.010 + 0.020 * s) * (1 - c * c)
    bul = 0.035 * (1 - c * c) * (0.5 + 0.5 * s)
    return V(c * xe, y + cr, zedge + bul if front else zedge - bul)


def obox(part, c0, c1, w, h, ref, mat):
    """Box along c0->c1 with cross-section w x h (w measured along ref x direction)."""
    d = c1 - c0
    d = d / np.linalg.norm(d)
    side = np.cross(d, ref)
    side = side / np.linalg.norm(side)
    up = np.cross(side, d)
    corners = []
    for c in (c0, c1):
        corners.append([c - side * w / 2 - up * h / 2, c + side * w / 2 - up * h / 2, c + side * w / 2 + up * h / 2, c - side * w / 2 + up * h / 2])
    a, b = corners
    uf = uvc(mat)
    mid = (c0 + c1) / 2
    for i in range(4):
        j = (i + 1) % 4
        pts = [a[i], a[j], b[j], b[i]]
        quad(part, pts, [uf(p) for p in pts], sum(pts) / 4 - mid)
    quad(part, a[::-1], [uf(p) for p in a], -d)
    quad(part, b, [uf(p) for p in b], d)


# ================================================================ INTERIOR ==
DASH_PROF = [(0.93, 0.950), (0.80, 0.958), (0.70, 0.958), (0.66, 0.958), (0.62, 0.950), (0.602, 0.925), (0.598, 0.88),
             (0.600, 0.83), (0.612, 0.80), (0.645, 0.70), (0.70, 0.60), (0.76, 0.50), (0.84, 0.36), (0.89, 0.24)]
DASH_XT = [-0.78, -0.60, -0.40, -0.20, 0.0, 0.10, 0.178, 0.19, 0.30, 0.45, 0.565, 0.582, 0.64, 0.78]
CLUSTER_C = (0.38, 0.915)
CLUSTER_TILT = 15.2
HUD_TEMP_C = (128, 105)                               # HUD coolant gauge pivot in the 256x256 sheet; needle 12 long, sweep -50..+50
TEMP_B, TEMP_R, TEMP_NEEDLE = 0.020, 0.024, 0.019     # coolant gauge: pivot height above the cluster centre, tick radius, needle length
BIN_X0, BIN_X1 = 0.19, 0.57


def zface(y):
    ys = [p[1] for p in DASH_PROF][::-1]
    zs = [p[0] for p in DASH_PROF][::-1]
    return ip(y, ys, zs)


def cluster_z(y):
    return 0.665 + (y - 0.83) * math.tan(math.radians(CLUSTER_TILT))


def box_f(part, lo, hi, mat, **kw):
    box(part, lo, hi, mat, **kw)


def face_panel(x0, x1, y0, y1, d, front_uv, side_mat=M_PLAS, part="body"):
    """Panel standing d proud of the dash fascia (towards the driver)."""
    ys = sorted(set([y0, y1] + [p[1] for p in DASH_PROF if y0 < p[1] < y1]), reverse=True)
    P = [[V(x, y, zface(y) - d) for x in (x0, x1)] for y in ys]
    grid(part, P, front_uv, out=(0, 0, -1))
    for xx, o in ((x0, (-1, 0, 0)), (x1, (1, 0, 0))):
        Q = [[V(xx, y, zface(y) - d), V(xx, y, zface(y))] for y in ys]
        grid(part, Q, side_mat, out=o)
    for y, o in ((ys[0], (0, 1, 0)), (ys[-1], (0, -1, 0))):
        quad(part, [V(x0, y, zface(y) - d), V(x1, y, zface(y) - d), V(x1, y, zface(y)), V(x0, y, zface(y))], [side_mat.c()] * 4, o)


def build_dash():
    # fascia lofted along x
    xt = DASH_XT
    P = [[V(x, y, z) for x in xt] for z, y in DASH_PROF]

    def skip(j, i):
        x0, x1 = xt[i], xt[i + 1]
        if x0 >= BIN_X0 - 1e-6 and x1 <= BIN_X1 + 0.02 + 1e-6 and 2 <= j <= 6:
            return True
        return False

    def sel(c):
        top = c[1] > 0.94 and c[2] > 0.62
        return (lambda p: P_DASHTOP.uv(p[0], p[2])) if top else (lambda p: P_DASHFACE.uv(p[0], max(p[1], 0.41)))

    grid("body", P, None, out=lambda c: V(0, 1, -1) if c[1] > 0.94 else V(0, 0.2, -1), skip=skip, sel=sel)
    # end caps at the doors
    for sgn in (1, -1):
        Q = [[V(sgn * 0.78, y, z), V(sgn * 0.74, y, z)] for z, y in DASH_PROF]
        grid("body", Q, M_PLAS, out=(sgn, 0, 0))
    # instrument binnacle: hood, cheeks, back wall
    box("body", (0.178, 1.0, 0.60), (0.582, 1.03, 0.80), M_DASH, mats={"+y": P_DASHTOP})
    box("body", (0.178, 0.80, 0.60), (0.195, 1.0, 0.80), M_DASH)
    box("body", (0.565, 0.80, 0.60), (0.582, 1.0, 0.80), M_DASH)
    box("body", (0.178, 0.958, 0.775), (0.582, 1.0, 0.80), M_DASH)
    box("body", (0.178, 0.80, 0.60), (0.582, 0.83, 0.70), M_DASH)
    # cluster face (tilted plane) and its glow overlay
    x0, x1, ya, yb = BIN_X0, BIN_X1, 0.83, 1.0
    cl = [V(x0, ya, cluster_z(ya)), V(x1, ya, cluster_z(ya)), V(x1, yb, cluster_z(yb)), V(x0, yb, cluster_z(yb))]
    cu = lambda p: P_CLUSTER.uv(p[0] - CLUSTER_C[0], p[1] - CLUSTER_C[1])
    quad("body", cl, [cu(p) for p in cl], (0, 0.26, -0.965))
    off = V(0, 0.0025 * 0.26, -0.0025)
    quad("lt_dash", [p + off for p in cl], [P_CLUSTER_G.uv(p[0] - CLUSTER_C[0], p[1] - CLUSTER_C[1]) for p in cl], (0, 0.26, -0.965))
    ANCHORS["dial_speed"] = (CLUSTER_C[0] - 0.088, CLUSTER_C[1], cluster_z(CLUSTER_C[1]) - 0.004)
    ANCHORS["dial_rpm"] = (CLUSTER_C[0] + 0.088, CLUSTER_C[1], cluster_z(CLUSTER_C[1]) - 0.004)
    ANCHORS["dial_fuel"] = (CLUSTER_C[0], 0.858, cluster_z(0.858) - 0.004)
    ANCHORS["dial_temp"] = (CLUSTER_C[0], CLUSTER_C[1] + TEMP_B, cluster_z(CLUSTER_C[1] + TEMP_B) - 0.004)
    ANCHORS["dial_tilt"] = CLUSTER_TILT
    # centre stack: vents, radio, heater controls, ashtray
    for sgn in (1, -1):
        for k in range(3):
            y = 0.842 + k * 0.012
            z = zface(y) - 0.004
            box("body", (sgn * 0.045 - (0.0 if sgn > 0 else 0.12), y, z - 0.010), (sgn * 0.045 + (0.12 if sgn > 0 else 0.0), y + 0.0065, z), M_PLAS2)
        z = zface(0.86) - 0.0
        box("body", (min(sgn * 0.04, sgn * 0.17), 0.832, z - 0.004), (max(sgn * 0.04, sgn * 0.17), 0.892, z), M_PLAS)
    P_RADIO.map(-0.17, 0.17, 0.52, 0.82, flip=True)
    face_panel(-0.12, 0.12, 0.705, 0.805, 0.012, lambda p: P_RADIO.uv(p[0], p[1]))
    face_panel(-0.15, 0.15, 0.595, 0.700, 0.010, lambda p: P_RADIO.uv(p[0], p[1]))
    face_panel(-0.085, 0.085, 0.525, 0.585, 0.008, lambda p: P_RADIO.uv(p[0], p[1]))
    # glovebox lid, passenger side
    P_GLOVE.map(-0.64, -0.18, 0.61, 0.81, flip=True)
    face_panel(-0.64, -0.18, 0.61, 0.79, 0.006, lambda p: P_GLOVE.uv(p[0], p[1]))
    face_panel(-0.46, -0.36, 0.775, 0.79, 0.014, lambda p: M_PLAS2.c())
    # lower driver-side fascia: fuse cover, light switch knob
    face_panel(0.22, 0.60, 0.55, 0.66, 0.004, lambda p: P_DASHFACE.uv(p[0], p[1]))
    cyl("body", V(0.62, 0.84, zface(0.84) - 0.01), "z", 0.017, 0.017, 0.012, 10, M_PLAS2)
    # side demister vents on the dash ends
    for sgn in (1, -1):
        box("body", (sgn * 0.745 - (0.0 if sgn > 0 else 0.035), 0.90, 0.62), (sgn * 0.745 + (0.035 if sgn > 0 else 0.0), 0.93, 0.68), M_PLAS2)
    # windscreen demister slots on the pad
    for k in range(7):
        z = 0.76 + k * 0.018
        box("body", (-0.62, 0.958, z), (-0.20, 0.9605, z + 0.008), M_BLACK)
    # steering column shroud
    n = V(0, 0.375, -0.927)
    hub = V(*STEER_PIVOT)
    c0 = hub - n * 0.015
    c1 = hub - n * 0.19
    r0, r1 = 0.040, 0.058
    t1 = V(1, 0, 0)
    t2 = np.cross(n, t1)
    ra = [c0 + t1 * r0 * math.cos(a) + t2 * r0 * math.sin(a) for a in [2 * math.pi * k / 8 for k in range(8)]]
    rb = [c1 + t1 * r1 * math.cos(a) + t2 * r1 * math.sin(a) for a in [2 * math.pi * k / 8 for k in range(8)]]
    bridge("body", ra, rb, M_PLAS, lambda c: c - hub)
    # stalks: indicators (left, +x) and wipers (right, -x)
    for sgn, y_off in ((1, 0.0), (-1, 0.012)):
        base = hub - n * 0.06 + V(sgn * 0.05, 0, 0)
        obox("body", base, base + V(sgn * 0.085, -0.012 + y_off, -0.012), 0.014, 0.012, V(0, 1, 0), M_PLAS)
    # hazard switch and column ignition
    box("body", (0.40, 0.76, zface(0.76) - 0.02), (0.44, 0.78, zface(0.76) - 0.002), M_REDB)
    cyl("body", c1 + V(0.052, 0.01, -0.01), "z", 0.012, 0.012, 0.02, 8, M_DARKCH)


def build_dials_and_pedals():
    # needles: kite-shaped flat blades in the local XY plane, facing -z
    def needle(name, length, tail, wid, mat, hub=1.0):
        z = 0.0
        pts = [V(0, -tail, z), V(wid, 0, z), V(0, length, z), V(-wid, 0, z)]
        quad(name, pts, [mat.c()] * 4, (0, 0, -1))
        quad(name, pts[::-1], [mat.c()] * 4, (0, 0, 1))
        cyl(name, V(0, 0, 0.0005), "z", 0.0075 * hub, 0.0055 * hub, -0.0045 * hub, 8, M_DARKCH)

    needle("needle_speed", 0.064, 0.014, 0.0028, M_ORANGE)
    needle("needle_rpm", 0.064, 0.014, 0.0028, M_ORANGE)
    needle("needle_fuel", 0.027, 0.006, 0.0018, M_ORANGE)
    needle("needle_temp", TEMP_NEEDLE, 0.005, 0.0016, M_ORANGE, 0.6)
    # pedals: clutch and brake hang from the bulkhead, throttle is floor hinged
    for x, name, kind in ((0.50, "pedal_clutch", "hang"), (0.385, "pedal_brake", "hang"), (0.27, "pedal_throttle", "floor")):
        if kind == "hang":
            piv = V(x, 0.66, 0.80)
            a = V(0, 0, 0)
            obox(name, a, a + V(0, -0.27, -0.06), 0.012, 0.010, V(1, 0, 0), M_PLAS2)
            pad_c = a + V(0, -0.28, -0.065)
            obox(name, pad_c + V(0, 0.045, 0.006), pad_c + V(0, -0.045, -0.006), 0.075, 0.012, V(1, 0, 0), M_BLACK)
            ANCHORS[name + "_pivot"] = (x, 0.66, 0.80)
        else:
            piv = V(x, 0.265, 0.84)
            a = V(0, 0, 0)
            obox(name, a, a + V(0, 0.15, -0.045), 0.012, 0.010, V(1, 0, 0), M_PLAS2)
            obox(name, a + V(0, 0.085, -0.026), a + V(0, 0.185, -0.060), 0.060, 0.014, V(1, 0, 0), M_BLACK)
            ANCHORS[name + "_pivot"] = (x, 0.265, 0.84)
    # footrest and dead pedal
    box("body", (0.58, 0.245, 0.60), (0.70, 0.30, 0.74), M_PLAS2)




def build_floor_and_shell():
    xs_ = [-0.70, -0.40, -0.13, 0.13, 0.40, 0.70]
    zs_ = [0.89, 0.60, 0.20, -0.30, -0.80, -1.36]
    P = [[V(x, 0.235, z) for x in xs_] for z in zs_]
    grid("body", P, proj(P_CARPET, "x", "z"), out=(0, 1, 0))
    # bulkhead / toeboard
    P = [[V(x, y, z) for x in (-0.70, -0.35, 0.0, 0.35, 0.70)] for z, y in ((0.89, 0.24), (0.84, 0.36), (0.76, 0.50), (0.70, 0.60))]
    grid("body", P, M_PLAS, out=(0, 0.5, -1))
    # transmission tunnel
    prof = [(-0.15, 0.235), (-0.125, 0.31), (-0.08, 0.355), (0.08, 0.355), (0.125, 0.31), (0.15, 0.235)]
    zs2 = [0.80, 0.4, 0.0, -0.45, -1.05, -1.36]
    P = [[V(x, y, z) for x, y in prof] for z in zs2]
    grid("body", P, proj(P_CARPET, "x", "z"), out=lambda c: V(c[0], c[1] - 0.25, 0))
    # centre console with handbrake slot and ashtray
    box("body", (-0.095, 0.355, -0.46), (0.115, 0.405, 0.50), M_PLAS)
    box("body", (-0.095, 0.405, -0.46), (0.115, 0.415, -0.34), M_PLAS2)
    box("body", (0.04, 0.404, -0.40), (0.105, 0.408, -0.04), M_BLACK)         # handbrake slot
    box("body", (-0.07, 0.404, -0.42), (-0.01, 0.412, -0.36), M_DARKCH)       # ashtray lid
    # gaiter at the gear lever
    ring0 = disc_pts((0.0, 0.405, 0.20), 1, 0.052, 14)
    ring1 = disc_pts((0.0, 0.472, 0.20), 1, 0.024, 14)
    bridge("body", ring0, ring1, M_LEATHER, lambda c: c - V(0, 0.4, 0.2))
    # side carpet at the sills and kick panels
    for sgn in (1, -1):
        box("body", (sgn * 0.60 - (0.0 if sgn > 0 else 0.17), 0.235, 0.80), (sgn * 0.60 + (0.17 if sgn > 0 else 0.0), 0.288, -0.56), M_BLACK)
        P = [[V(sgn * 0.745, y, z) for z in (0.93, 0.82)] for y in (0.30, 0.62, 0.94)]
        grid("body", P, M_PLAS2, out=(-sgn, 0, 0))
        P = [[V(sgn * 0.745, y, z) for y in (0.30, 0.62, 0.94)] for z in (0.93, 0.89)]
        grid("body", P, M_PLAS2, out=(0, 0, 1))
    # tail: boot floor, inner tailgate, parcel shelf
    P = [[V(x, 0.47, z) for x in (-0.64, 0.0, 0.64)] for z in (-1.36, -1.62, -1.82)]
    grid("body", P, proj(P_CARPET, "x", "z"), out=(0, 1, 0))
    P = [[V(x, y, -1.82) for x in (-0.69, 0.0, 0.69)] for y in (0.47, 0.70, 0.93)]
    grid("body", P, M_PLAS, out=(0, 0, 1))
    P = [[V(x, 0.885, z) for x in (-0.66, -0.36, 0.0, 0.36, 0.66)] for z in (-1.38, -1.62, -1.80)]
    grid("body", P, M_PLAS2, out=(0, 1, 0))
    for sgn in (1, -1):
        for zc in (-1.57,):
            for k in range(5):
                box("body", (sgn * 0.36 - 0.07, 0.8855 + 0.0, zc - 0.07 + k * 0.028), (sgn * 0.36 + 0.07, 0.889, zc - 0.07 + k * 0.028 + 0.012), M_BLACK)


def build_doorcards():
    zt = [0.82, 0.78, 0.55, 0.2, -0.2, -0.52, -0.56]
    yt_ = [0.28, 0.30, 0.45, 0.50, 0.74, 0.92, 0.935]

    def xc(y, z):
        pocket = 0.022 * smooth((y - 0.28) / 0.04) * (1 - smooth((y - 0.44) / 0.06))
        return w_prof(y) - 0.078 - pocket

    for sgn in (1, -1):
        P = [[V(sgn * xc(y, z), y, z) for z in zt] for y in yt_]
        grid("body", P, lambda p: P_DOOR.uv(p[2], p[1]), out=(-sgn, 0, 0))
        # sill capping
        P = [[V(sgn * xc(0.935, z), 0.935, z), V(sgn * 0.776, 0.935, z)] for z in zt]
        grid("body", P, M_PLAS2, out=(0, 1, 0))
        # armrest with pull handle
        x0 = sgn * xc(0.70, 0.0)
        box("body", (min(x0, x0 - sgn * 0.12), 0.655, -0.42), (max(x0, x0 - sgn * 0.12), 0.715, 0.34), M_PLAS)
        box("body", (min(x0, x0 - sgn * 0.10), 0.715, -0.38), (max(x0, x0 - sgn * 0.10), 0.725, 0.30), M_PLAS2)
        box("body", (min(x0 - sgn * 0.02, x0 - sgn * 0.12), 0.65, -0.20), (max(x0 - sgn * 0.02, x0 - sgn * 0.12), 0.658, 0.18), M_BLACK)
        # window winder (manual crank) and door lock pin
        wx = sgn * xc(0.76, 0.45)
        cyl("body", V(wx, 0.76, 0.45), "x", 0.028, 0.026, -sgn * 0.012, 8, M_PLAS2)
        a0 = V(wx - sgn * 0.012, 0.76, 0.45)
        a1 = a0 + V(0, -0.065, 0.025) + V(-sgn * 0.016, 0, 0)
        obox("body", a0, a1, 0.014, 0.008, V(0, 0, 1), M_DARKCH)
        cyl("body", a1, "x", 0.010, 0.010, -sgn * 0.03, 6, M_PLAS)
        cyl("body", V(sgn * 0.745, 0.935, 0.56), "y", 0.004, 0.004, 0.030, 6, M_CHROME)
        # speaker grille and map pocket opening
        sx = sgn * (xc(0.40, 0.0) - 0.004)
        quad("body", [V(sx, 0.33, 0.14), V(sx, 0.33, -0.26), V(sx, 0.46, -0.26), V(sx, 0.46, 0.14)], [P_GRILLE.uv(0.0, 0.0), P_GRILLE.uv(1.0, 0.0), P_GRILLE.uv(1.0, 1.0), P_GRILLE.uv(0.0, 1.0)], (-sgn, 0, 0))
        # rear quarter trim with wheel-arch hump
        zq = [-0.56, -0.70, -0.90, -0.95, -1.0, -1.1, -1.3, -1.55, -1.60, -1.82]
        yq = [0.28, 0.40, 0.56, 0.70, 0.935]

        def xq(y, z):
            h = smooth((z + 1.62) / 0.04) * (1 - smooth((z + 0.96) / 0.04)) * (1 - smooth((y - 0.50) / 0.07))
            return lerp(w_prof(y) - 0.078, 0.56, h)

        P = [[V(sgn * xq(y, z), y, z) for z in zq] for y in yq]
        grid("body", P, proj(P_CARPET, "x", "z"), out=(-sgn, 0, 0))
        top = [[V(sgn * xq(0.935, z), 0.935, z), V(sgn * 0.776, 0.935, z)] for z in zq]
        grid("body", top, M_PLAS2, out=(0, 1, 0))
        hump = [[V(sgn * 0.56, 0.52, z), V(sgn * (0.56 + (xq(0.5, -1.2) - 0.56) * 0), 0.52, z)] for z in (-0.96, -1.6)]
        # rear belt reel cover
        box("body", (min(sgn * 0.70, sgn * 0.66), 0.62, -1.46), (max(sgn * 0.70, sgn * 0.66), 0.80, -1.38), M_PLAS)


def build_headliner_and_roof_items():
    cs = [-1 + 2 * i / 8 for i in range(9)]
    us = [0, 0.05, 0.25, 0.5, 0.75, 0.95, 1.0]
    P = []
    for u in us:
        row = []
        for c in cs:
            x = c * 0.59
            z = lerp(roof_z(c * 0.60, True), roof_z(c * 0.60, False), u)
            row.append(V(x, roof_y(c * 0.60) - 0.03, z))
        P.append(row)
    grid("body", P, P_HEADL, out=(0, -1, 0))
    # dome lamp, sun visors, grab handles
    box("body", (-0.06, 1.365, -0.40), (0.06, 1.375, -0.28), M_KNOB)
    for sgn in (1, -1):
        x0 = 0.20 if sgn > 0 else -0.60
        box("body", (x0, 1.338, 0.06), (x0 + 0.40, 1.358, 0.27), M_VISOR)
        box("body", (x0 + (0.33 if sgn > 0 else 0.0), 1.335, 0.275), (x0 + (0.40 if sgn > 0 else 0.07), 1.355, 0.285), M_PLAS)
        obox("body", V(sgn * 0.58, 1.33, -0.55), V(sgn * 0.58, 1.33, -0.40), 0.014, 0.012, V(0, 1, 0), M_PLAS)
    # rear-view mirror on the windscreen, turned to show the driver the rear window
    top = screen_pt(True, 0.0, 1.33)
    stem0 = top + V(0, 0, -0.012)
    mc = stem0 + V(0, -0.050, -0.062)
    centre, u, v, n = mirror_glass("mirror_in_glass", mc, V(0.0, mc[1] - 0.03, -1.80) - mc, 0.094, 0.024)
    obox("body", stem0, centre - n * 0.012, 0.012, 0.012, V(1, 0, 0), M_PLAS)
    uf = uvc(M_PLAS)
    hw, hh = 0.100, 0.030
    front = [centre - n * 0.0015 + u * a_ * hw + v * b_ * hh for a_, b_ in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    rear = [p - n * 0.020 + (centre - n * 0.02 - p) * 0.12 for p in front]
    quad("body", front, [uf(p) for p in front], n)
    quad("body", rear[::-1], [uf(p) for p in rear], -n)
    for i in range(4):
        j = (i + 1) % 4
        pts = [front[i], rear[i], rear[j], front[j]]
        quad("body", pts, [uf(p) for p in pts], sum(pts) / 4 - centre)


# --------------------------------------------------------------------- seats -
def cushion_h(base, x, bolster, trough):
    ax = abs(x)
    return base + bolster * smooth((ax - 0.12) / 0.075) - trough * (1 - smooth(ax / 0.12))


def build_seat(cx, cz, cushion_y, width, back_top, kind):
    """Seat built around the anchor x,z. kind 'front' (bucket with bolsters) or 'rear' (half of the bench)."""
    hw = width / 2
    nx = 9 if kind == "front" else 7
    xs_ = [-hw + width * i / (nx - 1) for i in range(nx)]
    zb, zf = (-0.115, 0.28) if kind == "front" else (-0.115, 0.26)
    bol, tro = (0.045, 0.012) if kind == "front" else (0.03, 0.01)
    zt = [zb + (zf - zb) * t for t in (0, 0.25, 0.55, 0.8, 0.92, 1.0)]

    def hz(x, z):
        lip = 0.07 * smooth((z - (zf - 0.12)) / 0.12)
        back = 0.0
        return cushion_h(cushion_y, x, bol, tro) - lip

    P = [[V(cx + x, hz(x, z), cz + z) for x in xs_] for z in zt]
    tart = lambda p: P_TARTAN.uv(p[0] - cx, p[2] - cz)
    sel = lambda c: (tart if abs(c[0] - cx) < hw - 0.07 else M_SEATSIDE)
    grid("body", P, None, out=(0, 1, 0), sel=sel)
    base_y = cushion_y - 0.11
    # skirts
    for edge in (0, -1):
        pts = P[edge]
        Q = [[V(p[0], p[1], p[2]), V(p[0], base_y, p[2])] for p in pts]
        grid("body", Q, M_SEATSIDE, out=(0, 0, 1 if edge else -1))
    for col in (0, -1):
        Q = [[P[j][col], V(P[j][col][0], base_y, P[j][col][2])] for j in range(len(P))]
        grid("body", Q, M_SEATSIDE, out=(1 if col else -1, 0, 0))
    # runners / base
    box("body", (cx - hw + 0.04, 0.235, cz + zb + 0.06), (cx - hw + 0.08, base_y, cz + zf - 0.08), M_BLACK)
    box("body", (cx + hw - 0.08, 0.235, cz + zb + 0.06), (cx + hw - 0.04, base_y, cz + zf - 0.08), M_BLACK)
    # backrest
    ytop = back_top
    ss = [0, 0.2, 0.5, 0.8, 0.95, 1.0]
    z0, z1 = zb, zb - 0.10
    thick = 0.13

    def zl(s):
        return lerp(z0, z1, s)

    def bz(x, s):
        ax = abs(x)
        b = 0.035 if kind == "front" else 0.02
        return smooth((ax - 0.12) / 0.075) * b * (1 - smooth((s - 0.7) / 0.28))

    B = [[V(cx + x, lerp(cushion_y - 0.01, ytop, s), cz + zl(s) + bz(x, s) + (0.012 * (1 - (x / hw) ** 2) if False else 0.0)) for x in xs_] for s in ss]
    selb = lambda c: ((lambda p: P_TARTAN.uv(p[0] - cx, (p[1] - cushion_y) * 0.8)) if abs(c[0] - cx) < hw - 0.07 else M_SEATSIDE)
    grid("body", B, None, out=(0, 0.2, 1), sel=selb)
    Bb = [[V(cx + x, lerp(cushion_y - 0.01, ytop, s), cz + zl(s) - thick) for x in (-hw, 0, hw)] for s in (0, 1)]
    grid("body", Bb, M_SEATSIDE, out=(0, 0, -1))
    for col, sgn in ((0, -1), (-1, 1)):
        Q = [[B[j][col], V(B[j][col][0], B[j][col][1], B[j][col][2] - thick - bz(xs_[col], ss[j]))] for j in range(len(ss))]
        grid("body", Q, M_SEATSIDE, out=(sgn, 0, 0))
    topq = [[B[-1][i] for i in range(len(xs_))], [V(cx + x, ytop, cz + zl(1) - thick) for x in xs_]]
    grid("body", topq, M_SEATSIDE, out=(0, 1, 0))
    return zl(1)


def build_headrest(cx, cz, y0, y1, hw, zfront, thick, tartan=True):
    post = [-hw * 0.5, hw * 0.5]
    for px in post:
        cyl("body", V(cx + px, y0 - 0.04, cz + zfront - thick / 2), "y", 0.008, 0.008, 0.05, 6, M_DARKCH, caps=(False, False))
    lo = (cx - hw, y0, cz + zfront - thick)
    hi = (cx + hw, y1, cz + zfront)
    tart = lambda p: P_TARTAN.uv(p[0] - cx, (p[1] - y0) * 0.8)
    box("body", lo, hi, M_SEATSIDE, mats={"+z": tart if tartan else M_SEATSIDE})
    # rounded top shoulders
    box("body", (lo[0] + 0.012, y1, lo[2] + 0.008), (hi[0] - 0.012, y1 + 0.008, hi[2] - 0.008), M_SEATSIDE)


def build_seats():
    for sgn, (cx, cy, cz) in zip((1, -1), SEATS[:2]):
        zl1 = build_seat(cx, cz, 0.372, 0.47, 0.95, "front")
        build_headrest(cx, cz, 0.985, 1.135, 0.10, zl1 - 0.0 - 0.0, 0.075)
    # rear bench built from two halves sharing the middle
    for sgn, (cx, cy, cz) in zip((1, -1), SEATS[2:]):
        zl1 = build_seat(cx, cz, 0.40, 0.68, 0.93, "rear")
        build_headrest(cx, cz, 0.96, 1.08, 0.075, zl1 - 0.0, 0.06)
    # centre of the bench is covered by halves (width 0.64 each, centres +-0.36 -> overlap at the centre line)
    build_belts()


def build_belts():
    # stowed three-point belts hanging against the B / C pillars with buckle stalks by the tunnel
    for sgn in (1, -1):
        pts = [V(sgn * 0.700, 1.20, -0.585), V(sgn * 0.718, 0.98, -0.585), V(sgn * 0.735, 0.55, -0.585), V(sgn * 0.738, 0.34, -0.585)]
        P = [[p + V(0, 0, 0.026), p - V(0, 0, 0.026)] for p in pts]
        grid("body", P, M_BELT, out=(-sgn, 0, 0))
        box("body", (min(sgn * 0.700, sgn * 0.712), 0.90, -0.60), (max(sgn * 0.700, sgn * 0.712), 0.95, -0.57), M_CHROME)
        box("body", (min(sgn * 0.726, sgn * 0.74), 0.22, -0.62), (max(sgn * 0.726, sgn * 0.74), 0.40, -0.55), M_PLAS)
        # buckle stalk by the tunnel
        bx = sgn * 0.17
        obox("body", V(bx, 0.30, -0.16), V(bx, 0.42, -0.14), 0.030, 0.008, V(1, 0, 0), M_BELT)
        box("body", (bx - 0.016, 0.42, -0.165), (bx + 0.016, 0.46, -0.125), M_REDB)
        # rear belts
        p0 = [V(sgn * 0.716, 1.00, -1.44), V(sgn * 0.74, 0.70, -1.44), V(sgn * 0.745, 0.50, -1.44)]
        P = [[p + V(0, 0, 0.024), p - V(0, 0, 0.024)] for p in p0]
        grid("body", P, M_BELT, out=(-sgn, 0, 0))


TORSO_HW, TORSO_HD, TORSO_TOP = 0.208, 0.104, 0.708   # seated player torso half width / depth / shoulder height above the seat anchor (unscaled)
BELT_GAP, BELT_T, BELT_W = 0.017, 0.005, 0.045         # clearance from the torso (about 2 cm scaled), webbing thickness and width


def strap(part, a, b, wdir, width=BELT_W, thick=BELT_T, mat=None):
    """Flat webbing strip a -> b whose wide side runs along wdir."""
    a, b = V(*a), V(*b)
    w = V(*wdir)
    d = (b - a) / np.linalg.norm(b - a)
    obox(part, a, b, width, thick, np.cross(w, d), mat or M_BELT)


def build_worn_belts():
    """Fastened three-point belts for seats 0..3, standing BELT_GAP clear of a seated player's torso."""
    for i, (ax, ay, az) in enumerate(SEATS):
        part, s = "belt_worn_%d" % i, 1 if ax > 0 else -1
        top = ay + TORSO_TOP
        zf = az + TORSO_HD + BELT_GAP + BELT_T / 2
        xs_ = ax + s * 0.255                                          # over the shoulder joint, clear of the head
        pillar = (s * 0.69, 0.93, -0.585) if i < 2 else (s * 0.70, 1.00, -1.44)
        y_lap = ay + 0.245                                            # above the seated thighs
        buckle = (ax - s * 0.10, y_lap, zf)
        back = (xs_, top + BELT_GAP + BELT_T / 2, az - TORSO_HD - 0.02)
        q = (xs_, back[1], zf + 0.006)
        d = np.array([buckle[0] - q[0], buckle[1] + 0.03 - q[1]])
        chest_w = (d[1], -d[0], 0.0)
        strap(part, pillar, back, np.cross((0, 1, 0), V(*back) - V(*pillar)))
        strap(part, back, q, (1, 0, 0))
        strap(part, q, (buckle[0], buckle[1] + 0.03, zf + 0.006), chest_w)
        lap_end = (ax + s * 0.27, y_lap - 0.02, zf)
        strap(part, buckle, lap_end, (buckle[1] - lap_end[1], lap_end[0] - buckle[0], 0.0))
        box(part, (buckle[0] - 0.026, buckle[1] - 0.035, zf - 0.0025), (buckle[0] + 0.026, buckle[1] + 0.04, zf + 0.011), M_CHROME)
        box(part, (buckle[0] - 0.010, buckle[1] - 0.03, zf + 0.011), (buckle[0] + 0.010, buckle[1] - 0.005, zf + 0.015), M_REDB)


def build_gear_and_brake():
    # gear lever with golf-ball knob (origin at the pivot)
    L = 0.20
    cyl("gear_lever", V(0, -0.03, 0), "y", 0.008, 0.0065, L + 0.03, 8, M_DARKCH, caps=(False, False))
    kc = V(0, L + 0.020, 0)
    n_seg, n_ring = 12, 6
    rings = []
    for k in range(1, n_ring):
        th = math.pi * k / n_ring
        rings.append([kc + V(0.0255 * math.sin(th) * math.cos(2 * math.pi * s / n_seg), 0.0255 * math.cos(th), 0.0255 * math.sin(th) * math.sin(2 * math.pi * s / n_seg)) for s in range(n_seg)])
    ku = lambda p: P_KNOB.uv(-(p[0] - kc[0]) * 0.9, (p[2] - kc[2]) * 0.9)
    fan("gear_lever", kc + V(0, 0.0255, 0), rings[0], ku, (0, 1, 0))
    for i in range(len(rings) - 1):
        bridge("gear_lever", rings[i], rings[i + 1], ku, lambda c: c - kc)
    fan("gear_lever", kc - V(0, 0.0255, 0), rings[-1], ku, (0, -1, 0))
    ANCHORS["gear_pivot"] = (0.0, 0.43, 0.20)
    ANCHORS["gear_len"] = L
    ANCHORS["gear_pattern"] = (0.045, 0.05, 0)
    # handbrake lever (origin at its pivot, lever points forward)
    obox("handbrake", V(0, 0, -0.02), V(0, 0, 0.17), 0.012, 0.016, V(1, 0, 0), M_DARKCH)
    obox("handbrake", V(0, 0.001, 0.16), V(0, 0.001, 0.27), 0.030, 0.030, V(1, 0, 0), M_LEATHER)
    box("handbrake", (-0.012, 0.012, 0.26), (0.012, 0.022, 0.272), M_CHROME)
    box("handbrake", (-0.025, -0.02, -0.03), (0.025, 0.02, -0.005), M_PLAS)
    ANCHORS["handbrake_pivot"] = (0.065, 0.40, -0.32)


def build_steering_wheel():
    # all in a local frame: x = car left, y = up the wheel, z = away from the driver (-z faces the driver)
    R, rr, ns, nt = 0.166, 0.0140, 20, 5
    rim = []
    for k in range(ns):
        a = 2 * math.pi * k / ns
        ring = []
        for t in range(nt):
            b = 2 * math.pi * t / nt + math.pi / nt
            rad = R + rr * math.cos(b)
            ring.append(V(rad * math.cos(a), rad * math.sin(a), rr * 0.9 * math.sin(b) - 0.0))
        rim.append(ring)
    for k in range(ns):
        a_, b_ = rim[k], rim[(k + 1) % ns]
        for t in range(nt):
            u = (t + 1) % nt
            pts = [a_[t], b_[t], b_[u], a_[u]]
            mid = sum(pts) / 4
            ctr = V(R * math.cos(2 * math.pi * (k + 0.5) / ns), R * math.sin(2 * math.pi * (k + 0.5) / ns), 0)
            quad("steering", pts, [M_LEATHER.c()] * 4, mid - ctr)
    # three spokes: left, right (drooping) and bottom
    for ang in (12, 168, 270):
        a = math.radians(ang)
        d = V(math.cos(a), math.sin(a), 0)
        c0 = d * 0.040 + V(0, 0, -0.010)
        c1 = d * (R - 0.012) + V(0, 0, 0.004)
        obox("steering", c0, c1, 0.030, 0.014, V(0, 0, 1), M_LEATHER)
    # horn pad with roundel; hub
    ring_hub = disc_pts((0, 0, -0.030), 2, 0.056, 16)
    ring_hub_b = disc_pts((0, 0, 0.004), 2, 0.062, 16)
    bridge("steering", ring_hub_b, ring_hub, M_LEATHER, lambda c: V(c[0], c[1], 0))
    fan("steering", V(0, 0, -0.030), ring_hub, lambda p: P_ROUNDEL.uv(p[0] * 0.8 * -1, p[1] * 0.8), (0, 0, -1))
    cyl("steering", V(0, 0, 0.004), "z", 0.04, 0.032, 0.05, 12, M_PLAS)


def build_wiper():
    obox("wiper", V(0, -0.005, 0.007), V(0, 0.30, 0.007), 0.012, 0.004, V(1, 0, 0), M_BLACK)
    obox("wiper", V(0, 0.10, 0.003), V(0, 0.52, 0.003), 0.020, 0.012, V(1, 0, 0), M_RUBBER)
    cyl("wiper", V(0, 0, 0.0), "z", 0.014, 0.010, 0.016, 8, M_DARKCH)
    # anchors keep the original wiper pivots (windscreen plane from the earlier model)
    a_base, a_top, belt, roof = 0.95, 0.30, 0.94, 1.40
    d = V(0, roof - belt, a_top - a_base)
    d = d / np.linalg.norm(d)
    n = V(0, -d[2], d[1])
    ANCHORS["wipers"] = [tuple(V(x, belt, a_base) + d * 0.035 + n * 0.012) for x in (0.55, -0.05)]
    ANCHORS["wiper_tilt"] = round(math.degrees(math.atan2(d[2], d[1])), 3)
    # the rubber, from its inner end to its outer end along the arm, and the glass it wipes as a 9 x 5 grid of
    # points, rows from the scuttle up (WindscreenRain in the renderer hangs the raindrops on these)
    ANCHORS["wiper_blade"] = (0.10, 0.52, 0.0)
    ANCHORS["screen"] = [tuple(screen_pt(True, c, y)) for y in np.linspace(0.975, 1.33, 5) for c in np.linspace(-0.93, 0.93, 9)]


def build_rear_riser():
    P = [[V(x, y, -1.36) for x in (-0.64, 0.0, 0.64)] for y in (0.235, 0.47)]
    grid("body", P, M_PLAS, out=(0, 0, 1))
    for sgn in (1, -1):
        P = [[V(sgn * 0.64, y, z) for z in (-1.36, -1.82)] for y in (0.47, 0.935)]
        grid("body", P, M_PLAS2, out=(-sgn, 0, 0))


# ============================================================= PAINTING ====
BLK = (25, 25, 27, 255)
BLK2 = (18, 18, 20, 255)
GAP = (11, 11, 13, 255)
REDL = (190, 24, 28, 255)
WHITE = (236, 236, 230, 255)


def coords(p):
    """World-unit coordinate arrays (supersampled) of a panel."""
    H, W = p.det.size[1], p.det.size[0]
    xs_ = (np.arange(W, dtype=np.float32) + 0.5) / SS
    ys_ = (np.arange(H, dtype=np.float32) + 0.5) / SS
    u = (xs_ - p.PAD) / (p.w - 2 * p.PAD)
    if p.flip:
        u = 1 - u
    v = (ys_ - p.PAD) / (p.h - 2 * p.PAD)
    A = p.a0 + u * (p.a1 - p.a0)
    B = p.b1 - v * (p.b1 - p.b0)
    return A[None, :], B[:, None]


def shade_fn(p, fn):
    A, B = coords(p)
    arr = np.clip(fn(A, B), 0, 255).astype(np.uint8)
    p.sh = Image.fromarray(np.broadcast_to(arr, (p.det.size[1], p.det.size[0])).copy(), "L")
    p.ds = ImageDraw.Draw(p.sh)


def gap_line(p, pts, w=0.0042):
    p.line(pts, GAP, w)


def arc_text(p, cx, cy, radius, txt, size, start_deg, color):
    """Text around a circle; angles are clockwise from the +b axis, glyph tops point outwards."""
    ang = start_deg
    fnt = font(size * p.ppm())
    for ch in txt:
        w = fnt.getlength(ch)
        adv = math.degrees((w / p.ppm()) / radius)
        a = ang + adv / 2
        px, py = p.pix(cx + radius * math.sin(math.radians(a)), cy + radius * math.cos(math.radians(a)))
        im = Image.new("RGBA", (int(w * 2 + 8), int(size * p.ppm() * 2 + 8)), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((im.size[0] / 2, im.size[1] / 2), ch, font=fnt, fill=color, anchor="mm")
        im = im.rotate(-a, resample=Image.BICUBIC, expand=True)
        p.det.alpha_composite(im, (int(px - im.size[0] / 2), int(py - im.size[1] / 2)))
        ang += adv
    p.dd = ImageDraw.Draw(p.det)


def paint_side():
    p = P_SIDE
    p.flip = True
    shade_fn(p, lambda A, B: np.interp(B, [0.19, 0.28, 0.40, 0.52, 0.75, 0.79, 0.84, 0.935, 1.375],
                                       [140, 190, 238, 250, 255, 238, 250, 253, 255]) * (0.965 + 0.035 * np.clip(1 - np.abs(A) / 2.0, 0, 1)))
    # sills and bumper wrap-arounds
    p.rrect(-0.93, 0.185, 0.83, 0.322, 0.02, BLK)
    p.rect(1.48, 0.185, 1.995, 0.525, BLK)
    p.rect(-1.995, 0.185, -1.58, 0.525, BLK)
    p.line([(-1.99, 0.505), (1.99, 0.505)], REDL, 0.0035)
    # bumper ledge shadow
    p.line([(1.48, 0.526), (1.99, 0.526)], GAP, 0.004)
    p.line([(-1.99, 0.526), (-1.58, 0.526)], GAP, 0.004)
    # side protection strip with red pinstripe
    p.rect(-1.995, 0.528, 1.995, 0.602, BLK)
    p.line([(-1.99, 0.565), (1.99, 0.565)], REDL, 0.0032)
    # shut lines
    gap_line(p, [(0.80, 0.322), (0.80, 0.935)])
    gap_line(p, [(0.80, 0.322), (0.80, 0.935)], 0.0042)
    gap_line(p, [(-0.56, 0.322), (-0.56, 0.935)])
    gap_line(p, [(0.80, 0.325), (-0.56, 0.325)])
    gap_line(p, [(0.80, 0.935), (-0.56, 0.935)], 0.003)
    # highlight beside the shut lines
    for z in (0.792, -0.568):
        p.line([(z, 0.34), (z, 0.92)], 255, 0.002, layer="s")
    # handle recess, lock
    p.rrect(-0.485, 0.826, -0.315, 0.897, 0.012, (12, 12, 14, 255))
    # crease reflection lines in the shade layer
    p.line([(-1.95, 0.775), (1.95, 0.775)], 255, 0.003, layer="s")
    p.line([(-1.95, 0.755), (1.95, 0.755)], 225, 0.004, layer="s")
    # fuel-filler outline is geometry; wing arch shadows
    for wz in (WZF, WZR):
        p.circle(wz, WY, RA + 0.075, 232, layer="s")
        p.circle(wz, WY, RA + 0.052, 214, layer="s")
        p.circle(wz, WY, RA + 0.03, 190, layer="s")
        p.circle(wz, WY, RA + 0.012, 160, layer="s")
        p.circle(wz, WY, RA + 0.0, 0, layer="s")


def paint_front():
    p = P_FRONT
    p.vgrad([(0.19, 160), (0.30, 215), (0.52, 250), (0.8, 255)])
    p.rect(-0.70, 0.19, 0.70, 0.787, BLK)       # nose, bumper
    noise_overlay(p, 4, 3)
    p.dd = ImageDraw.Draw(p.det)
    # bonnet shut line
    gap_line(p, [(-0.70, 0.787), (0.70, 0.787)], 0.0045)
    # bumper: ledge and red stripe
    p.line([(-0.70, 0.534), (0.70, 0.534)], GAP, 0.006)
    p.line([(-0.70, 0.508), (0.70, 0.508)], REDL, 0.0042)
    p.line([(-0.70, 0.25), (0.70, 0.25)], (40, 40, 44, 255), 0.004)
    # grille: black mesh, red surround
    p.rect(-0.31, 0.635, 0.31, 0.75, (9, 9, 10, 255))
    for k in range(10):
        y = 0.642 + k * 0.0105
        p.rect(-0.30, y, 0.30, y + 0.0048, (34, 34, 38, 255))
    for k in range(-5, 6):
        p.line([(k * 0.055, 0.64), (k * 0.055, 0.745)], (24, 24, 27, 255), 0.0035)
    p.rect(-0.31, 0.745, 0.31, 0.752, REDL)
    p.rect(-0.318, 0.632, 0.318, 0.636, REDL)
    p.rect(-0.318, 0.632, -0.313, 0.752, REDL)
    p.rect(0.313, 0.632, 0.318, 0.752, REDL)
    p.text(-0.215, 0.692, "GTI", 0.034, (214, 30, 34, 255))
    p.rrect(-0.262, 0.668, -0.168, 0.716, 0.004, None, outline=(150, 150, 156, 255), width=2)
    # lamp pockets
    for sgn in (1, -1):
        for x0, x1 in ((0.39, 0.51), (0.525, 0.645)):
            p.rect(sgn * x0, 0.63, sgn * x1, 0.75, (8, 8, 9, 255))
        # lower intake
    p.rect(-0.40, 0.40, 0.40, 0.47, (8, 8, 9, 255))
    for k in range(5):
        p.rect(-0.39, 0.408 + k * 0.012, 0.39, 0.414 + k * 0.012, (36, 36, 40, 255))
    # indicator pockets / plate backing
    p.rect(-0.28, 0.28, 0.28, 0.40, (14, 14, 16, 255))
    # bumper corner end caps (black seam marks)
    for sgn in (1, -1):
        p.line([(sgn * 0.69, 0.20), (sgn * 0.69, 0.78)], GAP, 0.003)


def paint_rear():
    p = P_REAR
    p.vgrad([(0.19, 160), (0.30, 215), (0.52, 250), (0.96, 255)])
    p.rect(-0.70, 0.19, 0.70, 0.545, BLK)
    noise_overlay(p, 3, 5)
    p.dd = ImageDraw.Draw(p.det)
    p.line([(-0.70, 0.527), (0.70, 0.527)], REDL, 0.004)
    p.line([(-0.70, 0.548), (0.70, 0.548)], GAP, 0.005)
    # plate recess and tailgate seams
    p.rect(-0.30, 0.595, 0.30, 0.70, BLK2)
    gap_line(p, [(-0.70, 0.60), (-0.30, 0.60)], 0.004)
    gap_line(p, [(0.30, 0.60), (0.70, 0.60)], 0.004)
    gap_line(p, [(-0.69, 0.60), (-0.69, 0.93)], 0.003)
    gap_line(p, [(0.69, 0.60), (0.69, 0.93)], 0.003)
    # lamp pockets
    for sgn in (1, -1):
        p.rect(sgn * 0.43, 0.64, sgn * 0.70, 0.86, (10, 10, 12, 255))
    # badges: VW (geometry), GTI, Golf
    p.rrect(-0.37, 0.762, -0.25, 0.802, 0.004, (24, 24, 26, 255))
    p.text(-0.31, 0.782, "GTI", 0.030, (214, 30, 34, 255))
    p.text(0.30, 0.78, "Golf", 0.034, (190, 194, 200, 255))
    p.rect(-0.13, 0.88, 0.13, 0.932, BLK2)


def paint_hood():
    p = P_HOOD
    shade_fn(p, lambda A, B: (232 + 23 * (1 - (A / 0.835) ** 2) - 14 * np.clip((B - 1.8) / 0.17, 0, 1) ** 2) * 0.99)
    for sgn in (1, -1):
        gap_line(p, [(sgn * 0.655, 1.94), (sgn * 0.655, 0.955)], 0.0042)
        gap_line(p, [(sgn * 0.655, 0.955), (sgn * 0.745, 0.955)], 0.0042)
    gap_line(p, [(-0.655, 1.94), (0.655, 1.94)], 0.0042)
    gap_line(p, [(-0.745, 0.955), (0.745, 0.955)], 0.0042)
    for sgn in (1, -1):
        p.line([(sgn * 0.635, 1.93), (sgn * 0.635, 0.97)], 255, 0.003, layer="s")


def paint_roof():
    p = P_ROOF
    shade_fn(p, lambda A, B: 238 + 17 * (1 - (A / 0.62) ** 2))
    for sgn in (1, -1):
        p.line([(sgn * 0.585, 0.30), (sgn * 0.585, -1.37)], GAP, 0.003)
    p.line([(-0.58, 0.29), (0.58, 0.29)], GAP, 0.003)


def paint_lamps_misc():
    # headlamp lens: silver reflector, bulb, flutes
    p = P_LAMP
    p.rect(-0.06, -0.06, 0.06, 0.06, (14, 14, 16, 255))
    for k in range(14):
        r = 0.052 - k * 0.0035
        g = int(86 + 150 * (k / 14) ** 0.8)
        p.circle(0, 0, r, (g, g + 3, g + 8, 255))
    p.circle(0, 0, 0.0155, (232, 230, 205, 255))
    p.circle(0, 0, 0.0155, (60, 60, 66, 255), outline=(60, 60, 66, 255), width=SS)
    p.circle(0, 0, 0.012, (240, 238, 215, 255))
    p.rect(-0.052, -0.004, 0.052, 0.004, (40, 40, 46, 130))
    for k in range(-4, 5):
        p.line([(k * 0.011, -0.05), (k * 0.011, 0.05)], (220, 230, 240, 28), 0.0018)
    p.circle(0, 0, 0.052, None, outline=(50, 50, 56, 255), width=SS * 2)
    # VW roundel
    p = P_ROUNDEL
    p.rect(-0.04, -0.04, 0.04, 0.04, (24, 24, 26, 255))
    p.circle(0, 0, 0.037, (200, 204, 210, 255))
    p.circle(0, 0, 0.0335, (18, 50, 112, 255))
    p.circle(0, 0, 0.0295, (240, 240, 236, 255), outline=None)
    p.circle(0, 0, 0.0275, (18, 50, 112, 255))
    p.text(0, 0.004, "V", 0.030, (240, 240, 236, 255))
    p.text(0, -0.011, "W", 0.030, (240, 240, 236, 255))
    p.line([(-0.012, 0.011), (0.012, 0.011)], (18, 50, 112, 255), 0.002)
    # mirror glass away from the driver's eye: sky over a hazy horizon over the road
    p = P_MIRRORG
    stops = ((0.0, (38, 42, 46)), (0.34, (70, 76, 80)), (0.44, (150, 164, 172)), (0.50, (196, 210, 222)), (0.62, (150, 182, 216)), (1.0, (96, 138, 196)))
    for k in range(40):
        t = (k + 0.5) / 40
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t0 <= t <= t1:
                f = (t - t0) / (t1 - t0)
                p.rect(-0.1, k / 40, 1.1, (k + 1) / 40 + 0.004, tuple(int(round(lerp(a, b, f))) for a, b in zip(c0, c1)) + (255,))
    p.poly([(0.0, 1.0), (0.42, 1.0), (0.12, 0.0), (0.0, 0.0)], (255, 255, 255, 26))
    # plates
    for p, txt in ((P_PLATE_F, "GTI 1987"), (P_PLATE_R, "GTI 1987")):
        p.rect(p.a0, p.b0, p.a1, p.b1, (236, 236, 228, 255) if p is P_PLATE_F else (232, 190, 36, 255))
        p.rrect(p.a0 + 0.004, p.b0 + 0.004, p.a1 - 0.004, p.b1 - 0.004, 0.008, None, outline=(20, 20, 22, 255), width=SS * 2)
        p.text(0.0, (p.b0 + p.b1) / 2 + 0.002, txt, 0.07, (14, 14, 16, 255))
    # tail lamp: red lens with ribs, amber, reverse, chrome dividers
    p = P_TAIL
    p.rect(0.43, 0.64, 0.70, 0.86, (136, 10, 16, 255))
    for k in range(32):
        y = 0.645 + k * 0.0068
        p.line([(0.43, y), (0.70, y)], (96, 6, 10, 255), 0.0014)
    p.rect(0.43, 0.775, 0.70, 0.86, (208, 112, 12, 255))
    for k in range(10):
        y = 0.78 + k * 0.0078
        p.line([(0.43, y), (0.70, y)], (160, 82, 8, 255), 0.0014)
    p.rect(0.43, 0.64, 0.555, 0.675, (206, 208, 214, 255))
    for yy in (0.775, 0.675):
        p.line([(0.43, yy), (0.70, yy)], (176, 178, 184, 255), 0.0045)
    p.line([(0.555, 0.64), (0.555, 0.675)], (176, 178, 184, 255), 0.0045)
    p.rect(0.43, 0.64, 0.70, 0.86, None, outline=(20, 20, 22, 255), width=SS * 2)
    # glow masks
    for pan, col in ((P_GLOW_A, (255, 170, 40)), (P_GLOW_RED, (255, 36, 28)), (P_GLOW_W, (255, 250, 240))):
        pan.rect(pan.a0, pan.b0, pan.a1, pan.b1, col + (255,))
    p = P_GLOW_R
    p.map(-1, 1, -1, 1)
    arr = np.zeros((p.det.size[1], p.det.size[0], 4), np.uint8)
    yy, xx = np.mgrid[0:arr.shape[0], 0:arr.shape[1]]
    d = np.hypot((xx - arr.shape[1] / 2) / (arr.shape[1] / 2), (yy - arr.shape[0] / 2) / (arr.shape[0] / 2))
    v = np.clip(1.15 - d * 0.7, 0, 1) * 255
    arr[..., 0], arr[..., 1], arr[..., 2], arr[..., 3] = v, v * 0.97, v * 0.9, 255
    p.det = Image.fromarray(arr, "RGBA")
    p.dd = ImageDraw.Draw(p.det)
    # beam wedge
    p = P_BEAM
    arr = np.zeros((p.det.size[1], p.det.size[0], 4), np.uint8)
    yy, xx = np.mgrid[0:arr.shape[0], 0:arr.shape[1]]
    u, v = xx / arr.shape[1], yy / arr.shape[0]
    val = np.clip((1 - v) ** 1.6 * (1 - np.abs(2 * u - 1) ** 2), 0, 1) * 255
    arr[..., 0], arr[..., 1], arr[..., 2], arr[..., 3] = val, val * 0.96, val * 0.8, 255
    p.det = Image.fromarray(arr, "RGBA")
    p.dd = ImageDraw.Draw(p.det)


def paint_wheel_tex():
    p = P_WHEEL
    p.rect(-0.29, -0.29, 0.29, 0.29, (13, 13, 14, 255))
    for r, c in ((0.282, 26), (0.262, 20), (0.236, 24), (0.214, 18), (0.2, 28)):
        p.circle(0, 0, r, None, outline=(c, c, c + 1, 255), width=SS * 2)
    arc_text(p, 0, 0, 0.222, "GOODYEAR EAGLE 185/60 R14 82H TUBELESS", 0.0145, 20, (150, 150, 154, 255))
    arc_text(p, 0, 0, 0.247, "RADIAL  TREADWEAR 220  TRACTION AA", 0.0105, 200, (96, 96, 100, 255))
    # radial rim mouldings
    for k in range(60):
        a = 2 * math.pi * k / 60
        p.line([(0.19 * math.cos(a), 0.19 * math.sin(a)), (0.205 * math.cos(a), 0.205 * math.sin(a))], (34, 34, 36, 255), 0.0025)
    # tread
    p = P_TREAD
    p.rect(0, 0, 1, 1, (20, 20, 21, 255))
    for gx in (0.18, 0.5, 0.82):
        p.rect(0, gx - 0.035, 1, gx + 0.035, (6, 6, 7, 255))
    for k in range(4):
        u = k / 4 + 0.05
        for gx in (0.0, 0.5):
            p.line([(u, 0.04 + gx * 1.0), (u + 0.2, 0.46 + gx * 1.0)], (7, 7, 8, 255), 0.02)
        p.line([(u, 0.0), (u + 0.12, 0.17)], (7, 7, 8, 255), 0.02)
    noise_overlay(p, 4, 7)
    # brake disc
    p = P_BRAKE
    p.rect(-0.14, -0.14, 0.14, 0.14, (0, 0, 0, 255))
    for k in range(22):
        g = 150 - k * 2
        p.circle(0, 0, 0.14 - k * 0.0028, (g, g - 2, g - 6, 255))
    for k in range(10):
        a = 2 * math.pi * k / 10
        p.circle(0.108 * math.cos(a), 0.108 * math.sin(a), 0.0065, (30, 30, 32, 255))
    p.circle(0, 0, 0.075, (82, 80, 78, 255))
    # hub badge
    p = P_HUB
    p.circle(0, 0, 0.022, (20, 50, 110, 255))
    p.circle(0, 0, 0.0195, (240, 240, 236, 255))
    p.circle(0, 0, 0.0175, (20, 50, 110, 255))
    p.text(0, 0.002, "V", 0.016, (240, 240, 236, 255))
    p.text(0, -0.006, "W", 0.016, (240, 240, 236, 255))


# ======================================================= INTERIOR PAINT ====
def tartan_array(wpx, hpx, period, seed=1):
    u = (np.arange(wpx)[None, :] % period) / period
    v = (np.arange(hpx)[:, None] % period) / period
    base = np.array([34, 34, 38], float)
    bands = [(0.34, 0.50, (80, 80, 86)), (0.58, 0.64, (178, 22, 28)), (0.82, 0.85, (214, 214, 208))]

    def colour(t):
        out = np.broadcast_to(base, t.shape + (3,)).copy()
        for a, b, c in bands:
            m = (t >= a) & (t < b)
            out[m] = c
        return out

    ch, cv = colour(v + 0 * u), colour(u + 0 * v)
    c = 0.5 * (ch + cv)
    xx, yy = np.meshgrid(np.arange(wpx), np.arange(hpx))
    c += np.where((xx + yy) % 3 == 0, 9.0, 0.0)[..., None]
    rng = np.random.default_rng(seed)
    c += rng.normal(0, 3.0, c.shape[:2] + (1,))
    return np.clip(c, 0, 255).astype(np.uint8)


def set_det(p, arr):
    p.det = Image.fromarray(arr, "RGBA").resize((p.w * SS, p.h * SS), Image.NEAREST)
    p.dd = ImageDraw.Draw(p.det)


def dial_face(p, cx, cy, r, vmax, step, label, red_from, ink, fmt, glow=False, fsize=0.0085):
    bg = (4, 4, 5, 255) if not glow else (0, 0, 0, 255)
    p.circle(cx, cy, r, bg, outline=(110, 110, 118, 255) if not glow else (70, 40, 10, 255), width=SS * 2)
    n = int(round(vmax / step))
    for i in range(n * 2 + 1):
        v = i * step / 2
        th = math.radians(-135 + 270 * v / vmax)
        major = i % 2 == 0
        r0 = r - (0.0105 if major else 0.0065)
        col = ink
        if red_from is not None and v >= red_from:
            col = (235, 60, 44, 255) if not glow else (255, 70, 40, 255)
        p.line([(cx - math.sin(th) * r0, cy + math.cos(th) * r0), (cx - math.sin(th) * (r - 0.004), cy + math.cos(th) * (r - 0.004))], col, 0.0022 if major else 0.0011)
        if major:
            rl = r - 0.0245
            p.text(cx - math.sin(th) * rl, cy + math.cos(th) * rl, fmt(v), fsize, col)
    p.text(cx, cy - r * 0.50, label, 0.0075, (170, 170, 176, 255) if not glow else (255, 150, 50, 255))


def paint_dash_cluster():
    amber = (255, 150, 50, 255)
    white = (236, 236, 230, 255)
    for p, glow in ((P_CLUSTER, False), (P_CLUSTER_G, True)):
        ink = amber if glow else white
        if not glow:
            p.rect(-0.2, -0.09, 0.2, 0.09, (10, 10, 11, 255))
        dial_face(p, 0.088, 0.0, 0.072, 7, 1, "x1000 /min", 6.5, ink, lambda v: str(int(v)), glow)
        dial_face(p, -0.088, 0.0, 0.072, 220, 20, "km/h", None, ink, lambda v: str(int(v)), glow, 0.0072)
        # fuel gauge
        cx, cy, r = 0.0, -0.058, 0.027
        for i in range(9):
            th = math.radians(-60 + 120 * i / 8)
            col = (235, 60, 44, 255) if i == 0 else ink
            if glow and i == 0:
                col = (255, 70, 40, 255)
            p.line([(cx - math.sin(th) * (r - 0.0065), cy + math.cos(th) * (r - 0.0065) - 0.01), (cx - math.sin(th) * r, cy + math.cos(th) * r - 0.01)], col, 0.0014 if i % 4 == 0 else 0.0008)
        p.text(cx + 0.026, cy - 0.016, "E", 0.0065, (235, 60, 44, 255) if not glow else (255, 70, 40, 255))
        p.text(cx - 0.026, cy - 0.016, "F", 0.0065, ink)
        p.rect(cx - 0.007, cy - 0.043, cx + 0.007, cy - 0.032, ink)
        # coolant temperature gauge above the fuel gauge, C at the viewer's left to H at the right; 0 deg = normal
        hot = (235, 60, 44, 255) if not glow else (255, 70, 40, 255)
        tx, ty, tr = 0.0, TEMP_B, TEMP_R
        arc = lambda deg, rad: (tx - math.sin(math.radians(deg)) * rad, ty + math.cos(math.radians(deg)) * rad)
        p.line([arc(d_, tr + 0.0022) for d_ in np.linspace(22, 50, 20)], hot, 0.0024)
        for i in range(9):
            th = -50 + 12.5 * i
            p.line([arc(th, tr - (0.0068 if i % 4 == 0 else 0.0045)), arc(th, tr)], ink, 0.0014 if i % 4 == 0 else 0.0008)
        p.text(tx + 0.0125, ty - 0.0075, "C", 0.0058, ink)
        p.text(tx - 0.0125, ty - 0.0075, "H", 0.0058, hot)
        # odometer window under the rev counter
        p.rect(0.088 - 0.028, -0.052, 0.088 + 0.028, -0.036, (6, 6, 7, 255) if not glow else (0, 0, 0, 255), outline=(90, 90, 96, 255) if not glow else (80, 50, 10, 255), width=SS)
        p.text(0.088, -0.044, "128475.3", 0.0095, (230, 230, 220, 255) if not glow else amber)
        # tell-tale cluster along the top
        if not glow:
            tells = [((20, 70, 30, 255), -0.050), ((14, 28, 70, 255), -0.027), ((70, 12, 12, 255), -0.007), ((70, 52, 8, 255), 0.013), ((70, 12, 12, 255), 0.033), ((20, 70, 30, 255), 0.052)]
            for col, a in tells:
                p.rrect(a - 0.008, 0.062, a + 0.008, 0.078, 0.003, col)
    # radio, heater controls, ashtray
    p = P_RADIO
    p.map(-0.17, 0.17, 0.52, 0.82, flip=True)
    p.rect(-0.17, 0.52, 0.17, 0.82, (24, 24, 26, 255))
    noise_overlay(p, 3, 31)
    p.dd = ImageDraw.Draw(p.det)
    p.rect(-0.12, 0.705, 0.12, 0.805, (28, 28, 30, 255), outline=(70, 70, 74, 255), width=SS)
    p.rect(-0.085, 0.77, 0.085, 0.795, (40, 70, 44, 255))
    p.text(0.0, 0.7825, "107.7", 0.014, (170, 230, 160, 255))
    for x in (-0.098, 0.098):
        p.circle(x, 0.742, 0.0155, (14, 14, 15, 255), outline=(120, 120, 126, 255), width=SS * 2)
        p.line([(x, 0.742), (x, 0.755)], (230, 230, 230, 255), 0.002)
    p.rect(-0.06, 0.728, 0.06, 0.741, (6, 6, 7, 255))
    for k in range(6):
        p.rect(-0.07 + k * 0.024, 0.711, -0.05 + k * 0.024, 0.721, (60, 60, 64, 255))
    p.rect(-0.15, 0.595, 0.15, 0.700, (26, 26, 28, 255), outline=(60, 60, 64, 255), width=SS)
    for k, x in enumerate((-0.085, -0.035, 0.015)):
        p.rect(x - 0.003, 0.612, x + 0.003, 0.685, (8, 8, 9, 255))
        yk = 0.625 + 0.045 * (k % 2)
        p.rect(x - 0.009, yk - 0.006, x + 0.009, yk + 0.006, (170, 170, 176, 255))
    p.circle(0.095, 0.648, 0.020, (14, 14, 15, 255), outline=(150, 150, 156, 255), width=SS * 2)
    p.line([(0.095, 0.648), (0.095, 0.667)], (240, 240, 240, 255), 0.0025)
    p.rect(0.06, 0.612, 0.13, 0.622, (180, 40, 30, 255))
    p.rect(-0.085, 0.525, 0.085, 0.585, (40, 40, 44, 255), outline=(110, 110, 116, 255), width=SS)
    p.text(0.0, 0.555, "Ash", 0.012, (170, 170, 176, 255))
    # glovebox lid
    p = P_GLOVE
    p.map(-0.64, -0.18, 0.61, 0.81, flip=True)
    p.rect(-0.64, 0.61, -0.18, 0.81, (38, 38, 41, 255))
    noise_overlay(p, 3, 32)
    p.dd = ImageDraw.Draw(p.det)
    p.rect(-0.64, 0.61, -0.18, 0.79, None, outline=(14, 14, 16, 255), width=SS * 2)
    p.rrect(-0.455, 0.775, -0.365, 0.788, 0.004, (60, 60, 64, 255))
    p.text(-0.41, 0.70, "GTI", 0.05, (210, 28, 32, 255))
    # dash top and fascia grain
    p = P_DASHTOP
    noise_overlay(p, 5, 33, 1)
    p.dd = ImageDraw.Draw(p.det)
    p.rect(-0.09, 0.88, 0.09, 0.93, (20, 20, 22, 255), outline=(14, 14, 16, 255), width=SS)
    for k in range(9):
        p.line([(-0.085 + k * 0.0215, 0.884), (-0.085 + k * 0.0215, 0.926)], (30, 30, 33, 255), 0.0025)
    p = P_DASHFACE
    noise_overlay(p, 5, 34, 1)
    p.dd = ImageDraw.Draw(p.det)
    for y in (0.805, 0.665):
        p.line([(-0.78, y), (0.78, y)], (16, 16, 18, 255), 0.0035)
    p.rect(0.22, 0.55, 0.60, 0.66, (32, 32, 35, 255), outline=(16, 16, 18, 255), width=SS)
    # seat tartan
    set_det(P_TARTAN, np.dstack([tartan_array(P_TARTAN.w, P_TARTAN.h, 36), np.full((P_TARTAN.h, P_TARTAN.w), 255, np.uint8)]))
    # door cards: vinyl with tartan insert, carpet lower part
    p = P_DOOR
    p.rect(-0.62, 0.25, 0.82, 0.95, (36, 36, 40, 255))
    noise_overlay(p, 4, 35, 1)
    p.dd = ImageDraw.Draw(p.det)
    ya, yb = 0.40, 0.62
    x0, x1 = p.pix(-0.45, yb)[0], p.pix(0.72, ya)[0]
    y0, y1 = p.pix(-0.45, yb)[1], p.pix(0.72, ya)[1]
    tw, th_ = int(x1 - x0), int(y1 - y0)
    tart = tartan_array(max(8, tw // SS), max(8, th_ // SS), 34, 9)
    tim = Image.fromarray(np.dstack([tart, np.full(tart.shape[:2], 255, np.uint8)]), "RGBA").resize((tw, th_), Image.NEAREST)
    p.det.paste(tim, (int(x0), int(y0)))
    p.dd = ImageDraw.Draw(p.det)
    p.dd.rectangle([x0, y0, x1, y1], outline=(12, 12, 14, 255), width=SS * 3)
    p.line([(0.82, 0.66), (-0.62, 0.66)], (14, 14, 16, 255), 0.004)
    p.line([(0.82, 0.78), (-0.62, 0.78)], (16, 16, 18, 255), 0.003)
    p.rect(0.82, 0.25, -0.62, 0.30, (28, 28, 30, 255))
    # carpet, headliner, grille, golf ball knob
    p = P_CARPET
    noise_overlay(p, 9, 36, 1)
    p.dd = ImageDraw.Draw(p.det)
    p = P_HEADL
    noise_overlay(p, 6, 37, 1)
    p.dd = ImageDraw.Draw(p.det)
    p = P_GRILLE
    for i in range(16):
        for j in range(16):
            p.circle(i / 16 + 1 / 32, j / 16 + 1 / 32, 0.014, (66, 66, 70, 255))
    p = P_KNOB
    p.rect(-0.022, -0.022, 0.022, 0.022, (236, 236, 230, 255))
    for i in range(-5, 6):
        for j in range(-5, 6):
            x, y = i * 0.0085 + (0.004 if j % 2 else 0), j * 0.0074
            if math.hypot(x, y) < 0.0235:
                p.circle(x, y, 0.0024, (196, 196, 190, 255))
    p.circle(0, 0, 0.0145, None, outline=(150, 150, 146, 255), width=SS)
    # shift pattern printed on top
    p.text(-0.0075, 0.0075, "1", 0.0075, (30, 30, 30, 255))
    p.text(0.0, 0.0075, "3", 0.0075, (30, 30, 30, 255))
    p.text(0.0075, 0.0075, "5", 0.0075, (30, 30, 30, 255))
    p.text(-0.0075, -0.0075, "2", 0.0075, (30, 30, 30, 255))
    p.text(0.0, -0.0075, "4", 0.0075, (30, 30, 30, 255))
    p.text(0.0075, -0.0075, "R", 0.0075, (30, 30, 30, 255))
    p.line([(-0.0075, -0.0075), (-0.0075, 0.0075)], (30, 30, 30, 255), 0.001)
    p.line([(0.0, -0.0075), (0.0, 0.0075)], (30, 30, 30, 255), 0.001)
    p.line([(0.0075, -0.0075), (0.0075, 0.0075)], (30, 30, 30, 255), 0.001)
    p.line([(-0.0075, 0.0), (0.0075, 0.0)], (30, 30, 30, 255), 0.001)


# ================================================================ EXPORT ==
def compose_atlas():
    det = np.zeros((ATLAS, ATLAS, 4), np.uint8)
    paint = np.full((ATLAS, ATLAS, 4), 255, np.uint8)
    for p in panels:
        a = np.asarray(p.det).astype(np.float32)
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
        sh = np.asarray(p.sh).astype(np.float32).reshape(p.h, SS, p.w, SS).mean((1, 3))
        paint[p.y:p.y + p.h, p.x:p.x + p.w, :3] = sh[..., None]
    return det, paint


ANCHORS = {}


def export_mesh():
    out = {"scale": S, "parts": {}, "anchors": {}}
    for name, quads in parts.items():
        if not quads:
            continue
        flat = []
        for p, uv, n in quads:
            for v, t in zip(p, uv):
                flat += [round(float(c) * S, 4) for c in v] + [round(float(t[0]), 5), round(float(t[1]), 5)]
            flat += [round(float(c), 3) for c in n]
        out["parts"][name] = flat
    sc = lambda v: [round(float(c) * S, 4) for c in v]
    out["anchors"] = {
        "wheels": [sc((WX, WY, WZF)), sc((-WX, WY, WZF)), sc((WX, WY, WZR)), sc((-WX, WY, WZR))],
        "steering": sc(STEER_PIVOT), "steering_tilt": STEER_TILT,
        "exhaust": sc(EXHAUST), "seats": [sc(s) for s in SEATS],
        "wheel_radius": round(WR * S, 4),
    }
    for k, v in ANCHORS.items():
        if k == "gear_len":
            out["anchors"][k] = round(v * S, 4)
        else:
            out["anchors"][k] = [sc(x) for x in v] if isinstance(v, list) else (sc(v) if isinstance(v, (tuple, np.ndarray)) else v)
    os.makedirs(os.path.join(ASSETS, "models/entity"), exist_ok=True)
    with open(os.path.join(ASSETS, "models/entity/golf_gti.json"), "w") as f:
        json.dump(out, f, separators=(",", ":"))
    return out


# ================================================================ PREVIEW ==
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


def scene(steer=0.0, wiper=85.0, lights=(), speed=0.0, rpm=0.0, fuel=0.6, gear=0, handbrake=False, throttle=0.0, brake=False, wheel_spin=0.3,
          panels=PANELS, body=True, wheel_part="wheel", dynamic=True, belts=(), temp=0.0, country=False):
    """Returns {layer: quads} with animated parts placed the way GolfRenderer places them."""
    I = np.eye(4)
    inst = defaultdict(list)
    # the Country's body rides higher over the same wheels
    L = trans((0, COUNTRY_LIFT, 0)) if country else I

    def add(layer, part, M=I, lifted=True):
        if lifted:
            M = L @ M
        for p, uv, n in parts.get(part, []):
            pp = [(M @ np.append(v, 1))[:3] for v in p]
            nn = M[:3, :3] @ n
            inst[layer].append((pp, uv, nn))

    if body:
        add("paint", "body_paint")
        add("opaque_c", "body_paint")
        add("opaque", "body")
        add("glass", "glass")
        add("opaque", "exhaust")
    for pn in panels:
        add("paint", pn + "_paint")
        add("opaque_c", pn + "_paint")
        add("opaque", pn)
        add("glass", pn + "_glass")
        if pn.startswith("door_"):
            add("opaque", "mirror_" + pn[-1])
            add("opaque", "mirror_" + pn[-1] + "_glass")
    for i, (sx, wz) in enumerate(((1, WZF), (-1, WZF), (1, WZR), (-1, WZR))):
        M = trans((sx * WX, WY, wz))
        if wz > 0:
            M = M @ rot_y(math.radians(steer * 30))
        if sx < 0:
            M = M @ rot_y(math.pi)
        if body:
            add("opaque", wheel_part, M @ rot_x(wheel_spin * (1 + 0.3 * i)), lifted=False)
    if country and body:
        for part in ("country_bar", "country_guard", "country_carrier"):
            add("opaque", part)
        add("opaque", wheel_part, trans(COUNTRY_SPARE) @ rot_y(math.pi / 2))
    for name, M in (dynamic_matrices(steer, wiper, speed, rpm, fuel, gear, handbrake, throttle, brake, temp) if body and dynamic else []):
        add("opaque", name, M)
    for i in belts:
        add("opaque", "belt_worn_%d" % i)
    for l in lights:
        add("add", l)
    return inst


GEAR_POS = {-1: (-0.045, -0.05), 0: (0, 0), 1: (0.045, 0.05), 2: (0.045, -0.05), 3: (0, 0.05), 4: (0, -0.05), 5: (-0.045, 0.05)}


def dynamic_matrices(steer, wiper, speed, rpm, fuel, gear, handbrake, throttle, brake, temp=0.0):
    """Matrices for animated cabin parts; mirrors GolfRenderer."""
    out = []
    if "steering" in parts:
        out.append(("steering", trans(STEER_PIVOT) @ rot_x(math.radians(STEER_TILT)) @ rot_z(math.radians(steer * 120))))
    for pv in ANCHORS.get("wipers", []):
        out.append(("wiper", trans(pv) @ rot_x(math.radians(ANCHORS["wiper_tilt"])) @ rot_z(math.radians(wiper))))
    for name, pv in (("needle_rpm", "dial_rpm"), ("needle_speed", "dial_speed"), ("needle_fuel", "dial_fuel"), ("needle_temp", "dial_temp")):
        if name in parts and pv in ANCHORS:
            ang = {"needle_rpm": -135 + 270 * clamp(rpm / 7000, 0, 1), "needle_speed": -135 + 270 * clamp(speed * 3.6 / 220, 0, 1),
                   "needle_fuel": -60 + 120 * clamp(fuel, 0, 1), "needle_temp": 50 * clamp(temp, -1, 1)}[name]
            out.append((name, trans(ANCHORS[pv]) @ rot_x(math.radians(ANCHORS["dial_tilt"])) @ rot_z(math.radians(ang))))
    if "gear_lever" in parts and "gear_pivot" in ANCHORS:
        gx, gz = GEAR_POS.get(gear, (0, 0))
        L = ANCHORS["gear_len"]
        M = trans(ANCHORS["gear_pivot"]) @ rot_z(math.atan2(-gx, L)) @ rot_x(math.atan2(gz, L))
        out.append(("gear_lever", M))
    if "handbrake" in parts and "handbrake_pivot" in ANCHORS:
        out.append(("handbrake", trans(ANCHORS["handbrake_pivot"]) @ rot_x(math.radians(-(12 + (26 if handbrake else 0))))))
    if "pedal_throttle" in parts and "pedal_throttle_pivot" in ANCHORS:
        out.append(("pedal_throttle", trans(ANCHORS["pedal_throttle_pivot"]) @ rot_x(math.radians(14 * throttle))))
    if "pedal_clutch" in parts and "pedal_clutch_pivot" in ANCHORS:
        out.append(("pedal_clutch", trans(ANCHORS["pedal_clutch_pivot"])))
    if "pedal_brake" in parts and "pedal_brake_pivot" in ANCHORS:
        out.append(("pedal_brake", trans(ANCHORS["pedal_brake_pivot"]) @ rot_x(math.radians(-10 * (1 if brake else 0)))))
    return out


def render(inst, det, paint, eye, target, fov=35, W=900, H=560, tint=(0.80, 0.07, 0.07), bg=(150, 185, 225), amb=1.0, cull=True):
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
    detf = det.astype(np.float32) / 255.0
    paintf = paint.astype(np.float32) / 255.0

    def project(v):
        d = v - eye
        z = d @ f
        return np.array([W / 2 + (d @ r) / z * fl, H / 2 - (d @ u) / z * fl, z]) if z > 0.03 else None

    def tri(layer, P, T, n):
        if any(p is None for p in P):
            return
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = P
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-9:
            return
        if cull and layer in ("paint", "opaque_c") and area > 0:
            return
        xa, xb = int(max(0, math.floor(min(x0, x1, x2)))), int(min(W - 1, math.ceil(max(x0, x1, x2))))
        ya, yb = int(max(0, math.floor(min(y0, y1, y2)))), int(min(H - 1, math.ceil(max(y0, y1, y2))))
        if xa > xb or ya > yb:
            return
        yy, xx = np.mgrid[ya:yb + 1, xa:xb + 1] + 0.5
        w0 = ((x1 - xx) * (y2 - yy) - (x2 - xx) * (y1 - yy)) / area
        w1 = ((x2 - xx) * (y0 - yy) - (x0 - xx) * (y2 - yy)) / area
        w2 = 1 - w0 - w1
        m = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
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
        elif layer in ("opaque", "opaque_c"):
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

    for layer in ("paint", "opaque_c", "opaque", "glass", "add", "beam"):
        for p, uv, n in inst.get(layer, []):
            Pp = [project(v) for v in p]
            tri(layer, [Pp[0], Pp[1], Pp[2]], [uv[0], uv[1], uv[2]], n)
            tri(layer, [Pp[0], Pp[2], Pp[3]], [uv[0], uv[2], uv[3]], n)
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
    # coolant temperature gauge below the fuel gauge: centre (128, 105), needle 12 long, sweep -50 (C) .. +50 (H), 0 = straight up
    tx, ty, tr = HUD_TEMP_C[0], HUD_TEMP_C[1], 15
    tpt = lambda deg, rad: ((tx + math.sin(math.radians(deg)) * rad) * K, (ty - math.cos(math.radians(deg)) * rad) * K)
    hot = (235, 60, 44, 255)
    d.line([tpt(a_, tr + 2) for a_ in np.linspace(22, 50, 20)], fill=hot, width=int(1.6 * K), joint="curve")   # red zone
    for i in range(9):
        a_ = -50 + 12.5 * i
        d.line([tpt(a_, tr - (5 if i % 4 == 0 else 3)), tpt(a_, tr)], fill=(236, 236, 230, 255), width=int((1.4 if i % 4 == 0 else 0.8) * K))
    d.text(((tx - 18) * K, (ty - 5) * K), "C", font=font(6 * K), fill=(236, 236, 230, 255), anchor="mm")
    d.text(((tx + 18) * K, (ty - 5) * K), "H", font=font(6 * K), fill=hot, anchor="mm")
    d.ellipse([(tx - 2) * K, (ty - 2) * K, (tx + 2) * K, (ty + 2) * K], fill=(96, 96, 104, 255))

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
    # second lamp row at y=152: oil pressure, coolant, brakes, seat belt, tyre wear
    def cell2(i):
        return (i * 24 + 12) * K, (152 + 12) * K

    x, y = cell2(0)   # oil can
    d.polygon([(x - 8 * K, y - 1 * K), (x + 3 * K, y - 1 * K), (x + 3 * K, y + 6 * K), (x - 8 * K, y + 6 * K)], fill=rcol)
    d.polygon([(x - 8 * K, y - 1 * K), (x - 6 * K, y - 4 * K), (x - 1 * K, y - 4 * K), (x + 3 * K, y - 1 * K)], fill=rcol)
    d.line([(x + 3 * K, y + 1 * K), (x + 7 * K, y - 5 * K), (x + 10 * K, y - 5 * K)], fill=rcol, width=int(1.8 * K))
    d.line([(x - 7 * K, y - 6 * K), (x - 3 * K, y - 6 * K)], fill=rcol, width=int(1.5 * K))
    d.polygon([(x + 7 * K, y + 3 * K), (x + 5 * K, y + 7 * K), (x + 9 * K, y + 7 * K)], fill=rcol)
    d.ellipse([x + 5 * K, y + 5 * K, x + 9 * K, y + 9 * K], fill=rcol)
    x, y = cell2(1)   # thermometer in waves
    d.rounded_rectangle([x - 2 * K, y - 9 * K, x + 1 * K, y + 3 * K], radius=int(1.5 * K), outline=rcol, width=int(1.4 * K))
    d.ellipse([x - 4.5 * K, y + 1 * K, x + 3.5 * K, y + 9 * K], fill=rcol)
    d.line([(x - 0.5 * K, y - 5 * K), (x - 0.5 * K, y + 3 * K)], fill=rcol, width=int(1.6 * K))
    for yy in (-6, -2, 3, 7):
        d.line([(x + 4 * K, y + yy * K), (x + 5.5 * K, y + (yy - 1.5) * K), (x + 7.5 * K, y + (yy + 1.5) * K), (x + 9 * K, y + yy * K)], fill=rcol, width=int(1.2 * K), joint="curve")
    x, y = cell2(2)   # brake warning
    d.ellipse([x - 8 * K, y - 8 * K, x + 8 * K, y + 8 * K], outline=rcol, width=int(1.8 * K))
    d.text((x, y), "!", font=font(11 * K), fill=rcol, anchor="mm")
    x, y = cell2(3)   # seat belt: seated figure with a diagonal strap
    d.ellipse([x - 2.5 * K, y - 9 * K, x + 2.5 * K, y - 4 * K], fill=rcol)
    d.polygon([(x - 4 * K, y - 3 * K), (x + 4 * K, y - 3 * K), (x + 5 * K, y + 3 * K), (x + 8 * K, y + 3 * K), (x + 8 * K, y + 8 * K), (x - 2 * K, y + 8 * K), (x - 4 * K, y + 3 * K)], fill=rcol)
    d.line([(x - 4 * K, y - 3 * K), (x + 5 * K, y + 5 * K)], fill=(16, 16, 18, 255), width=int(1.8 * K))
    d.line([(x - 3.5 * K, y - 3 * K), (x + 5.5 * K, y + 5 * K)], fill=rcol, width=int(0.8 * K))
    x, y = cell2(4)   # tyre cross-section (horseshoe with tread feet) around an exclamation mark
    d.arc([x - 8.5 * K, y - 10.5 * K, x + 8.5 * K, y + 6.5 * K], 150, 30, fill=amber, width=int(2.4 * K))
    for sx in (-1, 1):
        d.line([(x + sx * 7.4 * K, y + 1.5 * K), (x + sx * 7.4 * K, y + 8 * K)], fill=amber, width=int(2.4 * K))
        d.line([(x + sx * 5.2 * K, y + 8 * K), (x + sx * 9.6 * K, y + 8 * K)], fill=amber, width=int(1.8 * K))
    d.rounded_rectangle([x - 1.1 * K, y - 6 * K, x + 1.1 * K, y + 1.5 * K], radius=int(1.0 * K), fill=amber)
    d.ellipse([x - 1.3 * K, y + 3 * K, x + 1.3 * K, y + 5.6 * K], fill=amber)
    im = im.resize((256, 256), Image.LANCZOS)
    os.makedirs(os.path.join(ASSETS, "textures/gui"), exist_ok=True)
    im.save(os.path.join(ASSETS, "textures/gui/cluster.png"))


def gen_item_icons(det, paint):
    car_icon(det, paint, "golf_gti", scene(steer=0.5), (0.80, 0.07, 0.07))
    car_icon(det, paint, "golf_country", scene(steer=0.5, country=True), COUNTRY_TINT)
    gen_small_icons()


COUNTRY_TINT = (0.19, 0.37, 0.27)


def car_icon(det, paint, name, sc, tint):
    os.makedirs(os.path.join(ASSETS, "textures/item"), exist_ok=True)
    # two backgrounds: pixels that follow the background are outside the car
    shots = [np.asarray(render(sc, det, paint, (5.2, 2.4, 5.6), (0, 0.55, 0), fov=24, W=512, H=512, bg=bg, tint=tint)).astype(int)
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
    Image.fromarray(out, "RGBA").save(os.path.join(ASSETS, "textures/item/%s.png" % name))
    if name == "golf_gti":
        Image.fromarray(out, "RGBA").resize((128, 128), Image.NEAREST).save(os.path.join(ASSETS, "icon.png"))


def gen_small_icons():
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




def build_beams():
    b = P_BEAM
    b.map(0, 1, 0, 1)
    yl = 0.69
    for sgn in (1, -1):
        for part, lx, length, spread, drop in (("beam_low", 0.585, 9.0, 1.7, 0.60), ("beam_high", 0.45, 20.0, 2.6, 0.45)):
            z0 = face_z(True, lx, yl) + 0.05
            pts = [V(sgn * lx - 0.10, yl, z0), V(sgn * lx + 0.10, yl, z0), V(sgn * lx * 1.4 + spread, yl - drop, z0 + length), V(sgn * lx * 1.4 - spread, yl - drop, z0 + length)]
            quad(part, pts, [b.uv(0.47, 0), b.uv(0.53, 0), b.uv(1, 1), b.uv(0, 1)], (0, 1, 0))
            pts = [V(sgn * lx, yl - 0.07, z0), V(sgn * lx, yl + 0.07, z0), V(sgn * lx * 1.4, yl - drop + 0.9, z0 + length), V(sgn * lx * 1.4, yl - drop - 0.2, z0 + length)]
            quad(part, pts, [b.uv(0.47, 0), b.uv(0.53, 0), b.uv(1, 1), b.uv(0, 1)], (sgn, 0, 0))


def step(fn):
    n0 = sum(len(v) for v in parts.values())
    fn()
    n1 = sum(len(v) for v in parts.values())
    if os.environ.get("GEN_VERBOSE"):
        print("  %-30s +%d" % (getattr(fn, "__name__", "?"), n1 - n0))


# ============================================== STRIPPED CAR (SEEN WITH PANELS OFF) ==
def pu():
    """Flat painted-body uv (a clean patch of the side paint)."""
    return P_SIDE.uv(-0.2, 0.70)


def pquad(pts, out):
    quad("body_paint", pts, [pu()] * 4, out)


def pgrid(P, out):
    grid("body_paint", P, lambda p: pu(), out=out)


def bez(p0, p1, p2, n=6):
    p0, p1, p2 = (np.array(p, float) for p in (p0, p1, p2))
    return [(1 - t) ** 2 * p0 + 2 * t * (1 - t) * p1 + t * t * p2 for t in (k / n for k in range(n + 1))]


def tube(part, path, r, mat, n=6, caps=True):
    path = [np.array(p, float) for p in path]
    rings = []
    for i, p in enumerate(path):
        t = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        t = t / np.linalg.norm(t)
        a = np.cross(t, V(0, 1, 0))
        if np.linalg.norm(a) < 1e-4:
            a = np.cross(t, V(1, 0, 0))
        a = a / np.linalg.norm(a)
        b = np.cross(t, a)
        rings.append([p + r * (a * math.cos(2 * math.pi * k / n) + b * math.sin(2 * math.pi * k / n)) for k in range(n)])
    for i in range(len(rings) - 1):
        mid = (path[i] + path[i + 1]) / 2
        bridge(part, rings[i], rings[i + 1], mat, lambda c, mid=mid: c - mid)
    if caps:
        fan(part, path[0], rings[0], mat, path[0] - path[1])
        fan(part, path[-1], rings[-1], mat, path[-1] - path[-2])


def xbox(lo, hi, mat, part="body", **kw):
    box(part, lo, hi, mat, **kw)


ENGINE_QUADS = []      # (outer vertices) of everything the engine bay adds, for the bonnet clearance check


def build_engine_bay():
    m0 = mark()
    _build_engine_bay()
    for k in ("body", "body_paint"):
        ENGINE_QUADS.extend(q for q in parts[k][m0[k]:])


def _build_engine_bay():
    zb, ysh = 0.96, lambda z: yt(z) - 0.045
    nb = ("-y",)

    def bx(lo, hi, mat, skip=nb, **kw):
        box("body", lo, hi, mat, skip=skip, **kw)

    def rod(c, axis, r, h, mat, n=6, r1=None, caps=(False, True)):
        cyl("body", V(*c), axis, r, r if r1 is None else r1, h, n, mat, caps=caps)

    # firewall with insulation pad, scuttle ledge, servo, master cylinder
    pgrid([[V(x, y, zb) for x in (-0.56, 0.0, 0.56)] for y in (0.20, 0.50, 0.885)], (0, 0, 1))
    grid("body", [[V(x, 0.885, z) for x in (-0.56, 0.56)] for z in (zb, 0.90)], M_BLACK, out=(0, 1, 0))
    bx((-0.40, 0.46, zb), (0.20, 0.80, zb + 0.012), M_ENGD, skip=("-z", "-y"))
    rod((0.30, 0.66, zb + 0.012), "z", 0.095, 0.075, M_PRIMERL, 6)
    rod((0.30, 0.66, zb + 0.087), "z", 0.026, 0.12, M_PRIMERL, 5)
    bx((0.275, 0.68, zb + 0.13), (0.325, 0.74, zb + 0.18), M_COOLANT)
    bx((-0.46, 0.72, zb + 0.012), (-0.18, 0.80, zb + 0.07), M_BLACK)
    # inner wings with strut towers, and the ledge the bonnet seats on
    zl = sorted(set([zb] + [t for t in arch_ticks(WZF, 6) if t > zb] + [1.70, 1.86]))
    rows = [(min(z, 1.915), xb, y0) for z, xb, y0 in bonnet_rows()]
    for sg in (1, -1):
        pgrid([[V(sg * 0.56, lerp(arch_ybot(z) if z < WZF + RA else SILL, ysh(z), t), z) for z in zl] for t in (0.0, 1.0)], (-sg, 0, 0))
        rod((sg * 0.535, 0.62, WZF), "y", 0.085, 0.14, M_PRIMERL, 6, 0.07)
        rod((sg * 0.535, 0.76, WZF), "y", 0.028, 0.02, M_CHROME, 6)
        pgrid([[V(sg * 0.56, y0 - 0.045, z), V(sg * (xb + 0.006), y0 - 0.045, z)] for z, xb, y0 in rows], (0, 1, 0))
    z0, y0 = rows[0][0], rows[0][2]
    pgrid([[V(x, y, z) for x in (-0.56, 0.56)] for z, y in ((1.86, 0.77), (z0, y0 - 0.045))], (0, 1, 0))
    # slam panel with radiator, shroud and fan
    pgrid([[V(x, y, 1.86) for x in (-0.56, 0.56)] for y in (0.55, 0.58)], (0, 0, -1))
    pgrid([[V(x, y, 1.86) for x in (-0.56, 0.56)] for y in (0.74, 0.77)], (0, 0, -1))
    for xa, xb_ in ((-0.56, -0.36), (0.36, 0.56)):
        pgrid([[V(xa, 0.58, 1.86), V(xb_, 0.58, 1.86)], [V(xa, 0.74, 1.86), V(xb_, 0.74, 1.86)]], (0, 0, -1))
    bx((-0.35, 0.58, 1.80), (0.35, 0.735, 1.84), M_RAD, skip=("+z", "-y", "+y"), mats={"-z": P_GRILLE})
    bx((-0.385, 0.58, 1.80), (-0.35, 0.735, 1.84), M_BLACK)
    bx((0.35, 0.58, 1.80), (0.385, 0.735, 1.84), M_BLACK)
    bx((-0.30, 0.575, 1.74), (0.30, 0.74, 1.80), M_BLACK, skip=("+z", "-y", "-z"))
    rod((0.0, 0.66, 1.735), "z", 0.115, 0.006, M_GREY, 6, caps=(False, True))
    for k in range(5):
        a = 2 * math.pi * k / 5
        d, t = V(math.cos(a), math.sin(a), 0), V(-math.sin(a), math.cos(a), 0)
        c0, c1 = V(0, 0.66, 1.727) + d * 0.025, V(0, 0.66, 1.727) + d * 0.108
        quad("body", [c0 - t * 0.012, c0 + t * 0.012, c1 + t * 0.030, c1 - t * 0.014], [M_BLACK.c()] * 4, (0, 0, 1))
    rod((0.0, 0.66, 1.715), "z", 0.030, 0.03, M_BLACK, 6)
    # engine: transverse 1.8 with the gearbox on the driver's side
    bx((-0.25, 0.25, 1.33), (0.17, 0.36, 1.53), M_ENGD)
    bx((-0.28, 0.36, 1.30), (0.20, 0.60, 1.56), M_ENG)
    bx((-0.27, 0.60, 1.33), (0.19, 0.70, 1.54), M_ENG)
    bx((-0.25, 0.70, 1.37), (0.17, 0.755, 1.51), M_ENGD)
    bx((-0.22, 0.755, 1.40), (0.14, 0.775, 1.48), M_ENGD)
    rod((0.10, 0.775, 1.44), "y", 0.016, 0.014, M_CHROME, 6)
    bx((0.20, 0.30, 1.30), (0.47, 0.60, 1.56), M_ENG)
    rod((0.47, 0.44, 1.43), "x", 0.045, 0.03, M_ENGD, 6)
    bx((-0.35, 0.38, 1.31), (-0.28, 0.72, 1.55), M_BLACK)
    rod((-0.40, 0.42, 1.43), "x", 0.058, 0.055, M_PRIMERL, 6)
    for k in range(4):
        rod((-0.215 + 0.095 * k, 0.665, 1.54), "z", 0.024, 0.085, M_ENG, 6, caps=(False, False))
    rod((-0.27, 0.665, 1.64), "x", 0.042, 0.40, M_ENG, 6, caps=(True, True))
    rod((0.13, 0.665, 1.64), "x", 0.030, 0.06, M_DARKCH, 5)
    bx((-0.28, 0.44, 1.20), (0.14, 0.55, 1.30), M_ENGD)
    tube("body", bez((-0.10, 0.45, 1.22), (-0.10, 0.30, 1.20), (-0.10, 0.24, 1.10), 2), 0.028, M_ENGD, 6, False)
    # air cleaner, battery, expansion tank, hoses
    rod((-0.43, 0.62, 1.14), "z", 0.085, 0.26, M_BLACK, 6, caps=(True, True))
    tube("body", bez((-0.43, 0.62, 1.40), (-0.38, 0.64, 1.55), (-0.25, 0.665, 1.60), 2), 0.026, M_HOSE, 5, False)
    bx((0.34, 0.30, 1.59), (0.52, 0.50, 1.75), M_BATT)
    for sg in (-1, 1):
        rod((0.43 + sg * 0.055, 0.50, 1.74), "y", 0.012, 0.018, M_CHROME if sg > 0 else M_RED, 4)
    bx((-0.52, 0.55, 1.70), (-0.40, 0.70, 1.78), M_COOLANT)
    tube("body", bez((-0.30, 0.72, 1.77), (-0.30, 0.76, 1.55), (-0.27, 0.62, 1.50), 2), 0.020, M_HOSE, 5, False)
    tube("body", bez((0.30, 0.60, 1.77), (0.28, 0.45, 1.70), (0.12, 0.40, 1.56), 2), 0.020, M_HOSE, 5, False)
    for x in (-0.05, 0.05):
        tube("body", bez((x, 0.66, 1.30), (x, 0.70, 1.15), (x * 3, 0.66, zb + 0.015), 2), 0.016, M_HOSE, 4, False)
    # subframe, steering rack, engine mounts
    bx((-0.50, 0.21, 1.34), (0.50, 0.26, 1.42), M_PRIMERL)
    rod((-0.46, 0.33, 1.08), "x", 0.022, 0.92, M_DARKCH, 5, caps=(False, False))


def build_crash_bars():
    """Valance closing the nose / tail behind each bumper, crash bar and brackets."""
    # the valance is left open where the crash bar sits, so the bar and its brackets show with the bumper off
    for key, zc, xe, (y0, y1, xl) in (("bumper_front", BUMP_ZF, XE_F, (0.30, 0.46, 0.52)), ("bumper_rear", BUMP_ZR, XE_R, (0.30, 0.52, 0.50))):
        solid = [q for q in SKINS[key] if not (abs(sum(q[0])[0] / 4) < xl and y0 < sum(q[0])[1] / 4 < y1)]
        shell(solid, 0.065, M_PRIMER, "body", bumper_skip(zc, xe))
    for s in (1, -1):
        z0, z1 = (1.80, 1.87) if s > 0 else (-1.87, -1.80)
        xbox((-0.62, 0.30, z0), (0.62, 0.43, z1), M_PRIMERL)
        zb0, zb1 = (1.87, 1.935) if s > 0 else (-1.935, -1.87)
        for x in (-0.50, -0.20, 0.20, 0.50):
            xbox((x - 0.03, 0.33, zb0), (x + 0.03, 0.40, zb1), M_PRIMERL)
        zr0, zr1 = (1.30, 1.80) if s > 0 else (-1.80, -1.30)
        for x in (-0.40, 0.40):
            xbox((x - 0.03, 0.25, zr0), (x + 0.03, 0.37, zr1), M_PRIMERL)
    cyl("body", V(0.28, 0.36, 1.87), "z", 0.012, 0.012, 0.03, 8, M_DARKCH)                           # tow eye
    xbox((-0.52, 0.22, -1.82), (-0.28, 0.37, -1.50), M_PRIMERL, "exhaust")                          # silencer
    for x in (-0.45, -0.34):
        tube("exhaust", [V(x, 0.24, -1.82), V(x, 0.24, -1.90)], 0.028, M_DARKCH, 10)
    ANCHORS["exhaust_mount"] = (-0.40, 0.295, -1.50)


def build_door_jambs():
    """Door openings: painted sill top, hinge / lock pillar faces with a rubber seal line, frame seals above the belt."""
    xo = lambda y, z: side_pt(z, y)[0]
    ys = (0.31, 0.50, 0.77, BELT)
    for sg in (1, -1):
        pgrid([[V(sg * 0.745, 0.31, z), V(sg * xo(0.31, z), 0.31, z)] for z in (DOOR_Z0 - 0.01, -0.2, 0.3, DOOR_Z1 + 0.01)], (0, 1, 0))
        bands = ((lambda y: 0.0, lambda y: 0.04, "paint"), (lambda y: 0.04, lambda y: 0.06, M_RUBBER), (lambda y: 0.06, lambda y: xo(y, 0.8) - 0.745, M_PILLAR))
        for z, nz in ((DOOR_Z1 + 0.01, -1), (DOOR_Z0 - 0.01, 1)):
            for j in range(len(ys) - 1):
                for fa, fb, m in bands:
                    pts = [V(sg * (xo(ys[j], z) - fa(ys[j])), ys[j], z), V(sg * (xo(ys[j], z) - fb(ys[j])), ys[j], z),
                           V(sg * (xo(ys[j + 1], z) - fb(ys[j + 1])), ys[j + 1], z), V(sg * (xo(ys[j + 1], z) - fa(ys[j + 1])), ys[j + 1], z)]
                    if m == "paint":
                        pquad(pts, (0, 0, nz))
                    else:
                        quad("body", pts, [m.c()] * 4, (0, 0, nz))
        # ledge on top of the wing end below the door's overhanging belt strip
        pgrid([[V(sg * 0.745, 0.925, z), V(sg * (xo(0.935, z) - 0.004), 0.925, z)] for z in (DOOR_Z1 + 0.01, 0.905)], (0, 1, 0))
        # rubber seals closing the open pillar cell (A pillar) and the roof rail above the door glass
        ya = [YG[j] for j in range(0, 8)]
        P = [[V(sg * (xs(y) - 0.03), y, zA(y) - 0.045), V(sg * xs(y), y, zA(y) - 0.045)] for y in ya]
        grid("body", P, M_RUBBER, out=(0, 0, -1))
        y = YG[7]
        zf, zr = zA(y) - 0.045, -0.535
        grid("body", [[V(sg * (xs(y) - 0.03), y, z), V(sg * xs(y), y, z)] for z in (zf, zr)], M_RUBBER, out=(0, -1, 0))


def build_boot_aperture():
    """Tailgate opening: seal around the aperture, boot floor and side walls running out to the rear panel."""
    zc = lambda y: face_z(False, 0.0, y)
    # boot floor and side walls continue back to the valance
    grid("body", [[V(x, 0.47, z) for x in (-0.69, 0.0, 0.69)] for z in (-1.82, -1.93)], proj(P_CARPET, "x", "z"), out=(0, 1, 0))
    for sg in (1, -1):
        grid("body", [[V(sg * 0.64, y, -1.82), V(sg * 0.64, y, max(-1.90, face_z(False, 0.64, y) + 0.012))] for y in (0.47, 0.86, 0.935)], M_PLAS2, out=(-sg, 0, 0))
    # seal loop (rubber strip tucked inside the hatch's thickness so it is hidden when the hatch is fitted)
    def zface(x, y):
        return face_z(False, x, y) + 0.015

    outline = [(-0.70, 0.935), (-0.70, 0.86), (-0.43, 0.86), (-0.43, 0.545), (0.43, 0.545), (0.43, 0.86), (0.70, 0.86), (0.70, 0.935)]
    for (xa, ya), (xb, yb) in zip(outline[:-1], outline[1:]):
        d = np.array([xb - xa, yb - ya])
        d = d / np.linalg.norm(d)
        inw = np.array([-d[1], d[0]])
        if inw @ np.array([-xa, 0.70 - ya]) < 0:
            inw = -inw
        w = 0.025
        a0, b0 = V(xa, ya, zface(xa, ya)), V(xb, yb, zface(xb, yb))
        a1, b1 = V(xa + inw[0] * w, ya + inw[1] * w, zface(xa + inw[0] * w, ya + inw[1] * w)), V(xb + inw[0] * w, yb + inw[1] * w, zface(xb + inw[0] * w, yb + inw[1] * w))
        quad("body", [a0, b0, b1, a1], [M_RUBBER.c()] * 4, (0, 0, -1))
    ya = list(YG)
    sink = V(0, -0.0108, 0.0104)          # 15 mm behind the hatch's outer skin, along its normal
    for sg in (1, -1):
        P = [[V(sg * xs(y), y, zC(y)) + sink, V(sg * (xs(y) - 0.025), y, zC(y)) + sink] for y in ya]
        grid("body", P, M_RUBBER, out=(0, 0.2, -1))
    y = YG[8]
    cs = [-1 + 2 * i / 10 for i in range(11)]
    grid("body", [[screen_pt(False, c, y) + sink for c in cs], [screen_pt(False, c, y) + sink + V(0, -0.025, 0) for c in cs]], M_RUBBER, out=(0, -1, -0.3))


SKINS = defaultdict(list)       # outer painted skins per panel that get an inner skin
SIDES = (("door_l", 1), ("door_r", -1))


def _split_run(fn, rules):
    """Run a builder and move its quads into panels; rules = [(panel, pred, kinds, skin)]."""
    m = mark()
    fn()
    for panel, pred, kinds, skin in rules:
        before = len(parts[panel + "_paint"])
        claim(m, panel, pred, kinds)
        if skin:
            SKINS[panel] += parts[panel + "_paint"][before:]


def build_tub_split():
    rules = [(name, lambda c, q, sg=sg: c[0] * sg > 0.3 and DOOR_Z0 < c[2] < DOOR_Z1 and c[1] > DOOR_Y0, ("body_paint",), True) for name, sg in SIDES]
    rules.append(("bumper_front", lambda c, q: c[2] > BUMP_ZF and c[1] < BUMP_Y, ("body_paint",), True))
    rules.append(("bumper_rear", lambda c, q: c[2] < BUMP_ZR and c[1] < BUMP_Y, ("body_paint",), True))
    _split_run(build_tub, rules)


def build_front_face_split():
    _split_run(build_front_face, [("bumper_front", lambda c, q: c[1] < BUMP_Y, ("body_paint",), True)])


def build_rear_face_split():
    _split_run(build_rear_face, [("bumper_rear", lambda c, q: c[1] < BUMP_Y, ("body_paint",), True),
                                 ("hatch", lambda c, q: c[1] > BUMP_Y and (abs(c[0]) < 0.435 or c[1] > 0.86), ("body_paint",), True)])


def build_bonnet_split():
    _split_run(build_bonnet, [("bonnet", None, ("body_paint",), True)])


def build_side_glasshouse_split():
    def door(c, q, sg):
        return c[0] * sg > 0 and c[1] < 1.345 and -0.5355 < c[2] < zA(c[1]) - 0.044
    _split_run(build_side_glasshouse, [(name, lambda c, q, sg=sg: door(c, q, sg), None, False) for name, sg in SIDES])


def build_windscreen_rear_split():
    _split_run(build_windscreen_rear, [("hatch", None, None, False)])


def build_deck_strips_split():
    _split_run(build_deck_strips, [("hatch", None, None, False)])


def build_front_extras_split():
    _split_run(build_front_extras, [("bumper_front", lambda c, q: c[2] > 1.9, ("body",), False)])


def build_tail_lamps_split():
    _split_run(build_tail_lamps, [
        ("hatch", lambda c, q: c[2] < -1.8 and 0.55 < c[1] < 0.94 and abs(c[0]) < 0.3, ("body",), False),
        ("bumper_rear", lambda c, q: c[1] < 0.3 and c[0] > 0 and c[2] < -1.95, ("body",), False)])


def build_mirrors_split():
    _split_run(build_mirrors, [("mirror_" + name[-1], lambda c, q, sg=sg: c[0] * sg > 0, ("body",), False) for name, sg in SIDES])


def build_door_furniture_split():
    rules = [(name, lambda c, q, sg=sg: c[0] * sg > 0.7 and -0.5 < c[2] < -0.2 and 0.82 < c[1] < 0.89, ("body",), False) for name, sg in SIDES]
    rules.append(("hatch", lambda c, q: c[2] < -1.65 and 0.95 < c[1] < 1.12 and abs(c[0]) < 0.5, ("body",), False))
    _split_run(build_door_furniture, rules)


def build_doorcards_split():
    _split_run(build_doorcards, [(name, lambda c, q, sg=sg: c[0] * sg > 0 and c[2] > DOOR_Z0, ("body",), False) for name, sg in SIDES])


def build_floor_and_shell_split():
    _split_run(build_floor_and_shell, [("hatch", lambda c, q: abs(c[2] + 1.82) < 1e-6, ("body",), False)])


def bumper_skip(zc, xe):
    """No lips along the underside, the wheel-arch end, or the face / corner seam (internal edges the two grids do not share)."""
    def f(a, b):
        return (max(a[1], b[1]) < SILL + 5e-4 or (abs(a[2] - zc) < 1e-3 and abs(b[2] - zc) < 1e-3)
                or (abs(abs(a[0]) - xe) < 1e-3 and abs(abs(b[0]) - xe) < 1e-3))
    return f


def finish_panels():
    """Inner skins for the painted panel skins."""
    def door_top(a, b):
        return min(a[1], b[1]) > BELT - 1e-3 and min(a[2], b[2]) > -0.5355 and max(a[2], b[2]) < DOOR_Z1 + 1e-3

    def bump(zc, xe):
        return bumper_skip(zc, xe)

    def nose(a, b):
        return min(a[2], b[2]) > 1.93

    skips = {"bonnet": nose, "door_l": door_top, "door_r": door_top, "bumper_front": bump(BUMP_ZF, XE_F), "bumper_rear": bump(BUMP_ZR, XE_R)}
    def hood(v, o):
        return o + V(0, 0, -0.03) if v[2] > 1.93 else o      # keep the inner skin clear of the nose panel behind the bonnet edge

    for panel in PANELS:
        shell(SKINS[panel], 0.03, M_PRIMER, panel, skips.get(panel), hood if panel == "bonnet" else None)


def panel_bounds(pn, extra=()):
    pts = [v for k in ("_paint", "", "_glass") for p, uv, n in parts.get(pn + k, []) for v in p]
    pts += [v for e in extra for p, uv, n in parts.get(e, []) for v in p]
    a = np.array(pts)
    return a.min(0), a.max(0)


def _edge(part, axis, fn, out):
    """Coordinate `out` on the part's extreme edge (fn = min / max along `axis`) at x = 0, and the edge position itself."""
    pts = [v for p, uv, n in parts[part] for v in p]
    e = fn(v[axis] for v in pts)
    row = sorted((float(v[0]), float(v[out])) for v in pts if abs(v[axis] - e) < 1e-3)
    return float(np.interp(0.0, [r[0] for r in row], [r[1] for r in row])), float(e)


def build_panel_anchors():
    for pn in PANELS:
        lo, hi = panel_bounds(pn)
        ANCHORS[pn + "_center"] = tuple((lo + hi) / 2)
    for k in ("mirror_l", "mirror_r", "exhaust"):
        lo, hi = panel_bounds(k)
        ANCHORS[k + "_center"] = tuple((lo + hi) / 2)
    # hinge axes: bonnet rear edge and tailgate top edge (about X), door front edges at mid height (about the vertical)
    y, z = _edge("bonnet_paint", 2, min, 1)
    ANCHORS["bonnet_hinge"] = (0.0, y, z)
    z, y = _edge("hatch_paint", 1, max, 2)
    ANCHORS["hatch_hinge"] = (0.0, y, z)
    for pn, sg in SIDES:
        edge = sorted({(float(v[1]), abs(float(v[0]))) for p, uv, n in parts[pn + "_paint"] for v in p if abs(v[2] - DOOR_Z1) < 1e-3})
        ANCHORS[pn + "_hinge"] = (sg * float(np.interp(0.64, [e[0] for e in edge], [e[1] for e in edge])), 0.64, DOOR_Z1)


def _bonnet_y(x, z):
    """Height of the closed bonnet's outer skin over (x, z), or None outside its footprint."""
    for p, uv, n in parts["bonnet_paint"]:
        for tri in ((0, 1, 2), (0, 2, 3)):
            a, b, c = (p[i] for i in tri)
            d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(d) < 1e-12:
                continue
            l1 = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
            l2 = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
            if l1 >= -1e-9 and l2 >= -1e-9 and 1 - l1 - l2 >= -1e-9:
                return l1 * a[1] + l2 * b[1] + (1 - l1 - l2) * c[1]
    return None


def verify_export(mesh):
    """Checks on the exported model: part sizes, panel anchors, no panel geometry left on the body, engine bay under the bonnet."""
    P = mesh["parts"]
    bad = [k for k, v in P.items() if len(v) % 23]
    assert not bad, "part length not a multiple of 23: %s" % bad

    def quads_of(name):
        f = np.array(P.get(name, []), float).reshape(-1, 23)
        return np.stack([f[:, 0:3], f[:, 5:8], f[:, 10:13], f[:, 15:18]], 1)

    def keys(name):
        return {tuple(sorted(tuple(np.round(v, 3)) for v in q)) for q in quads_of(name)}

    rest = set()
    for k in SPLIT_KINDS:
        rest |= keys(k)
    for pn in PANELS:
        names = [n for n in (pn + "_paint", pn, pn + "_glass") if n in P]
        assert pn in P and len(P[pn]) > 0, "panel part %s missing" % pn
        allq = np.concatenate([quads_of(n).reshape(-1, 3) for n in names])
        lo, hi = allq.min(0), allq.max(0)
        c = np.array(mesh["anchors"][pn + "_center"])
        assert (c >= lo - 1e-6).all() and (c <= hi + 1e-6).all(), "%s_center %s outside bbox %s %s" % (pn, c, lo, hi)
        dup = sum(len(keys(n) & rest) for n in names)
        assert dup == 0, "%d quads of %s are duplicated on the body" % (dup, pn)
    for n in ("wheel", "wheel_bare", "brake", "tyre", "mirror_l", "mirror_r", "exhaust", "pedal_clutch", "needle_temp",
              "belt_worn_0", "belt_worn_1", "belt_worn_2", "belt_worn_3"):
        assert P.get(n), n + " missing"
    nq = lambda n: len(P.get(n, [])) // 23
    assert nq("tyre") + nq("wheel_bare") == nq("wheel"), "tyre + wheel_bare != wheel"
    assert keys("tyre") | keys("wheel_bare") == keys("wheel") and not keys("tyre") & keys("wheel_bare"), "tyre / wheel_bare quads differ from wheel"
    A = mesh["anchors"]
    for moved, stay in (("mirror_l", ("door_l", "door_r", "body")), ("mirror_r", ("door_l", "door_r", "body")),
                        ("exhaust", ("body", "door_l", "door_r", "hatch", "bumper_rear", "bumper_rear_paint"))):
        for n in stay:
            assert not keys(moved) & keys(n), "%s quads still in %s" % (moved, n)
    for k in ("mirror_l", "mirror_r", "exhaust"):
        q = quads_of(k).reshape(-1, 3)
        c = np.array(A[k + "_center"])
        assert (c >= q.min(0) - 1e-6).all() and (c <= q.max(0) + 1e-6).all(), "%s_center outside its bbox" % k
        assert np.allclose(c, (q.min(0) + q.max(0)) / 2, atol=2e-4), "%s_center is not the bbox centre" % k
    ex = quads_of("exhaust").reshape(-1, 3)
    assert abs(A["exhaust_mount"][2] - ex[:, 2].max()) < 0.02 and np.allclose(A["exhaust"], np.array(EXHAUST) * S, atol=1e-6), "exhaust anchors"
    for k in ("pedal_clutch_pivot", "pedal_brake_pivot", "dial_temp", "dial_fuel"):
        assert k in A, k + " missing"
    assert A["pedal_clutch_pivot"][0] > A["pedal_brake_pivot"][0] > A["pedal_throttle_pivot"][0], "pedal order"
    # hinge anchors lie on the stated panel edge (2 cm tolerance, scaled units)
    def edge_ok(panel_parts, hinge, axes_extreme):
        q = np.concatenate([quads_of(n).reshape(-1, 3) for n in panel_parts])
        h = np.array(A[hinge])
        for ax_, fn in axes_extreme:
            assert abs(h[ax_] - fn(q[:, ax_])) < 0.02, "%s off its panel edge (axis %d: %.3f vs %.3f)" % (hinge, ax_, h[ax_], fn(q[:, ax_]))
        assert q[:, 0].min() - 0.02 <= h[0] <= q[:, 0].max() + 0.02 and q[:, 1].min() - 0.02 <= h[1] <= q[:, 1].max() + 0.02 and q[:, 2].min() - 0.02 <= h[2] <= q[:, 2].max() + 0.02, hinge + " outside its panel"
        return q
    edge_ok(["bonnet_paint"], "bonnet_hinge", [(2, np.min)])
    edge_ok(["hatch_paint"], "hatch_hinge", [(1, np.max)])
    assert abs(A["bonnet_hinge"][0]) < 0.02 and abs(A["hatch_hinge"][0]) < 0.02, "hinge not on the centre line"
    for dn in ("door_l", "door_r"):
        q = quads_of(dn + "_paint").reshape(-1, 3)
        h = np.array(A[dn + "_hinge"])
        front = q[np.abs(q[:, 2] - DOOR_Z1 * S) < 1e-3]            # the door skin's front shut line
        assert abs(h[2] - DOOR_Z1 * S) < 0.02, dn + " hinge not on the front edge"
        near = front[np.abs(front[:, 1] - h[1]) < 0.2]
        assert len(near) and np.abs(near[:, 0] - h[0]).min() < 0.02, "%s hinge %s is not on the door skin" % (dn, h)
        assert q[:, 1].min() + 0.25 * (q[:, 1].max() - q[:, 1].min()) < h[1] < q[:, 1].max() - 0.25 * (q[:, 1].max() - q[:, 1].min()), dn + " hinge not near mid height"
    for i in range(4):
        q = quads_of("belt_worn_%d" % i).reshape(-1, 3)
        s_ = np.array(A["seats"][i])
        assert (np.abs(q[:, 0] - s_[0]) < 0.45).all() and (q[:, 1] > s_[1]).all(), "belt_worn_%d strays from its seat" % i
    worst = 9.0
    for p, uv, n in ENGINE_QUADS:
        for v in p:
            by = _bonnet_y(v[0], v[2])
            if by is not None:
                worst = min(worst, by - v[1])
    assert worst >= 0.035, "engine bay reaches within %.3f m of the bonnet skin" % worst
    print("verify ok: engine bay clearance under bonnet skin %.3f m, %d parts" % (worst, len(P)))


def build_all():
    P_GLASS.dd.rectangle([0, 0, P_GLASS.w * SS, P_GLASS.h * SS], fill=(100, 135, 150, 92))
    for fn in (paint_side, paint_front, paint_rear, paint_hood, paint_roof, paint_lamps_misc, paint_wheel_tex, paint_dash_cluster):
        fn()
    for fn in (build_tub_split, build_front_face_split, build_rear_face_split, build_bonnet_split, build_cowl, build_side_glasshouse_split, build_windscreen_front,
               build_windscreen_rear_split, build_roof, build_deck_strips_split, build_underbody, build_flares, build_wheel, build_headlamps,
               build_grille_badge, build_front_extras_split, build_tail_lamps_split, build_mirrors_split, build_door_furniture_split, build_dash,
               build_dials_and_pedals, build_floor_and_shell_split, build_rear_riser, build_doorcards_split, build_headliner_and_roof_items,
               build_seats, build_worn_belts, build_gear_and_brake, build_steering_wheel, build_wiper, build_beams, build_engine_bay, build_crash_bars, build_door_jambs, build_boot_aperture, finish_panels, build_panel_anchors, build_country):
        step(fn)


# ------------------------------------------------------- Golf Country kit ---
COUNTRY_LIFT = 0.108        # how much higher the Country's body rides (the renderer lifts it; see GolfEntity.COUNTRY)
COUNTRY_SPARE = (0.12, 0.93, -2.165)


def bent_tube(part, pts, r, mat, n=8):
    """A round tube through the points, mitred at the bends and capped at the ends."""
    pts = [np.array(p, float) for p in pts]
    dirs = [(b - a) / np.linalg.norm(b - a) for a, b in zip(pts, pts[1:])]
    rings = []
    for i, p in enumerate(pts):
        if i == 0:
            d, k = dirs[0], 1.0
        elif i == len(pts) - 1:
            d, k = dirs[-1], 1.0
        else:
            d = dirs[i - 1] + dirs[i]
            d = d / np.linalg.norm(d)
            k = 1.0 / max(0.6, float(d @ dirs[i]))
        a = np.cross(d, V(0, 1, 0))
        if np.linalg.norm(a) < 1e-4:
            a = np.cross(d, V(1, 0, 0))
        a = a / np.linalg.norm(a)
        b = np.cross(d, a)
        if rings and (rings[-1][0] - pts[i - 1]) @ a < 0:
            a, b = -a, -b       # keep the rings in step round a bend
        rings.append([p + (a * math.cos(t) + b * math.sin(t)) * r * k for t in (2 * math.pi * j / n for j in range(n))])
    for i in range(len(pts) - 1):
        mid = (pts[i] + pts[i + 1]) / 2
        bridge(part, rings[i], rings[i + 1], mat, lambda c, mid=mid, d=dirs[i]: (c - mid) - d * ((c - mid) @ d))
    fan(part, pts[0], rings[0], mat, -dirs[0])
    fan(part, pts[-1], rings[-1], mat, dirs[-1])


def build_country():
    """What the Golf Country carries over a plain Golf: bull bar, sump guard and mud flaps, and a spare wheel on a frame."""
    zf = 2.075
    # bull bar: a hoop in front of the grille, a rail across it, and a guard out to each headlamp
    bent_tube("country_bar", [(-0.30, 0.33, zf), (-0.30, 0.83, zf - 0.012), (-0.26, 0.88, zf - 0.02), (0.26, 0.88, zf - 0.02), (0.30, 0.83, zf - 0.012), (0.30, 0.33, zf)], 0.022, M_BLACK)
    bent_tube("country_bar", [(-0.30, 0.60, zf - 0.004), (0.30, 0.60, zf - 0.004)], 0.018, M_BLACK)
    for sgn in (1, -1):
        for y in (0.56, 0.79):
            bent_tube("country_bar", [(sgn * 0.30, y, zf - 0.006), (sgn * 0.60, y, zf - 0.02), (sgn * 0.705, y, 1.97)], 0.016, M_BLACK)
        bent_tube("country_bar", [(sgn * 0.60, 0.56, zf - 0.02), (sgn * 0.60, 0.79, zf - 0.02)], 0.014, M_BLACK)
        x0, x1 = sorted((sgn * 0.27, sgn * 0.33))
        box("country_bar", (x0, 0.36, 1.99), (x1, 0.43, zf), M_BLACK)
    # sump guard under the nose, and a mud flap behind each wheel
    obox("country_guard", V(0, 0.235, 1.975), V(0, 0.165, 1.30), 1.04, 0.012, V(0, 1, 0), M_DARKCH)
    for sgn in (1, -1):
        for wz in (WZF, WZR):
            x0, x1 = sorted((sgn * 0.615, sgn * 0.805))
            box("country_guard", (x0, 0.0, wz - RA - 0.022), (x1, 0.26, wz - RA - 0.008), M_RUBBER)
    # swing-away frame on the tail for the spare wheel
    zr = -2.045
    sx, sy, sz = COUNTRY_SPARE
    bent_tube("country_carrier", [(-0.52, 0.47, zr), (-0.52, sy + 0.04, zr), (-0.47, sy + 0.08, zr), (sx, sy + 0.08, zr)], 0.02, M_BLACK)
    bent_tube("country_carrier", [(-0.52, 0.60, zr), (sx, sy - 0.08, zr)], 0.016, M_BLACK)
    box("country_carrier", (sx - 0.09, sy - 0.10, zr - 0.022), (sx + 0.09, sy + 0.10, zr + 0.012), M_BLACK)
    cyl("country_carrier", V(sx, sy, zr - 0.02), "z", 0.035, 0.035, sz + TW - (zr - 0.02), 8, M_DARKCH)
    box("country_carrier", (-0.56, 0.44, -2.07), (-0.48, 0.50, -1.97), M_BLACK)
    for y in (0.62, 0.90):
        box("country_carrier", (-0.545, y - 0.025, zr), (-0.495, y + 0.025, -1.86 if y > 0.8 else -1.95), M_BLACK)
    ANCHORS["country_spare"] = COUNTRY_SPARE


def build_front_face():
    build_face(True)


def build_rear_face():
    build_face(False)


def build_windscreen_front():
    build_windscreen(True)


def build_windscreen_rear():
    build_windscreen(False)


PANEL_VIEWS = {"bonnet": (0.25, 1, -0.45), "bumper_front": (0, 0, 1), "bumper_rear": (0, 0, -1), "door_l": (1, 0, 0), "door_r": (-1, 0, 0), "hatch": (0, 0.35, -1)}


def stripped_previews(det, paint):
    bare = scene(panels=())
    kw = dict(W=1000, H=620)
    for name, e, t, fov in (("stripped_front", (3.6, 1.7, 4.4), (0, 0.55, 0.2), 35), ("stripped_rear", (-3.8, 1.8, -4.6), (0, 0.55, -0.2), 35),
                            ("stripped_side", (6.0, 0.8, 0.0), (0, 0.65, 0), 35), ("engine_bay", (0.7, 2.2, 3.4), (0.0, 0.5, 1.45), 40),
                            ("stripped_front_low", (1.8, 0.45, 4.4), (0.0, 0.5, 1.8), 40), ("stripped_rear_low", (-1.4, 0.55, -4.4), (0.0, 0.6, -1.8), 40),
                            ("stripped_door", (2.8, 1.5, 1.3), (0.4, 0.7, 0.1), 55), ("stripped_door_low", (2.4, 0.5, 0.3), (0.5, 0.55, 0.1), 55)):
        render(bare, det, paint, e, t, fov=fov, **kw).save(os.path.join(OUT, "preview_%s.png" % name))
    tiles = []
    for pn in PANELS:
        for inside in (False, True):
            lo, hi = panel_bounds(pn, ("mirror_" + pn[-1],) if pn.startswith("door_") else ())
            c = (lo + hi) / 2
            d = np.array(PANEL_VIEWS[pn], float)
            d /= np.linalg.norm(d)
            dist = float(np.linalg.norm(hi - lo)) * 1.1 + 0.3
            eye = c + d * dist * (-1 if inside else 1)
            tiles.append(render(scene(panels=(pn,), body=False), det, paint, eye, c, fov=35, W=400, H=300, bg=(120, 150, 190)))
    sheet = Image.new("RGB", (400 * 4, 300 * 3))
    for i, t_ in enumerate(tiles):
        sheet.paste(t_, ((i % 4) * 400, (i // 4) * 300))
    sheet.save(os.path.join(OUT, "preview_panels.png"))


DRIVER_EYE = (SEATS[0][0], SEATS[0][1] + 1.0 / S, SEATS[0][2])


def feature_previews(det, paint):
    """Previews of the parts the renderer adds: temperature gauge, pedals, worn belts (over a box stand-in), mirrors / exhaust, tyre."""
    R = lambda name, sc, e, t, fov, W=900, H=560, **kw: render(sc, det, paint, e, t, fov=fov, W=W, H=H, **kw).save(os.path.join(OUT, "preview_%s.png" % name))
    steer = parts.pop("steering")
    tiles = [render(scene(speed=30, rpm=4800, gear=4, fuel=0.35, temp=t), det, paint, (0.38, 0.93, 0.05), (0.38, 0.915, 0.7), fov=24, W=700, H=380) for t in (-1.0, 0.0, 1.0)]
    sheet = Image.new("RGB", (700, 380 * 3))
    for i, t_ in enumerate(tiles):
        sheet.paste(t_, (0, 380 * i))
    sheet.save(os.path.join(OUT, "preview_gauge_temp.png"))
    R("pedals", scene(panels=()), (0.4, 0.75, 0.15), (0.4, 0.4, 0.9), 40)
    parts["steering"] = steer
    for i, (sx, sy, sz) in enumerate(SEATS):
        s = 1 if sx > 0 else -1
        parts["stand"] = []
        for lo, hi in (((-0.208, 0.083, -0.104), (0.208, 0.708, 0.104)), ((-0.208, 0.708, -0.208), (0.208, 1.125, 0.208)), ((0.208, 0.083, -0.104), (0.417, 0.708, 0.104)),
                       ((-0.417, 0.083, -0.104), (-0.208, 0.708, 0.104)), ((-0.208, -0.04, 0.0), (0.208, 0.1875, 0.62))):     # torso, head, arms, thighs
            box("stand", (sx + lo[0], sy + lo[1], sz + lo[2]), (sx + hi[0], sy + hi[1], sz + hi[2]), M_CHROME)
        sc = scene(belts=(i,))
        sc["opaque"] += parts["stand"]
        R("belt_%d_inboard" % i, sc, (sx - s * 0.80, sy + 0.8, sz + 0.55), (sx, sy + 0.5, sz), 55, W=800, H=520)
        sc = scene(belts=(i,), panels=())
        sc["opaque"] += parts["stand"]
        R("belt_%d_door" % i, sc, (s * 2.6, sy + 0.75, sz + 0.9), (sx, sy + 0.5, sz), 30, W=800, H=520)
    del parts["stand"]
    solo = lambda *names: {"opaque": [q for n in names for q in parts[n]]}
    R("mirror", solo("mirror_l", "mirror_l_glass"), (1.5, 1.2, -0.3), (0.88, 1.02, 0.6), 22)
    R("mirror_r", solo("mirror_r", "mirror_r_glass"), (-0.3, 1.2, -0.6), (-0.88, 1.02, 0.6), 22)
    R("exhaust", solo("exhaust"), (-1.4, 0.0, -3.0), (-0.4, 0.28, -1.8), 30)
    R("tyre_split", {"opaque": [(p, uv, n) for p, uv, n in parts["tyre"]] + [(p, uv, n) for p, uv, n in parts["wheel_bare"]]}, (1.4, 0.25, 0.45), (0.0, 0.0, 0.0), 30, W=600, H=420)




def main():
    pack()
    build_all()
    det, paint = compose_atlas()
    os.makedirs(os.path.join(ASSETS, "textures/entity"), exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    Image.fromarray(det, "RGBA").save(os.path.join(ASSETS, "textures/entity/golf_gti.png"))
    Image.fromarray(paint, "RGBA").save(os.path.join(ASSETS, "textures/entity/golf_gti_paint.png"))
    mesh = export_mesh()
    verify_export(mesh)
    if "--stripped" in sys.argv:
        stripped_previews(det, paint)
        print({k: len(v) // 23 for k, v in mesh["parts"].items()})
        return
    counts = {k: len(v) // 23 for k, v in mesh["parts"].items()}
    print("quads:", counts, "total", sum(counts.values()))
    print("anchors:", sorted(mesh["anchors"]))
    gen_cluster()
    gen_item_icons(det, paint)
    if "--no-preview" in sys.argv:
        return
    stripped_previews(det, paint)
    feature_previews(det, paint)
    eye = DRIVER_EYE
    day = scene(steer=0.6, speed=22.0, rpm=3600, fuel=0.7, gear=3, throttle=0.4)
    shots = {
        "preview_front": (day, (5.0, 2.2, 5.6), (0, 0.6, 0), 35, {}),
        "preview_rear": (scene(), (-5.2, 2.4, -5.4), (0, 0.6, 0), 35, {"tint": (0.1, 0.25, 0.7)}),
        "preview_side": (scene(), (7.5, 0.75, 0), (0, 0.7, 0), 30, {}),
        "preview_front_close": (scene(steer=0.5), (2.6, 1.0, 4.2), (0.1, 0.6, 1.8), 38, {}),
        "preview_rear_close": (scene(), (-2.4, 1.2, -4.4), (0.1, 0.8, -1.8), 38, {}),
        "preview_wheel": (scene(steer=0.4), (2.0, 0.45, 3.0), (0.75, 0.3, 1.2), 28, {}),
        "preview_cockpit": (scene(steer=0.3, wiper=30, speed=22.0, rpm=3600, gear=3, throttle=0.4), eye, (0.3, 0.97, 2.0), 85, {}),
        "preview_dash": (scene(steer=0.0, speed=30.0, rpm=4800, gear=4, fuel=0.35, handbrake=True, brake=True), (0.28, 1.10, -0.18), (0.25, 0.85, 0.9), 62, {}),
        "preview_cabin": (scene(gear=2), (-0.35, 1.25, 0.25), (0.25, 0.55, -1.0), 85, {}),
        "preview_rearseats": (scene(), (0.0, 1.2, 0.0), (0.0, 0.7, -1.5), 90, {}),
        "preview_country_front": (scene(steer=0.5, country=True), (4.2, 1.8, 5.2), (0, 0.65, 0.3), 35, {"tint": COUNTRY_TINT}),
        "preview_country_rear": (scene(country=True), (-4.4, 1.9, -5.0), (0, 0.7, -0.3), 35, {"tint": COUNTRY_TINT}),
        "preview_country_side": (scene(country=True), (7.5, 0.8, 0), (0, 0.75, 0), 30, {"tint": COUNTRY_TINT}),
    }
    for name, (sc_, e, t, fov, kw) in shots.items():
        render(sc_, det, paint, e, t, fov=fov, W=1000, H=620, **kw).save(os.path.join(OUT, name + ".png"))
    tiles = []
    for g in (-1, 1, 2, 3, 4, 5):
        tiles.append(render(scene(gear=g, handbrake=(g in (1, -1))), det, paint, (0.30, 1.05, 0.40), (0.02, 0.50, 0.12), fov=34, W=420, H=330))
    sheet = Image.new("RGB", (420 * 3, 330 * 2))
    for i, t_ in enumerate(tiles):
        sheet.paste(t_, ((i % 3) * 420, (i // 3) * 330))
    sheet.save(os.path.join(OUT, "preview_gears.png"))
    night = scene(lights=("lt_park", "lt_low", "lt_high", "lt_left", "lt_brake", "lt_rev", "lt_dash"), speed=10.0, rpm=2500, gear=1)
    night["beam"] = scene(lights=("beam_low", "beam_high"))["add"]
    render(night, det, paint, (5.0, 2.0, 5.6), (0, 0.5, 1.0), W=1000, H=620, bg=(8, 10, 22), amb=0.28).save(os.path.join(OUT, "preview_night.png"))
    render(night, det, paint, (-4.6, 1.8, -5.2), (0, 0.6, 0), W=1000, H=620, bg=(8, 10, 22), amb=0.28).save(os.path.join(OUT, "preview_night_rear.png"))
    render(night, det, paint, (0.28, 1.10, -0.18), (0.25, 0.85, 0.9), fov=62, W=1000, H=620, bg=(8, 10, 22), amb=0.28).save(os.path.join(OUT, "preview_night_dash.png"))


if __name__ == "__main__":
    main()
