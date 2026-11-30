#!/usr/bin/env python3
"""
The proving ground: a 224 x 224 block test site built by one command, /function golfgti:proving_ground, around
whoever runs it (stand where its middle should be, on flat ground, with a render distance of 8 chunks or more).

The site is drawn here into a grid of blocks, which is then written out as fill commands to
data/golfgti/function/proving_ground.mcfunction, and as a plan seen from above to docs/proving_ground.png.
Lettering on the ground reads with north at the top. Surfaces are chosen for what the cars make of them (see
GolfEntity.surfaceUnder): concrete is road, coarse dirt and mud are dirt, then gravel, sand, snow and ice.
Cones are acacia fence posts, which a car knocks down rather than crashes into.

Run from the repository root: python3 tools/gen_proving_ground.py   (needs Pillow for the plan)
"""
import math
import os

from PIL import Image

OUT = os.path.join("src", "main", "resources", "data", "golfgti", "function", "proving_ground.mcfunction")
PLAN = os.path.join("docs", "proving_ground.png")
HALF = 112
TOP = 14

ROAD = "minecraft:gray_concrete"
WHITE = "minecraft:white_concrete"
YELLOW = "minecraft:yellow_concrete"
RED = "minecraft:red_concrete"
BLACK = "minecraft:black_concrete"
PAVING = "minecraft:light_gray_concrete"
GRASS = "minecraft:grass_block"
DIRT = "minecraft:coarse_dirt"
CONE = "minecraft:acacia_fence"
SLAB = "minecraft:smooth_stone_slab[type=bottom]"
STONE = "minecraft:stone_bricks"
HAY = "minecraft:hay_block"

world = {}


def put(x, y, z, block):
    if -HALF <= x < HALF and -HALF <= z < HALF:
        world[(x, y, z)] = block


def fill(x0, x1, y0, y1, z0, z1, block):
    for x in range(min(x0, x1), max(x0, x1) + 1):
        for y in range(y0, y1 + 1):
            for z in range(min(z0, z1), max(z0, z1) + 1):
                put(x, y, z, block)


def floor(x0, x1, z0, z1, block):
    fill(x0, x1, 0, 0, z0, z1, block)


FONT = {
    "A": "010101111101101", "B": "110101110101110", "C": "011100100100011", "D": "110101101101110", "E": "111100110100111",
    "F": "111100110100100", "G": "011100101101011", "H": "101101111101101", "I": "111010010010111", "J": "001001001101010",
    "K": "101101110101101", "L": "100100100100111", "M": "101111111101101", "N": "111101101101101", "O": "010101101101010",
    "P": "110101110100100", "Q": "010101101111011", "R": "110101110101101", "S": "011100010001110", "T": "111010010010010",
    "U": "101101101101111", "V": "101101101101010", "W": "101101111111101", "X": "101101010101101", "Y": "101101010010010",
    "Z": "111001010100111", "0": "111101101101111", "1": "010110010010111", "2": "110001010100111", "3": "110001010001110",
    "4": "101101111001001", "5": "111100110001110", "6": "011100110101010", "7": "111001010010010", "8": "010101010101010",
    "9": "010101011001110", "-": "000000111000000", " ": "000000000000000",
}


def text(string, x, z, block=WHITE, scale=1, east=False):
    """
    Letters on the ground from (x, z), their top to the north, five blocks tall. With `east` they are laid for
    somebody driving east instead: tops to the east, running on to the south.
    """
    for i, ch in enumerate(string):
        glyph = FONT[ch]
        for row in range(5):
            for col in range(3):
                if glyph[row * 3 + col] != "1":
                    continue
                for a in range(scale):
                    for b in range(scale):
                        if east:
                            put(x + (4 - row) * scale + a, 0, z + (i * 4 + col) * scale + b, block)
                        else:
                            put(x + (i * 4 + col) * scale + a, 0, z + row * scale + b, block)


def rounded(x, z, half, radius):
    """Distance outside a square with rounded corners, negative inside."""
    qx = abs(x + 0.5) - (half - radius)
    qz = abs(z + 0.5) - (half - radius)
    return math.hypot(max(qx, 0), max(qz, 0)) + min(max(qx, qz), 0) - radius


