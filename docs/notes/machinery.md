# Machinery workstream notes

Branch `ws/machinery`. All logic for the new features is in new classes; shared files only got small hooks.

## Status per feature

| Feature | Status |
|---|---|
| 1. Dump truck load | done (server-tested via NBT/commands; client drawing compile-only) |
| 2. Box truck cargo | done (compiles only; no in-game click test) |
| 3. Bulldozer blade + tracks | done (blade pile / steering compile-only; see gaps) |
| 4. Towing with a rope | done (server-tested via NBT; item use compile-only) |
| 5. Car trailer | done (hitching/following server-tested via commands; winching and rendering compile-only) |

## How the player uses it

**Dump truck (KrAZ-256B).** Right-click the truck with any item in hand to load it (whole stack; sneak = one item;
empty hand still boards it; sneak + empty hand still opens the 54-slot body). The body must be down. Items thrown or
dropped (e.g. from a dropper) into the open bed are caught. Capacity is the 54 slots; a full load is 12 t and is added
to the vehicle mass that handling uses (traction, acceleration, braking). A heap in the texture of the most plentiful
block is drawn in the bed and grows with the fill. Raise the body with the existing tool key (R): from about 55% of the
lift, up to 6 items every other tick leave; block items are placed as blocks in a heap behind the truck (spreading wider
as it grows, up to 3 high; gravel and sand fall by themselves), anything else drops as items.

**Box truck (Mercedes 814).** Go to the back of the box and right-click: the first click opens the rear doors, the next
opens the 54-slot cargo container; sneak-click at the back closes the doors. They swing shut by themselves above 3 m/s.
Sneak-click anywhere else only prints a hint. The cargo adds up to 3.2 t of mass. Cargo spills when the vehicle is
destroyed (the existing trunk spill). Gap: there is no door model, so open doors are only signalled by message and sound.

**Dozer (D7G).** R lowers/raises the blade as before. While it is down: X toggles float (the blade stops cutting except
snow layers); [ and ] tilt the blade left/right (press again to level; float and tilt reset when lifted); a tilted
blade pulls the machine toward its low side. Earth cut by the blade now goes into a pile in front of the blade (15
slots, 3 t, adds mass, drawn as a heap before the blade) instead of dropping; lifting the blade lets the pile go ahead
of the blade (into a truck parked there, for instance). The pile spills if the dozer is destroyed and is saved in NBT.
Steering is skid steering: on the spot (below about 1 m/s) the tracks counter-rotate (about 54 deg/s); under way the turn
gets wider with speed and costs up to 30%/s of speed. Left and right tracks animate at their own speeds.

**Tow rope** (item `golfgti:tow_rope`, shaped recipe: string x6 + iron ingot). Use it on the pulling vehicle, then on the
vehicle to be towed (at most 24 blocks apart). The rope is 5 blocks long and pulls only when taut, with a spring-damper
force scaled by the towed mass, so a Golf cannot drag a dozer: past 40 kN the rope snaps and drops as an item (also if
stretched 6 blocks, or if the leader is out of reach for 30 s). It works with engine-off, driverless towed vehicles (they
are moved by server physics; a towed vehicle with a driver is not pulled, the rope only breaks). Use the rope again on
either vehicle to release it; it goes back to the player. Rendered as a sagging rope; persisted (`TowLeader` UUID in the
follower's NBT; the leader's entity id is synced). The towed mass is added to the leader.

**Car trailer** (item `golfgti:car_trailer`, recipe: 2 tyre sets, iron). Place it like a vehicle item. Sneak +
right-click the trailer with a pickup, Defender, box truck or dump truck backed to the drawbar (hitch within 2.4
blocks) to couple; sneak + right-click again to uncouple. Kinematics are a rigid drawbar with the axle running along the
trailer's heading: forwards, turning and reversing. It slips off if it gets stuck while the tractor drives on. A plain
right-click with a car standing behind the ramps and lined up within 40 degrees winches the car up over 2 s and locks it
to the deck (it cannot be driven or boarded; the ramps stand up); right-click again to winch it back down. Only
unlocked, wheeled, non-tool cars under 2.6 t. Punching the trailer picks it up (and frees the car). Trailer and car mass
count toward the tractor. Persisted (`Tractor`, `Carried` UUIDs).

