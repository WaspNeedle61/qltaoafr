#!/usr/bin/env python3
"""
The racing circuits: the Smaragdring, a circuit of the mod's own, and the Brands Hatch Indy circuit, laid out block
for metre from OpenStreetMap (tools/brands_hatch_osm.json). Each is built by one command, as the proving ground is:

    /function golfgti:smaragdring        /function golfgti:brands_hatch

Stand where the pit lane beside the start line should be. A circuit is far larger than what is loaded round a
player, so the command loads the chunks itself and then builds a piece every tick (function/<id>/step_N.mcfunction),
each around a marker left where the command was given. A second marker stays there for the timing: every tick
function/<id>/tick.mcfunction sees who is on the start line or in a checkpoint and keeps their lap times.

A circuit is described by its centre line. Every block of ground takes its surface from how far it is from that
line and on which side: road, edge line, kerbs where it curves, grass, gravel on the outside of corners, then a
barrier. Surfaces are chosen for what the cars make of them (GolfEntity.surfaceUnder): concrete is road, grass is
dirt, gravel is gravel. Barriers are two blocks high, because a car climbs one.

Run from the repository root: python3 tools/gen_tracks.py   (needs numpy, and Pillow for the plans)
"""
import json
import math
import os
import shutil

import numpy as np
from PIL import Image

from gen_proving_ground import COLOURS as GROUND_COLOURS
from gen_proving_ground import FONT, rectangles, rel

HERE = os.path.dirname(os.path.abspath(__file__))
FUNCTIONS = os.path.join("src", "main", "resources", "data", "golfgti", "function")
TICK_TAG = os.path.join("src", "main", "resources", "data", "minecraft", "tags", "function", "tick.json")
# Set to try the timing on the dev server, which has no players: armour stands are timed instead
PLAYERS = "@e[type=minecraft:armor_stand," if os.environ.get("GOLFGTI_TRACK_TEST") else "@a["

TILE = 48
TOP = 14
STEP = 0.5
REACH = 48
EDGE = 6.0
PIT_EDGE = 3.5

ROAD = "minecraft:gray_concrete"
WHITE = "minecraft:white_concrete"
RED = "minecraft:red_concrete"
BLACK = "minecraft:black_concrete"
YELLOW = "minecraft:yellow_concrete"
PAVING = "minecraft:light_gray_concrete"
GRASS = "minecraft:grass_block"
GRAVEL = "minecraft:gravel"
SLAB = "minecraft:smooth_stone_slab[type=bottom]"
STONE = "minecraft:smooth_stone"
IRON = "minecraft:iron_block"
GLASS = "minecraft:glass"
LANTERN = "minecraft:sea_lantern"
LAMP = "minecraft:redstone_lamp"
FLOOR = "golfgti:customs_floor"

COLOURS = dict(GROUND_COLOURS)
COLOURS.update({
    STONE: (160, 160, 160), LAMP: (120, 70, 40), "minecraft:oak_log": (70, 110, 50), "minecraft:birch_log": (110, 150, 80),
    "minecraft:oak_leaves[persistent=true]": (58, 112, 44), "minecraft:birch_leaves[persistent=true]": (96, 142, 70),
    "minecraft:orange_concrete": (226, 110, 20), "minecraft:green_concrete": (80, 120, 40), "minecraft:blue_concrete": (50, 60, 150),
    "minecraft:lime_concrete": (110, 180, 40), "minecraft:oak_fence": (150, 120, 70),
})


# ------------------------------------------------------------------ the centre line

def chaikin(points, rounds, closed=True):
    """Cuts the corners of a polygon; in the limit a curve through the middle of every side."""
    for _ in range(rounds):
        out = []
        count = len(points)
        for i in range(count if closed else count - 1):
            (ax, az), (bx, bz) = points[i], points[(i + 1) % count]
            out.append((0.75 * ax + 0.25 * bx, 0.75 * az + 0.25 * bz))
            out.append((0.25 * ax + 0.75 * bx, 0.25 * az + 0.75 * bz))
        if not closed:
            out = [points[0]] + out + [points[-1]]
        points = out
    return points


def resample(points, closed=True):
    """Points every STEP along a line."""
    pts = np.array(points + ([points[0]] if closed else []), dtype=float)
    seg = np.hypot(*(pts[1:] - pts[:-1]).T)
    along = np.concatenate([[0.0], np.cumsum(seg)])
    count = int(along[-1] / STEP)
    at = np.arange(count + (0 if closed else 1)) * (along[-1] / count)
    return np.stack([np.interp(at, along, pts[:, 0]), np.interp(at, along, pts[:, 1])], axis=1), along[-1]


def cyclic_filter(values, half, largest):
    out = values.copy()
    total = values.copy()
    for shift in range(1, half + 1):
        for way in (shift, -shift):
            rolled = np.roll(values, way)
            out = np.maximum(out, rolled)
            total += rolled
    return out if largest else total / (2 * half + 1)


def stamp(pts, x0, z0, nx, nz, reach):
    """For every block, how far it is from the line and which point of the line is nearest."""
    dist = np.full((nz, nx), 1e9)
    index = np.zeros((nz, nx), dtype=np.int32)
    span = int(reach) + 2
    for i, (px, pz) in enumerate(pts):
        ax, az = int(math.floor(px)) - x0, int(math.floor(pz)) - z0
        xa, xb = max(ax - span, 0), min(ax + span + 1, nx)
        za, zb = max(az - span, 0), min(az + span + 1, nz)
        if xa >= xb or za >= zb:
            continue
        gx = np.arange(xa, xb) + x0 + 0.5 - px
        gz = np.arange(za, zb) + z0 + 0.5 - pz
        d = np.hypot(gx[None, :], gz[:, None])
        window = dist[za:zb, xa:xb]
        nearer = d < window
        window[nearer] = d[nearer]
        index[za:zb, xa:xb][nearer] = i
    return dist, index


