# Golf GTI Mk2 — a drivable car for Minecraft 1.21.1 (Fabric)

One vehicle, modelled on the 1984–1992 Volkswagen Golf Mk2 GTI 8V, built to behave like the real car rather than a fast minecart.

## What it does

- **Drivetrain with the real figures**: 1.8 l engine torque curve (155 N·m @ 3100 rpm, 112 PS @ 5500 rpm), the 020 five-speed gearbox ratios plus reverse, 3.67 final drive, front-wheel drive with a traction limit, aerodynamic drag and rolling resistance. Top speed lands near the real 190 km/h, 0–100 km/h takes about nine seconds.
- **Manual gearbox** (R-N-1-2-3-4-5) with an automatic clutch, rev limiter, engine braking and over-rev protection on downshifts. An optional shift assist changes gear for you.
- **Handling**: speed-dependent steering, a grip limit that makes the car understeer or slide, handbrake turns, less grip in rain and on ice, wheelspin when you launch too hard.
- **Ignition and fuel**: starter, 55 l tank that drains with engine load, fuel gauge and low-fuel lamp, refuelling from canisters. Water stalls the engine.
- **Lights**: side lights, dipped and main beam (they really light the road), brake lights, reversing lights, indicators that self-cancel when you straighten the wheel, hazard lights, illuminated dials.
- **Everything else**: horn, wipers, handbrake lever, four seats, a 27-slot boot, respray with any dye, running mobs over.
- **Visuals and sound**: custom 3D model with interior, tartan seats, turning wheels and steering wheel, body roll, squat and dive, exhaust and tyre smoke, an instrument cluster HUD, and synthesised engine, starter, horn, indicator, tyre and crash sounds.

## Golf Customs: the tuning workshop

Since 1.8.0 the Golf can be taken to a workshop and rebuilt, the way cars are in the customs shops of Los Santos.
Place a **Customs Workbench** (the red tool chest with the diagnostic laptop), park a Golf, a 944, a 190 E or a Ram within seven blocks of it
and use the workbench: the order sheet opens, with the car turning on the workshop floor. Whatever is picked out in
the list is shown on the car at once, and the four bars underneath show what it would do to top speed, acceleration,
braking and handling, in green for a gain and red for a loss. Nothing is fitted until it is bought; prices are in
emeralds, and creative players are served on the house. The workshop takes in the Golf, since 1.9.0 the Porsche 944,
since 1.10.0 the Mercedes-Benz 190 E and since 1.11.0 the Dodge Ram; the other vehicles are turned away.

The first line of the sheet is **Repair**: for a price that follows the state of the vehicle (2 to 48 emeralds, 1 for
a service of scraped paint and worn tyres or pads) the workshop beats out every dent, refits panels, glass, wheels
and sections that were torn off, mends the engine, resprays burnt paint and washes the car. A wreck is taken in as
long as it is not still burning or lying on its roof.

Since 1.17.0 the sheet has a **Tuning Packages** line under the paint: five ready-made builds that are previewed and
bought in one go. **Street** is a mild first stage, **Rally / Off-Road** raises and armours the car and fits lamps,
**Track** is everything for lap times, **Show** is paint, wheels and lights with no performance parts, and
**Sleeper** is a fast car that looks standard. Each is made up of what the vehicle on the floor is offered, and costs
what its parts cost one by one, less whatever of it is already fitted.

![The order sheet](docs/customs_menu.png)

| | Options |
| --- | --- |
| **Respray** | twenty colours, from Mars Red to Acid Green (dyes still work as before) |
| **Paint finish** | gloss, metallic, pearlescent, matte, chrome |
| **Livery** | twin racing stripes, offset stripe, rally side stripes with GTI 16V lettering, flames, chequered roof |
| **Front bumper** | standard, chin spoiler, one-piece sport bumper with fog lamps and carbon splitter, rally bar with four lamps that light with the main beam |
| **Rear bumper** | standard, sport valance, painted bumper over a finned carbon diffuser |
| **Side skirts** | none, sport skirts, wide-arch kit |
| **Spoiler** | none, roof spoiler, ducktail, carbon GT wing (more grip at speed, a little more drag) |
| **Bonnet** | standard, louvred vents, ram-air scoop |
| **Wheels** | standard alloys and five designs on low-profile tyres, in eight colours; big brakes show behind the spokes |
| **Window tint** | three depths of film |
| **Neon underglow** | seven colours, with their pool of light on the road |
| **Headlights** | halogen, xenon, rally yellow |
| **Engine** | four stages, up to +55 % torque |
| **Turbo** | two kits; boost needs revs and an open throttle, whistles as it spools and sneezes when you lift |
| **Exhaust** | sport, twin pipe, straight-through titanium (louder, and it pops and spits flame on the overrun) |
| **Transmission** | short shifter, sport and race gearboxes: faster shifts, shorter final drive |
| **Brakes** | three upgrades: more bite, less fade |
| **Suspension** | four set-ups: lower, flatter, more cornering grip |
| **Tyres** | sport, semi-slick, all-terrain |
| **Reinforcement** | braces and roll cages: the shell crushes less in a crash |
| **Horn** | sport air horn, truck horn, classic klaxon |

