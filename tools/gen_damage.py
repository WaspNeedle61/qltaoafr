#!/usr/bin/env python3
"""Draws the crash-damage textures: shattered glass, debris shards, scraped paint and road dirt,
and the raindrops for the windscreen.

Run from the repository root:  python3 tools/gen_damage.py
The crack texture is stretched over each pane by the renderer, so it is one self-contained pane of cracks.
The shards are white so that the particle can tint them as paint, steel, glass or sparks.
"""
import math, os, random
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "src/main/resources/assets/golfgti/textures/entity/cracks.png")
SIZE = 256
SS = 4


def star(draw, rng, cx, cy, reach, rays):
    """An impact point: radial cracks joined by rings of short chords, like laminated glass."""
    angles = sorted(rng.uniform(0, math.tau) for _ in range(rays))
    spokes = []
    for a in angles:
        pts = [(cx, cy)]
        r, ang = 0.0, a
        length = reach * rng.uniform(0.55, 1.0)
        while r < length:
            r += reach * rng.uniform(0.06, 0.14)
            ang += rng.uniform(-0.12, 0.12)
            pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
        spokes.append(pts)
        draw.line(pts, fill=(238, 244, 248, 230), width=SS + 1, joint="curve")
    for ring in range(1, 6):
        for i, spoke in enumerate(spokes):
            other = spokes[(i + 1) % len(spokes)]
            k = ring * 2
            if k < len(spoke) and k < len(other) and rng.random() < 0.75:
                draw.line([spoke[k], other[k]], fill=(226, 234, 240, 170), width=SS)
    # crushed, frosted glass right at the point of impact
    core = reach * 0.09
    draw.ellipse([cx - core, cy - core, cx + core, cy + core], fill=(240, 246, 250, 150))


def shards(rng):
    """Small jagged fragments, each with a lit and a shaded half so that they read as bent metal."""
    folder = os.path.join(ROOT, "src/main/resources/assets/golfgti/textures/particle")
    for index in range(4):
        n = 16 * SS
        img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        corners = 4 + index % 3
        start = rng.uniform(0, math.tau)
        pts = []
        for k in range(corners):
            a = start + math.tau * k / corners + rng.uniform(-0.35, 0.35)
            r = n * rng.uniform(0.26, 0.48)
            pts.append((n / 2 + math.cos(a) * r, n / 2 + math.sin(a) * r))
        draw.polygon(pts, fill=(255, 255, 255, 255))
        draw.polygon([pts[0], pts[1], (n / 2, n / 2)], fill=(190, 190, 196, 255))
        draw.polygon([pts[-1], pts[0], (n / 2, n / 2)], fill=(225, 225, 230, 255))
        img.resize((16, 16), Image.LANCZOS).save(os.path.join(folder, "shard_%d.png" % index))
    print("wrote 4 shard textures")


