#!/usr/bin/env python3
"""Procedurally builds the rest of the fleet: saloon, estate, coupe, two pickups, two lorries and a bulldozer.

Run from the repository root:  python3 tools/gen_fleet.py   (add --no-preview to skip the renders)
Needs numpy and Pillow. Writes one mesh per vehicle, the shared fleet atlas and its paint mask, item icons, item
models, recipes and data/golfgti/fleet.json, which the mod reads for each vehicle's dimensions and drivetrain.

The meshes use the same layout as the Golf's (tools/gen_assets.py): parts are flat lists of quads, four vertices of
(x, y, z, u, v) and a face normal, authored in metres and exported scaled by S. Axes: +x = left, +y up, +z forward.
Part and anchor names are the ones GolfRenderer already draws; the fleet adds wheel_rear (twin rear wheels),
tool / tool_paint (dozer blade, tipper body), track_pad and wheels beyond the fourth (a second rear axle).
"""
import json, math, os, sys
from collections import defaultdict
import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "src/main/resources")
ASSETS = os.path.join(RES, "assets/golfgti")
DATA = os.path.join(RES, "data/golfgti")
OUT = os.path.join(ROOT, "tools/out")
S = 1.2
ATLAS = 512

# ---------------------------------------------------------------- atlas ----
tex = Image.new("RGBA", (ATLAS, ATLAS), (0, 0, 0, 0))
pnt = Image.new("RGBA", (ATLAS, ATLAS), (0, 0, 0, 0))
_shelf = [2, 2, 0]


class Panel:
    """A rectangle of the atlas; uv(a, b) takes 0..1 across and up it."""

    def __init__(self, w, h):
        if _shelf[0] + w + 2 > ATLAS:
            _shelf[0], _shelf[1], _shelf[2] = 2, _shelf[1] + _shelf[2] + 2, 0
        self.x, self.y, self.w, self.h = _shelf[0], _shelf[1], w, h
        _shelf[0] += w + 2
        _shelf[2] = max(_shelf[2], h)
        assert self.y + h < ATLAS, "atlas full"
        self.img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def uv(self, a, b):
        return ((self.x + 0.5 + a * (self.w - 1)) / ATLAS, (self.y + 0.5 + (1 - b) * (self.h - 1)) / ATLAS)

    def c(self):
        return self.uv(0.5, 0.5)

    def corners(self):
        """bl, br, tr, tl"""
        return [self.uv(0, 0), self.uv(1, 0), self.uv(1, 1), self.uv(0, 1)]

    def commit(self, target=None):
        (target or tex).paste(self.img, (self.x, self.y))


MAT = {}


def swatch(name, color):
    p = Panel(8, 8)
    p.d.rectangle([0, 0, 7, 7], fill=color)
    p.commit()
    MAT[name] = p.c()


for _name, _color in {
    "black": (22, 22, 24, 255), "plastic": (38, 39, 42, 255), "rubber": (26, 26, 27, 255), "under": (30, 30, 32, 255),
    "well": (18, 18, 19, 255), "lining": (58, 60, 64, 255), "trim": (74, 76, 80, 255), "carpet": (44, 44, 48, 255),
    "chrome": (196, 200, 206, 255), "steel": (128, 132, 138, 255), "dark_steel": (72, 75, 80, 255),
    "white": (236, 236, 232, 255), "box": (228, 230, 226, 255), "seam": (12, 12, 14, 255), "wood": (124, 92, 58, 255),
    "amber": (232, 140, 28, 255), "red": (170, 22, 20, 255), "lens": (226, 232, 236, 255), "revlens": (214, 214, 210, 255),
    "glass": (150, 185, 200, 88), "glow_white": (255, 248, 225, 255), "glow_amber": (255, 150, 20, 255),
    "glow_red": (255, 30, 20, 255), "glow_dim": (120, 16, 10, 255), "glow_park": (120, 112, 96, 255),
    "needle": (240, 96, 30, 255), "hazard": (224, 178, 28, 255), "rust": (96, 70, 52, 255),
}.items():
    swatch(_name, _color)

# Paint: transparent in the atlas, a light-to-dark ramp in the paint mask that the renderer tints
P_PAINT = Panel(8, 64)
for _y in range(64):
    _s = int(255 - 62 * (_y / 63.0) ** 1.4)
    P_PAINT.d.line([0, _y, 7, _y], fill=(_s, _s, _s, 255))
P_PAINT.commit(pnt)


def paint_uv(t):
    return P_PAINT.uv(0.5, min(1.0, max(0.0, t)))


def _noise(panel, base, amount, seed):
    rng = np.random.default_rng(seed)
    a = np.clip(np.array(base[:3])[None, None, :] + rng.integers(-amount, amount + 1, (panel.h, panel.w, 1)), 0, 255)
    panel.img = Image.fromarray(np.dstack([a, np.full((panel.h, panel.w, 1), 255)]).astype(np.uint8), "RGBA")
    panel.d = ImageDraw.Draw(panel.img)


def _wheel_face(steel):
    p = Panel(96, 96)
    d = p.d
    d.ellipse([0, 0, 95, 95], fill=(24, 24, 25, 255))
    if steel:
        d.ellipse([20, 20, 75, 75], fill=(150, 152, 150, 255))
        d.ellipse([27, 27, 68, 68], fill=(98, 100, 100, 255))
        for i in range(8):
            a = i * math.pi / 4
            cx, cy = 47.5 + 15 * math.cos(a), 47.5 + 15 * math.sin(a)
            d.ellipse([cx - 3.5, cy - 3.5, cx + 3.5, cy + 3.5], fill=(26, 26, 28, 255))
        d.ellipse([39, 39, 56, 56], fill=(170, 172, 170, 255))
        for i in range(8):
            a = i * math.pi / 4 + 0.39
            cx, cy = 47.5 + 6 * math.cos(a), 47.5 + 6 * math.sin(a)
            d.ellipse([cx - 1, cy - 1, cx + 1, cy + 1], fill=(60, 60, 62, 255))
    else:
        d.ellipse([15, 15, 80, 80], fill=(186, 190, 196, 255))
        d.ellipse([19, 19, 76, 76], fill=(40, 41, 44, 255))
        for i in range(5):
            a = i * 2 * math.pi / 5 - math.pi / 2
            ox, oy = math.cos(a), math.sin(a)
            px, py = -oy, ox
            d.polygon([(47.5 + 6 * px, 47.5 + 6 * py), (47.5 - 6 * px, 47.5 - 6 * py),
                       (47.5 + 30 * ox - 4 * px, 47.5 + 30 * oy - 4 * py), (47.5 + 30 * ox + 4 * px, 47.5 + 30 * oy + 4 * py)],
                      fill=(178, 182, 188, 255))
        d.ellipse([38, 38, 57, 57], fill=(160, 164, 170, 255))
        d.ellipse([43, 43, 52, 52], fill=(70, 72, 76, 255))
    p.commit()
    return p


P_WHEEL = _wheel_face(False)
P_WHEEL_STEEL = _wheel_face(True)

P_TREAD = Panel(32, 16)
P_TREAD.d.rectangle([0, 0, 31, 15], fill=(30, 30, 31, 255))
for _x in range(0, 32, 8):
    P_TREAD.d.line([_x, 0, _x + 4, 7], fill=(14, 14, 15, 255), width=2)
    P_TREAD.d.line([_x + 4, 8, _x, 15], fill=(14, 14, 15, 255), width=2)
P_TREAD.commit()

P_GRILLE = Panel(96, 32)
P_GRILLE.d.rectangle([0, 0, 95, 31], fill=(16, 16, 18, 255))
for _y in range(3, 32, 5):
    P_GRILLE.d.line([2, _y, 93, _y], fill=(70, 72, 76, 255), width=2)
P_GRILLE.d.rectangle([0, 0, 95, 31], outline=(150, 154, 160, 255))
P_GRILLE.commit()

P_LAMP = Panel(32, 32)
P_LAMP.d.rectangle([0, 0, 31, 31], fill=(120, 124, 128, 255))
P_LAMP.d.rectangle([2, 2, 29, 29], fill=(222, 228, 232, 255))
for _x in range(5, 30, 4):
    P_LAMP.d.line([_x, 3, _x, 28], fill=(196, 204, 210, 255))
P_LAMP.d.ellipse([10, 10, 21, 21], fill=(244, 246, 240, 255))
P_LAMP.commit()

P_PLATE = Panel(48, 12)
P_PLATE.d.rectangle([0, 0, 47, 11], fill=(232, 232, 224, 255), outline=(30, 30, 30, 255))
P_PLATE.d.text((7, 0), "FLT 26", fill=(20, 20, 22, 255))
P_PLATE.commit()

P_CLOTH = Panel(32, 32)
_noise(P_CLOTH, (52, 56, 66), 7, 3)
for _x in range(0, 32, 8):
    P_CLOTH.d.line([_x, 0, _x, 31], fill=(40, 43, 52, 255))
P_CLOTH.commit()

P_DASH = Panel(32, 32)
_noise(P_DASH, (34, 35, 38), 4, 5)
P_DASH.commit()

P_PLANK = Panel(32, 32)
_noise(P_PLANK, (60, 62, 66), 6, 7)
for _x in range(0, 32, 8):
    P_PLANK.d.line([_x, 0, _x, 31], fill=(38, 40, 43, 255))
P_PLANK.commit()

P_PAD = Panel(32, 16)
P_PAD.d.rectangle([0, 0, 31, 15], fill=(58, 58, 60, 255))
P_PAD.d.rectangle([0, 5, 31, 10], fill=(92, 92, 94, 255))
P_PAD.d.line([0, 0, 31, 0], fill=(22, 22, 24, 255))
P_PAD.commit()

P_MIRROR = Panel(32, 20)
for _y in range(20):
    _t = _y / 19.0
    P_MIRROR.d.line([0, _y, 31, _y], fill=(int(170 - 90 * _t), int(190 - 100 * _t), int(205 - 110 * _t), 255))
P_MIRROR.commit()

P_BEAM = Panel(32, 64)
for _y in range(64):
    for _x in range(32):
        _across = 1 - abs(_x - 15.5) / 15.5
        _g = int(255 * max(0.0, (_y / 63.0)) ** 1.6 * min(1.0, _across * 2.2) * 0.55)
        P_BEAM.img.putpixel((_x, _y), (_g, int(_g * 0.97), int(_g * 0.86), 255))
P_BEAM.commit()

# Instrument cluster: speedometer left, rev counter right, fuel below and temperature above the middle
CLUSTER = {"speed": (0.24, 0.5), "rpm": (0.76, 0.5), "fuel": (0.5, 0.26), "temp": (0.5, 0.76)}


