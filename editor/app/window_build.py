from __future__ import annotations

import os
import subprocess
import sys

import numpy as np

from .common import *
from .placed_object import PlacedObject
from .build_worker import BuildWorker
from .cpp_highlight import CppHighlighter
from . import mission_project
from .dialogs.output_dialog import OutputDialog
from .dialogs.players import PlayersDialog
from .dialogs.setup import MissionSetupDialog


class _BuildMixin:
    def _read_map_bytes(self, name: str) -> bytes:
        """Karte laden -- bearbeitete Karten liegen im Missionsordner, alle
        anderen im Spielordner.

        Load a map -- edited maps live in the mission folder, all others in
        the game folder."""
        # Ueber das Menue geoeffnete/gespeicherte Datei (editor#32).
        # A file opened/saved via the menu.
        own = getattr(self, "_map_file", None)
        if own is not None and Path(own).name.lower() == str(name).lower() and Path(own).is_file():
            return Path(own).read_bytes()
        for folder in (self._map_search_folder, self.mission_folder):
            if folder:
                cand = Path(folder) / name
                if cand.is_file():
                    return cand.read_bytes()
        return self.res.read_file(name)

    def load_map(self, name, path: Path | None = None):
        """Karte laden: `name` aus Projekt/Spielordner oder, mit `path`, genau
        diese Datei (Menue Datei > Karte oeffnen, editor#32).

        Load a map by name, or exactly the file `path`."""
        try:
            data = Path(path).read_bytes() if path else self._read_map_bytes(name)
            self.map = Op2Map(data)
        except Exception as e:
            QMessageBox.critical(self, tr("window.error_title"), f"{e}\n\n{traceback.format_exc()}")
            return
        self.map_name = name
        self._map_file = Path(path) if path else None
        self._map_name_pinned = False
        self.objects.clear()
        self.building_groups.clear()
        self.reinforce_groups.clear()
        self._next_object_id = 1
        self._coarse_map = None          # mit der Szene weg (editor#19)
        self.scene.clear()
        self.view.rect_select_enabled = False
        self._placement_active = False
        self._placement_preview_items = []
        self._rect_pick_group = None
        self._rect_pick_start = None
        self._rect_pick_item = None
        self._action_pick = None
        self._action_pick_start = None
        self._action_preview_items = []
        self._planned_items = []
        self._lava_paint_items = []
        self._lava_paint_set: set = set()
        self._lava_brush_size = 3
        self._lava_brush_cursor_item = None
        # Kartenbild in Kacheln (nur Sichtbares wird gezeichnet); der
        # Gelaende-Editor meldet geaenderte Felder an das Element.
        # Tiled map image (only the visible part is drawn); the terrain
        # editor reports changed cells to the item.
        self._reset_terrain_state()
        self._map_show()
        self.view.zoom_fit()
        self.statusBar().showMessage(tr("window.status_map_loaded", name=name, w=self.map.width, h=self.map.height))
        # Weltkarte (Breite >= 512) mit falschem Clip-Rechteck: reparieren und
        # als bearbeitet markieren, damit beim Speichern die reparierte Fassung
        # unter eigenem Namen in den Missionsordner kommt (editor#29).
        # World map with a wrong clip rect: repair it and mark the map edited,
        # so saving writes the repaired copy under its own name (editor#29).
        old_rect = self.map.clip_rect
        self.map_clip_fixed = self.map.fix_world_clip_rect()
        if self.map_clip_fixed:
            self.map_edited = True
            print(f"{name}: Weltkarten-Clip-Rechteck {old_rect} -> {self.map.clip_rect}",
                  file=sys.stderr)
            self.statusBar().showMessage(tr("window.status_map_clip_fixed", name=name,
                                            w=self.map.width, h=self.map.height))
        self._refresh_overview()

    def choose_output(self):
        dlg = OutputDialog(self, self.output_dir, self.dll_name)
        if dlg.exec() == QDialog.Accepted:
            name = dlg.name_edit.text().strip() or DEFAULT_DLL_NAME
            if not name.lower().endswith(".dll"):
                name += ".dll"
            self.output_dir = dlg.dir_edit.text().strip() or DEFAULT_OUTPUT_DIR
            self.dll_name = name
            appconfig.set_output(self.output_dir, self.dll_name)
            self.statusBar().showMessage(tr("window.status_output_set", path=Path(self.output_dir) / self.dll_name))

    def edit_setup(self):
        dlg = MissionSetupDialog(
            self, self.mission_name, self.mission_type,
            self.tech_tree, self.diff_setup, self.variables,
            briefing=self.briefing, campaign=self.campaign,
            campaign_mission=self.campaign_mission,
            max_tech_level=self.max_tech_level,
            custom_code=self.custom_code,
            start_morale=self.start_morale,
        )
        if dlg.exec() == QDialog.Accepted:
            self.mission_name = dlg.mission_name
            self.briefing = dlg.briefing
            self.custom_code = dlg.custom_code
            self.campaign = dlg.campaign
            self.campaign_mission = dlg.campaign_mission
            self.max_tech_level = dlg.max_tech_level
            self.start_morale = dlg.start_morale
            if self.campaign:
                # Engine-Namensschema: e## (Eden) / p## (Plymouth) -- der
                # DLL-Name entscheidet, zu welcher Kampagne die Mission
                # gehoert und welche Mission danach kommt.
                # Engine naming scheme: e## (Eden) / p## (Plymouth) -- the
                # DLL name decides which campaign the mission belongs to
                # and which mission follows.
                prefix = "e" if self.campaign == "eden" else "p"
                self.dll_name = f"{prefix}{self.campaign_mission:02d}.dll"
                appconfig.set_output(self.output_dir, self.dll_name)
                self.statusBar().showMessage(
                    tr("window.status_campaign_dll", name=self.dll_name))
            self.mission_type = dlg.mission_type
            self.tech_tree = dlg.tech_tree
            self.diff_setup = dlg.diff_setup
            self.variables = dlg.variables
            self.setWindowTitle(f"OP2MissionBuilder — {self.mission_name}"
                                + (f"  [{self.mission_folder.name}]" if self.mission_folder else ""))

    def edit_custom_actions(self):
        from .dialogs.custom_actions import CustomActionsDialog
        dlg = CustomActionsDialog(self, self.custom_actions)
        if dlg.exec() == QDialog.Accepted:
            self.custom_actions = dlg.defs
            # Aktionsformulare/Menues neu aufbauen (Kontext hat sich geaendert)
            # Rebuild action forms/menus (the context changed)
            self.trigger_panel.refresh()
            self.statusBar().showMessage(
                tr("window.status_custom_actions", n=len(self.custom_actions)))

    def edit_players(self, start_index: int = 0):
        dlg = PlayersDialog(self, self.players, diff_setup=self.diff_setup,
                            spawn_points=getattr(self, "spawn_points", []),
                            start_index=start_index)
        result = dlg.exec()
        if result in (QDialog.Accepted, PlayersDialog.PICK_START):
            self.players = dlg.players
            self._refresh_player_range()
            self._objects_new_draw()      # Eden/Plymouth-Grafik nachziehen
            self._draw_spawn_points()     # Zuordnung S1 -> Spieler (editor#60)
            self._refresh_overview()
            self.statusBar().showMessage(tr("window.status_players_configured", n=len(self.players)))
        if result == PlayersDialog.PICK_START and self.map is not None:
            # Startpunkt auf der Karte anklicken; danach oeffnet sich der
            # Dialog wieder (auch nach Esc). / Click the start point on the
            # map; the dialog reopens afterwards (also after Esc).
            self._begin_action_pick({"kind": "player_start", "player": dlg.pick_player})

    def edit_triggers(self):
        """Trigger links bearbeiten (auch Rueckkehr nach einem Karten-Pick)."""
        idx, aidx = self._pending_trigger_index, self._pending_action_index
        self._pending_trigger_index = 0
        self._pending_action_index = -1
        if not self.triggers:
            self._edit_open("triggers", None)
            return
        idx = max(0, min(idx, len(self.triggers) - 1))
        b = self._editing
        if b is None or b["art"] not in ("trigger", "triggers"):
            self._edit_open("trigger", idx)
        else:
            self._sidebar_tabs.setCurrentWidget(self.trigger_panel)
            self._left_side.setCurrentIndex(1)
        self.trigger_panel.select(idx, aidx)

    def edit_conditions(self):
        """Sieg & Niederlage links bearbeiten (ganze Liste)."""
        b = self._editing
        if b is not None and b["art"] in ("win", "lose", "conditions"):
            self._sidebar_tabs.setCurrentWidget(self.conditions_panel)
            self._left_side.setCurrentIndex(1)
            return
        self._edit_open("conditions", None)

    def edit_groups(self, name=None):
        if name:
            self._edit_open("group", name)
        else:
            self._edit_open("groups", None)

    def build_mission(self) -> Mission:
        # Bearbeitetes Gelaende bekommt einen eigenen Kartennamen -- muss VOR
        # der Codeerzeugung feststehen, sonst verweist die DLL auf die
        # Originalkarte.
        # Edited terrain gets its own map name -- must be settled BEFORE code
        # generation, otherwise the DLL points at the original map.
        self._ensure_custom_map_name()
        units, beacons, walls = [], [], []
        for o in self.objects:
            if o.kind in ("structure", "vehicle"):
                units.append(UnitSpec(
                    o.map_id, x=o.tile_x, y=o.tile_y, player=o.player,
                    cargo=o.params.get("weapon", "mapNone"),
                    truck_cargo=o.params.get("truck_cargo"),
                    truck_amount=o.params.get("truck_amount", 1000),
                    convec_kit=o.params.get("convec_kit"),
                    rotation=int(o.params.get("rotation", 0) or 0) if o.kind == "vehicle" else 0,
                    uid=o.uid,
                    unit_name=o.unit_name,
                ))
            elif o.kind == "beacon":
                beacons.append(BeaconSpec(
                    o.map_id, x=o.tile_x, y=o.tile_y,
                    ore_type=o.params.get("ore_type", -1),
                    yield_bars=o.params.get("yield_bars", -1),
                    yield_by_difficulty=bool(o.params.get("yield_by_difficulty", False)),
                ))
            elif o.kind == "wall":
                walls.append(WallTubeSpec(o.map_id, x=o.tile_x, y=o.tile_y))
        return Mission(
            name=self.mission_name, map=self.map_name,
            lava_fields=[list(t) for t in getattr(self, "lava_fields", [])],
            type=self.mission_type, tech_tree=self.tech_tree,
            num_players=len(self.players),
            # World-/Wraparound-Karten sind 512 Tiles breit; dort gilt der
            # Engine-Offset -1/-1 statt +31/-1 (Codegen definiert MkXY um).
            # World/wraparound maps are 512 tiles wide; there the engine
            # offset is -1/-1 instead of +31/-1 (codegen redefines MkXY).
            world_map=bool(getattr(getattr(self, "map", None), "width", 0) >= 512),
            players=[PlayerSpec(**asdict(p)) for p in self.players],
            units=units, beacons=beacons, walls_tubes=walls,
            building_groups=[BuildingGroupSpec(**asdict(g)) for g in self.building_groups],
            reinforce_groups=[
                ReinforceGroupSpec(
                    name=g.name,
                    player=g.player,
                    unit_ids=list(g.unit_ids),
                    targets=[ReinforceTargetSpec(**asdict(t)) for t in g.targets],
                )
                for g in self.reinforce_groups
            ],
            fight_groups=[FightGroupSpec(**asdict(g)) for g in self.fight_groups],
            mining_groups=[MiningGroupSpec(**asdict(g)) for g in self.mining_groups],
            triggers=list(self.triggers),
            start_message=StartMessage(tr("window.default_start_message")),
            briefing=self.briefing,
            custom_code=self.custom_code,
            custom_actions=[dict(d) for d in self.custom_actions],
            campaign=self.campaign,
            campaign_mission=self.campaign_mission,
            max_tech_level=self.max_tech_level,
            start_morale=self.start_morale,
            victories=list(self.victories), defeats=list(self.defeats),
            difficulty=DifficultySetup(
                hard=self.diff_setup.hard,
                normal=self.diff_setup.normal,
                easy=self.diff_setup.easy,
            ),
            variables=list(self.variables),
        )

    def show_code(self):
        self._editor_adopt()
        if self.map is None:
            return
        try:
            code = generate_levelmain(self.build_mission())
        except Exception:
            code = traceback.format_exc()
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("window.code_dialog_title"))
        dlg.resize(760, 640)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        text.setPlainText(code)
        text.setFont(QFont("Consolas", 10))
        text.setLineWrapMode(QPlainTextEdit.NoWrap)
        text.setStyleSheet("QPlainTextEdit { background-color: #1e1e1e; color: #d4d4d4; }")
        dlg._highlighter = CppHighlighter(text.document())
        btns = QDialogButtonBox(QDialogButtonBox.Close)
        btns.rejected.connect(dlg.reject)
        btns.accepted.connect(dlg.accept)
        lay = QVBoxLayout(dlg)
        lay.addWidget(text)
        lay.addWidget(btns)
        dlg.exec()

    def _build_and_test(self):
        """"In OP2 testen": erst bauen, dann das Spiel mit der frischen DLL starten.

        Frueher startete der Knopf nur das Spiel -- mit der zuletzt gebauten
        DLL. Wer etwas geaendert und nicht vorher "Bauen" geklickt hatte, sah
        im Spiel den alten Stand und wunderte sich.

        "Test in OP2": build first, then start the game with the fresh DLL.
        The button used to start the last built DLL only."""
        self.do_build(start=True)

    def do_build(self, start: bool = False):
        self._after_build_start = bool(start)
        self._editor_adopt()
        if self.map is None:
            return
        if self.mission_folder is None or not self.mission_folder.is_dir():
            self.save_project_as()
        if self.mission_folder is None or not self.mission_folder.is_dir():
            return
        if not self._gaps_confirmed():
            return
        self._progress = QProgressDialog(tr("window.build_progress"), None, 0, 0, self)
        self._progress.setWindowTitle("Build")
        self._progress.setWindowModality(Qt.WindowModal)
        self._progress.setCancelButton(None)
        self._progress.show()
        self.statusBar().showMessage(tr("window.status_build_running"))
        # Argumente zuerst: sie vergeben ggf. den eigenen Tech-Tree-Namen, den
        # build_mission() dann exportiert. Offene Aenderungen am Forschungsbaum
        # kommen vorher ins Projekt.
        # Arguments first (own tech tree name), then the mission; unsaved tech
        # tree edits go into the project before building.
        kwargs = self._mission_write_kwargs()
        mission = self.build_mission()
        self._techtree_after_save(self.mission_folder)
        self._worker = BuildWorker(mission, self.mission_folder, kwargs)
        self._worker.ok.connect(self._build_ok)
        self._worker.err.connect(self._build_err)
        self._worker.start()

    def _gaps_confirmed(self) -> bool:
        """Vor dem Bauen: hat der Generator Luecken hinterlassen?

        Was der Codegenerator nicht umsetzen kann (Gruppe nicht angelegt,
        unbekannte Aktion, ...), wird zu einem `// TODO(editor)`-Kommentar im
        C++ -- die DLL baut trotzdem, und im Spiel passiert an der Stelle
        einfach nichts. Deshalb hier anhalten und die Stellen zeigen; bauen
        nur, wenn man das ausdruecklich will.

        Before building: stop if the generator left gaps (`// TODO(editor)`),
        show them, and build only on explicit request.
        """
        try:
            cpp = generate_levelmain(self.build_mission())
        except Exception:
            return True        # der Build selbst meldet den Fehler ausfuehrlich
        gaps = [z.strip() for z in cpp.splitlines() if "TODO(editor)" in z]
        if not gaps:
            return True
        item_list = "\n".join(f"- {z[:140]}" for z in gaps[:15])
        if len(gaps) > 15:
            item_list += "\n- ..."
        box = QMessageBox(QMessageBox.Warning, tr("window.build_gaps_title"),
                          tr("window.build_gaps_text", n=len(gaps), item_list=item_list),
                          parent=self)
        anyway = box.addButton(tr("window.build_gaps_anyway"), QMessageBox.DestructiveRole)
        request_cancel = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(request_cancel)
        box.exec()
        return box.clickedButton() is anyway

    def _build_ok(self, dll):
        self._progress.close()
        targets = []
        for folder in (Path(self.output_dir), CONTENT_ROOT):
            t = folder / self.dll_name
            if t not in targets:
                targets.append(t)
        try:
            pairs = self._build_copy_pairs(dll, targets)
        except Exception as e:
            QMessageBox.warning(self, tr("window.copy_failed_title"),
                                tr("window.copy_failed_text", target=targets[0], e=e))
            self.statusBar().showMessage(tr("window.status_copy_failed", e=e))
            return
        if not self._copy_build_files(pairs):
            return
        dests = "\n".join(str(t) for t in targets)
        self.statusBar().showMessage(tr("window.status_build_ok", target=targets[0]))
        if getattr(self, "_after_build_start", False):
            self._after_build_start = False
            self._launch_op2()
            return
        text = tr("window.build_success_text", n=len(self.objects), target=dests)
        if self._op2launcher_path().exists():
            box = QMessageBox(QMessageBox.Information, tr("window.build_success_title"), text, parent=self)
            launch_btn = box.addButton(tr("window.launch_op2"), QMessageBox.AcceptRole)
            box.addButton(QMessageBox.Close)
            box.exec()
            if box.clickedButton() is launch_btn:
                self._launch_op2()
        else:
            QMessageBox.information(self, tr("window.build_success_title"), text)

    def _build_copy_pairs(self, dll, targets) -> list:
        """Alle (Quelle, Ziel)-Paare nach dem Bauen: Missions-DLL, Karte,
        op2ki.dll und eigene Tech-Datei neben jede DLL-Kopie. Schreibt eine
        bearbeitete, noch ungespeicherte Karte vorher ins Projekt.

        All (source, target) pairs after a build: mission DLL, map, op2ki.dll
        and own tech file next to every DLL copy. An edited, unsaved map goes
        into the project first."""
        pairs = []
        for t in targets:
            t.parent.mkdir(parents=True, exist_ok=True)
            pairs.append((Path(dll), t))
        # Karte neben die DLL (editor#31): das Spiel sucht sie zuerst im
        # Ordner der DLL. Eine bearbeitete, noch ungespeicherte Karte
        # kommt vorher ins Projekt, sonst liefe die Mission mit der alten.
        # The map next to the DLL: the game looks beside the DLL first.
        # An edited, unsaved map goes into the project first.
        folder = Path(self.mission_folder)
        edited = self.terrain_map_bytes()
        if edited is not None and self.map_name:
            (folder / self.map_name).write_bytes(edited)
        game_map = self.res._index.get((self.map_name or "").lower())
        pairs += mission_project.map_copies_beside_dll(
            folder, self.map_name, game_map, [t.parent for t in targets])
        # op2-ki (eigenes Projekt): ihre DLL neben die Mission, sonst
        # bleiben die KI-Spieler im Spiel ohne Steuerung.
        # op2-ki (separate project): its DLL next to the mission,
        # otherwise the AI players have no control in the game.
        op2ki_dll = getattr(self._worker, "op2ki_dll", None)
        if op2ki_dll:
            pairs += [(Path(op2ki_dll), t.parent / "op2ki.dll") for t in targets]
        # Eigene Tech-Datei der Mission (Forschungsbaum-Editor) neben die
        # DLL, damit das Spiel den TechtreeName dort findet. Originale aus
        # OPU/base/techs bleiben, wo sie sind.
        # The mission's own tech file next to the DLL; originals stay put.
        tech = self._techtree_file()
        if tech is not None and tech.parent.resolve() != TECHS_DIR.resolve():
            for t in targets:
                if tech.parent.resolve() != t.parent.resolve():
                    pairs.append((tech, t.parent / tech.name))
        return pairs

    def _copy_build_files(self, pairs) -> bool:
        """Kopiert nur, was sich geaendert hat, und erst, wenn kein Ziel
        gesperrt ist (editor#62): ein laufendes Outpost 2 haelt Missions-DLL
        und op2ki.dll offen, unter Windows scheitert dann das Kopieren mit
        "Permission denied". Dann kommt eine Meldung mit "Erneut versuchen"
        statt eines halb kopierten Stands. False = abgebrochen/gescheitert.

        Copies only what changed, and only once no target is locked
        (editor#62): a running Outpost 2 keeps the mission DLL and op2ki.dll
        open. Then a message with "Retry" instead of a half-copied state.
        False = cancelled/failed."""
        while True:
            todo = mission_project.pending_copies(pairs)
            locked = mission_project.locked_targets(todo)
            if not locked:
                try:
                    for src, t in todo:
                        shutil.copy2(src, t)
                    return True
                except PermissionError as e:
                    # Zwischen Pruefen und Kopieren gesperrt worden.
                    # Got locked between check and copy.
                    locked = [Path(e.filename or t)]
                except Exception as e:
                    QMessageBox.warning(self, tr("window.copy_failed_title"),
                                        tr("window.copy_failed_text", target=t, e=e))
                    self.statusBar().showMessage(tr("window.status_copy_failed", e=e))
                    return False
            if not self._ask_copy_retry(locked):
                self.statusBar().showMessage(tr("window.status_copy_locked"))
                return False

    def _ask_copy_retry(self, locked) -> bool:
        """Meldung fuer gesperrte Zieldateien; True = erneut versuchen.
        Message for locked target files; True = retry."""
        files = "\n".join(str(p) for p in locked[:8])
        key = ("window.copy_locked_text_running" if mission_project.outpost2_running()
               else "window.copy_locked_text")
        box = QMessageBox(QMessageBox.Warning, tr("window.copy_locked_title"),
                          tr(key, files=files), parent=self)
        retry = box.addButton(tr("window.copy_locked_retry"), QMessageBox.AcceptRole)
        cancel = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(retry)
        box.setEscapeButton(cancel)
        box.exec()
        return box.clickedButton() is retry

    def _build_err(self, msg):
        self._after_build_start = False
        self._progress.close()
        self.statusBar().showMessage(tr("window.status_build_failed"))
        QMessageBox.critical(self, tr("window.build_failed_title"), msg)

    def _op2launcher_path(self) -> Path:
        return CONTENT_ROOT / "op2launcher.exe"

    def _launch_op2(self):
        self._editor_adopt()
        launcher = self._op2launcher_path()
        if not launcher.exists():
            QMessageBox.warning(self, tr("window.launcher_missing_title"),
                                tr("window.launcher_missing_text", path=launcher))
            return
        try:
            cmd = [str(launcher), self.dll_name]
            if sys.platform != "win32":
                # Linux: ueber Wine starten. OP2_WINE kann auf einen Wrapper zeigen
                # (Prefix, DLL-Overrides fuer den OPU-Lader, virtueller Desktop).
                # Linux: run via Wine. OP2_WINE may point to a wrapper script
                # (prefix, DLL overrides for the OPU loader, virtual desktop).
                cmd.insert(0, os.environ.get("OP2_WINE", "wine"))
            subprocess.Popen(cmd, cwd=str(CONTENT_ROOT))
            self.statusBar().showMessage(tr("window.status_launching_op2", dll=self.dll_name))
        except Exception as e:
            QMessageBox.critical(self, tr("window.launcher_failed_title"),
                                 tr("window.launcher_failed_text", e=e))