Model: built in Java (`TrailerRenderer`) from boxes with a texture made by `tools/gen_machinery.py`, not through
`gen_fleet.py`, to stay out of the shared generator and `fleet.json`. This deviates from "existing mesh pipeline".

## Files added
- `src/main/java/dev/golfgti/entity/Machinery.java` (per-vehicle state: load, tipping, blade, tracks, carried flag)
- `entity/Tow.java`, `entity/TrailerEntity.java`, `entity/MachineryRegistry.java`, `item/TrailerItem.java`
- `src/client/java/dev/golfgti/client/render/LoadHeap.java`, `TowRope.java`, `TrailerRenderer.java`
- `tools/gen_machinery.py` (textures: tow rope, trailer icon, trailer body; run from the repo root, no dependencies)
- item models and recipes for the tow rope and car trailer; `docs/notes/machinery.lang.*.json`

## Hooks in shared files (for the integrator)
- `GolfEntity`: tracked data `MACH`, `LOAD`, `LOAD_SHOWN`, `TOW_LEADER`, `TOWED_KG`; field `machinery`; accessors in the
  "machinery access" block; `effectiveMass()` replaces `spec.mass` in the drive/traction/resistance lines; `tipLoad()`
  moved to Machinery; `Machinery.interact` is called in `interact` just before the overturned/locked checks (so key, fuel
  and repair items still win); tracked-vehicle yaw/scrub use `machinery.trackedYawRate/trackScrub`; the two blade cut
  points call `machinery.cutEarth`; `remove` spills the pile; `tick` skips simulation while carried; `canAddPassenger`
  is false while carried; NBT keys `Machinery`, `BladePile`, `TowLeader`.
- `CarActionPayload`: `BLADE_FLOAT=60`, `BLADE_TILT_LEFT=61`, `BLADE_TILT_RIGHT=62` (handled in the `default` branch of `handleAction`).
- `DriverControls`: keys `blade_float` (X), `blade_tilt_left` ([), `blade_tilt_right` (]). **Add these to the key-help
  overlay** (dozer section), together with R (tool).
- `GolfGti`: `MachineryRegistry.init()` and two creative-tab entries; `GolfGtiClient`: trailer renderer.
- Physics/keys engineer: the tow rope ignores `isLocked()`; the trailer refuses to winch a locked car; `Machinery.interact`
  returns null (falls through to the lock handling) for locked vehicles. Decide whether ownership should gate towing.
- Village/dealership: new items `MachineryRegistry.TOW_ROPE` and `TRAILER_ITEM`.
- New vehicles: `TrailerEntity.canTow(spec)` lists vehicles with a hitch by id (pickup, crew_pickup, box_truck,
  dump_truck); extend it. `Machinery.payloadKg()` sets a full body's weight for tipper, box and blade only.

## Lang
Merge `docs/notes/machinery.lang.*.json` into the lang files (no generator writes these).

## Verification actually done
- `./gradlew build` passes at every commit.
- Dev server (RCON, ports 25571/25581), stopped afterwards, no exceptions in the log:
  - dump truck: NBT-loaded 384 dirt, raised the body: trunk emptied, 229 dirt blocks placed behind plus item drops;
  - car trailer: coupled via NBT, towed by a pickup diagonally and in reverse, followed with the expected yaw; `Tractor` saved;
  - tow rope: link by NBT, towed saloon followed; the link dropped after a 16-block jump (snap) and the NBT was cleared.
- Not done: any client run (no `runClient`), so heap/rope/trailer rendering, track animation, key presses, the container UI,
  blade cutting and pile, player right-click interactions and trailer winching are untested in game. Multiplayer untested.

## Known gaps
- Box truck rear doors have no visual; blade float has no visual; no hopper input to the tipper (droppers and dropped items work).
- A towed vehicle with a driver is not pulled by the rope; towing does not slow the leader except through the mass term.
- Tipper bed dimensions are fixed to the KrAZ model (`Machinery.BED_*`); other tippers would need their own numbers.
- Trailer hitbox is a 3 x 3 x 1 box around the axle; players cannot stand on the trailer.
- Trailer jackknife is not limited by angle, only by getting stuck.
