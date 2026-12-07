"""Mission-Modell: die sprachunabhaengige Beschreibung einer Outpost-2-Mission.

Das ist das Herzstueck. Eine GUI wuerde spaeter genau diese Objekte
befuellen; der Codegen (codegen.py) liest sie und erzeugt LevelMain.cpp.
Hier wird absichtlich KEIN C++ erwaehnt -- reine Daten.

Mission model: the language-independent description of an Outpost 2 mission.

This is the core piece. A GUI would later populate exactly these objects;
the codegen (codegen.py) reads them and produces LevelMain.cpp.
Deliberately NO C++ is mentioned here -- pure data.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class MissionType(IntEnum):
    """Entspricht MissionTypes in RequiredExports.h.

    Corresponds to MissionTypes in RequiredExports.h.
    """
    Colony = -1
    AutoDemo = -2
    Tutorial = -3
    MultiLandRush = -4
    MultiSpaceRace = -5
    MultiResourceRace = -6
    MultiMidas = -7
    MultiLastOneStanding = -8


class Colony(IntEnum):
    Eden = 0
    Plymouth = 1


@dataclass
class DifficultySetup:
    """Schwierigkeits-Multiplikatoren fuer drei Stufen.

    Difficulty multipliers for three levels.
    """
    hard: int = 13
    normal: int = 10
    easy: int = 5


@dataclass
class VariableDef:
    """Eine benutzerdefinierte Skript-Variable.

    A user-defined script variable.
    """
    name: str
    var_type: str = "int"     # "int" | "bool"
    initial_value: int = 0


@dataclass
class PlayerSpec:
    """Konfiguration eines Spielers.

    Configuration of a player.
    """
    colony: Colony = Colony.Eden
    is_human: bool = True          # True -> GoHuman, False -> GoAI
                                   # True -> GoHuman, False -> GoAI
    tech_level: int = 12           # 12 = alle Technologien (SetTechLevel)
                                   # 12 = all technologies (SetTechLevel)
    init_resources: bool = True    # Startressourcen via OP2Helper setzen
                                   # set starting resources via OP2Helper
    # Kolonisten (None = nicht explizit setzen)
    # Colonists (None = do not set explicitly)
    kids: int | None = None
    workers: int | None = None
    scientists: int | None = None
    # Ressourcen (None = nicht explizit setzen; str = Ausdruck mit 'diff')
    # Resources (None = do not set explicitly; str = expression containing 'diff')
    common_ore: int | str | None = None
    rare_ore: int | str | None = None
    food: int | str | None = None
    # Einzelne Vorab-Forschungen (Tech-IDs) zusaetzlich zu tech_level
    # Individual pre-researches (tech IDs) in addition to tech_level
    researches: list[int] = field(default_factory=list)
    # op2-ki (eigenes Projekt, github.com/fefi-byte/op2-ki): die KI-DLL steuert
    # diesen Spieler. Rolle 0 = Mehrspieler-Gegner, 1 aggressiv, 2 defensiv,
    # 3 Kolonie (Missionsmodus). Basis in Editor-Kacheln (-1 = Kartenmitte);
    # mit Startbasis legt die KI ihre Startbasis selbst an. Parameter: weitere
    # Stellschrauben "name=wert" je Zeile (siehe EINBINDEN.md der op2-ki).
    # op2-ki (separate project): the AI DLL controls this player. Role 0 =
    # multiplayer opponent, 1 aggressive, 2 defensive, 3 colony (mission
    # mode). Base in editor tiles (-1 = map centre); with a start base the AI
    # creates it itself. Parameters: further settings "name=value" per line.
    op2ki: bool = False
    op2ki_rolle: int = 2
    op2ki_x: int = -1
    op2ki_y: int = -1
    op2ki_startbasis: bool = True
    op2ki_parameter: str = ""
    # Startpunkt des Spielers in Editor-Kacheln (editor#60; -1 = keiner
    # zugewiesen, dann wie bisher: keine Kamera-Zentrierung, op2-ki-Basis aus
    # op2ki_x/op2ki_y). Gesetzt: die Kamera steht nach dem Start dort
    # (Player[i].CenterViewOn), und fuer op2-ki-Spieler ist es der Startplatz.
    # Player's start point in editor tiles (-1 = none assigned, behaviour as
    # before). Set: the camera is centred there after the start, and for
    # op2-ki players it is the start place for op2ki::start.
    start_x: int = -1
    start_y: int = -1


@dataclass
class UnitSpec:
    """Eine zu platzierende Einheit/Gebaeude.

    `unit_type` ist eine map_id (z.B. "mapCommandCenter"), Koordinaten
    sind 0-basierte Editor-Tile-Koordinaten. Der Codegen wandelt sie vor
    MkXY/XYPos/MkRect auf die 1-basierten OP2-Koordinaten um.

    A unit/building to be placed.

    `unit_type` is a map_id (e.g. "mapCommandCenter"); coordinates are
    0-based editor tile coordinates. The codegen converts them to the
    1-based OP2 coordinates before MkXY/XYPos/MkRect.
    """
    unit_type: str
    x: int
    y: int
    player: int = 0
    cargo: str = "mapNone"   # weaponCargoType bei CreateUnit
                             # weaponCargoType at CreateUnit
    rotation: int = 0
    truck_cargo: str | None = None   # Cargo Truck: SetTruckCargo(truck_cargo, truck_amount)
                                     # Cargo Truck: SetTruckCargo(truck_cargo, truck_amount)
    # int = Stueckzahl; str = Raumschiffteil-Subtyp-Ausdruck (truckSpaceport/
    # truckGarbage, z.B. "mapEDWARDSatellite" -- siehe SetTruckCargo/UnitEx.GetCargoAmount).
    # int = quantity; str = starship-part subtype expression (truckSpaceport/
    # truckGarbage, e.g. "mapEDWARDSatellite" -- see SetTruckCargo/UnitEx.GetCargoAmount).
    truck_amount: int | str = 1000
    convec_kit: str | None = None    # ConVec: SetCargo(convec_kit, mapNone) -- Gebaeude-Bausatz
                                     # ConVec: SetCargo(convec_kit, mapNone) -- building kit
    uid: str = ""                    # Editor-interne ID fuer Gruppenreferenzen
                                     # editor-internal ID for group references
    unit_name: str = ""              # Optionaler ScriptGlobal-Name fuer Zugriff nach Save/Load
                                     # optional ScriptGlobal name for access after Save/Load


def action_from_dict(d: dict) -> "TriggerAction":
    """Baut eine TriggerAction rekursiv aus einem Dict (inkl. Bedingungen + then/else).

    Builds a TriggerAction recursively from a dict (incl. conditions + then/else).
    Unknown keys (e.g. from older save files) are silently dropped.
    """
    import dataclasses
    d = dict(d)
    conds = [ActionCondition(**c) for c in d.pop("conditions", [])]
    branches = {k: [action_from_dict(a) for a in d.pop(k, [])] for k in SUB_ACTION_LISTS}
    valid = {f.name for f in dataclasses.fields(TriggerAction)} - {"conditions"} - set(SUB_ACTION_LISTS)
    d = {k: v for k, v in d.items() if k in valid}
    return TriggerAction(conditions=conds, **branches, **d)


# Alle Listen, in denen Aktionen verschachtelt sein koennen (Wenn/Sonst und
# die drei Zweige von "Nach Schwierigkeitsgrad").
# All lists that can hold nested actions.
SUB_ACTION_LISTS = ("then_actions", "else_actions", "easy_actions", "normal_actions", "hard_actions")


@dataclass
class BeaconSpec:
    """Mining Beacon / Magma Vent / Fumarole (Geysir).

    Mining Beacon / Magma Vent / Fumarole (geyser).
    """
    beacon_type: str          # mapMiningBeacon / mapMagmaVent / mapFumarole
                              # mapMiningBeacon / mapMagmaVent / mapFumarole
    x: int
    y: int
    ore_type: int = -1        # -1 zufaellig, 0 common, 1 rare (nur Mining Beacon)
                              # -1 random, 0 common, 1 rare (Mining Beacon only)
    yield_bars: int = -1      # -1 zufaellig, 0=Bar3, 1=Bar2, 2=Bar1
                              # -1 random, 0=Bar3, 1=Bar2, 2=Bar1
    variant: int = -1         # -1 zufaellig, 0..2
                              # -1 random, 0..2
    yield_by_difficulty: bool = False
                              # Ertrag zur Laufzeit nach Schwierigkeit (editor#51):
                              # leicht eine Stufe reicher, schwer eine karger
                              # yield at run time by difficulty: easy one step
                              # richer, hard one step poorer


@dataclass
class WallTubeSpec:
    """Mauer oder Rohr (einzelne Kachel).

    Wall or tube (single tile).
    """
    wall_type: str            # mapTube / mapWall / mapLavaWall / mapMicrobeWall
                              # mapTube / mapWall / mapLavaWall / mapMicrobeWall
    x: int
    y: int


@dataclass
class BuildingGroupSpec:
    """BuildingGroup: Builder-Einheiten und Standardbereich.

    BuildingGroup: builder units and default area.
    """
    name: str
    player: int = 0
    rect_x: int = 0
    rect_y: int = 0
    rect_width: int = 8
    rect_height: int = 8
    unit_ids: list[str] = field(default_factory=list)
    folder: str = ""
    # ALLE Start-Gebaeude des Besitzers in die Record-Liste aufnehmen
    # (Basis-Wiederaufbau), nicht nur die Roster-Gebaeude. Minen ausgenommen
    # (brauchen eine eigene Gruppe mit Robo-Miner).
    # Record ALL of the owner's starting buildings (base rebuild), not just
    # the roster buildings. Mines excluded (need their own group with a
    # Robo-Miner).
    record_all: bool = True


@dataclass
class FightGroupSpec:
    """FightGroup: vordefinierte Kampfgruppe (muss existieren, bevor eine
    Angriffswelle oder ein Gruppen-Befehl sie referenzieren kann).

    FightGroup: predefined combat group (must exist before an attack wave or
    a group command can reference it).
    """
    name: str
    player: int = 0
    idle_x: int = 0
    idle_y: int = 0
    idle_width: int = 8
    idle_height: int = 8
    unit_ids: list[str] = field(default_factory=list)
    folder: str = ""


@dataclass
class MiningGroupSpec:
    """MiningGroup: vordefinierte Mining-Gruppe (muss existieren, bevor eine
    startMining-Aktion sie referenzieren kann). Mine/Smelter werden je Aktion
    referenziert, nicht hier -- die Gruppe traegt Spieler, den Abladebereich
    fuer die Erz-Trucks (setupMining()-Bereichsargument) und eine vorab
    zugewiesene Truck-Roster (unit_ids); die Aktion kann zusaetzlich eine
    Sollstaerke (setTargCount) fordern, falls mehr Trucks noetig sind.

    MiningGroup: predefined mining group (must exist before a startMining
    action can reference it). Mine/smelter are referenced per action, not
    here -- the group carries the player, the unload/staging area for the ore
    trucks (setupMining()'s area argument), and a preset truck roster
    (unit_ids); the action can additionally request a target count
    (setTargCount) if more trucks are needed.
    """
    name: str
    player: int = 0
    idle_x: int = 0
    idle_y: int = 0
    idle_width: int = 9
    idle_height: int = 7
    unit_ids: list[str] = field(default_factory=list)  # vorab platzierte CargoTrucks (uid)
    folder: str = ""
    # Benannte Gebaeude-Anker der Gruppe: Mine/Smelter werden ueber ihren
    # Unit-Namen referenziert (platziertes ODER per recordBuilding geplantes
    # Gebaeude). Die Hintergrund-Funktion bindet das Handle nach Zerstoerung
    # + Wiederaufbau automatisch neu und aktiviert die Gruppe, sobald beide
    # fertig stehen.
    # Named building anchors of the group: mine/smelter are referenced by
    # their unit name (placed OR planned via recordBuilding). The background
    # function rebinds the handle after destruction + rebuild and activates
    # the group once both are standing.
    mine_ref: str = ""
    smelter_ref: str = ""
    # Versorgung: diese ReinforceGroup produziert verlorene Cargo Trucks
    # nach (RecordVehReinforceGroup bei Aktivierung; leer = kein Nachschub).
    # Supply: this ReinforceGroup reproduces lost cargo trucks
    # (RecordVehReinforceGroup on activation; empty = no resupply).
    source_group_name: str = ""
    reinforce_priority: int = 1000


@dataclass
class ReinforceTargetSpec:
    """Zielgruppe, die von einer ReinforceGroup Fahrzeuge anfordern darf.

    Target group that is allowed to request vehicles from a ReinforceGroup.
    """
    group_name: str
    priority: int = 1000


@dataclass
class ReinforceGroupSpec:
    """ReinforceGroup: BuildingGroup mit Vehicle-Factories fuer Fahrzeugnachschub.

    ReinforceGroup: BuildingGroup with vehicle factories for vehicle resupply.
    """
    name: str
    player: int = 0
    unit_ids: list[str] = field(default_factory=list)
    targets: list[ReinforceTargetSpec] = field(default_factory=list)
    folder: str = ""


@dataclass
class ActionCondition:
    """Eine IF-Bedingung, die eine einzelne Aktion gated (Home-Assistant-Stil).

    kind: buildingAtLocation | unitDamage | playerResource | buildingCount | hasTech | varCheck

    An IF condition that gates a single action (Home Assistant style).

    kind: buildingAtLocation | unitDamage | playerResource | buildingCount | hasTech | varCheck
    """
    kind: str
    negate: bool = False
    player: int = 0
    building_type: str = "mapCommandCenter"
    x: int = 0
    y: int = 0
    compare: str = "cmpGreaterEqual"
    value: int | str = 0      # int oder Ausdruck (z.B. "5 * diff / 10")
    resource: str = "resCommonOre"
    tech_id: int = 0
    var_name: str = ""        # fuer varCheck: Variable die geprueft wird
    op2ki_code: int = 1       # fuer op2kiStatus: Meldung der op2-ki (op2ki::status: 1..12, 101..199 Phase fertig, 200+N befohlene Basis N)
    command_type: str = "Move"  # fuer loopUnitCommand: abi::CommandType-Name (z.B. "Move", "Idle")
    # Bei verschachtelten forEach-Schleifen: welche Ebene die loopUnit*-Bedingung
    # meint. "current" = die Schleife, in der diese Bedingung selbst haengt;
    # "outer" = eine Ebene weiter aussen.
    # For nested forEach loops: which level this loopUnit* condition refers to.
    # "current" = the loop this condition itself lives in; "outer" = one level up.
    loop_level: str = "current"


@dataclass
class TriggerAction:
    """Eine Aktion in der Callback-Funktion eines Triggers.

    An action inside the callback function of a trigger.
    """
    kind: str                 # "message" | "createUnit" | "createTrigger" | "recordBuilding" | "recordTube" | "recordWall" | "setTargCount" | "assignToGroup" | "modVar" | "createDisaster" | "startMining" | "sendAttackWave" | "fightGroupCmd" | "unitCmd" | "defendArea" | "repairBuildings"
    # Optionale Autoren-Notiz; landet als //-Kommentar im generierten Code.
    # Optional author note; emitted as a // comment in the generated code.
    comment: str = ""
    text: str = ""
    # message: Zielspieler (-1 = alle Spieler)
    # message: target player (-1 = all players)
    msg_player: int = -1
    # showDialog: Fenstertitel der Dialogbox (leer = Missionsname)
    # showDialog: window title of the dialog box (empty = mission name)
    caption: str = ""
    # customCode: handgeschriebener C++-Block, woertlich emittiert (im
    # eigenen {}-Scope innerhalb des Trigger-Callbacks)
    # customCode: hand-written C++ block, emitted verbatim (inside its own
    # {} scope within the trigger callback)
    code: str = ""
    # custom: Instanz einer Designer-Aktion (Name + Parameterwerte)
    # custom: instance of a designer action (name + parameter values)
    custom_name: str = ""
    custom_args: dict = field(default_factory=dict)
    # op2ki: Befehl an die op2-ki (Drehbuch-Phase, Angriff, Verteidigung, frei); Daten siehe codegen_op2ki.py
    # op2ki: command to op2-ki (script phase, attack, defence, free text); data see codegen_op2ki.py
    op2ki: dict = field(default_factory=dict)
    unit_type: str = "mapScout"
    weapon_type: str = "mapNone"
    target_count: int | str = 1   # int oder Ausdruck (z.B. "ceil(5 * diff / 10)")
    x: int = 0
    y: int = 0
    x2: int = 0
    y2: int = 0
    player: int = 0
    target: str = ""          # createTrigger/stopTrigger -> Name eines anderen Triggers
    group_name: str = ""      # BuildingGroup-Aktionen
    source_group_name: str = ""  # ReinforceGroup, die SetTargCount-Zielgruppe beliefert
    reinforce_priority: int = 1000
    building_type: str = "mapCommandCenter"
    wall_type: str = "mapWall"
    conditions: list["ActionCondition"] = field(default_factory=list)
    condition_logic: str = "and"
    then_actions: list["TriggerAction"] = field(default_factory=list)
    else_actions: list["TriggerAction"] = field(default_factory=list)
    # byDifficulty: je ein Zweig fuer Leicht / Normal / Schwer
    # (Player[0].Difficulty(): 0 = leicht, 1 = normal, 2 = schwer)
    easy_actions: list["TriggerAction"] = field(default_factory=list)
    normal_actions: list["TriggerAction"] = field(default_factory=list)
    hard_actions: list["TriggerAction"] = field(default_factory=list)
    # modVar: Variable modifizieren
    var_name: str = ""        # Name der Variablen
    mod_mode: str = "inc"     # "inc" (+1) | "dec" (-1) | "expr" (Ausdruck)
    var_expr: str = ""        # Ausdruck fuer mod_mode=="expr"
    # Disaster actions: expression-based coordinates, shared by point/path effects.
    disaster_type: str = "meteor"   # meteor | earthquake | storm | vortex | eruption | blight | unblight
    x_expr: int | str = 0
    y_expr: int | str = 0
    x2_expr: int | str = 0
    y2_expr: int | str = 0
    size: int = -1            # -1=random, 0=large, 1=medium, 2=small
    magnitude: int | str = 1
    duration: int | str = 100
    spread_speed: int = 15    # eruption lava spread speed (15=very slow, 45=medium)
    lava_zone: list = field(default_factory=list)  # [[x, y], ...] tiles for setLavaPossible
    now: bool = False
    # sendAttackWave (Makro): Wellen-Zusammenstellung + Bereiche.
    # sendAttackWave (macro): wave composition + areas.
    # wave_units: [{"unit_type": "mapLynx", "weapon_type": "mapLaser", "count": 2}, ...]
    wave_units: list = field(default_factory=list)
    # setTargCount (Liste): mehrere Fahrzeugtypen in einer Aktion anfordern.
    # [{"unit_type": "mapConVec", "weapon_type": "mapNone", "count": 2}, ...]
    # setTargCount (list): request several vehicle types in one action.
    targ_counts: list = field(default_factory=list)
    # createUnit (Liste): mehrere Einheiten in einer Aktion erzeugen.
    # [{"unit_type": "mapScout", "weapon_type": "mapNone", "x": 0, "y": 0}, ...]
    unit_list: list = field(default_factory=list)
    # recordBuilding (Liste): mehrere Gebaeude fuer dieselbe Gruppe in einer Aktion.
    # Optionales "unit_name" macht das GEPLANTE Gebaeude zum benannten Anker
    # (ueberall referenzierbar, Handle wird nach Bau/Wiederaufbau gebunden).
    # Optional "unit_name" turns the PLANNED building into a named anchor
    # (referencable everywhere, handle bound after build/rebuild).
    # [{"building_type": "mapCommandCenter", "weapon_type": "mapNone", "x": 0, "y": 0, "unit_name": ""}, ...]
    building_list: list = field(default_factory=list)
    # recordTube (Liste): mehrere Rohrleitungen (Liniensegmente) in einer Aktion.
    # [{"x": 0, "y": 0, "x2": 0, "y2": 0}, ...]
    tube_list: list = field(default_factory=list)
    # recordWall (Liste): mehrere Mauerabschnitte (Liniensegmente, je mit eigenem Typ).
    # [{"wall_type": "mapWall", "x": 0, "y": 0, "x2": 0, "y2": 0}, ...]
    wall_list: list = field(default_factory=list)
    spawn_mode: str = "spawn"   # "spawn" (sofort erzeugen) | "reinforce" (von ReinforceGroup produzieren lassen)
    attack_x: int = 0           # Angriffsbereich / attack area rect
    attack_y: int = 0
    attack_x2: int = 0
    attack_y2: int = 0
    # Benannte Welle: macht die FightGroup fuer andere Aktionen ansprechbar
    # Named wave: makes the FightGroup addressable by other actions
    group_var_name: str = ""
    # Idle-Rect: wo die Gruppe gebaut wird / spawnt (leer = Sammelbereich)
    # Idle rect: where the group is built / spawns (empty = staging area)
    idle_x: int = 0
    idle_y: int = 0
    idle_x2: int = 0
    idle_y2: int = 0
    # fightGroupCmd/unitCmd: Befehl an eine Gruppe bzw. benannte Einheit
    # fightGroupCmd/unitCmd: command for a group or a named unit
    fg_command: str = "attackArea"
    unit_ref: str = ""          # unitCmd: Name der platzierten Einheit / placed unit's name
    # startMining: Mine/Smelter als Einheit referenzieren statt per X/Y-Position
    # nachzuschlagen -- "" = X/Y verwenden, "<loop>"/"<loop:outer>" = aktuelle/
    # aeussere forEach-Schleifeneinheit, sonst Name einer benannten Einheit.
    # Noetig, wenn die Aktion innerhalb einer for-Schleife steht: dort ist
    # vorher nicht bekannt, WELCHES Gebaeude gemeint ist -- es ist immer die
    # gerade durchlaufene Schleifeneinheit.
    # startMining: reference mine/smelter as a unit instead of looking one up
    # by X/Y position -- "" = use X/Y, "<loop>"/"<loop:outer>" = current/outer
    # forEach loop unit, otherwise the name of a named unit. Needed when the
    # action sits inside a for loop: there's no way to know in advance WHICH
    # building is meant -- it's always whichever the loop is currently on.
    mine_ref: str = ""
    smelter_ref: str = ""
    # Versorgung: diese ReinforceGroup produziert verlorene Cargo Trucks
    # nach (RecordVehReinforceGroup bei Aktivierung; leer = kein Nachschub).
    # Supply: this ReinforceGroup reproduces lost cargo trucks
    # (RecordVehReinforceGroup on activation; empty = no resupply).
    source_group_name: str = ""
    reinforce_priority: int = 1000
    # Patrouille: bis zu 8 Wegpunkte [[x, y], ...]; leer -> x,y/x2,y2 (2 Punkte)
    # Patrol: up to 8 waypoints [[x, y], ...]; empty -> x,y/x2,y2 (2 points)
    patrol_points: list = field(default_factory=list)
    # Logik-Block (kind == "if"): optionale Schleife um Bedingung + Aktionen
    # Logic block (kind == "if"): optional loop around condition + actions
    loop_mode: str = "none"     # none | count | forEach
    loop_count: int | str = 1   # count: Anzahl, auch Ausdruck / count, expression allowed
    # forEach: welcher Enumerator die Einheiten liefert
    # forEach: which enumerator yields the units
    enum_source: str = "rect"   # all | player | playerVehicles | playerBuildings | type | rect
    # setMorale: Moralstufe des Spielers setzen/freigeben
    # setMorale: force/free a player's morale level
    morale_mode: str = "good"   # great | good | ok | poor | rotten | free
    # setMusic: Songliste (SongIds-Namen) + Loop-Startindex
    # setMusic: song list (SongIds names) + loop start index
    songs: list = field(default_factory=list)   # ["songEden11", ...]
    repeat_start: int = 0
    # lavaFlowAni: Lavastrom-Animation am Vulkanhang starten/stoppen (OP2Helper)
    # lavaFlowAni: start/stop the lava flow animation on a volcano side (OP2Helper)
    flow_dir: str = "S"         # S | SW | SE
    flow_freeze: bool = False   # True = FreezeFlow* statt AnimateFlow*
    # modUnitStats: Sheet-Werte eines Einheitentyps zur Laufzeit aendern (HFL UnitInfo)
    # modUnitStats: change a unit type's sheet values at runtime (HFL UnitInfo)
    # [{"stat": "HitPoints", "value": 1000}, ...]
    stat_mods: list = field(default_factory=list)
    # repairBuildings (Makro v2): Zonenliste + Schadensschwellen je
    # Gebaeudetyp (Hysterese: erst ab Schwelle reparieren) + ausfuehrende
    # BuildingGroup (group_name). Fahrzeug-Praeferenz: Kolonie-Spezialist
    # (Eden RepairVehicle / Plymouth Spider) vor dem anderen, ConVec als
    # Fallback; nur freie Fahrzeuge (Befehl ctNop).
    # repairBuildings (macro v2): zone list + damage thresholds per building
    # type (hysteresis: only repair from the threshold up) + executing
    # BuildingGroup (group_name). Vehicle preference: colony specialist
    # (Eden RepairVehicle / Plymouth Spider) before the other, ConVec as
    # fallback; idle vehicles only (command ctNop).
    repair_zones: list = field(default_factory=list)   # [{"x","y","x2","y2"}]
    repair_thresholds: list = field(
        default_factory=lambda: [{"building_type": "mapTokamak", "damage": 200}])
    # addVictory/addDefeat: die zur Laufzeit hinzuzufuegende Sieg-/Niederlage-
    # Bedingung als Condition-Dict (asdict(Condition)); der Codegen baut daraus
    # denselben CreateVictory-/FailureCondition-Aufruf wie in InitProc und
    # sichert ihn ueber ein g_save-Flag gegen Mehrfachausfuehrung ab.
    # addVictory/addDefeat: the victory/defeat condition to add at runtime as
    # a Condition dict (asdict(Condition)); codegen emits the same
    # CreateVictory-/FailureCondition call as in InitProc, guarded by a
    # g_save flag against repeat execution.
    condition_spec: dict | None = None


@dataclass
class FindUnitCheck:
    """Eine Position + erwarteter Unit-Typ fuer den `findUnit`-Trigger.

    Im generierten Code uebersetzt sich jeder Check zu:
        Unit b = GameMap::unitOnTile({x+1, y+1});
        bool ready = b.isLive() && b.type() == MapID::<unit_type> && b.enabled();
    Mehrere Checks innerhalb eines Triggers werden UND-verknuepft.
    """
    unit_type: str = "mapCommandCenter"
    x: int = 0
    y: int = 0


@dataclass
class TriggerDef:
    """Ein benutzerdefinierter Trigger: Bedingung + Aktionen.

    `enabled_at_start`: True -> wird in InitProc erzeugt; False -> entsteht nur,
    wenn ein anderer Trigger ihn per createTrigger-Aktion erstellt (Laufzeit).
    `condition` waehlt die OP2-Trigger-Funktion; genutzte Felder je condition:
      time          -> marks
      point         -> player, x, y
      rect          -> player, x, y, width, height
      buildingCount -> player, count, compare
      vehicleCount  -> player, count, compare
      research      -> player, tech_id
      resource      -> player, resource, amount, compare
      operational   -> player, building, count, compare
      findUnit      -> unit_checks  (alle UND-verknuepft, `enabled()`-Check pro Eintrag)
      attacked      -> group_name   (Gruppe wird angegriffen, CreateAttackedTrigger)
      damaged       -> group_name, damage_type  (Gruppe zu X%% zerstoert, CreateDamagedTrigger)
      specialTarget -> target_unit, source_unit_type  (Einheit scannt Gebaeude, CreateSpecialTarget)
      unitDied      -> target_unit  (benannte Einheit zerstoert, IsLive-Poll)
      vehicleCargo  -> player, unit_type, cargo, count, compare  (CreateCountTrigger)
      onePlayerLeft -> (keine, CreateOnePlayerLeftTrigger -- Last One Standing)
      evac          -> player  (CreateEvacTrigger -- Spacerace)
      midas         -> marks  (CreateMidasTrigger -- Midas-Modus)
      kit           -> player, building, count  (CreateKitTrigger, kein compare)
      escape        -> player, x, y, width, height, unit_type, cargo, count, amount
                        (CreateEscapeTrigger: refValue=count, cargoType/cargoAmount
                        aus cargo/amount -- "code:teil" packt beides wie bei
                        vehicleCargo, sonst amount separat)

    A user-defined trigger: condition + actions. See mission_model shared kind
    registry in codegen_triggers.py (_trigger_call) -- these kinds are shared
    1:1 with Condition (victory/defeat), only findUnit/unitDied stay
    trigger-only (they are emulated via polling, not a native Trigger).
    """
    name: str
    enabled_at_start: bool = True
    one_shot: bool = True
    condition: str = "time"
    marks: int | str = 100    # int oder Ausdruck (z.B. "600 * diff / 10")
    player: int = 0
    count: int = 1
    compare: str = "cmpGreaterEqual"
    tech_id: int = 0
    resource: str = "resCommonOre"
    amount: int = 1000
    building: str = "mapCommandCenter"
    x: int = 0
    y: int = 0
    width: int = 1
    height: int = 1
    actions: list[TriggerAction] = field(default_factory=list)
    unit_checks: list[FindUnitCheck] = field(default_factory=list)
    folder: str = ""
    # Optionale Autoren-Notiz; landet als //-Kommentar im generierten Code.
    # Optional author note; emitted as a // comment in the generated code.
    comment: str = ""
    # attacked/damaged: Name der ueberwachten Gruppe (Gruppen-Panel)
    # attacked/damaged: name of the watched group (Groups panel)
    group_name: str = ""
    # damaged: Anteil der zerstoerten Gruppe (DamageType-Enum: 1=100%, 2=75%, 3=50%)
    # damaged: fraction of the group destroyed (DamageType enum: 1=100%, 2=75%, 3=50%)
    damage_type: int = 3
    # specialTarget/unitDied: Name einer benannten platzierten Einheit
    # specialTarget/unitDied: name of a named placed unit
    target_unit: str = ""
    # specialTarget: Einheitentyp, der das Ziel "scannen" muss (klassisch mapScout)
    # specialTarget: unit type that must "scan" the target (classically mapScout)
    source_unit_type: str = "mapScout"
    # vehicleCargo/escape: Fahrzeugtyp (map_id) + Ladung (Truck_Cargo-Name,
    # "mapAny"/"mapNone", oder "code:teil" fuer Spaceport/Schrott-Subtyp).
    # vehicleCargo/escape: vehicle type (map_id) + cargo (Truck_Cargo name,
    # "mapAny"/"mapNone", or "code:part" for Spaceport/Garbage subtype).
    unit_type: str = "mapCargoTruck"
    cargo: str = "mapAny"
    # Zusaetzliche Ausloeser-Bedingungen: der Engine-Trigger (oben) feuert,
    # die Aktionen laufen aber nur, wenn auch diese gelten (UND/ODER). Bei
    # einmaligen Triggern wird der Engine-Trigger dann wiederholend angelegt
    # und erst nach dem erfolgreichen Durchlauf abgeschaltet.
    # Extra trigger conditions: the engine trigger fires, the actions only run
    # if these hold too. One-shot triggers then repeat until they succeed.
    extra_conditions: list[ActionCondition] = field(default_factory=list)
    extra_logic: str = "and"
    # Nur fuer den Editor: Farbe in der Gliederung ("" = keine).
    # Editor-only: colour tag in the outline.
    color: str = ""


def trigger_from_dict(d: dict) -> "TriggerDef":
    """TriggerDef aus einem Dict (Projektdatei, Zwischenablage); unbekannte
    Schluessel aelterer/neuerer Dateien werden ignoriert."""
    import dataclasses
    d = dict(d)
    actions = [action_from_dict(a) for a in d.pop("actions", [])]
    checks = [FindUnitCheck(**c) for c in d.pop("unit_checks", [])]
    extra = [ActionCondition(**c) for c in d.pop("extra_conditions", [])]
    valid = {f.name for f in dataclasses.fields(TriggerDef)}
    d = {k: v for k, v in d.items() if k in valid}
    return TriggerDef(actions=actions, unit_checks=checks, extra_conditions=extra, **d)


@dataclass
class StartMessage:
    """Nachricht, die zu Spielbeginn allen Spielern angezeigt wird.

    Message shown to all players at the start of the game.
    """
    text: str


@dataclass
class Condition:
    """Eine Sieg- oder Niederlage-Bedingung.

    `kind` waehlt die OP2-Trigger-/Helper-Funktion; je nach kind werden nur
    bestimmte Felder verwendet:
      time          -> marks, objective
      lastStanding  -> (Helper, Sieg)
      starship      -> (Helper, Sieg)
      noCC          -> player (Helper, Niederlage)
      buildingCount -> player, count, compare, objective
      vehicleCount  -> player, count, compare, objective
      vehicleCargo  -> player, unit_type, cargo, count, compare, objective
      research      -> player, tech_id, objective
      resource      -> player, resource, amount, compare, objective
      operational   -> player, building, count, compare, objective
      point         -> player, x, y, objective
      rect          -> player, x, y, width, height, objective
      attacked      -> group_name, objective
      damaged       -> group_name, damage_type, objective
      specialTarget -> target_unit, source_unit_type, objective
      onePlayerLeft -> objective  (CreateOnePlayerLeftTrigger, engine-natives LOS)
      evac          -> player, objective  (CreateEvacTrigger, Spacerace)
      midas         -> marks, objective  (CreateMidasTrigger, Midas-Modus)
      kit           -> player, building, count, objective  (CreateKitTrigger)
      escape        -> player, x, y, width, height, unit_type, cargo, count,
                        amount, objective  (CreateEscapeTrigger)

    Diese Kinds (ausser lastStanding/starship/noCC, die OP2Helper-Mehrfach-
    Aufrufe sind) teilen sich die Trigger-Erzeugung 1:1 mit TriggerDef.condition
    -- siehe codegen_triggers._trigger_call (EIN Ort fuer "kind -> CreateXTrigger
    (...)", nicht zwei getrennte Listen). findUnit/unitDied bleiben
    trigger-only (Polling-Emulation, kein natives Trigger-Objekt).

    A victory or defeat condition.

    `kind` selects the OP2 trigger/helper function; depending on kind only
    certain fields are used:
      time          -> marks, objective
      lastStanding  -> (helper, victory)
      starship      -> (helper, victory)
      noCC          -> player (helper, defeat)
      buildingCount -> player, count, compare, objective
      vehicleCount  -> player, count, compare, objective
      vehicleCargo  -> player, unit_type, cargo, count, compare, objective
      research      -> player, tech_id, objective
      resource      -> player, resource, amount, compare, objective
      operational   -> player, building, count, compare, objective
      point         -> player, x, y, objective
      rect          -> player, x, y, width, height, objective
      attacked      -> group_name, objective
      damaged       -> group_name, damage_type, objective
      specialTarget -> target_unit, source_unit_type, objective
      onePlayerLeft -> objective  (CreateOnePlayerLeftTrigger, engine-native LOS)
      evac          -> player, objective  (CreateEvacTrigger, Spacerace)
      midas         -> marks, objective  (CreateMidasTrigger, Midas mode)
      kit           -> player, building, count, objective  (CreateKitTrigger)
      escape        -> player, x, y, width, height, unit_type, cargo, count,
                        amount, objective  (CreateEscapeTrigger)

    These kinds (except lastStanding/starship/noCC, which are multi-call
    OP2Helper conveniences) share their trigger creation 1:1 with
    TriggerDef.condition -- see codegen_triggers._trigger_call (ONE place for
    "kind -> CreateXTrigger(...)", not two parallel lists). findUnit/unitDied
    stay trigger-only (polling emulation, no native Trigger object).
    """
    kind: str
    objective: str = ""
    player: int = 0
    marks: int = 600
    count: int = 1
    compare: str = "cmpGreaterEqual"
    tech_id: int = 0
    resource: str = "resCommonOre"
    amount: int = 1000
    building: str = "mapCommandCenter"
    # vehicleCargo/escape: Fahrzeugtyp (map_id) + Ladung (Truck_Cargo-Name,
    # "mapAny"/"mapNone", oder "code:teil" fuer Spaceport/Schrott-Subtyp).
    # vehicleCargo/escape: vehicle type (map_id) + cargo (Truck_Cargo name,
    # "mapAny"/"mapNone", or "code:part" for Spaceport/Garbage subtype).
    unit_type: str = "mapCargoTruck"
    cargo: str = "mapAny"
    # point/rect/escape: Position/Rechteck (Editor-Kacheln, 0-basiert).
    # point/rect/escape: position/rectangle (editor tiles, 0-based).
    x: int = 0
    y: int = 0
    width: int = 1
    height: int = 1
    # attacked/damaged: Name der ueberwachten Gruppe (Gruppen-Panel).
    # attacked/damaged: name of the watched group (Groups panel).
    group_name: str = ""
    # damaged: Anteil der zerstoerten Gruppe (DamageType-Enum: 1=100%, 2=75%, 3=50%).
    # damaged: fraction of the group destroyed (DamageType enum: 1=100%, 2=75%, 3=50%).
    damage_type: int = 3
    # specialTarget: Name einer benannten platzierten Einheit.
    # specialTarget: name of a named placed unit.
    target_unit: str = ""
    # specialTarget: Einheitentyp, der das Ziel "scannen" muss (klassisch mapScout).
    # specialTarget: unit type that must "scan" the target (classically mapScout).
    source_unit_type: str = "mapScout"


@dataclass
class Mission:
    """Vollstaendige Missionsbeschreibung -- der Wurzelknoten des Modells.

    Complete mission description -- the root node of the model.
    """
    name: str
    map: str
    tech_tree: str = "MULTITEK.TXT"
    type: MissionType = MissionType.Colony
    num_players: int = 1
    # World-/Wraparound-Karte (512 Tiles breit): Engine-Offset ist dort
    # -1/-1 statt +31/-1 -- der Codegen definiert MkXY/MkRect/XYPos um.
    # World/wraparound map (512 tiles wide): the engine offset there is
    # -1/-1 instead of +31/-1 -- the codegen redefines MkXY/MkRect/XYPos.
    world_map: bool = False
    # Kampagne: "" = keine; "eden"/"plymouth" -> missionType wird die
    # POSITIVE campaign_mission-Nummer, DLL-Name muss e##/p## heissen.
    # Die Engine reicht Forschung + Kolonisten via MissionResults an die
    # naechste Kampagnenmission weiter.
    # Campaign: "" = none; "eden"/"plymouth" -> missionType becomes the
    # POSITIVE campaign_mission number, DLL name must be e##/p##. The
    # engine hands research + colonists to the next campaign mission via
    # MissionResults.
    campaign: str = ""
    campaign_mission: int = 1
    # Maximal erforschbares Tech-Level (12 = alles; Kampagnen steigern es
    # klassisch mit der Missionsnummer).
    # Maximum researchable tech level (12 = everything; campaigns classically
    # ramp it with the mission number).
    max_tech_level: int = 12
    # Moral am Start festlegen (editor#61): "" = aus (Standard, OP2-Moral
    # schwankt frei); sonst great | good | ok | poor | rotten -> InitProc ruft
    # TethysGame::ForceMoraleX(PlayerNum::PlayerAll) (nur fuer ALLE Spieler,
    # mit konkreter Spielernummer ist ForceMoraleX buggy).
    # Fix morale at start (editor#61): "" = off (default, OP2 morale floats
    # freely); otherwise great | good | ok | poor | rotten -> InitProc calls
    # TethysGame::ForceMoraleX(PlayerNum::PlayerAll) (all players only,
    # ForceMoraleX is buggy for a specific player number).
    start_morale: str = ""

    # Handgeschriebener C++-Code auf Datei-Ebene (eigene Helferfunktionen,
    # Konstanten, Includes) -- wird vor den Trigger-Callbacks emittiert und
    # kann daher aus customCode-Bloecken aufgerufen werden.
    # Hand-written file-scope C++ code (own helper functions, constants,
    # includes) -- emitted before the trigger callbacks, so customCode
    # blocks can call into it.
    custom_code: str = ""
    # Designer-Aktionen: [{"name", "params": [{"name","type","default"}],
    # "code"}]; $param-Platzhalter im Code werden beim Emittieren ersetzt.
    # Designer actions: [{"name", "params": [...], "code"}]; $param
    # placeholders in the code are substituted at emission time.
    custom_actions: list = field(default_factory=list)

    # Briefing-Text: wird kurz nach Spielstart als Dialogbox angezeigt
    # (OP2 hat keinen eigenen Briefing-Screen fuer Custom-Missionen).
    # Briefing text: shown as a dialog box shortly after game start
    # (OP2 has no dedicated briefing screen for custom missions).
    briefing: str = ""

    # Kacheln, auf denen Lava ueberhaupt fliessen darf
    # (GameMap::SetLavaPossible im InitProc). Bewusst unabhaengig von jedem
    # Ausbruch: WANN ein Vulkan ausbricht, entscheiden eigene Trigger -- die
    # Karte legt nur fest, WO die Lava hinkommt.
    # Tiles on which lava may flow at all (GameMap::SetLavaPossible in
    # InitProc). Deliberately independent of any eruption: WHEN a volcano
    # erupts is up to your own triggers -- the map only defines WHERE lava
    # can go.
    lava_fields: list = field(default_factory=list)   # [[x, y], ...]

    players: list[PlayerSpec] = field(default_factory=lambda: [PlayerSpec()])
    units: list[UnitSpec] = field(default_factory=list)
    beacons: list[BeaconSpec] = field(default_factory=list)
    walls_tubes: list[WallTubeSpec] = field(default_factory=list)
    building_groups: list[BuildingGroupSpec] = field(default_factory=list)
    reinforce_groups: list[ReinforceGroupSpec] = field(default_factory=list)
    fight_groups: list[FightGroupSpec] = field(default_factory=list)
    mining_groups: list[MiningGroupSpec] = field(default_factory=list)
    triggers: list[TriggerDef] = field(default_factory=list)
    start_message: StartMessage | None = None
    victories: list[Condition] = field(default_factory=list)
    defeats: list[Condition] = field(default_factory=list)
    difficulty: DifficultySetup = field(default_factory=DifficultySetup)
    variables: list[VariableDef] = field(default_factory=list)
