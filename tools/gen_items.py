"""Item and block textures and data files for the workshop items. Run from the repository root (needs pillow)."""
import json
import os
from PIL import Image, ImageDraw

ASSETS = "src/main/resources/assets/golfgti"
DATA = "src/main/resources/data/golfgti"


def save(img, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


def item(name, draw):
    px = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    draw(ImageDraw.Draw(px))
    save(px, "%s/textures/item/%s.png" % (ASSETS, name))
    write("%s/models/item/%s.json" % (ASSETS, name), {"parent": "minecraft:item/generated", "textures": {"layer0": "golfgti:item/" + name}})


STEEL, STEEL_D, STEEL_L = (150, 154, 160, 255), (92, 96, 104, 255), (206, 210, 216, 255)
BLACK, RUBBER, RUBBER_L = (22, 22, 24, 255), (38, 38, 42, 255), (70, 70, 76, 255)
RED, RED_D = (190, 34, 30, 255), (120, 18, 18, 255)


def key(d):
    d.ellipse([2, 2, 8, 8], fill=BLACK, outline=(60, 60, 66, 255))
    d.rectangle([4, 4, 5, 5], fill=(0, 0, 0, 0))
    d.line([(8, 8), (13, 13)], fill=STEEL_L, width=2)
    d.point((10, 12), fill=STEEL)
    d.point((12, 14), fill=STEEL)
    d.point((6, 3), fill=(40, 90, 170, 255))


def jack(d):
    d.rectangle([2, 13, 13, 14], fill=STEEL_D)
    d.line([(3, 12), (8, 7)], fill=RED, width=2)
    d.line([(12, 12), (7, 7)], fill=RED, width=2)
    d.line([(8, 7), (3, 3)], fill=RED_D, width=2)
    d.line([(7, 7), (12, 3)], fill=RED_D, width=2)
    d.rectangle([4, 2, 11, 3], fill=STEEL_L)
    d.line([(1, 8), (14, 8)], fill=STEEL)
    d.point((14, 7), fill=BLACK)


def wheel(d):
    d.ellipse([1, 1, 14, 14], fill=RUBBER, outline=BLACK)
    d.ellipse([4, 4, 11, 11], fill=STEEL_L, outline=STEEL_D)
    d.ellipse([7, 7, 8, 8], fill=(30, 70, 150, 255))
    for x, y in ((7, 5), (5, 7), (10, 8), (8, 10)):
        d.point((x, y), fill=STEEL_D)
    d.point((3, 3), fill=RUBBER_L)


def tyres(d):
    for ox, oy in ((0, 0), (4, 3)):
        d.ellipse([1 + ox, 1 + oy, 11 + ox, 11 + oy], fill=RUBBER, outline=BLACK)
        d.ellipse([4 + ox, 4 + oy, 8 + ox, 8 + oy], fill=(0, 0, 0, 0), outline=BLACK)
        d.point((3 + ox, 3 + oy), fill=RUBBER_L)
        d.point((9 + ox, 9 + oy), fill=RUBBER_L)


def pads(d):
    for oy in (2, 8):
        d.rectangle([3, oy, 12, oy + 4], fill=STEEL_D, outline=BLACK)
        d.rectangle([4, oy + 2, 11, oy + 3], fill=(110, 78, 50, 255))
        d.point((7, oy + 1), fill=STEEL_L)


def coolant(d):
    d.rectangle([4, 5, 11, 14], fill=(30, 120, 190, 255), outline=(16, 60, 110, 255))
    d.rectangle([5, 8, 10, 11], fill=(230, 232, 236, 255))
    d.rectangle([6, 9, 9, 10], fill=(40, 170, 120, 255))
    d.rectangle([6, 2, 9, 4], fill=BLACK)
    d.point((5, 6), fill=(120, 190, 235, 255))


for name, draw in (("car_key", key), ("jack", jack), ("spare_wheel", wheel), ("tyre_set", tyres), ("brake_pads", pads), ("coolant", coolant)):
    item(name, draw)

# ---- fuel pump block: a period pump with a dial face, a hose on one side and a lamp on top
BODY, BODY_D, BODY_L, CREAM = (176, 34, 30, 255), (112, 20, 20, 255), (214, 62, 52, 255), (232, 226, 204, 255)


def face(kind):
    px = Image.new("RGBA", (16, 16), BODY)
    d = ImageDraw.Draw(px)
    d.rectangle([0, 0, 15, 15], outline=BODY_D)
    d.rectangle([1, 13, 14, 14], fill=(60, 60, 66, 255))
    d.line([(1, 1), (1, 12)], fill=BODY_L)
    if kind == "front":
        d.rectangle([3, 2, 12, 8], fill=CREAM, outline=BLACK)
        d.line([(7, 7), (10, 4)], fill=RED_D)
        for x in (4, 6, 8, 10):
            d.point((x, 3), fill=BLACK)
        d.rectangle([5, 10, 10, 11], fill=BLACK)
    elif kind == "side":
        d.line([(11, 3), (11, 10), (8, 12), (5, 10), (5, 5)], fill=BLACK, width=1)
        d.rectangle([4, 3, 6, 5], fill=STEEL)
        d.rectangle([10, 2, 12, 3], fill=STEEL_D)
    else:
        px = Image.new("RGBA", (16, 16), BODY_D)
        d = ImageDraw.Draw(px)
        d.rectangle([1, 1, 14, 14], fill=BODY, outline=BODY_D)
        d.ellipse([5, 5, 10, 10], fill=CREAM, outline=BLACK)
    return px


for kind in ("front", "side", "top"):
    save(face(kind), "%s/textures/block/fuel_pump_%s.png" % (ASSETS, kind))
write("%s/models/block/fuel_pump.json" % ASSETS, {"parent": "minecraft:block/orientable", "textures": {
    "top": "golfgti:block/fuel_pump_top", "front": "golfgti:block/fuel_pump_front", "side": "golfgti:block/fuel_pump_side"}})
write("%s/models/item/fuel_pump.json" % ASSETS, {"parent": "golfgti:block/fuel_pump"})
write("%s/blockstates/fuel_pump.json" % ASSETS, {"variants": {
    "facing=north": {"model": "golfgti:block/fuel_pump"}, "facing=east": {"model": "golfgti:block/fuel_pump", "y": 90},
    "facing=south": {"model": "golfgti:block/fuel_pump", "y": 180}, "facing=west": {"model": "golfgti:block/fuel_pump", "y": 270}}})
write("%s/loot_table/blocks/fuel_pump.json" % DATA, {"type": "minecraft:block", "pools": [{"rolls": 1, "entries": [{"type": "minecraft:item", "name": "golfgti:fuel_pump"}],
                                                                                         "conditions": [{"condition": "minecraft:survives_explosion"}]}]})
write("src/main/resources/data/minecraft/tags/block/mineable/pickaxe.json", {"replace": False, "values": ["golfgti:fuel_pump"]})


def shaped(name, pattern, keys, count=1):
    write("%s/recipe/%s.json" % (DATA, name), {"type": "minecraft:crafting_shaped", "category": "misc", "pattern": pattern,
                                              "key": {k: ({"tag": v[1:]} if v.startswith("#") else {"item": v}) for k, v in keys.items()},
                                              "result": {"id": "golfgti:" + name, "count": count}})


shaped("car_key", ["N ", " I"], {"N": "minecraft:iron_nugget", "I": "minecraft:iron_ingot"})
shaped("jack", [" I ", "IRI", "III"], {"I": "minecraft:iron_ingot", "R": "minecraft:redstone"})
shaped("spare_wheel", ["LLL", "LIL", "LLL"], {"L": "minecraft:leather", "I": "minecraft:iron_ingot"})
shaped("tyre_set", ["LL", "LL"], {"L": "minecraft:leather"})
shaped("brake_pads", ["CC", "II"], {"C": "#minecraft:coals", "I": "minecraft:iron_nugget"}, 2)
shaped("coolant", ["L", "B"], {"L": "minecraft:lapis_lazuli", "B": "minecraft:water_bucket"})
shaped("fuel_pump", ["IGI", "IBI", "IRI"], {"I": "minecraft:iron_ingot", "G": "minecraft:glass", "B": "minecraft:bucket", "R": "minecraft:redstone_block"})
print("ok")