class Site:
    """
    One circuit. `line` and `pit` are in blocks, east and south, with the start line at x = 0 crossed heading east
    and the middle of the pit lane beside it at z = 0; `pit_right` says on which side of the road the pits are.
    """

    def __init__(self, key, short, title, line, pit, pit_right, labels, stand_colours):
        self.key = key
        self.short = short
        self.title = title
        self.pit_right = pit_right
        self.inward = 1 if pit_right else -1
        self.labels = labels
        self.stand_colours = stand_colours
        self.pts, self.length = resample(line)
        self.pit_pts, _ = resample(pit, closed=False)
        self.count = len(self.pts)
        self.start = int(np.argmin(np.hypot(self.pts[:, 0], self.pts[:, 1] + self.inward * 18)))
        self.cz = int(round(self.pts[self.start][1]))
        pad = REACH + 6
        self.x0 = int(math.floor(self.pts[:, 0].min())) - pad
        self.x1 = int(math.ceil(self.pts[:, 0].max())) + pad
        self.z0 = int(math.floor(self.pts[:, 1].min())) - pad
        self.z1 = int(math.ceil(self.pts[:, 1].max())) + pad
        self.ground = {}
        self.objects = {}
        self.late = {}
        self.reserved = set()
        self.wooded = []
        self.gates = []

    # -------------------------------------------------------------- putting blocks

    def inside(self, x, z):
        return self.x0 <= x <= self.x1 and self.z0 <= z <= self.z1

    def put(self, x, y, z, block):
        if self.inside(x, z):
            if y == 0:
                self.ground[(x, z)] = block
            else:
                self.objects[(x, y, z)] = block

    def fill(self, xa, xb, ya, yb, za, zb, block):
        for x in range(min(xa, xb), max(xa, xb) + 1):
            for z in range(min(za, zb), max(za, zb) + 1):
                for y in range(ya, yb + 1):
                    self.put(x, y, z, block)

    def reserve(self, xa, xb, za, zb, margin=2):
        for x in range(min(xa, xb) - margin, max(xa, xb) + margin + 1):
            for z in range(min(za, zb) - margin, max(za, zb) + margin + 1):
                self.reserved.add((x, z))

    def clear_column(self, x, z):
        for y in range(1, TOP):
            self.objects.pop((x, y, z), None)

    # -------------------------------------------------------------- the ground

    def survey(self):
        pts, count = self.pts, self.count
        ahead = np.roll(pts, -16, axis=0) - pts
        behind = pts - np.roll(pts, 16, axis=0)
        turn = np.arctan2(behind[:, 0] * ahead[:, 1] - behind[:, 1] * ahead[:, 0], (behind * ahead).sum(axis=1))
        # Positive where the road turns right
        self.bend = cyclic_filter(turn / (16 * STEP), 12, False)
        tangent = np.roll(pts, -2, axis=0) - np.roll(pts, 2, axis=0)
        self.tangent = tangent / np.hypot(*tangent.T)[:, None]
        runoff = np.clip(650 * np.abs(self.bend) - 2.5, 0, 16)
        self.runoff = {}
        for right in (True, False):
            # Room to run off is on the outside: to the left of a right-hander
            side = np.where((self.bend < 0) == right, runoff, 0.0)
            self.runoff[right] = cyclic_filter(cyclic_filter(side, 50, True), 30, False)
        nx, nz = self.x1 - self.x0 + 1, self.z1 - self.z0 + 1
        self.dist, self.index = stamp(pts, self.x0, self.z0, nx, nz, REACH)
        self.pit_dist, _ = stamp(self.pit_pts, self.x0, self.z0, nx, nz, 20)
        # Three, two, one: posts on the barriers before the corners that are braked for
        self.posts = {}
        hard = np.maximum(self.runoff[True], self.runoff[False]) > 7
        calm = cyclic_filter(np.abs(self.bend), 40, True)
        for i in range(count):
            if hard[i] and not hard[i - 1] and calm[(i - 150) % count] < 1 / 250:
                for n in (1, 2, 3):
                    for k in range(-1, 2):
                        self.posts[(i - int(50 * n / STEP) + k) % count] = n

    def lay(self):
        pts, count = self.pts, self.count
        far = int(100 / STEP)
        for zi in range(self.z1 - self.z0 + 1):
            for xi in range(self.x1 - self.x0 + 1):
                x, z = self.x0 + xi, self.z0 + zi
                d = self.dist[zi, xi]
                dp = self.pit_dist[zi, xi]
                if d > REACH:
                    if dp <= PIT_EDGE:
                        self.ground[(x, z)] = ROAD
                    elif dp <= 7:
                        self.ground[(x, z)] = PAVING
                    else:
                        self.wooded.append((x, z, 0.5))
                    continue
                i = int(self.index[zi, xi])
                tx, tz = self.tangent[i]
                right = tx * (z + 0.5 - pts[i][1]) - tz * (x + 0.5 - pts[i][0]) > 0
                bend = abs(self.bend[i])
                runoff = self.runoff[right][i]
                wall_at = EDGE + 7 + runoff
                along = i * STEP
                block = GRASS
                if d <= EDGE - 1:
                    block = ROAD
                elif d <= EDGE:
                    block = WHITE
                elif dp <= PIT_EDGE:
                    block = ROAD
                elif d <= EDGE + 2 and bend > 1 / 160:
                    block = RED if int(along / 2) % 2 == 0 else WHITE
                elif dp < 16 and right == self.pit_right:
                    # Between the road and the pit lane: a wall where they are far enough apart for one
                    block = PAVING if dp <= 7 else GRASS
                    if abs((d - EDGE) - (dp - PIT_EDGE)) <= 0.8 and min(d - EDGE, dp - PIT_EDGE) >= 2:
                        block = PAVING
                        self.fill(x, x, 1, 2, z, z, WHITE if int(along / 4) % 2 == 0 else PAVING)
                elif dp <= 7:
                    block = PAVING
                elif d < wall_at + 1.5:
                    wall = d >= wall_at
                    if not wall and d > EDGE + 2.5:
                        # Where two stretches of road lie side by side the barrier runs between them
                        for ox, oz in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
                            if 0 <= zi + oz < self.dist.shape[0] and 0 <= xi + ox < self.dist.shape[1] and self.dist[zi + oz, xi + ox] <= REACH:
                                gap = abs(int(self.index[zi + oz, xi + ox]) - i)
                                if min(gap, count - gap) > far:
                                    wall = True
                    if wall:
                        tyres = runoff > 2.5
                        colour = (RED if int(along / 3) % 2 == 0 else WHITE) if tyres else PAVING
                        self.fill(x, x, 1, 2, z, z, colour)
                        if i in self.posts and d < wall_at + 1.0:
                            self.fill(x, x, 3, 2 + self.posts[i], z, z, YELLOW)
                        elif int(along) % 14 == 0 and d < wall_at + 0.8:
                            self.put(x, 3, z, LANTERN)
                    elif runoff > 2.5 and d > EDGE + 2.5:
                        block = GRAVEL
                elif d >= wall_at + 4:
                    self.wooded.append((x, z, 1.0))
                self.ground[(x, z)] = block

    def text(self, string, x, z, block=WHITE, scale=1):
        """Letters on the grass from (x, z), their top to the north; nothing is written over anything else."""
        for i, ch in enumerate(string):
            glyph = FONT[ch]
            for row in range(5):
                for col in range(3):
                    if glyph[row * 3 + col] == "1":
                        for a in range(scale):
                            for b in range(scale):
                                px, pz = x + (i * 4 + col) * scale + a, z + row * scale + b
                                if self.ground.get((px, pz)) == GRASS and (px, 1, pz) not in self.objects:
                                    self.ground[(px, pz)] = block
        self.reserve(x, x + len(string) * 4 * scale, z, z + 5 * scale)

    def board(self, string, x, top, z, step):
        """Letters standing up, on a black board: read from the side on which `step` runs to the right."""
        width = len(string) * 4 + 1
        for k in range(width):
            self.fill(x + k * step, x + k * step, top - 6, top, z, z, BLACK)
        for i, ch in enumerate(string):
            glyph = FONT[ch]
            for row in range(5):
                for col in range(3):
                    if glyph[row * 3 + col] == "1":
                        self.put(x + (1 + i * 4 + col) * step, top - 1 - row, z, WHITE)

    def names(self):
        for name, at, right in self.labels:
            i = int(np.argmin(np.hypot(self.pts[:, 0] - at[0], self.pts[:, 1] - at[1])))
            tx, tz = self.tangent[i]
            out = EDGE + 7 + self.runoff[right][i] + 10
            nx, nz = (-tz, tx) if right else (tz, -tx)
            cx, cz = self.pts[i][0] + nx * out, self.pts[i][1] + nz * out
            # Pushed on outwards until it is clear of the barrier at both ends
            width = len(name) * 4 - 1
            for _ in range(30):
                x, z = int(round(cx - width / 2)), int(round(cz - 2))
                cells = [(x + a, z + b) for a in range(0, width + 1, 2) for b in (0, 2, 4)]
                if all(self.inside(px, pz) and self.ground.get((px, pz)) == GRASS and (px, 1, pz) not in self.objects for px, pz in cells):
                    break
                cx, cz = cx + nx * 2, cz + nz * 2
            self.text(name, x, z)

    # -------------------------------------------------------------- the start, the pits, the stands

    def start_line(self):
        cz = self.cz
        for x in (0, 1):
            for z in range(cz - 6, cz + 6):
                if self.ground.get((x, z)) in (ROAD, WHITE):
                    self.ground[(x, z)] = WHITE if (x + z) % 2 == 0 else BLACK
        # The grid: ten places, staggered
        for place in range(10):
            x = -5 - 7 * place
            z = cz + (-4 if place % 2 == 0 else 1)
            for k in range(4):
                self.paint(x, z + k)
            for k in (1, 2):
                self.paint(x - k, z)
                self.paint(x - k, z + 3)
        # A gantry over the line with the five start lights, and a button on each leg to set them going
        self.lights = []
        for side in (-1, 1):
            self.fill(0, 0, 1, 8, cz + side * 8, cz + side * 8, IRON)
            self.late[(0, 2, cz + side * 9)] = "minecraft:stone_button[face=wall,facing=%s]" % ("south" if side > 0 else "north")
        self.buttons = [(0, 2, cz - 9), (0, 2, cz + 9)]
        self.fill(0, 0, 8, 8, cz - 7, cz + 7, BLACK)
        for k in range(5):
            z = cz - 4 + 2 * k if self.pit_right else cz + 4 - 2 * k
            self.put(0, 7, z, LAMP)
            self.lights.append((0, 8, z))
        self.reserve(0, 0, cz - 9, cz + 9)
        # Timing: the line itself, across the road and the pit lane, and a checkpoint a third and two thirds round
        pit = self.inward * 4
        self.gates.append((0, min(cz - self.inward * 7, pit), 3, abs(pit - (cz - self.inward * 7))))
        for part in (1, 2):
            px, pz = self.pts[(self.start + part * self.count // 3) % self.count]
            self.gates.append((int(round(px)) - 8, int(round(pz)) - 8, 16, 16))

    def paint(self, x, z):
        if self.ground.get((x, z)) == ROAD:
            self.ground[(x, z)] = WHITE

    def pits(self):
        """Garages along the pit lane with the customs workbenches in them, fuel pumps out in front, and a tower."""
        inward = self.inward
        facing = "north" if inward > 0 else "south"
        xa, xb = -49, 28
        lane = [p[1] for p in self.pit_pts if xa - 4 <= p[0] <= xb + 4]
        deepest = max(lane) if inward > 0 else min(lane)
        front = int(round(deepest + inward * (PIT_EDGE + 7)))
        back = front + inward * 9
        # The apron between the lane and the garages
        for x in range(xa - 6, xb + 7):
            for k in range(0, 30):
                z = front - inward * k
                if self.pit_dist[z - self.z0, x - self.x0] <= PIT_EDGE or self.dist[z - self.z0, x - self.x0] <= EDGE + 2:
                    break
                self.ground[(x, z)] = PAVING
                self.clear_column(x, z)
        for x in range(xa, xb + 1):
            for z in range(min(front, back), max(front, back) + 1):
                self.ground[(x, z)] = FLOOR
                self.clear_column(x, z)
                self.put(x, 5, z, SLAB)
        self.fill(xa, xb, 1, 4, back, back, PAVING)
        bay = 0
        for x in range(xa, xb + 1, 7):
            self.fill(x, x, 1, 4, front, back, PAVING)
            self.fill(x, x, 1, 5, front, front, RED if bay % 2 == 0 else WHITE)
            if x < xb:
                self.put(x + 3, 5, front + inward * 4, LANTERN)
                self.put(x + 4, 5, front + inward * 4, LANTERN)
                if bay % 2 == 0:
                    self.put(x + 3, 1, back - inward * 2, "golfgti:customs_workbench[facing=%s]" % facing)
                    for k in (2, 3, 4):
                        self.put(x + k, 3, back - inward, "golfgti:customs_sign[facing=%s]" % facing)
                else:
                    self.put(x, 1, front - inward, "golfgti:fuel_pump[facing=%s]" % facing)
            bay += 1
        # Race control over the end by the line, glazed all round
        ta, tb = xb - 14, xb
        self.fill(ta, tb, 5, 5, front, back, STONE)
        for x in range(ta, tb + 1):
            for z in range(min(front, back), max(front, back) + 1):
                edge = x in (ta, tb) or z in (front, back)
                corner = x in (ta, tb) and z in (front, back)
                if edge:
                    self.fill(x, x, 6, 9, z, z, PAVING if corner else GLASS)
                self.put(x, 10, z, STONE)
        self.put(ta + 7, 10, front + inward * 4, LANTERN)
        # The name of the circuit along the roof, facing the road
        string = self.title.upper()
        width = len(string) * 4 + 1
        middle = (xa + ta) // 2
        step = -1 if inward > 0 else 1
        self.board(string, middle - step * (width // 2), 12, front, step)
        self.reserve(xa - 6, xb + 6, front - inward * 12, back, 3)
        self.pit_front = front

    def grandstand(self):
        """Opposite the pits: eight rows under a roof."""
        out = -self.inward
        xa, xb = -44, 44
        reach = [p[1] for p in self.pts if xa <= p[0] <= xb and abs(p[1] - self.cz) < 40]
        outer = min(reach) if out < 0 else max(reach)
        first = int(round(outer + out * (EDGE + 7 + 5)))
        for x in range(xa, xb + 1):
            for k in range(1, 4):
                if self.ground.get((x, first - out * k)) == GRASS and (x, 1, first - out * k) not in self.objects:
                    self.ground[(x, first - out * k)] = PAVING
            for row in range(8):
                z = first + out * row
                self.ground[(x, z)] = PAVING
                self.clear_column(x, z)
                aisle = (x - xa) % 22 == 0
                self.fill(x, x, 1, row + 1, z, z, STONE)
                if not aisle:
                    self.put(x, row + 1, z, self.stand_colours[(row + (x - xa) // 22) % 2])
            z = first + out * 8
            self.ground[(x, z)] = PAVING
            self.clear_column(x, z)
            self.fill(x, x, 1, 12, z, z, STONE if (x - xa) % 11 == 0 else PAVING)
            for row in range(2, 9):
                self.put(x, 12, first + out * row, SLAB)
            if (x - xa) % 11 == 5:
                self.put(x, 12, first + out * 5, LANTERN)
        self.reserve(xa, xb, first - out * 4, first + out * 8, 3)

    def marshals(self):
        """A marshals' post behind the barrier every so often, on the side away from the pits."""
        right = not self.pit_right
        for i in range(int(90 / STEP), self.count, int(170 / STEP)):
            tx, tz = self.tangent[i]
            out = EDGE + 7 + self.runoff[right][i] + 5
            nx, nz = (-tz, tx) if right else (tz, -tx)
            x, z = int(round(self.pts[i][0] + nx * out)), int(round(self.pts[i][1] + nz * out))
            cells = [(x + a, z + b) for a in (-1, 0, 1) for b in (-1, 0, 1)]
            if any((c in self.reserved) or self.ground.get(c) != GRASS or (c[0], 1, c[1]) in self.objects for c in cells):
                continue
            for cx, cz in cells:
                self.put(cx, 1, cz, "minecraft:orange_concrete")
                if (cx - x) and (cz - z):
                    self.fill(cx, cx, 2, 3, cz, cz, "minecraft:oak_fence")
                self.put(cx, 4, cz, SLAB)
            self.reserve(x - 1, x + 1, z - 1, z + 1)

    def trees(self):
        taken = set()
        for x, z, share in self.wooded:
            roll = (x * 73856093 ^ z * 19349663) % 1000
            if roll >= 14 * share or (x, z) in self.reserved or (x // 6, z // 6) in taken:
                continue
            if not (self.inside(x - 3, z - 3) and self.inside(x + 3, z + 3)) or self.ground.get((x, z)) != GRASS:
                continue
            if any((x + a, y, z + b) in self.objects for a in range(-3, 4) for b in range(-3, 4) for y in (1, 2)):
                continue
            taken.add((x // 6, z // 6))
            kind = "birch" if roll % 3 == 0 else "oak"
            height = 4 + roll % 3
            leaves = "minecraft:%s_leaves[persistent=true]" % kind
            for y in range(height - 1, height + 2):
                reach = 2 if y < height + 1 else 1
                for a in range(-reach, reach + 1):
                    for b in range(-reach, reach + 1):
                        if abs(a) + abs(b) < 2 * reach or (roll + a + b) % 2:
                            self.put(x + a, y, z + b, leaves)
            self.put(x, height + 2, z, leaves)
            self.fill(x, x, 1, height, z, z, "minecraft:%s_log" % kind)

    def build(self):
        self.survey()
        self.lay()
        self.start_line()
        self.pits()
        self.grandstand()
        self.names()
        self.marshals()
        self.trees()

    # -------------------------------------------------------------- writing it out

    def path(self, name):
        return "golfgti:%s/%s" % (self.key, name)

    def marker(self, kind):
        return "@e[type=minecraft:marker,tag=golfgti_%s_%s,limit=1]" % (kind, self.key)

    def players(self, *conditions):
        return PLAYERS + ",".join(conditions) + "]"

    def score(self, name):
        return "gg_%s_%s" % (self.short, name)

    def tiles(self):
        for x in range(self.x0, self.x1 + 1, TILE):
            for z in range(self.z0, self.z1 + 1, TILE):
                yield x, min(x + TILE - 1, self.x1), z, min(z + TILE - 1, self.z1)

    def forceload(self, verb):
        out = []
        for x in range(self.x0, self.x1 + 1, 224):
            for z in range(self.z0, self.z1 + 1, 224):
                out.append("forceload %s %s %s %s %s" % (verb, rel(x), rel(z), rel(min(x + 223, self.x1)), rel(min(z + 223, self.z1))))
        return out

    def write(self, name, lines):
        target = os.path.join(FUNCTIONS, self.key, name + ".mcfunction") if name else os.path.join(FUNCTIONS, self.key + ".mcfunction")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w") as out:
            out.write("\n".join(["# Generated by tools/gen_tracks.py; edit that, not this."] + lines) + "\n")
        return len(lines)

    def functions(self):
        shutil.rmtree(os.path.join(FUNCTIONS, self.key), ignore_errors=True)
        key, title = self.key, self.title
        radius = int(max(abs(self.x0), abs(self.x1), abs(self.z0), abs(self.z1)) * 1.3) + 40
        near = "distance=..%d" % radius
        tiles = list(self.tiles())
        seconds = len(tiles) // 20 + 3
        total = 0
        scores = [self.score(n) for n in ("cp", "time", "last", "best", "laps")]
        total += self.write("", [
            "# Builds %s with the pit lane beside the start line where it is run: /function golfgti:%s" % (title, key),
            "kill @e[type=minecraft:marker,tag=golfgti_build_%s]" % key,
            "kill @e[type=minecraft:marker,tag=golfgti_timer_%s]" % key,
        ] + ["scoreboard objectives add %s dummy" % s for s in scores + ["gg_math"]] + [
            'execute align xyz run summon minecraft:marker ~ ~ ~ {Tags:["golfgti_build_%s"]}' % key,
        ] + self.forceload("add") + [
            'tellraw @s {"text":"Building %s, %d by %d blocks. It takes about %d seconds once the ground is loaded.","color":"gold"}'
            % (title, self.x1 - self.x0 + 1, self.z1 - self.z0 + 1, seconds),
            "schedule function %s 20t" % self.path("step_0"),
        ])
        build = self.marker("build")
        levels = {}
        for (x, y, z), block in self.objects.items():
            levels.setdefault(y, {})[(x, z)] = block
        for n, (xa, xb, za, zb) in enumerate(tiles):
            lines = ["fill %s ~ %s %s %s %s minecraft:air" % (rel(xa), rel(za), rel(xb), rel(TOP - 1), rel(zb)),
                     "fill %s ~-2 %s %s ~-2 %s minecraft:stone" % (rel(xa), rel(za), rel(xb), rel(zb)),
                     "fill %s ~-1 %s %s ~-1 %s %s" % (rel(xa), rel(za), rel(xb), rel(zb), GRASS)]
            here = lambda cell: xa <= cell[0] <= xb and za <= cell[1] <= zb
            layers = [(0, {c: b for c, b in self.ground.items() if here(c) and b != GRASS})]
            layers += [(y, {c: b for c, b in levels[y].items() if here(c)}) for y in sorted(levels)]
            layers += [(y, {(x, z): b}) for (x, y, z), b in sorted(self.late.items()) if here((x, z))]
            for y, layer in layers:
                for x0, x1, z0, z1, block in rectangles(layer):
                    if x0 == x1 and z0 == z1:
                        lines.append("setblock %s %s %s %s" % (rel(x0), rel(y - 1), rel(z0), block))
                    else:
                        lines.append("fill %s %s %s %s %s %s %s" % (rel(x0), rel(y - 1), rel(z0), rel(x1), rel(y - 1), rel(z1), block))
            total += self.write("part_%d" % n, lines)
            # A piece is built only once all of its ground is loaded; until then the step waits and tries again
            step = []
            for x in sorted(set(list(range(xa, xb + 1, 16)) + [xb])):
                for z in sorted(set(list(range(za, zb + 1, 16)) + [zb])):
                    step.append("execute as %s at @s unless loaded %s ~ %s run return run schedule function %s 10t"
                                % (build, rel(x), rel(z), self.path("step_%d" % n)))
            step.append("execute as %s at @s run function %s" % (build, self.path("part_%d" % n)))
            if n % 10 == 0:
                step.append('execute as %s at @s run title @a[distance=..96] actionbar {"text":"%s: %d of %d pieces","color":"gold"}'
                            % (build, title, n, len(tiles)))
            step.append("schedule function %s 1t" % self.path("step_%d" % (n + 1) if n + 1 < len(tiles) else "finish"))
            total += self.write("step_%d" % n, step)

        timer = self.marker("timer")
        total += self.write("finish", [
            "execute as %s at @s run function %s" % (build, self.path("open")),
        ])
        total += self.write("open", self.forceload("remove") + [
            "# The chunk the timing marker is in stays loaded, so that laps are timed however far round the driver is",
            "forceload add ~ ~",
            'summon minecraft:marker ~ ~ ~ {Tags:["golfgti_timer_%s"]}' % key,
            "scoreboard players set #lights_%s gg_math 0" % key,
            'tellraw @a[distance=..128] ["",{"text":"%s is open. ","color":"gold"},{"text":"You are in the pit lane by the start line, which is crossed '
            'heading east. Laps are timed from the line; a button on either leg of the gantry starts the lights."}]' % title,
            "kill @s",
        ])
        total += self.write("timing_off", [
            "# Stops the timing of %s and lets go of the chunk it kept loaded: /function golfgti:%s/timing_off" % (title, key),
            "execute as %s at @s run forceload remove ~ ~" % timer,
            "kill @e[type=minecraft:marker,tag=golfgti_timer_%s]" % key,
        ])

        cp, time, last, best, laps = scores

        def gate(g):
            return "positioned %s ~-1 %s" % (rel(g[0]), rel(g[1])), "dx=%d,dy=6,dz=%d" % (g[2], g[3])

        line, first, second = self.gates
        tick = [
            "# Run every tick at the timing marker of %s (see tracks_tick)" % title,
            "scoreboard players add %s %s 1" % (self.players("scores={%s=1..}" % cp), time),
            "execute %s as %s run function %s" % (gate(line)[0], self.players(gate(line)[1]), self.path("line")),
            "execute %s as %s run scoreboard players set @s %s 2" % (gate(first)[0], self.players(gate(first)[1], "scores={%s=1}" % cp), cp),
            "execute %s as %s run scoreboard players set @s %s 3" % (gate(second)[0], self.players(gate(second)[1], "scores={%s=2}" % cp), cp),
            "# Whoever leaves the circuit is no longer timed",
            "execute as %s unless entity @s[%s] run scoreboard players set @s %s 0" % (self.players("scores={%s=1..}" % cp), near, cp),
            "execute as %s run function %s" % (self.players("scores={%s=1..}" % cp), self.path("readout")),
        ]
        for x, y, z in self.buttons:
            tick.append("execute if block %s %s %s minecraft:stone_button[powered=true] run function %s" % (rel(x), rel(y - 1), rel(z), self.path("lights")))
        total += self.write("tick", tick)
        total += self.write("line", [
            "# A driver on the start line: a lap is finished if both checkpoints were passed, and the clock starts",
            "execute if score @s %s matches 3 run function %s" % (cp, self.path("lap")),
            "execute if score @s %s matches 1..2 if score @s %s matches 100.. run function %s" % (cp, time, self.path("begin")),
            "execute unless score @s %s matches 1.. run function %s" % (cp, self.path("begin")),
        ])
        total += self.write("begin", [
            "scoreboard players set @s %s 0" % time,
            "scoreboard players set @s %s 1" % cp,
        ])
        clock = '{"score":{"name":"#m","objective":"gg_math"}},":",{"score":{"name":"#s10","objective":"gg_math"}},{"score":{"name":"#s1","objective":"gg_math"}},' \
                '".",{"score":{"name":"#c10","objective":"gg_math"}},{"score":{"name":"#c1","objective":"gg_math"}}'
        total += self.write("lap", [
            "scoreboard players operation @s %s = @s %s" % (last, time),
            "execute unless score @s %s matches 1.. run scoreboard players operation @s %s = @s %s" % (best, best, time),
            "scoreboard players operation @s %s < @s %s" % (best, time),
            "scoreboard players add @s %s 1" % laps,
            "scoreboard players operation #t gg_math = @s %s" % best,
            "function golfgti:track_clock",
            "scoreboard players operation #bm gg_math = #m gg_math",
            "scoreboard players operation #bs10 gg_math = #s10 gg_math",
            "scoreboard players operation #bs1 gg_math = #s1 gg_math",
            "scoreboard players operation #bc10 gg_math = #c10 gg_math",
            "scoreboard players operation #bc1 gg_math = #c1 gg_math",
            "scoreboard players operation #t gg_math = @s %s" % last,
            "function golfgti:track_clock",
            'tellraw @a[%s] ["",{"text":"%s  ","color":"gold"},{"selector":"@s"},"  lap ",{"score":{"name":"@s","objective":"%s"}},"  ",%s,'
            '{"text":"   best ","color":"gray"},{"score":{"name":"#bm","objective":"gg_math"},"color":"gray"},{"text":":","color":"gray"},'
            '{"score":{"name":"#bs10","objective":"gg_math"},"color":"gray"},{"score":{"name":"#bs1","objective":"gg_math"},"color":"gray"},{"text":".","color":"gray"},'
            '{"score":{"name":"#bc10","objective":"gg_math"},"color":"gray"},{"score":{"name":"#bc1","objective":"gg_math"},"color":"gray"}]'
            % (near, title, laps, clock),
            "execute at @s run playsound minecraft:block.note_block.pling master @s ~ ~ ~ 1 1.6",
            "function %s" % self.path("begin"),
        ])
        total += self.write("readout", [
            "scoreboard players operation #t gg_math = @s %s" % time,
            "function golfgti:track_clock",
            'title @s actionbar ["",{"text":"%s  ","color":"gold"},%s]' % (title, clock),
        ])

        # The start lights: five reds a second apart, then out after a wait nobody can count on
        total += self.write("start", [
            "# Starts the lights of %s from anywhere: /function golfgti:%s/start" % (title, key),
            "execute as %s at @s run function %s" % (timer, self.path("lights")),
        ])
        dark = ["setblock %s %s %s %s" % (rel(x), rel(y - 1), rel(z), BLACK) for x, y, z in self.lights]
        total += self.write("lights", [
            "execute if score #lights_%s gg_math matches 1 run return 0" % key,
            "scoreboard players set #lights_%s gg_math 1" % key,
        ] + dark + [
            'tellraw @a[%s] {"text":"%s: the start lights come on in eight seconds.","color":"gold"}' % (near, title),
        ] + ["schedule function %s %dt" % (self.path("light_%d" % n), 140 + 20 * n) for n in range(1, 6)] + [
            "schedule function %s 241t" % self.path("lights_hold"),
        ])
        for n, (x, y, z) in enumerate(self.lights, 1):
            total += self.write("light_%d" % n, [
                "execute as %s at @s run setblock %s %s %s minecraft:redstone_block" % (timer, rel(x), rel(y - 1), rel(z)),
                "execute as %s at @s as @a[%s] at @s run playsound minecraft:block.note_block.bit master @s ~ ~ ~ 1 0.8" % (timer, near),
            ])
        total += self.write("lights_hold", [
            "execute store result storage golfgti:track wait int 1 run random value 20..70",
            "function %s with storage golfgti:track" % self.path("lights_wait"),
        ])
        total += self.write("lights_wait", [
            "$schedule function %s $(wait)t" % self.path("lights_out"),
        ])
        total += self.write("lights_out", ["execute as %s at @s run %s" % (timer, c) for c in dark] + [
            "execute as %s at @s as @a[%s] at @s run playsound minecraft:block.note_block.bit master @s ~ ~ ~ 1 1.6" % (timer, near),
            'execute as %s at @s run title @a[%s] actionbar {"text":"GO","color":"green","bold":true}' % (timer, near),
            "scoreboard players set #lights_%s gg_math 0" % key,
        ])
        return total

    def plan(self):
        scale = 2
        nx, nz = self.x1 - self.x0 + 1, self.z1 - self.z0 + 1
        image = Image.new("RGB", (nx * scale, nz * scale))
        px = image.load()
        tops = {}
        for (x, y, z), block in self.objects.items():
            if y > tops.get((x, z), (0, None))[0]:
                tops[(x, z)] = (y, block)
        for x in range(self.x0, self.x1 + 1):
            for z in range(self.z0, self.z1 + 1):
                y, block = tops.get((x, z), (0, self.ground.get((x, z), GRASS)))
                colour = COLOURS.get(block, (200, 60, 200) if block.startswith("golfgti:") else (150, 150, 150))
                shade = min(1.25, 1.0 + 0.03 * y)
                colour = tuple(min(255, int(c * shade)) for c in colour)
                for a in range(scale):
                    for b in range(scale):
                        px[(x - self.x0) * scale + a, (z - self.z0) * scale + b] = colour
        image.save(os.path.join("docs", self.key + ".png"), optimize=True)


# ------------------------------------------------------------------ the two circuits

def placed(line, pit, start, pit_right):
    """Moves a circuit so that the start line is at x = 0 and the pit lane beside it at z = 0, east being ahead."""
    sx, sz = start
    nearest = min(range(len(pit)), key=lambda i: abs(pit[i][0] - sx) + (0 if abs(pit[i][0] - sx) < 30 else 1e6))
    a, b = pit[max(nearest - 1, 0)], pit[min(nearest + 1, len(pit) - 1)]
    pz = a[1] + (b[1] - a[1]) * (sx - a[0]) / (b[0] - a[0]) if b[0] != a[0] else a[1]
    move = lambda pts: [(x - sx, z - pz) for x, z in pts]
    return move(line), move(pit)


def smaragdring():
    """
    The mod's own circuit, run anticlockwise: a long start straight, a fast first corner, an S, the Nordkurve onto
    the back straight, two lefts into the infield, a right-hand hairpin and the long Zielkurve back to the line.
    """
    corners = [(-170, 120), (-70, 120), (70, 120), (170, 120), (235, 115), (235, 35), (170, 15), (195, -45), (225, -100), (175, -140),
               (60, -135), (-40, -135), (-110, -135), (-150, -100), (-125, -55), (-20, -60), (75, -65), (120, -15), (75, 35), (-40, 25),
               (-150, 20), (-235, 25), (-235, 115)]
    line = chaikin(corners, 4)
    pit = chaikin([(-118, 120), (-104, 118), (-72, 102), (-40, 102), (50, 102), (82, 102), (106, 118), (118, 120)], 3, closed=False)
    labels = [("ERSTE", (215, 100), True), ("S-KURVE", (182, -15), True), ("NORDKURVE", (205, -120), True), ("GEGENGERADE", (10, -135), True),
              ("WALDKURVE", (-140, -90), True), ("HAARNADEL", (100, -15), False), ("ZIELKURVE", (-225, 80), True)]
    line, pit = placed(line, pit, (10, 120), False)
    labels = [(n, (x - 10, z - 102), r) for n, (x, z), r in labels]
    return Site("smaragdring", "sr", "Smaragdring", line, pit, False, labels, ("minecraft:green_concrete", WHITE))


def brands_hatch():
    """
    The Indy circuit of Brands Hatch as OpenStreetMap has it, a block to the metre, turned so that the start line
    on the Brabham Straight is crossed heading east. It is laid flat: the real one climbs and falls 30 metres.
    """
    with open(os.path.join(HERE, "brands_hatch_osm.json")) as source:
        data = json.load(source)
    line = []
    named = []
    for way in data["circuit"]:
        points = [tuple(p) for p in way["points"]]
        if way["name"]:
            named.append((way["name"], points[len(points) // 2]))
        line += points[:-1]
    pit = [tuple(p) for p in data["pit_lane"]["points"]]
    # The line is put 180 metres down the Brabham Straight, level with the pits
    straight = [tuple(p) for p in data["circuit"][0]["points"]]
    run = 0.0
    for a, b in zip(straight, straight[1:]):
        step = math.dist(a, b)
        if run + step >= 180:
            t = (180 - run) / step
            start = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            angle = -math.atan2(b[1] - a[1], b[0] - a[0])
            break
        run += step
    turn = lambda p: (p[0] * math.cos(angle) - p[1] * math.sin(angle), p[0] * math.sin(angle) + p[1] * math.cos(angle))
    line, pit, start = [turn(p) for p in line], [turn(p) for p in pit], turn(start)
    named = [(n, turn(p)) for n, p in named]
    line, pit = chaikin(line, 2), chaikin(pit, 2, closed=False)
    sx = start[0]
    line, pit_moved = placed(line, pit, start, True)
    dz = pit_moved[0][1] - pit[0][1]
    # Every corner is named on the grass outside it; the two straights on the side away from the pits
    outside = {"Paddock Hill": False, "Druids Bend": False, "Graham Hill Bend": True, "Cooper Straight": True, "Surtees": True, "McLaren": False,
               "Clark Curve": False, "Brabham Straight": False, "Hailwoods Hill": False}
    labels = [(n.upper(), (x - sx, z + dz), outside[n]) for n, (x, z) in named if n in outside]
    return Site("brands_hatch", "bh", "Brands Hatch", line, pit_moved, True, labels, ("minecraft:blue_concrete", WHITE))


def shared():
    """The clock, and the one function that runs every tick."""
    with open(os.path.join(FUNCTIONS, "track_clock.mcfunction"), "w") as out:
        out.write("\n".join([
            "# Generated by tools/gen_tracks.py; edit that, not this.",
            "# Ticks in #t become minutes, seconds and hundredths in #m, #s10, #s1, #c10 and #c1",
            "scoreboard players set #5 gg_math 5",
            "scoreboard players set #10 gg_math 10",
            "scoreboard players set #100 gg_math 100",
            "scoreboard players set #6000 gg_math 6000",
            "scoreboard players operation #t gg_math *= #5 gg_math",
            "scoreboard players operation #m gg_math = #t gg_math",
            "scoreboard players operation #m gg_math /= #6000 gg_math",
            "scoreboard players operation #t gg_math %= #6000 gg_math",
            "scoreboard players operation #s1 gg_math = #t gg_math",
            "scoreboard players operation #s1 gg_math /= #100 gg_math",
            "scoreboard players operation #s10 gg_math = #s1 gg_math",
            "scoreboard players operation #s10 gg_math /= #10 gg_math",
            "scoreboard players operation #s1 gg_math %= #10 gg_math",
            "scoreboard players operation #t gg_math %= #100 gg_math",
            "scoreboard players operation #c10 gg_math = #t gg_math",
            "scoreboard players operation #c10 gg_math /= #10 gg_math",
            "scoreboard players operation #c1 gg_math = #t gg_math",
            "scoreboard players operation #c1 gg_math %= #10 gg_math",
        ]) + "\n")


def main():
    sites = [smaragdring(), brands_hatch()]
    shared()
    tick = ["# Generated by tools/gen_tracks.py; edit that, not this.", "# Every tick: the timing of each circuit that has been built"]
    for site in sites:
        site.build()
        count = site.functions()
        site.plan()
        tick.append("execute as @e[type=minecraft:marker,tag=golfgti_timer_%s] at @s run function golfgti:%s/tick" % (site.key, site.key))
        print("%-13s %5.0f blocks round, site %d x %d, %d commands in %d pieces, gates %s" % (
            site.key, site.length, site.x1 - site.x0 + 1, site.z1 - site.z0 + 1, count, len(list(site.tiles())), site.gates))
    with open(os.path.join(FUNCTIONS, "tracks_tick.mcfunction"), "w") as out:
        out.write("\n".join(tick) + "\n")
    os.makedirs(os.path.dirname(TICK_TAG), exist_ok=True)
    with open(TICK_TAG, "w") as out:
        json.dump({"values": ["golfgti:tracks_tick"]}, out, indent=2)
        out.write("\n")


if __name__ == "__main__":
    main()