![Four Golfs out of the workshop](docs/customs_cars.png)

On the Porsche 944 and the Mercedes-Benz 190 E the same list applies, with parts made to each car's own shape: the splitters, the valance and the
diffuser go on under the standard nose and tail rather than replacing them, the wide-arch kit follows the wings,
the spoilers sit over the rear glass and on the tail or boot lid, and the alloys and brakes are sized to the car's
wheels. Paint finishes and xenon or yellow bulbs carry over to the 944's pop-up headlamps.

![The Porsche 944 S2, rendered offline from its mesh](docs/porsche_944.png)

![The Mercedes-Benz 190 E, rendered offline from its mesh](docs/mercedes_190e.png)

The Dodge Ram is an off-road truck, and its sheet reads differently:

| | On the Ram |
| --- | --- |
| **Front bumper** | bull bar, steel winch bumper, pre-runner bar with a sump guard and four lamps that light with the main beam |
| **Rear bumper** | tow hitch with a chromed step bar, steel recovery bumper |
| **Side steps** (for skirts) | chromed nerf bars, rock sliders with black fender flares |
| **Bed** (for the spoiler) | roll bar with lamps, hard tonneau cover, expedition rack with the spare wheel and fuel cans |
| **Suspension** | levelling kit, 3-inch and 5-inch lifts, long-travel desert kit: the body goes up, taller tyres come with it, and soft ground slows the truck less |
| **Tyres** | all-terrain, mud-terrain (better off the road, a little worse on it), street |
| **Exhaust** | cat-back sport, twin tailpipes, chromed stacks in the bed |
| **Wheels, engine, reinforcement** | off-road wheel names on mud-terrain tyres, stages for the 5.9 V8, skid plates and a cage |

A fifth bar on its sheet shows how it copes off the road.

![The Dodge Ram 1500, rendered offline from its mesh](docs/dodge_ram.png)

Since 1.12.0 the workshop takes in the rest of the fleet as well, each with parts of its own. Paint, finishes, window
tint, neon, engine stages named after each vehicle's own engine, brakes, reinforcement and repairs work on all of them.

| Vehicle | What its sheet holds |
| --- | --- |
| **Volvo 240 Estate** | the road-car list of the 190 E; the spoiler slot is its **Roof**: roof spoiler, roof rack, roof box |
| **Land Rover Defender 130** | the Ram's off-road list (bull bar, winch bumper, steps, lift kits, mud tyres); **Load Gear**: roll bar with lamps, cab roof rack with lamps, expedition rack; bonnet: louvred vents or a raised air intake (snorkel) |
| **Mercedes-Benz 814**, **KrAZ-256B** | chrome bull bar, bull bar with spot lamps, steel bumper; tow coupling or chevron underrun bar; side underrun rails; **Cab Roof**: sun visor with marker lamps, roof light bar, or both; twin chrome air horns; chrome wheel trims, polished alloys or black steel wheels, on the twin rear wheels and the KrAZ's third axle too; one, two or straight-through chrome stacks; **Body Livery**: haulage stripe, hazard chevrons, carbon panels, on the box or the tipper body; heavy-duty springs or a raised chassis; all-terrain or mud-terrain tyres |
| **Caterpillar D7G** | **Blade**: semi-U wings, a rock guard, or a U blade with both; **Ripper**: three shanks behind the drawbar; **Cab Guard**: forestry sweeps and screens, or **Killdozer Armour** (40 emeralds): cab, engine and tracks plated over in welded steel with vision slits and camera housings, after the armoured crawler of Granby, Colorado; three times as hard to crush; **Work Lamps**: a lamp bar on the canopy; a tall chrome stack; liveries: black hood, hazard chevrons, contractor stripes. Wheels, wheel colour, tyres, suspension and skirts are not offered: it runs on tracks |

