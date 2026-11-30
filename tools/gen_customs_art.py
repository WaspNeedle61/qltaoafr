"""Procedural art and block resources for the Golf Customs workshop.

Run from the repository root (needs pillow and numpy):
    python3 tools/gen_customs_art.py [backdrop icons ui workbench floor sign data]
With no arguments everything is regenerated. Output is deterministic (fixed seeds).
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ASSETS = "src/main/resources/assets/golfgti"
DATA = "src/main/resources/data/golfgti"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

ORANGE = (255, 138, 30)
CYAN = (32, 232, 240)
OFFWHITE = (242, 242, 242)
LANCZOS = Image.LANCZOS


# ---------------------------------------------------------------- helpers
def save(img, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


def font(size, bold=False):
    try:
        return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, int(size))
    except OSError:
        return ImageFont.load_default(size=int(size))


def lerp(a, b, t):
    return a + (b - a) * t


def fbm(h, w, seed, base=64, octaves=4):
    """Smooth value noise in 0..1, shape (h, w)."""
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    cell = base
    for _ in range(octaves):
        gh, gw = max(2, h // cell + 2), max(2, w // cell + 2)
        g = Image.fromarray(rng.random((gh, gw)).astype(np.float32), "F")
        out += amp * np.asarray(g.resize((w, h), Image.BICUBIC), np.float32)
        tot += amp
        amp *= 0.5
        cell = max(1, cell // 2)
    out /= tot
    return np.clip(out, 0, 1)


def tile_noise(size, sigma, seed):
    """Seamlessly tiling gaussian-smoothed noise, normalised to roughly -1..1."""
    rng = np.random.default_rng(seed)
    n = rng.random((size * 3, size * 3)).astype(np.float32)
    im = Image.fromarray((n * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(sigma))
    a = np.asarray(im, np.float32)[size:size * 2, size:size * 2]
    a = (a - a.mean()) / (a.std() + 1e-6)
    return np.clip(a / 2.5, -1, 1)


def to_img(arr, mode="RGB"):
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode)


def over(base, layer):
    """Alpha-composite an RGBA PIL layer onto a float RGB array in place."""
    a = np.asarray(layer, np.float32)
    al = a[..., 3:4] / 255.0
    base[:] = base * (1 - al) + a[..., :3] * al


def add_mask(base, mask, rgb, strength=1.0, blur=0):
    m = mask.filter(ImageFilter.GaussianBlur(blur)) if blur else mask
    h = np.asarray(m, np.float32)[..., None] / 255.0
    base += h * np.array(rgb, np.float32) * strength


def neon(base, mask, rgb, core_r=2, glow=(6, 18), gstr=(0.55, 0.35)):
    """Draw a neon tube from an L mask: additive halo, coloured tube, white-hot core."""
    c = np.array(rgb, np.float32)
    for r, s in zip(glow, gstr):
        h = np.asarray(mask.filter(ImageFilter.GaussianBlur(r)), np.float32)[..., None] / 255.0
        base += h * c * s
    m = np.asarray(mask.filter(ImageFilter.GaussianBlur(0.8)), np.float32)[..., None] / 255.0
    base[:] = base * (1 - m) + (c * 0.92 + 20) * m
    core = mask.filter(ImageFilter.MinFilter(2 * core_r + 1)).filter(ImageFilter.GaussianBlur(max(0.5, core_r * 0.6)))
    cm = np.asarray(core, np.float32)[..., None] / 255.0
    base[:] = base * (1 - cm) + (c * 0.45 + 255 * 0.55) * cm


def text_mask(size, parts, fnt, tracking, origin, cond=1.0):
    """Text per-character into an L mask. parts: [(text, key)] -> returns {key: mask}, width."""
    masks = {}
    x = origin[0]
    for text, key in parts:
        m = masks.setdefault(key, Image.new("L", size, 0))
        d = ImageDraw.Draw(m)
        for ch in text:
            d.text((x, origin[1]), ch, font=fnt, fill=255, anchor="ls", stroke_width=0)
            x += fnt.getlength(ch) * cond + tracking
    return masks, x - origin[0] - tracking


def hazard(w, h, period, c0, c1, phase=0):
    yy, xx = np.mgrid[0:h, 0:w]
    sel = ((xx + yy + phase) % period) < period / 2
    out = np.zeros((h, w, 4), np.uint8)
    out[sel] = (*c0, 255)
    out[~sel] = (*c1, 255)
    return Image.fromarray(out, "RGBA")


def grain(arr, amt, seed):
    rng = np.random.default_rng(seed)
    arr[..., :3] += rng.normal(0, amt, arr.shape[:2])[..., None]


def vgrad_arr(h, w, c0, c1):
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    return np.array(c0, np.float32) * (1 - t) + np.array(c1, np.float32) * t + np.zeros((h, w, 1), np.float32)


# ---------------------------------------------------------------- backdrop
def tool_mask(kind, S):
    """Horizontal tool silhouette, returns L mask. Lengths in final px scaled by S."""
    if kind == "spanner":
        m = Image.new("L", (int(62 * S), int(18 * S)), 0)
        d = ImageDraw.Draw(m)
        d.rounded_rectangle([10 * S, 6.5 * S, 50 * S, 11.5 * S], radius=2.5 * S, fill=255)
        d.ellipse([0, 1 * S, 14 * S, 17 * S], fill=255)
        d.polygon([(-1 * S, 6 * S), (8 * S, 8.5 * S), (-1 * S, 11 * S)], fill=0)
        d.ellipse([50 * S, 2 * S, 62 * S, 16 * S], fill=255)
        d.ellipse([55 * S, 6.5 * S, 59 * S, 11.5 * S], fill=0)
        return m
    if kind == "hammer":
        m = Image.new("L", (int(60 * S), int(20 * S)), 0)
        d = ImageDraw.Draw(m)
        d.rounded_rectangle([0, 7.5 * S, 46 * S, 12.5 * S], radius=2 * S, fill=255)
        d.rounded_rectangle([42 * S, 1 * S, 56 * S, 19 * S], radius=1.5 * S, fill=255)
        d.polygon([(55 * S, 4 * S), (60 * S, 8 * S), (60 * S, 12 * S), (55 * S, 16 * S)], fill=255)
        return m
    if kind == "screwdriver":
        m = Image.new("L", (int(56 * S), int(14 * S)), 0)
        d = ImageDraw.Draw(m)
        d.rounded_rectangle([0, 1 * S, 20 * S, 13 * S], radius=5 * S, fill=255)
        d.rectangle([20 * S, 5.5 * S, 52 * S, 8.5 * S], fill=255)
        d.polygon([(52 * S, 5 * S), (56 * S, 5.5 * S), (56 * S, 8.5 * S), (52 * S, 9 * S)], fill=255)
        return m
    if kind == "pliers":
        m = Image.new("L", (int(54 * S), int(20 * S)), 0)
        d = ImageDraw.Draw(m)
        d.polygon([(0, 2 * S), (24 * S, 8 * S), (24 * S, 12 * S), (0, 7 * S)], fill=255)
        d.polygon([(0, 18 * S), (24 * S, 12 * S), (24 * S, 8 * S), (0, 13 * S)], fill=255)
        d.ellipse([20 * S, 6 * S, 28 * S, 14 * S], fill=255)
        d.polygon([(26 * S, 7 * S), (52 * S, 8.5 * S), (52 * S, 11.5 * S), (26 * S, 13 * S)], fill=255)
        return m
    raise ValueError(kind)


def backdrop():
    K = 2
    W, H, HZ = 960 * K, 540 * K, 324 * K
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    img = np.zeros((H, W, 3), np.float32)

    # ---- back wall: dark blockwork
    t = np.clip(yy / HZ, 0, 1)[..., None]
    wallc = np.array((24, 26, 32), np.float32) * (1 - t) + np.array((42, 45, 53), np.float32) * t
    bh, bw = 14 * K, 46 * K
    row = (yy // bh).astype(np.int64)
    xs = xx + (row % 2) * (bw // 2)
    col = (xs // bw).astype(np.int64)
    my, mx = yy % bh, xs % bw
    hsh = (((row * 73856093) ^ (col * 19349663) ^ 0x5bd1) & 0xffff) / 65535.0
    vary = (0.86 + 0.26 * hsh)[..., None]
    detail = fbm(H, W, 3, 24, 3)[..., None]
    brick = wallc * vary * (0.92 + 0.16 * detail)
    bevel = ((my >= 3) & (my < 6))[..., None]
    brick = brick * np.where(bevel, 1.18, 1.0)
    joint = ((my < 3) | (mx < 3))[..., None]
    brick = np.where(joint, wallc * 0.42, brick)
    img[:HZ] = brick[:HZ]

    # wainscot: dark beadboard with orange stripe
    ws = 252 * K
    pan = vgrad_arr(HZ - ws, W, (36, 38, 45), (24, 25, 30))
    groove = ((xx[ws:HZ] % (14 * K)) < 2)[..., None]
    img[ws:HZ] = np.where(groove, pan * 0.55, pan * (0.96 + 0.08 * fbm(HZ - ws, W, 5, 40, 2)[..., None]))
    img[ws - 3 * K:ws + 1 * K] = (84, 88, 98)  # top rail
    img[ws + 1 * K:ws + 3 * K] = (22, 23, 27)
    img[ws + 8 * K:ws + 15 * K] = vgrad_arr(7 * K, W, (236, 134, 30), (196, 96, 16))
    img[ws + 8 * K:ws + 9 * K] = (255, 190, 100)
    img[HZ - 6 * K:HZ] = vgrad_arr(6 * K, W, (16, 17, 20), (10, 10, 12))  # skirting
    img[HZ - 6 * K:HZ - 5 * K] = (66, 70, 80)

    # ---- wall objects (RGBA layers)
    L = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(L)

    def shadow_of(mask_layer, off, blur, opacity):
        a = mask_layer.split()[3].filter(ImageFilter.GaussianBlur(blur * K))
        a = ImageChops.offset(a, int(off[0] * K), int(off[1] * K)).point(lambda v: int(v * opacity))
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sh.putalpha(a)
        over(img, sh)

    # roller shutter
    x0, x1, y0, y1 = 310, 516, 72, 256
    sx0, sx1, sy0, sy1 = x0 - 10, x1 + 10, 56, 268
    d.rectangle([sx0 * K, sy0 * K, sx1 * K, sy1 * K], fill=(8, 9, 11, 255))
    slat = 7
    n = (y1 - y0) // slat
    for i in range(n):
        ya = (y0 + i * slat) * K
        dark = 0.70 + 0.30 * (i / n)
        for j in range(slat * K):
            f = j / (slat * K)
            c = [lerp(120, 50, f ** 0.7) * dark, lerp(126, 54, f ** 0.7) * dark, lerp(136, 62, f ** 0.7) * dark]
            d.line([(x0 * K, ya + j), (x1 * K, ya + j)], fill=tuple(int(v) for v in c) + (255,))
        d.line([(x0 * K, ya + slat * K - 1), (x1 * K, ya + slat * K - 1)], fill=(14, 15, 18, 255))
    for xr in range(x0 + 14, x1, 26):
        d.line([(xr * K, y0 * K), (xr * K, y1 * K)], fill=(0, 0, 0, 40), width=2)
    # frame
    for (a, b) in ((sx0, x0), (x1, sx1)):
        for k in range(a * K, b * K):
            f = (k - a * K) / ((b - a) * K)
            v = int(lerp(110, 52, f)) if a == sx0 else int(lerp(52, 110, f))
            d.line([(k, sy0 * K), (k, sy1 * K)], fill=(v, v + 4, v + 12, 255))
    for j in range((sy1 - sy0) * K):
        pass
    top = vgrad_arr(22 * K, (sx1 - sx0) * K, (126, 132, 142), (56, 60, 68))
    L.paste(to_img(top), (sx0 * K, sy0 * K))
    d.line([(sx0 * K, (sy0 + 22) * K), (sx1 * K, (sy0 + 22) * K)], fill=(10, 10, 12, 255), width=3)
    # bottom bar with hazard stripe
    bar = hazard((sx1 - sx0 - 20) * K, 12 * K, 22 * K, (212, 168, 22), (20, 20, 20))
    bar_a = np.asarray(bar, np.float32)
    bar_a[..., :3] *= vgrad_arr(12 * K, 1, (1.0,) * 3, (0.55,) * 3)
    L.paste(to_img(bar_a, "RGBA"), ((sx0 + 10) * K, (y1 + 2) * K))
    d.rectangle([(sx0 + 10) * K, (y1 + 2) * K, (sx1 - 10) * K, (y1 + 3) * K], fill=(255, 226, 120, 120))
    d.rounded_rectangle([(x0 + 88) * K, (y1 - 14) * K, (x0 + 118) * K, (y1 - 6) * K], radius=3 * K, fill=(44, 46, 52, 255), outline=(150, 154, 162, 255))
    d.rectangle([sx0 * K, (sy1) * K, sx1 * K, (sy1 + 2) * K], fill=(12, 12, 14, 255))
    shadow_of(L, (3, 5), 5, 0.6)
    over(img, L)

    # pegboard with tools
    L = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(L)
    px0, py0, px1, py1 = 756, 108, 934, 226
    pb = vgrad_arr((py1 - py0) * K, (px1 - px0) * K, (66, 70, 78), (52, 56, 63))
    L.paste(to_img(pb), (px0 * K, py0 * K))
    for gx in range(px0 + 8, px1 - 4, 10):
        for gy in range(py0 + 8, py1 - 4, 10):
            d.ellipse([gx * K - 2, gy * K - 2, gx * K + 2, gy * K + 2], fill=(24, 26, 30, 255))
    d.rectangle([px0 * K, py0 * K, px1 * K, (py0 + 2) * K], fill=(110, 114, 124, 255))
    d.rectangle([px0 * K, (py1 - 2) * K, px1 * K, py1 * K], fill=(26, 27, 31, 255))
    d.rectangle([px0 * K, py0 * K, (px0 + 2) * K, py1 * K], fill=(100, 104, 114, 255))
    d.rectangle([(px1 - 2) * K, py0 * K, px1 * K, py1 * K], fill=(26, 27, 31, 255))
    over(img, L)
    tools = [("spanner", 770, 128, -4, (112, 118, 128)), ("spanner", 772, 152, 3, (104, 110, 120)),
             ("hammer", 860, 134, -90 + 8, (118, 122, 132)), ("screwdriver", 782, 182, 0, (226, 120, 24)),
             ("screwdriver", 782, 200, 0, (200, 40, 40)), ("pliers", 862, 190, 0, (190, 196, 204)),
             ("spanner", 872, 120, 0, (112, 118, 128))]
    sh_total = Image.new("L", (W, H), 0)
    tl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for kind, tx, ty, ang, col in tools:
        if kind == "spanner" and tx == 872:
            continue
        m = tool_mask(kind, K)
        if ang:
            m = m.rotate(ang, expand=True, resample=Image.BICUBIC)
        sh_total.paste(255, (int(tx * K), int(ty * K)), m)
        lit = Image.new("RGBA", m.size, col + (255,))
        shade = np.asarray(lit, np.float32)
        shade[..., :3] *= vgrad_arr(m.size[1], m.size[0], (1.15,) * 3, (0.55,) * 3)
        lit = to_img(shade, "RGBA")
        lit.putalpha(m)
        tl.alpha_composite(lit, (int(tx * K), int(ty * K)))
        if kind == "screwdriver":  # steel shaft
            sh = Image.new("RGBA", (int(36 * K), int(3 * K)), (150, 156, 166, 255))
            tl.alpha_composite(sh, (int(tx * K + 20 * K), int(ty * K + 5.5 * K)))
    shl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shl.putalpha(ImageChops.offset(sh_total.filter(ImageFilter.GaussianBlur(2 * K)), 3 * K, 4 * K).point(lambda v: int(v * 0.75)))
    over(img, shl)
    over(img, tl)

    # shelf with tyres and oil cans
    L = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(L)
    shy = 286
    for bx in (772, 904):
        d.polygon([(bx * K, shy * K), ((bx + 6) * K, shy * K), (bx * K, (shy + 16) * K)], fill=(30, 32, 36, 255))
    for i, (ty0, tw) in enumerate(((270, 84), (256, 80), (242, 76))):
        ox = 766 + (i % 2) * 4
        tire = vgrad_arr(14 * K, tw * K, (46, 46, 52), (14, 14, 16))
        m = Image.new("L", (tw * K, 14 * K), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, tw * K - 1, 14 * K - 1], radius=6 * K, fill=255)
        t_img = to_img(tire, "RGB").convert("RGBA")
        t_img.putalpha(m)
        L.alpha_composite(t_img, (ox * K, ty0 * K))
        dd = ImageDraw.Draw(L)
        for tx in range(ox + 8, ox + tw - 6, 7):
            dd.line([(tx * K, (ty0 + 3) * K), ((tx + 3) * K, (ty0 + 11) * K)], fill=(8, 8, 9, 200), width=K)
        dd.line([(ox * K + 8 * K, (ty0 + 1) * K), ((ox + tw - 8) * K, (ty0 + 1) * K)], fill=(110, 112, 122, 160), width=K)
    d = ImageDraw.Draw(L)
    d.rectangle([760 * K, shy * K, 940 * K, (shy + 5) * K], fill=(92, 78, 62, 255))
    d.rectangle([760 * K, shy * K, 940 * K, (shy + 1) * K], fill=(150, 132, 108, 255))
    d.rectangle([760 * K, (shy + 5) * K, 940 * K, (shy + 7) * K], fill=(14, 14, 16, 255))
    for cx, hgt, lab in ((880, 28, (236, 124, 24)), (900, 22, (60, 140, 200)), (920, 26, (236, 124, 24))):
        cw = 16
        cyl = np.zeros((hgt * K, cw * K, 3), np.float32)
        u = np.linspace(-1, 1, cw * K)[None, :, None]
        shade = 0.45 + 0.75 * np.clip(1 - (u + 0.35) ** 2, 0, 1)
        cyl[:] = np.array((88, 92, 100), np.float32) * shade
        cyl[int(hgt * K * 0.35):int(hgt * K * 0.8)] = np.array(lab, np.float32) * shade
        cimg = to_img(cyl).convert("RGBA")
        L.alpha_composite(cimg, (int((cx - cw / 2) * K), int((shy - hgt) * K)))
        d.ellipse([(cx - cw / 2) * K, (shy - hgt - 2) * K, (cx + cw / 2) * K, (shy - hgt + 2) * K], fill=(150, 154, 164, 255))
        d.rectangle([(cx - 2) * K, (shy - hgt - 5) * K, (cx + 2) * K, (shy - hgt) * K], fill=(30, 30, 34, 255))
        d.line([((cx - 5) * K, int((shy - hgt * 0.55) * K)), ((cx + 5) * K, int((shy - hgt * 0.55) * K))], fill=(255, 255, 255, 120), width=K)
    shadow_of(L, (3, 4), 3, 0.7)
    over(img, L)

    # ---- floor
    FH = H - HZ
    s = ((yy[HZ:] - HZ) / (216 * K))[..., None]
    floor = np.array((20, 22, 27), np.float32) * (1 - np.clip(s, 0, 1) * 0.6) + np.array((24, 26, 31), np.float32) * 0
    floor = floor + 0.0
    floor = floor * (0.9 + 0.2 * fbm(FH, W, 9, 60, 3)[..., None])
    # reflection of wall
    wall_rows = np.arange(HZ, H)
    src = np.clip(HZ - (wall_rows - HZ) - 1, 0, HZ - 1)
    refl = img[src].copy()
    rim = to_img(refl).filter(ImageFilter.GaussianBlur(3 * K))
    refl = np.asarray(rim, np.float32)
    fade = np.clip(1 - s * 0.85, 0, 1)
    floor = floor + refl * 0.30 * fade
    img[HZ:] = floor

    VP = (W / 2, HZ)
    lines_dark = Image.new("L", (W, H), 0)
    lines_lite = Image.new("L", (W, H), 0)
    dd, dl = ImageDraw.Draw(lines_dark), ImageDraw.Draw(lines_lite)
    for k in range(-16, 17):
        xb = W / 2 + k * 210 * K / 2 * 1.0
        # thickness grows toward the viewer; draw as thin tapered quad
        dd.polygon([VP, (xb - 3 * K, H), (xb + 3 * K, H)], fill=255)
        dl.polygon([VP, (xb + 3 * K, H), (xb + 6 * K, H)], fill=255)
    for j in range(0, 14):
        sv = 1.0 / (1 + 0.42 * j)
        y = HZ + FH * sv
        th = max(1.0, 5 * sv * K / 2)
        dd.rectangle([0, y - th / 2, W, y + th / 2], fill=255)
        dl.rectangle([0, y + th / 2, W, y + th / 2 + max(1, th / 2)], fill=255)
    fmask = np.zeros((H, W), np.float32)
    fmask[HZ:] = 1
    dark = np.asarray(lines_dark.filter(ImageFilter.GaussianBlur(0.7)), np.float32) / 255 * fmask
    lite = np.asarray(lines_lite.filter(ImageFilter.GaussianBlur(0.7)), np.float32) / 255 * fmask
    fade_h = np.clip((yy - HZ) / (30 * K), 0, 1)
    img[:] = img * (1 - 0.65 * dark[..., None] * fade_h[..., None]) + lite[..., None] * 14 * fade_h[..., None]

    # parking bay (perspective): P(X, s) -> screen
    def P(X, sv):
        return (W / 2 + X * sv * K, HZ + 216 * K * sv)

    bay = Image.new("L", (W, H), 0)
    bd = ImageDraw.Draw(bay)
    cxw, half = 325, 420
    s_far, s_near = 0.24, 0.62
    for sx in (-1, 1):
        Xa = cxw + sx * half
        bd.polygon([P(Xa - 3.5, s_far), P(Xa + 3.5, s_far), P(Xa + 3.5, s_near), P(Xa - 3.5, s_near)], fill=255)
    for sv, th in ((s_far, 0.012), (s_near, 0.022)):
        bd.polygon([P(cxw - half - 3.5, sv - th), P(cxw + half + 3.5, sv - th), P(cxw + half + 3.5, sv + th), P(cxw - half - 3.5, sv + th)], fill=255)
    bm = np.asarray(bay.filter(ImageFilter.GaussianBlur(0.8)), np.float32) / 255
    scuff = fbm(H, W, 21, 14, 3)
    bm *= np.clip((scuff - 0.28) * 3.2, 0.25, 1) * fmask
    ycol = np.array((222, 176, 28), np.float32)
    img[:] = img * (1 - 0.82 * bm[..., None]) + ycol * 0.82 * bm[..., None] * (0.55 + 0.45 * (yy / H)[..., None])
    # painted line sheen
    # oil stains
    for (ox, oy, rx, ry, sd) in ((372, 476, 46, 12, 31), (770, 446, 36, 8, 32), (452, 410, 22, 5, 33)):
        st = Image.new("L", (W, H), 0)
        ImageDraw.Draw(st).ellipse([(ox - rx) * K, (oy - ry) * K, (ox + rx) * K, (oy + ry) * K], fill=255)
        st = st.filter(ImageFilter.GaussianBlur(5 * K))
        n_ = fbm(H, W, sd, 20, 3)
        sm = np.clip((np.asarray(st, np.float32) / 255 - 0.25 + (n_ - 0.5) * 0.5) * 3, 0, 1)
        img[:] = img * (1 - 0.6 * sm[..., None]) + np.array((54, 40, 70), np.float32) * 0.18 * (sm[..., None] ** 2)

    # soft light pool where the car stands
    pool = Image.new("L", (W, H), 0)
    ImageDraw.Draw(pool).ellipse([(595 - 250) * K, (404 - 62) * K, (595 + 250) * K, (404 + 62) * K], fill=255)
    add_mask(img, pool, (255, 232, 196), 0.17, 40 * K / 2)
    pool2 = Image.new("L", (W, H), 0)
    ImageDraw.Draw(pool2).ellipse([(595 - 120) * K, (404 - 26) * K, (595 + 120) * K, (404 + 26) * K], fill=255)
    add_mask(img, pool2, (255, 240, 220), 0.10, 16 * K / 2)

    # light streak reflections of strip lights + neon on the floor
    for cx, col, st_, w_ in ((400, (255, 244, 226), 0.16, 90), (740, (255, 244, 226), 0.16, 90), (640, ORANGE, 0.10, 70), (800, CYAN, 0.09, 70)):
        sm_ = Image.new("L", (W, H), 0)
        ImageDraw.Draw(sm_).rectangle([(cx - w_ / 2) * K, (HZ + 4 * K), (cx + w_ / 2) * K, H], fill=255)
        sm_ = sm_.filter(ImageFilter.GaussianBlur(14 * K))
        sm_a = np.asarray(sm_, np.float32)[..., None] / 255 * fmask[..., None] * np.clip(1 - (yy[..., None] - HZ) / (FH * 1.5), 0, 1)
        img[:] += sm_a * np.array(col, np.float32) * st_

    # ---- ceiling strip lights + cones
    for lx0, lx1 in ((290, 520), (640, 870)):
        cone = Image.new("L", (W, H), 0)
        ImageDraw.Draw(cone).polygon([(lx0 * K, 16 * K), (lx1 * K, 16 * K), ((lx1 + 70) * K, HZ), ((lx0 - 70) * K, HZ)], fill=255)
        cone = cone.filter(ImageFilter.GaussianBlur(26 * K / 2))
        ca = np.asarray(cone, np.float32)[..., None] / 255
        ca = ca * np.clip(1 - (yy[..., None] / HZ) * 0.8, 0.0, 1)
        img[:HZ] += (ca * np.array((255, 238, 210), np.float32) * 0.20)[:HZ]
        L = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(L)
        d.rounded_rectangle([lx0 * K, 4 * K, lx1 * K, 16 * K], radius=3 * K, fill=(36, 38, 44, 255), outline=(90, 94, 104, 255))
        d.rounded_rectangle([(lx0 + 5) * K, 9 * K, (lx1 - 5) * K, 14 * K], radius=2 * K, fill=(255, 250, 238, 255))
        over(img, L)
        tube = Image.new("L", (W, H), 0)
        ImageDraw.Draw(tube).rectangle([(lx0 + 5) * K, 9 * K, (lx1 - 5) * K, 14 * K], fill=255)
        add_mask(img, tube, (255, 240, 215), 0.7, 5 * K)
        add_mask(img, tube, (255, 240, 215), 0.35, 16 * K)

    # ---- neon sign
    fnt = font(38 * K, True)
    tr = 4 * K
    pre = text_mask((W, H), [("GOLF", "o"), (" ", "o"), ("CUSTOMS", "c")], fnt, tr, (0, 0))
    total_w = pre[1]
    bx0, by0, bx1, by1 = 730 - total_w / K / 2 - 22, 28, 730 + total_w / K / 2 + 22, 98
    L = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(L)
    d.rounded_rectangle([bx0 * K, by0 * K, bx1 * K, by1 * K], radius=8 * K, fill=(12, 13, 17, 255), outline=(78, 82, 92, 255), width=2 * K)
    d.rounded_rectangle([(bx0 + 4) * K, (by0 + 4) * K, (bx1 - 4) * K, (by1 - 4) * K], radius=6 * K, outline=(30, 32, 38, 255), width=K)
    for (sx_, sy_) in ((bx0 + 9, by0 + 9), (bx1 - 9, by0 + 9), (bx0 + 9, by1 - 9), (bx1 - 9, by1 - 9)):
        d.ellipse([(sx_ - 2) * K, (sy_ - 2) * K, (sx_ + 2) * K, (sy_ + 2) * K], fill=(110, 114, 124, 255))
    shadow_of(L, (3, 5), 6, 0.7)
    over(img, L)
    tx0 = 730 * K - total_w / 2
    masks, _ = text_mask((W, H), [("GOLF", "o"), (" ", "o"), ("CUSTOMS", "c")], fnt, tr, (tx0, 76 * K))
    # glow spilling on the wall first, tubes on top
    for key, col in (("o", ORANGE), ("c", CYAN)):
        m = masks[key]
        add_mask(img, m, col, 0.9, 30 * K)
        add_mask(img, m, col, 0.6, 12 * K)
        add_mask(img, m, col, 0.35, 5 * K)
    # underline tube accents
    acc = Image.new("L", (W, H), 0)
    ImageDraw.Draw(acc).line([((bx0 + 14) * K, (by0 + 11) * K), ((bx1 - 14) * K, (by0 + 11) * K)], fill=255, width=2 * K)
    for key, col in (("o", ORANGE), ("c", CYAN)):
        m = masks[key]
        neon(img, m, col, core_r=3, glow=(4 * K, 10 * K), gstr=(0.5, 0.3))
    neon(img, acc, ORANGE, core_r=1, glow=(3 * K, 8 * K), gstr=(0.4, 0.2))
    # pseudo wall wash from the sign
    wash = Image.new("L", (W, H), 0)
    ImageDraw.Draw(wash).rounded_rectangle([(bx0 - 30) * K, (by0 - 10) * K, (bx1 + 30) * K, (by1 + 80) * K], radius=40 * K, fill=255)
    wm = np.asarray(wash.filter(ImageFilter.GaussianBlur(40 * K)), np.float32)[..., None] / 255
    img[:HZ] += (wm * np.array((255, 150, 80), np.float32) * 0.09)[:HZ]

    # ---- finishing: downsample, vignette, grain
    out = np.clip(img, 0, 255)
    im = to_img(out).resize((960, 540), LANCZOS)
    a = np.asarray(im, np.float32)
    yy2, xx2 = np.mgrid[0:540, 0:960].astype(np.float32)
    r = np.sqrt(((xx2 - 480) / 480) ** 2 + ((yy2 - 290) / 300) ** 2)
    vig = 1 - 0.55 * np.clip(r - 0.35, 0, 1) ** 1.6
    a *= vig[..., None]
    a *= 0.92
    grain(a, 2.6, 77)
    save(to_img(a), "%s/textures/gui/customs_bg.png" % ASSETS)


# ---------------------------------------------------------------- icons
class Cell:
    K = 8
    N = 32 * 8

    def __init__(self):
        self.im = Image.new("RGBA", (self.N, self.N), (0, 0, 0, 0))

    def _put(self, fn, color, grad=True):
        N, K = self.N, self.K
        m = Image.new("L", (N, N), 0)
        fn(ImageDraw.Draw(m), K)
        bb = m.getbbox()
        if not bb:
            return
        col = np.zeros((N, N, 4), np.float32)
        col[..., :3] = color[:3]
        if grad:
            f = np.clip((np.arange(N) - bb[1]) / max(1, bb[3] - bb[1]), 0, 1)
            mult = 1.05 - 0.2 * f
            col[..., :3] *= mult[:, None, None]
        col[..., 3] = 255
        layer = to_img(col, "RGBA")
        layer.putalpha(m)
        self.im.alpha_composite(layer)

    def poly(self, pts, color, grad=True):
        self._put(lambda d, K: d.polygon([(x * K, y * K) for x, y in pts], fill=255), color, grad)

    def rrect(self, x0, y0, x1, y1, r, color, grad=True):
        self._put(lambda d, K: d.rounded_rectangle([x0 * K, y0 * K, x1 * K, y1 * K], radius=r * K, fill=255), color, grad)

    def ell(self, cx, cy, rx, ry, color, grad=True):
        self._put(lambda d, K: d.ellipse([(cx - rx) * K, (cy - ry) * K, (cx + rx) * K, (cy + ry) * K], fill=255), color, grad)

    def line(self, pts, w, color, grad=True):
        def fn(d, K):
            d.line([(x * K, y * K) for x, y in pts], fill=255, width=int(w * K), joint="curve")
            for x, y in (pts[0], pts[-1]):
                d.ellipse([(x - w / 2) * K, (y - w / 2) * K, (x + w / 2) * K, (y + w / 2) * K], fill=255)
        self._put(fn, color, grad)

    def arc(self, cx, cy, r, a0, a1, w, color, grad=True):
        def fn(d, K):
            d.arc([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], a0, a1, fill=255, width=int(w * K))
            for a in (a0, a1):
                x, y = cx + (r - w / 2) * math.cos(math.radians(a)), cy + (r - w / 2) * math.sin(math.radians(a))
                d.ellipse([(x - w / 2) * K, (y - w / 2) * K, (x + w / 2) * K, (y + w / 2) * K], fill=255)
        self._put(fn, color, grad)

    def ring(self, cx, cy, ro, ri, color, grad=True):
        def fn(d, K):
            d.ellipse([(cx - ro) * K, (cy - ro) * K, (cx + ro) * K, (cy + ro) * K], fill=255)
            d.ellipse([(cx - ri) * K, (cy - ri) * K, (cx + ri) * K, (cy + ri) * K], fill=0)
        self._put(fn, color, grad)

    def finish(self):
        K = self.K
        a = self.im.split()[3]
        dil = a.filter(ImageFilter.MaxFilter(2 * K + 1)).filter(ImageFilter.GaussianBlur(K * 0.35)).point(lambda v: min(255, v * 3))
        out = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        sh = ImageChops.offset(dil, 0, K).filter(ImageFilter.GaussianBlur(K * 0.9)).point(lambda v: int(v * 0.55))
        shl = Image.new("RGBA", self.im.size, (0, 0, 0, 255))
        shl.putalpha(sh)
        out.alpha_composite(shl)
        ol = Image.new("RGBA", self.im.size, (18, 19, 23, 255))
        ol.putalpha(dil)
        out.alpha_composite(ol)
        out.alpha_composite(self.im)
        return out.resize((32, 32), LANCZOS)


W_, O_, D_ = OFFWHITE, ORANGE, (34, 36, 42)
O2 = (255, 170, 70)


def spokes(c, cx, cy, r_in, r_out, n, w, color, rot=-90):
    for i in range(n):
        a = math.radians(rot + 360 * i / n)
        c.line([(cx + r_in * math.cos(a), cy + r_in * math.sin(a)), (cx + r_out * math.cos(a), cy + r_out * math.sin(a))], w, color)


def ic_paint(c):
    c.ell(13, 28, 7, 1.6, D_, False)
    c.rrect(8, 12, 19, 28, 2.5, W_)
    c.rrect(8, 17.5, 19, 23, 0, O_)
    c.poly([(9, 12), (18, 12), (16.5, 9), (10.5, 9)], O2)
    c.rrect(11.5, 5, 15.5, 9, 1, W_)
    c.rrect(9.5, 6.5, 12, 8.2, 0.5, D_, False)
    for (x, y, r) in ((5.5, 6, 1.4), (3.5, 9, 1.0), (6, 10, 1.1), (4, 12.5, 0.9), (7.5, 7.7, 0.8)):
        c.ell(x, y, r, r, O_)
    c.ell(24, 20, 2.8, 2.8, O_)
    c.poly([(24, 13.5), (26.6, 18.5), (21.4, 18.5)], O_)
    c.ell(23.2, 20.6, 0.8, 0.8, O2, False)


def sparkle(c, cx, cy, r, color):
    k = r * 0.28
    c.poly([(cx, cy - r), (cx + k, cy - k), (cx + r, cy), (cx + k, cy + k), (cx, cy + r), (cx - k, cy + k), (cx - r, cy), (cx - k, cy - k)], color)


def ic_finish(c):
    c.rrect(3.5, 7.5, 25.5, 27, 3, W_)
    c.rrect(5.5, 9.5, 23.5, 25, 2, O_)
    c.poly([(5.5, 20), (14, 9.5), (23.5, 9.5), (23.5, 13), (12, 25), (5.5, 25)], (255, 160, 70), False)
    c.poly([(8, 25), (20, 9.5), (22, 9.5), (10, 25)], (255, 214, 160), False)
    sparkle(c, 22.5, 9.5, 7, W_)
    sparkle(c, 8, 5.5, 3.2, W_)


def ic_livery(c):
    c.rrect(8, 3.5, 24, 28.5, 5, W_)
    c.poly([(10.5, 9), (21.5, 9), (20.5, 13), (11.5, 13)], D_, False)
    c.poly([(11, 21.5), (21, 21.5), (22, 25), (10, 25)], D_, False)
    c.rrect(5.2, 11, 8, 15, 1, W_)
    c.rrect(24, 11, 26.8, 15, 1, W_)
    c.rrect(12.6, 4.5, 15, 27.5, 0, O_, False)
    c.rrect(17, 4.5, 19.4, 27.5, 0, O_, False)
    c.poly([(10.5, 9), (21.5, 9), (20.5, 13), (11.5, 13)], D_, False)
    c.poly([(11, 21.5), (21, 21.5), (22, 25), (10, 25)], D_, False)


def ic_front_bumper(c):
    c.rrect(3, 9, 29, 25, 4, W_)
    c.rrect(9, 13, 23, 19, 1.5, D_, False)
    for x in (12, 15, 18, 21):
        c.line([(x, 13.5), (x, 18.5)], 0.8, (90, 92, 100), False)
    c.ell(6.5, 17.5, 2.4, 2.4, O_)
    c.ell(25.5, 17.5, 2.4, 2.4, O_)
    c.rrect(5, 21.6, 27, 23.4, 0.8, O_, False)
    c.poly([(5, 9), (27, 9), (24, 6.5), (8, 6.5)], W_)


def ic_rear_bumper(c):
    c.rrect(3, 9, 29, 25, 4, W_)
    c.rrect(3.6, 10, 11, 15, 1.5, O_)
    c.rrect(21, 10, 28.4, 15, 1.5, O_)
    c.rrect(11.5, 14, 20.5, 19.5, 1, D_, False)
    c.rrect(12.5, 15, 19.5, 18.5, 0.5, (210, 212, 216), False)
    c.rrect(5, 21.6, 27, 23.4, 0.8, D_, False)
    c.ell(8.5, 21.5, 1.8, 1.0, D_, False)
    c.ell(23.5, 21.5, 1.8, 1.0, D_, False)
    c.poly([(5, 9), (27, 9), (25, 6.5), (7, 6.5)], W_)


def ic_skirts(c):
    c.poly([(2.5, 21), (3, 16), (9, 14.5), (12, 9.5), (21.5, 9.5), (25, 14), (29.5, 16), (29.5, 21)], W_)
    c.poly([(12.5, 11.5), (16, 11.5), (16, 14), (10.5, 14)], D_, False)
    c.poly([(17.2, 11.5), (20.8, 11.5), (23, 14), (17.2, 14)], D_, False)
    c.rrect(10, 18.2, 22.5, 22.2, 1.2, O_)
    c.ell(8, 21.5, 4.2, 4.2, D_, False)
    c.ell(24.5, 21.5, 4.2, 4.2, D_, False)
    c.ell(8, 21.5, 2.2, 2.2, W_)
    c.ell(24.5, 21.5, 2.2, 2.2, W_)
    c.line([(9.5, 25.8), (23, 25.8)], 1.0, O2, False)


def ic_spoiler(c):
    c.rrect(8.6, 10, 11.4, 22, 0.6, W_)
    c.rrect(20.6, 10, 22.4, 22, 0.6, W_)
    c.poly([(3, 24), (5, 20), (27, 20), (29, 24)], W_)
    c.rrect(3, 23, 29, 26, 1.2, (170, 172, 180))
    c.poly([(2.5, 6.5), (29.5, 6.5), (27, 11.5), (5, 11.5)], O_)
    c.rrect(2, 4.5, 4.5, 13.5, 0.8, W_)
    c.rrect(27.5, 4.5, 30, 13.5, 0.8, W_)
    c.line([(7, 8.2), (26, 8.2)], 0.9, (255, 214, 160), False)


def ic_bonnet(c):
    c.poly([(9, 5), (23, 5), (29.5, 27), (2.5, 27)], W_)
    c.poly([(12.4, 8.5), (19.6, 8.5), (21, 17), (11, 17)], O_)
    c.poly([(13, 10.5), (19, 10.5), (19.6, 12.2), (12.4, 12.2)], D_, False)
    c.poly([(12.3, 13.7), (19.7, 13.7), (20.1, 15.4), (11.9, 15.4)], D_, False)
    c.line([(8, 12), (5.4, 24)], 0.8, (150, 152, 160), False)
    c.line([(24, 12), (26.6, 24)], 0.8, (150, 152, 160), False)
    c.rrect(10, 21, 22, 24.2, 1, (165, 168, 176))


def rim(c, cx, cy, r, w=2.6, tyre=True):
    if tyre:
        c.ell(cx, cy, r, r, D_, False)
    c.ell(cx, cy, r * 0.78, r * 0.78, W_)
    c.ell(cx, cy, r * 0.62, r * 0.62, (30, 32, 38), False)
    spokes(c, cx, cy, 0, r * 0.66, 5, w, W_)
    c.ell(cx, cy, r * 0.24, r * 0.24, O_)
    c.ell(cx, cy, r * 0.10, r * 0.10, (255, 214, 160), False)


def ic_wheels(c):
    rim(c, 16, 16, 13, 3.3)


def ic_rim_color(c):
    rim(c, 14, 18, 11.2, 2.8, tyre=False)
    c.ell(24, 11.3, 4.3, 4.3, O_)
    c.poly([(24, 3.6), (27.9, 9.8), (20.1, 9.8)], O_)
    c.ell(22.8, 11.5, 1.1, 1.5, (255, 214, 160), False)


def ic_tint(c):
    c.poly([(3, 25), (7.5, 7), (24.5, 7), (29.5, 25)], W_)
    h = 14
    for i in range(h):
        f = i / (h - 1)
        y0, y1 = 9.6 + i * 1.1, 9.6 + (i + 1) * 1.15
        xl0, xl1 = lerp(10.4, 6.4, (y0 - 9.6) / 14.4), lerp(10.4, 6.4, (y1 - 9.6) / 14.4)
        xr0, xr1 = lerp(22.6, 26.6, (y0 - 9.6) / 14.4), lerp(22.6, 26.6, (y1 - 9.6) / 14.4)
        col = (int(lerp(14, 128, f ** 1.3)), int(lerp(16, 160, f ** 1.3)), int(lerp(22, 190, f ** 1.3)))
        c.poly([(xl0, y0), (xr0, y0), (xr1, y1), (xl1, y1)], col, False)
    c.line([(12, 22.5), (17, 12)], 1.2, (230, 240, 250), False)
    c.line([(15, 22.5), (18.5, 15)], 0.8, (230, 240, 250), False)
    c.rrect(3, 25, 29.5, 27, 0.6, O_)


def ic_neon(c):
    for i, (rx, ry, col) in enumerate(((13, 4.2, (150, 70, 10)), (10.5, 3.2, (210, 104, 20)), (7.5, 2.2, (255, 150, 50)))):
        c.ell(16, 25.8, rx, ry, col, False)
    c.rrect(7, 12, 25, 21, 2.5, W_)
    c.poly([(10.5, 5.8), (21.5, 5.8), (24, 12.2), (8, 12.2)], W_)
    c.poly([(11.8, 7.4), (20.2, 7.4), (21.8, 11), (10.2, 11)], D_, False)
    c.rrect(8, 14.2, 12.5, 16.6, 0.8, O_)
    c.rrect(19.5, 14.2, 24, 16.6, 0.8, O_)
    c.rrect(10, 18.2, 22, 19.5, 0.4, D_, False)
    c.rrect(8, 20, 12, 24, 1, D_, False)
    c.rrect(20, 20, 24, 24, 1, D_, False)
    c.line([(3, 27.8), (29, 27.8)], 1.4, O2, False)


def ic_headlights(c):
    c.poly([(3, 12), (9, 8.5), (16, 9.5), (16, 22.5), (9, 23.5), (3, 20)], W_)
    c.ell(10.5, 16, 4.6, 5.6, D_, False)
    c.ell(10.5, 16, 2.6, 3.2, O_)
    c.ell(9.8, 15, 0.9, 1.1, (255, 230, 190), False)
    for (y0, y1) in ((10, 6), (16, 16), (22, 26)):
        c.poly([(18, y0 - 0.6), (29.5, y1 - 1), (29.5, y1 + 1), (18, y0 + 0.8)], O_)
    c.line([(19, 13), (27.5, 11.5)], 0.9, O2, False)
    c.line([(19, 19), (27.5, 20.5)], 0.9, O2, False)


def ic_engine(c):
    for x in (9.5, 14, 18.5, 23):
        c.rrect(x - 0.9, 4.5, x + 0.9, 9.5, 0.4, (170, 172, 180))
    c.rrect(6, 8.5, 26.5, 13.5, 1.6, O_)
    c.rrect(6, 13, 26.5, 26, 2, W_)
    for x in (10.5, 15.5, 20.5):
        c.line([(x, 14.5), (x, 24.5)], 1.2, D_, False)
    c.rrect(3, 15, 6.4, 24, 1, (176, 178, 186))
    c.rrect(26.2, 17, 29.5, 24, 1, (176, 178, 186))
    c.line([(8, 27), (25, 27)], 1.5, D_, False)
    c.rrect(10, 10, 22.5, 11.7, 0.6, (255, 200, 130), False)


def ic_turbo(c):
    c.rrect(22, 4.5, 28.5, 12, 1.2, W_)
    c.rrect(20.4, 3.5, 30, 6.4, 0.8, (176, 178, 186))
    c.poly([(21.5, 11), (27.5, 11), (27.5, 15), (21.5, 18)], W_)
    c.ell(14, 17.5, 11, 11, W_)
    c.rrect(2.6, 20, 7, 27, 1.2, (176, 178, 186))
    c.ring(14, 17.5, 8, 6.6, D_, False)
    c.ring(14, 17.5, 4.6, 3.4, D_, False)
    c.ell(14, 17.5, 2.4, 2.4, O_)
    c.arc(14, 17.5, 6, 200, 330, 1.6, O2, False)


def ic_exhaust(c):
    c.rrect(2.5, 16, 19.5, 25, 2.2, W_)
    c.rrect(2.5, 16, 8, 25, 0, (176, 178, 186))
    c.line([(8, 17), (8, 24)], 0.9, D_, False)
    c.ell(20.5, 20.5, 3.6, 5.6, O_)
    c.ell(20.9, 20.5, 2.2, 3.8, D_, False)
    c.ell(20.5, 15, 0.1, 0.1, D_, False)
    c.ell(25, 14.5, 2.4, 2.4, (200, 204, 212))
    c.ell(26.8, 9, 3.2, 3.2, (225, 228, 234))
    c.ell(22, 8.3, 2.6, 2.6, (225, 228, 234))
    c.ell(29, 4.6, 1.6, 1.6, (200, 204, 212))
    c.ell(14, 27.5, 6, 1.1, D_, False)


def ic_transmission(c):
    for x in (9, 16, 23):
        c.line([(x, 8), (x, 26)], 2.2, W_)
    c.line([(9, 16.5), (23, 16.5)], 2.2, W_)
    for (x, y) in ((9, 26), (16, 26), (23, 26)):
        c.ell(x, y, 1.9, 1.9, W_)
    for (x, y) in ((9, 7), (23, 7)):
        c.ell(x, y, 1.9, 1.9, W_)
    c.ell(16, 16.5, 4.6, 4.6, O_)
    c.ell(16, 16.5, 2.4, 2.4, (255, 214, 160), False)
    c.line([(16, 16.5), (16.1, 4)], 2.2, W_)
    c.ell(16.2, 4.5, 3.2, 3.2, O_)
    c.ell(15.4, 3.5, 1.0, 1.0, (255, 230, 190), False)


def ic_brakes(c):
    c.ell(13.5, 16, 11.5, 11.5, W_)
    c.ring(13.5, 16, 11.5, 9.8, (170, 172, 180), False)
    c.ell(13.5, 16, 4.4, 4.4, D_, False)
    c.ell(13.5, 16, 2.4, 2.4, (176, 178, 186))
    for i in range(6):
        a = math.radians(30 + 60 * i)
        c.ell(13.5 + 6.9 * math.cos(a), 16 + 6.9 * math.sin(a), 1.15, 1.15, D_, False)
    c.poly([(20.5, 7), (28, 9), (29.5, 16), (28, 23), (20.5, 25), (21.5, 19), (24.5, 16), (21.5, 13)], O_)
    c.line([(23.5, 10), (26.5, 11.5)], 1.0, (255, 214, 160), False)
    c.ell(26.2, 16, 1.1, 1.1, D_, False)


def ic_suspension(c):
    c.rrect(14.6, 3.5, 17.4, 28, 0.5, (190, 192, 200))
    c.rrect(10.5, 3, 21.5, 6.8, 1.5, W_)
    c.ring(16, 27.8, 2.6, 1.2, W_)
    for i in range(6):
        y = 8.2 + i * 3.1
        c.line([(9, y + 1.4), (23, y - 0.6)], 2.4, O_)
    c.line([(9, 9.6), (9, 27)], 0.0001, O_, False)
    c.rrect(10.5, 23.5, 21.5, 26, 1, (170, 172, 180))


def ic_tyres(c):
    c.ell(16, 16, 13.2, 13.2, O_)
    for i in range(16):
        a = math.radians(i * 22.5)
        c.line([(16 + 11.6 * math.cos(a), 16 + 11.6 * math.sin(a)), (16 + 14 * math.cos(a), 16 + 14 * math.sin(a))], 1.4, D_, False)
    c.ell(16, 16, 11.2, 11.2, W_)
    c.ring(16, 16, 9.3, 8.5, (150, 152, 160), False)
    c.ell(16, 16, 6.2, 6.2, D_, False)
    c.ell(16, 16, 2.6, 2.6, (170, 172, 180))
    c.arc(16, 16, 9.8, 200, 280, 1.0, (255, 255, 255), False)


def ic_armour(c):
    sh = [(5, 6), (16, 3), (27, 6), (27, 15), (23, 22), (16, 29), (9, 22), (5, 15)]
    c.poly(sh, W_)
    c.poly([(8.4, 8.4), (16, 6), (23.6, 8.4), (23.6, 14.6), (20.5, 20), (16, 25), (11.5, 20), (8.4, 14.6)], O_)
    c.rrect(14.6, 9.6, 17.4, 21.6, 0.5, W_)
    c.rrect(10.6, 13, 21.4, 15.6, 0.5, W_)


def ic_horn(c):
    c.poly([(3, 12), (8, 12), (17, 6.5), (17, 25.5), (8, 20), (3, 20)], W_)
    c.rrect(2.5, 11, 5.6, 21, 1, (176, 178, 186))
    c.ell(17, 16, 2.4, 9.6, O_)
    c.ell(17.5, 16, 1.1, 6.5, D_, False)
    c.arc(17, 16, 9.8, -40, 40, 1.8, O_)
    c.arc(17, 16, 13.4, -35, 35, 1.8, O_)


def ic_lock(c):
    c.arc(16, 12, 6.2, 180, 360, 3.2, W_)
    c.line([(9.8, 11.5), (9.8, 15)], 3.2, W_)
    c.line([(22.2, 11.5), (22.2, 15)], 3.2, W_)
    c.rrect(7, 14, 25, 28, 2.6, O_)
    c.ell(16, 20, 2.3, 2.3, D_, False)
    c.poly([(14.9, 20), (17.1, 20), (17.8, 25), (14.2, 25)], D_, False)
    c.line([(9, 16.2), (23, 16.2)], 0.9, (255, 200, 130), False)


def ic_check(c):
    c.ell(16, 16, 13, 13, O_)
    c.poly([(7.5, 16.5), (10.5, 13.5), (14, 17.2), (21.8, 9.5), (24.8, 12.5), (14, 23.2)], W_)


def ic_emerald(c):
    G0, G1, G2, G3 = (36, 178, 82), (92, 232, 130), (20, 128, 58), (160, 255, 190)
    outer = [(10.5, 3), (21.5, 3), (28, 9.5), (28, 22.5), (21.5, 29), (10.5, 29), (4, 22.5), (4, 9.5)]
    inner = [(11.5, 8), (20.5, 8), (24, 11.5), (24, 20.5), (20.5, 24), (11.5, 24), (8, 20.5), (8, 11.5)]
    c.poly(outer, G2, False)
    for i in range(8):
        a, b = outer[i], outer[(i + 1) % 8]
        ia, ib = inner[i], inner[(i + 1) % 8]
        col = (G3, G1, G0, G2)[(i + (0)) % 4] if i < 4 else (G0, G2, G2, G0)[i - 4]
        c.poly([a, b, ib, ia], col, False)
    c.poly(inner, G1, False)
    c.poly([(11.5, 8), (20.5, 8), (24, 11.5), (8, 11.5)], G3, False)
    c.poly([(8, 20.5), (24, 20.5), (20.5, 24), (11.5, 24)], G0, False)
    c.line([(11, 12.5), (14, 12.5)], 1.0, (230, 255, 240), False)


def ic_back(c):
    c.poly([(20.5, 4.5), (24, 8), (15.5, 16), (24, 24), (20.5, 27.5), (8.5, 16)], W_)
    c.poly([(21.5, 8), (23, 9.5), (14.5, 16), (16, 16)], O2, False)


def ic_repair(c):
    # A spanner laid across the cell, open jaw at the top
    c.line([(9.5, 22.5), (20.5, 11.5)], 2.3, W_)
    c.ell(22.5, 9.5, 5.6, 5.6, W_)
    c.poly([(22.0, 10.0), (27.2, 2.6), (30.6, 6.0)], D_, False)
    c.ell(8.6, 23.4, 3.9, 3.9, O_)
    c.ell(8.6, 23.4, 1.5, 1.5, D_, False)


ICONS = [ic_paint, ic_finish, ic_livery, ic_front_bumper, ic_rear_bumper, ic_skirts, ic_spoiler, ic_bonnet,
         ic_wheels, ic_rim_color, ic_tint, ic_neon, ic_headlights, ic_engine, ic_turbo, ic_exhaust,
         ic_transmission, ic_brakes, ic_suspension, ic_tyres, ic_armour, ic_horn, ic_lock, ic_check,
         ic_emerald, ic_back, ic_repair]


def icons():
    sheet = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    for i, fn in enumerate(ICONS):
        c = Cell()
        fn(c)
        sheet.paste(c.finish(), ((i % 8) * 32, (i // 8) * 32))
    save(sheet, "%s/textures/gui/customs_icons.png" % ASSETS)


# ---------------------------------------------------------------- ui skin
def rr(w, h, r, S=4):
    m = Image.new("L", (w * S, h * S), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=r * S, fill=255)
    return np.asarray(m.resize((w, h), LANCZOS), np.float32) / 255


def put_rgba(sheet, x, y, rgb, alpha):
    arr = np.concatenate([np.clip(rgb, 0, 255), (alpha * 255)[..., None]], -1)
    sheet.alpha_composite(to_img(arr, "RGBA"), (x, y))


def ui():
    sheet = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    rng = np.random.default_rng(5)

    # normal row
    w, h = 200, 24
    m = rr(w, h, 2.5)
    rgb = vgrad_arr(h, w, (44, 46, 53), (24, 25, 30))
    rgb[:, :7] *= 1.35
    rgb[0:1] += 34
    rgb[1:2] += 10
    rgb[h - 1:h] *= 0.45
    rgb += rng.normal(0, 1.2, (h, w, 1))
    put_rgba(sheet, 0, 0, rgb, m * 200 / 255)

    # hovered row
    m = rr(w, h, 2.5)
    rgb = vgrad_arr(h, w, (255, 176, 76), (236, 106, 8))
    gl = np.zeros((h, w, 1), np.float32)
    gl[1:12] = np.linspace(0.30, 0.06, 11)[:, None, None]
    rgb = rgb * (1 - gl) + 255 * gl
    rgb[0:1] = (255, 214, 150)
    rgb[h - 2:h] *= 0.78
    rgb += rng.normal(0, 1.0, (h, w, 1))
    put_rgba(sheet, 0, 24, rgb, m)

    # installed row
    rgb = vgrad_arr(h, w, (44, 40, 40), (24, 22, 22))
    tint = np.array(ORANGE, np.float32)
    rgb = rgb * 0.88 + tint * 0.12
    rgb[0:1] += 30
    rgb[h - 1:h] *= 0.45
    rgb[:, :3] = vgrad_arr(h, 3, (255, 168, 66), (230, 110, 14))
    put_rgba(sheet, 0, 48, rgb, rr(w, h, 2.5) * 215 / 255)

    # header banner
    w, h = 200, 40
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = np.clip((xx * 0.75 + yy * 1.2) / (w * 0.75 + h * 1.2) * 1.25, 0, 1)[..., None]
    rgb = np.array((255, 150, 40), np.float32) * (1 - t) ** 1.2 + np.array((22, 23, 28), np.float32) * (1 - (1 - t) ** 1.2)
    rgb[0:1] += 40
    rgb += rng.normal(0, 1.4, (h, w, 1))
    hz = np.asarray(hazard(w, 4, 8, (232, 186, 20), (16, 16, 16), 0), np.float32)
    rgb[h - 4:] = hz[..., :3]
    put_rgba(sheet, 0, 72, rgb, rr(w, h, 2, 4))

    # stat bars
    w, h = 120, 8
    m = rr(w, h, 3, 8)
    rgb = vgrad_arr(h, w, (6, 7, 9), (26, 28, 34))
    rgb[h - 1:h] = (58, 62, 72)
    put_rgba(sheet, 0, 112, rgb, m)
    for yoff, top, bot in ((120, (255, 255, 255), (178, 182, 190)), (128, (130, 240, 150), (46, 190, 78)), (136, (255, 110, 100), (214, 32, 26))):
        rgb = vgrad_arr(h, w, top, bot)
        rgb[0:1] = np.minimum(rgb[0:1] + 40, 255)
        rgb[h - 1:h] *= 0.8
        put_rgba(sheet, 0, yoff, rgb, m)

    # swatch frames
    for x, selected in ((0, False), (16, True)):
        m = rr(16, 16, 3.5, 8)
        inner = rr(12 if not selected else 10, 12 if not selected else 10, 2, 8)
        hole = np.zeros((16, 16), np.float32)
        o = 2 if not selected else 3
        n_ = 12 if not selected else 10
        hole[o:o + n_, o:o + n_] = inner
        a = np.clip(m - hole, 0, 1)
        yy, xx = np.mgrid[0:16, 0:16].astype(np.float32)
        t = ((xx + yy) / 30)[..., None]
        if not selected:
            rgb = np.array((214, 218, 226), np.float32) * (1 - t) + np.array((92, 96, 106), np.float32) * t
        else:
            rgb = np.array((255, 255, 255), np.float32) * (1 - t) + np.array((255, 138, 30), np.float32) * t
            edge = (m > 0.5) & (hole == 0)
            ring = np.zeros((16, 16), bool)
            ring[1:15, 1:15] = True
            ring[2:14, 2:14] = False
            rgb[ring] = (255, 255, 255)
            rgb[~ring & (a > 0)] = (255, 140, 30) * (1 - t[~ring & (a > 0)]) + np.array((230, 96, 10)) * t[~ring & (a > 0)]
            rgb[0, :] = (255, 255, 255)
        put_rgba(sheet, x, 144, rgb, a)

    # panel background tile: carbon weave
    w, h = 128, 96
    yy, xx = np.mgrid[0:h, 0:w]
    u, v = (xx // 2) % 4, (yy // 2) % 4
    twill = ((u + v) % 4 < 2)
    sub = ((xx % 2) + (yy % 2)) % 2
    base = np.where(twill, 25.0, 19.0) + sub * 2.2
    n = tile_noise(64, 0.8, 4)
    base = base + np.tile(n, (2, 2))[:h, :w] * 1.5
    rgb = np.stack([base, base + 1.0, base + 3.0], -1)
    rgb *= (1.0 + 0.05 * np.linspace(1, -1, h)[:, None, None])
    put_rgba(sheet, 0, 160, rgb, np.full((h, w), 215 / 255, np.float32))
    save(sheet, "%s/textures/gui/customs_ui.png" % ASSETS)


# ---------------------------------------------------------------- shared SS canvas
class SS:
    def __init__(self, w, h, S=4, bg=(0, 0, 0, 0)):
        self.w, self.h, self.S = w, h, S
        self.im = Image.new("RGBA", (w * S, h * S), bg)
        self.d = ImageDraw.Draw(self.im)

    def box(self, x0, y0, x1, y1, fill, r=0, outline=None, width=1):
        S = self.S
        self.d.rounded_rectangle([x0 * S, y0 * S, x1 * S - 1, y1 * S - 1], radius=r * S, fill=fill, outline=outline, width=int(width * S))

    def ell(self, cx, cy, rx, ry, fill):
        S = self.S
        self.d.ellipse([(cx - rx) * S, (cy - ry) * S, (cx + rx) * S, (cy + ry) * S], fill=fill)

    def line(self, pts, fill, width=1):
        S = self.S
        self.d.line([(x * S, y * S) for x, y in pts], fill=fill, width=max(1, int(width * S)))

    def poly(self, pts, fill):
        S = self.S
        self.d.polygon([(x * S, y * S) for x, y in pts], fill=fill)

    def gradbox(self, x0, y0, x1, y1, c0, c1, r=0, horizontal=False, alpha=255):
        S = self.S
        w, h = int((x1 - x0) * S), int((y1 - y0) * S)
        if horizontal:
            arr = np.transpose(vgrad_arr(w, h, c0, c1), (1, 0, 2))
        else:
            arr = vgrad_arr(h, w, c0, c1)
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=r * S, fill=alpha)
        layer = to_img(arr).convert("RGBA")
        layer.putalpha(m)
        self.im.alpha_composite(layer, (int(x0 * S), int(y0 * S)))
        self.d = ImageDraw.Draw(self.im)

    def arr(self):
        return np.asarray(self.im, np.float32).copy()

    def out(self):
        return self.im.resize((self.w, self.h), LANCZOS)


def native_grain(img, amt, seed):
    a = np.asarray(img, np.float32).copy()
    rng = np.random.default_rng(seed)
    a[..., :3] += rng.normal(0, amt, a.shape[:2])[..., None]
    return to_img(a, "RGBA")


def brushed(w, h, seed, amt=14, vertical=False):
    rng = np.random.default_rng(seed)
    if vertical:
        s = rng.normal(0, amt, (1, w, 1))
        s = np.asarray(Image.fromarray(s[..., 0].astype(np.float32), "F").filter(ImageFilter.GaussianBlur(0.4)))[..., None]
        return np.repeat(s, h, 0)
    s = rng.normal(0, amt, (h, 1, 1))
    return np.repeat(s, w, 1) + rng.normal(0, amt * 0.25, (h, w, 1))


# ---------------------------------------------------------------- workbench
def wb_front():
    S = 4
    w, h = 56, 44
    base = vgrad_arr(h * S, w * S, (212, 36, 38), (176, 20, 26))
    xs = np.linspace(0, 1, w * S)[None, :, None]
    base = base + 26 * np.exp(-((xs - 0.3) / 0.28) ** 2) - 12 * xs ** 3
    c = SS(w, h, S)
    c.im = to_img(base).convert("RGBA")
    c.d = ImageDraw.Draw(c.im)
    # outer bevel
    c.box(0, 0, w, h, None, 0.6, outline=(104, 8, 12, 255), width=1)
    c.line([(1, 1), (w - 1, 1)], (255, 120, 110, 200), 0.7)
    c.line([(1, 1), (1, h - 1)], (255, 120, 110, 150), 0.6)
    heights = [7, 9, 10, 11]
    y = 2
    for i, hh in enumerate(heights):
        c.gradbox(2, y, w - 2, y + hh, (222, 46, 44) if i % 2 == 0 else (214, 40, 42), (170, 18, 24), r=0.6)
        c.line([(2.4, y + 0.3), (w - 2.4, y + 0.3)], (255, 150, 140, 190), 0.6)
        c.line([(2, y + hh - 0.2), (w - 2, y + hh - 0.2)], (70, 4, 8, 230), 0.8)
        c.line([(2, y + hh + 0.4), (w - 2, y + hh + 0.4)], (40, 2, 4, 255), 0.8)
        # handle
        hy = y + 1.7
        c.box(4, hy + 2.4, w - 4, hy + 3.3, (60, 4, 8, 150))
        c.gradbox(4, hy, w - 4, hy + 2.4, (236, 238, 242), (132, 136, 144), r=0.8)
        c.line([(5, hy + 0.5), (w - 5, hy + 0.5)], (255, 255, 255, 190), 0.5)
        c.box(4, hy, 5.4, hy + 2.4, (110, 114, 122, 255), 0.6)
        c.box(w - 5.4, hy, w - 4, hy + 2.4, (110, 114, 122, 255), 0.6)
        y += hh + 1
    # lock
    c.ell(w - 9, 7.6, 1.1, 1.1, (40, 42, 48, 255))
    c.ell(w - 9, 7.6, 0.8, 0.8, (200, 204, 210, 255))
    c.box(w - 9.15, 7.2, w - 8.85, 8.2, (30, 30, 34, 255))
    arr = c.arr()
    arr[..., :3] += brushed(w * S, h * S, 41, 0.0 + 0.0)[..., :3] * 0 + 0
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    # brushed texture on handles only comes from stripes below
    out = img.resize((w, h), LANCZOS)
    a = np.asarray(out, np.float32).copy()
    rng = np.random.default_rng(42)
    ys = [2, 12, 22, 33]
    for yh, hh in zip([2, 10, 20, 31], heights):
        hy = int(yh + 1.7)
        for yy_ in range(hy, hy + 3):
            a[yy_, 4:w - 4, :3] += rng.normal(0, 7, (w - 8, 1))
    a[..., :3] += rng.normal(0, 2.4, (h, w, 1))
    return to_img(a, "RGBA")


def wb_back():
    S = 4
    w, h = 56, 44
    c = SS(w, h, S)
    base = vgrad_arr(h * S, w * S, (190, 28, 30), (160, 18, 24))
    c.im = to_img(base).convert("RGBA")
    c.d = ImageDraw.Draw(c.im)
    c.box(0, 0, w, h, None, 0.6, outline=(104, 8, 12, 255), width=1)
    c.line([(1, 1), (w - 1, 1)], (255, 120, 110, 150), 0.7)
    c.line([(28, 1.5), (28, h - 1.5)], (70, 4, 8, 255), 0.8)
    c.line([(28.8, 1.5), (28.8, h - 1.5)], (240, 100, 96, 120), 0.5)
    c.line([(1.5, 22), (w - 1.5, 22)], (70, 4, 8, 255), 0.8)
    c.line([(1.5, 22.8), (w - 1.5, 22.8)], (240, 100, 96, 120), 0.5)
    for k in range(4):
        y = 5 + k * 2.4
        c.box(34, y, 50, y + 1.3, (34, 3, 6, 255), 0.6)
        c.line([(34.4, y + 1.5), (49.6, y + 1.5)], (240, 100, 96, 110), 0.4)
    for (x, y) in ((4, 4), (52, 4), (4, 40), (52, 40), (4, 22), (52, 22)):
        c.ell(x, y, 1.0, 1.0, (92, 6, 10, 255))
        c.ell(x - 0.2, y - 0.2, 0.6, 0.6, (240, 110, 104, 255))
    c.box(6, 28, 22, 38, (140, 14, 20, 255), 1)
    c.box(6.4, 28.4, 21.6, 37.6, None, 0.8, outline=(210, 70, 70, 140), width=0.5)
    out = c.out()
    return native_grain(out, 2.4, 43)


def wb_side():
    S = 4
    w, h = 48, 44
    c = SS(w, h, S)
    base = vgrad_arr(h * S, w * S, (206, 34, 36), (170, 20, 26))
    xs = np.linspace(0, 1, w * S)[None, :, None]
    base = base + 18 * np.exp(-((xs - 0.4) / 0.3) ** 2)
    c.im = to_img(base).convert("RGBA")
    c.d = ImageDraw.Draw(c.im)
    c.box(0, 0, w, h, None, 0.6, outline=(104, 8, 12, 255), width=1)
    c.line([(1, 1), (w - 1, 1)], (255, 120, 110, 190), 0.7)
    c.line([(1.5, 38.5), (w - 1.5, 38.5)], (70, 4, 8, 255), 0.8)
    # handle
    c.box(10.6, 6.5, 37.4, 9.9, (60, 4, 8, 150), 1)
    c.gradbox(10, 5, 38, 8.4, (238, 240, 244), (128, 132, 140), r=1.4)
    c.box(10, 5, 11.6, 8.4, (100, 104, 112, 255), 0.8)
    c.box(36.4, 5, 38, 8.4, (100, 104, 112, 255), 0.8)
    c.line([(12, 5.8), (36, 5.8)], (255, 255, 255, 200), 0.5)
    # sticker
    c.box(3.6, 15.6, w - 2.4, 30.4, (0, 0, 0, 90), 1.2)
    c.gradbox(3, 15, w - 3, 30, (255, 160, 56), (236, 112, 14), r=1.2)
    c.line([(3.4, 15.5), (w - 3.4, 15.5)], (255, 220, 170, 220), 0.6)
    f = font(5.6 * S, True)
    d = ImageDraw.Draw(c.im)
    d.text((w / 2 * S, 20.6 * S), "GOLF", font=font(6.4 * S, True), fill=(255, 255, 255, 255), anchor="mm")
    d.text((w / 2 * S, 26.3 * S), "CUSTOMS", font=f, fill=(28, 28, 32, 255), anchor="mm")
    c.line([(4, 22.6 + 0.6), (w - 4, 22.6 + 0.6)], (255, 255, 255, 120), 0.4)
    # white chequer stripe
    for i in range(0, 20):
        if i % 2 == 0:
            c.box(3 + i * 2.25, 31.2, 3 + i * 2.25 + 2.25, 33, (240, 240, 240, 255))
        else:
            c.box(3 + i * 2.25, 31.2, 3 + i * 2.25 + 2.25, 33, (24, 24, 28, 255))
    return native_grain(c.out(), 2.4, 44)


def wb_top():
    S = 4
    w, h = 64, 56
    rng = np.random.default_rng(45)
    yy, xx = np.mgrid[0:h * S, 0:w * S].astype(np.float32)
    # rubber mat with a fine diamond pattern
    dia = (np.abs(((xx + yy) / S * 1.0) % 3 - 1.5) + np.abs(((xx - yy) / S) % 3 - 1.5)) / 3
    base = 26 + 8 * dia + fbm(h * S, w * S, 8, 40, 3) * 6
    arr = np.stack([base, base, base + 2], -1)
    c = SS(w, h, S)
    c.im = to_img(arr).convert("RGBA")
    c.d = ImageDraw.Draw(c.im)
    # steel border
    c.gradbox(0, 0, w, 2, (200, 204, 212), (140, 144, 152))
    c.gradbox(0, h - 2, w, h, (110, 114, 122), (70, 74, 82))
    c.gradbox(0, 0, 2, h, (190, 194, 202), (120, 124, 132), horizontal=True)
    c.gradbox(w - 2, 0, w, h, (110, 114, 122), (70, 74, 82), horizontal=True)
    c.line([(2, 2.3), (w - 2, 2.3)], (0, 0, 0, 160), 0.6)
    # spanner at the bottom
    def spanner(x0, y0, x1, y1, col=(190, 194, 202)):
        c.line([(x0 + 1.2, y0 + 1.1), (x1 + 1.2, y1 + 1.1)], (0, 0, 0, 130), 2.2)
        c.line([(x0, y0), (x1, y1)], col + (255,), 2.0)
        c.line([(x0, y0 - 0.5), (x1, y1 - 0.5)], (250, 252, 255, 200), 0.5)
        for (ex, ey) in ((x0, y0), (x1, y1)):
            c.ell(ex + 0.9, ey + 1.0, 2.6, 2.6, (0, 0, 0, 120))
            c.ell(ex, ey, 2.6, 2.6, col + (255,))
        c.ell(x1, y1, 1.3, 1.3, (30, 30, 34, 255))
        c.poly([(x0 - 3.2, y0 - 0.9), (x0 + 0.2, y0 - 0.2), (x0 + 0.2, y0 + 0.2), (x0 - 3.2, y0 + 0.9)], (30, 30, 34, 255))
    spanner(8, 49.5, 34, 50.6)
    spanner(10, 8, 30, 7)
    # sockets
    for (sx, sy, r) in ((43, 49, 2.4), (49, 50, 2.0), (55, 48.5, 2.8), (52, 10, 2.4), (57, 14, 2.0)):
        c.ell(sx + 0.8, sy + 0.9, r + 0.4, r + 0.4, (0, 0, 0, 130))
        pts = [(sx + r * math.cos(math.radians(60 * i)), sy + r * math.sin(math.radians(60 * i))) for i in range(6)]
        c.poly(pts, (176, 180, 188, 255))
        c.ell(sx, sy, r * 0.55, r * 0.55, (24, 24, 28, 255))
        c.line([(sx - r * 0.5, sy - r * 0.6), (sx + r * 0.5, sy - r * 0.6)], (255, 255, 255, 150), 0.4)
    # oil stain
    st = Image.new("L", c.im.size, 0)
    ImageDraw.Draw(st).ellipse([40 * S, 22 * S, 54 * S, 34 * S], fill=120)
    st = st.filter(ImageFilter.GaussianBlur(2 * S))
    dark = Image.new("RGBA", c.im.size, (0, 0, 0, 255))
    dark.putalpha(st)
    c.im.alpha_composite(dark)
    return native_grain(c.out(), 2.0, 46)


def wb_screen():
    S = 4
    w, h = 40, 28
    c = SS(w, h, S, (10, 10, 12, 255))
    c.box(0, 0, w, h, (14, 15, 18, 255), 1.2)
    c.line([(0.6, 0.6), (w - 0.6, 0.6)], (80, 84, 92, 255), 0.5)
    sx0, sy0, sx1, sy1 = 2.2, 2.2, w - 2.2, h - 3.4
    c.gradbox(sx0, sy0, sx1, sy1, (6, 16, 24), (4, 8, 14), r=0.4)
    arr = c.arr()[..., :3]
    # grid
    for i in range(1, 8):
        x = sx0 + (sx1 - sx0) * i / 8
        c.line([(x, sy0 + 0.4), (x, sy1 - 0.4)], (30, 58, 70, 255), 0.25)
    for j in range(1, 5):
        y = sy0 + (sy1 - sy0) * j / 5
        c.line([(sx0 + 0.4, y), (sx1 - 0.4, y)], (30, 58, 70, 255), 0.25)
    c.line([(sx0 + 0.6, sy0 + 0.4), (sx0 + 0.6, sy1 - 0.6), (sx1 - 0.4, sy1 - 0.6)], (110, 140, 150, 255), 0.35)
    arr = np.asarray(c.im, np.float32)[..., :3].copy()
    W_, H_ = c.im.size

    def curve(fn, ph, wd):
        m = Image.new("L", (W_, H_), 0)
        dm = ImageDraw.Draw(m)
        pts = []
        for i in range(0, 61):
            t = i / 60
            x = sx0 + 1.2 + (sx1 - sx0 - 2.4) * t
            y = sy1 - 1.2 - (sy1 - sy0 - 3.0) * fn(t)
            pts.append((x * S, y * S))
        dm.line(pts, fill=255, width=int(wd * S), joint="curve")
        return m

    pw = lambda t: 0.08 + 0.92 * math.sin(math.pi * min(1, t * 1.05) ** 0.9) ** 1.2 * (1 - 0.18 * t)
    tq = lambda t: 0.30 + 0.62 * math.sin(math.pi * min(1, t * 1.25) ** 1.0) ** 1.0 * (1 - 0.45 * t) if t < 0.8 else 0.30 * (1 - (t - 0.8) / 0.2) ** 0.5 + 0.12
    neon(arr, curve(tq, 0, 0.9), CYAN, core_r=1, glow=(2 * S, 5 * S), gstr=(0.5, 0.3))
    neon(arr, curve(pw, 0, 0.9), ORANGE, core_r=1, glow=(2 * S, 5 * S), gstr=(0.55, 0.3))
    img = to_img(arr).convert("RGBA")
    # bezel restored over edges + logo dot
    out = img.resize((w, h), LANCZOS)
    d = ImageDraw.Draw(out)
    d.rectangle([w // 2 - 1, h - 2, w // 2, h - 2], fill=(150, 154, 162, 255))
    return native_grain(out, 1.2, 47)


def wb_keyboard():
    S = 4
    w, h = 40, 12
    c = SS(w, h, S)
    c.gradbox(0, 0, w, h, (92, 94, 102), (64, 66, 72), r=0.8)
    c.line([(0.5, 0.5), (w - 0.5, 0.5)], (170, 174, 182, 255), 0.5)
    rows = 4
    ky = 1.2
    for r in range(rows):
        n = 13 if r < 3 else 9
        kw = (w - 2.4) / 13
        x = 1.2 if r < 3 else 1.2 + kw * 2
        for i in range(n):
            if r == 3 and i == 4:
                continue
            ww = kw * (5 if (r == 3 and i == 3) else 1)
            c.box(x + 0.15, ky, x + ww - 0.15, ky + 1.9, (22, 23, 27, 255), 0.3)
            c.line([(x + 0.35, ky + 0.2), (x + ww - 0.35, ky + 0.2)], (70, 72, 80, 255), 0.3)
            x += ww
            if r == 3 and i == 3:
                x += 0
        ky += 2.35
    c.box(15.5, 9.2, 24.5, 11.0, (22, 23, 27, 255), 0.3)
    return native_grain(c.out(), 1.5, 48)


def wb_dark():
    rng = np.random.default_rng(49)
    base = 20 + rng.normal(0, 2.2, (16, 16))
    base += tile_noise(16, 1.0, 50) * 2
    arr = np.stack([base, base, base + 1.5, np.full((16, 16), 255)], -1)
    return to_img(arr, "RGBA")


def wb_steel():
    rng = np.random.default_rng(51)
    row = rng.normal(0, 10, (16, 1))
    base = 172 + row + rng.normal(0, 3, (16, 16)) + 14 * np.linspace(1, -1, 16)[:, None] * 0
    arr = np.stack([base, base + 2, base + 5, np.full((16, 16), 255)], -1)
    return to_img(arr, "RGBA")


def workbench():
    sheet = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    sheet.paste(wb_front(), (0, 0))
    sheet.paste(wb_back(), (56, 0))
    sheet.paste(wb_side(), (0, 44))
    sheet.paste(wb_top(), (48, 44))
    sheet.paste(wb_screen(), (0, 88))
    sheet.paste(wb_keyboard(), (0, 116))
    sheet.paste(wb_dark(), (112, 0))
    sheet.paste(wb_steel(), (112, 16))
    save(sheet, "%s/textures/block/customs_workbench.png" % ASSETS)


# ---------------------------------------------------------------- floor
def stripes_mask(w, h, period, S, phase=0):
    yy, xx = np.mgrid[0:h * S, 0:w * S].astype(np.float32) / S
    return (((xx + yy + phase) % period) < period / 2)


def concrete(size, seed, base=(112, 110, 106), amt=14, pits=40):
    S = 4
    n1 = tile_noise(size, 2.2, seed)
    n2 = tile_noise(size, 0.7, seed + 1)
    v = base[0] + n1 * amt + n2 * amt * 0.5
    rng = np.random.default_rng(seed + 2)
    for _ in range(pits):
        x, y = rng.integers(0, size, 2)
        v[y, x] -= rng.uniform(10, 26)
    arr = np.stack([v, v - 2, v - 5, np.full(v.shape, 255)], -1)
    return arr.astype(np.float32)


def floor():
    S = 8
    # top: tread plate, plain to the edge so that a floor of them reads as one sheet with seams
    size = 32
    N = size * S
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / S
    plate = np.zeros((N, N, 3), np.float32)
    plate[:] = np.array((50, 53, 59), np.float32) + fbm(N, N, 60, 90, 3)[..., None] * 10
    sheet = Image.fromarray(np.zeros((N, N, 4), np.uint8), "RGBA")
    lo = Image.new("L", (N, N), 0)
    hi = Image.new("L", (N, N), 0)
    sh = Image.new("L", (N, N), 0)
    dlo, dhi, dsh = ImageDraw.Draw(lo), ImageDraw.Draw(hi), ImageDraw.Draw(sh)
    x0 = -1.25
    cell = 32.0 / 6
    ncell = 6
    for j in range(ncell):
        for i in range(ncell):
            cx, cy = x0 + 1.25 + i * cell + cell / 2 - 0.0, x0 + 1.25 + j * cell + cell / 2
            ang = math.radians(45 if (i + j) % 2 == 0 else -45)
            pts = []
            for t in range(24):
                a = 2 * math.pi * t / 24
                ex, ey = 2.0 * math.cos(a), 0.62 * math.sin(a)
                px = cx + ex * math.cos(ang) - ey * math.sin(ang)
                py = cy + ex * math.sin(ang) + ey * math.cos(ang)
                pts.append((px * S, py * S))
            dsh.polygon([(x + 0.5 * S, y + 0.7 * S) for x, y in pts], fill=255)
            dlo.polygon(pts, fill=255)
            dhi.polygon([(x - 0.18 * S, y - 0.28 * S) for x, y in pts], fill=255)
    shm = np.asarray(sh.filter(ImageFilter.GaussianBlur(0.35 * S)), np.float32)[..., None] / 255
    him = np.asarray(hi, np.float32)[..., None] / 255
    lom = np.asarray(lo, np.float32)[..., None] / 255
    plate *= 1 - 0.5 * shm
    plate = plate * (1 - him) + np.array((156, 162, 172), np.float32) * him
    plate = plate * (1 - lom * 0.0)
    lo_edge = np.clip(lom - him, 0, 1)
    plate = plate * (1 - lo_edge * 0.85) + np.array((92, 96, 104), np.float32) * lo_edge * 0.85
    # scuffs
    rng = np.random.default_rng(61)
    sc = Image.new("L", (N, N), 0)
    dsc = ImageDraw.Draw(sc)
    for _ in range(14):
        x, y = rng.uniform(5, 27, 2)
        a = rng.uniform(-0.6, 0.6)
        l = rng.uniform(1.5, 4)
        dsc.line([(x * S, y * S), ((x + l * math.cos(a)) * S, (y + l * math.sin(a)) * S)], fill=int(rng.uniform(60, 140)), width=int(0.35 * S))
    scm = np.asarray(sc.filter(ImageFilter.GaussianBlur(0.25 * S)), np.float32)[..., None] / 255
    plate = plate * (1 - scm * 0.6) + np.array((190, 194, 200), np.float32) * scm * 0.6
    # hazard border
    dist = np.minimum(np.minimum(xx, size - xx), np.minimum(yy, size - yy))
    band = dist < 0
    stripe = stripes_mask(size, size, 8, S)
    hz = np.where(stripe[..., None], np.array((236, 190, 24), np.float32), np.array((22, 22, 24), np.float32))
    hz = hz * (0.92 + 0.08 * fbm(N, N, 62, 20, 2)[..., None])
    # inner dark groove + bevel
    groove = dist < 0.5
    out = np.where(band[..., None], hz, plate)
    out = np.where(groove[..., None], out * 0.35, out)
    edge = dist < 0.6
    out = np.where(edge[..., None], out * 0.55, out)
    topc = Image.fromarray(np.dstack([np.clip(out, 0, 255), np.full((N, N), 255)]).astype(np.uint8), "RGBA").resize((32, 32), LANCZOS)
    top = native_grain(topc, 1.6, 63)
    save(top, "%s/textures/block/customs_floor_top.png" % ASSETS)

    # side: concrete with hazard band on the top 5px
    conc = concrete(32, 70)
    cn = Image.fromarray(np.clip(conc, 0, 255).astype(np.uint8), "RGBA")
    big = cn.resize((N, N), Image.BICUBIC)
    arr = np.asarray(big, np.float32).copy()
    stripe = stripes_mask(size, size, 8, S, phase=2)
    band = yy < 5
    hzc = np.where(stripe[..., None], np.array((232, 186, 22), np.float32), np.array((22, 22, 24), np.float32))
    hzc = hzc * (0.9 + 0.1 * fbm(N, N, 64, 12, 2)[..., None])
    arr[..., :3] = np.where(band[..., None], hzc, arr[..., :3])
    arr[..., :3] = np.where(((yy >= 5) & (yy < 5.8))[..., None], arr[..., :3] * 0.4, arr[..., :3])
    arr[..., :3] = np.where((yy < 0.5)[..., None], arr[..., :3] * 0.6, arr[..., :3])
    side = to_img(arr, "RGBA").resize((32, 32), LANCZOS)
    save(native_grain(side, 1.4, 71), "%s/textures/block/customs_floor_side.png" % ASSETS)
    bottom = to_img(concrete(32, 80, (96, 94, 90), 11, 30), "RGBA")
    save(bottom, "%s/textures/block/customs_floor_bottom.png" % ASSETS)


# ---------------------------------------------------------------- sign
def sign_face():
    S = 4
    w, h = 128, 96
    N = (w * S, h * S)
    rng = np.random.default_rng(90)
    base = np.zeros((N[1], N[0], 3), np.float32)
    base[:] = vgrad_arr(N[1], N[0], (18, 19, 24), (10, 11, 14))
    base += (fbm(N[1], N[0], 91, 60, 3)[..., None] - 0.5) * 8
    # metal frame
    fr = SS(w, h, S, (0, 0, 0, 0))
    fr.gradbox(0, 0, w, h, (170, 174, 184), (84, 88, 98), r=3)
    fr.gradbox(3, 3, w - 3, h - 3, (60, 62, 70), (100, 104, 114), r=1.6)
    fr.box(4, 4, w - 4, h - 4, (0, 0, 0, 0), 1)
    mask = Image.new("L", N, 0)
    ImageDraw.Draw(mask).rounded_rectangle([4 * S, 4 * S, (w - 4) * S, (h - 4) * S], radius=1 * S, fill=255)
    inner = Image.fromarray(base.astype(np.uint8), "RGB").convert("RGBA")
    inner.putalpha(mask)
    frame = fr.im.copy()
    cutm = Image.new("L", N, 255)
    ImageDraw.Draw(cutm).rounded_rectangle([4 * S, 4 * S, (w - 4) * S, (h - 4) * S], radius=1 * S, fill=0)
    fa = frame.split()[3]
    frame.putalpha(ImageChops.multiply(fa, cutm))
    canvas = inner.copy()
    canvas.alpha_composite(frame)
    # inner shadow at edges
    arr = np.asarray(canvas.convert("RGB"), np.float32).copy()
    ed = np.asarray(mask.filter(ImageFilter.GaussianBlur(4 * S)), np.float32)[..., None] / 255
    arr *= (0.55 + 0.45 * np.clip(ed * 1.4, 0, 1)) * (np.asarray(mask, np.float32)[..., None] / 255) + (1 - np.asarray(mask, np.float32)[..., None] / 255)
    # rivets
    rv = Image.new("RGBA", N, (0, 0, 0, 0))
    rd = ImageDraw.Draw(rv)
    for (x, y) in ((2, 2), (w - 2, 2), (2, h - 2), (w - 2, h - 2)):
        rd.ellipse([(x - 0.7) * S, (y - 0.7) * S, (x + 0.7) * S, (y + 0.7) * S], fill=(210, 214, 222, 255))
    over(arr, rv)

    # --- neon: hatchback outline + word
    ox, oy = 28, 11
    P = lambda x, y: ((ox + x) * S, (oy + y) * S)

    def car(width):
        m = Image.new("L", N, 0)
        d = ImageDraw.Draw(m)
        wpx = int(width * S)
        body = [(2, 21), (2, 11), (5, 8.5), (40, 8), (53, 13), (68, 15.5), (70, 21)]
        d.line([P(*p) for p in body], fill=255, width=wpx, joint="curve")
        for (a, b) in (((2, 21), (7.5, 21)), ((21.5, 21), (48.5, 21)), ((62.5, 21), (70, 21))):
            d.line([P(*a), P(*b)], fill=255, width=wpx)
        win = [(9, 13), (11, 8.5), (38, 8.5), (46, 13), (9, 13)]
        d.line([P(*p) for p in [(9, 13), (11.5, 9.2), (30, 9.2), (30, 13)]], fill=255, width=max(1, int(wpx * 0.7)), joint="curve")
        d.line([P(*p) for p in [(33, 9.2), (38, 9.2), (45, 13), (33, 13), (33, 9.2)]], fill=255, width=max(1, int(wpx * 0.7)), joint="curve")
        for cx in (14.5, 55.5):
            d.arc([P(cx - 7, 14)[0], P(cx - 7, 14)[1], P(cx + 7, 28)[0], P(cx + 7, 28)[1]], 0, 360, fill=255, width=wpx)
            d.ellipse([P(cx - 2, 19)[0], P(cx - 2, 19)[1], P(cx + 2, 23)[0], P(cx + 2, 23)[1]], fill=255)
        return m

    tmask = car(2.3)
    # shift gap for wheels: covered by arcs
    fnt = font(26 * S, False)
    cond = 0.72
    tw = Image.new("L", (N[0] * 2, N[1]), 0)
    parts_masks, tot = text_mask((N[0] * 2, N[1]), [("CUSTOMS", "t")], fnt, 2.0 * S, (0, 79 * S), cond)
    # condensed horizontally by cond via real rescale of glyph mask
    raw, rtot = text_mask((N[0] * 2, N[1]), [("CUSTOMS", "t")], fnt, 2.4 * S / cond, (0, 79 * S))
    m = raw["t"].crop((0, 0, int(rtot) + 4, N[1]))
    m = m.resize((int(m.size[0] * cond), N[1]), LANCZOS)
    m = m.point(lambda v: min(255, int(v * 1.0)))
    word = Image.new("L", N, 0)
    word.paste(m, (int((N[0] - m.size[0]) / 2), 0))
    word = word.filter(ImageFilter.MaxFilter(3))
    # glow first (all), then tubes
    neon(arr, tmask, ORANGE, core_r=3, glow=(2 * S, 6 * S), gstr=(0.6, 0.35))
    neon(arr, word, CYAN, core_r=3, glow=(2 * S, 6 * S), gstr=(0.6, 0.35))
    # underline accent
    acc = Image.new("L", N, 0)
    ImageDraw.Draw(acc).line([(14 * S, 86 * S), (w - 14) * S * np.array([1]) if False else (114 * S, 86 * S)], fill=255, width=int(1.3 * S))
    neon(arr, acc, ORANGE, core_r=1, glow=(S, 3 * S), gstr=(0.4, 0.25))
    img = to_img(arr).resize((w, h), LANCZOS)
    img = img.convert("RGBA")
    return native_grain(img, 1.3, 92)


def sign_casing():
    w, h = 128, 32
    rng = np.random.default_rng(93)
    base = 38 + brushed(w, h, 94, 5) [..., 0] + rng.normal(0, 1.6, (h, w))
    base = base + np.linspace(6, -6, h)[:, None]
    arr = np.stack([base, base + 1, base + 4, np.full((h, w), 255)], -1)
    img = to_img(arr, "RGBA")
    d = ImageDraw.Draw(img)
    d.line([(0, 0), (w, 0)], fill=(84, 88, 98, 255))
    d.line([(0, h - 1), (w, h - 1)], fill=(14, 14, 17, 255))
    return img


def sign_item(face):
    sm = face.resize((32, 24), LANCZOS)
    a = np.asarray(sm, np.float32).copy()
    lum = a[..., :3].mean(-1, keepdims=True)
    a[..., :3] = lum + (a[..., :3] - lum) * 1.5
    a[..., :3] = np.clip((a[..., :3] - 8) * 1.18, 0, 255)
    out = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    out.paste(to_img(a, "RGBA"), (0, 4))
    return out


def sign():
    face = sign_face()
    sheet = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    sheet.paste(face, (0, 0))
    sheet.paste(sign_casing(), (0, 96))
    save(sheet, "%s/textures/block/customs_sign.png" % ASSETS)
    save(sign_item(face), "%s/textures/item/customs_sign.png" % ASSETS)


# ---------------------------------------------------------------- json
def facing_state(model):
    return {"variants": {"facing=north": {"model": model},
                         "facing=east": {"model": model, "y": 90},
                         "facing=south": {"model": model, "y": 180},
                         "facing=west": {"model": model, "y": 270}}}


def loot(name):
    return {"type": "minecraft:block", "pools": [{"rolls": 1, "entries": [{"type": "minecraft:item", "name": "golfgti:" + name}],
                                                  "conditions": [{"condition": "minecraft:survives_explosion"}]}]}


def recipe(name, pattern, key, count):
    return {"type": "minecraft:crafting_shaped", "category": "misc", "pattern": pattern,
            "key": {k: {"item": v} for k, v in key.items()}, "result": {"id": "golfgti:" + name, "count": count}}


def data():
    A, D = ASSETS, DATA

    def face(uv, tex="#all"):
        return {"uv": [float(v) if isinstance(v, float) else v for v in uv], "texture": tex}

    DARK, STEEL = [14, 0, 16, 2], [14, 2, 16, 4]
    dark_all = {f: face(DARK) for f in ("north", "south", "east", "west", "up", "down")}
    steel_sides = {f: face(STEEL) for f in ("north", "south", "east", "west")}
    elements = []
    for (x, z) in ((2, 3), (12, 3), (2, 11), (12, 11)):
        elements.append({"from": [x, 0, z], "to": [x + 2, 2, z + 2], "faces": dict(dark_all)})
    elements.append({"from": [1, 2, 2], "to": [15, 13, 14], "faces": {
        "north": face([0, 0, 7, 5.5]), "south": face([7, 0, 14, 5.5]),
        "east": face([0, 5.5, 6, 11]), "west": face([0, 5.5, 6, 11]),
        "down": face(DARK), "up": face(DARK)}})
    elements.append({"from": [0, 13, 1], "to": [16, 14, 15], "faces": dict(steel_sides, up=face([6, 5.5, 14, 12.5]), down=face(DARK))})
    scr = dict(dark_all)
    scr["north"] = face([0, 11, 5, 14.5])
    elements.append({"from": [3, 14, 9], "to": [13, 21, 10], "faces": scr})
    kb = dict(dark_all)
    kb["up"] = face([0, 14.5, 5, 16])
    elements.append({"from": [3, 14, 5], "to": [13, 14.5, 8], "faces": kb})
    tex = {"all": "golfgti:block/customs_workbench", "particle": "golfgti:block/customs_workbench"}
    write_json("%s/models/block/customs_workbench.json" % A, {"parent": "minecraft:block/block", "textures": tex, "elements": elements})
    write_json("%s/blockstates/customs_workbench.json" % A, facing_state("golfgti:block/customs_workbench"))
    write_json("%s/models/item/customs_workbench.json" % A, {"parent": "golfgti:block/customs_workbench"})

    write_json("%s/models/block/customs_floor.json" % A, {"parent": "minecraft:block/cube_bottom_top", "textures": {
        "top": "golfgti:block/customs_floor_top", "side": "golfgti:block/customs_floor_side", "bottom": "golfgti:block/customs_floor_bottom"}})
    write_json("%s/blockstates/customs_floor.json" % A, {"variants": {"": {"model": "golfgti:block/customs_floor"}}})
    write_json("%s/models/item/customs_floor.json" % A, {"parent": "golfgti:block/customs_floor"})

    stex = {"all": "golfgti:block/customs_sign", "particle": "golfgti:block/customs_sign"}
    write_json("%s/models/block/customs_sign.json" % A, {"parent": "minecraft:block/block", "textures": stex, "elements": [
        {"from": [0, 2, 13], "to": [16, 14, 16], "shade": False, "faces": {
            "north": face([0, 0, 16, 12]), "south": face([0, 12, 16, 16]),
            "east": face([0, 12, 3, 16]), "west": face([0, 12, 3, 16]),
            "up": face([0, 12, 16, 15]), "down": face([0, 12, 16, 15])}}]})
    write_json("%s/blockstates/customs_sign.json" % A, facing_state("golfgti:block/customs_sign"))
    write_json("%s/models/item/customs_sign.json" % A, {"parent": "minecraft:item/generated", "textures": {"layer0": "golfgti:item/customs_sign"}})

    for n in ("customs_workbench", "customs_floor", "customs_sign"):
        write_json("%s/loot_table/blocks/%s.json" % (D, n), loot(n))
    write_json("%s/recipe/customs_workbench.json" % D, recipe("customs_workbench", ["DRD", "ICI", "III"], {
        "D": "minecraft:red_dye", "R": "minecraft:redstone", "I": "minecraft:iron_ingot", "C": "minecraft:chest"}, 1))
    write_json("%s/recipe/customs_floor.json" % D, recipe("customs_floor", ["IYI", "SSS"], {
        "I": "minecraft:iron_ingot", "Y": "minecraft:yellow_dye", "S": "minecraft:smooth_stone"}, 8))
    write_json("%s/recipe/customs_sign.json" % D, recipe("customs_sign", ["GGG", "ORC", "III"], {
        "G": "minecraft:glass_pane", "O": "minecraft:orange_dye", "R": "minecraft:glowstone_dust",
        "C": "minecraft:cyan_dye", "I": "minecraft:iron_nugget"}, 1))

    tag = "src/main/resources/data/minecraft/tags/block/mineable/pickaxe.json"
    with open(tag) as f:
        t = json.load(f)
    for b in ("golfgti:customs_workbench", "golfgti:customs_floor"):
        if b not in t["values"]:
            t["values"].append(b)
    write_json(tag, t)


STAGES = {"backdrop": backdrop, "icons": icons, "ui": ui, "workbench": workbench, "floor": floor, "sign": sign, "data": data}

if __name__ == "__main__":
    names = sys.argv[1:] or list(STAGES)
    for n in names:
        STAGES[n]()
        print("done", n)
