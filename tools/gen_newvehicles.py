"""
The newest additions to the fleet, kept out of gen_fleet.py so that the two can change side by side:

  bus          Ikarus 260 city/intercity bus
  rally_car    Lancia Delta HF Integrale 16V
  motorbike    Honda CB750 (RC42-era four)

gen_fleet.py calls fleet(namespace) with its own globals; everything it draws with (box, cyl, loft, Panel, ...) is
borrowed from there so that the meshes share the fleet atlas and the exporter.
"""


def _borrow(G):
    globals().update({k: v for k, v in vars(G).items() if not k.startswith("__")})


# ------------------------------------------------------------------- bus ----
def bus_seats():
    """The driver, then 39 passengers: ten rows of two-plus-two, all facing forward."""
    seats = [(0.60, 1.20, 4.10)]
    for row in range(10):
        z = 2.95 - 0.84 * row
        for x in (1.00, 0.60, -0.60, -1.00):
            seats.append((x, 1.20, z))
    return seats[:40]


def art_bus(v):
    A = {}
    A["lamp"] = lamp_rect(40, 16)
    A["lamp_sq"] = lamp_rect(18, 16)
    A["dest"] = Panel(64, 12, (14, 12, 10, 255))
    A["dest"].d.rectangle([1, 1, 62, 10], outline=(60, 40, 10, 255))
    A["dest"].d.text((4, 1), "260  CENTRUM", font=font(8), fill=(255, 176, 28, 255))
    A["dest"].commit()
    A["plate"] = plate("BC 26-04", w=56, h=13)
    A["name"] = text_panel("IKARUS", 18, (236, 236, 232, 255))
    A["ikarus"] = text_panel("260", 12, (236, 236, 232, 255))
    A["grille"] = Panel(64, 24, (24, 24, 26, 255))
    for y in range(3, 22, 3):
        A["grille"].d.line([2, y, 61, y], fill=(80, 82, 86, 255))
    A["grille"].commit()
    for name, col in (("bus_seat", (178, 84, 34, 255)), ("bus_seat_dark", (120, 54, 24, 255)), ("bus_floor", (58, 54, 48, 255)),
                      ("bus_pole", (230, 190, 38, 255)), ("bus_ceiling", (214, 214, 206, 255)), ("bus_stripe", (240, 240, 236, 255))):
        swatch(name, col)
    v["_A"] = A


def details_bus(v, B):
    A = v["_A"]
    W, zn, zt = v["W"], B.z_nose, B.z_tail
    f, r = zn + 0.006, zt - 0.006
    floor = v["floor"]
    # Front: air intake, lamps either side of it, the name, the route sign behind the screen
    zquad("body", -0.55, 0.55, 0.50, 0.95, f, A["grille"], 1)
    zquad("body", -0.30, 0.30, 0.98, 1.06, f, A["name"], 1)
    lamp("head", 0.78, 1.02, 0.60, 0.76, f, A["lamp"], 1)
    lamp("park", 0.78, 1.02, 0.80, 0.90, f, A["lamp"], 1)
    lamp("ind", 1.04, 1.18, 0.60, 0.76, f, A["lamp_sq"], 1)
    zquad("body", -0.62, 0.62, 2.50, 2.78, v["roof"][1][0] - 0.03, A["dest"], 1)
    beams(0.90, 0.68, f + 0.05)
    box("bumper_front", (-W, 0.28, zn - 0.02), (W, 0.46, zn + 0.12), "plastic")
    zquad("bumper_front", -0.30, 0.30, 0.30, 0.44, zn + 0.125, A["plate"], 1)
    # Rear: a solid engine cover over the glass, louvres, the lamp cluster in each corner, number plate
    box("body", (-W + 0.12, 1.05, zt), (W - 0.12, 2.80, zt + 0.21), "paint", skip=("z+",))
    zquad("body", -0.80, 0.80, 0.80, 1.55, r, P_LOUVRE, -1)
    lamp("brake", 0.95, 1.15, 0.62, 0.84, r, A["lamp_sq"], -1)
    lamp("ind", 0.95, 1.15, 0.88, 1.04, r, A["lamp_sq"], -1)
    lamp("rev", 0.70, 0.86, 0.62, 0.84, r, A["lamp_sq"], -1)
    box("bumper_rear", (-W, 0.28, zt - 0.14), (W, 0.46, zt + 0.02), "plastic")
    zquad("bumper_rear", -0.30, 0.30, 0.52, 0.65, zt - 0.145, A["plate"], -1)
    # Flanks: a white waist band, the name, a rubbing strip, repeaters, the middle door's shut lines
    side_strip(B, 1.12, 1.26, zn - 0.3, zt + 0.3, "bus_stripe", proud=0.008)
    side_strip(B, 0.46, 0.50, zn - 0.2, zt + 0.2, "black", proud=0.008)
    for sx in (1, -1):
        side_decal(B, "body", 1.6, 0.4, 0.62, 0.84, A["name"], sx)
        side_decal(B, "body", -2.0, -2.5, 0.62, 0.80, A["ikarus"], sx)
    for z0 in (0.05, 0.95):
        side_strip(B, 0.46, 2.35, z0, z0 + 0.012, "black", proud=0.010)
    # Roof hatches
    for z in (3.0, -0.5, -3.4):
        box("body", (-0.35, 2.87, z), (0.35, 2.93, z + 0.7), "box")
    # Interior: floor, ceiling, seats, poles
    zb = -5.2
    box("body", (-W + 0.05, floor - 0.04, zb), (W - 0.05, floor, 3.6), "bus_floor", skip=("y-",))
    box("body", (-W + 0.05, 2.78, zb), (W - 0.05, 2.80, 5.0), "bus_ceiling", skip=("y+",))
    for x, c, z in v["seats"][1:]:
        box("body", (x - 0.21, c - 0.07, z - 0.20), (x + 0.21, c, z + 0.20), "bus_seat")
        box("body", (x - 0.21, c, z - 0.27), (x + 0.21, c + 0.58, z - 0.20), "bus_seat_dark")
        if abs(x) > 0.8:
            box("body", (x - 0.21, floor, z - 0.18), (x + 0.21, c - 0.07, z + 0.18), "dark_steel")
        else:
            box("body", (x - 0.16, floor, z - 0.02), (x + 0.16, c - 0.07, z + 0.02), "dark_steel")
    for z in (2.5, 0.8, -0.9, -2.6, -4.3):
        for sx in (1, -1):
            rod("body", (sx * 0.34, floor, z), (sx * 0.34, 2.78, z), 0.022, "bus_pole", 6)
    for sx in (1, -1):
        rod("body", (sx * 0.34, 2.60, 3.0), (sx * 0.34, 2.60, -4.6), 0.018, "bus_pole", 6)
    exhaust_pipe(v, zt + 0.05, x=-0.90, y=0.50, r=0.06)
    # Under the floor: the tank and the battery box
    box("body", (-0.8, 0.50, zt + 0.9), (0.8, 0.75, zt + 2.3), "dark_steel")
    box("body", (0.5, 0.40, 0.9), (1.0, 0.80, 2.0), "steel")