None of the 1.12.0 work has been run in the game: it was checked only by compiling and by offline renders of the meshes.

![The Volvo 240 Estate, rendered offline from its mesh](docs/volvo_240.png)

![The Land Rover Defender 130, rendered offline from its mesh](docs/defender_130.png)

![The Mercedes-Benz 814, rendered offline from its mesh](docs/mercedes_814.png)

![The KrAZ-256B, rendered offline from its mesh](docs/kraz_256b.png)

![The Caterpillar D7G, rendered offline from its mesh](docs/cat_d7g.png)

The workshop comes with two more blocks to build it from: the **Workshop Bay Floor** tread plate and the lit
**Customs Neon Sign**. Everything fitted is saved with the car. Parts take the car's colour where they are painted,
bend with it in a crash, and go with the panel they are bolted to.

![The workbench](docs/customs_workbench.png)

## Collision

Since 1.13.0 every vehicle collides by its own outline, measured from its model in slices half a block long: as wide
and as tall as the bodywork is at each point from tail to nose, and turned with the vehicle. Before, only a square
round the cabin was solid, with a few fixed-size feelers for the ends.

- **Walls and ceilings** stop the bonnet, the boot, a lorry's box or a blade where they really are, at their real
  width and height: a box lorry no longer fits under a three-block lintel, and a dozer's blade is wider than its body.
- **Creatures and players** can no longer stand inside a bonnet, a boot or a lorry's body: they are eased out.
- **Standing on a vehicle** (since 1.15.0): a bonnet, a roof, a boot lid and the floor of a load bed bear whoever
  stands on them. The bed of the Ram, the Defender and the tipper is entered over its sides (jump at them), which
  then hold you in; whoever is on board is carried along and turned with the vehicle as it drives, and is not run
  over by it.
- **Pointing**: any part of the vehicle can be used, struck or repaired, not just the cabin.
- With hitboxes shown (**F3+B**) the outline is drawn in orange beside the game's own square hitbox.

A single block in the way is still climbed, by all vehicles.

## The proving ground

Since 1.11.1 one command builds a test site, 224 blocks square, around whoever runs it:

```
/function golfgti:proving_ground
```

Stand where its middle should be, on flat ground, with a render distance of at least 8 chunks (the site is built
only where chunks are loaded) and operator rights or cheats on. It clears 14 blocks of air over the site and
replaces the ground under it, so use it in a flat world or somewhere you can spare.

![Plan of the proving ground](docs/proving_ground.png)

- **Crash lanes** (north): five lanes with 160 blocks of run-up and the distance to go marked every ten: a rigid
  wall, an offset barrier for half the nose, a pole, a marked place to park a second car and hit it, and a kerb
  that throws the car over into sand.
- **Braking strips**: one braking line, then road, dirt, gravel, sand, snow and ice side by side with the
  stopping distance marked off.
- **Handling**: a slalom, a moose test of offset cone gates, and a skid pad with two circles. Cones are fence
  posts: a car knocks them down instead of crashing.
- **Service**: a customs workshop with two workbenches and two fuel pumps.
- **Parking school** (south-west): parallel parking between parked cars along a kerb (a tight space, an easy one
  and one for a truck), bays to reverse into at 90 degrees with neighbours either side, angled bays, a brick garage
  to back into and a dead end for a three-point turn.
- **Off-road park** (south-east): mud, logs, alternating bumps, a shallow ford, a stepped hill, sand, gravel and
  a jump ramp.
- **Circuit**: a ten-block-wide track round the whole site with kerbed corners and a start line; lamps are let
  into the ground for night use.

## Race tracks

Since 1.18.0 two circuits are built by a command each, the way the proving ground is:

```
/function golfgti:race_track
/function golfgti:monza
```

Stand where the middle of the site should be, on flat ground, with operator rights or cheats on, and stay there
until the chat says it is built (about half a minute). A site is much larger than what is loaded round a player, so
the command keeps its chunks loaded and lays it in parts, then puts you in the pit lane. It clears 20 blocks of air
over the site and replaces the ground under it, so use a flat world or somewhere you can spare.

| | Site | Lap | |
| --- | --- | --- | --- |
| **Golf-Ring** | 576 x 384 | 1,353 blocks | the mod's own circuit: a fast first corner, esses, a hook, an infield loop, sweepers, a long right-hander and a chicane |
| **Monza** | 768 x 384 | 1,406 blocks | the Autodromo Nazionale Monza at about one block to four metres: Rettifilo, Curva Grande, Roggia, the Lesmos, Ascari, Parabolica |

