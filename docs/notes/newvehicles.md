# New vehicles (workstream "newvehicles")

Three vehicles added to the fleet, each a spec in `data/golfgti/fleet.json` written by `tools/gen_fleet.py`. Their
drawing code is in the new `tools/gen_newvehicles.py`, which `gen_fleet.py` imports at the end of `FLEET` and which borrows
the generator's helpers (box, cyl, loft, Panel ...). They share the fleet atlas: their art sits on the shelf after the
existing vehicles (the shelf now ends at row 712 of the 790 the 944's art starts at, so about 78 rows are left).
All three use "basic damage" as the non-tearing fleet vehicles do; no shell tearing, no customs workshop (`Tuning.fits` is false).

Regenerate with `python3 tools/gen_fleet.py <id> --no-preview` (an id limits item icons and previews to that vehicle; meshes, atlas and
fleet.json are always rewritten, byte-identically for the older vehicles), then `python3 tools/gen_collision.py`. The generator also
writes names into the lang files; those keys were moved to `docs/notes/newvehicles.lang.en_us.json` / `.ru_ru.json` and the lang files
restored: **the integrator has to merge those two files** (names, tooltips, and `subtitles.golfgti.air_brake`).
Atlas `fleet.png` is a binary that other workstreams may also regenerate: after merging, rerun `gen_fleet.py` rather than merging the PNG.

Get them in game: creative tab "Golf GTI Mk2 & Fleet", or `/give @s golfgti:bus` (`golfgti:rally_car`, `golfgti:motorbike`).
Recipes are shaped crafting recipes (see `data/golfgti/recipe/`).

Shared changes outside the generators
- `VehicleSpec`: four optional spec keys read from fleet.json: `passenger_doors`, `loose_grip`, `anti_lag`, `bike` (all default off).
  `gen_fleet.spec_of` passes a vehicle's `spec["extra"]` dict through into the JSON (so `roll_pivot`/`headroom` can be overridden).
- `GolfEntity`: new code is in `busTick`, `throwRiders`, the loose-ground grip line, the anti-lag block in `tunedEffects`, and `spec.bike`
  branches (lean, tumble rest pose, overturned test, window/wiper/belt actions, panel-loss mask in `applyImpact`).
- `GolfRenderer`, `DashHud`, `CabinAcoustics`, `CarSounds`: bus door swing; bike wheel pairs, handlebar turn, no panes/belt lamp/cabin sound.
- New sound `air_brake` (`tools/gen_sounds.py`, `sounds.json`, `GolfGti.AIR_BRAKE`).

## 1. Ikarus 260 (`bus`)

- Real model: Ikarus 260 city/intercity bus. 11 m (nose 6.69, tail -6.83 world units), 10.3 t, rear-wheel drive, rear engine,
  10.6 l Rába-MAN diesel 192 PS (torque curve peak ~706 N·m at 1400 rpm, 600-2300 rpm), five-speed (7.0 ... 1.0, final 4.8), 250 l tank, tough 3.0, twin rear tyres.
- Body from the existing `loft` (flat tall shell), driver's cab from the default interior, 39 passenger seats in ten 2+2 rows (orange
  vinyl, pedestals, yellow poles and a grab rail), floor and headlining, roof hatches, route sign, grille, four lamps a side, indicators,
  rear louvres over a solid engine cover, white waistband and name decals. The entity takes 40 riders (driver + 39); seat order is boarding order.
- Doors: the right-hand front door swings open (85 degrees, smoothstep over about a second) whenever the bus is at rest (< 0.6 m/s) and
  shuts when it sets off; the mirrors stay on the body. The server plays `air_brake` (a hiss plus a door-cylinder cough) on each transition.
- Not done: middle/rear passenger doors are drawn lines only; doors open on speed, not on the door key; no separate passenger-door sound.

## 2. Lancia Delta HF Integrale (`rally_car`)

- Real model: Lancia Delta HF Integrale 16V. 3.9 m, 1230 kg, permanent four-wheel drive (share 1.0), 2.0 l 16V turbo, 210 PS, 298 N·m at 3500 rpm,
  redline 6700, five-speed (3.909 ... 0.911, final 3.5), 55 l, steer limit from a 5.2 m turning circle.
