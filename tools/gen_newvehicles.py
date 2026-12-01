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
    "motorbike": ([" I ", "BPB", "RCR"], {"I": "iron_ingot", "B": "iron_block", "P": "piston", "R": "redstone_block", "C": "chain"}),
    "rally_car": (["IGI", "BPB", "DRD"], {"I": "iron_ingot", "G": "glass_pane", "B": "iron_block", "P": "piston", "D": "gold_ingot", "R": "redstone_block"}),
    "bus": (["GGG", "BPB", "BRB"], {"G": "glass", "B": "iron_block", "P": "piston", "R": "redstone_block"}),
}


def fleet(G):
    _borrow(G)
    return [bus_entry(), delta_entry(), bike_entry()]


# ------------------------------------------------------------- rally car ----
def art_delta(v):
    A = {}
    A["lamp"] = lamp_rect(36, 18)
    A["lamp_sq"] = lamp_rect(22, 16)
    A["plate"] = plate("TO 8V 2391", w=56, h=13)
    A["grille"] = Panel(64, 16, (22, 22, 24, 255))
    for x in range(3, 62, 4):
        A["grille"].d.line([x, 2, x, 13], fill=(70, 72, 76, 255))
    A["grille"].d.rectangle([0, 0, 63, 15], outline=(190, 194, 198, 255))
    A["grille"].commit()
    A["name"] = text_panel("HF INTEGRALE", 12, (236, 236, 232, 255))
    A["lancia"] = text_panel("LANCIA", 12, (236, 236, 232, 255))
    A["roundel"] = Panel(18, 18, (0, 0, 0, 0))
    A["roundel"].d.ellipse([0, 0, 17, 17], fill=(240, 240, 236, 255))
    A["roundel"].d.text((5, 1), "1", font=font(14), fill=(20, 20, 22, 255))
    A["roundel"].commit()
    A["team"] = text_panel("SAN REMO", 11, (240, 240, 236, 255))
    for name, col in (("rally_blue", (24, 52, 118, 255)), ("rally_sky", (74, 140, 206, 255)), ("rally_red", (206, 34, 44, 255)),
                      ("rally_mud", (86, 70, 52, 255))):
        swatch(name, col)
    v["_A"] = A