![Plan of the Golf-Ring](docs/track_race_track.png)
![Plan of Monza](docs/track_monza.png)

Both are driven clockwise and have an eleven-block road with edge lines, red and white kerbs through the corners,
gravel traps on their outsides (gravel slows a car down), barriers a car cannot climb with tyre walls behind the
gravel, three-two-one boards before the corners that follow a straight, lamps in the verges for the night, corner
names on the grass and trees round about. Along the main straight are a pit lane with fifteen garages under a glazed
upper floor, race control, a twelve-place grid under a start gantry, and two stands.

![Grid, gantry and pits](docs/track_grid.png)

**Lap timing.** The start line is made of **Timing Line** blocks and two **Sector Marker** bands split the lap. A
vehicle with a driver that crosses the line starts a lap; crossing it again ends the lap and starts the next, with
the time and your best in the chat (to a twentieth of a second), and each sector marker shows a split above the
hotbar. Both blocks can be crafted (four from five grey concrete, a white or orange dye and redstone) and laid
across any road of your own, four deep so that a fast car cannot step over them in one tick.

Monza's layout is drawn from the shape of the circuit, not surveyed: the order, direction and proportions of its
corners and straights are the real ones, the chicanes are opened out to what an eleven-block road can turn, and it
is flat, as the real one very nearly is.

## The fleet

Since 1.4.0 the Golf has company, and since 1.5.0 each of the others is modelled on a real vehicle of the same years:
its length, width, height, wheelbase and track, its weight, its engine's torque curve, idle and red line, its gear
ratios, final drive, tyre size, tank and turning circle, and the details that make it recognisable. Every vehicle is
driven the same way and has the same ignition, gearbox, lights, fuel, damage, keys and head unit.

![The fleet](docs/fleet.png)

| Vehicle | Engine | Drive | Seats | Load slots | Recognisable by |
| --- | --- | --- | --- | --- | --- |
| Volkswagen Golf GTI Mk2 | 1.8 l, 112 PS | front | 4 | 27 | the original, modelled in full detail |
| Mercedes-Benz 190 E | 2.0 l, 122 PS | rear | 4 | 27 | since 1.10.0 modelled in detail inside and out; chrome radiator shell and star, ribbed tail lamps, grey lower cladding |
| Volvo 240 Estate | 2.3 l, 116 PS | rear | 4 | 45 | slashed grille, deep black bumpers, tall tail lamps, roof rails; since 1.12.0 modelled in detail inside and out: dashboard and dials, door cards, rear bench and load floor, running gear underneath |
| Porsche 944 S2 | 3.0 l, 211 PS | rear | 2 | 18 | since 1.9.0 modelled in detail inside and out; pop-up headlamps that rise with the dipped beam, flared arches, glass hatch |
| Dodge Ram 1500 (2000) | 5.9 l V8, 245 hp | all four | 2 | 36 | since 1.11.0 in place of the Toyota Hilux, modelled in detail inside and out: tall bonnet over dropped wings, chrome crosshair grille, stamped DODGE tailgate |
| Land Rover Defender 130 | 2.5 l turbodiesel, 107 PS | all four | 4 | 36 | flat panels, round lamps, white roof, spare wheel in the load bed; since 1.12.0 modelled in detail inside and out: hinges, vents and badges on the flat panels, a plain dashboard, the ladder frame and coil springs underneath |
| Mercedes-Benz 814 | 4.0 l turbodiesel, 136 PS | rear, twin wheels | 2 | 54 | black grille panel with the star, box body with a roller shutter; since 1.12.0 modelled in detail inside and out: a cab with its own dials, lettering on the box, chassis, tanks and leaf springs |
| KrAZ-256B | 14.9 l V8 diesel, 240 hp | 6x4 | 2 | 54 | long bonnet between separate wings, rock body; **R** raises it and tips the load; since 1.12.0 modelled in detail inside and out: painted steel dashboard, brown vinyl, air cleaner and bonnet latches, tipping gear, springs and tanks |
| Caterpillar D7G | 10.5 l diesel, 200 hp | tracks | 1 | 9 | three-speed gearbox, turns on the spot; under power it grinds down every breakable block in its way, walls and trees included, and climbs only the earth itself; **R** lowers the blade, which cuts shovel-diggable blocks too; since 1.12.0 modelled in detail: slatted radiator guard, engine doors, final drives, tanks on the fenders, ROPS frame, a worn blade with a bolted edge, and a platform with dials, a switch panel and levers |