def dummy(x, z, colour, along_x=True):
    """A parked car to park beside: five blocks long, two wide."""
    body = "minecraft:%s_concrete" % colour
    if along_x:
        fill(x, x + 4, 1, 1, z, z + 1, body)
        fill(x + 1, x + 3, 2, 2, z, z + 1, "minecraft:glass")
    else:
        fill(x, x + 1, 1, 1, z, z + 4, body)
        fill(x, x + 1, 2, 2, z + 1, z + 3, "minecraft:glass")


def ground():
    for x in range(-HALF, HALF):
        for z in range(-HALF, HALF):
            sd = rounded(x, z, 104, 20)
            corner = abs(x + 0.5) > 84 and abs(z + 0.5) > 84
            if abs(sd) <= 5:
                block = ROAD
                if abs(sd) > 4:
                    # Red and white kerbs round the corners, a white line along the straights
                    block = RED if corner and (abs(x) + abs(z)) // 2 % 2 == 0 else WHITE
                elif abs(sd) < 0.5 and not corner and (abs(x) + abs(z)) // 4 % 2 == 0:
                    block = YELLOW
            elif sd > 5:
                block = GRASS
            elif (abs(x + 0.5) <= 92 and abs(z + 0.5) <= 92) or abs(x + 0.5) <= 4 or abs(z + 0.5) <= 4:
                block = ROAD
            else:
                block = GRASS
            put(x, 0, z, block)
            if x in (-HALF, HALF - 1) or z in (-HALF, HALF - 1):
                put(x, 1, z, HAY)
    # Start and finish on the southern straight
    for x in range(0, 2):
        for z in range(100, 108):
            put(x, 0, z, WHITE if (x + z) % 2 == 0 else BLACK)
    text("START", 6, 94)


def crash_lanes():
    """Five lanes east along the north side, 160 blocks of run-up to whatever stands at the end of each."""
    lines = [-92, -87, -82, -77, -72, -67]
    for z in lines:
        floor(-88, 84, z, z, WHITE)
    floor(-84, -84, -92, -67, WHITE)
    wall = 76
    for k in range(1, 16):
        x = wall - 10 * k
        for z in range(-91, -67):
            if z not in lines:
                put(x, 0, z, PAVING)
        if k % 2 == 0:
            label = str(10 * k)
            text(label, x - len(label) * 2 + 1, -98)
    for lane in range(5):
        text(str(lane + 1), -82, lines[lane] + 1, YELLOW, east=True)
    # 1: a rigid wall the whole width of the lane
    fill(wall, wall + 2, 1, 4, -91, -88, "minecraft:obsidian")
    # 2: an offset barrier that takes the left half of the car
    fill(wall, wall + 2, 1, 4, -86, -85, "minecraft:iron_block")
    # 3: a pole
    fill(wall, wall, 1, 5, -80, -80, "minecraft:iron_block")
    # 4: a marked place to park a second car and drive into it
    for x in range(60, 68):
        for z in range(-76, -72):
            if x in (60, 67) or z in (-76, -73):
                put(x, 0, z, YELLOW)
    # 5: a kerb taken at speed, which throws the car over, and sand to land in
    fill(40, 42, 1, 1, -71, -68, STONE)
    floor(46, 83, -71, -68, "minecraft:sand")
    # Whatever gets past stops here
    fill(84, 85, 1, 3, -92, -67, STONE)
    text("1 FULL  2 OFFSET  3 POLE  4 CAR  5 KERB", -88, -65)