def details_delta(v, B):
    A = v["_A"]
    W, zn, zt = v["W"], B.z_nose, B.z_tail
    f, r = zn + 0.006, zt - 0.006
    # Front: the shield grille, the headlamps either side of it, indicators in the bumper
    zquad("body", -0.32, 0.32, 0.50, 0.66, f, A["grille"], 1)
    lamp("head", 0.36, 0.70, 0.56, 0.72, f, A["lamp"], 1)
    lamp("ind", 0.72, 0.82, 0.38, 0.46, f, A["lamp_sq"], 1, part="bumper_front")
    zquad("body", -0.22, 0.22, 0.40, 0.48, f, A["lancia"], 1)
    beams(0.53, 0.64, f + 0.05)
    box("bumper_front", (-W + 0.02, 0.22, zn - 0.04), (W - 0.02, 0.40, zn + 0.09), "plastic")
    zquad("bumper_front", -0.24, 0.24, 0.24, 0.36, zn + 0.095, A["plate"], 1)
    # The rally lamp pod: four round spots on a bar in front of the nose
    box("body", (-0.58, 0.66, zn + 0.00), (0.58, 0.72, zn + 0.12), "black")
    for sx in (1, -1):
        for x in (0.14, 0.40):
            cyl("body", (sx * x, 0.80, zn + 0.09), 2, 0.095, 0.10, 12, "black")
    lamp("high", 0.04, 0.23, 0.71, 0.89, zn + 0.141, P_ROUND_WHITE, 1, round_=True)
    lamp("high", 0.30, 0.49, 0.71, 0.89, zn + 0.141, P_ROUND_WHITE, 1, round_=True)
    # Rear: lamps, plate, a tow eye
    lamp("brake", 0.60, 0.80, 0.78, 0.92, r, A["lamp_sq"], -1)
    lamp("ind", 0.60, 0.80, 0.64, 0.76, r, A["lamp_sq"], -1)
    lamp("rev", 0.46, 0.58, 0.64, 0.76, r, A["lamp_sq"], -1)
    box("bumper_rear", (-W + 0.02, 0.22, zt - 0.08), (W - 0.02, 0.40, zt + 0.04), "plastic")
    zquad("bumper_rear", -0.24, 0.24, 0.50, 0.62, zt - 0.085, A["plate"], -1)
    rod("bumper_rear", (0.42, 0.30, zt - 0.08), (0.42, 0.30, zt - 0.20), 0.025, "rally_red", 6)
    rod("bumper_front", (-0.42, 0.30, zn + 0.09), (-0.42, 0.30, zn + 0.20), 0.025, "rally_red", 6)
    # Roof spoiler above the tailgate glass, and the vents in the bonnet
    z_spoiler = v["hatch_z"] - 0.10
    box("body", (-W + 0.14, 1.30, z_spoiler - 0.20), (W - 0.14, 1.36, z_spoiler + 0.10), "black")
    for sx in (1, -1):
        box("body", (sx * (W - 0.14) - 0.02, 1.16, z_spoiler - 0.20), (sx * (W - 0.14) + 0.02, 1.36, z_spoiler + 0.10), "black")

    # Livery: a blue, sky and red stripe along the sill, door roundels, the name on the sill
    for y0, y1, mat in ((0.30, 0.37, "rally_blue"), (0.37, 0.44, "rally_sky"), (0.44, 0.51, "rally_red")):
        side_strip(B, y0, y1, zn - 0.2, zt + 0.2, mat, proud=0.006)
    for sx in (1, -1):
        side_decal(B, "body", 0.30, -0.10, 0.66, 0.86, A["roundel"], sx)
        side_decal(B, "body", 0.60, -0.50, 0.54, 0.61, A["name"], sx)
        side_decal(B, "body", -1.0, -1.6, 0.84, 0.94, A["team"], sx)
    # Mud flaps behind every wheel, and splashed on
    for z in v["axles"]:
        mud_flap(B, z, w=0.20, drop=0.12)
    # Roll cage: main hoop, front hoops up the screen pillars, roof and door bars, rear stays
    cage = "steel"
    zm = -0.62
    for sx in (1, -1):
        rod("body", (sx * 0.70, 0.30, zm), (sx * 0.70, 1.20, zm), 0.022, cage, 6)
        rod("body", (sx * 0.70, 0.40, 0.46), (sx * 0.62, 1.24, -0.02), 0.022, cage, 6)
        rod("body", (sx * 0.62, 1.24, -0.02), (sx * 0.70, 1.20, zm), 0.022, cage, 6)
        rod("body", (sx * 0.72, 0.50, 0.38), (sx * 0.72, 0.84, -0.50), 0.020, cage, 6)
        rod("body", (sx * 0.72, 0.84, 0.38), (sx * 0.72, 0.50, -0.50), 0.020, cage, 6)
        rod("body", (sx * 0.70, 1.20, zm), (sx * 0.64, 0.32, -1.35), 0.022, cage, 6)
    rod("body", (-0.70, 1.20, zm), (0.70, 1.20, zm), 0.022, cage, 6)
    rod("body", (-0.62, 1.24, -0.02), (0.62, 1.24, -0.02), 0.022, cage, 6)
    rod("body", (-0.70, 0.84, zm), (0.70, 0.60, zm), 0.018, cage, 6)
    rod("body", (0.70, 0.84, zm), (-0.70, 0.60, zm), 0.018, cage, 6)
    exhaust_pipe(v, zt + 0.03, x=-0.40, y=0.22, r=0.04)
    # A skid plate under the nose and a spare wheel in the load space
    box("body", (-0.50, 0.12, zn - 0.5), (0.50, 0.15, zn - 0.05), "dark_steel")