![Tipper body raised](docs/tipper.png)

What follows from the real figures: the 190 E and the Volvo are rear-wheel drive now, the KrAZ tops out a little
above 60 km/h and takes a wide circle, the bulldozer has three gears and does 10 km/h flat out, and the diesels idle
low, pull from low revs and use less fuel for their work. Rev counters and speedometers are scaled to each vehicle.

Since 1.6.0 their bodies are built the way the Golf's is: rounded sections with a shoulder and a crowned roof, noses and
tails bowed in plan, paint shaded per vertex, black rubbers round the glass, shut lines, and wheels with real depth
through which the brakes show.

Each has its own item and recipe. The lorries and the bulldozer are longer than their hitbox: you get in and hit them
at the cab, and only the cab stops other entities, as with the Golf's nose and tail. The blade obeys `mobGriefing`
and the driver's permission to change blocks, like everything else the cars knock down.

## Controls

| Action | Default key |
| --- | --- |
| Get in / open the boot | Use / sneak + use |
| Get out | Sneak |
| Accelerate / brake | Forward / back |
| Steer | Left / right |
| Handbrake lever (toggle); rock an overturned car back onto its wheels | Jump |
| Ignition | I |
| Change gear | Look at the gear lever, hold **Attack** (left mouse) and move the mouse |
| Shift assist on/off | M |
| Light switch (off → side → dipped) | H |
| Main beam | J |
| Indicate left / right | , / . |
| Hazard lights | N |
| Horn | B |
| Wipers | Y |
| Head unit | U |
| Seat belt (any seat) | O |
| Wind your own side window up / down (any seat) | V |
| Clutch pedal / manual clutch on/off | G / K |

All car keys can be rebound under *Options → Controls → Golf GTI Mk2*.

To set off: get in, press **I**, release the handbrake with **Jump**, put the lever into first and accelerate. With shift assist on (**M**) the gearbox changes by itself, and holding *back* at a standstill selects reverse.

**Changing gear** is done by hand, from the driver's seat in first person: look down at the gear lever (the knob lights up), hold the left mouse button and move the mouse. While you hold the lever the mouse moves it through the H-gate instead of turning your head: sideways along the neutral row, forwards or backwards into a gear. First and second are on the driver's side, third and fourth in the middle, fifth away from the driver and forwards; reverse is beyond first, against a spring, and forwards. Let go and the lever stays in its gear, or springs back to the middle of neutral. The box refuses a gear that would over-rev the engine or reverse while rolling forwards, and with the manual clutch on it grinds until the pedal is down.

**Mirrors**: seen from inside the car in first person, both door mirrors and the rear-view mirror show what is behind, as true reflections for wherever your head is. One mirror is redrawn per frame, and only those in view, so they cost about one extra pass over the world; they fall back to a painted reflection in third person, from outside, and with *Fabulous!* graphics.

## Items

- **Golf GTI Mk2** — use on the ground to park a car. Crafted from iron ingots, a glass pane, iron blocks, a piston, leather and a redstone block. Punch the car (or hit it once in creative) to pick it up again.
- **Fuel Canister** — use on the car for 10 l. Crafted from an iron nugget, coal or charcoal and blaze powder (makes two).
- **Fuel Pump** (block) — park beside it with the engine off and use the pump: 5 l per use into the nearest car within reach of the hose. Crafted from iron ingots, glass, a bucket and a redstone block.
- **Car Key** — use a blank key on a car to claim it and have the key cut; from then on that key locks and unlocks it. A locked car cannot be entered and its boot stays shut. Only the owner can have further keys cut. Crafted from an iron nugget and an iron ingot.
- **Jack** and **Spare Wheel** — with a jack in your inventory, use a spare wheel on a standing, empty car to replace a lost wheel or a flat tyre. Jack: iron ingots and redstone; wheel: leather round an iron ingot.
- **Set of Tyres** — with a jack: new tyres all round, which clears the wear and any flats. Four leather.
- **Brake Pads** — pads now wear with braking and worn ones lengthen the stopping distance (up to half the braking is lost); a new set restores it. Coal and iron nuggets (makes two).
- **Coolant** — seals a burst radiator and brings the temperature down. Lapis lazuli and a water bucket.
- **Dyes** — use on the car to respray it.
- **Iron ingots** — use on a damaged car; each one beats out a quarter of the crush and restores a quarter of the engine.