def _cluster(lit):
    p = Panel(96, 40)
    d = p.d
    ink = (255, 190, 90, 255) if lit else (214, 214, 206, 255)
    d.rectangle([0, 0, 95, 39], fill=(30, 22, 12, 255) if lit else (14, 14, 16, 255))
    for key, r in (("speed", 17), ("rpm", 17), ("fuel", 7), ("temp", 7)):
        cx, cy = CLUSTER[key][0] * 95, (1 - CLUSTER[key][1]) * 39
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(46, 30, 12, 255) if lit else (24, 25, 28, 255), outline=ink)
        sweep = (-135, 135, 13) if r > 10 else (-60, 60, 5)
        for i in range(sweep[2]):
            a = math.radians(sweep[0] + (sweep[1] - sweep[0]) * i / (sweep[2] - 1))
            d.line([cx + (r - 4) * math.sin(a), cy - (r - 4) * math.cos(a), cx + (r - 1) * math.sin(a), cy - (r - 1) * math.cos(a)],
                   fill=(230, 60, 40, 255) if key == "rpm" and i > 10 else ink)
    p.commit()
    return p


P_CLUSTER = _cluster(False)
P_CLUSTER_LIT = _cluster(True)

# ---------------------------------------------------------------- mesh -----
parts = defaultdict(list)
ANCH = {}
HEIGHT = [1.5]


def V(*a):
    return np.array(a, float)


def Q(part, pts, uv, out=None):
    """One quad. uv is a single point or four; out makes the face point that way (a vector, or a function of the centre)."""
    p = [np.array(v, float) for v in pts]
    n = np.cross(p[1] - p[0], p[2] - p[0])
    if np.linalg.norm(n) < 1e-9:
        n = np.cross(p[2] - p[0], p[3] - p[0])
    if np.linalg.norm(n) < 1e-9:
        return None
    n = n / np.linalg.norm(n)
    uvs = [tuple(uv)] * 4 if not isinstance(uv[0], (tuple, list)) else [tuple(u) for u in uv]
    if callable(out):
        out = out(sum(p) / 4)
    if out is not None and np.dot(n, np.array(out, float)) < 0:
        n, p, uvs = -n, p[::-1], uvs[::-1]
    parts[part].append((p, uvs, n))
    return n


def paint(part, pts, out, lining="lining"):
    """A painted outer skin (part + "_paint") with an inner skin behind it, since the paint is drawn single-sided."""
    n = Q(part + "_paint", pts, [paint_uv(p[1] / HEIGHT[0]) for p in pts], out)
    if n is not None and lining:
        Q("body" if part == "body" else part, [np.array(p, float) - n * 0.014 for p in pts][::-1], MAT[lining], -n)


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
        "z-": ([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], (0, 0, -1)),
    }
    for key, (pts, n) in faces.items():
        if key in skip:
            continue
        m = (mats or {}).get(key, mat)
        if m == "paint":
            paint(part, pts, n, lining=None)
        elif isinstance(m, Panel):
            Q(part, pts, m.corners(), n)
        else:
            Q(part, pts, MAT[m], n)


def sbox(part, a, b, half_w, thick, mat):
    """A slab from point a to point b in the y-z plane, half_w either side of x = a[0], thick across."""
    a, b = V(*a), V(*b)
    along = b - a
    side = np.cross(V(1, 0, 0), along)
    side = side / np.linalg.norm(side) * thick / 2
    ring = [a - side, a + side, b + side, b - side]
    for sx in (-1, 1):
        Q(part, [r + V(sx * half_w, 0, 0) for r in ring], _mat(mat), (sx, 0, 0))
    for i in range(4):
        r0, r1 = ring[i], ring[(i + 1) % 4]
        mid = (r0 + r1) / 2 - (a + b) / 2
        Q(part, [r0 + V(-half_w, 0, 0), r0 + V(half_w, 0, 0), r1 + V(half_w, 0, 0), r1 + V(-half_w, 0, 0)], _mat(mat), mid)


def _mat(m):
    return m.corners() if isinstance(m, Panel) else MAT[m]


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
        Q(part, [pt(r, a0, -1), pt(r, a1, -1), pt(r1, a1, 1), pt(r1, a0, 1)], _mat(mat), mid)
        if caps:
            for side, rad in ((-1, r), (1, r1)):
                o = V(0, 0, 0)
                o[axis] = side
                centre = c.copy()
                centre[axis] += side * h / 2
                Q(part, [centre, pt(rad, a0, side), pt(rad, a1, side), centre], MAT[cap_mat or mat] if not isinstance(cap_mat or mat, Panel) else (cap_mat or mat).c(), o)


def ip(z, pts):
    """Piecewise linear through (z, value) points given in falling z."""
    zs = [p[0] for p in pts][::-1]
    ys = [p[1] for p in pts][::-1]
    return float(np.interp(z, zs, ys))


# ---------------------------------------------------------------- shell ----
FR = [1.0, 0.9, 0.45, -0.45, -0.9, -1.0]
WELL = 0.34


def loft(v):
    """The body shell: lower sides with wheel arches, bonnet and deck, glasshouse and roof, floor and end caps."""
    W, sill, Ra = v["W"], v["sill"], v["R"] + v.get("arch_gap", 0.07)
    belt, roof = v["belt"], v.get("roof")
    z_nose, z_tail = belt[0][0], belt[-1][0]
    arches = [a for a in v["axles"] if z_tail + Ra < a < z_nose - Ra]
    doors, pillars, bed = v.get("doors"), v.get("pillars", []), v.get("bed")
    hatch_z = v.get("hatch_z")
    taper = v.get("taper", 0.10)
    tl = v.get("taper_len", 0.22)
    if roof:
        z_cowl, z_header, z_rh, z_base = [p[0] for p in roof]
        roof_top = max(p[1] for p in roof)
    eps = 1e-4

    zs = {z_nose, z_tail, z_nose - tl, z_tail + tl, z_nose - tl / 2, z_tail + tl / 2}
    zs |= {p[0] for p in belt}
    if roof:
        zs |= {p[0] for p in roof}
    for a in arches:
        zs |= {a + Ra * math.cos(t) for t in np.linspace(0, math.pi, 11)}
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
        return W - taper * t * t

    def bottom(z):
        y = sill + v.get("nose_lift", 0.06) * max(0.0, 1 - (z_nose - z) / 0.5) + v.get("tail_lift", 0.06) * max(0.0, 1 - (z - z_tail) / 0.5)
        for a in arches:
            if abs(z - a) < Ra:
                y = max(y, v["R"] + math.sqrt(max(0.0, Ra * Ra - (z - a) ** 2)))
        return y

    def in_arch(z):
        return any(abs(z - a) < Ra - 1e-3 for a in arches)

    def ring(z):
        w = width(z)
        yb = bottom(z)
        yt = ip(z, belt)
        ym = min(yt - 0.03, max(sill + (yt - sill) * 0.5, yb + 0.03))
        yb = min(yb, ym - 0.01)
        pts = [(w - 0.035, yb), (w, ym), (w - 0.03, yt)]
        if roof and z_base - eps <= z <= z_cowl + eps:
            yr = max(yt, ip(z, roof))
            pts.append((w - 0.03 - v.get("tumble", 0.12) * (yr - yt) / max(0.05, roof_top - min(p[1] for p in roof)), yr))
        return pts

    def top_row(z, half, y, crown):
        return [V(half * f, y + crown * (1 - f * f), z) for f in FR]

    rings = [ring(z) for z in zs]
    for i in range(len(zs) - 1):
        za, zb = zs[i], zs[i + 1]
        zm = (za + zb) / 2
        ra, rb = rings[i], rings[i + 1]
        has_roof = roof is not None and z_base < zm < z_cowl
        ramp = has_roof and (zm > z_header or zm < z_rh)
        in_bed = bed is not None and bed[1] < zm < bed[0]
        in_door = doors is not None and doors[1] < zm < doors[0]
        in_hatch = hatch_z is not None and zm < hatch_z
        pillar = any(z1 < zm < z0 for z0, z1 in pillars)
        top_part = "bonnet" if (roof is None or zm > z_cowl) and v.get("bonnet", True) and zm > v.get("bonnet_z", -99) else "hatch" if in_hatch else "body"
        for sx, door in ((1, "door_l"), (-1, "door_r")):
            side_part = door if in_door else "body"
            P = lambda r, k, z: V(sx * r[k][0], r[k][1], z)
            out = (sx, 0, 0)
            paint(side_part, [P(ra, 0, za), P(rb, 0, zb), P(rb, 1, zb), P(ra, 1, za)], out)
            paint(side_part, [P(ra, 1, za), P(rb, 1, zb), P(rb, 2, zb), P(ra, 2, za)], out)
            if in_arch(zm):
                inner = lambda r, z: V(sx * (r[0][0] - WELL), r[0][1], z)
                Q("body", [P(ra, 0, za), P(rb, 0, zb), inner(rb, zb), inner(ra, za)], MAT["well"], (0, -1, 0))
                Q("body", [inner(ra, za), inner(rb, zb), V(sx * (rb[0][0] - WELL), sill, zb), V(sx * (ra[0][0] - WELL), sill, za)], MAT["well"], out)
            if has_roof and len(ra) > 3 and len(rb) > 3:
                upper_part = "hatch" if in_hatch and v.get("hatch_sides") else side_part
                a2, b2, a3, b3 = P(ra, 2, za), P(rb, 2, zb), P(ra, 3, za), P(rb, 3, zb)
                if pillar or (ramp and zm < z_rh and not v.get("quarter_glass")):
                    paint(upper_part, [a2, b2, b3, a3], out)
                else:
                    # Beside the windscreen the strip left along the top is the pillar
                    keep = 0.78 if ramp else 0.88
                    am, bm = a2 + (a3 - a2) * keep, b2 + (b3 - b2) * keep
                    Q(("glass" if upper_part == "body" else upper_part + "_glass"), [a2, b2, bm, am], MAT["glass"], out)
                    paint(upper_part, [am, bm, b3, a3], out)
        # Floor, narrowed between the wheel wells
        fa = ra[0][0] - (WELL if in_arch(zm) else 0)
        fb = rb[0][0] - (WELL if in_arch(zm) else 0)
        Q("body", [V(-fa, sill, za), V(fa, sill, za), V(fb, sill, zb), V(-fb, sill, zb)], MAT["under"], (0, -1, 0))
        if in_bed:
            continue
        k = 3 if has_roof and len(ra) > 3 and len(rb) > 3 else 2
        crown = 0.035 if k == 3 and not ramp else 0.02
        ta = top_row(za, ra[min(k, len(ra) - 1)][0], ra[min(k, len(ra) - 1)][1], crown)
        tb = top_row(zb, rb[min(k, len(rb) - 1)][0], rb[min(k, len(rb) - 1)][1], crown)
        for j in range(len(FR) - 1):
            pts = [ta[j], tb[j], tb[j + 1], ta[j + 1]]
            if ramp and 0 < j < len(FR) - 2:
                Q("glass" if top_part == "body" else top_part + "_glass", pts, MAT["glass"], (0, 1, 0.01))
            else:
                paint(top_part, pts, (0, 1, 0.01))

    for z, r, sgn, part in ((z_nose, rings[0], 1, "body"), (z_tail, rings[-1], -1, "hatch" if v.get("hatch_cap") else "body")):
        if (sgn > 0 and v.get("no_front_cap")) or (sgn < 0 and v.get("no_rear_cap")):
            continue
        for k in range(2):
            paint(part, [V(r[k][0], r[k][1], z), V(-r[k][0], r[k][1], z), V(-r[k + 1][0], r[k + 1][1], z), V(r[k + 1][0], r[k + 1][1], z)], (0, 0, sgn))

    if doors:
        for sx, door in ((1, "door_l"), (-1, "door_r")):
            for z in doors:
                r = ring(z)
                top = len(r) - 1 if len(r) > 3 else 2
                for k in range(top):
                    a, b = V(sx * (r[k][0] + 0.004), r[k][1], z), V(sx * (r[k + 1][0] + 0.004), r[k + 1][1], z)
                    Q(door, [a - V(0, 0, 0.008), a + V(0, 0, 0.008), b + V(0, 0, 0.008), b - V(0, 0, 0.008)], MAT["seam"], (sx, 0, 0))
            hz = doors[1] + 0.16
            r = ring(hz)
            box(door, (sx * r[2][0] - 0.02 + (0.012 if sx > 0 else -0.012), r[2][1] - 0.13, hz - 0.07), (sx * r[2][0] + 0.02 + (0.012 if sx > 0 else -0.012), r[2][1] - 0.09, hz + 0.07), "chrome")
    return ring, width, zs