def delta_entry():
    return dict(
        id="rally_car", build=car, details=details_delta, art=art_delta,
        name="Lancia Delta HF Integrale", name_ru="Lancia Delta HF Integrale",
        tip="2.0 l 16V turbo · 210 PS · permanent 4WD, gravel specialist", tip_ru="2,0 л 16V турбо · 210 л.с. · постоянный полный привод, король гравия",
        W=0.885, sill=0.15, R=0.31, tw=0.205, track=0.745, track_rear=0.735, axles=[1.24, -1.24], taper=0.06, taper_len=0.30, crease=0.50, arch_gap=0.09,
        round=0.05, bow=0.06, bow_rear=0.05, rake_rear=0.05, crown=0.04, deck_crown=0.03, dish=0.12,
        belt=[(1.97, 0.62), (1.30, 0.72), (0.62, 0.90), (-1.00, 0.98), (-1.78, 0.98), (-1.98, 0.94)],
        roof=[(0.62, 0.90), (0.12, 1.34), (-1.00, 1.32), (-1.78, 0.98)], tumble=0.12,
        doors=(0.50, -0.55), hatch_z=-1.00, handle_mat="black",
        seats=[(0.38, 0.35, -0.20), (-0.38, 0.35, -0.20)],
        wheel=("spokes", (212, 176, 84), 6), fabric=((24, 24, 28), (170, 30, 30, 255), 8, False), kmh_max=260, rpm_max=7000,
        spec=dict(mass=1230, idle=900, redline=6700, curve=[[0, 110], [1000, 150], [2000, 210], [3000, 290], [3500, 298], [4500, 285], [5750, 262], [6700, 215], [7000, 120]],
                  ratios=[3.909, 2.238, 1.520, 1.156, 0.911], reverse=3.55, final_drive=3.5, tire=0.31, cd_a=0.66, turn=5.2,
                  drive="all", share=1.0, tank=55, color=0xF0EFEA, trunk=2, litres=2.0, diesel=False, box=(1.9, 1.45), offroad=0.0,
                  extra=dict(loose_grip=0.8, anti_lag=True)))


# ------------------------------------------------------------ motorbike ----
HEAD = (0.0, 0.98, 0.50)
RAKE = 71.0       # the steering axis, in degrees from the horizontal measured as the renderer tilts it


def tube(part, secs, mat="paint", chamfer=0.4, caps=True):
    """A tapered tube lofted through sections of (z, half width, bottom, top), the corners cut off: tank, seat, tail, mudguards."""
    def ring(z, hw, y0, y1):
        c = chamfer * min(hw, (y1 - y0) / 2)
        return [V(-hw + c, y0, z), V(hw - c, y0, z), V(hw, y0 + c, z), V(hw, y1 - c, z), V(hw - c, y1, z), V(-hw + c, y1, z), V(-hw, y1 - c, z), V(-hw, y0 + c, z)]

    rings = [ring(*s) for s in secs]
    for ra, rb, sa, sb in zip(rings, rings[1:], secs, secs[1:]):
        ym = (sa[2] + sa[3] + sb[2] + sb[3]) / 4
        for i in range(8):
            j = (i + 1) % 8
            face(part, [ra[i], ra[j], rb[j], rb[i]], mat, lambda c, ym=ym: V(c[0], c[1] - ym, 0))
    if caps:
        for p, sgn in ((rings[0], -1), (rings[-1], 1)):
            for quad in ((p[7], p[0], p[1], p[2]), (p[7], p[2], p[3], p[6]), (p[6], p[3], p[4], p[5])):
                face(part, list(quad), mat, (0, 0, sgn))


TANK = [(0.56, 0.07), (0.44, 0.125), (0.22, 0.16), (0.02, 0.15), (-0.10, 0.12)]


