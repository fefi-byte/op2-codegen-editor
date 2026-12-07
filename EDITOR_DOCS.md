# OP2MissionBuilder — Feature Manual

Alpha release. Documentation reflects the current editor state.

## Contents

1. [Main window](#main-window)
2. [Map view](#map-view)
3. [Place panel](#place-panel)
4. [Groups panel](#groups-panel)
5. [Triggers panel](#triggers-panel)
6. [Objects panel](#objects-panel)
7. [Mission overview & validation](#mission-overview--validation)
8. [Map editor](#map-editor)
9. [New map](#new-map)
10. [Dialog: Settings](#dialog-settings)
11. [Dialog: Players](#dialog-players)
12. [Dialog: Victory & Defeat](#dialog-victory--defeat)
13. [Tech tree](#tech-tree)
14. [Action editor](#action-editor)
15. [Self-healing groups](#self-healing-groups)
16. [Expression fields](#expression-fields)
17. [Code generation](#code-generation)
18. [Project format](#project-format)

---

## Main window

![Main window](docs/images/Main.png)

- **Header bar** — mission and map name, the mode switch **Mission | Map Editor**, the tools **Select** and **Place** (mission mode), then **Show code**, **Test in OP2** and **Build**.
- **Left** — in mission mode the **mission outline**: settings, players, objects, groups, the flow of triggers, victory & defeat. Search on top, **+ New** adds things, a click shows the entry on the map, a double-click opens its editor right there (Confirm / Cancel / Delete). In map mode the **map editor**.
- **Centre** — the map. Buttons at the bottom toggle objects, groups, trigger areas and the timeline; the timeline on top shows the time triggers in marks.
- **Status bar** — last action, number of errors and warnings (click toggles the validation list), zoom, tile under the cursor.

The validation list, the overview and the history are docks that can be shown from the View menu.

### Menus

- **File** — New map · Open / Save / Save as map · Open / Save / Save as project · DLL output location · Quit
- **Edit** — Undo (Ctrl+Z) · Redo (Ctrl+Y) · Action designer · Edit lava fields · Delete all objects and groups
- **View** — docks · tile grid · rulers (tile coordinates) · ruler labels · trigger zones · group areas · resource icons · resource legend · zoom 1:1 (Ctrl+0) · fit map (Ctrl+F)
- **Language** — Automatic (system) · Deutsch · English (applies on next launch)
- **Mission** — Settings · Players · Victory & Defeat · Tech tree (switches to Tech Tree mode)

---

## Map view

### Mouse

| Action | Effect |
|---|---|
| **Left click** | Place the currently selected object; or, without a selection, open the object at that tile for editing |
| **Right click** | Remove an object |
| **Middle drag** | Pan |
| **Wheel** | Zoom in / out |
| **Left drag** | Draw a rectangle (for area-based actions and group build rects), or a straight line (for tube/wall pickers — axis-locked to X or Y so lines stay straight) |

### Visual cues

- **Placement preview** — dashed footprint at the cursor
- **Action line preview** — the tiles a recordTube / recordWall action would place
- **Action area preview** — the rectangle an area-based action operates on, highlighted while the action is expanded
- **Player colours** — six distinct colours (blue / red / green / yellow / purple / cyan)
- **Beacons** in orange, walls / tubes in grey
- Optional 1 px tile grid (View menu)
- **Resources at a glance** (editor#57): mining beacons, rare ore beacons, magma vents and fumaroles each have their own icon in the colours of the OML previews – ore nugget yellow, rare ore crystal magenta, ore of random type grey with "?", vent cone orange, fumarole cyan with steam – plus a coloured underlay of the site and the yield as 1–3 small bars at the bottom right (arrows = yield by difficulty). The tooltip names kind, yield and "placed automatically" or "placed by hand". Applies to auto-placed and hand-placed objects. Zoomed far out a constant-size icon (20 px) replaces the scaling one. *View → Resource icons* switches back to the old yellow squares, *View → Show resource legend* shows a small legend at the bottom right (`config.ini` `[ui] ressourcen_symbole`, `ressourcen_legende`). Display only – mission and map stay the same.
- **Rulers** on top (x) and left (y) with the tile coordinates of the visible area, 0-based like the status bar, actions and start locations; the tile under the mouse is marked yellow on both rulers. Toggle via *View → Rulers*, label spacing via *View → Ruler labels* (automatic per zoom or every 4/8/16/32/64/128 tiles; if labels would overlap at a zoom level the spacing doubles). In config.ini: `[ui] show_rulers = true`, `lineal_abstand = auto` (or a tile count). World maps (width ≥ 512) run from 0 to width−1 in the editor, without wrap. The rulers change neither the map image nor the saved map.

---

## Place panel

Tool **Place** in the header bar.

- **Category** — Buildings · Vehicles · Beacons & Walls
- **Unit list** — every placeable type with its tile footprint
- **Player** — 0 – 5
- **Unit name** *(optional)* — gives the unit a script-visible name (e.g. `mainSmelter`), so actions can reference it directly instead of by tile coordinates
- Context parameters that appear per unit:
  - Cargo Truck: cargo type + amount
  - ConVec: kit (which structure it carries)
  - Mining Beacon: ore type (random / common / rare), yield tier
  - Combat vehicles + Guard Post: weapon type

Left-click places, right-click removes.

---

## Groups panel

Left sidebar → **Groups** tab.

![Groups panel](docs/images/Groups.png)

Four group types, each with its own creation button:

### BuildingGroup

Reconstructs buildings inside a rect using its assigned builder units (ConVecs, Robo-Miners, etc.).

| Field | Purpose |
|---|---|
| Name / Folder | Identifier and optional grouping |
| Player | Owner |
| Build rect (X / Y / Width / Height) | Area the group builds in — draggable directly on the map with **Drag SetRect on map** |
| Units | Checkable list of the placed builders that belong to the group |

### ReinforceGroup

Feeds other groups with fresh vehicles from its factories.

| Field | Purpose |
|---|---|
| Reinforce targets | One target-group per line: `GroupName=Priority`. Non-empty priorities have to be ≥ 1 (the engine hangs on priority 0). |
| Units | Checkable list of vehicle factories that belong to the group |

### FightGroup

Predefined combat group. Attack waves (`sendAttackWave`) and group commands reference it by name.

| Field | Purpose |
|---|---|
| Idle area | Fallback / staging area on the map |
| Units | Checkable list of military vehicles belonging to the group |

### MiningGroup

Predefined ore hauling group. A `startMining` action attaches a mine + smelter and sets a truck target count.

| Field | Purpose |
|---|---|
| Idle area | Unload / staging area for the trucks — trucks must be inside this rect at the moment `setupMining` runs, so it typically sits around the smelter |
| Units | Checkable list of Cargo Trucks belonging to the group |

Groups are shown in a tree with optional folder grouping. Any panel that references groups (action editor dropdowns, trigger dropdowns) refreshes automatically when you add or remove one.

---

## Triggers panel

Left sidebar → **Triggers** tab.

![Triggers panel](docs/images/Trigger.png)

The panel has two sections stacked vertically:

1. **Trigger list** with **Add trigger** / **Remove trigger** side by side.
2. Below the selected trigger, two tabs: **Trigger** (the trigger's own cause + settings) and **Actions** (its action list).

### Trigger settings (Trigger tab)

| Field | Purpose |
|---|---|
| Name / Folder | Identifier and optional grouping |
| Active at start | Registered in `initProc` — otherwise created at runtime via a `createTrigger` action |
| One-shot | Auto-disabled after firing once |
| Trigger (cause) | What causes it to fire (see below) |

### Trigger causes

| Cause | Extra fields |
|---|---|
| Time (marks) | Marks (expression, difficulty-aware) |
| Point reached | Player, X, Y |
| Rectangle entered | Player, X, Y, Width, Height |
| Building count | Player, building type, compare, count |
| Vehicle count | Player, compare, count |
| Technology researched | Player, tech ID |
| Resource reached | Player, resource, compare, amount |
| Building operational | Player, building type, compare, count |
| Find unit | List of `(unit type, X, Y)` checks — polls every 10 ticks, fires when *all* checks pass. Useful for "wait until the mine AND the smelter have been built". |

### Actions tab

The action list of the selected trigger. Actions can be added, edited, removed and reordered. If/for blocks nest arbitrarily.

---

## Objects panel

Reached from the outline. Flat list of every placed unit, building, beacon, wall and tube. Handy for bulk editing / cleanup.

---

## Mission overview & validation

- **Mission outline** (left, mission mode) — the whole mission as a tree: players, objects, groups, triggers in execution order, victory and defeat. Entries with a problem carry ⚠.
- **Validation** (dock, toggled by the counter in the status bar) — live errors, warnings and hints, updated on every edit. Examples: unused variable, undeclared group referenced by an action, no victory/defeat condition set.
- **History** (dock) — every undo step; clicking an entry undoes or redoes up to there.

---

## Map editor

Mode switch → **Map Editor**.

- **Paint** — brushes for dirt, rock, sand, vegetation and snow (transitions are chosen automatically), lowland, volcano, lava possible, building ground, and **Draw cliff**. Right-click picks the ground as the brush, Ctrl+wheel changes the brush size.
- **Draw cliff** — set points, choose the high side and the wall height; the wall is previewed live before you place it. Painting *Lowland* across a wall makes a ramp; the cut wall ends stay as they are (OP2MappingLib cannot close them yet).
- **Tiles & groups** — single tiles and stamps by ground and kind, detail packages, *Save area as package*.
- **Overlay** — passability by speed or obstacles only. **Clean up transitions** recomputes all transition tiles.

---

## New map

**File → New map…** opens a panel beside the map; the result is built straight into the main view. *Keep* accepts it, *Discard* restores the previous map.

Layout: size, template and seed fixed at the top; below them the collapsible groups **Terrain**, **Shapes**, **Players**, **Volcanoes & resources** and **Computation** (learned generator only) – only this part scrolls. Fixed at the bottom: preview, progress, *Generate in good quality*/*Cancel*, the key figures, the collapsible *Computation details* (computed on, hash, timings, *Copy*; shown in the tooltip while collapsed) and *Keep*/*Discard*, so the buttons stay visible in a small window. Which groups are open is kept in `config.ini` (`[ui] neue_karte_offen`). Explanations are in the tooltips.

Common controls: size, template, seed (*Roll*), terrain mix, symmetry, cliffs, mountains, *tighter mountains*, gorges, valleys, plateaus, details, starting points, and **features** with a rough position (valley, mountain, plateau, clearing, choke point).

- **Plains, canyon, desert, islands, ice, dry landscape** — the classic generator, rebuilt on every change. Extra controls: roughness, minimum biome size, volcanoes. Mountains are closed all round; the status line warns if one leaks.
- **Like the originals (learned)** — the learned generator. After a change the sketch appears first, then the map is painted in the background (progress bar, *Cancel*). **Generate in good quality** paints the same sketch more carefully. Here mountains are passable but too tight to build in; *Rocks in mountains* fills what the walls leave open, never on sand. *Cliffs* says how many walls stand outside the mountains. There is no snow and there are no volcanoes; put them in with the brushes. Plateaus are building ground, but not necessarily raised. With symmetry the layout is mirrored, the tiles only roughly. The same seed gives the same map, whatever the number of threads. *Compute on* (automatic / CPU / GPU) chooses whether the networks run on the graphics card (Vulkan); the map is the same, the *Computation details* show what was used (GPU name or CPU), as does `logs/neue_karte.log`. They also show the hash of the finished map (16 hex digits, the value OP2MappingLib `bench_learned` prints, the same on CPU and GPU, for comparing seeds and for bug reports) and the timings: sketch (or *sketch reused*) and total (sketch, painting, applying); the text can be selected, *Copy* puts it on the clipboard. The GPU only computes the fast quality. Computed by OP2MappingLib, like every template.

**Resources** (group *Volcanoes & resources*, editor#51): with *Place ore, vents, fumaroles* the editor puts mining beacons (common and rare ore), magma vents and fumaroles on the generated map as ordinary objects – visible, movable, deletable, with undo. Per kind: **Frequency** (sites per 128 × 128 tiles), **Density** (0 % spread … 100 % in fields), for ore **Richness** (0 % mostly 1 bar … 100 % mostly 3 bars; rare ore shares density and richness with ore, vents and fumaroles have no yield). *Fair per start* first gives every start beacons of its own nearby (2 ore, 1 rare ore). *Richness by difficulty*: the mission sets the yield at start – easy one step richer, normal as placed, hard one step poorer. OP2MappingLib computes the sites: each is reachable from every start and has room for its mine, Magma Well or Geothermal Plant plus margin; magma vents lie on rock/lava rock only, fumaroles never on sand; lava zones, volcanoes and hand-placed objects stay free. Same seed, same sites. The controls only change the sites, not the map; **Reroll** picks other sites on the same map. *Keep* is one undo step, *Discard* restores the previous ones. The values are kept in `config.ini` (`[ressourcen]`) and in the project. For loaded maps: **Edit → Reroll resources** replaces the auto-placed resources (hand-placed ones stay). No generator places units.

---

## Dialog: Settings

Toolbar → **Settings**.

### Basics

| Field | Description |
|---|---|
| Mission name | Shown in OP2's mission list |
| Mission type | Colony · AutoDemo · Tutorial · Multi (Land Rush, Space Race, Resource Race, Midas, Last One Standing) |
| Tech tree file | Path to the technology file (default: `MULTITEK.TXT`) |

### Difficulty

Three integers (Hard / Normal / Easy — defaults 13 / 10 / 5). Available as the `diff` identifier in all [expression fields](#expression-fields).

### Custom variables

Table with **Name · Type (int/bool) · Initial value**. Variables are declared as `static` in the generated C++, persist across save/load, and can be:

- modified by `modVar` actions
- tested by `varCheck` conditions
- referenced in expression fields

---

## Dialog: Players

Toolbar → **Players**.

| Field | Description |
|---|---|
| Colony | Eden or Plymouth |
| Type | Human or AI |
| Tech level | 0 – 12 (12 = all techs pre-granted) |
| Start point | None (as before), one of the map's start points S1..Sn or **📍 on map**: the click takes a start point within 3 tiles, otherwise a new one is added; Esc cancels and the dialog reopens. After the game starts the player's camera is there (`Player[i].CenterViewOn` in InitProc, world maps too). For op2-ki players it is the AI's start place (instead of base X/Y). The map shows the assignment in the player's colour, e.g. "S1 → Player 0". |
| Set starting resources | Enables the initResources flag |
| Set colonists explicitly | Workers / Scientists / Kids |
| Set resources explicitly | Common Ore / Rare Ore / Food (expression fields) |
| Pre-researched | Add individual technologies by name |

---

## Dialog: Victory & Defeat

Toolbar → **Victory / Defeat**.

Same condition types as trigger causes (survive time, last one standing, build starship, no CC, building/vehicle count, tech, resource, building operational). Each condition has a description field that becomes the in-game objective text.

Any number of victory and defeat conditions can be combined.

---

## Tech tree

Next to **Mission | Map Editor** in the top bar sits **Tech Tree** (also
menu **Mission → Tech tree**). The mode replaces the map with the mission's
tech tree and hides the mission panel on the left; *Mission* or *Map Editor*
switch back. It loads the mission's tech file (the *Tech tree file* field in the settings). It is looked up in the
project folder's own file, or, while there is none yet, the selected game tree
from `OPU/base/techs` as the base.

**Tree (right).** Topics run from left to right: each column is a level, the
longest chain of prerequisites up to the topic. Lines lead from a prerequisite
to the topic. A card shows name, number, the research time for Eden (E) and
Plymouth (P), category, lab and the number of value changes. A click selects a
topic; its prerequisites are highlighted orange and its followers blue (also on
hover). Ctrl+wheel zooms, dragging pans.

**The small + on every card** adds a new topic that requires that card. It
takes over category, lab and scientists, its research time is 200 higher and
its number the next free one. **+ Tech** in the toolbar adds a topic without
prerequisites.

**Editing (left).** Everything about the selected topic can be edited directly:

| Field | Description |
|---|---|
| Number | Five digits, thousands = tech level (at least 1). Changing it updates every prerequisite that points to it |
| Name | At most 100 characters, with the characters left shown |
| Category | Icon in the research menu (0–12) |
| Lab | Basic, standard or advanced lab |
| Max. scientists | 4–18, 1 for special topics |
| Colonies | One check box per colony: unchecked locks the topic for it (-1). The number is the research time; 0 means "researched from the start". *Same for both* writes one COST line |
| Prerequisites | A list of its own: search a topic, add, remove. Topics that already build on this one are not offered (no cycles). Below: which topics it leads to |
| Texts | Description, teaser and short upgrade text, at most 800 characters each, with the characters left shown. *Insert rule* adds the line of 39 underscores (in the game it separates summary and story); *Preview* wraps the text roughly like the lab's text box |
| Value changes | Table of the UNIT_PROP lines: unit, one of the 19 properties, new value, next to it the base value from the game's rule sheets. At most 32 per topic |

A topic sets values, it does not add to them. It applies only to the colony
that researches it, and at once to its existing units. Some properties share a
slot in the game and mean different things by kind: for example `Sight_Range`
is the range for weapons and `Rate_Of_Fire` the reload time. The hint below the
table explains the selected property.

**Checking.** The bottom list always shows what the game would not load or
what looks wrong: missing prerequisites, cycles, duplicate numbers, texts too
long, invalid values (lab, scientists, armor class 0–5), more than 256 topics,
and topics a colony can never reach because a prerequisite is locked for it.
A click jumps to the topic.

**Saving.** Unchanged topics are written back byte for byte as they were read
(comments, the checksum trailer of the OPU files); only edited topics are
reformatted.

The tech tree belongs to the project. **Save (project)** (Ctrl+S) saves the
whole project including the tree. On the first save the mission gets its own
copy in the project folder under its own 8.3 name, e.g. `MEINETEK.TXT` for
"Meine Mission"; code and project file refer to it. The game's trees
(`multitek.txt`, `edentek.txt`, …) are never overwritten, and a mission never
uses their names: the game loads the tree next to the mission DLL, and a second
`multitek.txt` there could shadow the original. **Take from file…** loads
another tree as the base, e.g. `edentek.txt` for an Eden mission. Building
copies the file next to the DLL.

---

## Action editor

Every action added to a trigger opens the inline action form.

### Action kinds

| Kind | Purpose |
|---|---|
| **noop** | Placeholder |
| **If / Then / Else** | Condition block. Can carry a **loop** (`count` — repeat N times; `forEach` — iterate over units matching a source: all / by player / by type / in rect / vehicles-only / buildings-only). Then/else branches nest arbitrarily. Card is colour-outlined (blue = plain If, sky = count, pink = forEach). |
| **Show message** | Text shown to the player |
| **Create unit** | List of unit + weapon + X + Y entries — the action can spawn several units in one shot |
| **Create disaster** | Meteor / Earthquake / Storm / Vortex / Blight / Unblight / Eruption. Position is expression-based (e.g. `randBetween(20, 40)`) |
| **Create another trigger** | Runtime-creates another trigger by name |
| **RecordBuilding** | List of `(building type, cargo, X, Y)` entries recorded into a BuildingGroup |
| **RecordTube line** | List of `(X, Y) → (X2, Y2)` line segments (expanded per-tile in codegen) |
| **RecordWall line** | Same, but with a wall type per entry |
| **SetTargCount** | List of `(unit, weapon, count)` entries — target strength that a linked ReinforceGroup keeps producing |
| **Assign building to group** | Attaches an existing building at (X, Y) to a group — polls until it appears |
| **Modify variable** | inc / dec / assign expression |
| **Start mining** | Attaches mine + smelter to a MiningGroup and sets a Cargo Truck target count. See below. |
| **Send attack wave** | Fills a predefined FightGroup with vehicles and sends it |
| **Group command** | Attack / guard / patrol / add-unit / remove-unit / set idle rect / … per group type |
| **Unit command** | move / patrol / repair / transfer / stop / self-destruct / … on a named unit or on the current loop unit |
| **Defend area** | Macro: patrol + attack in the given rect |
| **Repair buildings** | Macro: keep a ConVec repairing anything damaged in the rect |

### IF conditions (per-action gating)

Any leaf action can be guarded by one or more conditions (AND / OR):

| Kind | Fields |
|---|---|
| Building present at position | Player, building type, X, Y |
| Building damage | Player, building type, compare, value |
| Player resource | Player, resource, compare, value |
| Building count | Player, building type, compare, value |
| Technology researched | Player, tech ID |
| Variable check | Variable, compare, value |
| Loop unit type / damage / cargo / command | (only inside a forEach loop) — inspects the current loop unit |

Each condition has a **Negate (NOT)** checkbox. Nested loops can address the outer or inner level via the loop_level field.

### The `startMining` action in detail

Two use modes, one action:

1. **Direct mode** — mine and smelter already exist. Pick them from the "Mine (placed)" / "Smelter (placed)" dropdowns (auto-fills the X/Y) or type coordinates. Put the action in an always-fire trigger (`Time (marks) = 0`).
2. **Wait mode** — the AI/player still has to build them. Create a trigger with cause = **Find unit** and add two checks: one for the mine tile+type, one for the smelter tile+type. Put the same `startMining` action in that trigger's action list. The action form even shows a live hint spelling out the exact coordinates to use:

  > 💡 To only start once the mine and smelter have been built: create a trigger with the "Unit found" condition and add two checks — the mine's unit type at position (X, Y) and the smelter's unit type at position (X2, Y2). Put this mining action in that trigger's action list.

**Inside a forEach loop?** Switch **Mine** or **Smelter** from "-- Position (X/Y) --" to *"Loop unit (current loop)"* / *"Loop unit (outer loop)"* — the action then uses whatever building the loop is currently on, no coordinates needed. Named units in the "Unit name" field are also selectable.

Target count is a `Group::setTargCount(CargoTruck, ...)` value that a linked ReinforceGroup will replenish over time.

---

## Self-healing groups

The engine automatically rebuilds destroyed structures at the same tile. When a group's factory, mine or smelter is destroyed and rebuilt, the group has to re-attach to the new instance — or it stays broken.

The editor handles this automatically: on every generated mission, a **single mission-wide `onTick(1 mark, …, /*oneShot=*/false)`** timer walks

- every BuildingGroup / ReinforceGroup / MiningGroup roster (re-`takeUnit` any live unit standing on an assigned tile — including replacements)
- every position-based `startMining` action (re-run `setupMining` + `setTargCount` if the mine/smelter is present)

This costs exactly **one** of the engine's 64 callback slots, regardless of how many groups or mining actions the mission has. No opt-in, no configuration — it's on for every mission.

---

## Expression fields

Wherever a numeric input is difficulty-aware, an **expression field** replaces the plain spin box. It accepts either:

- a plain integer (`600`), or
- a C++ expression using the identifier `diff` and custom variables (`ceil(600 * diff / 10)`)

Available functions: `ceil`, `floor`, `round`, `abs`, `max`, `min`. Available randomness: `getRand(N)`, `randBetween(a, b)`.

### Difficulty preview

If `diff` appears in the expression, a live preview shows the computed value for each difficulty:

```
Hard: 780  ·  Normal: 600  ·  Easy: 300
```

Values come from the Settings dialog's Hard / Normal / Easy triple.

### Where expression fields are used

- Trigger marks (Time cause)
- setTargCount count
- Player resources (Common Ore / Rare Ore / Food)
- ActionCondition value (playerResource, buildingCount, unitDamage, varCheck)
- Disaster position (X / Y expressions, e.g. `randBetween(20, 40)`)

---

## Code generation

The editor emits a single self-contained `mission.cpp` against the classic OP2MissionSDK (Outpost2DLL + OP2Helper + HFL).

### File shape

```cpp
// mission.cpp -- generated from the editor model
#include "op2.hpp"
#include "op2/trigger.hpp"
#include "op2/base.hpp"
#include "op2/groups.hpp"
// ...
using namespace op2;

static const int kDiff[] = {5, 10, 13};
static const int diff = kDiff[(int)Player(0).difficulty()];

struct MissionSave {                     // POD, registered via GetSaveRegions()
    int  cbCount = 0;
    unsigned char cbSlot[64] = {};
    int  myCounter = 0;                  // custom variables
    bool _mining_armed_0 = false;        // startMining "armed" flags
    Group _grp_0_BG1{};                  // group handles
    Unit  _unit_mainSmelter{};           // named unit handles
};
static MissionSave g_save;
static int&  myCounter    = g_save.myCounter;
static Group& _grp_0_BG1  = g_save._grp_0_BG1;
// ...

extern "C" __declspec(dllexport) char LevelDesc[]    = "...";
extern "C" __declspec(dllexport) char MapName[]      = "...";
extern "C" __declspec(dllexport) char TechtreeName[] = "MULTITEK.TXT";

static void initProc() {
    // player setup
    // base layout
    // group creation + roster take-in (one-shot)
    // one shared onTick(kTicksPerMark, ...) that re-attaches destroyed-and-rebuilt buildings
    // start message
    // victory / defeat conditions
    // enabled-at-start trigger helpers
}
```

### Coordinates

Editor tiles are 0-based; the generated code uses 1-based OP2 coordinates (MkXY/XYPos). The generator adds +1 on every X/Y automatically. Every emitted `{ x, y }` literal is what OP2's status bar shows.

### Save-game safety

All persistent state (variables, group handles, unit handles, custom `startMining` armed flags, callback slot table) lives in one trivially-copyable `MissionSave` struct that gets registered with `GetSaveRegions()`. OP2 does **not** call `InitProc` again on load — instead the saved struct is restored byte-for-byte and the callback slot table is re-registered from it.

---

## Project format

A project is a folder:

```
MyMission/
├── mission.op2proj  — every editor field
├── mission.cpp      — last-generated C++ (rebuilt on every Build)
├── MYMISTEK.TXT     — the mission's own tech tree (Tech Tree mode)
├── <map>.map        — the mission's map
├── CMakeLists.txt, build.bat, op2_log.hpp, op2_crash.hpp, version.rc.in
└── mission.dll      — compiled mission DLL
```

New projects ("Save as") go to `<game folder>\OPU\base\maps\<project name>`
by default, one subfolder per project like the OPU maps (e.g.
`OPU\base\maps\AxensHome\mp6_01.map`). Without a known game folder that has
`OPU\base\maps` it stays `missions\` in the editor. The editor never writes
into an existing foreign folder (such as an OPU map). Projects elsewhere can
still be opened and saved; nothing is moved.

On Build the editor copies the mission DLL to the output folder and to `OPU\`
as before, and next to each copy `op2ki.dll` (when used), the project's own tech
tree and the project's own map (a stock map is found by the game itself). The
game looks for the map in the DLL's folder first; when the map lay only in a
project folder outside the game, the mission did not start. An unsaved terrain
edit is written into the project on the way.

### `mission.op2proj` fields

| Key | Content |
|---|---|
| `mission_name`, `mission_type`, `tech_tree`, `map` | Basic identity |
| `difficulty` | `{hard, normal, easy}` |
| `variables` | List of `{name, var_type, initial_value}` |
| `players` | Full PlayerSpec per player |
| `objects` | Every placed unit / building |
| `beacons`, `walls_tubes` | Map-level features |
| `building_groups`, `reinforce_groups`, `fight_groups`, `mining_groups` | The four group types |
| `triggers` | Trigger definitions including nested actions, conditions and loops |
| `victories`, `defeats` | Win / lose conditions |
| `node_positions` | Timeline node layout (visual state) |

All fields are backwards-compatible: unknown keys are ignored on load, missing keys use the dataclass default. Legacy saved missions without predefined FightGroups or MiningGroups are auto-migrated on open (see `_migrate_wave_fight_groups`, `_migrate_start_mining_groups`).