def interior(v, ring):
    """Floor, bulkheads, dashboard with its dials, seats, belts and the hand and foot controls."""
    W, sill = v["W"], v["sill"]
    z_cowl, z_header, z_rh, z_base = [p[0] for p in v["roof"]]
    belt_y = ip(z_cowl, v["belt"])
    floor = v.get("floor", sill + 0.05)
    seats = v["seats"]
    back = min(s[2] for s in seats) - 0.42
    back = max(back, z_base + 0.02) if v.get("cab_wall", True) else back
    iw = W - 0.07
    Q("body", [V(-iw, floor, z_cowl), V(iw, floor, z_cowl), V(iw, floor, back), V(-iw, floor, back)], MAT["carpet"], (0, 1, 0))
    Q("body", [V(-iw, floor, z_cowl - 0.03), V(iw, floor, z_cowl - 0.03), V(iw, belt_y, z_cowl - 0.03), V(-iw, belt_y, z_cowl - 0.03)], MAT["black"], (0, 0, -1))
    Q("body", [V(-iw, floor, back), V(iw, floor, back), V(iw, ip(back, v["belt"]), back), V(-iw, ip(back, v["belt"]), back)], MAT["trim"], (0, 0, 1))
    if v.get("shelf"):
        # Parcel shelf from the rear seat back to the foot of the rear window
        Q("body", [V(-iw, ip(back, v["belt"]) - 0.02, back), V(iw, ip(back, v["belt"]) - 0.02, back), V(iw, ip(z_base, v["belt"]) - 0.02, z_base), V(-iw, ip(z_base, v["belt"]) - 0.02, z_base)], MAT["trim"], (0, 1, 0))
    # Dashboard under the windscreen, a binnacle in front of the driver
    box("body", (-iw, belt_y - 0.26, z_cowl - 0.40), (iw, belt_y - 0.02, z_cowl - 0.03), P_DASH, skip=("z+",))
    sx, scush, sz = seats[0]
    tilt = math.radians(15)
    up = V(0, math.cos(tilt), math.sin(tilt))
    c = V(sx, belt_y + 0.035, z_cowl - 0.41)
    hw, hh = 0.18, 0.075
    box("body", (sx - hw - 0.02, belt_y - 0.06, z_cowl - 0.40), (sx + hw + 0.02, belt_y + 0.12, z_cowl - 0.2), "plastic", skip=("z-",))
    face = [c + V(hw, 0, 0) - up * hh, c - V(hw, 0, 0) - up * hh, c - V(hw, 0, 0) + up * hh, c + V(hw, 0, 0) + up * hh]
    facing = V(0, math.sin(tilt), -math.cos(tilt))
    Q("body", face, [P_CLUSTER.uv(0, 0), P_CLUSTER.uv(1, 0), P_CLUSTER.uv(1, 1), P_CLUSTER.uv(0, 1)], facing)
    Q("lt_dash", [p + facing * 0.002 for p in face], [P_CLUSTER_LIT.uv(0, 0), P_CLUSTER_LIT.uv(1, 0), P_CLUSTER_LIT.uv(1, 1), P_CLUSTER_LIT.uv(0, 1)], facing)
    for key, (a, b) in CLUSTER.items():
        ANCH["dial_" + key] = tuple(c + V(hw - 2 * hw * a, 0, 0) + up * (2 * hh * b - hh) + facing * 0.005)
        length = 0.055 if key in ("speed", "rpm") else 0.024
        Q("needle_" + key, [V(-0.004, -0.008, 0), V(0.004, -0.008, 0), V(0.0015, length, 0), V(-0.0015, length, 0)], MAT["needle"], (0, 0, -1))
    ANCH["dial_tilt"] = 15.0

    # Steering wheel in its own plane, turned and tilted by the renderer
    rim, n = 0.185, 14
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        for r0, r1, z0, z1 in ((rim - 0.016, rim + 0.016, -0.014, -0.014), (rim - 0.016, rim + 0.016, 0.014, 0.014), (rim + 0.016, rim + 0.016, -0.014, 0.014), (rim - 0.016, rim - 0.016, -0.014, 0.014)):
            Q("steering", [V(r0 * math.cos(a0), r0 * math.sin(a0), z0), V(r0 * math.cos(a1), r0 * math.sin(a1), z0),
                           V(r1 * math.cos(a1), r1 * math.sin(a1), z1), V(r1 * math.cos(a0), r1 * math.sin(a0), z1)], MAT["black"])
    box("steering", (-rim, -0.022, -0.008), (rim, 0.022, 0.008), "plastic")
    box("steering", (-0.022, -rim, -0.008), (0.022, 0, 0.008), "plastic")
    box("steering", (-0.05, -0.05, -0.02), (0.05, 0.05, 0.02), "black")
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
    box("body", (tunnel_x - 0.09, floor, sz - 0.35), (tunnel_x + 0.09, floor + 0.12, z_cowl - 0.4), "plastic", skip=("y-",))
    ANCH["gear_pivot"] = (tunnel_x, floor + 0.12, sz + 0.34)
    ANCH["gear_len"] = v.get("lever_len", 0.24)
    ANCH["gear_pattern"] = (0.045, 0.05, 0.0)
    box("gear_lever", (-0.008, 0, -0.008), (0.008, ANCH["gear_len"] - 0.03, 0.008), "chrome")
    box("gear_lever", (-0.024, ANCH["gear_len"] - 0.035, -0.024), (0.024, ANCH["gear_len"] + 0.012, 0.024), "black")
    ANCH["handbrake_pivot"] = (tunnel_x + 0.05, floor + 0.13, sz - 0.25)
    box("handbrake", (-0.016, -0.012, 0), (0.016, 0.02, 0.26), "black")

    for i, (x, cushion, z) in enumerate(seats):
        hw = v.get("seat_w", 0.23)
        box("body", (x - hw, max(floor, cushion - 0.14), z - 0.24), (x + hw, cushion, z + 0.26), P_CLOTH, skip=("y-",))
        sbox("body", (x, cushion - 0.02, z - 0.22), (x, cushion + 0.56, z - 0.36), hw, 0.10, P_CLOTH)
        sbox("body", (x, cushion + 0.60, z - 0.37), (x, cushion + 0.76, z - 0.39), 0.11, 0.08, P_CLOTH)
        # Belt as worn: shoulder strap from the pillar across to the buckle, and the lap strap
        outer = 1 if x >= 0 else -1
        if v.get("seat_w") is None and abs(x) < 0.05:
            outer = 1
        a = V(x + outer * (hw + 0.03), cushion + 0.60, z - 0.30)
        b = V(x - outer * (hw - 0.02), cushion + 0.06, z - 0.02)
        for p0, p1 in ((a, b), (V(x + outer * (hw - 0.01), cushion + 0.07, z - 0.05), b)):
            Q("belt_worn_%d" % i, [p0 + V(0, 0, 0.09), p0 + V(0, 0, 0.14), p1 + V(0, 0, 0.14 + 0.05), p1 + V(0, 0, 0.09 + 0.05)], MAT["black"])
    # Interior mirror at the top of the screen
    if v.get("mirrors", True):
        my = ip(z_header, v["roof"]) - 0.10
        mz = z_header + 0.10
        Q("mirror_in_glass", [V(0.10, my - 0.03, mz + 0.01), V(-0.10, my - 0.03, mz - 0.02), V(-0.10, my + 0.03, mz - 0.025), V(0.10, my + 0.03, mz + 0.005)],
          [P_MIRROR.uv(0, 0), P_MIRROR.uv(1, 0), P_MIRROR.uv(1, 1), P_MIRROR.uv(0, 1)], (0.2, -0.1, -1))
        box("body", (-0.11, my - 0.04, mz + 0.012), (0.11, my + 0.04, mz + 0.03), "black")


def screen_and_wipers(v, ring):
    """Anchors for the rain on the windscreen and the wipers that clear it."""
    z_cowl, z_header = v["roof"][0][0], v["roof"][1][0]
    ra, rb = ring(z_cowl - 1e-4), ring(z_header + 1e-4)
    grid = []
    for row in range(5):
        t = row / 4.0
        half = (ra[3][0] + (rb[3][0] - ra[3][0]) * t) * 0.9
        y = ra[3][1] + (rb[3][1] - ra[3][1]) * t
        z = z_cowl + (z_header - z_cowl) * t
        for col in range(9):
            f = -1 + col / 4.0
            grid.append((half * f, y + 0.02 * (1 - f * f) + 0.004, z))
    ANCH["screen"] = grid
    slope = math.degrees(math.atan2(z_cowl - z_header, rb[3][1] - ra[3][1]))
    ANCH["wiper_tilt"] = round(-slope, 3)
    length = min(0.52, math.hypot(z_cowl - z_header, rb[3][1] - ra[3][1]) * 0.86)
    half = ra[3][0] * 0.9
    ANCH["wipers"] = [(half * 0.72, ra[3][1] + 0.03, z_cowl + 0.01), (-half * 0.06, ra[3][1] + 0.03, z_cowl + 0.01)]
    ANCH["wiper_blade"] = (length * 0.22, length, 0.0)
    box("wiper", (-0.008, 0, 0.004), (0.008, length * 0.6, 0.014), "black")
    box("wiper", (-0.012, length * 0.22, 0.0), (0.012, length, 0.012), "black")