def wrapped(size, paint):
    """Runs paint(draw, dx, dy) for every tile offset that can reach the image, so the result repeats seamlessly."""
    img = Image.new("RGBA", (size * SS, size * SS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for dx in (-size * SS, 0, size * SS):
        for dy in (-size * SS, 0, size * SS):
            paint(draw, dx, dy)
    return img


def scratches(rng):
    """Paint scraped off by sliding along the road: long streaks down to primer and bare steel, running along u."""
    size = 256
    n = size * SS
    marks = []
    for _ in range(260):
        x, y = rng.uniform(0, n), rng.uniform(0, n)
        length = n * rng.choice([0.05, 0.1, 0.2, 0.4, 0.7])
        width = SS * rng.choice([1, 1, 2, 2, 3, 6])
        steel = rng.random() < 0.6
        tone = rng.randint(150, 200) if steel else rng.randint(70, 110)
        colour = (tone, tone, tone + 6, rng.randint(170, 245)) if steel else (tone + 30, tone + 10, tone, rng.randint(150, 220))
        marks.append((x, y, length, rng.uniform(-0.03, 0.03) * length, width, colour))

    def paint(draw, dx, dy):
        for x, y, length, drift, width, colour in marks:
            draw.line([(x + dx, y + dy), (x + dx + length, y + dy + drift)], fill=colour, width=width)

    img = wrapped(size, paint).resize((size, size), Image.LANCZOS)
    img.save(os.path.join(ROOT, "src/main/resources/assets/golfgti/textures/entity/scratches.png"))
    print("wrote scratches.png")


def dirt(rng):
    """Dried mud thrown up by the wheels: a brown film with darker clots and a few clean specks."""
    size = 128
    n = size * SS
    blobs = []
    for _ in range(900):
        r = SS * rng.choice([1, 1, 2, 2, 3, 5, 9, 14])
        tone = rng.uniform(0.7, 1.15)
        colour = (int(96 * tone), int(74 * tone), int(50 * tone), rng.randint(110, 235))
        blobs.append((rng.uniform(0, n), rng.uniform(0, n), r, r * rng.uniform(0.6, 1.5), colour))

    def paint(draw, dx, dy):
        for x, y, rx, ry, colour in blobs:
            draw.ellipse([x + dx - rx, y + dy - ry, x + dx + rx, y + dy + ry], fill=colour)

    img = wrapped(size, paint).filter(ImageFilter.GaussianBlur(SS * 0.8)).resize((size, size), Image.LANCZOS)
    film = Image.new("RGBA", (size, size), (104, 82, 58, 150))
    Image.alpha_composite(film, img).save(os.path.join(ROOT, "src/main/resources/assets/golfgti/textures/entity/dirt.png"))
    print("wrote dirt.png")


def drops(rng):
    """Raindrops on glass: a sheet of sixteen tiles, any of which the renderer puts on any patch of the windscreen."""
    tiles, size, ss = 4, 32, 6
    full = tiles * size * ss
    img = Image.new("RGBA", (full, full), (176, 190, 206, 62))        # the film of water between the drops
    d = ImageDraw.Draw(img)
    for ty in range(tiles):
        for tx in range(tiles):
            for _ in range(rng.randint(5, 8)):
                r = rng.uniform(1.3, 4.2) * ss
                # whole drops only, so that tiles can meet anywhere
                cx = (tx * size + rng.uniform(5.5, size - 5.5)) * ss
                cy = (ty * size + rng.uniform(5.5, size - 7.5)) * ss
                tall = rng.uniform(1.0, 1.5)
                d.ellipse([cx - r, cy - r * tall, cx + r, cy + r * tall], fill=(52, 62, 76, 150))                       # dark rim
                d.ellipse([cx - r * 0.82, cy - r * tall * 0.86, cx + r * 0.82, cy + r * tall * 0.80], fill=(150, 170, 192, 120))
                d.ellipse([cx - r * 0.55, cy + r * tall * 0.05, cx + r * 0.55, cy + r * tall * 0.75], fill=(206, 220, 234, 150))  # light gathered at the foot
                d.ellipse([cx - r * 0.5, cy - r * tall * 0.62, cx - r * 0.05, cy - r * tall * 0.22], fill=(255, 255, 255, 235))   # glint
            for _ in range(rng.randint(8, 14)):
                r = rng.uniform(0.4, 0.9) * ss
                cx = (tx * size + rng.uniform(2, size - 2)) * ss
                cy = (ty * size + rng.uniform(2, size - 2)) * ss
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(196, 210, 226, 150))
    img = img.resize((tiles * size, tiles * size), Image.LANCZOS)
    img.save(os.path.join(ROOT, "src/main/resources/assets/golfgti/textures/entity/drops.png"))
    print("wrote drops.png")


def torn(rng):
    """The ragged edge of ripped sheet steel: bright where it parted, with teeth cut into the top by the alpha.
    It repeats along the tear; the renderer lays it on flaps that stand on the torn edges of the shell."""
    w = h = 64
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = img.load()
    phase = [rng.uniform(0, 6.28) for _ in range(3)]
    spike = [rng.random() for _ in range(w)]
    for x in range(w):
        a = 2 * math.pi * x / w
        tooth = 0.27 + 0.13 * math.sin(3 * a + phase[0]) + 0.08 * math.sin(7 * a + phase[1]) + 0.05 * math.sin(13 * a + phase[2])
        tooth += 0.16 if spike[x] > 0.86 else -0.10 if spike[x] < 0.12 else 0.0
        top = int(h * min(0.55, max(0.02, tooth)))
        for y in range(top, h):
            t = (y - top) / max(1, h - top)
            base = 172 - 108 * min(1.0, t * 1.7) + rng.uniform(-9, 9)
            if rng.random() < 0.07 * (1 - t):
                px[x, y] = (int(base + 16), int(base * 0.78), int(base * 0.58), 255)
            else:
                px[x, y] = (int(base), int(base), int(base + 3), 255)
    img.save(os.path.join(ROOT, "src/main/resources/assets/golfgti/textures/entity/torn.png"))
    print("wrote torn.png")


def main():
    rng = random.Random(1987)
    n = SIZE * SS
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    star(draw, rng, n * 0.34, n * 0.42, n * 0.62, 17)
    star(draw, rng, n * 0.76, n * 0.66, n * 0.36, 11)
    haze = img.filter(ImageFilter.GaussianBlur(SS * 2.5))
    haze.putalpha(haze.getchannel("A").point(lambda a: a // 3))
    img = Image.alpha_composite(haze, img).resize((SIZE, SIZE), Image.LANCZOS)
    img.save(OUT)
    print("wrote", os.path.relpath(OUT, ROOT))
    shards(rng)
    scratches(rng)
    dirt(rng)
    # its own dice, so that adding it left the other textures as they were
    drops(random.Random(7))
    torn(random.Random(31))


if __name__ == "__main__":
    main()
