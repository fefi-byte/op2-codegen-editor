# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.16.0-alpha] - 2026-12-07

A clean end of game: mission DLLs keep the game's own crash filter and restore
it when they are unloaded, and op2-ki is released and unloaded when the
mission ends (op2-ki v2.1.0). Copying after a build works while Outpost 2 is
running, morale is no longer fixed by default (new *Morale at start*
setting), and the CI helpers no longer depend on `.forgejo`.

### Fixed
- **Mission DLLs no longer leave a dangling crash filter behind; op2-ki is
  released when the mission ends** (editor#66, op2-ki#55): `op2_crash.hpp`
  replaced the process-wide unhandled-exception filter of OPU/Parfait at
  DLL load and never restored it. After the mission was unloaded the filter
  pointed into the unloaded DLL, so a crash while quitting jumped into nowhere
  (Outpost2.exe could hang with the Parfait crash handler), and while the
  mission was loaded its filter swallowed crashes past Parfait. Now the
  previous filter is remembered: the mission logs the crash and hands it on
  (`EXCEPTION_CONTINUE_SEARCH`), and `DLL_PROCESS_DETACH` restores it
  (`op2::crash::uninstallHandler()`). Missions with an op2-ki player also call
  the new op2-ki export `ki2_ende` when the mission DLL is unloaded
  (`FreeLibrary`, not at process exit) and then unload `op2ki.dll`, so it is no
  longer locked until the game exits; an older `op2ki.dll` without `ki2_ende`
  stays loaded as before. Template, code generator and the header copies of
  the example missions updated; checks in tests/test_op2ki.py.
- **Copying after a build no longer fails while Outpost 2 is running**
  (editor#62): on Windows a running Outpost 2 keeps the mission DLL and
  `op2ki.dll` open, so the second build ended with
  `[Errno 13] Permission denied` after part of the files had been copied.
  Now the editor first works out which files really changed (size, then
  content; timestamps do not count) and copies only those: an unchanged
  `op2ki.dll`, map or tech file is left alone, even if Outpost 2 holds it.
  Before copying it checks every target that is going to be replaced; if one
  is locked, nothing is copied and a message says Outpost 2 is (probably)
  still running, with a *Retry* button (on Windows the editor checks for
  `Outpost2.exe` via `tasklist` for the wording). Same handling for the
  mission DLL, map, `op2ki.dll` and own tech file. New texts in lang.de/en,
  checks in ui_smoke and tests/test_kopieren.py.

### Changed
- **op2-ki v2.1.0** (submodule `op2-ki`): new DLL export `ki2_ende` and
  header call `op2ki::ende()`, the crash filter fix in the op2-ki example
  missions, rebuilt `fertig/` DLLs, and fewer calls across the bridge
  (`Tick()`/`IsEden(p)` once per AI call, the base layout plan reads its tiles
  once per plan; ideas from bufke) with the same decisions as v2.0.0.
  Release ZIPs ship the new `op2ki.dll`, which generated missions release on
  unload (see *Fixed*).
- **CI helper files moved out of `.forgejo`** (editor#59): the helpers that
  are not Forgejo-specific now live in `werkzeug/ci/` (`beispielmission.py`,
  `clang-cl.cmake`, `wine-umgebung.sh`, `wine-exe-test.sh`,
  `wine-icuuc-stub.c`, `wine-mscms-stub.c`); `.forgejo/` keeps only
  `workflows/`, `forgejo_release.py` and `config.lokal.ini`. Workflows,
  docs/linux.md (example mission call) and README updated, so the GitHub tree
  works without `.forgejo`. The UI smoke test skips the `config.lokal.ini`
  template check when `.forgejo/config.lokal.ini` is missing instead of
  failing.
- **Morale is no longer fixed by default** (editor#61): generated missions
  used to call `TethysGame::ForceMoraleGood(PlayerNum::PlayerAll)` at the end
  of InitProc, so morale stayed at "good" for every player. Now nothing is
  forced and morale floats as in a normal OP2 game. New mission setting
  *Morale at start* (Mission settings): *Off* (default) or Great / Good / OK /
  Poor / Rotten, which emits the matching `ForceMoraleX(PlayerNum::PlayerAll)`
  once in InitProc (always for all players: ForceMoraleX with a specific
  player number is buggy). Saved in the project as `start_morale`; projects
  from before this change load as *Off*, the old forced morale is not carried
  over silently. The trigger action *Set morale* is unchanged.
  op2-ki: AI players still release their own morale at start as before
  (`FreeMoraleLevel`, now a no-op by default). Bridge call 141 `MoralStabil`
  reads `TethysGame::UsesMorale()` (multiplayer option) and is not affected.
  The op2-ki parameter `moralFest` (and the test switch `moralHalten`) keeps
  the morale the mission set; without *Morale at start* there is no fixed
  morale any more, so choose *Good* there when using `moralFest`.

## [0.15.0-alpha] - 2026-12-07

Resources on new maps (ore and rare ore beacons, magma vents, fumaroles), new
maps can be computed on the GPU, a tidier New map panel, tile rulers and
resource icons in the map view, world maps that no longer hang the game at the
seam, projects inside the game's map folder, and op2-ki v2.0.0 (more bases,
large and world maps, no frame drops).

### Added
- **Players: start point per player** (editor#60): the players dialog gets a
  *Start point* row: none (as before), one of the map's start points S1..Sn
  or *📍 on map* (a click within 3 tiles of a start point takes it, otherwise
  a new start point is added; Esc cancels, the dialog reopens afterwards).
  Works for AI players too. After the game starts the camera is centred on
  it (`Player[i].CenterViewOn(XYPos(..))` in InitProc, world maps via the
  redefined macro). For op2-ki players the start point is the start place for
  `op2ki::start` (base X/Y only apply without one). The map shows the
  assignment in the player's colour ("S1 → Player 0"). Stored in the project
  as `start_x`/`start_y` per player; older projects load without a start
  point and behave as before.
- **Map view: resource kind at a glance** (editor#57): mining beacons, rare
  ore beacons, magma vents and fumaroles each get their own small icon in the
  colours of the OML previews (ore nugget yellow, rare ore crystal magenta,
  ore of random type grey with "?", vent cone orange, fumarole cyan with
  steam), a soft coloured underlay over the site and the ore yield as 1-3
  small bars (arrows = yield by difficulty). Tooltip with kind, yield and
  "placed automatically" / "placed by hand". Applies to auto-placed and
  hand-placed objects. The icon is 1.5 tiles in the scene; zoomed far out a
  constant 20 px icon replaces it, so it stays readable at every zoom; light
  halo plus dark rim for light and dark ground. View menu: *Resource icons*
  (on by default, off = old yellow squares) and *Show resource legend* (small
  legend at the bottom right), kept in config.ini `[ui] ressourcen_symbole`,
  `ressourcen_legende`. Display only: mission and map are unchanged.
- **New map: resources** (editor#51, OML oml#25): the group *Volcanoes &
  resources* places mining beacons (common and rare ore), magma vents and
  fumaroles after generating, as ordinary objects (movable, deletable, undo).
  Per kind frequency (sites per 128 x 128 tiles), density (spread .. in
  fields), richness for ore; options *Fair per start* and *Richness by
  difficulty* (the mission sets the beacons' yield at start: easy one step
  richer, hard one step poorer, `Player[0].Difficulty()`). Sites come from
  OP2MappingLib `place_resources`: reachable from every start, room for mine /
  Magma Well / Geothermal Plant, ground rule (vents on rock/lava rock,
  fumaroles never on sand), lava zones, volcanoes and hand-placed objects kept
  free, same seed = same sites. *Reroll* picks other sites without a new map;
  Edit -> *Reroll resources* does the same on any loaded map. Settings in
  config.ini `[ressourcen]` and in the project. Checked in the original game
  (OP2TestHarness): every site of a 128 x 128 test map took its mine, Magma
  Well or Geothermal Plant, and the yields per difficulty were as set.
- **Local builds: config.ini template** (editor#53): the local Forgejo
  build (`windows-exe`, e.g. `lokal-main`) ships `config.lokal.ini` next to
  the EXE (from `.forgejo/config.lokal.ini`: the maintainer's settings, game
  folder in GOG Galaxy, Visual Studio 18, `[ui]` defaults). If there is no
  `config.ini` at start, the editor copies the template to `config.ini`; an
  existing `config.ini` is never replaced (the ZIP itself carries none, so
  unpacking over an old folder keeps it). Keys the template lacks (e.g.
  `rechnen_auf`) keep their normal defaults. GitHub releases are unchanged
  (no personal paths). The Forgejo start test now runs the EXE without
  `config.ini` (created from the template) and with an existing one.
- **Map view: tile coordinate rulers** (editor#46): rulers along the top (x)
  and left (y) edge of the map show the editor tile coordinates of the
  visible area (0-based, as in the status bar, actions and start locations)
  and follow zoom and scrolling; the tile under the mouse is marked on both
  rulers. View menu: "Show rulers" toggles them, "Ruler labels" picks the
  label spacing (automatic per zoom, or every 4/8/16/32/64/128 tiles; doubled
  when labels would overlap at the current zoom). Kept in config.ini as
  `[ui] show_rulers` (default on) and `[ui] lineal_abstand` (default `auto`).
  The rulers sit in the view's margins, not in the scene: map image and saved
  map are unchanged.
- **New map: map hash and timings** (editor#45): after a learned map is
  done, the New map panel shows below "Computed on" the hash of the finished
  map (64-bit FNV-1a over the tiles, 16 hex digits, the same value OML's
  `bench_learned` and tests print, so CPU/GPU runs, seeds and bug reports can
  be compared), the time of the sketch (or "sketch reused") and the total
  time (sketch, painting, applying). The text can be selected; the new button
  "Copy" puts it (with "Computed on") on the clipboard. `logs/neue_karte.log`
  gets a line `Hash: ...`.
- **New map: compute on automatic / CPU / GPU** (editor#41, OML oml#19): the
  learned generator can run its networks on the graphics card (Vulkan), with
  the same map bit for bit as on the CPU. New choice "Compute on" under the
  thread count in the New map panel (default automatic, kept in config.ini as
  `[ui] rechnen_auf`); below it the panel shows what the last computation
  used (GPU name or CPU with the reason), and `logs/neue_karte.log` notes the
  choice and the result. Messages of the library (GPU self test differs, GPU
  switched off) go to the same log. The GPU only computes quality fast and
  the sketch; "good" stays on the CPU. OP2MappingLib (fork, branch lokal)
  moves to 9518bf5. Releases build op2maplib.dll with the GPU path (Vulkan
  headers in CI; the local Forgejo build with clang-cl and the headers of
  libvulkan-dev, `op2ki-version.txt` in the ZIP notes it); `vulkan-1.dll`
  comes with the graphics driver and is not shipped. A local Windows build includes the GPU path when the Vulkan SDK is
  installed (`VULKAN_SDK`); on Linux see docs/linux.md (`-DOP2MAPLIB_GPU=ON`).
  Without a usable GPU everything runs on the CPU as before.

### Fixed
- **Magma vents and fumaroles reach the game** (editor#51): placed magma
  vents and fumaroles were left out of the generated code (only mining
  beacons were created); they are now created with
  `TethysGame::CreateBeacon(mapMagmaVent / mapFumarole, ...)`.
- **New map: "Computed on" shows what really ran** (editor#44, OML oml#22):
  the panel line and `logs/neue_karte.log` now come from the network runs the
  library reports for the sketch and the painting (`om_mapgen_device_used`),
  not from the "Compute on" setting: GPU name, CPU (with the reason), or both
  with the number of network runs when mixed; the log also notes the runs of
  sketch and painting. Before, "Compute on: CPU" could paint from a kept
  sketch on the GPU while the panel said CPU; the library now takes the
  device per call, also when painting from a sketch. OP2MappingLib (fork,
  branch lokal) moves to 6e68cf5.
- **New map: cliffs no longer end in a straight cut** (editor#39, OML oml#18):
  maps from "New map" (learned generator) had cliff walls that stopped
  abruptly along a tile edge, cliff pieces set off against each other and
  loose cliff scraps. The cause was not the thread split (maps are identical
  for 1/4/8/16 threads) but tile pairs at cliffs the generator had never seen
  in the original maps, plus 39 wrong pairs from training. OP2MappingLib
  (fork, branch lokal) moves to 80200cb, which blocks those pairs: on
  256x128 fast (seeds 1-8) straight cuts drop from 161 to 5. 1024x512 fast
  takes about as long as before (42.7 s here, OML measured +4 %). Maps from
  the same seed differ from earlier versions.
- **Buildings and units placed in a trigger show up right away, dashed**
  (editor#34): picking the position of a "create building/unit" action on the
  map changed the action, but the map was not redrawn, so the object only
  appeared after the next full refresh (e.g. Ctrl+Z, which did not undo the
  trigger placement but only redrew). The dashed trigger objects are now
  redrawn after every map pick and after every edit in the action card (X/Y,
  type, lists). Their tooltip names the trigger, its condition (with the time
  for time triggers), start/runtime, the action and the object, and says it is
  created in game only. View menu: "Show trigger objects (dashed)" hides them.
  They are never stored as start objects.
- **Placing: the preview no longer leaves a trail of buildings** (editor#33):
  while placing a structure, every mouse step left the preview's half-transparent
  building image and bulldozed ground behind, so moving the mouse around a spot
  drew rings of domes, labs and tubes that looked placed (they were never in the
  object list and never saved). Only the frame and label were removed on the next
  step. Now the whole preview follows the cursor and disappears with Esc or when
  leaving the placing mode.
- **Mission settings no longer replace the open map** (editor#32): the settings
  dialog had a map field listing only the game's maps. For an own map (e.g. a
  freshly generated one) the current name was not in that list, so the field
  fell back to its first entry, `Ashes.map`, and OK loaded it over the current
  map. The field is gone; the mission always uses the map that is open.
- **The mission's map now lies next to the built DLL** (editor#31): Build copied
  the mission DLL, op2ki.dll and the tech file to the output folder and to OPU,
  but not the map. A project saved outside the game (`missions/` in the editor)
  therefore built a mission whose map the game could not find, and it did not
  start. The project's own map (an edited, even unsaved one included) is now
  copied next to every DLL copy, where the original looks first; stock maps are
  left to the game.
- **World maps (width 512 and up) no longer hang the game at the seam**
  (editor#29, found in op2-ki#49): new maps always got a normal map's clip rect
  (32, 0, width+31, height-2). Outpost 2 treats maps from 512 tiles wide as world
  maps (no x border, wrap in x) and needs (-1, y1, 0x7FFFFFFF, y2) like
  newworld.map; with the old rect its path finding hangs as soon as a unit
  crosses x=width-1|0. New 512+ maps now get the world rect; maps below 512 keep
  exactly the old one. Loading a 512+ map with the wrong rect repairs it, says so
  in the status bar and marks the map edited, so saving writes the repaired copy
  as the mission's own map (the original stays untouched).

### Changed
- **op2-ki v2.0.0**: the bundled AI (submodule and `op2ki.dll`) moves to the
  op2-ki release v2.0.0: founding planner and ordered bases (`basis=`, the
  editor's "New base" command), maps up to 1024x512 and world maps with the AI
  computing across the seam, no AI calls over one frame (16 ms) after the
  start, English code identifiers. Mission header API, DLL exports and bridge
  call numbers are unchanged, so existing projects build as before. The full
  interface description is now also in English (`op2-ki/INTEGRATION.md`).
- **OP2MappingLib submodule f0fcf35** (oml#25): resources API
  (`place_resources`, `tile_grounds`); maps themselves are unchanged.
- **New map panel tidied up** (editor#52): size, template and seed stay
  fixed at the top; all other settings sit in collapsible groups (Terrain,
  Shapes, Players, Volcanoes & resources, Computation) and only that middle
  part scrolls. Preview, progress, "Generate in good quality"/"Cancel", the result line
  and Keep/Discard stay fixed at the bottom, so the buttons remain visible in
  small windows; the preview shrinks when the window is low. "Computed on",
  hash, timings and "Copy" moved into a collapsible "Computation details" row
  (its tooltip shows them while collapsed). Every percentage slider now shows
  its value, labels are shorter ("Details:"), and explanations moved into
  tooltips (the hint text above the buttons is now their tooltip). Open groups
  are kept in config.ini as `[ui] neue_karte_offen` (default: Terrain, Shapes,
  Players open). Values, defaults and the generated map are unchanged.
- **New map: no preset lava zone around volcanoes** (editor#50): generating
  a map (classic and learned) no longer takes the zone around each volcano
  (about 300 tiles, `lavaPossible`) over as the mission's lava fields. The
  volcanoes stay on the map; set lava fields yourself via Edit > "Edit lava
  fields…" (the lava brush stays). The New map panel has a new switch "Lava
  zone around volcanoes" (off by default) that brings the old behaviour back;
  toggling it changes only the mission data of the shown map, without
  recomputing. Map image and hash are unchanged, existing projects keep their
  saved lava fields. The panel summary says "N volcanoes (no lava fields)"
  while the switch is off.
- **New map: fewer short, broken north cliffs** (editor#49, OML oml#23):
  OP2MappingLib (fork, branch lokal) moves to 842908e. The learned
  generator's sketch no longer leaves level north edges as short thin cliff
  pieces with small gaps (part 1), and a new last painting step
  (bridgeNorthGaps) bridges remaining gaps of 1-3 tiles in thin north cliffs
  on the tiles (part 2). In the OML measurement (template settings, fast,
  1024x512 seeds 1-8) gaps went from 1029 to 484 and short north pieces from
  6858 to 5621; the step costs about 1.5 s of about 95 s at 1024x512. Maps of
  quality fast and the sketch change for the same seed; quality good is
  unchanged. CPU and GPU still give the same map bit for bit.
- **New map: the GPU computes faster** (editor#43, OML oml#19):
  OP2MappingLib (fork, branch lokal) moves to 1a919c7. On the GPU the many
  small windows of the steps patch, close gaps and mend now run in batches,
  several per dispatch, instead of one after the other; the map stays the
  same bit for bit as on the CPU. In the OML measurement 1024x512 fast took
  42.7 s instead of 65.5 s on the GPU (CPU 89.7 s).
- **Maps are opened and saved via the File menu** (editor#32): *Open map…*
  (a game map from a list or any `.map` file; asks before discarding map edits
  and placed objects), *Save map* and *Save map as…* for the current map, also
  a freshly generated one. Default is `<project>.map` in the project folder
  (`OPU/base/maps/<project>`); stock maps of the game are never overwritten. A
  name chosen with *Save map as…* is kept (`map_name_chosen` in the project
  file). Projects stay compatible: the map was and is stored in `"map"`.
- **New projects are saved under `<game>/OPU/base/maps/<project>`** (editor#31),
  one subfolder per project like the OPU maps (e.g. `AxensHome/mp6_01.map`), so
  map, tech file and mission sources sit inside the game. Without a game folder
  that has `OPU/base/maps` the editor keeps using `missions/`. Save as never
  writes into a foreign folder (an OPU map folder) and names the target folder
  in its prompt; existing projects elsewhere still open and save in place.
- **New map, learned generator: the sketch is computed only once** (editor#25,
  OP2MappingLib 0a090dd `om_mapgen_paint_learned`): the library keeps the sketch
  shown as the rough map and paints the finished map from it instead of drawing
  the sketch a second time. The map is the same, bit for bit. *Fast* paints from
  the int8 sketch, *good* from the float sketch, so the preview is now exactly the
  sketch of the finished map for both (before, *good* showed the int8 sketch and
  could differ slightly). Restarting the same map after a cancel reuses the
  sketch. Older library builds without `sketch_learned` keep the old way.

## [0.14.0-alpha] - 2026-12-02

### Added
- **New map, learned generator: rough map first** (editor#19): as soon as the
  sketch is ready (about 15-20 s at 1024x512) it is shown in the main view in
  ground colours (walls dark) while the finished map is computed in the
  background; the panel shows the progress and the time left. You can already
  pan, zoom and place objects. The finished map replaces it and keeps the view
  (same size); cancelling or a new computation brings the previous map back.
  The map, spawns and undo history are untouched until then, and terrain
  painting waits for the finished map. Now for every size: the library computes
  the sketch a second time (it cannot take a finished one yet), roughly 7-15 %
  more total time on large maps.
- **New map:** sizes 512x512 and 1024x512 (the largest Outpost 2 loads) and a
  choice for the start positions: *spread* (away from the edge, equal
  surroundings; default), *ring* around the middle, or *classic*. Older
  OP2MappingLib builds without the `spawn_layout` key keep the classic picking.
- **op2-ki command "New base":** new page in the *op2-ki command* action: the spot
  (map click or X/Y), optionally a purpose (AI decides, ore, space, front, refuge)
  and an ore beacon (map click). The AI decides how far to build the base up (no
  type, role or size). Emits `basis=x,y[,purpose][,beaconX,beaconY]` (needs
  op2-ki with the founding planner, stage 4).
- **Condition "op2-ki reports":** standing bases incl. the start base (11), number
  of new-base orders (12) and the state of ordered base N (0 none, 1 under way,
  2 standing, 3 lost, 4 discarded). Value 10 now means "ordered bases standing".
- **New map, learned generator:** every computation appends a timing table to
  `logs/neue_karte.log` (next to `config.ini`/the EXE): machine, library path and
  version, threads, the editor's steps and the library's stage table
  (`OM_MAPGEN_TIMES`, on by default; `0` switches it off). On Windows the
  library's table is buffered by its C runtime and appears when the editor is closed.
- **Windows:** while computing, power throttling ("efficiency mode") is switched
  off for the editor process and an idle/below-normal priority class raised to
  normal; both are restored afterwards.

### Changed
- Old free commands `aussenposten=x,y,size[,beacon]` keep working (op2-ki reads them
  as a new base with purpose ore, size ignored); opening such an action shows a
  hint and offers to convert it to the *New base* page.
- **New map, learned generator:** default compute threads are all logical
  processors (was half, at most 8); the map does not depend on the count. Not
  "all but one": the library paints up to 8 chunks at once with `threads // 8`
  threads each, so 15 threads on a 16-thread CPU ran like 8 there (editor#18).
  The timing log shows `Threads: automatisch -> N` or `Threads: N (fest)`.
  Maps larger than 256x256 skip the separate preview sketch: the library computes
  the sketch again when generating, so the preview cost about a fifth of the time
  (1024x512 *fast*, 8 threads, Linux: 111 s -> 86 s).
- OP2MappingLib submodule on the `lokal` branch (a1f2a1b): spawn layouts, closing
  cut cliff walls, learned generator in chunks (1024x512 *fast* in about 1.5 min,
  under 1 GB). The submodule URL points to the local Forgejo for now; switch it to
  the fork before pushing to GitHub (see `.gitmodules`).

## [0.13.0-alpha] - 2026-12-01

### Added
- **Help → About** dialog with banner, version, licence and link to the
  repository; the release workflow writes the version from the tag
  (#8, leviathan400).
- If `game_path` is not an Outpost 2 1.4.1 folder, the editor asks for the
  folder at start-up instead of quitting, and saves it (#9, leviathan400). A
  `game_path` pointing at the `OPU` folder itself is switched to its parent
  without asking.

### Changed
- **Map view in tiles:** the map is no longer held as one full-resolution
  pixmap (32 px per tile). A scene item draws only the visible part in
  blocks of 512x512 px from a size-capped cache (160 MB); zoomed out it uses
  reduced levels (16..1 px per tile). Painting and undo only rebuild the
  changed blocks. Peak memory for *New map* 1024x512 drops from about 5.5 GB
  to about 0.3 GB, 512x512 from 2.9 GB to 0.3 GB; taking over a generated
  map takes 0.2 s instead of 5.5 s, a 24x24 stroke about 4 ms instead of up
  to 0.5 s. `editor/tests/ram_messung.py` measures this (editor#3).
- op2-ki v1.2.0: the AI builds the structure kits lying in its factory bays at
  the start first (vehicle factory first, lab in parallel) and gets its
  second mine earlier when it starts with kits. Multiplayer duels without
  kits play exactly as before.
- The name is now written **OP2MissionBuilder** everywhere (window title,
  manuals, start message of new missions), as the file names already were.
- **All map generation now runs in OP2MappingLib (C++).** *New map* uses the
  library for every template: the classic ones through `om_mapgen_generate`
  (features via `om_mapgen_add_feature`, mountains, gorges, valleys and
  plateaus in C++), *like the originals (learned)* through
  `om_mapgen_generate_learned` with the sketch preview, progress, cancel, the
  *threads* setting and the fast/good quality. Every slider maps to an
  `om_mapgen_set` key. **The same seed now gives a different map than in
  0.12.0-alpha**, and the learned map no longer depends on the number of
  threads.
- **The paint tools run only through OP2MappingLib as well**: ground brush and
  transitions (`om_blend_paint`/`om_blend_resolve`, *clean up transitions*
  via `om_blend_resolve_all`), cliffs (`om_cliff_draw`) and snapping the
  cliff direction (`om_cliff_snap_point`). Which tile belongs to which ground
  (layer recovery, palette, packages, volcano stamp) comes from the library's
  profile (`profiles/op2.json`).
- Without the library (or with `[terrain] op2maplib = false`) the editor
  now says the map functions are unavailable instead of falling back to
  Python.
- On Windows the editor builds `op2maplib.dll` from the submodule sources
  (CMake) when the submodule's prebuilt DLL lacks the map generator.
- OP2MappingLib submodule at OutpostUniverse v0.3.5 (learned generator,
  mountains, volcanoes, craters/cracks/debris, gradient; merged as PR #1).
  Its prebuilt DLLs now contain the map generator.

### Removed
- The Python map generator and paint fallbacks: `mapgen_netz*.py`,
  `mapgen_berge.py`, `mapgen_relief.py`, `mapgen_modell.py` (TileModel),
  `mapgen_felder/kacheln/uebergaenge/klippen/wege/basis.py`, `shapegen.py`,
  the Python cliff solver (`klippe_algo.py`, `klippe_gelaende.py`,
  `cliff_*.py`), the learning scripts (`learn_tiles.py`, `learn_cliff_*.py`),
  the cliff labelling tools in `editor/tools/`, and their data
  (`tiles_model.npz`, `cliff_*_model.npz`, `cliff_kanten*.json`,
  `netz_*.onnx`, `netz_tabellen.npz`).
- **onnxruntime is no longer a dependency** (requirements, release build,
  PyInstaller spec); the learned generator's networks ship as
  `OP2MappingLib/profiles/op2-net.bin`.

### Fixed
- Tile palette: tubes (the first 16 images of well0002, well0005 and
  well0009) are listed under *Structures* and the game's lava (well0007)
  under *Volcano*; since the switch to OP2MappingLib's profile both showed
  up as plain ground.
- Painting *Lowland* across a wall closes both new ends again (a ramp)
  instead of leaving the wall cut off. OP2MappingLib does it now
  (`om_cliff_close_cut`); with an older library the cut stays open.
- Building and launching missions on Linux again: `codegen/build.py` builds
  with clang-cl (Ninja, toolchain file `/opt/op2-toolchain/clang-cl-x86.cmake`
  or `OP2_CMAKE_TOOLCHAIN`) instead of refusing, the CMake template takes
  `OUTPOST2_LIB`/`ODASL_LIB` from the toolchain, and *Launch* runs the game
  through Wine (`OP2_WINE`, default `wine`). The briefing dialog comes to
  the front so the game window cannot swallow its clicks under Wine.
- Quitting the editor after generating a learned map and closing the New map
  panel crashed (the panel stayed behind as an orphan widget).
- UI smoke test: the label check at 1:1 now uses a named unit; unnamed units
  with real game graphics have no label by design.

## [0.12.0-alpha] - 2026-11-26

### Added
- **Tech tree editor**, a third mode next to *Mission | Map Editor* (also
  *Mission → Tech tree*): edits the mission's tech file (e.g. `MULTITEK.TXT`)
  in place of the map. The tree runs left to right,
  one column per level of prerequisites; a click on a card shows everything
  about the topic on the left, editable: number, name and texts with the
  characters left, category, lab, scientists, research time per colony
  (unchecked = locked), prerequisites as a separate list, and the value
  changes (`UNIT_PROP`) as a table of unit, one of the 19 properties, new
  value and the base value from the rule sheets. The small + on a card adds a
  topic that requires it. A live check lists what the game would not load
  (missing prerequisites, cycles, limits) and topics a colony can never reach.
  Unchanged topics are saved byte for byte, only edited ones are reformatted;
  the tree belongs to the project: saving the project gives the mission its
  own copy in the project folder under its own 8.3 name (e.g. `MEINETEK.TXT`),
  which code and project file refer to and building copies next to the DLL.
  The game's trees are never overwritten or shadowed. *Take from file…* uses
  another tree (e.g. `edentek.txt`) as the base.
- *New map*, template *like the originals (learned)*: slider **calmer biomes**
  merges the grounds into larger areas with tongues and bays; walls act as
  barriers, so grounds prefer to change at cliffs. Default 50 %.
- Slider **coherence** for the same template: a height plan of the whole map
  (uplands and basins with long, stepped cliffs) is made first, the networks draw
  the details into it. Default 60 %. Mountains get nested terraces, small closed
  hills appear, holes in thin north cliffs are repainted.
- Learned generator: the number of **compute threads** can be set (0 = automatic),
  stored as `[ui] netz_threads` in `config.ini`.
- Slider **calmer terrain** (same template, default 50 %): fewer, longer cliffs,
  larger uplands, fewer mountain terraces and hills.
- With coherence on, mountains are spread over the whole world (also partly off
  the map) with varied size and direction instead of one long chain in the middle.
- **Volcanoes in three sizes** (small, medium, large) for the learned template;
  the sketch reserves rock or a lava core for each, so even large ones fit.
- Sliders **craters**, **cracks** and **debris** for the learned template, using
  the game's own tile groups on matching ground; debris comes as crash sites.
- **Gradient** for the learned template: ground and terrain change across the
  map (north to south, west to east, diagonal, centre to edge), e.g. flat sand in
  the north and rugged rock in the south. Start and end each get a ground and a
  flat-to-rugged slider; mountains, uplands and the network's cliffs follow it.
- The learned template hides the **features** and is the default template
  when its runtime is available.
- The same template now knows **lava rock**: rock areas get closed dark lava
  cores with proper transition tiles instead of scattered lava tiles, calm 4x4
  tile patterns, and **volcanoes** inside the cores. Slider *lava rock*, 50 = as
  in the original maps; the volcano count is no longer hidden.

### Changed
- `Editor (modular) starten.bat` also works from a network share.

## [0.11.1-alpha] - 2026-11-25

### Changed
- **Generated maps are cutouts of a larger world**: mountains, plateaus and
  cliffs now run off the map border as in the original maps, where about twelve
  walls cross the border of a 128×128 map (before: less than one). Zones and the
  sketch are laid out 32 tiles beyond every border and then cropped; the classic
  generator's cliffs likewise (not with volcanoes, features or the dry landscape
  template). The same seed gives a different map than before.

## [0.11.0-alpha] - 2026-11-25

### Added
- **Learned map generator** (*New map*, template *Like the originals
  (learned)*): maps in the style of the original maps. Two neural networks
  trained on 61 existing maps run on ONNX Runtime (CPU): one sketches walls and
  grounds from zones (mountain, gorge, valley, plateau), the other paints the
  map tile by tile after that sketch and only uses tile pairs seen in the
  training maps. Sliders: ground mix, cliffs, mountains and their tightness,
  gorges, valleys, plateaus, details, rocks in mountains; seed, size, symmetry,
  starting points and features as before. The sketch shows at once, the map
  follows in the background and can be cancelled; *Generate in good quality*
  paints the same sketch more carefully. Measured here on 8 threads: 128×128
  about 2–6 s, 256×256 16 s (good: 34 s). New dependency `onnxruntime`,
  needed for this template only; model files 8 MB. See `docs/kartenmodell.md`.
- **Mountains in *New map***: the generator now places mountain chains, gorges,
  valleys and plateaus by itself. Mountains have several tight terraces and a
  closed outer wall (no building), gorges are narrow passages (no building),
  valleys and plateaus offer building ground. Sliders for the share and the
  tightness, numbers for gorges, valleys and plateaus; the templates suggest
  values, 0 switches it off. The status line reports mountains, plateaus,
  gorges and the share of building ground, and warns if a mountain leaks or a
  plateau cannot be reached. The walls are drawn by OP2MappingLib, or by the
  Python solver without it.

## [0.10.0-alpha] - 2026-11-23

### Changed
- **Renamed to OP2 Mission Builder** (`OP2MissionBuilder.exe`, release
  `OP2MissionBuilder_<version>.zip`): the old name clashed with leviathan400's
  [OP2MissionEditor](https://github.com/leviathan400/OP2MissionEditor). The
  repository stays `op2-codegen-editor`. Window size, docks and the last
  mission are taken over from the old name on the first start; unpack the
  new release into a new folder and copy your `config.ini` over. New missions'
  default start message now says "Created with the OP2 Mission Builder."

## [0.9.1-alpha] - 2026-11-23

### Changed
- OP2MappingLib 0.3.4: the DLL's file description now names the library; no
  library code changes (by leviathan400).

### Fixed
- Build error messages (cmake not found, cmake configure/build failed,
  missing DLL, op2-ki/Rust problems, ...) were always German. They now come
  from the language files (`[build_errors]`) and follow the UI language; on
  the command line `build.py` still prints the German text.

## [0.9.0-alpha] - 2026-11-23

### Added
- **Verifiable release**: the release workflow signs a GitHub build-provenance
  attestation for the ZIP and the `op2maplib.dll` it builds from source, and
  attaches `SHA256SUMS.txt` (ZIP, op2maplib.dll, op2ki.dll). Check with
  `gh attestation verify <file> --repo fefi-byte/op2-codegen-editor`.

### Changed
- The ground brush, the cliff tool (set and live preview) and *clean up
  transitions* now run on [OP2MappingLib](https://github.com/OutpostUniverse/OP2MappingLib)
  0.3.3 (MIT), the C++ port of these tools, added as the submodule
  `OP2MappingLib/`. Measured on a 128×128 map: a sand brush stroke 7 ms
  instead of 163 ms, clean-up 8 ms instead of 470 ms.
- The release build compiles `op2maplib.dll` from the submodule's sources with
  CMake (Windows, x64) and bundles that build, not the submodule's prebuilt
  DLL. Locally the prebuilt DLL is used unless `[build] op2maplib_selbst_bauen
  = true`, which builds it from source (rebuilt when a source file changes).
- The built-in Python path stays as the fallback: when the library is missing,
  for grounds its profile cannot paint (lava, snow), and with
  `[terrain] op2maplib = false` in `config.ini`. `[paths] op2maplib_path`
  points to your own checkout.
- *New map* generates with OP2MappingLib's map generator (0.3.3), a C++ port
  of the editor's generator with the same settings, templates and features.
  Measured at 128×128: plains 20 ms instead of 2.3 s, New Terra 0.25 s
  instead of 3.2 s, a canyon full of cliffs 5 s instead of 8.6 s. The same
  seed gives a different map than before. With symmetry, the mirrored half
  now gets its own cliffs (the copied tile grid turned them the wrong way).
  The Python generator stays as the fallback.

### Fixed
- Terrain painting did nothing in the release EXE: the map model files
  (`tiles_model.npz`, `celltypes.json`, cliff models, ...) were bundled under
  `_internal/mapview/`, but the frozen `mapview` modules look for them next to
  their `__file__`, which is `_internal/`. The spec now bundles them there too.

## [0.8.0-alpha] - 2026-11-22

### Added
- **op2-ki commands** (action group *op2-ki*, action *op2-ki command*):
  script phases (build list with optional spot on the map, research,
  vehicles; the AI builds nothing on its own while a script runs, *basic
  supply* keeps the colony alive), attack orders (target, kind: base / target
  / raid / hold, two routes at once, EMP, which units, retreat, wait limit),
  defence orders (guard, area, tower weapon, patrol), end script, free
  `name=value` command.
- Condition **op2-ki reports** (phase done, attack state, counts) for
  if/then blocks and extra trigger conditions.
- op2-ki start and commands are kept in the mission save; after loading a game
  the AI restarts and gets its commands again.

### Fixed
- The player option **Set start resources** had no effect: it now emits
  `InitPlayerResources` (workers, scientists, kids, food and ore by
  difficulty, OP2Helper CES1 set); explicit values still override it. Without
  it an op2-ki player started with no colonists and no ore.

### Changed
- op2-ki submodule updated to v1.1.0 (commands, status, save/load).

## [0.7.2-alpha] - 2026-11-22

### Changed
- **op2ki.dll ships ready-built again**: the editor takes `fertig/op2ki.dll`
  of the op2-ki release in the submodule (bundled in the editor release) and
  copies it next to the mission. Building it from the sources with Rust is now
  optional: `[build] op2ki_selbst_bauen = true` in `config.ini`.

## [0.7.1-alpha] - 2026-11-22

### Changed
- **op2-ki as a git submodule** (`op2-ki/`): no download or path setup any
  more. A release of the editor always contains the latest op2-ki release
  (the release build checks out the newest `v*` tag); `[paths] op2ki_path`
  still overrides it with your own checkout.
- **op2ki.dll is built on your PC** from the op2-ki sources (Rust,
  `cargo build` for `i686-pc-windows-msvc`) during the mission build, into
  `build/op2ki/` next to the editor, and copied next to the mission DLL. Needs
  Rust (https://rustup.rs) and `rustup target add i686-pc-windows-msvc` once;
  missing Rust gives a clear message. Only missions with op2-ki players need it.

## [0.7.0-alpha] - 2026-11-22

The AI opponent moved into its own project. The editor no longer carries an AI
of its own; instead an AI player can be handed to
[op2-ki](https://github.com/fefi-byte/op2-ki), which the editor only links in.

### Added
- **op2-ki opponent**: in the player dialog an AI player can be ticked as
  *Controlled by op2-ki*, with a role (multiplayer opponent, or mission mode:
  aggressive, defensive, colony), base position, own start base on/off and
  free settings (`name=value`). The generated mission loads `op2ki.dll` and
  calls it every tick; difficulty comes from the game. Needs
  `[paths] op2ki_path` in `config.ini` pointing to an op2-ki checkout or ZIP;
  building copies its two headers into the mission folder, a build and
  *Test in OP2* copy `op2ki.dll` next to the mission DLL. See
  `docs/op2-ki.md`.
- Test `tests/test_op2ki.py` for the generated op2-ki calls.

### Changed
- "Test in OP2" builds the mission first, so editor changes always reach the
  game.
- The log/crash headers of a mission (`op2_log.hpp`, `op2_crash.hpp`) gained
  the AI trace file (`kiPath`, `kiRaw`), the last step name in the crash line,
  and compile when `<windows.h>` is already included (clang-cl).
- Original game maps are no longer in the repository; the example missions
  load them from the game folder.

## [0.6.0-alpha] - 2026-11-01

The mission side caught up with the map side: a new layout with the mission
outline on the left, a much more capable trigger editor, and the real game
graphics for vehicles and buildings on the map.

### Added — missions
- **New layout**: mission outline on the left (players, objects, groups,
  triggers, victory/defeat), double-click opens the editor there with
  Confirm/Cancel; mode switch *Mission | Map editor*; group areas can be
  selected and dragged on the map.
- **Real game graphics** for vehicles and buildings, Eden and Plymouth by the
  player's colony, in the player colour, with weapon turrets on combat
  vehicles and guard posts; bulldozed ground under buildings is drawn (display
  only, the map stays unchanged).
- **Vehicle facing**: 8 directions when placing (key *R* / *Shift+R* turns,
  the preview turns with it) or in the object dialog; written to `CreateUnit`.
- **Action "By difficulty"**: three branches (Hard/Normal/Easy), emitted as a
  `switch` on the difficulty; empty branches produce no code. Validation warns
  about an empty block and notes a block with only one branch.
- **Trigger editor**: stop-trigger action, extra conditions (AND/OR) on top of
  the trigger condition, copy/cut/paste/drag of actions, context menu in the
  outline, trigger colours, flow strip and a timeline of time triggers;
  collapsible if-blocks; inner and outer loops named `unit`/`unit2`,
  `i`/`i2`.
- **Map pickers everywhere**: point/rect/escape trigger conditions, each row of
  "unit(s) ready at position(s)", if-conditions with a position, the embedded
  victory/defeat condition and position parameters of designer actions.
- **Marker of the open trigger**: its point, area or positions are shown on the
  map while it is open, and follow every change.
- Validation hints (ℹ️) in addition to errors and warnings.

### Added — terrain and maps
- **Detail packages**: ready-made assemblies of detail tiles (wreckage,
  boulders, craters, cracks) placed in one piece from the tile palette
  ("Packages only"). 61 packages are cut from the stock maps (crash sites,
  boulder fields, crater rings), plus two Conestoga crash sites with a scorch
  trail. "Save area as package" turns details placed on the map into an own
  package (`pakete_eigene.json` next to config.ini). Packages keep the ground
  between their details and warn when placed on a different ground.
- **Ramps and clean cliff removal**: painting "Lowland" across a wall now
  closes both new ends instead of leaving the wall cut open. The cells next
  to the cut are re-solved from the wall's recovered terrain, with the rest
  of the wall pinned as fixed neighbours.
- **Cliffs on rock, snow, vegetation and lava ground**: these have no cliff
  tiles of their own; the brush now builds a mud cliff with a two-cell mud
  rim (as the stock maps do) instead of placing nothing.
- **History dock** next to the overview: every undo step with its brush and
  tile count; clicking an entry undoes or redoes up to there.
- **Build stops on generator gaps**: places the code generator could not
  translate are marked `// TODO(editor)`; the build asks before continuing.
- **Load warnings**: project entries that cannot be read are listed instead
  of being dropped silently (and lost on the next save).
- `pytest -n auto` runs all three check suites (about 1.5 minutes).

- **Live cliff preview** in the editor: with the cliff brush and at least one
  point placed, the wall for the placed points plus the cursor is computed
  and shown semi-transparent over the map before you click "Set". The random
  state is seeded from the points, so the preview is exactly what gets
  written. Models are warmed up in the background when the brush is chosen.

- **Cliff wall height from the map**: the cliff brush has a "Wall height"
  choice — "like map" (default) measures the walls around the line, else
  across the whole map, else 3 cells as in the stock maps; or fixed 3–6
  cells. The measured value is shown in the box and the live preview
  follows it.

### Changed
- The old modal trigger dialog is removed; the trigger editor lives in the
  outline layout only.
- **UI**: sidebar grouped into "Mission" and "Map"; a badge on the map shows
  terrain mode and brush; "Clear all" moved from the toolbar into the Edit
  menu with a confirmation; the error/warning counter toggles the validation
  dock; window size and dock layout are remembered; calmer passability
  overlay.
- **Code structure**: `mapgen.py` split into eight modules, `action_editor.py`
  into six, `window_terrain.py` into three mixins, `klippe_algo` into terrain
  and solver, and the action emitter into one function per action kind --
  outputs verified bit-identical.
- Game path for tools and tests from `OP2_GAME` or `config.ini` instead of a
  hard-coded GOG path.

### Fixed
- Renaming a unit or group updates its references; the open editor is applied
  before saving or building.
- Mining groups' "set area" wrote the build rect instead of the idle rect.
- Spin boxes without arrows rendered empty under the stylesheet.
- Sprite shadows are read as 1-bit images (no more stripes); building graphics
  are anchored at the centre of their footprint.
- Two latent `NameError`s in the code generator ("last command" loop-unit
  condition, startMining with a loop reference).
- Rim and cliff-end changes after a stroke are undoable.
- **Cliffs use only the terrain solver** (`klippe_algo`): editor brush, area
  brush, landscape mode and every generator template. The old block path,
  its toggle, modules (`cliff_walk`, `cliff_columns`, `cliff_patches`,
  `cliff_gruppen`), models and checks are removed; `mapgen.py` shrank from
  8905 to 4369 lines.
- **Solver about 8x faster** (median 196 -> 24 ms per wall) through numpy
  tables, candidates computed once for all stages and cropping to the line;
  results are tile-identical on all 78 test walls.
- san cliffs use an automatic edge assignment (`cliff_kanten_auto`).

- **Landscape mode** for the map generator (template "Dry landscape",
  `MapGenParams.landschaft`): instead of rolling patches it builds a relief —
  a highland massif anchored at one map side, free-standing mesas, and dry
  riverbeds that cut gorges through the massif. The cliffs are no longer
  derived from the cell-type band: the highland contour is walked as a
  polyline and covered by `klippe_aus_linie`, the same block path as the
  editor's cliff brush — whole groups, corners by high side, end caps, ramp
  gaps and all repairs. Each highland component and its rim get a single
  ground family (majority of the surroundings), because a wall crossing a
  biome border leaves hard ground edges. Suite checks: determinism, cliff
  share, no isolated cliff cells, no hard ground edges, no tile flooding the
  map, riverbed present, spawns connected.

## [0.5.0-alpha] - 2026-08-05

The editor grew a **map side**. Until now it edited missions on maps that
already existed; it can now generate terrain, paint it, and draw cliffs — and
write the result back as a playable `.map`.

Everything the terrain code places is taken from the original maps rather than
invented. Which tile may sit next to which is counted across the 107 stock
maps, and the cliff tiles carry a by-hand assignment of what each of their four
sides shows: rock or ground.

### Added — terrain and maps
- **Map generator**: terrain templates, features (mountain, valley, narrows,
  clearing), symmetry, spawn points, volcanoes with lava zones — and the result
  is written back as a playable `.map`.
- **Terrain painting**: ground families, lava, building ground and volcanoes
  are painted as intent into layers; the tiles are derived from them, including
  the transitions between grounds.
- **Cliff brush**: each click sets a point of the edge, then you choose which
  side is high and place it. Runs, corners and end pieces are assembled from
  whole tile groups; a corner is picked by the sides its wall has to show *and*
  by where the highland lies, so it can no longer end up rotated.
- **Continuing a cliff**: start or end a line at an existing one. Blue rings
  mark open ends and every click snaps to them within five tiles. Meeting a
  wall halfway works too — a dashed ring under the cursor shows where the click
  will land, and the cross wall stays intact.
- **Erasing cliffs**: the *Lowland* brush lowers the ground again and takes the
  cliff with it.
- **Cliffs from the terrain instead of from blocks** (new switch *Terrain, not
  blocks*, on by default): rather than laying down ready-made blocks and
  repairing afterwards, every tile is derived from what the terrain requires at
  that spot. The terrain is described four times finer than the tile grid, and
  only a tile whose hand-assigned edges show exactly that is placed. A tile
  showing rock into open ground is therefore never chosen — hard transitions
  are ruled out rather than repaired.

  The wall also stopped looking like a staircase. Its height varies instead of
  being fixed, and the number of solid fill tiles is capped, which brings in the
  tiles whose slope is only a small corner. Measured against the 51 stock maps:

  |                            | drawn walls   | stock maps |
  |----------------------------|---------------|------------|
  | hard transitions           | 0             | —          |
  | severed seams              | 0             | —          |
  | same tile repeated in a row| 1.00 – 1.04   | 1.01       |
  | wall height                | 3.54 – 3.63   | 3.54       |
  | seam mismatch (pixels)     | 20.8 – 22.0   | 18.4       |

  This path needs the by-hand tile-edge assignment and currently covers *dirt*
  only; on sand and snow the editor quietly falls back to blocks.
- **Lava brush** with a variable, round brush size instead of dragging
  rectangles.

### Added — missions
- **Briefing** as a real pre-game dialog, using the technique from *Rising From
  The Ashes*, plus a new *Show dialog* action for a message box over the running
  game.
- **Variable text and target players** for messages and dialogs.
- **Action designer** for building your own actions, with export/import as
  `.op2action` files so they can be shared.
- **Hand-written C++** can be added alongside the generated code.
- **Unit orders**: production in factories and rocket launches at the spaceport.
- **Campaign missions**: positive `missionType` and the `e##`/`p##` naming
  scheme.
- **Demo mission** *(Demo Showcase)*: a tour through the editor's features.
- **Code editors** with word completion, syntax highlighting and automatic
  indentation.

### Changed
- **The highland brush is gone.** Deriving a cliff from a painted area was the
  path that failed: area → height field → cell-type band → tile, and after three
  derivations it was no longer known where the wall was meant to be. Highland
  now appears where a drawn cliff puts it. *Lowland* stays as the eraser.
- The terrain tab preselects *Dirt* instead of *Highland*, so the first click
  cannot take anything away.
- The eyedropper picks the ground even on highland.
- The action menu is grouped into submenus instead of one long flat list.
- **TitanAPI removed completely** — the classic Outpost 2 Mission SDK is now the
  only backend.
- `codegen.py` split into four modules (2713 lines → five files of roughly 200
  to 1000).

### Fixed
- `forEach` loops over buildings found no units.
- `PlayerBuildingEnum(mapAny)` returns nothing; the generator uses a loop over
  building types instead.
- `<loop:outer>` inside a simple loop dropped the order.
- Loop validation checked fields that were not in use.
- Validation printed a literal `\n` instead of a line break; the tube check was
  removed.
- Briefing text was black on black, then white; it is now the Outpost 2 menu
  green.
- Nine form labels sat in the `[triggers]` section instead of `[action_editor]`.
- *(Own action)* and *defendArea* removed from the action-type dropdown.

## [0.4.0-alpha] - 2026-07-20

The editor now generates missions on top of the classic **Outpost 2 Mission
SDK** instead of TitanAPI. In short: missions can do a lot more, and the AI
behaves much more like in the original campaigns.

### Added
- **Bases that rebuild themselves**: building groups now really reconstruct
  destroyed structures — including mines — exactly where they stood. Buildings
  that exist at game start can be included automatically.
- **Named buildings**: give a building a name and the mission keeps track of
  it across destruction and rebuild. Groups and mining setups refer to
  buildings by name instead of coordinates.
- **Smarter mining**: a mining group finds its mine and smelter on its own,
  starts hauling ore once both are standing, and can be resupplied with new
  cargo trucks when some are lost.
- **Repair crews**: define areas to watch and let a group repair damaged
  buildings automatically. Per-building damage thresholds are possible (e.g.
  only repair the Tokamak once it is badly damaged); Eden uses the Repair
  Vehicle, Plymouth the Spider, ConVecs fill in.
- **New actions**: launch an EMP missile, change morale, set the music
  playlist, animate lava flows, and tweak unit stats (speed, armor, …).
- **New trigger conditions**: group attacked, group badly damaged, a scout
  scanning a special target, and a specific unit dying.
- **World maps**: 512-wide wraparound maps are handled correctly.
- **Comments**: triggers and actions have an optional comment field; comments
  also show up in the generated code.
- **Map preview of planned buildings**: buildings that a trigger will
  construct later are drawn dashed on the map, labelled with their trigger.
- Many new validation checks that warn about common mission-scripting traps
  before you even build.

### Changed
- Slimmer editing panels: field labels sit above their inputs, long
  validation messages wrap, and action cards only take the height they need.
- Mission summaries on the action cards now show what will actually happen
  (e.g. the real vehicle list instead of a leftover default).

### Removed
- Building mission DLLs on Linux. The classic SDK requires Visual Studio
  (MSVC) on Windows; the editor itself still runs anywhere Python does.

## [0.3.1-alpha] - 2026-07-09

### Fixed
- Building a mission from the extracted release ZIP no longer fails with a
  missing `op2.hpp` include.

## [0.3.0-alpha] - 2026-07-09

### Added
- Fight groups and mining groups, self-healing unit groups, and a large
  cleanup of legacy code paths.
- **Linux support**: the editor GUI and the DLL build step now run on Linux
  (Debian, Ubuntu, Arch, Fedora, Steam Deck). The game is expected to run under
  Wine; compiled missions are still Win32 DLLs.
- `requirements.txt` for Python dependencies (`numpy`, `Pillow`, `PySide6`).
- `build.sh` template — MinGW cross-compile script generated alongside
  `build.bat` into every mission folder (executable bit set automatically).
- `codegen/build._find_make_tool()` — auto-detects Ninja or GNU make so
  CMake can configure on Linux without manual generator selection.
- `codegen/build._find_mingw32()` — locates the `i686-w64-mingw32` toolchain
  and provides clear install instructions if missing.
- CI: `build-linux` job on `ubuntu-latest` validates imports and toolchain on
  every tag push (`.github/workflows/release.yml`).

### Changed
- `codegen/build.build_folder()`: branches on platform — Windows uses the VS
  generator as before; Linux uses Ninja/make with MinGW i686-w64-mingw32.
  Stale `CMakeCache.txt` from a prior build is deleted automatically before
  re-configuring.
- `codegen/appconfig.py`: default paths are empty on Linux; `msvs_path` is
  omitted from the auto-generated `config.ini` on non-Windows.
- `CMakeLists.txt.template`: MSVC guard widened to include `MINGW`; compiler
  flags split into MSVC and MinGW branches (static runtime for MinGW).
- `op2_crash.hpp`: SEH (`__try`/`__except`) guarded by `#ifdef _MSC_VER`;
  MinGW gets no-op stubs.
- `TitanAPI/op2/abi/memory.hpp`: calling-convention templates (`callFast`,
  `member`, …) enabled for `__MINGW32__` in addition to `_MSC_VER`.
- `config.example.ini`: Linux `game_path` example added; `msvs_path` marked
  as Windows-only.

## [0.2.1] - 2026-06-24

### Added
- "Test in OP2": after a successful build a **Launch OP2** button, plus a
  **Test in OP2** toolbar button, boot Outpost 2 straight into the mission via
  `op2launcher.exe` (run from the OPU folder). Falls back to a clear message if
  `op2launcher.exe` isn't in the OPU folder. (`editor/app/window.py`)

### Changed
- The built mission DLL is now placed in the **OPU folder only** — where the OPU
  version of Outpost 2 looks for missions and where `op2launcher.exe` lives —
  never in the game root. The default output folder is now `<game>\OPU`.

## [0.2.0] - 2026-06-24

### Added
- Standalone Windows executable built with PyInstaller (via the
  `editor/run_app.py` launcher) — runs without a Python install; ships with the
  `lang.*.ini` files next to the exe and the app icon baked in. (The in-editor
  **Build → DLL** still needs the dev setup: `LevelTemplate` + Visual Studio.)
- **View** menu with a tile-grid toggle (remembered in `config.ini [ui]
  show_grid`) and zoom presets — Default (1:1, OP2 in-game scale) and Zoomed out
  (fit map); the mouse wheel still free-zooms. (`editor/app/mapview.py`)
- C++ syntax highlighting in the "Show code" preview, on a dark theme.
  (`editor/app/cpp_highlight.py`)
- Application and window icon (`Structure.ico`).
- Multi-language UI (German/English) via INI string tables (`lang.de.ini`,
  `lang.en.ini`) and a small `tr()` lookup layer (`editor/app/i18n.py`). The
  language is set in `config.ini [ui] language`; `auto` detects the OS language
  on startup (falling back to German). A **Language** menu switches at runtime
  (applies on restart). Adding a language needs only a new `lang.<code>.ini`.
- Standard Windows-BMP tileset decoding, so the editor renders the extracted
  OPU 1.4.1 tilesets (`base/tilesets/well####.bmp`), which are plain BMP rather
  than the `.vol` `PBMP` format. (`mapview/tileset.py`, `mapview/render.py`)
- `config.ini` (next to the executable, or the project root when running
  `python -m app`) for machine-specific settings — `game_path`, `msvs_path`,
  optional build overrides, and DLL output. Auto-created on first run;
  `config.example.ini` is committed as a template. (`codegen/appconfig.py`)
- Folder-based resource loading for the extracted **OPU 1.4.1** layout: maps from
  `OPU\base\maps`, `OPU\maps`, and loose `OPU\*.map`; tilesets from
  `OPU\base\tilesets`; tech trees from `OPU\base\techs`. No `.vol` archive is
  needed. The content root auto-detects `<game>\OPU`, falling back to `<game>`.
  (`mapview/op2res.py`)
- `[build]` overrides `platform_toolset` / `windows_sdk`, so the MSBuild step can
  target a Visual Studio without the v142 (VS2019) toolset — e.g. `v143` (VS2022)
  or `v145` (VS2026).
- Graceful startup error dialog when the game path is wrong or no maps are found;
  it points at `config.ini` instead of crashing.

### Changed
- All Python source comments and docstrings are now bilingual (German + English).
- Game and Visual Studio paths now come from `config.ini` instead of being
  hardcoded. (`editor/app/common.py`, `codegen/build.py`)
- The editor reads maps, tilesets, and tech trees as loose files from the OPU
  folder tree instead of `maps.vol`. (`editor/app/window.py`)
- The player/research dialog loads technologies from `OPU\base\techs\multitek.txt`
  (previously a flat path that did not exist, leaving the research list empty).
- README setup/config section rewritten for the INI config and OPU folder layout.

### Removed
- `editor/config.example.json` (superseded by `config.example.ini`).
- Hardcoded GOG game path and hardcoded Visual Studio install path.

### Fixed
- Map rendering in OPU folder mode: the extracted OPU tilesets are standard BMP,
  which the previous `PBMP`-only decoder rejected (every map failed to render).
- The mission DLL build now succeeds on machines without the VS2019 (v142) build
  tools by retargeting through the configurable `platform_toolset` / `windows_sdk`
  (verified producing `ctest.dll` with v145 + Windows SDK 10.0.26100.0).