def braking():
    """Six strips of different ground behind one braking line, with the distance marked off beside them."""
    names = ["ROAD", "DIRT", "GRAVEL", "SAND", "SNOW", "ICE"]
    blocks = [ROAD, DIRT, "minecraft:gravel", "minecraft:sand", "minecraft:snow_block", "minecraft:packed_ice"]
    lines = [-59 + 6 * i for i in range(7)]
    start = -30
    for i in range(6):
        z = lines[i] + 1
        floor(start + 1, 84, z, z + 4, blocks[i])
        text(names[i], -86, z, YELLOW)
    for z in lines:
        floor(-88, 84, z, z, WHITE)
    floor(start, start, lines[0], lines[-1], RED)
    for d in range(10, 115, 10):
        for z in lines:
            put(start + d, 0, z, YELLOW)
        if d % 20 == 0:
            label = str(d)
            text(label, start + d - len(label) * 2 + 1, -21)
    fill(90, 90, 1, 2, lines[0], lines[-1], HAY)


def handling():
    # Slalom
    floor(-88, -10, -14, -14, WHITE)
    floor(-88, -10, -8, -8, WHITE)
    text("SLALOM", -88, -13)
    for x in range(-58, -12, 10):
        put(x, 1, -11, CONE)
    # Moose test: down one lane, out into the next, and back
    text("MOOSE", -88, -2)
    for x0, z0 in ((-62, -3), (-44, 1), (-26, -3)):
        for x in range(x0, x0 + 13, 4):
            put(x, 1, z0, CONE)
            put(x, 1, z0 + 4, CONE)
    text("PROVING GROUND", -88, 12, YELLOW, scale=2)
    # Skid pad
    for x in range(40, 90):
        for z in range(-20, 28):
            r = math.hypot(x + 0.5 - 64, z + 0.5 - 4)
            if abs(r - 10) < 0.5 or abs(r - 17) < 0.5:
                put(x, 0, z, WHITE)
            elif abs(r - 21) < 0.5:
                put(x, 0, z, YELLOW)
    text("SKID", 57, 2)


def service():
    """The customs workshop and two fuel pumps."""
    floor(8, 34, -14, -4, "golfgti:customs_floor")
    fill(7, 35, 1, 4, -15, -15, PAVING)
    fill(7, 7, 1, 4, -15, -9, PAVING)
    fill(35, 35, 1, 4, -15, -9, PAVING)
    fill(7, 35, 5, 5, -15, -9, SLAB)
    for x in (20, 21, 22):
        put(x, 3, -14, "golfgti:customs_sign[facing=south]")
    put(10, 1, -13, "golfgti:customs_workbench[facing=south]")
    put(32, 1, -13, "golfgti:customs_workbench[facing=south]")
    for x in (12, 21, 30):
        put(x, 4, -12, "minecraft:sea_lantern")
    floor(13, 21, 2, 2, PAVING)
    put(14, 1, 2, "golfgti:fuel_pump[facing=south]")
    put(20, 1, 2, "golfgti:fuel_pump[facing=south]")
    text("SERVICE", 8, 5)


def parking():
    # Parallel parking along a kerb: a tight space, an easy one, and one for a truck
    floor(-90, -20, 28, 31, PAVING)
    fill(-90, -20, 1, 1, 32, 32, SLAB)
    x = -88
    colours = ["blue", "red", "green", "white"]
    for i, gap in enumerate((8, 10, 13, 0)):
        dummy(x, 33, colours[i])
        x += 6
        if gap:
            floor(x, x + gap - 1, 36, 36, WHITE)
            floor(x, x, 33, 36, WHITE)
            floor(x + gap - 1, x + gap - 1, 33, 36, WHITE)
            x += gap
    text("PARALLEL", -88, 39)

    # Bays to reverse into at right angles, with neighbours either side of the third
    text("REVERSE 90", -90, 77)
    fill(-90, -32, 1, 1, 92, 92, SLAB)
    for i in range(11):
        floor(-90 + 4 * i, -90 + 4 * i, 84, 91, WHITE)
    for x in (-44, -38, -32):
        floor(x, x, 82, 91, YELLOW)
    dummy(-85, 86, "orange", along_x=False)
    dummy(-77, 86, "cyan", along_x=False)

    # Angled bays
    text("ANGLE 45", -90, 54)
    floor(-90, -50, 60, 60, WHITE)
    for k in range(8):
        for t in range(8):
            put(-90 + 5 * k + t, 0, 68 - t, WHITE)

    # A garage to back into
    text("GARAGE", -46, 54)
    floor(-39, -36, 61, 70, PAVING)
    fill(-40, -40, 1, 3, 62, 71, "minecraft:bricks")
    fill(-35, -35, 1, 3, 62, 71, "minecraft:bricks")
    fill(-40, -35, 1, 3, 71, 71, "minecraft:bricks")
    fill(-40, -35, 4, 4, 62, 71, SLAB)
    put(-38, 3, 70, "minecraft:sea_lantern")

    # A dead end to turn round in
    text("U TURN", -28, 84)
    fill(-25, -25, 1, 1, 62, 80, SLAB)
    fill(-9, -9, 1, 1, 62, 80, SLAB)
    fill(-25, -9, 1, 1, 80, 80, SLAB)


