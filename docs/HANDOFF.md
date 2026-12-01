# Handoff: state of the Golf GTI Mk2 mod

Written at the end of a long working session so that the work can continue in a fresh chat. Read this together
with `README.md` (player-facing description of every feature).

## Where things are

- Repository `WaspNeedle61/qltaoafr`. `main` holds only a one-line README. All of the mod lives on branch
  `hoplite/pella-2b163c21`, open as pull request #1 ("Add Golf GTI Mk2 car mod for Fabric 1.21.1").
- Fabric mod for Minecraft 1.21.1, Yarn mappings, Java 21, Fabric Loom 1.9.2. Mod id `golfgti`.
- Build: `./gradlew build` (JDK 21). The jar is `build/libs/golf-gti-mk2-1.1.0.jar`.

## What the user asked for, in order

1. Check the project and build the jar. Done.
2. More realistic car and interior, and crash damage physics. Done, tested in game.
3. Much heavier destruction: flying debris, rollovers, fire, explosions, deeper crushing. Done, tested in game.
4. A head unit that plays the player's own tracks, and Russian localization. Done; screen tested in game, playback
   confirmed by capturing the game's audio output (see "Testing without a sound card").
5. Twelve improvements, listed below. All have since been run in game; the pull request description records what was observed. Not yet seen: the reverse position of the gear lever (the gear engages), rain spray as distinct from the rain itself, a second player, singleplayer.
6. MP3 in the head unit (`Mp3Stream`, JLayer) and cabin acoustics (`CabinAcoustics`, `SoundSystemMixin`: a low-pass filter per playing sound, plus interior engine and cabin-drone loops). Measured from the audio capture, not listened to.

## The twelve items of the last request and their status

"Tested" means seen working in a running client and server in this session.

Fix what breaks the illusion
- Occupants turn with a rolling car and the first-person camera rolls. `EntityRenderDispatcherMixin` seats the
  passenger in the body frame (see version 1.2.0 below), `CameraMixin` rolls the view, `GolfEntity.getPassengerAttachmentPos` keeps the
  head where it belongs. First-person roll was filmed and looks right. The third-person view of an occupant in
  an overturned car was NOT seen yet (the test villager was thrown out because it had no belt). `Belts` was
  added to the entity NBT so that `summon ... {Belts:1,Passengers:[{id:"minecraft:villager",NoAI:1b}]}` with
  sideways `Motion` into a wall gives a belted passenger in a car on its roof: do that and look.
- Flat tyres are drawn squashed (`CarMesh.drawFlatTyre`, mesh part `tyre`), the corner sags. Tested.
- Reverse gear moved to beyond first, left and forward (`GEAR_CELLS` in `GolfRenderer`). Not looked at in game.
- Sounds: all regenerated after a measured audit (`tools/gen_sounds.py`), seven new ones (stall, grind, belt,
  scrape, burst, wind, gravel). Captured in-game audio shows a 30 Hz firing tone at idle, 220 Hz at the limiter,
  the 400/500 Hz horn, silence with the engine off, no clipping. Nobody has listened to them with ears.

Driving feel
- Manual clutch (toggle K, pedal G), stalling and bump starting. Tested: gear refused without the pedal,
  pulling away, stalling when braked to a stop in gear, stalling when started in gear. Bump start not tested.
- Per-wheel suspension: each wheel follows the ground, the body takes terrain roll and dips on landing
  (`clientTick`, `wheelTravel`, `terrainRoll`, `heave`). Compiles; not judged visually on kerbs yet.
- Surfaces: `GolfEntity.Surface` (road, dirt, gravel, sand, snow, slick, ice) sets grip and rolling drag; dust,
  snow and rain spray particles, step-sound tyre roar, gravel and wind loops, skid marks (`SkidMarks`). Coasting
  on sand against stone was measured on the server. Particles and skid marks were NOT looked at.
- Wear and gauges: coolant temperature (dashboard needle and HUD gauge), brake fade, tyre wear with blow-outs,
  five new HUD lamps in a row above the cluster (oil, coolant, brake, belt, tyre). The HUD gauge was seen;
  the lamps, overheating and tyre wear were NOT tested.

Destruction
- Driving through fences, glass panes, glass, leaves and plants (`smashThrough`, `SmashPayload`). Tested from
  the driver's seat and with driverless cars; no "moved wrongly" warnings.
- Loose parts: bonnet, doors and tailgate flap on their hinges, bumpers and exhaust drag, mirrors and exhaust
  drop off as debris (`LOOSE` tracker, `L_*` flags). A parked car with everything loose was seen. Flapping at
  speed, the bonnet tearing off above 86 km/h and the dragging sparks were NOT seen.
- Dirt and scratches: overlay passes with `dirt.png` and `scratches.png` (`CarMesh.drawGrime`). Seen at full
  strength and after a real slide. Dirt building up while driving and washing off in rain was NOT tested.
- Seat belts (key O) reduce injury to 35%; unbelted occupants are thrown out of heavy crashes and rolls. A
  villager was thrown out as expected. A survival-mode player, the belt visuals (`belt_worn_0..3`) and the belt
  lamp were NOT tested.

Version 1.2.0 (all run in game, see the pull request for what was observed)
- Gear lever by hand: `GearLever` (client). `GolfRenderer.drawGearLever` reports where the knob is relative to the
  eye; aimed at and with the attack key held, `EntityLookMixin` hands mouse movement to `GearLever.drag`, which
  moves the lever through the gate and calls `GolfEntity.selectGear` / `gearGate`. The shift up / down keys are
  gone. `ClientPreAttackCallback` keeps the click from hitting anything, the car itself included.