- Features: shield grille, rectangular lamps, four-lamp rally pod on a bar on the nose (lights with the main beam), roll cage (main hoop, front hoops,
  door bars, roof bars, rear stays), mud flaps at all four wheels, roof spoiler, tow eyes, gold spoked wheels, blue/sky/red livery stripes,
  door roundels with a "1", team and model names, racing seats with red-striped cloth.
- Loose-surface grip: `loose_grip: 0.8` means that on dirt, gravel, sand and snow the car recovers 80 % of the grip the surface takes away
  (applied after the existing `offroad` term). E.g. gravel: 0.68 -> 0.94 against 0.68 for a Golf.
- Anti-lag (`anti_lag`): lifting the throttle above 3800 rpm makes the turbo flutter (reuses `turbo_blowoff`) and starts 14-28 ticks of exhaust pops and
  flames (reuses `exhaust_pop`), client-side like the existing tuned-car effects.
- Not done: no hood/roof stripes (flank stripes only); no mud splash texture; no co-driver items.

## 3. Honda CB750 (`motorbike`)

- Real model: Honda CB750 (RC42-era four). 250 kg, rear drive, 0.75 l inline four, 73 PS, peak 64 N·m at 7000 rpm, redline 9000,
  five-speed (2.55 ... 0.95, final 5.7 folding the primary reduction in), 18 l, 2.8 m turning circle, hit box 0.8 x 1.25.
- Mesh: spoked wheels (slim front, fat rear), double-cradle frame, finned four-cylinder engine, four-into-one pipes to a silencer on the right
  (it is the `exhaust` part, so it can hang off), chain and sprocket, swing arm and shock, tank with "HONDA" and side cover "CB750", seat, grab rail, rear mudguard with plate,
  head lamp with its beam, indicators, tail lamp, mirrors. Forks, handlebars, instruments and front mudguard turn with the bars (the front wheel is drawn
  twice, mirrored, as every other vehicle's wheels, so that both faces show spokes).
- Lean: client-side body roll = `-atan(lateral accel / g)` smoothed, capped at 42 degrees, about the ground line (the riders are drawn inside the same body frame, so they lean with it).
- Crash: an impact change of speed of 7 m/s (about 25 km/h) or more makes the bike go down on one side (`upset` with a roll kick, comes to rest at 90 degrees),
  throws every rider forward and sideways with the speed it had (`throwRiders`: stopRiding, velocity, `flyIntoWall` damage), clears belts. A downed bike
  counts as overturned and is righted with the handbrake key like a car.
- No doors/belts/windows/wipers: no such parts exist in the mesh; windows and wipers actions are ignored on a bike, belts cannot be toggled, the belt warning lamp and
  windscreen/pane drawing are skipped, door/glass/bonnet/bumper damage bits are masked in `applyImpact`, and the cabin muffling/tyre-roar mix is off (the rider is always in the open air).
- Known gaps: the rider uses vanilla's seated pose (legs forward, not bent at the knee); a bike with nobody on it does not fall over by itself on its stand;
  headlamp, indicators and mirrors do not turn with the bars; no pillion-specific pose.

## What was verified (and what was not)

- Each vehicle: `./gradlew --offline build` passes after the commit (compiles, resources load as JSON only at runtime, so fleet.json parsing is **not** exercised by the build).
- Offline software renders (`tools/out/fleet_<id>_*.png`, saved as `docs/ikarus_260.png`, `docs/lancia_delta_integrale.png`, `docs/honda_cb750.png`) were looked at from
  front, rear and side and fixed (bus rear glass covered, rally spoiler position, bike tank lettering and mirrors).
- `gen_collision.py` measured an outline for each (bus 28 slices, rally car 11, motorbike 5).
- **Not run in Minecraft**: no client or server was started. The door animation, air-brake sound, riders' seated poses, lean, the crash/throw and anti-lag effects, and the
  rally car's gravel handling are written to the existing code paths but untested; the physics workstream's hitbox work for long vehicles will affect the bus.
- Merge risks: `fleet.png` (regenerate), `fleet.json`/`collision.json` (regenerate), `GolfEntity`/`GolfRenderer` hunks near the places listed above.