def tank_hw(z):
    """Half width of the tank at z, between the sections it was lofted through."""
    for (za, wa), (zb, wb) in zip(TANK, TANK[1:]):
        if zb <= z <= za:
            return wb + (wa - wb) * (z - zb) / (za - zb)
    return TANK[-1][1]


def to_steering(q):
    """The steering head's own frame: the renderer turns the part about the axis along which it is tilted."""
    d = np.array(q, float) - np.array(HEAD)
    t = math.radians(RAKE)
    return V(d[0], d[1] * math.cos(t) + d[2] * math.sin(t), -d[1] * math.sin(t) + d[2] * math.cos(t))


def art_bike(v):
    A = {}
    A["plate"] = plate("MB 750", w=40, h=13)
    A["honda"] = text_panel("HONDA", 16, (236, 236, 232, 255))
    A["cb"] = text_panel("CB750", 12, (236, 236, 232, 255))
    for name, col in (("bike_seat", (30, 30, 33, 255)), ("bike_gold", (196, 152, 52, 255))):
        swatch(name, col)
    v["_A"] = A


def single_beam(x, yl, z0, low=8.0, high=18.0):
    """One headlamp beam on the centre line, as beams() draws for a pair."""
    uv = [P_BEAM.uv(0.47, 0), P_BEAM.uv(0.53, 0), P_BEAM.uv(1, 1), P_BEAM.uv(0, 1)]
    for part, length, spread, drop in (("beam_low", low, 1.2, yl - 0.09), ("beam_high", high, 2.0, yl - 0.24)):
        Q(part, [V(x - 0.07, yl, z0), V(x + 0.07, yl, z0), V(x + spread, yl - drop, z0 + length), V(x - spread, yl - drop, z0 + length)], uv, (0, 1, 0))
        Q(part, [V(x, yl - 0.05, z0), V(x, yl + 0.05, z0), V(x, yl - drop + 0.9, z0 + length), V(x, yl - drop - 0.2, z0 + length)], uv, (1, 0, 0))