- Mirrors: `MirrorRenderer`. The glass quads are the parts `mirror_l_glass`, `mirror_r_glass`, `mirror_in_glass`
  (turned towards the driver's eye by `mirror_glass` in the generator). Before each frame one visible mirror is
  redrawn: the camera goes to the eye's reflection behind the glass (`CameraMixin`), looking square through it
  with an off-centre frustum whose near plane is the glass (`GameRendererMixin.getBasicProjectionMatrix`), into a
  small framebuffer, in the game's own panorama mode. Chunk culling loops for ever on an off-centre frustum, so
  the second projection the game asks for per pass is a centred one of the same reach. Not live in third
  person, from outside, or with Fabulous graphics.
- Occupants are drawn in the frame of the body shell (`GolfRenderer.applyBodyFrame`, shared by the car, its
  occupants and the mirrors), sitting on the cushion heights in `EntityRenderDispatcherMixin`, scaled to clear the
  headlining and squashed under a crushed roof. Before, they were only turned with a rolled car and sat low
  enough for their feet to go through the floor. The first-person camera still rides the entity position, not
  the body frame: on a slope the view does not pitch with the car.
- Number plates have a black backing: their back faces showed through the culled bumper skin from below.

Version 1.3.1 (all three seen in game)
- White specks under the dashboard: the fascia runs down to the floor but its atlas panel `P_DASHFACE` ends at
  y = 0.40, so the lowest rows sampled the neighbouring panel, the front number plate. The projection is clamped.
- Rain in the cabin: `WorldRendererMixin` redirects the height the game draws each rain column down to
  (`World.getTopY` in `renderWeather`) so that columns over a car stop at its roof, and drops the splash particles
  of `tickRainSplashing` that would land under a car.
- Wipers: `render/WindscreenRain`. A 40 x 16 grid of wetness per car over the windscreen (points from the `screen`
  anchor), drawn with `textures/entity/drops.png` (`tools/gen_damage.py`); cells swept by a blade between two
  frames are cleared (blade angle from `wiperAngle`, blade extent from the `wiper_blade` anchor). Client-side only,
  each viewer has their own drops. The rear window and side glass stay dry.

Version 1.3.0
- Seen in game: wreckage can be stood on and is pushed by a player; key cutting and locking ("The car is locked");
  spare wheel fitted in creative; the fuel pump (20 to 25 l); head unit with playlist and shuffle buttons, the clock
  and a click on the seek bar (0:04 to 0:38 of 1:00); with two clients on one server, a passenger's client was sent
  a 10 MB track it lacked (byte-identical), and a crash with both aboard left both seated with no errors; the door glass wound down with V.
- Compiled but NOT seen or heard in game: echo in enclosed spaces (`CabinAcoustics.listen` / `tuneRoom`, an EFX
  reverb on an auxiliary send), the blown-exhaust loop, pad wear and brake pads, tyre set, coolant, the jack check in
  survival,
  `feelForGround` for driverless cars, `MAY_SMASH` (no predicted block smashing when the server would
  refuse), queued track uploads (a second track asked for while the first was still uploading used to be dropped).
- Still never tested: singleplayer, rain spray, loose parts tearing off, the built jar in a normal launcher.
- `TrackRelay` keeps up to three tracks in server memory (16 MB each) for ten minutes.

Fixes made earlier at the very end of a session (they compile):
- seat belt key changed from L to O (L is vanilla's advancements key and opened that screen);
- `GameRendererMixin` hides the floating first-person hand while seated in the car;
- occupants sit lower under a crushed roof (a head was poking through a flattened roof);
- car sound loops are placed ahead of a listener who is inside the car (the engine was all in the right ear);
- `Belts` saved in NBT.
The first thing to do in a new session is to start the game and check that these three mixins apply without an
injection error, then go through the NOT tested points above.

## Known rough edges

- Debris lies for twenty minutes, is solid once at rest (`isCollidable`), is knocked on by cars and salvaged by using it. Compiled, not yet seen in game.
- `door_l_center` / `door_r_center` anchors are the centres of the doors alone (they used to include the mirror).
- The head unit shares only file names between players. MP3 is decoded by the bundled JLayer library (LGPL).
- Server-simulated (driverless) cars now sample the ground under each wheel (`feelForGround`) for traction; the lean itself is client-side animation as for any car. Compiled, not yet seen in game.
- A client that predicts a smashed block is corrected by the server if `mobGriefing` is off, which shows as a hiccup.

## Code map

Common (`src/main/java/dev/golfgti`)
- `entity/GolfEntity.java` (about 2,500 lines): everything about the car. Sections are marked with comment
  rules: state access, tick, physics (`simulate`, `simulateTumble`, `detectImpact`, `vault`, `smashThrough`),
  server (`serverTick`, `tickWear`, `tickDamage`), crash damage (`applyImpact`, `spawnDebris`, `shed`, `explode`,
  `repair`), client (`clientTick`, `spawnEffects`), interaction, passengers, persistence.
  The driver's client simulates the car and sends `CarStatePayload` every tick; the server owns switches,
  damage, parts, fire, wear. Client hooks are static fields set in `GolfGtiClient` (`clientStateSender`,
  `clientImpactSender`, `clientActionSender`, `clientSmashSender`, `clientSkid`, `clientScrape`).
- `entity/DebrisEntity.java`: torn-off panels, wheels, mirrors, exhaust.
- `net/`: `CarStatePayload`, `CarActionPayload` (switches; `SEATBELT` is the one action any occupant may send),
  `CarImpactPayload`, `CrashFxPayload` (server to client), `RadioPayload`, `SmashPayload`.
- `GolfGti.java`: registration and server packet handlers.

Client (`src/client/java/dev/golfgti/client`)
- `render/GolfRenderer.java`, `render/CarMesh.java` (mesh loading and all drawing helpers), `render/CrashDeform.java`
  (per-vertex crush), `render/DebrisRenderer.java`, `render/CrashFx.java`, `render/ShardParticle.java`,
  `render/SkidMarks.java`, `render/RollTransform.java`, `render/SmokeParticle.java`.
- `radio/`: `HeadUnitScreen`, `RadioPlayer`, `RadioSound`, `TrackLibrary`.
- `DriverControls.java` (keys), `GearLever.java` (the lever in the hand), `DashHud.java`, `CarSounds.java`, `mixin/`;
  `render/MirrorRenderer.java` (live mirrors).

Generated assets (never edit the outputs by hand)
- `tools/gen_assets.py`: mesh `models/entity/golf_gti.json` (named parts and anchors), both 2048 atlases, HUD sheet,
  icons, previews in `tools/out/`. It checks its own export (`verify_export`). The renderer relies on these
  part names: `body_paint`, `body`, `glass`, panels `bonnet`, `bumper_front`, `bumper_rear`, `door_l`, `door_r`,
  `hatch` (each with optional `_paint`, `_glass` and a `_center` anchor), `wheel`, `wheel_bare`, `tyre`, `brake`,
  `mirror_l`, `mirror_r`, `exhaust`, `belt_worn_0..3`, `steering`, `wiper`, needles, `gear_lever`, `handbrake`,
  pedals, and lamp overlays `lt_*`, `beam_*`. Hinge anchors: `bonnet_hinge`, `hatch_hinge`, `door_l_hinge`,
  `door_r_hinge`, `exhaust_mount`. Seat, axle and exhaust constants in `GolfEntity` mirror the generator.
- `tools/gen_damage.py`: `cracks.png`, `scratches.png`, `dirt.png`, shard particle textures.
- `tools/gen_sounds.py`: every `.ogg` (needs numpy and ffmpeg with libvorbis).
- Python: `uv venv /tmp/venv && uv pip install --python /tmp/venv/bin/python numpy pillow`.

## How the mod was tested (reproducible)

- JDK 21 from Adoptium unpacked to `/tmp/jdk`; `apt-get install xvfb xdotool libgl1-mesa-dri mesa-utils imagemagick`.
- Server: put `eula=true` in `run/eula.txt`; `run/server.properties` with `online-mode=false`,
  `level-type=minecraft\:flat`, `enable-rcon=true`, `rcon.password=test`, `rcon.port=25575`. Start with
  `./gradlew runServer --args="nogui"`. Commands are sent over RCON with a 30-line Python client.
- Client: `Xvfb :99 -screen 0 1280x720x24`, then
  `DISPLAY=:99 LIBGL_ALWAYS_SOFTWARE=1 ./gradlew runClient --args="--username Driver --quickPlayMultiplayer localhost:25565 --width 1280 --height 720"`.
  Keys are pressed with `xdotool`, screenshots taken with `import -window root`, films with `ffmpeg -f x11grab`.
- Driverless crash tests: `summon golfgti:golf_gti x y z {Switches:0,Motion:[0.0d,0.0d,2.2d]}` (2.2 blocks per
  tick is 160 km/h), then `data get entity ... Damage|BrokenParts|Loose|Roll|Char|EngineHealth`.
  `Damage` packs seven zones, eight bits each (front L, front R, rear L, rear R, side L, side R, roof).
  The flat test world is grass, which now counts as dirt: lay stone for speed tests.
- Read the state of the car the test player sits in with `execute as Driver on vehicle run data get entity @s <path>`.
- Testing without a sound card: OpenAL Soft can write to a file. Start the client with `ALSOFT_DRIVERS=wave` and
  `ALSOFT_CONF` pointing at a file containing `[general]` `drivers = wave` and `[wave]` `file = /tmp/game_audio.wav`.
  The file is 32-bit float stereo; analyse its tail with numpy.

## Ideas the user was offered and has not asked for

More cars (16V, base model, Mk1), customisation (plates, wheels, lowering, sunroof), ownership (keys, fuel pump
block, jack and spare wheel, workbench), head unit playlists, seek bar and streaming tracks to other players.

## Fleet (v1.4.0)

- Eight more vehicles (saloon, estate, coupe, pickup, crew_pickup, box_truck, dump_truck, bulldozer), all `GolfEntity` with a different `VehicleSpec` (`entity/VehicleSpec.java`). The Golf's spec is written out in Java; the rest are read from `data/golfgti/fleet.json`.
- `tools/gen_fleet.py` owns the fleet's meshes, atlas (`fleet.png`, `fleet_paint.png`), icons, item models, recipes, lang entries and `fleet.json`. Its meshes are far simpler than the Golf's (about 1,500 quads against 9,000).
- `CarMesh` holds one mesh per vehicle; `CarMesh.select(car)` picks the one drawn from. Anything that reads anchors outside `GolfRenderer.render` must select first.
- Mesh additions: `wheel_rear` (twin wheels), `wheels.4+` (second rear axle, shares the state of wheels 2 and 3), `tool` / `tool_paint` with `tool_pivot`, `tool_rest`, `tool_active`, `track_pad` with `track` and `track_pitch`, and the anchors `pane_split`, `crumple`, `bumper_lamp_z`.
- `F_TOOL` switch (key R, `CarActionPayload.TOOL`): dozer blade down (cuts `shovel_mineable` blocks through the existing smash path) or tipper body up (empties the load behind).
- Checked in-game under Xvfb with a dev server and client: all nine render, lorry and coupe drive, the dozer cuts a two-high dirt bank and drops the dirt, the tipper raises and empties. Not checked: crash damage, debris, mirrors, rain, wipers and belts on the new vehicles; the dozer slewing; multiplayer with a second client.
- Known limits: only the cab hitbox of long vehicles collides with entities; rear doors are not separate panels; the tracks do not counter-rotate when slewing.

## Real counterparts (v1.5.0)

- The eight fleet vehicles are now modelled on real ones: saloon = Mercedes-Benz 190 E 2.0 (W201), estate = Volvo 240 estate (B230F), coupe = Porsche 944 S2, pickup = Toyota Hilux N50 2WD (22R) (replaced in 1.11.0 by a 2000 Dodge Ram 1500, see below), crew_pickup = Land Rover Defender 130 crew cab (200Tdi), box_truck = Mercedes-Benz 814 (LK), dump_truck = KrAZ-256B, bulldozer = Caterpillar D7G. Registry ids are unchanged; only names, shapes and figures changed.
- `FLEET` in `tools/gen_fleet.py` holds the real figures: dimensions in metres, `spec` with mass, idle, red line, a torque curve in N·m drawn through the factory's peak torque and peak power, gear ratios, final drive, tyre radius, drag area, turning radius, tank, engine size and fuel. `spec_of` turns them into `fleet.json`.
- `VehicleSpec` gained an own torque curve (`curve`, `idle`, `redline`), `topGear` (the D7G has three), `fuelIdle` / `fuelPower`, and `rpm()` now maps the Golf's engine speeds onto each engine's idle-to-red-line range (`rpmSpan()` for differences).
- Mesh additions: `pod`, `pod_paint`, `pod_lt` with `pod_hinge` and `pod_angle` (the 944's pop-up lamps, raised while the dipped beam is on), and `kmh_max` / `rpm_max` for the dial scales.
- Sources and confidence: power, torque, weights, tanks, top speeds and the car gearboxes were checked against published figures. The gear ratios and axle ratio of the 814, the Hilux gearbox and final drive, and several overhangs and heights are from memory or estimated, as are the D7G ratios, which are derived from its travel speeds (3.7 / 6.5 / 10 km/h at 2,000 rpm). The 814's torque is taken as 402 N·m; one source gives a higher figure.
- Checked in-game: all nine render; the 944's lamps rise at night; the 190 E reached about 140 km/h in 20 s and fifth gear; the KrAZ settled at about 62 km/h in fifth; the D7G stays in three gears and slews; the KrAZ body raises. Not checked: the D7G's top speed, fuel use, crash damage and debris on the new shapes, a second client.

## Fleet bodywork (v1.6.0)

- `tools/gen_fleet.py` `loft` now builds each section from a dense profile (rolled-under sill, crease, rounded shoulder, glass, cant rail, crowned top), and `warp` bows and rakes nose and tail afterwards. `ring(z)` still returns the four key points; `B.skin(z, y)` follows the real surface and is what details should be placed with.
- Paint is shaded per vertex: `paint(..., bright=)` picks a brightness along the ramp in `fleet_paint.png` (`shade_of`). The art is drawn at `K = 2` pixels per unit into a 2048 px atlas.
- Wheels have a set-back face with cut-out openings and a brake disc behind; glass has rubbers; bonnets and boot lids have shut lines; cars have a scuttle panel.
- About 4,000 to 5,000 quads per vehicle now (Golf: 9,000).
- Checked in-game beside the Golf at eye level, front and rear, all nine; the 944's lamps still rise; a cockpit view; the tipper. Assets can be hot-reloaded in a dev client by copying them into `build/resources/main` and pressing F3+T.

## Shell tearing (v1.7.0, Golf only)

- `PARTS` gained `P_FRONT_CLIP`, `P_REAR_CLIP`, `P_ROOF` (bits 25 to 27). `VehicleSpec` has `tears` and the planes `cutFront`, `cutRear`, `cutRoof`, `cutLining` (`"cuts"` in the Golf's spec; the fleet has none and never tears).
- Server: `GolfEntity.tearShell(section, thrown, force)` spawns a `DebrisEntity` of kind `FRONT_CLIP` / `REAR_CLIP` / `ROOF` carrying the car's parts mask and crush (`setShell`), marks what went with it as lost, and applies the consequences (engine dead, tank gone, rear passengers and boot thrown out). Triggers sit at the end of `applyImpact`, in `explode()` and in the explosion branch of `damage()`. `repair()` keeps torn sections torn; `refit()` (iron block) restores one.
- `damage()` also routes projectiles (glass), mobs (`batter`), tools (`smash`) and blades (`slash`) into damage instead of the pick-up counter. `onStruckByLightning` is overridden.
- Client: `CarMesh` splits `body_paint`, `body` and `glass` quads at the two planes on load and classifies every quad by section; `setCut(mask)` leaves sections out for the car, `setOnly(section)` draws one for wreckage (`DebrisRenderer.drawShell`). Anything drawn outside `GolfRenderer.render` must leave both at 0.
- Checked in-game: each section missing alone and all together; a wall at about 120 km/h (front clip off, crumpled, car on fire) and at 180 km/h (all three sections as wreckage); TNT behind the car (rear clip); a pickaxe on the side (glass, mirror, dents, door off); a sword (tyre); an iron block (roof back). Not checked: the roof peeling in a rollover, a broadside, lightning, mobs, arrows, saved worlds reloading torn cars, a second client.
- Known limits: the rear clip keeps the stretch of roof above it, so a car that has lost only its roof still has a hoop over the back seat; door window frames stay on the doors; the hitbox and mass do not shrink with the car.

## 1.8.0: Golf Customs

- `tuning/Tuning.java` is the whole catalogue: slots, options, prices and what each does to the physics. A car carries
  it as one long (`Mods` in NBT, three bits a slot); `GolfEntity.getMods()` is read by `simulate()`, the renderer and
  the sounds. `tuning/Customs.java` is the server-side till; `block/CustomsWorkbenchBlock` opens the sheet
  (`OpenCustomsPayload`), `client/CustomsScreen` is the sheet and sends `TunePayload` orders.
- While the sheet is open the client sets `previewing`/`previewMods`/`previewColor` on the car, so the car in the
  world wears the preview too; `getFittedMods()` is what is really there.
- Parts: `tools/gen_customs.py` writes `models/entity/golf_customs.json` and its atlas; `CarMesh.loadCustoms` adds
  them to the Golf's parts as `mod_<part>`. They are drawn with `CarMesh.CUSTOMS` / `CUSTOMS_PAINT` after everything
  that uses the Golf's own atlas (one buffer at a time: see the order in `GolfRenderer.render`). Finishes and liveries
  are overlays mapped by position in `CarMesh.drawOverlay`.
- Art, block models, recipes: `tools/gen_customs_art.py`. Sounds: `tools/gen_customs_sounds.py`. Language and
  `sounds.json` entries: `tools/gen_customs_lang.py`.
- Checked in-game under Xvfb (dev server and client): every body part, wheel, finish, livery, neon and tint renders;
  the sheet opens from the workbench, previews, buys with emeralds in survival (and refuses when short), is free in
  creative; the captured audio shows the workshop sounds playing. Not checked: how the performance parts feel on the
  road (the multipliers are applied in `simulate()` but nobody has driven them), the turbo and exhaust sounds while
  driving, the three horns, custom parts on a crashed or torn car, a second client, and the sounds by ear.
- Known gaps: wreckage of a torn-off custom bumper is drawn as the standard one (closed in 1.14.0); rim colour on the standard alloys
  tints the whole rim; the order sheet is laid out for GUI scales 2 and 3 at 16:9.

## 1.9.0: the Porsche 944 in detail, and in the workshop

- `tools/gen_fleet.py` models the 944 S2 (`coupe`) far more closely than the rest of the fleet: see `details_944` and
  the 944-only interior code. Its shell dimensions and running gear are unchanged.
- `Tuning.fits(spec)` says which cars the workshop takes: the Golf and the 944. A car's parts are in
  `models/entity/<id>_customs.json` (`golf_customs.json` for the Golf); `CarMesh.loadCustoms` loads whichever exist.
- `tools/gen_customs.py` fits the 944's parts to its mesh as `gen_fleet.py` wrote it (class `Stock` measures bumper
  plans, sill width, deck and bonnet heights), so run it after `gen_fleet.py` whenever the 944's shape changes. Its
  file carries the anchor `additive`: the bumper options are drawn beside the standard bumpers, not instead of them.
- `Tuning.stats(spec, mods)` gives the bars of the order sheet; the 944 starts above the Golf.
- Verified only by `./gradlew build` and by offline renders (`tools/out/fleet_coupe_*.png` from `gen_fleet.py`, and a
  throwaway flat-shaded render of the customs parts on the 944). At the owner's request nothing here was run in
  Minecraft: the 944's new model, its parts in the workshop and the order sheet on a 944 are all unchecked in-game.

## 1.10.0: the Mercedes-Benz 190 E in detail, and in the workshop

- `tools/gen_fleet.py` models the 190 E (`saloon`) to the 944's level: see `details_190e` and the saloon's interior
  code. The 944's helpers it shares (`brake_944`, `cluster_944`, `pedals_944`, `plate9`) took parameters; the
  high-density art of both cars is packed by a max-rects packer into rows 790-2048 of the fleet atlas (14% free).
  Every other vehicle's geometry and anchors were compared with the previous commit and are identical.
- `tools/gen_customs.py`: `FITTED = ("coupe", "saloon")` lists the fleet cars that get workshop parts; `fitted()`
  builds them from the car's own mesh. Add an id there and to `Tuning.fits` to take in another car.
- Verified only by `./gradlew build` and offline renders, as for 1.9.0; nothing about the 190 E has been run in
  Minecraft.

## 1.11.0: Dodge Ram in place of the Hilux, off-road tuning, workshop repairs

- `pickup` is now a 2000 Dodge Ram 1500 regular cab 4x4 (5.9 V8, NV3500, all-wheel `drive`), modelled in
  `tools/gen_fleet.py` to the level of the 944 and 190 E (`details_ram`, `VIEWS_RAM`). The id, item and recipe are
  the Hilux's. Its mesh carries the anchor `bed` (bulkhead z, tailgate z, floor y, rail y, inner half-width). The
  fleet atlas grew to 2048x4096 to hold its art; every other vehicle's geometry and anchors are identical to before.
- `Tuning.offroader(spec)` marks a vehicle that is tuned as an off-road truck. For it the suspension slot holds lift
  kits (`rideDrop` is negative; the renderer scales the wheels up by half the lift), the tyre slot has mud tyres,
  `Tuning.offroad(spec, mods)` adds to `spec.offroad`, the spoiler slot is gear in the bed (drawn on the body: anchor
  `bed` in `pickup_customs.json`), and `Tuning.variant` gives the slots their own option names
  (`golfgti.customs.<slot>_offroad.N`; engines are named per vehicle, `engine_<id>`). `stats()` returns a fifth
  value for it. Parts: `fitted_offroad` in `tools/gen_customs.py`.
- Repair: `GolfEntity.repairCost()` (from tracked data, so the client shows the same price) and `workshopRepair()`;
  ordered with `TunePayload.REPAIR`, first row of the sheet.
- Verified only by `./gradlew build` and offline renders. Nothing in this version has been run in Minecraft: the Ram,
  its parts, lift kits and wheel scaling, the repair order and the 4096-high atlas are all unchecked in-game.

## 1.11.1: the proving ground

- `tools/gen_proving_ground.py` draws the site into a grid and writes it as fill commands to
  `data/golfgti/function/proving_ground.mcfunction` (run with `/function golfgti:proving_ground`) and as a plan to
  `docs/proving_ground.png`. Edit the generator, not the function. It relies on `GolfEntity.surfaceUnder` for what
  each strip of ground does, and on wooden fences being smashable for the cones.
- Not run in Minecraft: the command syntax, block states and whether every chunk of the site is loaded when the
  function runs are unchecked.

## 1.12.0: the rest of the fleet in detail, and in the workshop

**Nothing in this version was run in Minecraft.** It was verified only with `./gradlew build` (JDK 21) and the offline
renders `tools/gen_fleet.py` writes to `tools/out/`. Everything below needs a look in the game.

Models (`tools/gen_fleet.py`):
- Shared helpers the five vehicles are built from: `cabin_art` / `cabin_fleet` (dashboard, dials via `cluster_art_fleet`
  and table `CLF`, door cards, seats, pedals, column), `wheel_art_fleet`, `tread_art`, `drum_brake`, `leaf_spring`,
  `coil_spring`, `damper`, `silencer`, `ladder_frame`, `lorry_gear`, `badge`, `plate_art`, `strip_art`, `chequer_art`.
- Per vehicle an `art_*`, `details_*` (FLEET key `extras`), `interior_*` (`interior_fn`), `brake_*` (`brake_fn`) and a
  `VIEWS_*` set (`views`): `240` (estate), `defender` (crew_pickup), `814` (box_truck), `kraz` (dump_truck), `d7g`
  (bulldozer). Close-ups: `python3 tools/gen_fleet.py <id> --views=front34,dash,...`.
- The bulldozer has no lofted shell: `bulldozer()` hands its dimensions to `details_d7g` and calls `station_d7g` in
  place of `dozer_station` (kept as the fallback).
- Ids, FLEET dimensions and specs, part names and anchors are unchanged. `crew_pickup` gained the anchor
  `bed = [z_front, z_rear, floor_y, rail_top_y, inner_half_width]`. The `dial_*` anchors moved with the new dashboards,
  and `bonnet_center` / `exhaust_center` follow the parts' bounds. `data/golfgti/fleet.json` must not change for a
  model edit: check it with `git diff` (a part poking past the old bounds moves nose/tail/half_width; the D7G's
  drawbar jaws were shortened for this reason).
- Quads: estate 7053, crew_pickup 6762, box_truck 6428, dump_truck 5458, bulldozer 2280 (plus its track pads).
  The detailed-art block of the 2048x4096 atlas is 9 % free: the next vehicle's art will need a taller atlas or
  smaller `k` values.
- After every vehicle the other meshes were compared with the previous commit, geometry and anchors, ignoring atlas
  coordinates: identical each time.

Workshop:
- `Tuning.fits` takes the whole fleet. `Tuning.offroader` (pickup, crew_pickup), `Tuning.truck` (box_truck,
  dump_truck), `Tuning.dozer` (tracked). `Tuning.applies(spec, slot)` hides slots (the dozer: wheels, rim colour,
  tyres, suspension, skirts; lorries: rim colour), `Tuning.slots(spec)` is what `CustomsScreen` lists, and
  `Tuning.options(spec, slot)` is the per-vehicle option count `Customs` validates orders against (1 for a hidden
  slot, so the server refuses it). Names: `Tuning.variant` picks the `estate`, `defender`, `offroad`, `truck` and
  `dozer` sets of `tools/gen_customs_lang.py`.
- Parts (`tools/gen_customs.py`, FITTED): `fitted(..., estate_roof)`, `defender`, `lorry`, `dozer`. Anchors of a
  `*_customs.json` are flags read by `CarMesh`: `additive` (parts beside the standard bumpers), `bed` (spoiler slot on
  the body), `tool_livery` (part liveries ride on the tipper body), `tool_front` (front slot rides on the blade),
  `roof` (bonnet slot stands on the cab roof or canopy and stays when the bonnet is lifted or lost).
- Twin rear wheels: `GolfRenderer.drawWheels` draws the customs model's rear rim and tyre parts (`rim_N_rear`,
  `tyre_rear`) at the rear axle and on `wheels.4+` (the KrAZ's third axle); `lorry_wheels` builds them.
- Liveries on lorries and the dozer are parts (`mod_livery_N`), not textures; `Tuning.options` caps them at 3.

To check in the game, in rough order of risk: alloys and trims on the 814's twin rears and both KrAZ rear axles
(offset, spin); the workshop sheet for the D7G (five slots absent, option counts, prices); blade fittings following
the blade as it lowers; tipper liveries following the body as it tips; air horns and lamp bars staying on the roof
with the bonnet open; the forestry screens (the `mesh` tile may read as solid); z-fighting of decals standing 1-4 mm
off panels (engine doors and guard on the D7G, the 814's box lettering); dial needles on all five new instrument
panels; seat and camera positions against the new interiors; the Defender's `bed` anchor (nothing reads it yet);
lift kits and tyre sizes on the lorries; frame rate with several 7000-quad vehicles in view.

## 1.12.1: review fixes to 1.12.0

- The Volvo's engine row was shown as the raw key `golfgti.customs.slot.engine_estate`: `Tuning.nameKey` renamed every
  slot whose variant is `estate`, and the engine's variant is the vehicle id. Only the spoiler slot is renamed now.
- What rides on the tool (a tipper's part livery, a blade's fittings, the paint finish over `tool_paint`) was drawn
  with the crash deformation while the tool itself is drawn unbent, so on a damaged lorry or dozer it would have
  parted from the tool. `GolfRenderer.unbend` sets the deformation aside for those draws.
- Checked by script rather than in the game: every vehicle, slot and option has its English and Russian name and,
  where the slot is a part, its mesh in `<id>_customs.json` (rear pairs for twin wheels included); the Golf, 944,
  190 E and Ram meshes are identical to 1.11.1; `dist/` matches a fresh build.
- Found and left alone: `fleet.json` did change in 1.12.0 against the note above (estate tail and half width by
  3 mm, crew_pickup nose by 7 mm, and the Defender's exhaust anchor, now at its side exit). Regenerating the assets
  in this sandbox changes a few hundred pixels in `fleet.png`, `livery_4.png` and two item icons, so they were built
  with another Pillow or numpy; the generators themselves are deterministic.

## 1.13.0: collision by outline, the crawler crushes, Killdozer armour

**Not run in Minecraft**, like everything since 1.9.0: built, and the data checked by script.

- `tools/gen_collision.py` measures each mesh (rods, posts, mirrors and stacks left out) and writes
  `data/golfgti/collision.json`; `VehicleSpec.outline` holds it as slices `[z0, z1, half width, top]`. **Run it after
  any change to a vehicle's mesh.** The square hitbox (`width`, `height`) is unchanged and still does the stepping.
- `GolfEntity.limitByOverhangs` collides every slice with blocks (band from 1.15 up to the slice's top, never less
  than 1.5; the box is the slice turned to the heading), replacing the fixed `probes`. `keepClear()` eases living
  things out of the outline (server: creatures; client: its own player). `outlineHit()` is the ray test that
  `client/OutlinePick` uses, from a new injection at the return of `GameRenderer.updateCrosshairTarget`, to make
  the whole vehicle the crosshair's target. `GolfRenderer` draws the outline when hitboxes are shown.
- `GolfEntity.crushes()`: a tracked vehicle with its engine running breaks every block in its outline's way that has
  a hardness (not fluids, not unbreakable ones), up to the height of the slice over it, through the existing
  `smashThrough` / `SmashPayload` path, so the mobGriefing rule and build protection still apply. Shovel-mineable
  ground is exempt unless the blade is down. Cost grows with hardness (`Smash.crush`).
- Killdozer armour: third option of the dozer's cab guard slot (`mod_spoiler_2`, atlas tile `armour`),
  `Tuning.killdozer`, `Tuning.price` (40), `Tuning.armour(spec, mods)` x3.
- To check in the game first: that cars still pass a two-block gap and park against walls without snagging when
  turning; lorries under lintels; `keepClear` near doors when getting out; using a lorry by its far end; the dozer
  through a house and a wood (frame rate, drops), and that it still climbs a dirt slope with the blade up; the view
  from the driver's seat through the armour's slits (eye height was estimated).

## 1.13.1: vehicles meet each other by outline too

- 1.13.0 left vehicle against vehicle to the game, which only stops one square hitbox at another: a bonnet went
  through a boot, and a lorry's body was thin air to traffic. `GolfEntity.limitByVehicles` (called at the end of
  `limitByOverhangs`) sweeps this vehicle's outline boxes against every nearby vehicle's (`outlineBoxes()`: the
  slices cut across into pieces about 0.5 square, so an angled vehicle is boxed closely). Overlapping already, a
  vehicle may draw away from the other's middle but not push further in.
- `shuntOtherCars` finds the vehicle that was struck by its outline, so hitting a lorry's tail damages and shoves it.
- Not run in Minecraft. To check: nose to tail contact between two cars, a car against the side and the tail of a
  lorry, two cars side by side in adjacent parking bays (they must not lock together), crash damage on both.

## 1.14.0: ragged shell tears (Golf only)

- `client/render/ShellTear.java` replaces the plane cuts in `CarMesh`: the skin and trim are cut into fine strips
  along a wandering, slanted line around each of the spec's `cuts`, and curled lips of metal (faces marked `LIP`)
  are added along every cut, drawn only where the tear is bare. Glass is not cut; a pane goes with one section.
- Six variants. `GolfRenderer` picks one from the car's UUID hash (`CarMesh.setTear`); `DebrisEntity` carries that
  seed and the car's fitted-mods mask (set in `GolfEntity` where wreckage is thrown, saved as `Tear` and `Mods`),
  so wreckage shows the matching edge and `DebrisRenderer` draws custom bumpers, bonnet and hatch/spoiler on it.
- The fleet has no `cuts` and is untouched.
- Checked only with an offline render of the real tear code on the Golf mesh (`docs/torn_ragged.png`). Not run in
  Minecraft. To check: front, rear and roof torn off on two different Golfs (edges should differ), the wreckage
  edge matching the car's, no holes in the remaining shell, custom bumpers and spoiler on torn-off clips, wreckage
  from an older world (no seed saved: standard parts).

## 1.15.0: standing on vehicles, back doors, body-coloured mirrors

- **Decks.** `tools/gen_collision.py` writes a fifth number per outline slice: the height along the middle (the
  floor of a load bed; elsewhere the same as the top). `GolfEntity.keepClear` no longer only eases creatures out of
  the outline: whoever is over it within `DECK_STEP` of the surface is held up on it (position snapped, `onGround`
  set), on the deck between the sides and on the top within 0.3 of the edge. Those on board are kept in `aboard`
  and moved by the vehicle's displacement and turn each tick (`carried*`); pressed against a bed side from inside,
  they are moved back to their last footing (`footing`) instead of out. The server does this for creatures and
  items, each client for its own player; the server only notes players as riding (so `runOver` spares them) and
  resets their floating count through `mixin/FloatingAccessor` (`golfgti.mixins.json`, the first common mixin), so
  that a server without allow-flight does not kick them.
- Checked on a dedicated dev server with armour stands on a Ram: one in the bed rests at 0.94, on the bonnet at
  1.54, on the cab roof at 2.25; all follow a move of one block and a quarter turn of the truck. Not checked: a
  player doing any of it (walking, jumping in and out, riding at speed, another player driving), mobs wandering
  off, the tipper's body raised (the deck is measured with it down).
- **Back doors.** `gen_fleet.py: split_rear_doors` (vehicles with `rear_doors=True`) moves what lies between the
  B-pillar shut line and the seam, as deep and tall as the front door, from `body`/`body_paint`/`glass` into
  `door_rl`/`door_rr` (+`_paint`, `_glass`), cutting quads at the shut lines, and gives them hinge and centre
  anchors; `fleet.json` gets `rear_door` (where along the car they are). Entity: `P_DOOR_RL/RR` (bits 28, 29),
  `L_DOOR_RL/RR` (bits 10, 11), `flap[4..5]`, `rearDoors()` masks them on vehicles without; debris kinds 13 and 14.
  The renderer's `PANELS` simply has two more entries.
- Checked: offline renders of the three cars with a door swung (`docs/rear_doors.png`); on the dev server a 190 E
  that explodes throws wreckage kinds 13 and 14 and a 944 does not. Not seen in a client: the doors drawn shut,
  swinging and as wreckage, their glass breaking with the side windows, liveries across them.
- **Mirrors.** The housings are paintwork (`mirror_l_paint`, `mirror_r_paint`) on the five cars; `GolfRenderer`
  and `DebrisRenderer` draw them with the paint. Not seen in a client.

## 1.16.0: ruptures in crushed panels, steel-backed lips, wiring (Golf only)

- `ShellTear.Rupture`: two openings per crush zone (`GolfEntity.ZONES` order), of kind `SPLIT`, `WEDGE`, `PETALS`
  or `SEAM`, each a field that is positive inside the opening (`field`). Faces near one are cut up to `cell()` and
  marked with the rupture's number in `Torn.ruptures`; the curled edge carries `RUPTURE_LIP` as well. `CarMesh`
  draws a marked face only while its rupture is closed and a lip only while it is open (`setRuptures`, bits from
  `CarMesh.ruptures(zones)`: first at crush 0.45, second at 0.72). `GolfRenderer` sets it from the car's crush,
  `DebrisRenderer` from the crush the wreckage carries.
- Lips: `Edge.tongue` gives petals their triangular length, `Edge.folds` makes the pleats at the wide end of a
  wedge (`Work.pleat`). Skin curls are painted on the side that was outside and have a steel face (in `body`, plain
  colour from `metalUv`) on the other. `wires` hangs five strands from each side of the front and rear tears.
- Which kind goes where is drawn from the variant's `Random` in `Rupture.all`; changing the order of draws there
  changes every variant.
- Mesh size: the torn Golf skin is 6,100 to 9,300 quads (1,446 untorn), the structure about 8,500 (3,519); built
  once per variant, about 50 ms each.
- Checked only with offline renders of the real code on the Golf mesh (`docs/ruptures.png`). Not run in Minecraft.
  To check: openings appearing at the two crush levels in each zone and closing again when dents are beaten out,
  the same openings on a torn-off section, no see-through gaps beside an opening, frame rate with several wrecked
  Golfs in view.
- The fleet has no `cuts`, so no ruptures either.

## 1.17.0: the 944 tears, tuning packages

- The 944 (`coupe`) has `cuts` in `tools/gen_fleet.py` and `fleet.json`: front 0.62 (door leading edge is 0.58),
  rear -0.80 (door trailing edge -0.74), waist 1.00, lining 1.38. A cut must not fall inside the doors, which are
  drawn apart from the shell. Everything else follows from `VehicleSpec.tears`, as for the Golf.
- `ShellTear.Rupture.all` scaled its heights by nothing and so assumed the Golf's waist; they are now scaled by
  `cuts[2] / 1.13`, which is 1 for the Golf (its ruptures are unchanged).
- Pop-up headlamps (`pod`) are left off the car once the front clip is gone and drawn, shut, on the clip.
  Workshop parts on torn-off panels are drawn for every car whose shell tears, not only the Golf.
- Checked: offline renders of the real `ShellTear` on the 944 mesh (`docs/porsche_944_torn.png`); on the dev server
  TNT round a 944 leaves front clip, rear clip and roof as wreckage. Not run in a client.
- Tuning packages: `Tuning.PRESETS` (data, per `Tuning.Style` of vehicle), ordered with `TunePayload.PRESET` and the
  preset's index. `Customs.order` checks the index and that the preset is offered and changes something, prices it
  from the car's own fitted parts, then fits each changed slot. `CustomsScreen` lists them under "Tuning Packages".
  Strings come from `tools/gen_customs_lang.py`. The row reuses the livery icon. Compiles; the screen has not been
  seen in a client, and the choice of parts per vehicle was made from the option names.

## 1.16.1: wreckage scatters

- Reported from a client: torn-off sections lay exactly where they came off while the body was thrown several
  blocks. Reproduced on the dev server with TNT beside a Golf (body 13.5 blocks, front clip 0).
- Causes, all in the common code (every vehicle): (1) `DebrisEntity.move` collided with the car the piece had just
  left, whose box it starts inside, and bounced back; (2) for blows from outside (`applyImpact` with `solid` false:
  shunts, blasts, mobs) `thrown` pointed against the blow; (3) the push out from the car's middle could cancel the
  throw; (4) ground friction 0.7 stopped a panel within two blocks.
- Now: `DebrisEntity.CLEARING` (12 ticks) during which wreckage neither collides with vehicles nor is knocked on by
  them; `thrown` follows the blow when the car was struck; `GolfEntity.outwards` scales the push by distance from
  the middle and drops the part against the throw; each piece gets its own speed and a turn off the line; friction
  0.86 for panels, 0.8 for sections; a blast throws a section at 0.4 to 0.9 blocks a tick by its strength.
- Checked on the dev server only (Golf, TNT at 2.5 and 3.2 blocks): the roof lands 4
  to 15 blocks off, the front clip 5.5 to 7.6 blocks along the blast, the body 11 to 13.5. Not checked: a driven
  crash (needs a client), how far pieces fly at motorway speeds, whether pieces now end up inside walls' reach.


## Race tracks and lap timing (v1.18.0)

- `tools/gen_tracks.py` builds two circuits as functions: `golfgti:race_track` (the Golf-Ring) and `golfgti:monza`.
  A circuit is a list of straights and arcs (`GOLF_RING`, `MONZA`); two straights are left as `None` and solved so
  the lap closes. To add a circuit, add a list and a `Site(...)` line in `main()`; the first and last segments must
  be the main straight, driven westwards, as the pits are painted in axis coordinates along it.
- Sites are larger than the loaded area, so the start function summons a marker, force-loads the site tile by tile
  (96 x 96) and schedules `<name>/tick`, which lays one `tile_N` per turn once its corners are loaded
  (`execute if loaded`), then runs `<name>/done`: releases the chunks, teleports whoever is near to the pit lane and
  removes the marker. Running a start function again restarts the build.
- Lap timing: blocks `timing_line` and `timing_sector` (plain blocks), read in `GolfEntity.tickTiming()` on the
  server from the block under the car's middle. State is per car and not saved. A lap needs a driver and at least
  five seconds; direction is not checked, and sectors are not required for a lap to count.
- Found while testing: the client froze for good when a player was teleported far from the car in the same tick as
  being taken out of it (`MirrorRenderer.render` drew a mirror thousands of blocks away and the game's frustum
  search never ended). `MirrorRenderer.render` now refuses a glass more than eight blocks from the eye.
- Checked in-game: both functions build completely on a flat world and release their chunks; the pit teleport; a
  lap started and finished on the line with the time in the chat; looks by day and night. Not checked: a whole lap
  driven, the sector message (the HUD was hidden), gravel slowing a car, building on uneven terrain, a second client.
- Not done: a rally stage. Hills need slab ramps, because a block-high step at speed throws a car (`vault`), and
  there are no gravel or dirt slabs for the cars to read as loose surface.