## Crash damage

A crash is measured by the speed the collision takes out of the car and by where it lands on the body.

- **Crushing**: the front and rear corners, both sides and the roof deform separately, and the bodywork visibly folds, buckles and scuffs where it was hit. About 30 km/h into a wall dents the nose, 50 km/h breaks the headlamps, 80 km/h or more writes the front off, and far beyond that the whole shell folds.
- **Parts that come off**: bonnet, bumpers, front doors, tailgate and wheels are torn off by hard hits and fly, bounce and roll away as wreckage, leaving the engine bay, crash bars and door openings exposed. Shards of paint, steel and glass and showers of sparks are thrown in the direction of travel. Wreckage stays in the road as a solid obstacle for twenty minutes: it can be stood on and shoved along, a car knocks it aside, and using it (right click) picks it up for iron nuggets.
- **Rollovers**: tripped sideways the car rolls over; stopped dead from high speed the tail comes up and over; a block-high rock or ledge taken above about 45 km/h is no longer climbed but launches the car into a tumble. It rolls for as long as it is still travelling, scrapes along on its bodywork and comes to rest on its wheels or its roof, which is crushed a little more by every landing. Use the car, or press **Jump** from inside, to heave an overturned car back onto its wheels.
- **Parts that break**: headlamps and tail lamps stop working on the side that was hit, windows crack and then fall out, tyres puncture, the radiator bursts (steam, then an engine that overheats and seizes if you keep driving), the fuel tank leaks.
- **Fire and explosion**: the harder the hit, the likelier the engine bay catches fire. The fire spreads over the whole car, blackens the paint, burns the occupants and anybody standing next to it, and after a while reaches the fuel tank: the car explodes, throws its panels and wheels clear and is left as a burnt-out shell worth three iron ingots. An empty tank cannot explode. Water, rain eventually, or a water bucket puts the fire out. The blast breaks blocks only if the `mobGriefing` game rule allows it and never starts block fires.
- **How it drives afterwards**: a hurt engine loses power, misfires, smokes and needs several attempts to start; bent suspension, flat tyres and missing wheels pull the car to one side, add drag and cost grip. An overturned car stalls.
- **Other cars and blasts**: a parked car that is hit takes the opposite damage and is shunted away, and an explosion nearby (TNT, a creeper, another car) batters the side facing it.

## Torn apart

Since 1.7.0 the Golf's shell itself comes apart, in three sections: the **front clip** (wings, engine bay and nose,
ahead of the bulkhead), the **rear clip** (back seat, boot and tail, behind the doors) and the **roof** with its
pillars and windscreen. A section that tears off takes with it whatever is still bolted to it (bonnet, bumper, hatch,
wheels, exhaust), keeps the crush it had, flies on as wreckage, and lies in the road as an obstacle that other cars
hit or shove along. What is left can lose all three and be nothing but a floor, two doors and the front seats.

![The sections the Golf can lose](docs/torn_sections.png)

Since 1.14.0 the sections no longer part along ruled lines. The shell rips along a ragged, slanted line that wanders
round the body, the sheet metal is left curled at the edge, and no two Golfs tear alike (each car tears one of six
ways, and its wreckage shows the matching edge). Glass panes go whole with one section. Custom bumpers, bonnets and
spoilers are kept on the wreckage.

![A ragged tear behind the doors](docs/torn_ragged.png)

| What happens | What it takes |
| --- | --- |
| Front clip torn off | a head-on hit at about 100 km/h, or at 55 km/h into a nose that is already a write-off |
| Rear clip torn off | the same from behind, or a broadside at about 70 km/h into something solid, which breaks the car's back |
| Roof peeled off | another blow to a roof that is already flat, in a rollover or under a hammer |
| Everything at once | any hit above 160 km/h |
| A section blown off | TNT or a creeper close by takes the end facing it or lifts the roof; the car's own fuel explosion usually opens it up |

![A front clip torn off against a wall](docs/torn_front.png)

Since 1.16.0 a panel that is crushed far enough also breaks open where it stands, well before a section comes away.
Each of the seven crush zones (the two wings, the two rear quarters, the two flanks and the roof) opens once when it
is about half crushed and a second time when it is nearly flat, and the openings are of four kinds:

- a **split** across a crease, lens-shaped, often running on into two cracks at one end;
- a **ploughed strip**: two cracks running apart from where the sheet first gave, with the metal between them pushed
  up in pleats at the wide end;