def mirrors(v, ring):
    z = v["roof"][0][0] - 0.10
    r = ring(z)
    for sx, name in ((1, "mirror_l"), (-1, "mirror_r")):
        x0, y0 = sx * (r[2][0] + 0.02), r[2][1] + 0.02
        x1 = sx * (r[2][0] + 0.02 + v.get("mirror_w", 0.16))
        h = v.get("mirror_h", 0.10)
        lo, hi = (min(x0, x1), y0, z - 0.02), (max(x0, x1), y0 + h, z + 0.05)
        box(name, lo, hi, "black", skip=("z-",))
        box(name, (min(x0, sx * r[2][0] - 0.02), y0 + 0.02, z), (max(x0, sx * r[2][0] - 0.02), y0 + 0.06, z + 0.04), "black")
        xa, xb = (max(x0, x1) - 0.012, min(x0, x1) + 0.012)
        # Turned a little towards the driver
        za, zb = (z - 0.012 + (0.02 if sx < 0 else 0.0), z - 0.012 + (0.0 if sx < 0 else 0.02))
        Q(name + "_glass", [V(xa, y0 + 0.012, za), V(xb, y0 + 0.012, zb), V(xb, y0 + h - 0.012, zb), V(xa, y0 + h - 0.012, za)],
          [P_MIRROR.uv(0, 0), P_MIRROR.uv(1, 0), P_MIRROR.uv(1, 1), P_MIRROR.uv(0, 1)], (0, 0, -1))


def build_wheel(part, R, w, face, offset=0.0, tyre=True, rim=True, n=18):
    """Wheel about the x axis with its outer face on +x."""
    rr = R * 0.66
    x0, x1 = offset - w / 2, offset + w / 2

    def ringpt(x, r, a):
        return V(x, r * math.cos(a), r * math.sin(a))

    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        mid = ringpt(0, 1, (a0 + a1) / 2)
        if tyre:
            Q(part, [ringpt(x0, R, a0), ringpt(x1, R, a0), ringpt(x1, R, a1), ringpt(x0, R, a1)],
              [P_TREAD.uv(0, 0), P_TREAD.uv(1, 0), P_TREAD.uv(1, 1), P_TREAD.uv(0, 1)], mid)
            for x, sgn in ((x1, 1), (x0, -1)):
                Q(part, [ringpt(x, rr, a0), ringpt(x, R, a0), ringpt(x, R, a1), ringpt(x, rr, a1)], MAT["rubber"], (sgn, 0, 0))
        if rim:
            xf = x1 - w * 0.12
            uv = lambda r, a: face.uv(0.5 + 0.5 * r / R * math.sin(a), 0.5 + 0.5 * r / R * math.cos(a))
            Q(part, [ringpt(xf, 0, 0), ringpt(xf, rr, a0), ringpt(xf, rr, a1), ringpt(xf, 0, 0)], [uv(0, 0), uv(rr, a0), uv(rr, a1), uv(0, 0)], (1, 0, 0))
            Q(part, [ringpt(x0, rr, a0), ringpt(x1, rr, a0), ringpt(x1, rr, a1), ringpt(x0, rr, a1)], MAT["dark_steel"], -mid)
            Q(part, [ringpt(x0 + 0.02, 0, 0), ringpt(x0 + 0.02, rr, a0), ringpt(x0 + 0.02, rr, a1), ringpt(x0 + 0.02, 0, 0)], MAT["dark_steel"], (-1, 0, 0))


def wheels(v):
    R, w = v["R"], v["tw"]
    face = P_WHEEL_STEEL if v.get("steel") else P_WHEEL
    build_wheel("wheel", R, w, face)
    build_wheel("wheel_bare", R, w, face, tyre=False)
    build_wheel("tyre", R, w, face, rim=False)
    if v.get("twin"):
        # The outer wheel of a pair is dished the other way round; the inner one sits further in
        build_wheel("wheel_rear", R, w, face)
        build_wheel("wheel_rear", R, w, face, offset=-(w + 0.04))
    cyl("brake", (-0.02, 0, 0), 0, R * 0.52, 0.03, 14, "steel")
    cyl("brake", (0.02, 0, 0), 0, R * 0.2, 0.08, 10, "dark_steel")
    x = v["track"]
    zf, zr = v["axles"][0], v["axles"][1]
    ANCH["wheels"] = [(x, R, zf), (-x, R, zf), (x, R, zr), (-x, R, zr)]
    for extra in v["axles"][2:]:
        ANCH["wheels"] += [(x, R, extra), (-x, R, extra)]
    ANCH["wheel_radius"] = R
    for z in v["axles"]:
        cyl("body", (0, R, z), 0, 0.045, 2 * x - 0.1, 8, "dark_steel", caps=False)


def lamps(v, ring, zs, tail_z=None, tail_w=None, tail_y=None):
    """Lamp lenses front and rear, the overlays that light them, the grille, plates and headlamp beams."""
    z_nose = zs[0]
    r = ring(z_nose)
    w, top = r[2][0], r[2][1]
    zf = z_nose + 0.006
    hy0, hy1 = top - v.get("lamp_drop", 0.20), top - v.get("lamp_drop", 0.20) + v.get("lamp_h", 0.13)
    lw = v.get("lamp_w", 0.24)
    for sx in (1, -1):
        x0, x1 = sorted((sx * (w - 0.05 - lw), sx * (w - 0.05)))
        Q("body", [V(x0, hy0, zf), V(x1, hy0, zf), V(x1, hy1, zf), V(x0, hy1, zf)], P_LAMP.corners(), (0, 0, 1))
        for part, mat in (("lt_low", "glow_white"), ("lt_high", "glow_white"), ("lt_park", "glow_park")):
            Q(part, [V(x0, hy0, zf + 0.004), V(x1, hy0, zf + 0.004), V(x1, hy1, zf + 0.004), V(x0, hy1, zf + 0.004)], MAT[mat], (0, 0, 1))
        # Indicator under the headlamp
        iy0, iy1 = hy0 - 0.07, hy0 - 0.015
        Q("body", [V(x0, iy0, zf), V(x1, iy0, zf), V(x1, iy1, zf), V(x0, iy1, zf)], MAT["amber"], (0, 0, 1))
        Q("lt_left" if sx > 0 else "lt_right", [V(x0, iy0, zf + 0.004), V(x1, iy0, zf + 0.004), V(x1, iy1, zf + 0.004), V(x0, iy1, zf + 0.004)], MAT["glow_amber"], (0, 0, 1))
        # Beams: a flat fan on the road and an upright one, as the Golf has
        lx, yl = sx * (w - 0.05 - lw / 2), (hy0 + hy1) / 2
        for part, length, spread, drop in (("beam_low", 9.0, 1.7, yl - 0.09), ("beam_high", 20.0, 2.6, yl - 0.24)):
            z0 = zf + 0.05
            uv = [P_BEAM.uv(0.47, 0), P_BEAM.uv(0.53, 0), P_BEAM.uv(1, 1), P_BEAM.uv(0, 1)]
            Q(part, [V(lx - 0.10, yl, z0), V(lx + 0.10, yl, z0), V(lx * 1.4 + spread, yl - drop, z0 + length), V(lx * 1.4 - spread, yl - drop, z0 + length)], uv, (0, 1, 0))
            Q(part, [V(lx, yl - 0.07, z0), V(lx, yl + 0.07, z0), V(lx * 1.4, yl - drop + 0.9, z0 + length), V(lx * 1.4, yl - drop - 0.2, z0 + length)], uv, (sx, 0, 0))
    gw = w - 0.07 - lw
    if v.get("grille", True) and gw > 0.1:
        gy0, gy1 = v.get("grille_y", (hy0 - 0.05, hy1))
        Q("body", [V(-gw, gy0, zf), V(gw, gy0, zf), V(gw, gy1, zf), V(-gw, gy1, zf)], P_GRILLE.corners(), (0, 0, 1))

    z_tail = zs[-1] if tail_z is None else tail_z
    r = ring(zs[-1])
    w = r[2][0] if tail_w is None else tail_w
    top = r[2][1] if tail_y is None else tail_y
    zr = z_tail - 0.006
    ty0, ty1 = top - v.get("tail_drop", 0.20), top - v.get("tail_drop", 0.20) + v.get("tail_h", 0.12)
    part = v.get("tail_part", "body")
    for sx in (1, -1):
        cells = (("red", 0.0, 0.5, ("lt_brake", "glow_red"), ("lt_park", "glow_dim")), ("amber", 0.5, 0.8, ("lt_left" if sx > 0 else "lt_right", "glow_amber")),
                 ("revlens", 0.8, 1.0, ("lt_rev", "glow_white")))
        span = v.get("tail_w", 0.30)
        for cell in cells:
            x0, x1 = sorted((sx * (w - 0.04 - span * cell[1]), sx * (w - 0.04 - span * cell[2])))
            Q(part, [V(x0, ty0, zr), V(x1, ty0, zr), V(x1, ty1, zr), V(x0, ty1, zr)], MAT[cell[0]], (0, 0, -1))
            for overlay, mat in cell[3:]:
                Q(overlay, [V(x0, ty0, zr - 0.004), V(x1, ty0, zr - 0.004), V(x1, ty1, zr - 0.004), V(x0, ty1, zr - 0.004)], MAT[mat], (0, 0, -1))
    return zf, zr


def bumpers(v, zs, ring, rear=True, rear_z=None, rear_w=None):
    sill = v["sill"]
    mat = v.get("bumper_mat", "plastic")
    y0, y1 = sill + v.get("bumper_y", 0.04), sill + v.get("bumper_y", 0.04) + v.get("bumper_h", 0.17)
    z = zs[0]
    w = ring(z)[1][0] + 0.02
    box("bumper_front", (-w, y0, z - 0.10), (w, y1, z + 0.08), mat)
    box("bumper_front", (-w - 0.005, y0, z - 0.32), (-w + 0.06, y1, z - 0.10), mat)
    box("bumper_front", (w - 0.06, y0, z - 0.32), (w + 0.005, y1, z - 0.10), mat)
    Q("bumper_front", [V(-0.24, y0 + 0.03, z + 0.084), V(0.24, y0 + 0.03, z + 0.084), V(0.24, y0 + 0.15, z + 0.084), V(-0.24, y0 + 0.15, z + 0.084)], P_PLATE.corners(), (0, 0, 1))
    if rear:
        z = zs[-1] if rear_z is None else rear_z
        w = (ring(zs[-1])[1][0] if rear_w is None else rear_w) + 0.02
        box("bumper_rear", (-w, y0, z - 0.08), (w, y1, z + 0.10), mat)
        Q("bumper_rear", [V(0.24, y0 + 0.03, z - 0.084), V(-0.24, y0 + 0.03, z - 0.084), V(-0.24, y0 + 0.15, z - 0.084), V(0.24, y0 + 0.15, z - 0.084)], P_PLATE.corners(), (0, 0, -1))


