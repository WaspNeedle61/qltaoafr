"""Village buildings: a car dealership and a Golf Customs workshop in the palettes of the five
vanilla village types. Writes structure templates to
src/main/resources/data/golfgti/structure/village/<type>/{dealership,customs}.nbt.

Frame used while building: x runs away from the street (the street is at x=0, to the west),
z runs across the plot, y=0 is the ground layer and y=1 the first walkable layer. The
single jigsaw block sits at (0,1,6) facing west, like the vanilla houses' entrances.

Run: python3 tools/gen_village.py   (no dependencies besides the standard library)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import nbtio
from nbtio import Byte, Float, IntArray

OUT = os.path.join(os.path.dirname(__file__), "..", "src", "main", "resources", "data", "golfgti", "structure", "village")
DATA_VERSION = 3955  # 1.21.1

# name of the structure template -> its size
SIZES = {"dealership": (17, 12, 13), "customs": (16, 12, 13)}

PALETTES = {
    "plains": dict(
        roof="gable", base="minecraft:cobblestone", floor="minecraft:polished_andesite",
        paving="minecraft:stone_bricks", stripe="minecraft:white_concrete", wall="minecraft:oak_planks",
        frame="minecraft:oak_log", trim="minecraft:spruce_planks", roofblock="minecraft:spruce_planks",
        stair="minecraft:spruce_stairs", slab="minecraft:spruce_slab", door="minecraft:oak_door",
        fence="minecraft:oak_fence", counter="minecraft:spruce_planks", counter_stair="minecraft:spruce_stairs",
        carpet="minecraft:red_carpet", village="minecraft:plains",
        cars=[("golf_gti", 0xB3141F), ("estate", 0x2E5E9E)], inside="coupe", inside_color=0xE0C020, workshop_car=("golf_gti", 0x1C1C1C),
    ),
    "desert": dict(
        roof="flat", base="minecraft:sandstone", floor="minecraft:smooth_sandstone",
        paving="minecraft:cut_sandstone", stripe="minecraft:white_concrete", wall="minecraft:cut_sandstone",
        frame="minecraft:chiseled_sandstone", trim="minecraft:smooth_sandstone", roofblock="minecraft:smooth_sandstone",
        stair="minecraft:sandstone_stairs", slab="minecraft:sandstone_slab", door="minecraft:jungle_door",
        fence="minecraft:sandstone_wall", counter="minecraft:smooth_sandstone", counter_stair="minecraft:sandstone_stairs",
        carpet="minecraft:orange_carpet", village="minecraft:desert",
        cars=[("pickup", 0xC9A227), ("coupe", 0xB3141F)], inside="golf_gti", inside_color=0xF0F0F0, workshop_car=("saloon", 0x7A5230),
    ),
    "savanna": dict(
        roof="flat", base="minecraft:cobblestone", floor="minecraft:smooth_stone",
        paving="minecraft:stone", stripe="minecraft:white_concrete", wall="minecraft:acacia_planks",
        frame="minecraft:acacia_log", trim="minecraft:white_terracotta", roofblock="minecraft:acacia_planks",
        stair="minecraft:acacia_stairs", slab="minecraft:acacia_slab", door="minecraft:acacia_door",
        fence="minecraft:acacia_fence", counter="minecraft:acacia_planks", counter_stair="minecraft:acacia_stairs",
        carpet="minecraft:orange_carpet", village="minecraft:savanna",
        cars=[("pickup", 0xD2691E), ("saloon", 0x2E7D32)], inside="estate", inside_color=0xB3141F, workshop_car=("pickup", 0x3A3A3A),
    ),
    "snowy": dict(
        roof="gable", base="minecraft:cobblestone", floor="minecraft:polished_diorite",
        paving="minecraft:packed_ice", stripe="minecraft:white_concrete", wall="minecraft:spruce_planks",
        frame="minecraft:spruce_log", trim="minecraft:stripped_spruce_log", roofblock="minecraft:snow_block",
        stair="minecraft:spruce_stairs", slab="minecraft:spruce_slab", door="minecraft:spruce_door",
        fence="minecraft:spruce_fence", counter="minecraft:stripped_spruce_log", counter_stair="minecraft:spruce_stairs",
        carpet="minecraft:blue_carpet", village="minecraft:snowy",
        cars=[("estate", 0x1F4E8C), ("crew_pickup", 0xB3141F)], inside="saloon", inside_color=0xE8E8E8, workshop_car=("estate", 0x2E5E9E),
    ),
    "taiga": dict(
        roof="gable", base="minecraft:mossy_cobblestone", floor="minecraft:stone_bricks",
        paving="minecraft:gravel", stripe="minecraft:white_concrete", wall="minecraft:spruce_planks",
        frame="minecraft:spruce_log", trim="minecraft:dark_oak_planks", roofblock="minecraft:dark_oak_planks",
        stair="minecraft:dark_oak_stairs", slab="minecraft:dark_oak_slab", door="minecraft:spruce_door",
        fence="minecraft:spruce_fence", counter="minecraft:dark_oak_planks", counter_stair="minecraft:dark_oak_stairs",
        carpet="minecraft:green_carpet", village="minecraft:taiga",
        cars=[("pickup", 0x2E7D32), ("saloon", 0x8A8A8A)], inside="coupe", inside_color=0xB3141F, workshop_car=("pickup", 0xB3141F),
    ),
}

OPPOSITE = {"north": "south", "south": "north", "east": "west", "west": "east"}


class Plan:
    def __init__(self, name, pal):
        self.name = name
        self.pal = pal
        self.size = SIZES[name]
        self.blocks = {}
        self.entities = []

    def put(self, x, y, z, block, props=None, nbt=None):
        sx, sy, sz = self.size
        assert 0 <= x < sx and 0 <= y < sy and 0 <= z < sz, (self.name, x, y, z, block)
        self.blocks[(x, y, z)] = (block, props or {}, nbt)

    def fill(self, x0, x1, y0, y1, z0, z1, block, props=None):
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                for z in range(z0, z1 + 1):
                    self.put(x, y, z, block, props)

    def clear(self, x0, x1, y0, y1, z0, z1):
        self.fill(x0, x1, y0, y1, z0, z1, "minecraft:air")

    def stairs(self, x, y, z, facing, half="bottom", block=None):
        self.put(x, y, z, block or self.pal["stair"], {"facing": facing, "half": half, "shape": "straight", "waterlogged": "false"})

    def door(self, x, y, z, facing, hinge="left"):
        d = self.pal["door"]
        self.put(x, y, z, d, {"facing": facing, "half": "lower", "hinge": hinge, "open": "false", "powered": "false"})
        self.put(x, y + 1, z, d, {"facing": facing, "half": "upper", "hinge": hinge, "open": "false", "powered": "false"})

    def log(self, x, y0, y1, z, axis="y"):
        for y in range(y0, y1 + 1):
            self.put(x, y, z, self.pal["frame"], {"axis": axis} if "log" in self.pal["frame"] else None)

    def post(self, x, y, z):
        f = self.pal["fence"]
        props = {"north": "false", "south": "false", "east": "false", "west": "false", "waterlogged": "false"}
        if f.endswith("_wall"):
            props = {"up": "true", "north": "none", "south": "none", "east": "none", "west": "none", "waterlogged": "false"}
        self.put(x, y, z, f, props)

    def lantern(self, x, y, z, hanging):
        self.put(x, y, z, "minecraft:lantern", {"hanging": "true" if hanging else "false", "waterlogged": "false"})

    def jigsaw(self):
        self.put(0, 1, 6, "minecraft:jigsaw", {"orientation": "west_up"}, {
            "id": "minecraft:jigsaw", "name": "minecraft:building_entrance", "target": "minecraft:building_entrance",
            "pool": "minecraft:empty", "joint": "aligned", "final_state": "minecraft:air"})

    def car(self, spec, color, x, y, z, yaw, owner=True):
        nbt = {"id": "golfgti:" + spec, "Switches": 2048, "Color": color,
               "Rotation": nbtio.Typed(5, [Float(yaw), Float(0.0)]), "PersistenceRequired": Byte(1)}
        if owner:
            nbt["Owner"] = IntArray([0, 0, 0, 0])  # nobody's key fits a showroom car
        self.entities.append((x, y, z, nbt))

    def villager(self, profession, x, y, z, yaw, level, xp):
        nbt = {"id": "minecraft:villager", "Xp": xp, "PersistenceRequired": Byte(1),
               "VillagerData": {"level": level, "profession": profession, "type": self.pal["village"]},
               "Rotation": nbtio.Typed(5, [Float(yaw), Float(0.0)])}
        self.entities.append((x, y, z, nbt))

    def to_nbt(self):
        palette, index = [], {}
        out = []
        for (x, y, z), (block, props, nbt) in sorted(self.blocks.items(), key=lambda kv: (kv[0][1], kv[0][0], kv[0][2])):
            key = (block, tuple(sorted(props.items())))
            if key not in index:
                index[key] = len(palette)
                entry = {"Name": block}
                if props:
                    entry["Properties"] = dict(props)
                palette.append(entry)
            b = {"pos": nbtio.Typed(3, [x, y, z]), "state": index[key]}
            if nbt:
                b["nbt"] = nbt
            out.append(b)
        ents = []
        for x, y, z, nbt in self.entities:
            ents.append({"pos": nbtio.Typed(6, [float(x), float(y), float(z)]),
                         "blockPos": nbtio.Typed(3, [int(x), int(y), int(z)]), "nbt": nbt})
        return {"DataVersion": DATA_VERSION, "size": nbtio.Typed(3, list(self.size)), "palette": palette,
                "blocks": nbtio.Typed(10, out), "entities": nbtio.Typed(10, ents)}


def roof(p, x0, x1, z0, z1, wall_top):
    """Roof over the walls (x0..x1, z0..z1, walls up to wall_top). Gable ridges run along x."""
    pal = p.pal
    # ceiling
    p.fill(x0, x1, wall_top + 1, wall_top + 1, z0, z1, pal["wall"])
    if pal["roof"] == "flat":
        p.fill(x0 - 1, x1 + 1, wall_top + 1, wall_top + 1, z0 - 1, z1 + 1, pal["roofblock"])
        top = wall_top + 2
        for x in range(x0 - 1, x1 + 2):
            for z in range(z0 - 1, z1 + 2):
                if x in (x0 - 1, x1 + 1) or z in (z0 - 1, z1 + 1):
                    p.put(x, top, z, pal["slab"], {"type": "bottom", "waterlogged": "false"})
        return
    mid = (z0 + z1) // 2
    steps = mid - z0 + 1  # stair rows each side, from the overhang (z0-1) to just below the ridge
    for k in range(steps):
        y = wall_top + 1 + k
        for x in range(x0 - 1, x1 + 2):
            p.stairs(x, y, z0 - 1 + k, "south", block=pal["stair"])
            p.stairs(x, y, z1 + 1 - k, "north", block=pal["stair"])
    ridge_y = wall_top + 1 + steps
    for x in range(x0 - 1, x1 + 2):
        p.put(x, ridge_y, mid, pal["slab"], {"type": "bottom", "waterlogged": "false"})
    # gable ends
    for x in (x0, x1):
        for k in range(1, steps):
            y = wall_top + 1 + k
            for z in range(z0 + k, z1 - k + 1):
                p.put(x, y, z, pal["wall"])


def forecourt(p, x1, zmax):
    """Paved apron from the street to x1 with painted bays."""
    pal = p.pal
    p.fill(0, x1, 0, 0, 0, zmax, pal["paving"])
    # kerb-line stripe along the street edge is left out so the street joins flush


def dealership(pal):
    p = Plan("dealership", pal)
    X0, X1, Z0, Z1 = 7, 15, 2, 10  # building walls
    forecourt(p, 6, 12)
    # bays for the display cars: painted outline on the paving
    for z0 in (1, 9):
        for x in range(1, 7):
            p.put(x, 0, z0, pal["stripe"]); p.put(x, 0, z0 + 2, pal["stripe"])
        p.put(1, 0, z0 + 1, pal["stripe"]); p.put(6, 0, z0 + 1, pal["stripe"])
    # delivery bay in the middle of the forecourt (stripes only)
    for z in (4, 8):
        for x in range(2, 6):
            p.put(x, 0, z, pal["stripe"])
    # building: foundation and floor
    p.fill(X0, X1 + 0, 0, 0, Z0, Z1, pal["base"])
    p.fill(X0 + 1, X1 - 1, 0, 0, Z0 + 1, Z1 - 1, pal["floor"])
    # walls
    p.fill(X0, X1, 1, 4, Z0, Z0, pal["wall"]); p.fill(X0, X1, 1, 4, Z1, Z1, pal["wall"])
    p.fill(X0, X0, 1, 4, Z0, Z1, pal["wall"]); p.fill(X1, X1, 1, 4, Z0, Z1, pal["wall"])
    for x, z in ((X0, Z0), (X0, Z1), (X1, Z0), (X1, Z1)):
        p.log(x, 1, 4, z)
    for z in (4, 8):
        p.log(X0, 1, 4, z)
    p.clear(X0 + 1, X1 - 1, 1, 4, Z0 + 1, Z1 - 1)
    # glass front
    for z in range(Z0 + 1, Z1):
        if z == 6:
            continue
        for y in (1, 2, 3):
            p.put(X0, y, z, "minecraft:glass_pane", {"north": "false", "south": "false", "east": "false", "west": "false", "waterlogged": "false"})
    for z in range(Z0 + 1, Z1):
        p.put(X0, 4, z, pal["trim"])
    p.door(X0, 1, 6, "west")
    p.put(X0, 3, 6, "minecraft:glass_pane", {"north": "false", "south": "false", "east": "false", "west": "false", "waterlogged": "false"})
    # side windows
    for x in (10, 12):
        for z in (Z0, Z1):
            for y in (2, 3):
                p.put(x, y, z, "minecraft:glass_pane", {"north": "false", "south": "false", "east": "false", "west": "false", "waterlogged": "false"})
    roof(p, X0, X1, Z0, Z1, 4)
    # interior: carpet from the door to the counter, counter, shelves, lights
    p.fill(8, 12, 1, 1, 6, 8, pal["carpet"])
    for z in range(5, 10):
        if z == 7:
            p.put(12, 1, z, "golfgti:dealer_desk", {"facing": "west"})
        else:
            p.put(12, 1, z, pal["counter"])
    p.lantern(12, 2, 5, False); p.lantern(12, 2, 9, False)
    for z in range(4, 11):
        if z in (7,):
            continue
        p.put(14, 1, z, "minecraft:bookshelf"); p.put(14, 2, z, "minecraft:bookshelf")
    p.put(14, 1, 7, "minecraft:barrel", {"facing": "up", "open": "false"})
    for z in (4, 8):
        p.lantern(10, 4, z, True)
    p.lantern(13, 4, 7, True)
    p.put(9, 1, 9, "minecraft:potted_azalea_bush" if pal["village"] != "minecraft:desert" else "minecraft:potted_cactus")
    # lamp posts on the forecourt corners
    for z in (0, 12):
        p.post(6, 1, z)
        p.post(6, 2, z)
        p.lantern(6, 3, z, False)
    p.jigsaw()
    # people and cars
    p.villager("golfgti:dealer", 13.5, 1, 7.5, 90.0, 2, 10)
    (s1, c1), (s2, c2) = pal["cars"]
    p.car(s1, c1, 3.5, 1.0, 2.5, 270.0)
    p.car(s2, c2, 3.5, 1.0, 10.5, 270.0)
    p.car(pal["inside"], pal["inside_color"], 10.5, 1.0, 4.5, 90.0)
    return p


def customs(pal):
    p = Plan("customs", pal)
    X0, X1, Z0, Z1 = 5, 14, 2, 10
    forecourt(p, 4, 12)
    for z in (4, 8):
        for x in range(1, 4):
            p.put(x, 0, z, pal["stripe"])
    # pump island
    for z in (1, 11):
        p.put(3, 1, z, "golfgti:fuel_pump", {"facing": "south" if z == 1 else "north"})
        p.put(3, 0, z, pal["base"])
    p.fill(X0, X1, 0, 0, Z0, Z1, pal["base"])
    p.fill(X0 + 1, X1 - 1, 0, 0, Z0 + 1, Z1 - 1, pal["floor"])
    p.fill(7, 11, 0, 0, 4, 8, "golfgti:customs_floor")
    p.fill(X0, X1, 1, 4, Z0, Z0, pal["wall"]); p.fill(X0, X1, 1, 4, Z1, Z1, pal["wall"])
    p.fill(X0, X0, 1, 4, Z0, Z1, pal["wall"]); p.fill(X1, X1, 1, 4, Z0, Z1, pal["wall"])
    for x, z in ((X0, Z0), (X0, Z1), (X1, Z0), (X1, Z1)):
        p.log(x, 1, 4, z)
    p.clear(X0 + 1, X1 - 1, 1, 4, Z0 + 1, Z1 - 1)
    # roller door: opening z=4..8, shutter half rolled down (iron bars at y=3), housing above
    p.clear(X0, X0, 1, 3, 4, 8)
    for z in range(4, 9):
        p.put(X0, 3, z, "minecraft:iron_bars", {"north": "true" if z > 4 else "false", "south": "true" if z < 8 else "false", "east": "false", "west": "false", "waterlogged": "false"})
        p.put(X0, 4, z, "minecraft:iron_block")
    p.put(X0, 4, 3, pal["trim"]); p.put(X0, 4, 9, pal["trim"])
    # side door
    p.clear(X0, X0, 1, 2, 3, 3)
    p.door(X0, 1, 3, "west", hinge="right")
    # windows
    for x in (8, 11):
        for y in (2, 3):
            p.put(x, y, Z0, "minecraft:glass_pane", {"north": "false", "south": "false", "east": "false", "west": "false", "waterlogged": "false"})
    roof(p, X0, X1, Z0, Z1, 4)
    # sign over the door, workbench and sign inside
    p.put(4, 4, 6, "golfgti:customs_sign", {"facing": "west"})
    p.put(13, 1, 6, "golfgti:customs_workbench", {"facing": "west"})
    p.put(13, 3, 6, "golfgti:customs_sign", {"facing": "west"})
    # tools and parts: north wall
    p.put(6, 1, 3, "minecraft:grindstone", {"face": "floor", "facing": "north"})
    p.put(7, 1, 3, "minecraft:anvil", {"facing": "east"})
    p.put(8, 1, 3, "minecraft:smithing_table")
    p.put(9, 1, 3, "minecraft:barrel", {"facing": "up", "open": "false"})
    p.put(12, 1, 3, "minecraft:chest", {"facing": "south", "type": "single", "waterlogged": "false"}, {
        "id": "minecraft:chest", "Items": [
            {"Slot": Byte(0), "id": "golfgti:fuel_canister", "count": 3},
            {"Slot": Byte(1), "id": "golfgti:spare_wheel", "count": 1},
            {"Slot": Byte(2), "id": "golfgti:brake_pads", "count": 2}]})
    p.put(12, 1, 9, "minecraft:cauldron")
    # tyre stacks and a rack: south wall
    for x, h in ((6, 3), (7, 2), (10, 1)):
        for y in range(1, 1 + h):
            p.put(x, y, 9, "minecraft:black_wool")
    for x in (7, 11):
        p.lantern(x, 4, 6, True)
    p.lantern(10, 4, 3, True)
    p.lantern(10, 4, 9, True)
    # outside: lamp post and tyre by the pump island
    p.put(4, 1, 1, "minecraft:black_wool"); p.put(4, 1, 11, "minecraft:black_wool")
    p.jigsaw()
    p.villager("golfgti:mechanic", 12.5, 1, 7.5, 90.0, 1, 1)
    spec, color = pal["workshop_car"]
    p.car(spec, color, 9.5, 1.0, 6.5, 90.0)
    return p


def main():
    for vtype, pal in PALETTES.items():
        d = os.path.join(OUT, vtype)
        os.makedirs(d, exist_ok=True)
        for name, build in (("dealership", dealership), ("customs", customs)):
            plan = build(pal)
            with open(os.path.join(d, name + ".nbt"), "wb") as f:
                f.write(nbtio.dumps(plan.to_nbt()))
            print(vtype, name, plan.size, len(plan.blocks), "blocks", len(plan.entities), "entities")


if __name__ == "__main__":
    main()
