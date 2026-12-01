#!/usr/bin/env python3
"""
Measures every vehicle's mesh and writes its outline to data/golfgti/collision.json: from tail to nose in slices
half a block long, each with the half width and the height of the bodywork there. The game collides with that
outline (dev.golfgti.entity.VehicleSpec.outline) instead of guessing it from the hitbox, which is only a square
round the cabin.

What counts as bodywork: the shell, its panels, bumpers, a blade or tipper body where it rests, wheels and tracks.
Mirrors, lamps' beams, cabin controls and thin things such as aerials, exhaust stacks and canopy posts do not: a
car is not stopped by its aerial.

Run from the repository root, after tools/gen_assets.py or tools/gen_fleet.py have changed a mesh:
    python3 tools/gen_collision.py
"""
import json
import math
import os

ASSETS = os.path.join("src", "main", "resources", "assets", "golfgti", "models", "entity")
OUT = os.path.join("src", "main", "resources", "data", "golfgti", "collision.json")
FLEET = os.path.join("src", "main", "resources", "data", "golfgti", "fleet.json")
SLICE = 0.5
SKIP = ("lt_", "beam_", "needle_", "pedal_", "steering", "gear_lever", "handbrake", "belt_", "wiper", "mirror_", "wheel", "tyre", "brake",
        "track_pad", "pod", "exhaust")
# Smaller than this both across and along, a face belongs to a rod or a post
THIN = 0.12
ROD = 0.035


def outline(mesh):
    faces = []
    for name, data in mesh["parts"].items():
        if name.startswith(SKIP):
            continue
        for q in range(len(data) // 23):
            pts = [tuple(data[q * 23 + v * 5: q * 23 + v * 5 + 3]) for v in range(4)]
            xs, zs = [p[0] for p in pts], [p[2] for p in pts]
            if max(xs) - min(xs) < THIN and max(zs) - min(zs) < THIN:
                continue
            # A strip narrower than this is the side of a rod, however it leans
            edges = [math.dist(pts[k], pts[(k + 1) % 4]) for k in range(4)]
            if min(edges[0] + edges[2], edges[1] + edges[3]) < 2 * ROD:
                continue
            faces.append(pts)
    anchors = mesh["anchors"]
    radius = anchors.get("wheel_radius", 0.35)
    tyre = max((abs(v) for i, v in enumerate(mesh["parts"].get("tyre", mesh["parts"].get("wheel", [0]))) if i % 23 % 5 == 0 and i % 23 < 20), default=0.1)
    boxes = []
    if "track" in anchors:
        x, y, front, rear, r = anchors["track"]
        pad = max((abs(v) for i, v in enumerate(mesh["parts"].get("track_pad", [0])) if i % 23 % 5 == 0 and i % 23 < 20), default=0.3)
        boxes.append((x + pad, y + r, rear - r, front + r))
    else:
        for wheel in anchors.get("wheels", []):
            boxes.append((abs(wheel[0]) + tyre, wheel[1] + radius, wheel[2] - radius, wheel[2] + radius))
    z_lo = min(min(p[2] for f in faces for p in f), min((b[2] for b in boxes), default=0))
    z_hi = max(max(p[2] for f in faces for p in f), max((b[3] for b in boxes), default=0))
    count = max(1, math.ceil((z_hi - z_lo) / SLICE))
    step = (z_hi - z_lo) / count
    half = [0.0] * count
    top = [0.0] * count

    def note(i, x, y):
        half[i] = max(half[i], abs(x))
        top[i] = max(top[i], y)

    for pts in faces:
        for k in range(4):
            a, b = pts[k], pts[(k + 1) % 4]
            lo, hi = sorted((a[2], b[2]))
            first = max(0, min(count - 1, int((lo - z_lo) / step)))
            last = max(0, min(count - 1, int((hi - z_lo - 1e-9) / step)))
            for i in range(first, last + 1):
                # The stretch of this edge that lies in the slice
                for z in (max(lo, z_lo + i * step), min(hi, z_lo + (i + 1) * step)):
                    t = 0.0 if b[2] == a[2] else (z - a[2]) / (b[2] - a[2])
                    t = max(0.0, min(1.0, t))
                    note(i, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                if a[2] == b[2]:
                    note(i, b[0], b[1])
    for x, y, rear, front in boxes:
        for i in range(count):
            if z_lo + (i + 1) * step > rear and z_lo + i * step < front:
                note(i, x, y)
    # What can be stood on along the middle: the floor of a load bed lies lower than its sides
    deck = [0.0] * count
    for pts in faces:
        # Sampled closely enough that a long roof panel is found in every slice it spans
        n = max(2, math.ceil(max(math.dist(pts[0], pts[2]), math.dist(pts[1], pts[3])) / 0.1))
        grid = [k / n for k in range(n + 1)]
        for s in grid:
            for t in grid:
                x, y, z = (((pts[0][c] * (1 - s) + pts[1][c] * s) * (1 - t) + (pts[3][c] * (1 - s) + pts[2][c] * s) * t) for c in range(3))
                i = max(0, min(count - 1, int((z - z_lo) / step)))
                if abs(x) < 0.4 * half[i]:
                    deck[i] = max(deck[i], y)
    return [[round(z_lo + i * step, 3), round(z_lo + (i + 1) * step, 3), round(half[i], 3), round(top[i], 3), round(deck[i] or top[i], 3)] for i in range(count)]


def main():
    with open(FLEET) as src:
        ids = ["golf_gti"] + [v["id"] for v in json.load(src)["vehicles"]]
    out = {}
    for vehicle in ids:
        with open(os.path.join(ASSETS, vehicle + ".json")) as src:
            out[vehicle] = outline(json.load(src))
        slices = out[vehicle]
        print("%-12s %2d slices  tail %6.2f nose %5.2f  widest %.2f  tallest %.2f" % (
            vehicle, len(slices), slices[0][0], slices[-1][1], max(s[2] for s in slices), max(s[3] for s in slices)))
    with open(OUT, "w") as dst:
        dst.write("{\n" + ",\n".join(' "%s": %s' % (k, json.dumps(v)) for k, v in out.items()) + "\n}\n")


if __name__ == "__main__":
    main()