def exhaust_pipe(v, z_end, x=-0.42, y=None):
    y = v["sill"] - 0.03 if y is None else y
    cyl("exhaust", (x, y, z_end + 0.55), 2, 0.035, 1.1, 8, "dark_steel")
    cyl("exhaust", (x, y, z_end + 0.75), 2, 0.07, 0.5, 8, "steel")
    ANCH["exhaust"] = (x, y, z_end - 0.02)
    ANCH["exhaust_mount"] = (x, y + 0.05, z_end + 1.05)


def engine_bay(v, z0, z1, y0, y1):
    box("body", (-0.30, y0, z0), (0.30, y1, z1), "dark_steel")
    box("body", (-0.36, y1 - 0.02, z0 + 0.05), (0.36, y1 + 0.03, z1 - 0.05), "black")


def bed(v, ring, z0, z1, floor_y):
    """Open load bed of a pickup: inner sides, front wall, floor and the capping of the sides."""
    r = ring((z0 + z1) / 2)
    wo, rail = r[2][0], r[2][1]
    wi = wo - 0.07
    for sx in (1, -1):
        Q("body", [V(sx * wi, floor_y, z0), V(sx * wi, floor_y, z1), V(sx * wi, rail, z1), V(sx * wi, rail, z0)], MAT["dark_steel"], (-sx, 0, 0))
        paint("body", [V(sx * wo, rail, z0), V(sx * wo, rail, z1), V(sx * wi, rail, z1), V(sx * wi, rail, z0)], (0, 1, 0), lining=None)
    Q("body", [V(-wi, floor_y, z0), V(wi, floor_y, z0), V(wi, floor_y, z1), V(-wi, floor_y, z1)], P_PLANK.corners(), (0, 1, 0))
    Q("body", [V(-wi, floor_y, z0), V(wi, floor_y, z0), V(wi, rail, z0), V(-wi, rail, z0)], MAT["dark_steel"], (0, 0, -1))
    Q("hatch", [V(-wi, floor_y, z1 + 0.05), V(wi, floor_y, z1 + 0.05), V(wi, rail, z1 + 0.05), V(-wi, rail, z1 + 0.05)], MAT["dark_steel"], (0, 0, 1))
    paint("hatch", [V(-wo, rail, z1), V(wo, rail, z1), V(wo, rail, z1 + 0.05), V(-wo, rail, z1 + 0.05)], (0, 1, 0), lining=None)


def chassis(v, z0, z1, top):
    """Ladder frame, propshaft and fuel tank of a lorry behind its cab."""
    for sx in (1, -1):
        box("body", (sx * 0.42 - 0.05, top - 0.22, z1), (sx * 0.42 + 0.05, top, z0), "dark_steel")
    for z in np.arange(z1 + 0.3, z0, 0.9):
        box("body", (-0.42, top - 0.18, z - 0.04), (0.42, top - 0.04, z + 0.04), "dark_steel")
    cyl("body", (0.72, top - 0.28, z0 - 0.9), 2, 0.26, 0.9, 10, "steel")


def mudguards(v, axles, half, top):
    R = v["R"]
    for z in axles:
        for sx in (1, -1):
            x0, x1 = sorted((sx * (half - 0.62), sx * half))
            box("body", (x0, R + R + 0.06, z - R - 0.14), (x1, R + R + 0.10, z + R + 0.14), "plastic")
            box("body", (x0, R + 0.2, z - R - 0.16), (x1, R + R + 0.10, z - R - 0.12), "rubber")


# ---------------------------------------------------------------- vehicles -
def car(v):
    ring, width, zs = loft(v)
    interior(v, ring)
    screen_and_wipers(v, ring)
    mirrors(v, ring)
    wheels(v)
    lamps(v, ring, zs)
    bumpers(v, zs, ring)
    exhaust_pipe(v, zs[-1])
    z_cowl = v["roof"][0][0]
    engine_bay(v, z_cowl + 0.12, zs[0] - 0.35, v["sill"] + 0.05, ip(zs[0] - 0.3, v["belt"]) - 0.12)
    if v.get("bed"):
        bed(v, ring, v["bed"][0], v["bed"][1], v["bed_floor"])
    if v.get("bars"):
        # Roll bar behind the cab and a bull bar on the nose
        z = v["bed"][0] - 0.12
        r = ring(z)
        top = ip(v["roof"][2][0], v["roof"]) - 0.04
        for sx in (1, -1):
            cyl("body", (sx * (r[2][0] - 0.06), (r[2][1] + top) / 2, z), 1, 0.035, top - r[2][1], 8, "black")
        cyl("body", (0, top, z), 0, 0.035, 2 * (r[2][0] - 0.06), 8, "black")
        zn = zs[0] + 0.12
        for sx in (1, -1):
            cyl("bumper_front", (sx * 0.34, v["sill"] + 0.42, zn), 1, 0.03, 0.56, 8, "black")
        for y in (v["sill"] + 0.42, v["sill"] + 0.68):
            cyl("bumper_front", (0, y, zn), 0, 0.03, 1.0, 8, "black")
    return ring, zs


def lorry_cab(v):
    ring, width, zs = loft(v)
    interior(v, ring)
    screen_and_wipers(v, ring)
    mirrors(v, ring)
    wheels(v)
    return ring, zs


def box_truck(v):
    ring, zs = lorry_cab(v)
    top = v["frame"]
    z0, z1 = zs[-1] - 0.06, v["tail"]
    half = v["box_w"]
    chassis(v, zs[-1] + 0.2, z1, top)
    # The load box stays white whatever colour the cab is sprayed
    box("body", (-half, top + 0.04, z1), (half, v["box_top"], z0), "box", mats={"y-": "under"})
    for z in (z0 - 0.02, z1 + 0.02):
        for sx in (1, -1):
            box("body", (sx * half - 0.03, top + 0.04, z - 0.03), (sx * half + 0.03, v["box_top"] + 0.01, z + 0.03), "steel")
    # Roller shutter and step at the back
    for y in np.arange(top + 0.2, v["box_top"] - 0.1, 0.22):
        Q("hatch", [V(-half + 0.08, y, z1 - 0.004), V(half - 0.08, y, z1 - 0.004), V(half - 0.08, y + 0.02, z1 - 0.004), V(-half + 0.08, y + 0.02, z1 - 0.004)], MAT["steel"], (0, 0, -1))
    box("bumper_rear", (-half, top - 0.42, z1 - 0.02), (half, top - 0.30, z1 + 0.16), "steel")
    mudguards(v, v["axles"][1:], half, top)
    lamps(v, ring, zs, tail_z=z1 - 0.02, tail_w=half, tail_y=top - 0.02)
    bumpers(v, zs, ring, rear=False)
    exhaust_pipe(v, zs[-1] - 1.2, x=-0.7, y=top - 0.35)
    ANCH["exhaust"] = (-half + 0.1, top - 0.35, zs[-1] - 1.25)


def dump_truck(v):
    ring, zs = lorry_cab(v)
    top = v["frame"]
    z1 = v["tail"]
    half = v["box_w"]
    chassis(v, zs[-1] + 0.2, z1 + 0.1, top)
    z_cowl = v["roof"][0][0]
    engine_bay(v, z_cowl + 0.12, zs[0] - 0.3, v["sill"] + 0.05, ip(zs[0] - 0.3, v["belt"]) - 0.12)
    # Tipper body, hinged at the tail: authored down, raised by the renderer
    b0, floor, rim = zs[-1] - 0.10, top + 0.08, v["box_top"]
    for sx in (1, -1):
        paint("tool", [V(sx * half, floor, b0), V(sx * half, floor, z1), V(sx * (half + 0.03), rim, z1), V(sx * (half + 0.03), rim, b0)], (sx, 0, 0), lining=None)
        Q("tool", [V(sx * (half - 0.03), floor, b0), V(sx * (half - 0.03), floor, z1), V(sx * half, rim, z1), V(sx * half, rim, b0)], MAT["dark_steel"], (-sx, 0, 0))
        paint("tool", [V(sx * (half - 0.0), rim, b0), V(sx * (half - 0.0), rim, z1), V(sx * (half + 0.03), rim, z1), V(sx * (half + 0.03), rim, b0)], (0, 1, 0), lining=None)
        for z in np.arange(z1 + 0.5, b0, 0.9):
            box("tool", (min(sx * half, sx * (half + 0.07)), floor, z - 0.04), (max(sx * half, sx * (half + 0.07)), rim, z + 0.04), "paint")
    paint("tool", [V(-half, floor, b0), V(half, floor, b0), V(half + 0.03, rim + 0.25, b0), V(-half - 0.03, rim + 0.25, b0)], (0, 0, 1), lining=None)
    Q("tool", [V(-half, floor, b0 - 0.03), V(half, floor, b0 - 0.03), V(half, rim + 0.25, b0 - 0.03), V(-half, rim + 0.25, b0 - 0.03)], MAT["dark_steel"], (0, 0, -1))
    # Cab guard over the roof
    paint("tool", [V(-half - 0.03, rim + 0.25, b0), V(half + 0.03, rim + 0.25, b0), V(half + 0.03, rim + 0.25, b0 + 0.75), V(-half - 0.03, rim + 0.25, b0 + 0.75)], (0, 1, 0), lining=None)
    Q("tool", [V(-half, rim + 0.235, b0), V(half, rim + 0.235, b0), V(half, rim + 0.235, b0 + 0.75), V(-half, rim + 0.235, b0 + 0.75)], MAT["dark_steel"], (0, -1, 0))
    Q("tool", [V(-half + 0.03, floor, b0), V(half - 0.03, floor, b0), V(half - 0.03, floor, z1), V(-half + 0.03, floor, z1)], MAT["dark_steel"], (0, 1, 0))
    Q("tool", [V(-half + 0.03, floor - 0.01, b0), V(half - 0.03, floor - 0.01, b0), V(half - 0.03, floor - 0.01, z1), V(-half + 0.03, floor - 0.01, z1)], MAT["under"], (0, -1, 0))
    # Tailgate, hung from the top
    paint("tool", [V(-half, floor, z1), V(half, floor, z1), V(half, rim, z1), V(-half, rim, z1)], (0, 0, -1), lining=None)
    Q("tool", [V(-half, floor, z1 + 0.02), V(half, floor, z1 + 0.02), V(half, rim, z1 + 0.02), V(-half, rim, z1 + 0.02)], MAT["dark_steel"], (0, 0, 1))
    ANCH["tool_pivot"] = (0.0, floor - 0.04, z1 + 0.45)
    ANCH["tool_rest"] = 0.0
    ANCH["tool_active"] = 46.0
    # The ram that lifts it stays on the frame
    cyl("body", (0, top + 0.02, b0 - 0.5), 2, 0.08, 0.9, 8, "steel")
    box("bumper_rear", (-half, top - 0.5, z1 + 0.02), (half, top - 0.38, z1 + 0.16), "steel")
    mudguards(v, v["axles"][1:], half, top)
    lamps(v, ring, zs, tail_z=z1 + 0.02, tail_w=half, tail_y=top - 0.02)
    bumpers(v, zs, ring, rear=False)
    # Upright stack behind the cab
    cyl("exhaust", (-half + 0.2, 2.2, zs[-1] - 0.05), 1, 0.06, 1.9, 8, "steel")
    ANCH["exhaust"] = (-half + 0.2, 3.2, zs[-1] - 0.05)
    ANCH["exhaust_mount"] = (-half + 0.2, 1.3, zs[-1] - 0.05)