def build_bus(v):
    B = loft(v)
    # The car interior is only built round the driver; the passengers' seats are the bus's own
    v.get("interior_fn", interior)(dict(v, seats=v["seats"][:1]), B)
    screen_and_wipers(v, B)
    mirrors(v, B)
    wheels(v)
    details_bus(v, B)
    return B


def bus_entry():
    return dict(
        id="bus", build=build_bus, art=art_bus,
        name="Ikarus 260", name_ru="Ikarus 260",
        tip="10.6 l Rába-MAN diesel · 192 PS · 11 m bus, 40 seats", tip_ru="10,6 л Rába-MAN дизель · 192 л.с. · автобус 11 м, 40 мест",
        W=1.25, sill=0.40, R=0.50, tw=0.28, track=0.93, track_rear=0.93, axles=[2.75, -2.75], twin=True, bonnet=False, crease=0.95,
        belt=[(5.45, 1.05), (-5.55, 1.05)], nose_lift=0.0, tail_lift=0.0, taper=0.04, taper_len=0.14, arch_gap=0.08, round=0.06, bow=0.04, bow_len=0.5,
        roof=[(5.35, 1.05), (5.30, 2.85), (-5.30, 2.90), (-5.40, 1.20)], tumble=0.02, crown=0.02,
        doors=(4.55, 3.65), seams=(), frame=0.9, tail=-5.55, steer_tilt=18.0, wheel_rim=0.24, wheel_spokes=2, handle_mat="black",
        seats=bus_seats(), floor=0.9, mirror_h=0.32, mirror_w=0.16, mirror_arm=0.14, mirror_up=0.25, lever_len=0.40, tunnel=0.25,
        dish=0.10, wheel=("steel", (200, 202, 204), 8), kmh_max=120, rpm_max=3000,
        spec=dict(mass=10300, idle=600, redline=2300, curve=[[0, 350], [600, 500], [1000, 650], [1400, 706], [1800, 640], [2100, 520], [2300, 150]],
                  ratios=[7.0, 4.05, 2.35, 1.40, 1.0], reverse=6.5, final_drive=4.8, tire=0.50, cd_a=6.5, turn=10.0,
                  drive="rear", share=0.62, tank=250, color=0xC8281E, trunk=6, litres=10.6, diesel=True, tough=3.0, box=(2.9, 3.4), extra=dict(passenger_doors=True)))


RECIPES = {
    "bus": (["GGG", "BPB", "BRB"], {"G": "glass", "B": "iron_block", "P": "piston", "R": "redstone_block"}),
}


def fleet(G):
    _borrow(G)
    return [bus_entry()]
