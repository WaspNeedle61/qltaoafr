#!/usr/bin/env python3
"""Draws the shattered-glass overlay used on broken windows.

Run from the repository root:  python3 tools/gen_damage.py
The texture is stretched over each pane by the renderer, so it is one self-contained pane of cracks.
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


if __name__ == "__main__":
    main()
