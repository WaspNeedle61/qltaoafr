#!/usr/bin/env python3
"""
Race tracks built by a command, like the proving ground: stand where the middle of the site should be, on flat
ground, and run

    /function golfgti:race_track    the Golf-Ring, a circuit of the mod's own
    /function golfgti:monza         the Autodromo Nazionale Monza, to a scale of about one block to four metres

A site is far larger than what is loaded round a player, so it is built in tiles: the command leaves a marker,
keeps the site's chunks loaded, and a scheduled function lays each tile as soon as its ground is there. When the
last one is down the chunks are released and whoever is standing by is put in the pit lane.

Each circuit is given as a list of straights and arcs driven from the start line, clockwise. Two of its straights
are left free and solved for so that the lap closes. From the centre line come the road with its edge lines, kerbs
through the corners, gravel traps on their outsides, barriers, a pit lane with garages, a starting grid under a
gantry, grandstands, braking boards, lamps in the verges and trees. The start line is made of the mod's timing
blocks and two more bands split the lap into sectors, so the cars time their own laps.

Surfaces are chosen for what the cars make of them (see GolfEntity.surfaceUnder): concrete is road, gravel slows
a car down. Barriers are a block and a half high, which a car cannot climb.

Run from the repository root: python3 tools/gen_tracks.py   (needs numpy and Pillow)
"""
import json
import math
import os
import random

import numpy as np
from PIL import Image

from gen_proving_ground import FONT, rectangles, rel

DATA = os.path.join("src", "main", "resources", "data", "golfgti")
ASSETS = os.path.join("src", "main", "resources", "assets", "golfgti")
TILE = 96
TOP = 20
STEP = 0.5
HW = 5.5            # half the width of the road, edge lines included

ROAD = "minecraft:gray_concrete"
WHITE = "minecraft:white_concrete"
YELLOW = "minecraft:yellow_concrete"
RED = "minecraft:red_concrete"
BLACK = "minecraft:black_concrete"
PAVING = "minecraft:light_gray_concrete"
GRASS = "minecraft:grass_block"
GRAVEL = "minecraft:gravel"
SLAB = "minecraft:smooth_stone_slab[type=bottom]"
LAMP = "minecraft:sea_lantern"
GLASS = "minecraft:light_blue_stained_glass"
LINE = "golfgti:timing_line"
SECTOR = "golfgti:timing_sector"


def trace(segments):
    """
    Drives the lap: ("s", length) is a straight, ("r" or "l", radius, degrees) an arc to the right or left; a fourth
    entry names a corner. Straights of length None are solved for. The lap starts at the origin heading west, and
    right is clockwise seen from above. Returns samples of (x, z, heading, curvature) and the named corners.
    """
    free = [i for i, seg in enumerate(segments) if seg[0] == "s" and seg[1] is None]
    assert len(free) == 2, "two free straights close a lap"
    heading = math.pi
    fixed = np.zeros(2)
    directions = {}
    for i, seg in enumerate(segments):
        if seg[0] == "s":
            if seg[1] is None:
                directions[i] = np.array([math.cos(heading), math.sin(heading)])
            else:
                fixed += seg[1] * np.array([math.cos(heading), math.sin(heading)])
        else:
            turn = math.radians(seg[2]) * (1 if seg[0] == "r" else -1)
            chord = 2 * seg[1] * math.sin(abs(turn) / 2)
            fixed += chord * np.array([math.cos(heading + turn / 2), math.sin(heading + turn / 2)])
            heading += turn
    assert abs(heading - math.pi - 2 * math.pi) < 1e-6, "the corners of a clockwise lap add up to 360 degrees, not %.1f" % math.degrees(heading - math.pi)
    lengths = np.linalg.solve(np.array([directions[free[0]], directions[free[1]]]).T, -fixed)
    assert lengths.min() > 20, "free straights came out as %s" % lengths
    solved = {free[0]: float(lengths[0]), free[1]: float(lengths[1])}

    samples, names = [], []
    x = z = 0.0
    heading = math.pi
    for i, seg in enumerate(segments):
        if seg[0] == "s":
            length, k = solved.get(i, seg[1]), 0.0
        else:
            length, k = seg[1] * math.radians(seg[2]), (1 if seg[0] == "r" else -1) / seg[1]
            if len(seg) > 3:
                names.append((len(samples) + int(length / STEP / 2), seg[3]))
        n = max(1, round(length / STEP))
        ds = length / n
        for _ in range(n):
            samples.append((x, z, heading, k))
            mid = heading + k * ds / 2
            x += math.cos(mid) * ds
            z += math.sin(mid) * ds
            heading += k * ds
    assert math.hypot(x, z) < 0.01
    return np.array(samples), names, solved