def build_bike(v):
    R, zf, zr = v["R"], v["axles"][0], v["axles"][1]
    A = v["_A"]
    # Wheels: a slim one in front, a fatter one behind; the anchors are in pairs so that both faces show spokes
    build_wheel("wheel", R, 0.11, v["wheel"], dish=0.10, rr=R * 0.62)
    build_wheel("wheel_bare", R, 0.11, v["wheel"], tyre=False, dish=0.10, rr=R * 0.62)
    build_wheel("tyre", R, 0.11, v["wheel"], rim=False, dish=0.10, rr=R * 0.62)
    build_wheel("wheel_rear", R, 0.145, v["wheel"], dish=0.10, rr=R * 0.62)
    cyl("brake", (-0.02, 0, 0), 0, R * 0.52, 0.03, 14, "steel")
    cyl("brake", (0.02, 0, 0), 0, R * 0.2, 0.08, 10, "dark_steel")
    ANCH["wheels"] = [(0.001, R, zf), (-0.001, R, zf), (0.001, R, zr), (-0.001, R, zr)]
    ANCH["wheel_radius"] = R
    ANCH["kmh_max"] = 200.0
    ANCH["rpm_max"] = 10000.0

    # Tank, seat, tail, side covers
    tube("body", [(0.56, 0.07, 0.86, 0.945), (0.44, 0.125, 0.80, 0.985), (0.22, 0.16, 0.775, 1.00), (0.02, 0.15, 0.775, 0.975), (-0.10, 0.12, 0.78, 0.94)])
    tube("body", [(-0.06, 0.125, 0.775, 0.835), (-0.30, 0.165, 0.755, 0.84), (-0.62, 0.155, 0.775, 0.855), (-0.80, 0.105, 0.80, 0.86)], "bike_seat", 0.3)
    tube("body", [(-0.60, 0.115, 0.72, 0.80), (-0.82, 0.095, 0.72, 0.83), (-1.00, 0.070, 0.70, 0.80)], "paint")
    for sx in (1, -1):
        box("body", (min(sx * 0.115, sx * 0.17), 0.52, -0.52), (max(sx * 0.115, sx * 0.17), 0.76, -0.10), "paint")
        # The name on each side of the tank
        z0, z1, y0, y1 = 0.40, 0.06, 0.870, 0.930
        n = 10
        for i in range(n):
            za, zb = z0 + (z1 - z0) * i / n, z0 + (z1 - z0) * (i + 1) / n
            ua, ub = (i / n, (i + 1) / n) if sx > 0 else (1 - i / n, 1 - (i + 1) / n)
            xa, xb = sx * (tank_hw(za) + 0.004), sx * (tank_hw(zb) + 0.004)
            Q("body", [V(xa, y0, za), V(xb, y0, zb), V(xb, y1, zb), V(xa, y1, za)],
              [A["honda"].uv(ua, 0), A["honda"].uv(ub, 0), A["honda"].uv(ub, 1), A["honda"].uv(ua, 1)], (sx, 0, 0))
        c = A["cb"].corners()
        Q("body", [V(sx * 0.17, 0.60, -0.14), V(sx * 0.17, 0.60, -0.40), V(sx * 0.17, 0.68, -0.40), V(sx * 0.17, 0.68, -0.14)], c if sx > 0 else [c[1], c[0], c[3], c[2]], (sx, 0, 0))

    # The engine: crankcase, four cylinders under a finned head, cam cover, carburettors
    box("body", (-0.19, 0.22, -0.24), (0.19, 0.42, 0.22), "alu")
    box("body", (-0.20, 0.42, 0.00), (0.20, 0.60, 0.22), "dark_steel")
    for k in range(6):
        y = 0.43 + k * 0.028
        box("body", (-0.205, y, -0.005), (0.205, y + 0.012, 0.225), "black")
    box("body", (-0.20, 0.60, 0.01), (0.20, 0.70, 0.20), "dark_steel")
    box("body", (-0.19, 0.70, 0.03), (0.19, 0.735, 0.18), "alu")
    box("body", (-0.15, 0.52, -0.16), (0.15, 0.72, -0.02), "black")
    box("body", (-0.14, 0.30, -0.28), (0.14, 0.46, -0.20), "dark_steel")
    # Frame: cradle round the engine, spine under the tank, the rear loop
    for sx in (1, -1):
        x = sx * 0.095
        rod("body", (x, 0.97, 0.50), (x, 0.80, -0.38), 0.018, "black", 6)
        rod("body", (x, 0.95, 0.48), (x, 0.32, 0.36), 0.018, "black", 6)
        rod("body", (x, 0.32, 0.36), (x, 0.26, -0.36), 0.018, "black", 6)
        rod("body", (x, 0.26, -0.36), (x, 0.42, -0.42), 0.018, "black", 6)
        rod("body", (x, 0.80, -0.38), (x, 0.80, -0.92), 0.016, "black", 6)
        rod("body", (x, 0.42, -0.42), (x, 0.74, -0.58), 0.016, "black", 6)
        # Swing arm, shock absorber with its spring, foot rests
        rod("body", (sx * 0.115, 0.40, -0.40), (sx * 0.115, R, zr), 0.024, "alu", 6)
        rod("body", (sx * 0.16, 0.74, -0.46), (sx * 0.15, 0.36, -0.66), 0.012, "chrome", 6)
        rod("body", (sx * 0.159, 0.70, -0.475), (sx * 0.154, 0.50, -0.58), 0.026, "black", 8)
        rod("body", (sx * 0.12, 0.36, -0.12), (sx * 0.26, 0.36, -0.12), 0.012, "steel", 6)
        rod("body", (sx * 0.12, 0.40, -0.58), (sx * 0.24, 0.40, -0.58), 0.010, "steel", 6)
        box("body", (min(sx * 0.26, sx * 0.31), 0.345, -0.15), (max(sx * 0.26, sx * 0.31), 0.375, -0.09), "rubber")
    # Final drive: a chain on the left, the sprocket on the wheel
    cyl("body", (0.12, R, zr), 0, 0.085, 0.012, 14, "dark_steel")
    cyl("body", (0.12, 0.34, -0.26), 0, 0.035, 0.012, 10, "dark_steel")
    rod("body", (0.12, R + 0.085, zr), (0.12, 0.375, -0.26), 0.007, "black", 5)
    rod("body", (0.12, R - 0.085, zr), (0.12, 0.305, -0.26), 0.007, "black", 5)
    # Rear mudguard, number plate, grab rail, side stand
    tube("body", [(-0.58, 0.075, 0.655, 0.67), (-0.78, 0.075, 0.665, 0.68), (-0.92, 0.075, 0.60, 0.615), (-1.00, 0.07, 0.52, 0.535)], "black", 0.2, False)
    zquad("body", -0.10, 0.10, 0.49, 0.58, -1.012, A["plate"], -1)
    rod("body", (0.14, 0.835, -0.30), (0.14, 0.86, -0.80), 0.010, "chrome", 5)
    rod("body", (-0.14, 0.835, -0.30), (-0.14, 0.86, -0.80), 0.010, "chrome", 5)
    rod("body", (0.14, 0.86, -0.80), (-0.14, 0.86, -0.80), 0.010, "chrome", 5)
    rod("body", (0.10, 0.36, -0.10), (0.30, 0.06, -0.14), 0.010, "steel", 5)

    # Four pipes into a silencer on the right
    for i, x in enumerate((-0.15, -0.05, 0.05, 0.15)):
        rod("body", (x, 0.60, 0.205), (x, 0.50, 0.26), 0.016, "chrome", 6)
        rod("body", (x, 0.50, 0.26), (-0.17 + i * 0.01, 0.26, 0.20), 0.016, "chrome", 6)
    rod("body", (-0.17, 0.26, 0.20), (-0.20, 0.26, 0.10), 0.030, "chrome", 8)
    exhaust_pipe(v, -0.98, x=-0.20, y=0.265, r=0.045)

    # Lamps: head, indicators, tail
    cyl("body", (0.0, 0.93, 0.635), 2, 0.095, 0.14, 14, "black", caps=False)
    zquad("body", -0.08, 0.08, 0.85, 1.01, 0.706, P_ROUND_WHITE, 1)
    for name, col in OVERLAYS["head"]:
        zquad(name, -0.08, 0.08, 0.85, 1.01, 0.710, RGLOW[col], 1)
    single_beam(0.0, 0.93, 0.72)
    for sx in (1, -1):
        rod("body", (sx * 0.19, 1.04, 0.45), (sx * 0.23, 0.92, 0.60), 0.007, "black", 5)
        lamp("ind", 0.20, 0.26, 0.885, 0.945, 0.605, P_ROUND_AMBER, 1, round_=True, sides=(sx,))
        rod("body", (sx * 0.08, 0.76, -0.98), (sx * 0.14, 0.74, -1.00), 0.007, "black", 5)
        lamp("ind", 0.13, 0.18, 0.715, 0.765, -1.004, P_ROUND_AMBER, -1, round_=True, sides=(sx,))
    lamp("brake", 0.0, 0.05, 0.70, 0.76, -1.008, P_ROUND_RED, -1, round_=True)
    lamp("rev", 0.0, 0.0, 0.0, 0.0, -1.0, P_ROUND_WHITE, -1, round_=True, sides=())

    # Mirrors on stalks above the bars
    for sx, name in ((1, "mirror_l"), (-1, "mirror_r")):
        rod(name, (sx * 0.30, 1.06, 0.44), (sx * 0.37, 1.14, 0.40), 0.007, "black", 5)
        box(name, (min(sx * 0.33, sx * 0.41), 1.13, 0.36), (max(sx * 0.33, sx * 0.41), 1.19, 0.41), "black", skip=("z-",))
        xa, xb = sx * 0.405, sx * 0.335
        Q(name + "_glass", [V(xa, 1.137, 0.357), V(xb, 1.137, 0.357), V(xb, 1.183, 0.357), V(xa, 1.183, 0.357)],
          [P_MIRROR.uv(0, 0), P_MIRROR.uv(1, 0), P_MIRROR.uv(1, 1), P_MIRROR.uv(0, 1)], (0, 0, -1))

    # What the rider turns: bars, instruments, fork legs, front mudguard, in the steering head's own frame
    XF[0] = to_steering
    try:
        for sx in (1, -1):
            x = sx * 0.10
            rod("steering", (x, 0.98, 0.50), (x, 0.60, 0.625), 0.022, "chrome", 8)
            rod("steering", (x, 0.64, 0.62), (x, R, zf), 0.028, "alu", 8)
            box("steering", (min(sx * 0.07, sx * 0.13), R - 0.035, zf - 0.035), (max(sx * 0.07, sx * 0.13), R + 0.035, zf + 0.035), "dark_steel")
            rod("steering", (sx * 0.02, 1.00, 0.48), (sx * 0.15, 1.06, 0.47), 0.011, "black", 6)
            rod("steering", (sx * 0.15, 1.06, 0.47), (sx * 0.34, 1.05, 0.40), 0.011, "black", 6)
            cyl("steering", (sx * 0.33, 1.05, 0.405), 0, 0.017, 0.12, 8, "rubber")
            rod("steering", (sx * 0.28, 1.05, 0.44), (sx * 0.39, 1.045, 0.53), 0.006, "black", 5)
            cyl("steering", (sx * 0.07, 1.03, 0.58), 1, 0.048, 0.06, 12, "black", cap_mat="white")
        box("steering", (-0.115, 0.955, 0.455), (0.115, 0.995, 0.545), "alu")
        sections = []
        for t in (165, 140, 115, 90, 65, 40, 22):
            sections.append((zf + 0.345 * math.cos(math.radians(t)), 0.07, R + 0.345 * math.sin(math.radians(t)) - 0.006, R + 0.345 * math.sin(math.radians(t)) + 0.006))
        tube("steering", sections, "chrome", 0.2, False)
    finally:
        XF[0] = None
    ANCH["steering"] = HEAD
    ANCH["steering_tilt"] = RAKE
    return None


