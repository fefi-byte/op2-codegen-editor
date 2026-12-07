from __future__ import annotations

import sys

from .common import *
from . import mission_project
from .placed_object import PlacedObject


class _ProjectMixin:
    def _maybe_reopen_last_mission(self):
        """Bietet beim Start an, die zuletzt geoeffnete Mission wieder zu laden."""
        try:
            last = appconfig.last_mission()
        except Exception:
            last = ""
        if not last:
            return
        folder = Path(last)
        if not mission_project.is_mission_folder(folder):
            try:
                appconfig.set_last_mission("")
            except Exception as e:
                print(f"config.ini: last_mission nicht geleert ({e})", file=sys.stderr)
            return
        title = tr("window.dlg_open_mission")
        text = tr("window.reopen_last_text", name=folder.name)
        if QMessageBox.question(self, title, text) != QMessageBox.Yes:
            return
        proj = folder / "mission.op2proj"
        if proj.is_file():
            self.open_project(preset_path=str(proj))

    def _migrate_wave_fight_groups(self):
        """Alte Speicherstaende (vor FightGroups als eigenem Gruppentyp) hatten
        bei sendAttackWave ein Freitextfeld `group_var_name`, das spontan eine
        FightGroup erzeugte. Fuer jeden solchen Namen ohne passenden
        FightGroupSpec-Eintrag legen wir jetzt automatisch einen an, damit die
        Mission unveraendert weiterfunktioniert.

        Old saves (before FightGroups became their own group type) had a
        free-text `group_var_name` field on sendAttackWave that spontaneously
        created a FightGroup. For every such name without a matching
        FightGroupSpec entry, auto-create one now so the mission keeps working.
        """
        existing = {g.name for g in self.fight_groups}
        added = {}

        def walk(actions):
            for a in (actions or []):
                if a.kind == "sendAttackWave":
                    name = (getattr(a, "group_var_name", "") or "").strip()
                    if name and name not in existing and name not in added:
                        added[name] = FightGroupSpec(
                            name=name,
                            player=int(getattr(a, "player", 0)),
                            idle_x=int(getattr(a, "idle_x", 0)),
                            idle_y=int(getattr(a, "idle_y", 0)),
                            idle_width=max(1, int(getattr(a, "idle_x2", 0)) - int(getattr(a, "idle_x", 0)) + 1),
                            idle_height=max(1, int(getattr(a, "idle_y2", 0)) - int(getattr(a, "idle_y", 0)) + 1),
                        )
                walk(getattr(a, "then_actions", None))
                walk(getattr(a, "else_actions", None))
                walk(getattr(a, "easy_actions", None))
                walk(getattr(a, "normal_actions", None))
                walk(getattr(a, "hard_actions", None))

        for t in self.triggers:
            walk(t.actions)
        if added:
            self.fight_groups.extend(added.values())

    def _migrate_start_mining_groups(self):
        """Alte Speicherstaende (vor MiningGroups als eigenem Gruppentyp)
        hatten bei startMining kein `group_name` -- die Gruppe wurde spontan
        und anonym im Codegen erzeugt, mit hartkodiertem Abladebereich
        (Smelter ±4/±3). Fuer jede solche Aktion legen wir jetzt automatisch
        eine MiningGroupSpec an, mit EXAKT demselben Bereich (Breite 8, Hoehe
        6 -- (x2+4)-(x2-4) bzw. (y2+3)-(y2-3)), damit generierter Code fuer
        unveraenderte Altmissionen gleich bleibt.

        Old saves (before MiningGroups became their own group type) had no
        `group_name` on startMining -- the group was spontaneously and
        anonymously created in codegen, with a hardcoded unload area
        (smelter ±4/±3). For every such action we now auto-create a
        MiningGroupSpec with the EXACT same area (width 8, height 6 --
        (x2+4)-(x2-4) resp. (y2+3)-(y2-3)), so generated code for unchanged
        old missions stays identical.
        """
        existing = {g.name for g in self.mining_groups}
        added = {}
        counter = len(self.mining_groups)

        def walk(actions):
            nonlocal counter
            for a in (actions or []):
                if a.kind == "startMining" and not (getattr(a, "group_name", "") or "").strip():
                    counter += 1
                    name = f"MiningGroup{counter}"
                    while name in existing or name in added:
                        counter += 1
                        name = f"MiningGroup{counter}"
                    added[name] = MiningGroupSpec(
                        name=name,
                        player=int(getattr(a, "player", 0)),
                        idle_x=int(getattr(a, "x2", 0)) - 4,
                        idle_y=int(getattr(a, "y2", 0)) - 3,
                        idle_width=8,
                        idle_height=6,
                    )
                    a.group_name = name
                walk(getattr(a, "then_actions", None))
                walk(getattr(a, "else_actions", None))
                walk(getattr(a, "easy_actions", None))
                walk(getattr(a, "normal_actions", None))
                walk(getattr(a, "hard_actions", None))

        for t in self.triggers:
            walk(t.actions)
        if added:
            self.mining_groups.extend(added.values())

    def _missions_dir(self) -> Path:
        """Vorgabe fuer Speichern unter/Oeffnen: <Spiel>/OPU/base/maps, sonst
        missions/ im Editor (editor#31). Default for save as/open."""
        return mission_project.default_projects_dir(OP2_DIR, ROOT / "missions")

    def _new_object_uid(self) -> str:
        while True:
            uid = f"obj{self._next_object_id}"
            self._next_object_id += 1
            if all(o.uid != uid for o in self.objects):
                return uid

    def _collect_project_data(self) -> dict:
        """Sammelt alle Mission-Daten in ein JSON-serialisierbares Dict."""
        return {
            "mission_name": self.mission_name,
            "mission_type": int(self.mission_type),
            "tech_tree": self.tech_tree,
            "briefing": self.briefing,
            "custom_code": self.custom_code,
            "custom_actions": self.custom_actions,
            "campaign": self.campaign,
            "campaign_mission": self.campaign_mission,
            "max_tech_level": self.max_tech_level,
            "start_morale": self.start_morale,
            "difficulty": asdict(self.diff_setup),
            "variables": [asdict(v) for v in self.variables],
            "map": self.map_name,
            # Kartenname selbst gewaehlt ("Karte speichern unter", editor#32):
            # dann nicht mehr automatisch auf <Projekt>.map umstellen.
            # Map name chosen by the user: keep it.
            "map_name_chosen": bool(getattr(self, "_map_name_pinned", False)),
            # Erzeugte Karten reproduzierbar halten: Seed und Regler mitschreiben.
            # Keep generated maps reproducible: store seed and sliders.
            "mapgen": getattr(self, "mapgen_params", None),
            "spawn_points": getattr(self, "spawn_points", []),
            "volcano_points": getattr(self, "volcano_points", []),
            "lava_fields": getattr(self, "lava_fields", []),
            # Ressourcen-Einstellungen (editor#51). Resource settings.
            "ressourcen": getattr(self, "resource_settings_project", None),
            "players": [asdict(p) for p in self.players],
            "objects": [o.to_dict() for o in self.objects],
            "building_groups": [asdict(g) for g in self.building_groups],
            "reinforce_groups": [asdict(g) for g in self.reinforce_groups],
            "fight_groups": [asdict(g) for g in self.fight_groups],
            "mining_groups": [asdict(g) for g in self.mining_groups],
            "triggers": [asdict(t) for t in self.triggers],
            "victories": [asdict(c) for c in self.victories],
            "defeats": [asdict(c) for c in self.defeats],
            "node_positions": self.node_positions,
        }

    def _custom_map_name(self) -> str:
        """Dateiname fuer eine im Editor bearbeitete Karte.

        Bewusst ein eigener Name -- die Originalkarte im Spielordner bleibt
        unangetastet, und die Mission laedt genau ihre eigene Fassung.

        File name for a map edited in the editor -- deliberately its own name
        so the original in the game folder stays untouched."""
        stem = mission_project._slugify(self.mission_name) or "mission"
        return f"{stem}.map"[:60]

    def _ensure_custom_map_name(self):
        """Bearbeitete Karte auf einen eigenen Dateinamen umstellen.

        Switch an edited map to its own file name."""
        if getattr(self, "_map_name_pinned", False):
            return          # Name per "Karte speichern unter" gewaehlt (editor#32)
        if getattr(self, "map_edited", False) and self.map_name != self._custom_map_name():
            self.map_name = self._custom_map_name()

    # ------------------------------------------------------------------
    # Karte oeffnen/speichern ueber das Menue Datei (editor#32).
    # Open/save the map via the File menu.

    def _is_game_map(self, name: str) -> bool:
        """Karte des Spiels (nicht eines Editor-Projekts)? Projekte liegen seit
        editor#31 ebenfalls unter OPU/base/maps und stehen deshalb im Index.

        A map of the game, not of an editor project."""
        found = self.res._index.get((name or "").lower())
        return found is not None and not mission_project.is_mission_folder(Path(found).parent)

    def _map_save_name(self) -> str:
        """Dateiname fuer "Karte speichern": eine Karte des Spiels oder eine
        bearbeitete Karte bekommt den Projektnamen (<Projekt>.map), ausser der
        Nutzer hat selbst einen Namen gewaehlt.

        File name for saving the map: <project>.map unless the user chose one."""
        if getattr(self, "_map_name_pinned", False) and self.map_name:
            return self.map_name
        if (not self.map_name or self._is_game_map(self.map_name)
                or getattr(self, "map_edited", False)):
            return self._custom_map_name()
        return self.map_name

    def _write_map_file(self, target: Path) -> bool:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(self.map.to_bytes())
        except Exception as e:
            QMessageBox.critical(self, tr("window.save_failed_title"), str(e))
            return False
        self.map_name = target.name
        self._map_file = target
        self.map_edited = False
        self._title_update()
        self.statusBar().showMessage(tr("window.status_map_saved", path=str(target)))
        return True

    def save_map(self) -> bool:
        """Karte speichern: in den Projektordner (bzw. an die per "speichern
        unter" gewaehlte Stelle); ohne Projektordner wie "speichern unter".

        Save the map into the project folder (or where "save as" put it)."""
        self._editor_adopt()
        if self.map is None:
            return False
        own = getattr(self, "_map_file", None)
        if getattr(self, "_map_name_pinned", False) and own is not None:
            return self._write_map_file(Path(own))
        folder = self.mission_folder
        if not (folder and Path(folder).is_dir()):
            return self.save_map_as()
        return self._write_map_file(Path(folder) / self._map_save_name())

    def save_map_as(self) -> bool:
        """Karte unter frei gewaehltem Namen speichern; Vorgabe
        <Projektname>.map im Projektordner (editor#31: OPU/base/maps/<Projekt>).

        Save the map under a chosen name; default <project>.map in the project
        folder."""
        self._editor_adopt()
        if self.map is None:
            return False
        folder = self.mission_folder
        if folder and Path(folder).is_dir():
            start = Path(folder)
        else:
            start = self._missions_dir()
            sub = start / (mission_project._slugify(self.mission_name) or "mission")
            if sub.is_dir():
                start = sub
        path, _ = QFileDialog.getSaveFileName(
            self, tr("window.dlg_save_map"), str(start / self._map_save_name()),
            f"{tr('window.filter_map')} (*.map);;{tr('window.filter_all')} (*.*)")
        if not path:
            return False
        target = Path(path)
        if target.suffix.lower() != ".map":
            target = target.with_name(target.name + ".map")
        game = self.res._index.get(target.name.lower())
        if (game is not None and self._is_game_map(target.name)
                and Path(game).resolve() == target.resolve()):
            # Die Karte des Spiels nie ueberschreiben. Never overwrite a stock map.
            QMessageBox.warning(self, tr("window.dlg_save_map"),
                                tr("window.dlg_save_map_game", path=str(target)))
            return False
        if not self._write_map_file(target):
            return False
        self._map_name_pinned = True
        return True

    def _map_replace_ok(self) -> bool:
        """Vor dem Laden einer anderen Karte: ungesicherte Kartenaenderungen
        und platzierte Objekte gehen verloren -- nachfragen.

        Ask before replacing an edited map or one with placed objects."""
        if not (getattr(self, "map_edited", False) or self.objects):
            return True
        return QMessageBox.question(
            self, tr("window.dlg_open_map"), tr("window.open_map_discard")) == QMessageBox.Yes

    def open_map(self):
        """Karte oeffnen: eine Karte des Spiels aus der Liste oder eine
        .map-Datei. Die Mission verwendet danach diese Karte.

        Open a map: a game map from the list or a .map file."""
        self._editor_adopt()
        if not self._map_replace_ok():
            return
        from PySide6.QtWidgets import QInputDialog
        file_entry = tr("window.open_map_file_entry")
        names = [file_entry] + list(self.res.names())
        current = names.index(self.map_name) if self.map_name in names else 0
        item, ok = QInputDialog.getItem(
            self, tr("window.dlg_open_map"), tr("window.dlg_open_map_label"),
            names, current, False)
        if not ok or not item:
            return
        path = None
        if item == file_entry:
            folder = self.mission_folder
            start = Path(folder) if folder and Path(folder).is_dir() else self._missions_dir()
            chosen, _ = QFileDialog.getOpenFileName(
                self, tr("window.dlg_open_map"), str(start),
                f"{tr('window.filter_map')} (*.map);;{tr('window.filter_all')} (*.*)")
            if not chosen:
                return
            path = Path(chosen)
            item = path.name
        before = self.map
        self.load_map(item, path=path)
        if self.map is before:
            return                       # Laden fehlgeschlagen (Meldung kam schon)
        # Seed, Startplaetze und Vulkane gehoerten zur alten (erzeugten) Karte.
        # Seed, spawns and volcanoes belonged to the old generated map.
        self.mapgen_params = None
        self.spawn_points = []
        self.volcano_points = []
        self._clear_undo()
        self._title_update()

    def _techtree_prepare(self) -> Path | None:
        """Der Mission einen eigenen Forschungsbaum geben und die Quelle dafuer
        liefern. Steht noch ein Baum des Spiels drin (MULTITEK.TXT ...), bekommt
        die Mission einen eigenen Dateinamen; die Quelle ist dann das Original.
        Muss VOR build_mission() laufen, sonst exportiert die DLL den alten Namen.

        Give the mission its own tech tree file name and return the file to
        copy it from. Must run before build_mission()."""
        source_name = self._techtree_file()
        if (self.tech_tree or "MULTITEK.TXT").strip().lower() in mission_project.STOCK_TECHTREES:
            self.tech_tree = mission_project.project_techtree_name(self.mission_name)
        elif source_name is None:
            source_name = TECHS_DIR / "multitek.txt"      # eigener Name, Datei fehlt: Grundbaum
        return source_name

    def _techtree_after_save(self, folder: Path) -> None:
        """Den offenen Forschungsbaum in den Projektordner schreiben (geaendert
        oder noch auf eine andere Datei zeigend). Write the open tech tree into
        the project folder."""
        side = self._techtree_side
        if side is None:
            return
        target_ = Path(folder) / self.tech_tree
        file_path = side.tf.path
        if side.tf.changed() or file_path is None or Path(file_path).resolve() != target_.resolve():
            side.write_to(target_)

    def techtree_project_save(self) -> bool:
        """"Speichern" im Modus Tech Tree: das ganze Projekt speichern.
        Save from Tech Tree mode: saves the whole project."""
        self.save_project()
        return bool(self.mission_folder and Path(self.mission_folder).is_dir()
                    and not (self._techtree_side and self._techtree_side.tf.changed()))

    def _mission_write_kwargs(self) -> dict:
        """Argumente fuer mission_project.write_mission_folder() (ohne LevelMain)."""
        techtree_src = self._techtree_prepare()
        self._ensure_custom_map_name()
        map_source = None
        if self.map_name:
            own = getattr(self, "_map_file", None)
            if own is not None and Path(own).name == self.map_name and Path(own).is_file():
                map_source = Path(own)       # per Menue geoeffnet/gespeichert (editor#32)
            else:
                map_source = self.res._index.get(self.map_name.lower())
            if map_source is None:
                # Eigene (bearbeitete) Karte: liegt nicht im Spielordner,
                # sondern beim bisherigen Missionsordner -- wichtig fuer
                # "Speichern unter".
                # Custom (edited) map: not in the game folder but next to the
                # previous mission -- matters for "save as".
                for folder in (self.mission_folder, self._map_search_folder):
                    if folder and (Path(folder) / self.map_name).is_file():
                        map_source = Path(folder) / self.map_name
                        break
        return dict(
            mission_name=self.mission_name,
            map_name=self.map_name,
            project_data=self._collect_project_data(),
            map_source=Path(map_source) if map_source else None,
            techtree_source=techtree_src,
            techtree_name=self.tech_tree,
            dll_basename=mission_project.default_dll_basename(self.dll_name),
            briefing=self.briefing,
        )

    def _save_to_folder(self, folder: Path) -> bool:
        """Schreibt die Mission als self-contained Ordner. Gibt True bei Erfolg zurueck."""
        try:
            # Erst die Argumente (vergibt ggf. den eigenen Tech-Tree-Namen),
            # dann der Code, der diesen Namen exportiert.
            # Arguments first (may assign the own tech tree name), then the code.
            kwargs = self._mission_write_kwargs()
            cpp = generate_levelmain(self.build_mission())
            mission_project.write_mission_folder(folder, level_main_cpp=cpp, **kwargs)
            self._techtree_after_save(folder)
            # Bearbeitete Karte NACH write_mission_folder schreiben -- dort
            # wuerde sonst die (nicht gefundene) Originalkarte kopiert.
            # Write the edited map AFTER write_mission_folder -- otherwise the
            # original copy step would overwrite it.
            edited = self.terrain_map_bytes()
            if edited is not None:
                (folder / self.map_name).write_bytes(edited)
        except Exception as e:
            QMessageBox.critical(self, tr("window.save_failed_title"), str(e))
            return False
        self.mission_folder = folder
        self.setWindowTitle(f"OP2MissionBuilder — {self.mission_name}  [{folder.name}]")
        try:
            appconfig.set_last_mission(str(folder))
        except Exception as e:          # nur Komfort: zuletzt geoeffnet
            print(f"config.ini: last_mission nicht gespeichert ({e})", file=sys.stderr)
        self.statusBar().showMessage(
            tr("window.status_saved", path=str(folder), n=len(self.objects))
        )
        return True

    def save_project(self):
        """Speichert in den bekannten Mission-Ordner; sonst fragt nach einem neuen."""
        self._editor_adopt()
        if self.mission_folder and self.mission_folder.is_dir():
            self._save_to_folder(self.mission_folder)
            return
        self.save_project_as()

    def save_project_as(self):
        """Fragt nach einem Mission-Namen und schreibt die Mission self-contained."""
        self._editor_adopt()
        from PySide6.QtWidgets import QInputDialog
        default_name = mission_project._slugify(self.mission_name)
        projects_dir = self._missions_dir()
        name, ok = QInputDialog.getText(
            self, tr("window.dlg_save_mission"),
            tr("window.dlg_save_mission_label", path=str(projects_dir)),
            text=default_name,
        )
        if not ok or not name.strip():
            return
        slug = mission_project._slugify(name.strip())
        folder = projects_dir / slug
        if not mission_project.folder_free_for_project(folder):
            # Fremder Ordner (z. B. eine OPU-Karte wie AxensHome): nichts
            # hineinschreiben. A foreign folder: write nothing into it.
            QMessageBox.warning(self, tr("window.dlg_save_mission"),
                                tr("window.dlg_save_mission_foreign", path=str(folder)))
            return
        if folder.is_dir() and any(folder.iterdir()):
            if QMessageBox.question(
                self, tr("window.dlg_save_mission"),
                f"'{folder.name}' existiert bereits. Inhalt ueberschreiben?",
            ) != QMessageBox.Yes:
                return
        self._save_to_folder(folder)

    def open_project(self, preset_path: str | None = None):
        if preset_path:
            path = preset_path
        else:
            path, _ = QFileDialog.getOpenFileName(
                self, tr("window.dlg_open_mission"), str(self._missions_dir()),
                f"OP2 Mission (*.op2proj);;JSON (*.json);;{tr('window.filter_all')} (*.*)")
            if not path:
                return
        # Ungespeicherter Forschungsbaum gehoert zum bisherigen Projekt.
        # An unsaved tech tree belongs to the current project.
        if self._techtree_side is not None and not self._techtree_side.ask_discard():
            return
        proj_path = mission_project.find_op2proj(Path(path))
        if proj_path is None:
            QMessageBox.critical(self, tr("window.open_failed_title"), "mission.op2proj nicht gefunden")
            return
        path = str(proj_path)
        # Der Missionsordner ist die erste Kartenquelle -- eine im Editor
        # bearbeitete Karte liegt dort und nicht im Spielordner.
        # The mission folder is the first place to look for the map -- a map
        # edited in the editor lives there, not in the game folder.
        self._map_search_folder = proj_path.parent
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception as e:
            QMessageBox.critical(self, tr("window.open_failed_title"), str(e))
            return
        # Was beim Laden nicht gelesen werden kann, wurde frueher still
        # uebersprungen -- und beim naechsten Speichern endgueltig geloescht.
        # Jetzt gesammelt und am Ende gemeldet.
        # Entries that fail to load used to be skipped silently and were then
        # lost for good on the next save; now they are collected and reported.
        self._editor_close()
        error: list[tuple[str, Exception]] = []
        self.mission_name = data.get("mission_name", "Editor Mission")
        self.mission_type = MissionType(data.get("mission_type", int(MissionType.Colony)))
        self.tech_tree = data.get("tech_tree", "MULTITEK.TXT")
        self.briefing = data.get("briefing", "")
        self.custom_code = data.get("custom_code", "")
        self.custom_actions = [dict(d) for d in data.get("custom_actions", [])
                               if isinstance(d, dict)]
        self.campaign = data.get("campaign", "")
        self.campaign_mission = int(data.get("campaign_mission", 1) or 1)
        self.max_tech_level = int(data.get("max_tech_level", 12) or 12)
        # Fehlt der Schluessel (Projekte vor editor#61), gilt "aus": der
        # fruehere feste ForceMoraleGood-Zwang wird bewusst NICHT weitergefuehrt.
        # Missing key (projects before editor#61) means "off": the former
        # fixed ForceMoraleGood is deliberately NOT carried over.
        self.start_morale = str(data.get("start_morale", "") or "")
        if "difficulty" in data:
            try:
                self.diff_setup = DifficultySetup(**data["difficulty"])
            except Exception as e:
                error.append(("Schwierigkeit", e))
                self.diff_setup = DifficultySetup()
        if "variables" in data:
            self.variables = []
            for vd in data["variables"]:
                try:
                    self.variables.append(VariableDef(**vd))
                except Exception as e:
                    error.append((f"Variable {vd.get('name', '?')}", e))
        self.node_positions.clear()
        self.node_positions.update(data.get("node_positions", {}))
        if "players" in data and data["players"]:
            self.players = []
            for d in data["players"]:
                d = dict(d)
                d["colony"] = Colony(d.get("colony", 0))
                self.players.append(PlayerSpec(**d))
            self._refresh_player_range()
        if "victories" in data:
            self.victories = [Condition(**d) for d in data["victories"]]
        if "defeats" in data:
            self.defeats = [Condition(**d) for d in data["defeats"]]
        if "triggers" in data:
            self.triggers = []
            for td in data["triggers"]:
                try:
                    self.triggers.append(trigger_from_dict(td))
                except Exception as e:
                    error.append((f"Trigger {td.get('name', '?')}", e))
                    continue
        self.setWindowTitle(f"OP2MissionBuilder — {self.mission_name}")
        self.mapgen_params = data.get("mapgen") or None
        self.spawn_points = [list(p) for p in data.get("spawn_points", [])]
        self.volcano_points = [list(p) for p in data.get("volcano_points", [])]
        self.lava_fields = [list(p) for p in data.get("lava_fields", [])]
        self.resource_settings_project = data.get("ressourcen") or None
        self.load_map(data.get("map", self.map_name))
        self._map_name_pinned = bool(data.get("map_name_chosen", False))
        self._draw_spawn_points()
        self._draw_volcano_points()
        self._draw_lava_fields()
        self._clear_undo()
        used_uids = {d.get("uid") for d in data.get("objects", []) if d.get("uid")}
        for od in data.get("objects", []):
            try:
                obj = PlacedObject.from_dict(od)
            except Exception as e:
                error.append((f"Objekt {od.get('name') or od.get('kind', '?')}", e))
                continue
            if not obj.uid:
                while True:
                    obj.uid = self._new_object_uid()
                    if obj.uid not in used_uids:
                        used_uids.add(obj.uid)
                        break
            self._draw(obj)
            self.objects.append(obj)
        self.building_groups = []
        for gd in data.get("building_groups", []):
            try:
                self.building_groups.append(BuildingGroupSpec(**gd))
            except Exception as e:
                error.append((f"BuildingGroup {gd.get('name', '?')}", e))
                continue
        self.reinforce_groups = []
        for gd in data.get("reinforce_groups", []):
            try:
                gd = dict(gd)
                targets = [
                    ReinforceTargetSpec(**target)
                    for target in gd.pop("targets", [])
                ]
                self.reinforce_groups.append(ReinforceGroupSpec(targets=targets, **gd))
            except Exception as e:
                error.append((f"ReinforceGroup {gd.get('name', '?')}", e))
                continue
        self.fight_groups = []
        for gd in data.get("fight_groups", []):
            try:
                self.fight_groups.append(FightGroupSpec(**gd))
            except Exception as e:
                error.append((f"FightGroup {gd.get('name', '?')}", e))
                continue
        self.mining_groups = []
        for gd in data.get("mining_groups", []):
            try:
                self.mining_groups.append(MiningGroupSpec(**gd))
            except Exception as e:
                error.append((f"MiningGroup {gd.get('name', '?')}", e))
                continue
        self._migrate_wave_fight_groups()
        self._migrate_start_mining_groups()
        parent = Path(path).parent
        if mission_project.is_mission_folder(parent):
            self.mission_folder = parent
            self.setWindowTitle(f"OP2MissionBuilder — {self.mission_name}  [{parent.name}]")
            try:
                appconfig.set_last_mission(str(parent))
            except Exception as e:      # nur Komfort: zuletzt geoeffnet
                print(f"config.ini: last_mission nicht gespeichert ({e})", file=sys.stderr)
        else:
            self.mission_folder = None
        self.trigger_panel.load()
        self.groups_panel.load()
        self.conditions_panel.load()
        if self._techtree_side is not None:
            tree_view = self._techtree_file()
            if tree_view is not None:
                self._techtree_side.open_path(tree_view)
        self._redraw_planned_actions()
        self._refresh_overview()
        self.statusBar().showMessage(
            tr("window.status_loaded", path=path, n=len(self.objects),
               g=len(self.building_groups) + len(self.reinforce_groups) + len(self.fight_groups)
               + len(self.mining_groups)))
        if getattr(self, "map_clip_fixed", False):
            # Hinweis aus load_map nicht ueberschreiben (editor#29).
            # Keep load_map's hint visible (editor#29).
            self.statusBar().showMessage(self.statusBar().currentMessage() + " "
                                         + tr("window.status_clip_fixed_hint"))
        if error:
            for was, e in error:
                print(f"Laden: {was} uebersprungen: {type(e).__name__}: {e}",
                      file=sys.stderr)
            item_list = "\n".join(f"- {was}: {e}" for was, e in error[:12])
            if len(error) > 12:
                item_list += "\n- ..."
            QMessageBox.warning(self, tr("window.load_skipped_title"),
                                tr("window.load_skipped_text", n=len(error),
                                   item_list=item_list))