def bulldozer(v):
    R, tx, tw = v["R"], v["track"], v["tw"]
    zf, zr = v["axles"]
    # Track frames, sprockets, idlers and rollers; the pads are laid round them by the renderer
    for sx in (1, -1):
        for z, r in ((zf, R - 0.05), (zr, R - 0.05)):
            cyl("body", (sx * tx, R, z), 0, r, tw * 0.6, 14, "dark_steel", cap_mat="steel")
        for z in np.linspace(zr + 0.5, zf - 0.5, 4):
            cyl("body", (sx * tx, 0.17, z), 0, 0.13, tw * 0.5, 10, "dark_steel")
        box("body", (sx * tx - tw * 0.3, 0.2, zr), (sx * tx + tw * 0.3, R + 0.14, zf), "dark_steel")
        x0, x1 = sorted((sx * (tx - tw / 2 - 0.02), sx * (tx + tw / 2 + 0.03)))
        box("body", (x0, 2 * R + 0.07, zr - 0.25), (x1, 2 * R + 0.11, zf - 0.3), "paint", mats={"y-": "under"})
    ANCH["track"] = (tx, R, zf, zr, R)
    ANCH["track_pitch"] = 0.19
    box("track_pad", (-tw / 2, -0.035, -0.085), (tw / 2, 0.0, 0.085), P_PAD, mats={"x+": "dark_steel", "x-": "dark_steel", "z+": "dark_steel", "z-": "dark_steel"})
    box("track_pad", (-tw / 2, -0.075, -0.02), (tw / 2, -0.035, 0.02), "dark_steel", skip=("y+",))
    inner = tx - tw / 2 - 0.04
    # Belly, engine hood, grille and tanks
    box("body", (-inner, 0.42, zr + 0.1), (inner, 1.0, zf + 0.15), "paint", mats={"y-": "under"})
    hood = (zf + 0.25, 0.25)
    box("bonnet", (-0.50, 1.0, hood[1]), (0.50, 1.78, hood[0]), "paint", skip=("y-", "z+"))
    Q("body", [V(-0.48, 1.02, hood[0] + 0.004), V(0.48, 1.02, hood[0] + 0.004), V(0.48, 1.76, hood[0] + 0.004), V(-0.48, 1.76, hood[0] + 0.004)], P_GRILLE.corners(), (0, 0, 1))
    box("body", (-0.44, 1.0, hood[1] + 0.1), (0.44, 1.6, hood[0] - 0.1), "dark_steel")
    for sx in (1, -1):
        x0, x1 = sorted((sx * 0.52, sx * (inner + 0.2)))
        box("body", (x0, 1.0, zr + 0.2), (x1, 1.32, 0.2), "paint")
    # Operator's platform under a four-post canopy
    cab0, cab1 = 0.2, zr + 0.15
    floor = 1.06
    box("body", (-inner, 1.0, cab1), (inner, floor, cab0), "dark_steel")
    box("body", (-inner, floor, cab1 - 0.02), (inner, floor + 0.75, cab1 + 0.06), "paint")
    for sx in (1, -1):
        for z in (cab0 - 0.06, cab1 + 0.1):
            box("body", (sx * (inner - 0.03) - 0.04, floor, z - 0.04), (sx * (inner - 0.03) + 0.04, 2.62, z + 0.04), "black")
    box("body", (-inner - 0.08, 2.62, cab1 - 0.1), (inner + 0.08, 2.70, cab0 + 0.12), "paint", mats={"y-": "lining"})
    interior_min(v, floor, cab0)
    # Lamps on the canopy and the back of the platform
    for sx in (1, -1):
        x0, x1 = sorted((sx * (inner - 0.3), sx * (inner - 0.06)))
        z = cab0 + 0.13
        box("body", (x0, 2.46, z - 0.1), (x1, 2.62, z), "black")
        Q("body", [V(x0 + 0.02, 2.48, z + 0.002), V(x1 - 0.02, 2.48, z + 0.002), V(x1 - 0.02, 2.60, z + 0.002), V(x0 + 0.02, 2.60, z + 0.002)], P_LAMP.corners(), (0, 0, 1))
        for part, mat in (("lt_low", "glow_white"), ("lt_high", "glow_white"), ("lt_park", "glow_park")):
            Q(part, [V(x0 + 0.02, 2.48, z + 0.006), V(x1 - 0.02, 2.48, z + 0.006), V(x1 - 0.02, 2.60, z + 0.006), V(x0 + 0.02, 2.60, z + 0.006)], MAT[mat], (0, 0, 1))
        lx, yl = (x0 + x1) / 2, 2.54
        uv = [P_BEAM.uv(0.47, 0), P_BEAM.uv(0.53, 0), P_BEAM.uv(1, 1), P_BEAM.uv(0, 1)]
        for part, length, spread in (("beam_low", 9.0, 1.9), ("beam_high", 16.0, 2.8)):
            Q(part, [V(lx - 0.1, yl, z + 0.05), V(lx + 0.1, yl, z + 0.05), V(lx * 1.4 + spread, 0.1, z + length), V(lx * 1.4 - spread, 0.1, z + length)], uv, (0, 1, 0))
        zb = cab1 - 0.025
        for mat, y, overlays in (("red", 1.5, (("lt_brake", "glow_red"), ("lt_park", "glow_dim"))), ("amber", 1.62, (("lt_left" if sx > 0 else "lt_right", "glow_amber"),)), ("revlens", 1.38, (("lt_rev", "glow_white"),))):
            Q("body", [V(x0, y, zb), V(x1, y, zb), V(x1, y + 0.1, zb), V(x0, y + 0.1, zb)], MAT[mat], (0, 0, -1))
            for part, glow in overlays:
                Q(part, [V(x0, y, zb - 0.004), V(x1, y, zb - 0.004), V(x1, y + 0.1, zb - 0.004), V(x0, y + 0.1, zb - 0.004)], MAT[glow], (0, 0, -1))
        Q("body", [V(x0, 2.3, z + 0.002), V(x1, 2.3, z + 0.002), V(x1, 2.4, z + 0.002), V(x0, 2.4, z + 0.002)], MAT["amber"], (0, 0, 1))
        Q("lt_left" if sx > 0 else "lt_right", [V(x0, 2.3, z + 0.006), V(x1, 2.3, z + 0.006), V(x1, 2.4, z + 0.006), V(x0, 2.4, z + 0.006)], MAT["glow_amber"], (0, 0, 1))
        box("body", (x0, 2.28, z - 0.06), (x1, 2.42, z), "black")
    # Stack and air cleaner on the hood
    cyl("exhaust", (-0.25, 2.2, hood[0] - 0.5), 1, 0.05, 0.9, 8, "steel")
    cyl("body", (0.25, 1.92, hood[0] - 0.5), 1, 0.09, 0.3, 10, "black")
    ANCH["exhaust"] = (-0.25, 2.7, hood[0] - 0.5)
    ANCH["exhaust_mount"] = (-0.25, 1.78, hood[0] - 0.5)
    # Blade and push arms, authored on the ground; the renderer carries it raised until it is lowered
    bz, bw, bh = hood[0] + 0.62, v["blade_w"], 1.05
    prof = [(0.0, 0.12), (0.25, 0.0), (0.6, -0.04), (0.9, 0.04), (bh, 0.2)]
    for (y0, d0), (y1, d1) in zip(prof, prof[1:]):
        Q("tool", [V(-bw, y0, bz + d0), V(bw, y0, bz + d0), V(bw, y1, bz + d1), V(-bw, y1, bz + d1)], MAT["steel"], (0, 0, 1))
        Q("tool_paint", [V(-bw, y0, bz + d0 - 0.05), V(bw, y0, bz + d0 - 0.05), V(bw, y1, bz + d1 - 0.05), V(-bw, y1, bz + d1 - 0.05)], [paint_uv(y0 / HEIGHT[0])] * 2 + [paint_uv(y1 / HEIGHT[0])] * 2, (0, 0, -1))
        for sx in (1, -1):
            Q("tool", [V(sx * bw, y0, bz + d0), V(sx * bw, y0, bz + d0 - 0.05), V(sx * bw, y1, bz + d1 - 0.05), V(sx * bw, y1, bz + d1)], MAT["dark_steel"], (sx, 0, 0))
    box("tool", (-bw, 0.0, bz + 0.06), (bw, 0.06, bz + 0.16), "dark_steel")
    pivot = (0.0, 0.62, zf - 0.9)
    for sx in (1, -1):
        x = sx * (tx + tw / 2 + 0.12)
        sbox("tool", (x, pivot[1], pivot[2]), (x, 0.35, bz - 0.05), 0.05, 0.12, "hazard")
        sbox("tool", (sx * 0.6, 1.1, zf + 0.1), (sx * 0.6, 0.75, bz - 0.04), 0.035, 0.07, "chrome")
    ANCH["tool_pivot"] = pivot
    ANCH["tool_rest"] = 9.0
    ANCH["tool_active"] = 0.0
    ANCH["wheels"] = [(tx, R, zf), (-tx, R, zf), (tx, R, zr), (-tx, R, zr)]
    ANCH["wheel_radius"] = R