def smooth(values, blocks):
    """A running mean round the lap, over so many blocks either way."""
    n = int(blocks / STEP)
    kernel = np.ones(2 * n + 1) / (2 * n + 1)
    return np.convolve(np.concatenate([values[-n:], values, values[:n]]), kernel, mode="valid")


class Site:
    def __init__(self, name, title, segments, straight, trees, seed):
        self.name, self.title = name, title
        self.world = {}
        samples, self.names, self.solved = trace(segments)
        # Centre the lap on the site, which is a whole number of tiles
        lo, hi = samples[:, :2].min(0), samples[:, :2].max(0)
        margin = 46
        self.nx = int(math.ceil((hi[0] - lo[0] + 2 * margin) / TILE)) * TILE
        self.nz = int(math.ceil((hi[1] - lo[1] + 2 * margin) / TILE)) * TILE
        self.hx, self.hz = self.nx // 2, self.nz // 2
        shift = -(lo + hi) / 2
        # The main straight lies along a row of blocks
        shift[1] = round(shift[1]) + 0.5 - 0.0
        shift[0] = round(shift[0])
        self.X, self.Z = samples[:, 0] + shift[0], samples[:, 1] + shift[1]
        self.TH, self.K = samples[:, 2], samples[:, 3]
        self.n = len(samples)
        self.length = self.n * STEP
        self.straight = straight
        self.rng = random.Random(seed)
        self.reserved = set()
        self.raster()
        self.surface()
        self.timing()
        self.pits()
        self.boards()
        self.labels()
        self.lamps()
        self.trees(trees)

    # ------------------------------------------------------------ blocks
    def put(self, x, y, z, block):
        if -self.hx <= x < self.hx and -self.hz <= z < self.hz:
            self.world[(x, y, z)] = block
            if y > 0:
                self.reserved.add((x, z))

    def fill(self, x0, x1, y0, y1, z0, z1, block):
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(y0, y1 + 1):
                for z in range(min(z0, z1), max(z0, z1) + 1):
                    self.put(x, y, z, block)

    def text(self, string, x, z, block=WHITE, scale=1, y=0, dry=False):
        """Letters from (x, z), their tops to the north. With dry, only says whether they would all land on grass."""
        cells = []
        for i, ch in enumerate(string):
            glyph = FONT[ch]
            for row in range(5):
                for col in range(3):
                    if glyph[row * 3 + col] == "1":
                        for a in range(scale):
                            for b in range(scale):
                                cells.append((x + (i * 4 + col) * scale + a, z + row * scale + b))
        if dry:
            wide, tall = (len(string) * 4 - 1) * scale, 5 * scale
            return all(self.world.get((i, 0, j)) == GRASS and (i, j) not in self.reserved
                       for i in range(x - 2, x + wide + 2) for j in range(z - 2, z + tall + 2))
        for i, j in cells:
            self.put(i, y, j, block)
        return True

    # ------------------------------------------------------------ the lap
    def raster(self):
        """For every block of the site: how far it is from the centre line, which sample is nearest, which side it is on."""
        self.dist = np.full((self.nx, self.nz), 1e9)
        self.idx = np.zeros((self.nx, self.nz), dtype=np.int32)
        reach = 36
        for i in range(self.n):
            cx, cz = self.X[i] + self.hx, self.Z[i] + self.hz
            x0, x1 = max(0, int(cx) - reach), min(self.nx, int(cx) + reach + 1)
            z0, z1 = max(0, int(cz) - reach), min(self.nz, int(cz) + reach + 1)
            gx, gz = np.meshgrid(np.arange(x0, x1) + 0.5 - cx, np.arange(z0, z1) + 0.5 - cz, indexing="ij")
            d = np.hypot(gx, gz)
            window = self.dist[x0:x1, z0:z1]
            closer = d < window
            window[closer] = d[closer]
            self.idx[x0:x1, z0:z1][closer] = i
        gx, gz = np.meshgrid(np.arange(self.nx) + 0.5 - self.hx, np.arange(self.nz) + 0.5 - self.hz, indexing="ij")
        th = self.TH[self.idx]
        self.right = np.cos(th) * (gz - self.Z[self.idx]) - np.sin(th) * (gx - self.X[self.idx]) > 0

    def at(self, i, offset):
        """The block so far to the right of the centre line at a sample."""
        i %= self.n
        return (int(math.floor(self.X[i] - math.sin(self.TH[i]) * offset)), int(math.floor(self.Z[i] + math.cos(self.TH[i]) * offset)))

    def surface(self):
        corner = (np.abs(self.K) > 0).astype(float)
        self.kerbed = smooth(corner, 4) > 0.2
        # Gravel on the outside of a corner, most of it where the cars run wide on the way out
        tight = np.clip(np.abs(self.K) * 60, 0.5, 1.0)
        self.run_left = smooth(np.roll(corner * (self.K > 0) * tight, int(10 / STEP)), 26) * 30
        self.run_right = smooth(np.roll(corner * (self.K < 0) * tight, int(10 / STEP)), 26) * 30
        self.run_left, self.run_right = np.minimum(self.run_left, 20), np.minimum(self.run_right, 20)
        self.barrier = np.zeros((self.nx, self.nz), dtype=bool)
        for gx in range(self.nx):
            for gz in range(self.nz):
                d, i = self.dist[gx, gz], self.idx[gx, gz]
                x, z = gx - self.hx, gz - self.hz
                s = i * STEP
                run = (self.run_right if self.right[gx, gz] else self.run_left)[i]
                run = 0.0 if run < 3 else run
                wall = HW + 4 + run
                if d <= HW - 1:
                    block = ROAD
                elif d <= HW:
                    block = WHITE
                elif d <= HW + 2 and self.kerbed[i]:
                    block = RED if int(s / 2) % 2 == 0 else WHITE
                elif d <= HW + run:
                    block = GRAVEL
                else:
                    block = GRASS
                    if wall <= d < wall + 1.25:
                        self.barrier[gx, gz] = True
                        if run:
                            # Tyres stacked against the wall behind a gravel trap
                            self.put(x, 1, z, BLACK)
                            self.put(x, 2, z, RED if int(s / 3) % 2 == 0 else WHITE)
                        else:
                            self.put(x, 1, z, PAVING)
                            self.put(x, 2, z, SLAB)
                self.world[(x, 0, z)] = block

    def timing(self):
        """The start line and two sector bands, each four blocks deep so that no car steps over one in a tick."""
        thirds = (self.n // 3, 2 * self.n // 3)
        for gx in range(self.nx):
            for gz in range(self.nz):
                d, i = self.dist[gx, gz], self.idx[gx, gz]
                if d > HW:
                    continue
                if i < 2 / STEP or i >= self.n - 2 / STEP:
                    self.world[(gx - self.hx, 0, gz - self.hz)] = LINE
                elif d <= HW - 1 and any(abs(i - t) < 2 / STEP for t in thirds):
                    self.world[(gx - self.hx, 0, gz - self.hz)] = SECTOR

    def pits(self):
        """
        Along the main straight, which is driven westwards with the pits on the right, to the north: pit lane, garages
        with the race control over them, a tower at the line, the grid under its gantry, and stands across the road.
        """
        xs, zs = int(round(self.X[0])), int(math.floor(self.Z[0]))
        before, after = self.straight
        east, west = xs + before, xs - after
        lane = 14

        def road(x, offset):
            for dz in range(-3, 4):
                z = zs - int(round(offset)) + dz
                self.world[(x, 0, z)] = ROAD
                for y in (1, 2):
                    self.world.pop((x, y, z), None)
                self.reserved.discard((x, z))
                self.reserved.add((x, z))

        blend = 44
        for x in range(west - blend, east + blend + 1):
            t = min(1.0, (east + blend - x) / blend, (x - west + blend) / blend)
            road(x, 6 + (lane - 6) * t * t * (3 - 2 * t))
        for x in range(west, east + 1):
            self.world[(x, 0, zs - lane + 3)] = YELLOW
        self.spawn = (xs + 12, zs - lane)

        # Garages: bays open to the pit lane, a glazed floor above, and the circuit's name on the roof
        g0, g1 = xs - after + 12, xs + before - 12
        zf, zb = zs - lane - 5, zs - lane - 14
        for x in range(g0, g1 + 1):
            for z in range(zb, zs - lane - 3):
                self.world[(x, 0, z)] = PAVING
                self.reserved.add((x, z))
        bay = 8
        for x in range(g0, g1 + 1):
            pillar = (x - g0) % bay == 0 or x == g1
            for z in range(zb, zf + 1):
                back, front = z == zb, z == zf
                for y in range(1, 5):
                    if back or (pillar and (front or (x in (g0, g1)))) or (pillar and z < zf - 5):
                        self.put(x, y, z, WHITE)
                self.put(x, 5, z, "minecraft:smooth_stone")
                for y in range(6, 9):
                    if front:
                        self.put(x, y, z, WHITE if pillar else GLASS)
                    elif back or x in (g0, g1):
                        self.put(x, y, z, WHITE)
                self.put(x, 9, z, "minecraft:smooth_stone")
            if not pillar and (x - g0) % bay == bay // 2:
                self.put(x, 4, zf - 2, LAMP)
            # A painted box in front of each bay, and the team's colour over its door
            self.put(x, 5, zf + 1, RED if (x - g0) // bay % 2 == 0 else BLACK)
            if (x - g0) % bay in (0, 1, bay - 1) or x == g1:
                continue
            self.world[(x, 0, zf + 1)] = WHITE if (x - g0) % bay in (2, bay - 2) else self.world[(x, 0, zf + 1)]
        for x in range(g0, g1 + 1, bay):
            for z in range(zf + 1, zf + 4):
                self.world[(x, 0, z)] = WHITE
        scale = 2 if (len(self.title) * 4 - 1) * 2 < g1 - g0 - 4 else 1
        wide = (len(self.title) * 4 - 1) * scale
        self.text(self.title, (g0 + g1 - wide) // 2, (zb + zf) // 2 - 5 * scale // 2, BLACK, scale, y=9)

        # Race control: a tower behind the garages, level with the line
        for x in range(xs - 3, xs + 4):
            for z in range(zb - 7, zb):
                edge = x in (xs - 3, xs + 3) or z in (zb - 7, zb - 1)
                corner = x in (xs - 3, xs + 3) and z in (zb - 7, zb - 1)
                self.world[(x, 0, z)] = PAVING
                for y in range(1, 17):
                    if edge:
                        self.put(x, y, z, GLASS if y in (13, 14, 15) and not corner else WHITE)
                self.put(x, 17, z, BLACK)
        self.put(xs, 18, zb - 4, LAMP)

        # Grid slots behind the line, staggered left and right; the gantry with its five red lights before them
        for k in range(12):
            x = xs + 5 + 6 * k
            z = zs + (-3 if k % 2 == 0 else 2)
            for dz in range(0, 3):
                self.world[(x, 0, z + dz - 1)] = WHITE
            self.world[(x + 1, 0, z - 1)] = WHITE
            self.world[(x + 1, 0, z + 1)] = WHITE
        for z in (zs - 8, zs + 8):
            self.fill(xs + 3, xs + 3, 1, 7, z, z, PAVING)
        self.fill(xs + 3, xs + 3, 7, 7, zs - 8, zs + 8, BLACK)
        for z in range(zs - 4, zs + 5, 2):
            self.put(xs + 3, 6, z, "minecraft:redstone_block")

        # Stands along the outside of the straight, rising away from the road
        for s0, s1 in ((xs - 58, xs - 6), (xs + 6, xs + 66)):
            for row in range(7):
                z = zs + 13 + row
                for x in range(s0, s1 + 1):
                    aisle = (x - s0) % 13 == 6
                    for y in range(1, row + 2):
                        self.put(x, y, z, "minecraft:stone_bricks" if y <= row else PAVING if aisle else ("minecraft:blue_concrete", RED, YELLOW)[(x - s0) // 13 % 3])
            for x in range(s0, s1 + 1):
                for z in range(zs + 18, zs + 21):
                    self.put(x, 11, z, "minecraft:smooth_stone")
                if (x - s0) % 13 == 0 or x == s1:
                    self.fill(x, x, 8, 10, zs + 20, zs + 20, PAVING)
                self.fill(x, x, 1, 8, zs + 20, zs + 20, "minecraft:stone_bricks")

    def boards(self):
        """Three, two and one posts on the outside of the road count down to each corner that follows a straight."""
        corner = np.abs(self.K) > 0
        for i in range(self.n):
            if not corner[i] or corner[i - 1]:
                continue
            run = int(70 / STEP)
            if corner[(i - run) % self.n:i].any() if i >= run else True:
                continue
            side = -1 if self.K[i] > 0 else 1
            for count, back in ((3, 60), (2, 40), (1, 20)):
                for k in range(count):
                    x, z = self.at(i - int((back + 2 * k) / STEP), side * (HW + 3))
                    if self.world.get((x, 0, z)) == GRASS and (x, 1, z) not in self.world:
                        self.put(x, 1, z, WHITE)
                        self.put(x, 2, z, BLACK if count == 3 else YELLOW if count == 2 else RED)

    def labels(self):
        """Corner names on the grass, where there is room for them, and the circuit's name in the infield."""
        for i, name in self.names:
            wide = len(name) * 4 - 1
            placed = False
            for offset in (30, -30, 38, -38, 46, -46, 56, -56, 66, -66):
                x, z = self.at(i, offset)
                if self.text(name, x - wide // 2, z - 2, dry=True):
                    placed = self.text(name, x - wide // 2, z - 2)
                    for a in range(x - wide // 2 - 1, x + wide // 2 + 2):
                        for b in range(z - 3, z + 4):
                            self.reserved.add((a, b))
                    break
            if not placed:
                print("  no room for the name of", name)

    def lamps(self):
        """Lamps let into the verges either side, so that the track can be driven at night."""
        for i in range(0, self.n, int(12 / STEP)):
            for side in (-1, 1):
                x, z = self.at(i, side * (HW + 2.5))
                if self.world.get((x, 0, z)) in (GRASS, GRAVEL) and (x, 1, z) not in self.world:
                    self.world[(x, 0, z)] = LAMP

    def trees(self, count):
        kinds = (("minecraft:oak_log", "minecraft:oak_leaves[persistent=true]"), ("minecraft:birch_log", "minecraft:birch_leaves[persistent=true]"),
                 ("minecraft:spruce_log", "minecraft:spruce_leaves[persistent=true]"), ("minecraft:oak_log", "minecraft:oak_leaves[persistent=true]"))
        planted = 0
        for _ in range(count * 30):
            if planted == count:
                break
            x, z = self.rng.randrange(-self.hx + 4, self.hx - 4), self.rng.randrange(-self.hz + 4, self.hz - 4)
            if self.dist[x + self.hx, z + self.hz] < HW + 36:
                continue
            if any(self.world.get((x + a, 0, z + b)) != GRASS or (x + a, z + b) in self.reserved for a in range(-3, 4) for b in range(-3, 4)):
                continue
            log, leaves = kinds[self.rng.randrange(len(kinds))]
            height = self.rng.randint(4, 7)
            spruce = "spruce" in log
            for y in range(1, height + 1):
                self.put(x, y, z, log)
            for layer, y in enumerate(range(height - 2 if not spruce else 3, height + 2)):
                top = height + 1 - y
                radius = min(2, top + (0 if spruce else 1)) if not spruce else (2 if top % 2 == 1 and top > 0 else 1 if top else 0)
                if not spruce and top == 0:
                    radius = 1
                for a in range(-radius, radius + 1):
                    for b in range(-radius, radius + 1):
                        if (a, b) != (0, 0) or y > height:
                            if abs(a) + abs(b) < 2 * radius or radius == 0 or (a + b + y) % 2 == 0:
                                self.put(x + a, y, z + b, leaves)
            if spruce:
                self.put(x, height + 2, z, leaves)
            planted += 1

    # ------------------------------------------------------------ output
    def tiles(self):
        for tx in range(-self.hx, self.hx, TILE):
            for tz in range(-self.hz, self.hz, TILE):
                yield tx, tz

    def write(self):
        folder = os.path.join(DATA, "function", self.name)
        os.makedirs(folder, exist_ok=True)
        for old in os.listdir(folder):
            os.remove(os.path.join(folder, old))
        tag = "golfgti_" + self.name
        tiles = list(self.tiles())
        levels = {}
        for (x, y, z), block in self.world.items():
            key = ((x + self.hx) // TILE, (z + self.hz) // TILE)
            levels.setdefault(key, {}).setdefault(y, {})[(x, z)] = block
        total = 0
        for n, (tx, tz) in enumerate(tiles):
            out = ["# Generated by tools/gen_tracks.py; edit that, not this.", "tag @s add gg_%d" % n, "tag @s add gg_busy"]
            for x in range(tx, tx + TILE, 32):
                for z in range(tz, tz + TILE, 32):
                    out.append("fill %s ~ %s %s %s %s minecraft:air" % (rel(x), rel(z), rel(x + 31), rel(TOP - 1), rel(z + 31)))
            out.append("fill %s ~-2 %s %s ~-2 %s minecraft:stone" % (rel(tx), rel(tz), rel(tx + TILE - 1), rel(tz + TILE - 1)))
            mine = levels.get(((tx + self.hx) // TILE, (tz + self.hz) // TILE), {})
            for y in sorted(mine):
                for x0, x1, z0, z1, block in rectangles(mine[y]):
                    if x0 == x1 and z0 == z1:
                        out.append("setblock %s %s %s %s" % (rel(x0), rel(y - 1), rel(z0), block))
                    else:
                        out.append("fill %s %s %s %s %s %s %s" % (rel(x0), rel(y - 1), rel(z0), rel(x1), rel(y - 1), rel(z1), block))
            total += len(out)
            with open(os.path.join(folder, "tile_%d.mcfunction" % n), "w") as f:
                f.write("\n".join(out) + "\n")

        marker = "@e[type=minecraft:marker,tag=%s" % tag
        start = ["# Generated by tools/gen_tracks.py; edit that, not this.",
                 "# Builds %s around whoever runs it: /function golfgti:%s" % (self.title.title(), self.name),
                 "kill %s]" % marker,
                 'summon minecraft:marker ~ ~ ~ {Tags:["golfgti_site","%s"]}' % tag]
        tick = ["# Lays one tile of the site a turn, as soon as the ground it stands on is loaded",
                "tag %s] remove gg_busy" % marker]
        done = ['tellraw @a {"text":"%s is built: %d blocks of lap. You are in the pit lane; the start line times your laps.","color":"gold"}'
                % (self.title.title(), round(self.length))]
        for n, (tx, tz) in enumerate(tiles):
            start.append("forceload add %s %s %s %s" % (rel(tx), rel(tz), rel(tx + TILE - 1), rel(tz + TILE - 1)))
            done.append("forceload remove %s %s %s %s" % (rel(tx), rel(tz), rel(tx + TILE - 1), rel(tz + TILE - 1)))
            corners = " ".join("if loaded %s ~ %s" % (rel(x), rel(z)) for x, z in
                               ((tx, tz), (tx + TILE - 1, tz), (tx, tz + TILE - 1), (tx + TILE - 1, tz + TILE - 1), (tx + TILE // 2, tz + TILE // 2)))
            tick.append("execute as %s,tag=!gg_%d,tag=!gg_busy] at @s %s run function golfgti:%s/tile_%d" % (marker, n, corners, self.name, n))
        start.append('tellraw @s {"text":"Building %s: %d by %d blocks, in %d parts. Stay where you are until it says it is built.","color":"gold"}'
                     % (self.title.title(), self.nx, self.nz, len(tiles)))
        start.append("schedule function golfgti:%s/tick 10t" % self.name)
        tick.append("execute as %s%s] at @s run function golfgti:%s/done" % (marker, "".join(",tag=gg_%d" % n for n in range(len(tiles))), self.name))
        tick.append("execute if entity %s] run schedule function golfgti:%s/tick 3t" % (marker, self.name))
        done.append("tp @a[distance=..48] %s ~ %s 90 0" % (rel(self.spawn[0]), rel(self.spawn[1])))
        done.append("kill @s")
        with open(os.path.join(DATA, "function", self.name + ".mcfunction"), "w") as f:
            f.write("\n".join(start) + "\n")
        with open(os.path.join(folder, "tick.mcfunction"), "w") as f:
            f.write("\n".join(tick) + "\n")
        with open(os.path.join(folder, "done.mcfunction"), "w") as f:
            f.write("\n".join(done) + "\n")
        print("%s: %d x %d blocks, lap of %d, %d blocks placed by %d commands in %d tiles; free straights %s"
              % (self.name, self.nx, self.nz, round(self.length), len(self.world), total, len(tiles),
                 ", ".join("%d" % v for v in self.solved.values())))

    def plan(self, scale=2):
        colours = {ROAD: (88, 90, 94), WHITE: (232, 232, 228), YELLOW: (240, 190, 40), RED: (170, 40, 36), BLACK: (24, 24, 28), PAVING: (150, 150, 146),
                   GRASS: (88, 132, 58), GRAVEL: (196, 180, 140), SLAB: (176, 176, 172), LAMP: (190, 230, 220), GLASS: (120, 170, 210),
                   LINE: (250, 250, 250), SECTOR: (240, 150, 30)}
        image = Image.new("RGB", (self.nx * scale, self.nz * scale))
        px = image.load()
        tops = {}
        for (x, y, z), block in self.world.items():
            if y >= tops.get((x, z), (-1, None))[0]:
                tops[(x, z)] = (y, block)
        for (x, z), (y, block) in tops.items():
            colour = colours.get(block)
            if colour is None:
                colour = (40, 88, 40) if "leaves" in block else (96, 72, 48) if "log" in block else (170, 30, 30) if "redstone" in block \
                    else (60, 80, 170) if "blue" in block else (140, 140, 140)
            for a in range(scale):
                for b in range(scale):
                    px[(x + self.hx) * scale + a, (z + self.hz) * scale + b] = colour
        image.save(os.path.join("docs", "track_%s.png" % self.name), optimize=True)


def block_assets():
    """Textures, models, loot, recipes and names of the two timing blocks."""
    rng = random.Random(4)
    line = Image.new("RGB", (16, 16))
    sector = Image.new("RGB", (16, 16))
    for x in range(16):
        for y in range(16):
            n = rng.randint(-4, 4)
            line.putpixel((x, y), (236 + n, 236 + n, 232 + n) if (x // 4 + y // 4) % 2 == 0 else (26 + n, 26 + n, 30 + n))
            sector.putpixel((x, y), (236 + n, 170 + n, 40) if 6 <= y < 10 and x % 8 < 6 else (72 + n, 76 + n, 80 + n))
    for name, image in (("timing_line", line), ("timing_sector", sector)):
        image.save(os.path.join(ASSETS, "textures", "block", name + ".png"))
        files = {
            os.path.join(ASSETS, "blockstates", name + ".json"): {"variants": {"": {"model": "golfgti:block/" + name}}},
            os.path.join(ASSETS, "models", "block", name + ".json"): {"parent": "minecraft:block/cube_all", "textures": {"all": "golfgti:block/" + name}},
            os.path.join(ASSETS, "models", "item", name + ".json"): {"parent": "golfgti:block/" + name},
            os.path.join(DATA, "loot_table", "blocks", name + ".json"): {"type": "minecraft:block", "pools": [{"rolls": 1, "entries": [
                {"type": "minecraft:item", "name": "golfgti:" + name}], "conditions": [{"condition": "minecraft:survives_explosion"}]}]},
            os.path.join(DATA, "recipe", name + ".json"): {"type": "minecraft:crafting_shaped", "category": "misc", "pattern": ["CDC", "CRC"], "key": {
                "C": {"item": "minecraft:gray_concrete"}, "D": {"item": "minecraft:white_dye" if name == "timing_line" else "minecraft:orange_dye"},
                "R": {"item": "minecraft:redstone"}}, "result": {"id": "golfgti:" + name, "count": 4}},
        }
        for path, content in files.items():
            with open(path, "w") as f:
                json.dump(content, f, indent=2)
                f.write("\n")
    words = {
        "en_us": {"block.golfgti.timing_line": "Timing Line", "block.golfgti.timing_sector": "Sector Marker",
                  "golfgti.msg.lap_start": "Lap started", "golfgti.msg.sector": "Sector %s: %s  (lap so far %s)",
                  "golfgti.msg.lap": "Lap %s: %s  (best %s)", "golfgti.msg.lap_best": "Lap %s: %s, the best yet"},
        "ru_ru": {"block.golfgti.timing_line": "Линия хронометража", "block.golfgti.timing_sector": "Отметка сектора",
                  "golfgti.msg.lap_start": "Круг начат", "golfgti.msg.sector": "Сектор %s: %s  (круг пока %s)",
                  "golfgti.msg.lap": "Круг %s: %s  (лучший %s)", "golfgti.msg.lap_best": "Круг %s: %s, лучший результат"},
    }
    for lang, extra in words.items():
        path = os.path.join(ASSETS, "lang", lang + ".json")
        with open(path, encoding="utf-8") as f:
            table = json.load(f)
        table.update(extra)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(table, f, ensure_ascii=False, indent=2)
            f.write("\n")


# The Golf-Ring: a fast first corner, esses, a hook at the far end, an infield loop, sweepers, a long right-hander
# and a chicane before the last corner.
GOLF_RING = [
    ("s", 120), ("r", 34, 90, "T1"), ("s", 46), ("l", 22, 55), ("r", 22, 55, "ESSES"), ("s", 40),
    ("l", 20, 90), ("s", 24), ("r", 18, 180, "HOOK"), ("s", 70),
    ("r", 26, 90), ("s", 60), ("l", 20, 180, "OMEGA"), ("s", 60), ("r", 26, 90),
    ("s", 50), ("l", 70, 30), ("r", 70, 30, "SWEEPERS"), ("s", 60),
    ("r", 48, 90, "KARUSSELL"), ("s", None), ("l", 18, 45), ("r", 18, 90, "CHICANE"), ("l", 18, 45), ("s", 44),
    ("r", 36, 90, "LAST"), ("s", None),
]

# Monza, clockwise from the line, in metres times F: the Rettifilo chicane, Curva Grande, the Roggia chicane, the two
# Lesmos, down the Serraglio to the Ascari chicane, the back straight and round the Parabolica. The chicanes are
# opened out to the tightest arc the road's width allows. The straight past the pits and the one to the Roggia
# are the two that close the lap.
F = 0.27
MONZA = [
    ("s", 560 * F), ("r", 15, 70), ("l", 15, 70, "RETTIFILO"), ("s", 140 * F),
    ("r", 300 * F, 75, "CURVA GRANDE"), ("s", None), ("l", 16, 45), ("r", 16, 45, "ROGGIA"), ("s", 250 * F),
    ("r", 75 * F, 75, "LESMO 1"), ("s", 170 * F), ("r", 16, 55, "LESMO 2"),
    ("s", 420 * F), ("l", 300 * F, 15), ("s", 380 * F),
    ("l", 17, 40), ("r", 90 * F, 75, "ASCARI"), ("l", 100 * F, 20), ("s", 950 * F),
    ("r", 90 * F, 80), ("r", 220 * F, 75, "PARABOLICA"), ("s", None),
]


def main():
    block_assets()
    for site in (Site("race_track", "GOLF-RING", GOLF_RING, (84, 60), 220, 11), Site("monza", "MONZA", MONZA, (84, 60), 800, 12)):
        site.write()
        site.plan()


if __name__ == "__main__":
    main()
