# Quality workstream notes

Branch `ws/quality`. Status: compiles and passes `./gradlew build` (including the new `verifyResources` check). **Nothing was run in the game**: the screens, overlay and settings have only been compiled, not seen.

## What was added

### CI and checks
- `.github/workflows/build.yml`: on push and pull request: checkout, Gradle wrapper validation, Temurin 21, `gradle/actions/setup-gradle` (caches Gradle and Loom), `./gradlew build`, uploads `build/libs/*.jar` (not the sources jar) as the `golf-gti-mod` artifact.
- `gradle/checks.gradle` (applied by one line at the end of `build.gradle`): task `verifyResources`, hooked into `check`, so `build` and CI run it. JUnit is not in the offline Gradle cache, so this is a Groovy task rather than a test class. It checks:
  1. every `.json`/`.mcmeta` under `src` parses;
  2. `en_us.json` + `docs/notes/*.lang.en_us.json` and the same for `ru_ru` have identical key sets, and each key has the same number of `%s`/`%d` placeholders in both languages;
  3. every registered item, block and entity type (scanned from `Registries.X, id("...")` plus every vehicle in `fleet.json` and the Golf) has its translation key, vehicles have `item.golfgti.<id>.tooltip.1`, items have `models/item/<id>.json`, blocks have `blockstates/<id>.json`;
  4. every key binding (`key("name", ...)`, `new KeyBinding("key.golfgti...")`, `PREFIX + "name"`) has a translation, plus the key category and item group;
  5. model textures and parents under `golfgti:` exist; `sounds.json` entries have `.ogg` files; recipes producing `golfgti:` items name a registered item;
  6. `fabric.mod.json` entrypoint classes and icon exist; each mixin config's classes exist and every mixin class in its package is listed (an unlisted one would silently never apply);
  7. manual: every id in `pages.json` has an `en_us` and `ru_ru` page with a string title and text, no unlisted page files, and every `{key:...}` token names a registered key.
  Mutation-tested: a placeholder mismatch, a misspelt mixin and an unlisted mixin are all reported.
- Defects found in non-lang files: none. (The first run flagged block-items without `item.*` names; that was a false positive in the check, since `BlockItem` uses the block's key, and was fixed in the check.)

### Settings (`client/config/`)
`GolfGtiConfig` (Gson, `config/golfgti.json`, values clamped on load and save) and `GolfGtiSettingsScreen` (extends vanilla `GameOptionsScreen`, so it has the game's scrolling two-column option list; saved on close). Opened with the **Golf GTI Settings** key (F8) with no screen open. Mod Menu is not in the offline cache, so there is no Mod Menu entry (no dependency was added); a `modmenu` entrypoint returning `GolfGtiSettingsScreen::new` is the only thing needed if the integrator wants it.

| Setting | Wired in |
| --- | --- |
| Speed units (km/h, mph): digital speed and odometer | `DashHud` (the needle dial is printed in km/h and stays) |
| Instrument cluster on/off, size 50-150 %, corner | `DashHud.render` |
| Third-person camera distance 50-150 % | `mixin/CameraMixin.golfgti$pullBack` |
| Roll with the car (first person) | `mixin/CameraMixin.golfgti$rollOver` |
| Engine and tyre volume (engine, horn, skid, gravel loops) | `CarSounds.Loop.tick` |
| Cabin and wind volume (cabin drone, wind loops) | `CarSounds.Loop.tick` |
| Radio volume (client-side scale) | `radio/RadioSound.loudness` |
| Mirrors: off / reduced (every other frame) / full | `render/MirrorRenderer.update` |
| Skid marks: off / few / normal (count and lifetime) | `render/SkidMarks` |
| Smoke (exhaust, tyre): off / less / normal | `render/SmokeParticle` factories (return null to drop) |
| Crash debris (shards, sparks): off / less / normal | `render/ShardParticle.spawn` |
| Rain on windscreen | `render/WindscreenRain.advance` |
| Key help: off / hold / toggle | `QualityClient` |
| First-drive hints | `QualityClient` |

Not exposed: automatic clutch assist and shift assist (server-synchronised switches, not client-driven); first-person head movement (the code has no head-shake, only the roll).

### Owner's manual
- Item `golfgti:owners_manual` (`item/ManualItem`, registered in `GolfGti`, in the creative tab, recipe: book + iron nugget, generated 16x16 texture). Using it opens the manual. `ManualGiver` (server tick, registered in `GolfGti.onInitialize`) gives one to a player the first time they sit in any vehicle, remembered with the player tag `golfgti_manual_given`.
- Key **Owner's Manual** (F7) opens it at any time.
- Data-driven: `assets/golfgti/manual/pages.json` is the page order; each page is `assets/golfgti/manual/<en_us|ru_ru>/<id>.json` = `{"title", "text"}` (paragraphs split by newline; a leading `# ` is a heading). `{key:ignition}` is replaced by the key currently bound to `key.golfgti.ignition`, `{key:vanilla:jump}` by the vanilla `key.jump`. A page missing in the player's language falls back to English. To add a page: add the id to `pages.json` and a file per language; `verifyResources` enforces both.
- Pages (17): starting, gears, lights, belts, fuel, damage, customs, tuning, tipper, dozer, box_truck, tracks, keys, towing, dealership, radio, settings.
- **Pages the integrator must revise after the other workstreams merge:**
  `tipper` (loading/tipping behaviour), `dozer` (pivot turns), `box_truck` (cargo), `keys` (ownership rules), `towing` (hitch, trailer, keys), `dealership` (what the dealer actually offers and how), `customs`/`tuning` (which vehicles are tuned now: tearing and full tuning for the new vehicles), and `damage` (hitboxes and torn-car mass). Also add pages for the bus, rally car and motorcycle. The towing and dealership pages are deliberately generic.
- The manual's UI strings are in the lang fragments; the page text is not in the lang files.

### Key help overlay
`QualityClient` registers three bindings and draws the overlay. Rows come from `client.options.allKeys` filtered by the `key.golfgti.` prefix, so rebinding and any key added by another engineer through `DriverControls` (or anywhere else) appears with no change here. In a vehicle it also lists the vanilla throttle/brake/steer/handbrake keys and hides the `tool` key on vehicles without a blade or tipper (labelled "Lower / raise blade" or "Tip body"); the only vehicle-specific rule is `QualityClient.fits`, where new context rules for new keys can be added. The first three drives show "Hold <key> for the key list, <key> opens the manual" five seconds after entering (so the existing hint is shown first); disabled by the "First-drive hints" setting.

## Key bindings added (category "Golf GTI Mk2")
`key.golfgti.key_help` F6, `key.golfgti.manual` F7, `key.golfgti.settings` F8.

## Lang keys
All new keys are in `docs/notes/quality.lang.en_us.json` and `quality.lang.ru_ru.json` (not merged into the lang files, as agreed). Until they are merged the new screens show raw keys. `verifyResources` merges all `docs/notes/*.lang.<locale>.json` before comparing, so it passes before and after merging.

## Verified
- `./gradlew --offline build` passes (compile, `verifyResources`). Mutation test of the check described above.
- Not run: the game client (forbidden here). The settings screen layout, manual layout/scrolling, overlay layout and the on-screen hint timing have not been seen. `SimpleOption` cycling with enums and the F6/F7/F8 defaults (unused in vanilla 1.21.1) are unconfirmed in-game.

## Known gaps
- No Mod Menu entry (dependency not available offline).
- The speed needle stays in km/h in mph mode.
- Manual pages for the bus, rally car, motorcycle and the new machinery behaviour are generic or missing.
- A GitHub Actions run has not been observed; the workflow is untested.