def interior_min(v, floor, front):
    """An open platform: one seat, steering wheel, levers and a small panel of dials."""
    x, cushion, z = v["seats"][0]
    box("body", (x - 0.26, cushion - 0.14, z - 0.24), (x + 0.26, cushion, z + 0.26), P_CLOTH)
    box("body", (x - 0.2, floor, z - 0.15), (x + 0.2, cushion - 0.14, z + 0.15), "black")
    sbox("body", (x, cushion - 0.02, z - 0.22), (x, cushion + 0.6, z - 0.34), 0.26, 0.10, P_CLOTH)
    Q("belt_worn_0", [V(x - 0.26, cushion + 0.05, z - 0.05), V(x - 0.26, cushion + 0.05, z + 0.02), V(x + 0.26, cushion + 0.05, z + 0.02), V(x + 0.26, cushion + 0.05, z - 0.05)], MAT["black"])
    tilt = math.radians(15)
    up = V(0, math.cos(tilt), math.sin(tilt))
    facing = V(0, math.sin(tilt), -math.cos(tilt))
    c = V(x, floor + 0.62, front - 0.13)
    hw, hh = 0.18, 0.075
    box("body", (x - 0.24, floor, front - 0.12), (x + 0.24, floor + 0.72, front - 0.02), P_DASH)
    face = [c + V(hw, 0, 0) - up * hh, c - V(hw, 0, 0) - up * hh, c - V(hw, 0, 0) + up * hh, c + V(hw, 0, 0) + up * hh]
    Q("body", face, [P_CLUSTER.uv(0, 0), P_CLUSTER.uv(1, 0), P_CLUSTER.uv(1, 1), P_CLUSTER.uv(0, 1)], facing)
    Q("lt_dash", [p + facing * 0.002 for p in face], [P_CLUSTER_LIT.uv(0, 0), P_CLUSTER_LIT.uv(1, 0), P_CLUSTER_LIT.uv(1, 1), P_CLUSTER_LIT.uv(0, 1)], facing)
    for key, (a, b) in CLUSTER.items():
        ANCH["dial_" + key] = tuple(c + V(hw - 2 * hw * a, 0, 0) + up * (2 * hh * b - hh) + facing * 0.005)
        length = 0.055 if key in ("speed", "rpm") else 0.024
        Q("needle_" + key, [V(-0.004, -0.008, 0), V(0.004, -0.008, 0), V(0.0015, length, 0), V(-0.0015, length, 0)], MAT["needle"], (0, 0, -1))
    ANCH["dial_tilt"] = 15.0
    rim, n = 0.17, 12
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        for r0, r1, z0, z1 in ((rim - 0.016, rim + 0.016, -0.014, -0.014), (rim - 0.016, rim + 0.016, 0.014, 0.014), (rim + 0.016, rim + 0.016, -0.014, 0.014), (rim - 0.016, rim - 0.016, -0.014, 0.014)):
            Q("steering", [V(r0 * math.cos(a0), r0 * math.sin(a0), z0), V(r0 * math.cos(a1), r0 * math.sin(a1), z0),
                           V(r1 * math.cos(a1), r1 * math.sin(a1), z1), V(r1 * math.cos(a0), r1 * math.sin(a0), z1)], MAT["black"])
    box("steering", (-rim, -0.02, -0.008), (rim, 0.02, 0.008), "plastic")
    box("steering", (-0.02, -rim, -0.008), (0.02, rim, 0.008), "plastic")
    ANCH["steering"] = (x, cushion + 0.40, z + 0.50)
    ANCH["steering_tilt"] = 40.0
    sbox("body", (x, cushion + 0.39, z + 0.51), (x, floor + 0.3, front - 0.1), 0.025, 0.05, "plastic")
    py = floor + 0.36
    for name, dx in (("clutch", 0.18), ("brake", -0.18)):
        ANCH["pedal_%s_pivot" % name] = (x + dx, py, front - 0.16)
        box("pedal_" + name, (-0.008, -0.28, -0.008), (0.008, 0, 0.008), "dark_steel")
        box("pedal_" + name, (-0.05, -0.32, -0.02), (0.05, -0.25, -0.005), "rubber")
    ANCH["pedal_throttle_pivot"] = (x - 0.3, floor + 0.02, front - 0.2)
    box("pedal_throttle", (-0.03, 0, -0.012), (0.03, 0.2, 0.0), "rubber")
    ANCH["gear_pivot"] = (x + 0.36, floor + 0.05, z + 0.25)
    ANCH["gear_len"] = 0.5
    ANCH["gear_pattern"] = (0.06, 0.07, 0.0)
    box("gear_lever", (-0.01, 0, -0.01), (0.01, 0.47, 0.01), "chrome")
    box("gear_lever", (-0.028, 0.46, -0.028), (0.028, 0.52, 0.028), "black")
    ANCH["handbrake_pivot"] = (x - 0.36, floor + 0.3, z + 0.05)
    box("handbrake", (-0.016, -0.012, 0), (0.016, 0.02, 0.3), "hazard")


# ---------------------------------------------------------------- fleet ----
def tail_parts(v, kind):
    return dict(v, **kind)


FLEET = [
    dict(id="saloon", build=car, name="Saloon", name_ru="Седан", tip="1.8 l · 125 PS · four doors and a boot", tip_ru="1,8 л · 125 л.с. · четыре двери и багажник",
         W=0.85, sill=0.20, R=0.31, tw=0.20, track=0.73, axles=[1.28, -1.38],
         belt=[(2.15, 0.72), (0.95, 0.90), (-1.62, 0.95), (-2.35, 0.93)],
         roof=[(0.95, 0.90), (0.33, 1.37), (-1.15, 1.36), (-1.62, 0.95)],
         pillars=[(-0.55, -0.64), (-1.06, -1.15)], doors=(0.86, -0.55), hatch_z=-1.62, shelf=True,
         seats=[(0.40, 0.40, -0.02), (-0.40, 0.40, -0.02), (0.40, 0.42, -0.92), (-0.40, 0.42, -0.92)],
         spec=dict(mass=1150, torque=1.1, rev=0.95, ratios=[3.45, 1.94, 1.29, 0.97, 0.80], reverse=3.17, final_drive=3.9, tire=0.30, drag=0.42,
                   drive="front", share=0.58, tank=60, color=0x2F4F8F, trunk=3, box=(1.9, 1.6))),
    dict(id="estate", build=car, name="Estate", name_ru="Универсал", tip="2.0 l · 130 PS · long roof, big boot", tip_ru="2,0 л · 130 л.с. · длинная крыша, большой багажник",
         W=0.86, sill=0.20, R=0.31, tw=0.20, track=0.74, axles=[1.32, -1.40],
         belt=[(2.20, 0.72), (1.00, 0.90), (-2.42, 0.95)],
         roof=[(1.00, 0.90), (0.38, 1.42), (-2.18, 1.40), (-2.42, 0.95)],
         pillars=[(-0.50, -0.59), (-1.38, -1.47), (-2.08, -2.18)], doors=(0.90, -0.50), hatch_z=-2.18, hatch_cap=True, hatch_sides=False, tail_part="hatch",
         seats=[(0.40, 0.41, 0.03), (-0.40, 0.41, 0.03), (0.40, 0.43, -0.90), (-0.40, 0.43, -0.90)], cab_wall=False,
         spec=dict(mass=1300, torque=1.2, rev=0.92, ratios=[3.45, 1.94, 1.29, 0.97, 0.80], reverse=3.17, final_drive=4.05, tire=0.30, drag=0.45,
                   drive="front", share=0.56, tank=65, color=0x2E6B3A, trunk=4, box=(1.9, 1.65))),
    dict(id="coupe", build=car, name="Coupé", name_ru="Купе", tip="3.0 l · 190 PS · rear-wheel drive, two seats", tip_ru="3,0 л · 190 л.с. · задний привод, два места",
         W=0.87, sill=0.17, R=0.32, tw=0.23, track=0.74, axles=[1.33, -1.25],
         belt=[(2.20, 0.66), (0.62, 0.84), (-1.45, 0.90), (-2.10, 0.86)],
         roof=[(0.62, 0.84), (-0.02, 1.24), (-0.62, 1.22), (-1.50, 0.90)], tumble=0.16,
         doors=(0.55, -0.60), hatch_z=-0.62, quarter_glass=True, hatch_sides=False, lamp_h=0.10, lamp_drop=0.16, tail_h=0.09,
         seats=[(0.40, 0.33, -0.38), (-0.40, 0.33, -0.38)],
         spec=dict(mass=1250, torque=1.75, rev=1.0, ratios=[3.36, 2.07, 1.40, 1.0, 0.80], reverse=3.3, final_drive=3.45, tire=0.31, drag=0.36,
                   drive="rear", share=0.50, tank=60, color=0xD8D8D2, trunk=2, box=(1.9, 1.45))),
    dict(id="pickup", build=car, name="Pickup", name_ru="Пикап", tip="2.4 l · 115 PS · rear-wheel drive, open load bed", tip_ru="2,4 л · 115 л.с. · задний привод, открытый кузов",
         W=0.86, sill=0.30, R=0.36, tw=0.22, track=0.73, axles=[1.50, -1.45], steel=True,
         belt=[(2.45, 0.92), (1.25, 1.08), (-2.45, 1.08)],
         roof=[(1.25, 1.08), (0.72, 1.62), (-0.08, 1.62), (-0.16, 1.08)], tumble=0.09,
         doors=(1.12, 0.02), bed=(-0.22, -2.45), bed_floor=0.66, hatch_cap=True, tail_part="hatch", bumper_mat="chrome",
         seats=[(0.40, 0.60, 0.32), (-0.40, 0.60, 0.32)],
         spec=dict(mass=1500, torque=1.4, rev=0.8, ratios=[3.9, 2.3, 1.45, 1.0, 0.80], reverse=3.7, final_drive=4.1, tire=0.35, drag=0.55,
                   drive="rear", share=0.46, tank=75, color=0xB5372B, trunk=4, offroad=0.25, box=(1.9, 1.9))),
    dict(id="crew_pickup", build=car, name="Crew-Cab 4x4", name_ru="Пикап 4x4 с двойной кабиной", tip="3.0 l diesel · 170 PS · four-wheel drive", tip_ru="3,0 л дизель · 170 л.с. · полный привод",
         W=0.93, sill=0.38, R=0.41, tw=0.27, track=0.78, axles=[1.75, -1.60], steel=True, bars=True,
         belt=[(2.72, 1.04), (1.50, 1.20), (-2.72, 1.20)],
         roof=[(1.50, 1.20), (1.00, 1.80), (-0.78, 1.80), (-0.88, 1.20)], tumble=0.10,
         pillars=[(0.18, 0.08)], doors=(1.38, 0.18), bed=(-0.95, -2.72), bed_floor=0.80, hatch_cap=True, tail_part="hatch", bumper_mat="black", bumper_h=0.2,
         seats=[(0.44, 0.72, 0.56), (-0.44, 0.72, 0.56), (0.44, 0.74, -0.34), (-0.44, 0.74, -0.34)],
         spec=dict(mass=2100, torque=2.6, rev=0.65, ratios=[4.2, 2.4, 1.5, 1.0, 0.78], reverse=3.9, final_drive=3.7, tire=0.39, drag=0.70,
                   drive="all", share=1.0, tank=80, color=0x30343A, trunk=4, offroad=0.55, box=(2.1, 2.1))),
    dict(id="box_truck", build=box_truck, name="Box Lorry", name_ru="Грузовик-фургон", tip="6 l diesel · 220 PS · 54-slot load box", tip_ru="6 л дизель · 220 л.с. · фургон на 54 ячейки",
         W=1.05, sill=0.52, R=0.44, tw=0.26, track=0.86, axles=[0.50, -3.35], steel=True, twin=True, bonnet=False,
         belt=[(1.32, 1.42), (-0.40, 1.42)], nose_lift=0.0, tail_lift=0.0, taper=0.06, taper_len=0.12,
         roof=[(1.30, 1.42), (1.08, 2.30), (-0.30, 2.30), (-0.38, 1.42)], tumble=0.05,
         doors=(1.02, 0.02), frame=1.0, tail=-4.95, box_w=1.14, box_top=3.15, lamp_drop=0.62, grille_y=(0.72, 1.18), steer_tilt=38.0,
         seats=[(0.52, 1.02, 0.25), (-0.52, 1.02, 0.25)], floor=0.62, mirror_h=0.26, mirror_w=0.14, bumper_y=0.0, bumper_h=0.22, bumper_mat="dark_steel",
         spec=dict(mass=5500, torque=4.2, rev=0.5, ratios=[6.0, 3.5, 2.1, 1.35, 1.0], reverse=5.6, final_drive=4.6, tire=0.42, drag=2.4,
                   drive="rear", share=0.62, tank=150, color=0xE8E6E0, trunk=6, steer=40, box=(2.5, 2.8), tough=2.2)),
    dict(id="dump_truck", build=dump_truck, name="Tipper Lorry", name_ru="Самосвал", tip="11 l diesel · 340 PS · three axles, tipping body", tip_ru="11 л дизель · 340 л.с. · три оси, опрокидывающийся кузов",
         W=1.12, sill=0.62, R=0.52, tw=0.30, track=0.92, axles=[1.50, -2.95, -4.15], steel=True, twin=True,
         belt=[(2.42, 1.42), (1.02, 1.62), (-0.62, 1.62)], tail_lift=0.0, taper=0.12,
         roof=[(1.02, 1.62), (0.72, 2.45), (-0.52, 2.45), (-0.60, 1.62)], tumble=0.06, bonnet_z=1.02,
         doors=(0.90, -0.18), frame=1.18, tail=-5.05, box_w=1.16, box_top=2.25, lamp_drop=0.42, lamp_h=0.16, grille_y=(0.86, 1.34), steer_tilt=34.0,
         seats=[(0.54, 1.20, 0.05), (-0.54, 1.20, 0.05)], floor=0.80, mirror_h=0.28, mirror_w=0.14, bumper_y=0.0, bumper_h=0.24, bumper_mat="dark_steel",
         spec=dict(mass=12000, torque=7.0, rev=0.42, ratios=[8.0, 4.6, 2.7, 1.6, 1.0], reverse=7.4, final_drive=5.3, tire=0.52, drag=3.2,
                   drive="rear", share=0.68, tank=300, color=0xE0A018, trunk=6, steer=38, box=(2.7, 3.0), tough=3.5, offroad=0.3, tool="tipper", rear_axle=-3.55)),
    dict(id="bulldozer", build=bulldozer, name="Bulldozer", name_ru="Бульдозер", tip="Crawler tractor · 200 PS · lower the blade to clear earth", tip_ru="Гусеничный трактор · 200 л.с. · опустите отвал, чтобы срезать грунт",
         W=1.25, sill=0.42, R=0.42, tw=0.52, track=0.98, axles=[1.30, -1.45], blade_w=1.62,
         seats=[(0.0, 1.50, -0.62)],
         spec=dict(mass=14000, torque=6.0, rev=0.38, ratios=[5.5, 4.0, 2.9, 2.1, 1.5], reverse=4.6, final_drive=22.0, tire=0.42, drag=4.0,
                   drive="all", share=1.0, tank=320, color=0xE2A413, trunk=1, box=(2.6, 3.0), tough=6.0, offroad=0.95, tool="blade", tracked=True,
                   nose=2.45, half_width=1.62)),
]


