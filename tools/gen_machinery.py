#!/usr/bin/env python3
"""Textures for the machinery items: the tow rope and the car trailer (item icon and body texture).

Plain Python, no imaging library: writes PNGs directly. Run from the repository root.
"""
import math
import os
import struct
import zlib

ITEM = "src/main/resources/assets/golfgti/textures/item"
ENTITY = "src/main/resources/assets/golfgti/textures/entity"


def png(path, w, h, px):
    raw = b"".join(b"\x00" + b"".join(bytes(px[y][x]) for x in range(w)) for y in range(h))

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def blank(w, h):
    return [[(0, 0, 0, 0)] * w for _ in range(h)]


def rope_icon():
    px = blank(16, 16)
    # A coil of rope seen from the front, with a hook hanging from its end
    for y in range(16):
        for x in range(16):
            d = math.hypot(x - 7.5, y - 7.0)
            if 3.0 <= d <= 6.6:
                twist = (x + y) % 3
                px[y][x] = [(196, 160, 96, 255), (168, 132, 72, 255), (132, 100, 52, 255)][twist]
    for y in range(11, 16):
        px[y][12] = (150, 150, 158, 255)
    px[15][11] = (150, 150, 158, 255)
    px[15][10] = (110, 110, 120, 255)
    return px


def trailer_icon():
    px = blank(16, 16)
    for x in range(1, 15):
        for y in range(7, 10):
            px[y][x] = (92, 96, 104, 255) if y != 7 else (140, 144, 152, 255)
    for x in (4, 5, 10, 11):
        for y in range(10, 14):
            px[y][x] = (30, 30, 32, 255)
    for x in range(0, 4):
        px[8][x] = (200, 60, 40, 255)
    for x in range(2, 14):
        px[5][x] = (200, 150, 40, 255)
        px[6][x] = (170, 120, 30, 255)
    return px


def trailer_body():
    """Body texture: left half steel plating, right half dark rubber and tarmac-grey ramps."""
    w = h = 32
    px = blank(w, h)
    for y in range(h):
        for x in range(w):
            n = (x * 7 + y * 13) % 5
            if x < 16:
                v = 96 + n * 3 + (8 if y % 8 == 0 else 0)
                px[y][x] = (v, v + 2, v + 8, 255)
            elif y < 16:
                v = 28 + n * 2
                px[y][x] = (v, v, v + 2, 255)
            else:
                v = 150 + n * 4 + (14 if x % 4 == 0 else 0)
                px[y][x] = (v, v, v - 6, 255)
    return px


if __name__ == "__main__":
    png(f"{ITEM}/tow_rope.png", 16, 16, rope_icon())
    png(f"{ITEM}/car_trailer.png", 16, 16, trailer_icon())
    png(f"{ENTITY}/car_trailer.png", 32, 32, trailer_body())
    print("machinery textures written")
