"""Textures for the village work: the dealer's desk block and the two villager outfits.

Needs Pillow:  /tmp/venv/bin/python tools/gen_village_art.py
Writes into src/main/resources/assets/golfgti/textures/.
"""
import os
import random

from PIL import Image

ROOT = os.path.join(os.path.dirname(__file__), "..", "src", "main", "resources", "assets", "golfgti", "textures")


def save(img, *path):
    p = os.path.join(ROOT, *path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    img.save(p)


def noise(base, spread, rnd):
    return tuple(max(0, min(255, c + rnd.randint(-spread, spread))) for c in base)


def desk():
    rnd = random.Random(7)
    wood = (120, 84, 50)
    # top: dark walnut with a green blotter and a brass lamp
    top = Image.new("RGBA", (16, 16), wood + (255,))
    for x in range(16):
        for y in range(16):
            top.putpixel((x, y), noise(wood, 10, rnd) + (255,))
    for x in range(3, 13):
        for y in range(3, 13):
            top.putpixel((x, y), noise((40, 100, 70), 6, rnd) + (255,))
    for x, y in ((12, 3), (13, 3), (12, 4), (13, 4)):
        top.putpixel((x, y), (214, 176, 60, 255))
    save(top, "block", "dealer_desk_top.png")
    side = Image.new("RGBA", (16, 16))
    for x in range(16):
        for y in range(16):
            side.putpixel((x, y), noise((96, 66, 40), 8, rnd) + (255,))
    for x in range(16):
        side.putpixel((x, 0), (60, 40, 24, 255))
        side.putpixel((x, 15), (60, 40, 24, 255))
    save(side, "block", "dealer_desk_side.png")
    front = side.copy()
    # a brass plate with a key on it
    for x in range(3, 13):
        for y in range(4, 10):
            front.putpixel((x, y), (214, 176, 60, 255) if x in (3, 12) or y in (4, 9) else (232, 200, 90, 255))
    for x, y in ((6, 6), (7, 6), (8, 6), (9, 6), (6, 7), (9, 7)):
        front.putpixel((x, y), (90, 60, 20, 255))
    save(front, "block", "dealer_desk_front.png")


def outfit(name, jacket, shirt, accent, legs=None):
    """Draws on the villager's jacket layer (the 0.5-inflated body box at u=0, v=38)."""
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    rnd = random.Random(name)

    def paint(x0, y0, w, h, colour, spread=6):
        for x in range(x0, x0 + w):
            for y in range(y0, y0 + h):
                img.putpixel((x, y), noise(colour, spread, rnd) + (255,))

    # box: d=6, w=8, h=12 -> top (6,38) 8x6, right (0,44) 6x12, front (6,44) 8x12, left (14,44) 6x12, back (20,44) 8x12
    paint(6, 38, 8, 6, jacket)
    paint(0, 44, 6, 12, jacket)
    paint(6, 44, 8, 12, jacket)
    paint(14, 44, 6, 12, jacket)
    paint(20, 44, 8, 12, jacket)
    if shirt:  # shirt and tie down the front
        paint(9, 44, 2, 7, shirt, 3)
        paint(10, 45, 1, 5, accent, 2)
    if legs:  # belt and bib
        paint(6, 53, 8, 1, accent, 2)
        paint(8, 49, 4, 4, legs, 5)
    # shoulder epaulettes on the arms' outer layer region is left to the base skin
    save(img, "entity", "villager", "profession", name + ".png")


if __name__ == "__main__":
    desk()
    outfit("dealer", (30, 40, 78), (240, 240, 240), (180, 30, 40))
    outfit("mechanic", (36, 84, 160), None, (240, 140, 30), legs=(36, 84, 160))