def column(x, z, halves, block="minecraft:stone"):
    """Ground raised by so many half blocks."""
    for y in range(1, halves // 2 + 1):
        put(x, y, z, block)
    if halves % 2:
        put(x, halves // 2 + 1, z, SLAB)


def offroad():
    for x in range(2, 93):
        for z in range(28, 93):
            patch = (x * 7 + z * 13 + (x * z) % 5) % 9
            put(x, 0, z, GRASS if patch < 3 else DIRT)
    text("OFFROAD", 4, 28, scale=1)

    text("MUD", 8, 35)
    floor(8, 28, 41, 47, "minecraft:mud")
    text("LOGS", 34, 35)
    for x in range(34, 52, 4):
        fill(x, x, 1, 1, 41, 47, "minecraft:spruce_log[axis=z]")
    # Bumps under one side, then the other, to twist the axles
    text("BUMPS", 58, 35)
    for i, x in enumerate(range(58, 88, 3)):
        z0 = 41 if i % 2 == 0 else 45
        fill(x, x, 1, 1, z0, z0 + 2, SLAB)

    # A ford: the bed is half a block down, so the water is shallow enough to keep the engine running
    text("FORD", 8, 51)
    floor(8, 30, 57, 65, "minecraft:smooth_stone_slab[type=bottom,waterlogged=true]")
    text("HILL", 38, 51)
    for z in range(57, 66):
        for i in range(6):
            for x in range(38 + 3 * i, 41 + 3 * i):
                column(x, z, 2 * (i + 1))
        for x in range(56, 62):
            column(x, z, 12)
        for j in range(12):
            column(62 + j, z, 11 - j)

    text("SAND", 8, 69)
    floor(8, 28, 75, 83, "minecraft:sand")
    text("GRAVEL", 32, 69)
    floor(32, 52, 75, 83, "minecraft:gravel")
    # A ramp to jump off, and sand to come down in
    text("JUMP", 58, 69)
    for z in range(75, 84):
        for j in range(8):
            column(58 + j, z, j + 1, STONE)
    floor(72, 91, 75, 83, "minecraft:sand")


def lamps():
    """Lamps let into the ground, so the site can be used at night."""
    for x in range(-HALF + 8, HALF, 16):
        for z in range(-HALF + 8, HALF, 16):
            if world.get((x, 0, z)) in (ROAD, GRASS, DIRT) and (x, 1, z) not in world:
                put(x, 0, z, "minecraft:sea_lantern")


# ------------------------------------------------------------------ writing it out

def rectangles(layer):
    """Covers the cells of one level with rectangles of one block each, greedily."""
    done = set()
    for (x, z) in sorted(layer):
        if (x, z) in done:
            continue
        block = layer[(x, z)]
        x1 = x
        while x1 + 1 - x < 120 and layer.get((x1 + 1, z)) == block and (x1 + 1, z) not in done:
            x1 += 1
        z1 = z
        while all(layer.get((i, z1 + 1)) == block and (i, z1 + 1) not in done for i in range(x, x1 + 1)):
            z1 += 1
        for i in range(x, x1 + 1):
            for j in range(z, z1 + 1):
                done.add((i, j))
        yield x, x1, z, z1, block


def rel(v):
    return "~" if v == 0 else "~%d" % v


def commands():
    out = ["# Generated by tools/gen_proving_ground.py; edit that, not this.",
           "# Builds the proving ground around whoever runs it: /function golfgti:proving_ground"]
    # Clear the air over the site and lay a footing under it, in pieces small enough for one fill each
    for x in range(-HALF, HALF, 48):
        for z in range(-HALF, HALF, 48):
            x1, z1 = min(x + 47, HALF - 1), min(z + 47, HALF - 1)
            out.append("fill %s %s %s %s %s %s minecraft:air" % (rel(x), rel(0), rel(z), rel(x1), rel(TOP - 1), rel(z1)))
    for x in range(-HALF, HALF, 112):
        for z in range(-HALF, HALF, 112):
            out.append("fill %s ~-2 %s %s ~-2 %s minecraft:stone" % (rel(x), rel(z), rel(x + 111), rel(z + 111)))
    levels = {}
    for (x, y, z), block in world.items():
        levels.setdefault(y, {})[(x, z)] = block
    for y in sorted(levels):
        for x0, x1, z0, z1, block in rectangles(levels[y]):
            if x0 == x1 and z0 == z1:
                out.append("setblock %s %s %s %s" % (rel(x0), rel(y - 1), rel(z0), block))
            else:
                out.append("fill %s %s %s %s %s %s %s" % (rel(x0), rel(y - 1), rel(z0), rel(x1), rel(y - 1), rel(z1), block))
    out.append('tellraw @s {"text":"Proving ground built: crash lanes to the north, braking strips, handling and service in the middle, '
               'parking and the off-road park to the south.","color":"gold"}')
    return out


COLOURS = {
    ROAD: (92, 96, 100), WHITE: (236, 236, 232), YELLOW: (240, 196, 30), RED: (190, 44, 40), BLACK: (20, 20, 22), PAVING: (150, 152, 150),
    GRASS: (96, 150, 66), DIRT: (120, 88, 60), CONE: (232, 120, 30), SLAB: (176, 176, 176), STONE: (128, 128, 126), HAY: (196, 164, 40),
    "minecraft:obsidian": (30, 20, 46), "minecraft:iron_block": (214, 214, 214), "minecraft:sand": (222, 208, 160), "minecraft:gravel": (136, 130, 128),
    "minecraft:snow_block": (246, 250, 252), "minecraft:packed_ice": (150, 186, 244), "minecraft:mud": (64, 56, 58), "minecraft:stone": (118, 118, 118),
    "minecraft:bricks": (150, 84, 66), "minecraft:glass": (190, 226, 236), "minecraft:sea_lantern": (190, 236, 226), "golfgti:customs_floor": (58, 60, 66),
    "minecraft:spruce_log[axis=z]": (96, 66, 40), "minecraft:smooth_stone_slab[type=bottom,waterlogged=true]": (64, 110, 220),
}


def plan():
    scale = 4
    image = Image.new("RGB", (2 * HALF * scale, 2 * HALF * scale))
    px = image.load()
    for x in range(-HALF, HALF):
        for z in range(-HALF, HALF):
            y = max(k for k in range(TOP) if (x, k, z) in world)
            block = world[(x, y, z)]
            colour = COLOURS.get(block)
            if colour is None:
                colour = (200, 60, 200) if block.startswith("golfgti:") else {"blue": (50, 70, 170), "red": (170, 40, 40), "green": (70, 110, 40),
                          "white": (220, 220, 220), "orange": (230, 120, 20), "cyan": (20, 140, 150)}.get(block.split(":")[1].split("_")[0], (255, 0, 255))
            shade = min(1.25, 1.0 + 0.05 * y)
            colour = tuple(min(255, int(c * shade)) for c in colour)
            for a in range(scale):
                for b in range(scale):
                    px[(x + HALF) * scale + a, (z + HALF) * scale + b] = colour
    image.save(PLAN, optimize=True)


def main():
    ground()
    crash_lanes()
    braking()
    handling()
    service()
    parking()
    offroad()
    lamps()
    lines = commands()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as out:
        out.write("\n".join(lines) + "\n")
    plan()
    print("proving ground: %d blocks placed by %d commands" % (len(world), len(lines)))


if __name__ == "__main__":
    main()
