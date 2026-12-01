# Fleet tearing and tuning (workstream "tearing")

## Per vehicle

| Vehicle | Tears | Cuts `[front, rear, waist, lining]` (blocks) | What each section is | Tuning |
|---|---|---|---|---|
| Mercedes 190 E (`saloon`) | yes | 1.10, -1.38, 1.10, 1.56 | front clip ahead of the doors; rear clip = boot and C-pillar behind the rear doors; roof | full catalogue + packages (already there, see below) |
| Volvo 240 (`estate`) | yes | 1.16, -1.42, 1.10, 1.62 | front clip; rear clip = the whole load bay behind the rear doors; roof | same |
| Dodge Ram (`pickup`) | yes | 1.22, -0.85, 1.45, 2.12 | front clip; rear clip = the separate bed; cab roof | same (off-road catalogue) |
| Defender 130 (`crew_pickup`) | yes | 1.26, -1.36, 1.35, 2.20 | front clip; rear clip = the bed behind the crew cab; cab roof | same (off-road catalogue) |
| Mercedes 814 (`box_truck`) | yes | 1.62, -0.55, 1.75, 2.95 | cab nose and windscreen; box + frame behind the cab; cab roof. The front axle stays (it lies behind the cut) | lorry catalogue + packages |
| KrAZ-256B (`dump_truck`) | yes | 1.22, -5.20, 2.25, 3.05 | bonnet, wings, front axle; the tail of the frame behind the bogie (tipper and rear axles stay); cab roof | lorry catalogue + packages |
| Cat D7G (`bulldozer`) | yes, but very hard to tear | 0.80, -1.85, 2.60, 3.55 | engine hood; a strip of tail; ROPS canopy. Hull, tracks and blade never tear | crawler catalogue + packages |

Tuning: `Tuning.fits` has taken every vehicle since 1.12.0 (slots per body type, `Tuning.Style` packages), so nothing
needed adding. What changed is that wreckage now exists for every vehicle, and `DebrisRenderer.fitted` already draws
workshop bumpers, bonnet and tailgate on any vehicle whose spec has `cuts`. No new lang keys were needed, so no
`tearing.lang.*.json` files exist.

## Code changes
- `tools/gen_fleet.py`: `cuts=[...]` for seven more specs; `data/golfgti/fleet.json` regenerated (only that file; the
  icon PNGs the generator rewrites under this sandbox's Pillow were reverted).
- `GolfEntity`: `tearResist()` = `tough^0.9` (1 for the Golf and 944, 1.2 Volvo, 2.0 Mercedes 814, 3.5 KrAZ, 5.2 D7G)
  scales every crash threshold of the tear triggers, the blast-damage threshold, and divides the chance of a section
  tearing in an explosion. New: `frontWheelsGo()`, `rearWheelsGo()`: a clip carries its wheels off only if the axle
  lies beyond the cut (`P_WITH_FRONT/REAR` uses replaced by `withFront()/withRear()`; same in the renderer and for
  wreckage). The tear state (`P_FRONT_CLIP`, `P_REAR_CLIP`, `P_ROOF`, `P_SHELL`) is unchanged.
- `DebrisEntity.getDimensions`: shell wreckage of a wider/taller vehicle gets a proportionally bigger hitbox
  (width x max(1, half_width/1.05), height x clamp(height/1.7, 1, 1.5)); recomputed when the model tag arrives.
- `GolfRenderer`, `DebrisRenderer`: wheel handling as above.
- `tools/offline/TearPreview.java`: the offline preview harness (runs the real `ShellTear` on a mesh json and draws an
  exploded view). Put it in package `dev.golfgti.client.render`, compile against `build/classes/java/client` and gson.

## Verified
- Gradle build passes after every commit (compiles only; no game started, per instructions).
- Offline render of the real `ShellTear` on each of the seven meshes: variants 0, 2 and 5 run without error; variant 0
  images are in `docs/notes/tearing_<id>.png` and were looked at (red = front, green = rear, blue = roof, orange =
  lips and wires, grey = structure).
- NOT verified in a game: how the crash thresholds feel, wreckage lying on the ground, hitboxes of big sections, iron-block
  refit on lorries, saved-world reload, multiplayer sync (the tear state is the existing synced/persisted bitmask).

## Known gaps
- Box truck: the entire box is its rear clip, thrown as one wreckage entity; its cargo is not represented (machinery owns cargo).
- A torn 814 nose takes the windscreen with it (glass goes whole with the section that holds most of it).
- Crush rupture zones for lorries and the dozer reuse the car zones (`GolfEntity.ZONES`); ragged edges are tuned for
  car-sized shells, so on lorries they look finer-grained.
- Load time of `CarMesh.load` rises (six tear variants for seven more meshes): not measured in a client.
- The dozer's blade and tracks are separate and are not detached by tearing.