- a **punched hole** with cracks out from its middle and the triangular tongues between them bent in or out;
- a **parted seam**: a long narrow gap with a scalloped edge, along a sill or behind a wheel arch.

The torn sheet is painted on one side and bare steel on the other, what lies under the skin opens with it, and where
a section has come off a few strands of the wiring loom hang out of both sides of the tear. Which kinds a car gets,
and where, goes with the way it tears, so again no two Golfs break alike.

![Splits, a ploughed strip and punched holes in a rear quarter and the roof](docs/ruptures.png)

The shapes follow what is described for thin ductile sheet and for car bodies, not measurements of a crashed Golf:
sheet forced sideways tears along two diverging cracks with the strip between folding like a concertina, and sheet
forced through from one face tears into petals ([Tallinen and Mahadevan 2011](https://doi.org/10.1103/physrevlett.107.245502),
[Wierzbicki, Trauth and Atkins 1998](https://doi.org/10.1115/1.2791943)); body shells that come apart do so at
spot-welded joints near the pillars, the welds pulled out of the sheet
([a collision investigator's account, 1998](https://www.tarorigin.com/ARnews/ARnews9-98/0192.html)), and halves can
stay joined by the wiring harness ([MotorTrend on a Cayenne split behind the rear doors](https://www.motortrend.com/news/porsche-cayenne-snaps-in-half-in-wild-crash)).

Without its front the car has no engine and will not start again; without its rear it has no fuel tank, no boot and
no back seat, and whoever sat there is thrown out with the luggage. Iron ingots still beat out dents but cannot bring
a section back: an **iron block** welds on one missing section at a time, front first, with everything that belongs
on it.

More ways to wreck it:

- **Tools.** In survival, a pickaxe, axe, shovel, hoe or mace is a hammer: on the side where the blows land, lamps and
  glass go first, then each blow dents the metal, the mirror is knocked off, and a panel beaten far enough comes away.
  From on top of the car the blows flatten the roof. A sword or shears let the air out of the nearest tyre. Bare
  hands still pack the car up as before.
- **Mobs** that attack the car dent the side they hit instead of wearing it down to an item.
- **Arrows and tridents** go through the glass on the side they come from.
- **Lightning** burns out the electrics and the lamps, scorches the paint and sets light to the fuel.

Since 1.16.1 wreckage scatters instead of dropping where it came off: each piece leaves at its own speed and a
little off the common line, slides on after it lands, and when the car was struck (by another vehicle or a blast)
goes the way the blow went rather than towards it. This applies to the wreckage of every vehicle.

Since 1.17.0 the Porsche 944 comes apart the same way as the Golf: its nose tears off ahead of the doors with the
pop-up headlamps shut in it, its tail behind them with the glass hatch and the tank, and its roof at the waist, all
along the same ragged lines, with the same splits, ploughed strips and punched holes in crushed panels.

![The 944 with its nose, tail and roof torn off, and with split arches](docs/porsche_944_torn.png)

The tearing applies to the Golf and the 944 only; the other vehicles keep their panels, wheels and glass as before.

## Wear, weather and seat belts

- **Seat belts**: every occupant fastens their own belt with **O**; a red lamp above the dials shows while yours is undone, and the fastened belt is drawn across the seat. In a heavy crash or a roll, unbelted occupants take the full injury and are usually thrown out of the car; belted ones stay in their seats, also upside down, and take about a third of it. Belts are saved with the car.
- **Manual clutch** (**K** to switch on, **G** is the pedal): the engine stalls if the clutch comes up badly, and a car rolling in gear with a dead engine fires up when the clutch is let in (bump start).
- **Suspension and surfaces**: each wheel follows the ground, so the body leans with one side on a kerb. Loose ground throws up dust and clods, locked or spinning tyres leave skid marks and smoke, and wet roads throw spray.
- **Wear**: tyres wear with sliding and wheelspin, brakes fade when hot, and a holed radiator lets the engine overheat (steam from the bonnet, needle in the red) until it cuts out. Warning lamps for charge, fuel, tyres and the belt sit with the dials.
- **Loose parts**: a bonnet with a broken catch lifts in the wind, loose doors swing open in corners, and both can tear off.
- **Back doors** (since 1.15.0): on the 190 E, the Volvo and the Defender the rear doors are doors like the front
  ones, with their glass, trim and handles: a blow to the side springs their catches so that they swing in corners, a
  harder one or a tool tears them off as wreckage, and they are refitted when that side is repaired.
- **Mirrors** (since 1.15.0): the door mirror housings of the 944, the 190 E, the Volvo, the Ram and the Defender
  are in the body colour, also on a door that has come off. The lorries keep their black ones.

![A back door of the 190 E swung open](docs/rear_doors.png)

- **Dirt**: mud builds up on the lower body on loose ground and washes off in the rain.

![wipers](docs/wipers.png)
![gear lever](docs/gear_lever.png)
![mirrors](docs/mirrors.png)
![head unit](docs/head_unit.png)
![fuel pump](docs/fuel_pump.png)
![warning lamps](docs/warning_lamps.png)
![kerb](docs/kerb.png)

## Rain and wipers

Rain stays outside the car: it falls onto the roof, not through the cabin, and there are no splashes on the ground under it. Out in the rain the windscreen gathers drops and a film of water, faster the faster you drive, until it is hard to see through. The wipers (**Y**) clear the part of the glass the blades sweep on every pass, and the drops start to gather there again; the corners the blades do not reach stay wet. When the rain stops, or under a roof, the glass dries by itself in about ten seconds.

## Head unit

Press **U** in any seat to open the head unit. It plays your own music: put `.mp3`, `.ogg` (Vorbis) or `.wav` files into the `golfgti/tracks` folder inside the game directory (the head unit has a button that opens it) and press *Rescan*. Pick a track from the list, skip back and forth, stop, and set the volume; when a track ends the next one starts.

The music is heard inside the car and, more quietly, by anybody standing near it. On a server only the file name is shared: other players hear the track if they have a file of the same name in their own folder, and nothing otherwise. MP3 files are decoded by the bundled JLayer 1.0.1 library (LGPL), which ships inside the mod jar.

Tracks in a folder of their own inside `golfgti/tracks` form a **playlist**; the button at the bottom of the head unit steps through them, and next, previous and the automatic move to the next track stay within the playlist of what is playing. **Shuffle** picks the next track at random. The bar under the title shows how far through the track you are; click on it to jump there. The position is kept on the server, so everybody hears the same part of the track and somebody who walks up later joins in at the right place.

If a player near the car does not have the file, it is **sent to them** from the player who chose it, through the server (files up to 16 MB), and lands in their `golfgti/tracks/shared` folder. Only audio files (`.mp3`, `.ogg`, `.wav`) are accepted, and only for a track that a car near the asker is playing.

## Cabin acoustics

Under a roof and with walls most of the way round, as in a tunnel or a garage, the car's own sounds (engine, tyres, horn, stereo) come back off them as an echo that is longer the bigger the space is. A door window wound down (**V**) opens the cabin to the outside as a broken one does. With the silencer hanging off or gone, the engine barks unevenly straight out of the downpipe.

What you hear depends on where you are listening from. Sitting inside with the doors shut and the glass in, the engine, tyres, wind and the world outside lose most of their treble and come through as a dull drone, with a separate interior engine note and a cabin boom that rises with speed; opening the throttle lets more induction roar in. Switches, the belt buckle and the head unit stay clear. Broken glass, missing or loose doors and a crushed roof let the outside back in. From outside, or from the third-person camera, the engine has its full bark, and a head unit playing in a closed car is mostly bass coming through the panels.

## Languages

English and Russian.

## Building

Requires JDK 21.

```
./gradlew build
```

The mod jar is written to `build/libs/`. It needs Fabric Loader and Fabric API for Minecraft 1.21.1.

## Regenerating the assets

The model, textures, HUD art and sounds are generated by scripts, not drawn by hand:

```
python3 tools/gen_assets.py   # mesh, textures, icons, previews in tools/out/ (needs numpy, pillow)
python3 tools/gen_items.py    # workshop item and fuel pump textures, models, recipes (needs pillow)
python3 tools/gen_damage.py   # shattered-glass overlay (needs pillow)
python3 tools/gen_sounds.py   # sounds (needs numpy and ffmpeg with libvorbis)
```

The Golf's seat, axle and exhaust positions in `VehicleSpec.golf()` mirror the dimensions at the top of `tools/gen_assets.py`; change both together.

The rest of the fleet comes from `python3 tools/gen_fleet.py`: one mesh per vehicle, the shared `fleet.png` atlas and
paint mask, item icons, item models, recipes, the names in the language files, and `data/golfgti/fleet.json`, which
`VehicleSpec` reads for each vehicle's dimensions and drivetrain. To add a vehicle, add an entry to `FLEET` there.

This is an unofficial fan project and is not affiliated with Volkswagen AG.