def bounds(names):
    pts = [p for n in names for quad in parts.get(n, []) for p in quad[0]]
    if not pts:
        return None
    a = np.array(pts)
    return a.min(0), a.max(0)


def finish_anchors(v):
    for pn in ("bonnet", "bumper_front", "bumper_rear", "door_l", "door_r", "hatch"):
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
    for pn, sx in (("door_l", 1), ("door_r", -1)):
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
    unscaled = {"steering_tilt", "dial_tilt", "wiper_tilt", "tool_rest", "tool_active"}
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


def spec_of(v, mesh, body):
    """What the entity needs to know of a vehicle, in world units."""
    s = dict(v["spec"])
    a = mesh["anchors"]
    seats = [[round(x * S, 3), round(c * S - 0.13, 3), round(z * S, 3)] for x, c, z in v["seats"]]
    nose = s.pop("nose", float(body[1][2])) * S
    tail = float(body[0][2]) * S
    half = s.pop("half_width", float(max(abs(body[0][0]), body[1][0]))) * S
    width, height = s.pop("box")
    roof = max(p[1] for p in v["roof"]) if v.get("roof") else 2.62
    rear = s.pop("rear_axle", v["axles"][1])
    return {
        "id": v["id"], "width": width, "height": height,
        "mass": s["mass"], "torque": s["torque"], "rev": s["rev"], "ratios": s["ratios"], "reverse": s["reverse"], "final_drive": s["final_drive"],
        "tire": s["tire"], "drag": s["drag"], "steer": s.get("steer", 36), "drive": s["drive"], "share": s["share"],
        "tank": s["tank"], "color": s["color"], "trunk_rows": s["trunk"], "tough": s.get("tough", 1.0), "offroad": s.get("offroad", 0.0),
        "tool": s.get("tool", "none"), "tracked": bool(s.get("tracked", False)),
        "front_axle": round(v["axles"][0] * S, 3), "rear_axle": round(rear * S, 3), "track": round(v["track"] * S, 3),
        "wheel_radius": round(v["R"] * S, 4), "seats": seats, "exhaust": a["exhaust"],
        "nose": round(nose, 3), "tail": round(tail, 3), "half_width": round(half, 3),
        "roll_pivot": round(roof * S * 0.52, 3), "headroom": round((roof - 0.05) * S, 3), "door_x": round(half + 0.75, 3),
    }


# ---------------------------------------------------------------- preview --
def _look(eye, target):
    f = np.array(target, float) - np.array(eye, float)
    f /= np.linalg.norm(f)
    r = np.cross(f, (0, 1, 0))
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return r, u, f


def _instances(mesh, steer=0.0, tool=None):
    """(part, 4x4 matrix) for a parked vehicle."""
    eye = np.eye(4)
    a = mesh["anchors"]
    inst = [(n, eye) for n in mesh["parts"] if n.endswith("_paint") and not n.startswith("tool")]
    inst += [(n, eye) for n in ("body", "bonnet", "bumper_front", "bumper_rear", "door_l", "door_r", "hatch", "mirror_l", "mirror_r", "exhaust") if n in mesh["parts"]]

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
        inst += [("tool", m), ("tool_paint", m)]
    if "steering" in mesh["parts"]:
        inst.append(("steering", T(*a["steering"]) @ RX(a["steering_tilt"])))
        for key, deg in (("speed", -135), ("rpm", -100), ("fuel", 10), ("temp", -20)):
            inst.append(("needle_" + key, T(*a["dial_" + key]) @ RX(a["dial_tilt"]) @ RZ(deg)))
        inst.append(("gear_lever", T(*a["gear_pivot"])))
        inst.append(("handbrake", T(*a["handbrake_pivot"]) @ RX(-12)))
        for k in ("clutch", "brake", "throttle"):
            inst.append(("pedal_" + k, T(*a["pedal_%s_pivot" % k])))
    if "wiper" in mesh["parts"]:
        for w in a["wipers"]:
            inst.append(("wiper", T(*w) @ RX(a["wiper_tilt"]) @ RZ(86)))
    inst += [(n, eye) for n in ("glass", "door_l_glass", "door_r_glass", "hatch_glass", "mirror_l_glass", "mirror_r_glass", "mirror_in_glass") if n in mesh["parts"]]
    return inst


def render(mesh, eye, target, tint, W=720, H=440, fov=32, bg=(150, 176, 204), tool=None, alpha_bg=False):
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
    for name, m in _instances(mesh, tool=tool):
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
                ok = inside & (z < sub_d - (0.0 if not glass else 0.0))
                if not ok.any():
                    continue
                uu = np.clip(((wa * vs[a, 3] + wb * vs[b, 3] + wc * vs[c, 3]) * ATLAS).astype(int), 0, ATLAS - 1)
                vv = np.clip(((wa * vs[a, 4] + wb * vs[b, 4] + wc * vs[c, 4]) * ATLAS).astype(int), 0, ATLAS - 1)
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
    L = (spec["nose"] - spec["tail"])
    mid = (spec["nose"] + spec["tail"]) / 2
    h = spec["height"]
    views = {
        "front": ((L * 0.75, h * 1.0 + 0.6, mid + L * 1.05), (0, h * 0.42, mid)),
        "rear": ((-L * 0.8, h * 1.1 + 0.8, mid - L * 1.0), (0, h * 0.42, mid)),
        "side": ((L * 1.55, h * 0.5, mid), (0, h * 0.45, mid)),
    }
    os.makedirs(OUT, exist_ok=True)
    for name, (eye, target) in views.items():
        tool = None if name != "rear" or "tool_active" not in mesh["anchors"] else mesh["anchors"]["tool_active"]
        render(mesh, eye, target, spec["color"], tool=tool).convert("RGB").save(os.path.join(OUT, "fleet_%s_%s.png" % (v["id"], name)))
    x, c, z = v["seats"][0]
    render(mesh, (x * S, (c + 0.72) * S, (z - 0.05) * S), (x * S * 0.6, (c + 0.55) * S, (z + 2.0) * S), spec["color"], fov=70).convert("RGB").save(
        os.path.join(OUT, "fleet_%s_cockpit.png" % v["id"]))


def icon(v, mesh, spec):
    L = spec["nose"] - spec["tail"]
    mid = (spec["nose"] + spec["tail"]) / 2
    h = spec["height"]
    img = render(mesh, (L * 1.5, h * 0.9 + L * 0.35, mid + L * 1.35), (0, h * 0.38, mid), spec["color"], W=384, H=384, fov=24 + 0.0, alpha_bg=True)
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
    tex.save(os.path.join(ASSETS, "textures/entity/fleet.png"))
    pnt.save(os.path.join(ASSETS, "textures/entity/fleet_paint.png"))
    specs = []
    for v in FLEET:
        parts.clear()
        ANCH.clear()
        HEIGHT[0] = max([p[1] for p in v.get("roof", [(0, 2.7)])]) + 0.05
        v["build"](v)
        body = finish_anchors(v)
        mesh = export(v)
        spec = spec_of(v, mesh, body)
        specs.append(spec)
        quads = sum(len(q) for q in parts.values())
        print("%-12s %5d quads  nose %.2f tail %.2f half %.2f" % (v["id"], quads, spec["nose"], spec["tail"], spec["half_width"]))
        if only and v["id"] not in only:
            continue
        write_item_files(v)
        icon(v, mesh, spec)
        if preview:
            previews(v, mesh, spec)
    write_lang()
    with open(os.path.join(DATA, "fleet.json"), "w") as f:
        json.dump({"vehicles": specs}, f, indent=1)
        f.write("\n")


if __name__ == "__main__":
    main()