def bike_entry():
    return dict(
        id="motorbike", build=build_bike, art=art_bike,
        name="Honda CB750", name_ru="Honda CB750",
        tip="0.75 l inline four · 73 PS · 5-speed, leans into corners; rider and pillion", tip_ru="0,75 л рядная «четвёрка» · 73 л.с. · 5 передач, наклоняется в поворотах; водитель и пассажир",
        W=0.2, sill=0.2, R=0.31, tw=0.12, track=0.04, axles=[0.73, -0.73], roof=[(0.6, 1.0), (0.5, 1.2), (-0.5, 1.2), (-0.6, 1.0)],
        seats=[(0.0, 0.84, -0.10), (0.0, 0.855, -0.66)],
        wheel=("spokes", (206, 208, 214), 5), kmh_max=200, rpm_max=10000,
        spec=dict(mass=250, idle=1100, redline=9000, curve=[[0, 35], [1200, 48], [3000, 58], [5000, 63], [7000, 64], [8500, 58], [9000, 50], [9800, 25]],
                  ratios=[2.55, 1.82, 1.42, 1.15, 0.95], reverse=2.6, final_drive=5.7, tire=0.31, cd_a=0.42, turn=2.8,
                  drive="rear", share=0.65, tank=18, color=0xB81C20, trunk=1, litres=0.75, diesel=False, tough=0.6, box=(0.8, 1.25),
                  nose=1.10, half_width=0.42,
                  extra=dict(bike=True, roll_pivot=0.5, headroom=2.4)))
