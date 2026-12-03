"""Neues Layout: Missionsgliederung links, Bearbeiten links, Karte als Werkzeug.

- Links steht die Gliederung (`MissionOutline`). Ein Klick zeigt das Element
  auf der Karte, ein Doppelklick oeffnet es links zum Bearbeiten -- mit
  "Bestaetigen" und "Abbrechen". Abbrechen stellt den Stand vom Oeffnen
  wieder her.
- Oben schaltet "Mission | Map Editor" zwischen Missionsarbeit und Gelaende.
- Auf der Karte waehlt ein Klick ein Objekt, eine Gruppe oder einen
  Trigger-Ort aus; ein Doppelklick bearbeitet es. Den Bereich einer
  Baugruppe verschiebt man durch Ziehen, an den Ecken zieht man ihn auf.

New layout: outline on the left, editing on the left with confirm/cancel,
mode switch Mission | Map Editor, and the map as the main tool (click
selects, double-click edits, drag moves or resizes a group area).
"""
from __future__ import annotations

import copy
import time

from .common import *
from PySide6.QtWidgets import QButtonGroup, QSizePolicy, QStackedWidget
from .panels.mission_outline import MissionOutline
from .style import apply_role

_SELECTION = QColor(137, 180, 250)       # blau / blue
_TRIGGER = QColor(243, 139, 168)       # rosa / pink

_LISTS = ("building_groups", "reinforce_groups", "fight_groups",
           "mining_groups", "triggers", "victories", "defeats")


def area_fields(g):
    """Attributnamen (x, y, breite, hoehe) des Kartenbereichs einer Gruppe.

    Baugruppen haben rect_*, Kampf- und Mining-Gruppen idle_*,
    Verstaerkungsgruppen keinen Bereich (None)."""
    if g is None:
        return None
    if hasattr(g, "rect_x"):
        return ("rect_x", "rect_y", "rect_width", "rect_height")
    if hasattr(g, "idle_x"):
        return ("idle_x", "idle_y", "idle_width", "idle_height")
    return None


class _MissionMixin:
    # ------------------------------------------------------------------
    # Aufbau / construction

    def _build_left_side(self, dock):
        """Die linke Seite: Gliederung (Seite 0) und Bearbeiten (Seite 1)."""
        self.outline = MissionOutline(self)
        self.outline.selected.connect(self._selection_from_list)
        self.outline.edit_item.connect(self._edit_open)
        self.outline.new_value.connect(self._new_create)
        self.outline.ctx.connect(self._outline_menu)
        self._trigger_storage = None

        editor = QWidget()
        ev = QVBoxLayout(editor)
        ev.setContentsMargins(0, 0, 0, 0)
        ev.setSpacing(0)
        head_ = QWidget()
        kl = QHBoxLayout(head_)
        kl.setContentsMargins(10, 8, 10, 8)
        self._editor_path = QLabel("")
        self._editor_path.setProperty("secondary", "true")
        kl.addWidget(self._editor_path, 1)
        ev.addWidget(head_)
        ev.addWidget(self._sidebar_tabs, 1)
        self._editor_fuss = QWidget()
        fl = QHBoxLayout(self._editor_fuss)
        fl.setContentsMargins(10, 8, 10, 10)
        self._btn_delete = QPushButton(tr("outline.delete"))
        self._btn_delete.setFlat(True)
        self._btn_delete.clicked.connect(self._edit_delete)
        self._btn_cancel = QPushButton(tr("outline.cancel"))
        self._btn_cancel.clicked.connect(self._edit_cancel)
        self._btn_confirm = QPushButton(tr("outline.confirm"))
        apply_role(self._btn_confirm, "primary")
        self._btn_confirm.clicked.connect(self._edit_confirm)
        fl.addWidget(self._btn_delete)
        fl.addStretch(1)
        fl.addWidget(self._btn_cancel)
        fl.addWidget(self._btn_confirm)
        ev.addWidget(self._editor_fuss)

        self._left_side = QStackedWidget()
        self._left_side.addWidget(self.outline)
        self._left_side.addWidget(editor)
        dock.setWidget(self._left_side)
        self._mission_dock = dock
        self._dock_width_before = None
        # Kein Titel ueber der Seite: der Modus steht oben in der Leiste.
        dock.setTitleBarWidget(QWidget())
        self._sidebar_tabs.buttons_show(False)
        dock.setMinimumWidth(340)

    def _build_header_bar(self, tb):
        """Kopfleiste: Mission | Map Editor, Werkzeuge, rechts Bauen."""
        self._title = QLabel("")
        f = self._title.font()
        f.setBold(True)
        self._title.setFont(f)
        tb.addWidget(self._title)
        tb.addSeparator()

        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)
        self._mode_buttons = {}
        for item_key, mode_ in (("window.mode_mission", "mission"),
                            ("window.mode_map", "map"),
                            ("window.mode_techtree", "techtree")):
            b = QPushButton(tr(item_key))
            b.setCheckable(True)
            apply_role(b, "navtab")
            b.setChecked(mode_ == "mission")
            b.clicked.connect(lambda _=False, m=mode_: self._mode_set(m))
            self._mode_group.addButton(b)
            self._mode_buttons[mode_] = b
            b.setMinimumWidth(b.sizeHint().width() + 12)
            tb.addWidget(b)
        tb.addSeparator()

        self._tool_group = QButtonGroup(self)
        self._tool_group.setExclusive(True)
        self._tool_buttons = {}
        self._tool_actions = []
        for item_key, wz in (("window.tool_select", "auswahl"),
                         ("window.tool_place", "platzieren")):
            b = QPushButton(tr(item_key))
            b.setCheckable(True)
            b.setChecked(wz == "auswahl")
            apply_role(b, "navtab")
            b.clicked.connect(lambda _=False, w=wz: self._tool_set(w))
            self._tool_group.addButton(b)
            self._tool_buttons[wz] = b
            self._tool_actions.append(tb.addWidget(b))

        distance = QWidget()
        distance.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(distance)
        for item_key, slot in (("window.tb_show_code", self.show_code),
                           ("window.tb_test_op2", self._build_and_test)):
            b = QPushButton(tr(item_key))
            b.clicked.connect(lambda _=False, f=slot: f())
            if item_key == "window.tb_test_op2":
                b.setToolTip(tr("window.tb_test_op2_tip"))
            tb.addWidget(b)
        do_build = QPushButton(tr("window.tb_build_short"))
        apply_role(do_build, "primary")
        do_build.clicked.connect(lambda _=False: self.do_build())
        tb.addWidget(do_build)

    def _title_update(self):
        if getattr(self, "_title", None) is None:
            return
        map_ = self.map_name or ""
        self._title.setText(f"{self.mission_name}   ·   {map_}")

    # ------------------------------------------------------------------
    # Modus und Werkzeug / mode and tool

    def _mode_set(self, mode_: str):
        if self._editing is not None:
            self._edit_confirm()
        previous_ = self._mode
        self._mode = mode_
        self._mode_buttons[mode_].setChecked(True)
        for act in self._tool_actions:
            act.setVisible(mode_ == "mission")
        if mode_ == "techtree":
            # Der Forschungsbaum ersetzt die Karte; die linke Missionsleiste
            # braucht er nicht (er hat sein eigenes Bearbeitungsfeld).
            # The tech tree replaces the map and has its own editing panel.
            if previous_ == "map":
                self._sidebar_tabs.setCurrentIndex(0)      # Gelaendemodus aus
            if self._placement_active:
                self._cancel_placement()
            self._left_side.setCurrentIndex(0)
            self._center.setCurrentWidget(self._techtree_side_fetch())
            self._mission_dock.hide()
            return
        self._center.setCurrentWidget(self.view)
        self._mission_dock.show()
        if mode_ == "map":
            target_ = self.newmap_panel if self.newmap_panel is not None else self.terrain_panel
            self._sidebar_tabs.setCurrentWidget(target_)
            self._editor_show(tr("window.mode_map"), fuss=False)
        else:
            self._sidebar_tabs.setCurrentIndex(0)      # verlaesst den Gelaendemodus
            self._tool_set("auswahl")
            self._left_side.setCurrentIndex(0)
        self._selection_draw()

    def _tool_set(self, tool: str):
        self._tool_buttons[tool].setChecked(True)
        if tool == "platzieren":
            if self._editing is not None:
                self._edit_confirm()
            self._sidebar_tabs.setCurrentIndex(0)
            self._editor_show(tr("window.tool_place"), fuss=True, only_done=True)
        else:
            if self._placement_active:
                self._cancel_placement()
            if self._editing is None and self._mode == "mission":
                self._left_side.setCurrentIndex(0)

    def _editor_show(self, file_path: str, fuss: bool, only_done: bool = False):
        self._editor_path.setText(file_path)
        self._editor_fuss.setVisible(fuss)
        self._btn_delete.setVisible(not only_done)
        self._btn_cancel.setVisible(not only_done)
        self._btn_confirm.setText(tr("outline.done") if only_done
                                      else tr("outline.confirm"))
        self._left_side.setCurrentIndex(1)

    # ------------------------------------------------------------------
    # Bearbeiten / editing

    def _state_save(self):
        return {name: copy.deepcopy(getattr(self, name)) for name in _LISTS}

    def _panels_load(self):
        self.groups_panel.load()
        self.trigger_panel.load()
        self.conditions_panel.load()

    def _edit_open(self, kind_name: str, ref, state=None):
        if kind_name == "setup":
            self.edit_setup()
            return
        if kind_name == "player":
            self.edit_players()
            return
        if kind_name == "object":
            if 0 <= ref < len(self.objects):
                o = self.objects[ref]
                self._edit_object_at(o.tile_x, o.tile_y)
                self._outline_refresh()
            return
        if self._editing is not None:
            self._edit_confirm()
        if state is None:
            state = self._state_save()
        if self._placement_active:
            self._cancel_placement()
        if kind_name == "group":
            self.groups_panel.load()
            self._sidebar_tabs.setCurrentWidget(self.groups_panel)
            self.groups_panel.as_editor(True)
            self.groups_panel.select(ref)
            file_path = f"{tr('outline.groups')}  ›  {ref}"
        elif kind_name == "trigger":
            self._side_widen()
            self.trigger_panel.refresh()
            self._sidebar_tabs.setCurrentWidget(self.trigger_panel)
            self.trigger_panel.as_editor(True)
            self.trigger_panel.select(ref)
            name = self.triggers[ref].name if 0 <= ref < len(self.triggers) else ""
            file_path = f"{tr('outline.flow')}  ›  {name}"
        elif kind_name in ("win", "lose"):
            self.conditions_panel.load()
            self._sidebar_tabs.setCurrentWidget(self.conditions_panel)
            self.conditions_panel.as_editor(True)
            self.conditions_panel._select(kind_name, ref)
            file_path = f"{tr('outline.conditions')}  ›  " + (
                tr("outline.win_prefix") if kind_name == "win" else tr("outline.lose_prefix"))
        elif kind_name in ("groups", "triggers", "conditions"):
            # Ganze Liste mit Formular -- aus dem Menue oder der Validierung.
            panel = {"groups": self.groups_panel, "triggers": self.trigger_panel,
                     "conditions": self.conditions_panel}[kind_name]
            panel.load()
            panel.as_editor(False)
            self._sidebar_tabs.setCurrentWidget(panel)
            file_path = tr({"groups": "outline.groups", "triggers": "outline.flow",
                       "conditions": "outline.conditions"}[kind_name])
        else:
            return
        self._editing = {"art": kind_name, "bezug": ref, "stand": state,
                             "undo_laenge": len(self._undo_stack or [])}
        self._editor_show(f"{tr('outline.mission')}  ›  {file_path}", fuss=True)
        self._btn_delete.setVisible(kind_name in ("group", "trigger", "win", "lose"))
        if kind_name in ("groups", "triggers", "conditions"):
            return
        self._selection = (kind_name, ref)
        self._selection_draw()
        self._place_show(self._selection_place(kind_name, ref))

    def _side_widen(self):
        """Trigger mit verschachtelten Wenn-Bloecken brauchen Breite: die
        Seite fuer die Dauer der Bearbeitung auf ~45 % des Fensters ziehen
        (nie schmaler machen), beim Schliessen zurueck.
        Widen the side area to ~45 % while a trigger is edited."""
        dock = self._mission_dock
        now = dock.width()
        target_ = min(760, int(self.width() * 0.45))
        if target_ > now + 20:
            if self._dock_width_before is None:
                self._dock_width_before = now
            self.resizeDocks([dock], [target_], Qt.Horizontal)

    def _side_reset(self):
        if self._dock_width_before is not None:
            self.resizeDocks([self._mission_dock], [self._dock_width_before], Qt.Horizontal)
            self._dock_width_before = None

    def _edit_end(self):
        self._side_reset()
        for p in (self.groups_panel, self.trigger_panel, self.conditions_panel):
            p.as_editor(False)
        self._editing = None
        # Erst die Gliederung zeigen, dann den Bereich wechseln -- sonst
        # wandert der Tastaturfokus in die Katalogliste, die dabei ihren
        # ersten Eintrag waehlt und das Platzieren scharf schaltet.
        self._left_side.setCurrentIndex(0)
        self._sidebar_tabs.setCurrentIndex(0)

    def _editor_adopt(self):
        """Offenen Editor bestaetigen, bevor gespeichert oder gebaut wird --
        sonst landet ein Stand im Projekt/in der DLL, den ein spaeteres
        "Abbrechen" im Editor wieder verwirft.
        Confirm an open editor before saving or building."""
        if getattr(self, "outline", None) is not None and self._editing is not None:
            self._edit_confirm()

    def _editor_close(self):
        """Editor ohne Rueckfrage zu, Auswahl weg -- vor dem Laden eines
        Projekts oder dem Loeschen aller Objekte. Sonst wuerde ein spaeteres
        "Abbrechen" den alten Missionsstand zurueckholen.
        Close the editor and drop the selection before loading a project or
        clearing everything; a later Cancel would restore the old mission."""
        if getattr(self, "outline", None) is None:
            return
        if self._placement_active:
            self._cancel_placement()
        if self._editing is not None:
            self._edit_end()
        self._selection = None
        self._move = None
        self._selection_path()

    def _edit_confirm(self):
        if self._placement_active:
            self._cancel_placement()
        b = self._editing
        if b is None:
            # "Fertig" beim Platzieren
            self._tool_buttons["auswahl"].setChecked(True)
            self._left_side.setCurrentIndex(0)
            self._sidebar_tabs.setCurrentIndex(0)
            self._outline_refresh()
            return
        kind_name, ref = b["art"], b["bezug"]
        if kind_name in ("group", "groups"):
            self.groups_panel.rename_follow_up()
        if kind_name in ("trigger", "triggers"):
            self.trigger_panel.rename_follow_up()
        if kind_name in ("groups", "triggers", "conditions"):
            self._edit_end()
            self._outline_refresh()
            self._refresh_overlays()
            return
        if kind_name == "group":
            # Der Name kann sich geaendert haben.
            idx = self.groups_panel._idx
            if 0 <= idx < len(self.groups_panel.groups):
                ref = self.groups_panel.groups[idx].name
        self._edit_end()
        self._outline_refresh()
        self._selection = (kind_name, ref)
        self.outline.choose(kind_name, ref, signal=False)
        self._refresh_overlays()
        self._selection_draw()

    def _edit_cancel(self):
        b = self._editing
        if b is None:
            self._edit_confirm()
            return
        for name, value_ in b["stand"].items():
            setattr(self, name, value_)
        # Bereichs-Schritte aus dieser Bearbeitung sind mit verworfen.
        # Area steps made during this edit are discarded as well.
        stack_ = self._undo_stack or []
        n0 = b.get("undo_laenge", len(stack_))
        stack_[n0:] = [e for e in stack_[n0:] if e[0] != "bereich"]
        self._history_refresh()
        self._edit_end()
        self._panels_load()
        self._outline_refresh()
        self._refresh_overlays()
        self._selection_draw()
        self.statusBar().showMessage(tr("outline.status_cancelled"))

    def _edit_delete(self):
        b = self._editing
        if b is None:
            return
        if QMessageBox.question(self, tr("outline.delete_title"),
                                tr("outline.delete_text"),
                                QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) != QMessageBox.Yes:
            return
        kind_name = b["art"]
        if kind_name == "group":
            self.groups_panel._remove()
        elif kind_name == "trigger":
            self.trigger_panel._remove()
        elif kind_name in ("win", "lose"):
            self.conditions_panel._remove()
        self._edit_end()
        self._selection = None
        self._outline_refresh()
        self._refresh_overlays()
        self._selection_draw()

    def _new_create(self, kind_name: str):
        state = self._state_save()
        if kind_name.startswith("group_"):
            {"group_building": self.groups_panel._add_building,
             "group_reinforce": self.groups_panel._add_reinforce,
             "group_fight": self.groups_panel._add_fight,
             "group_mining": self.groups_panel._add_mining}[kind_name]()
            idx = self.groups_panel._idx
            if 0 <= idx < len(self.groups_panel.groups):
                g = self.groups_panel.groups[idx]
                f = area_fields(g)
                # Neuer Bereich dort, wo man gerade hinschaut -- nicht oben links.
                # New area where the user is looking -- not the top-left corner.
                if f and self.map is not None:
                    center = self.view.mapToScene(self.view.viewport().rect().center())
                    setattr(g, f[0], max(0, int(center.x() // SCENE_TILE) - getattr(g, f[2]) // 2))
                    setattr(g, f[1], max(0, int(center.y() // SCENE_TILE) - getattr(g, f[3]) // 2))
                self._edit_open("group", self.groups_panel.groups[idx].name, state)
        elif kind_name == "trigger":
            self.trigger_panel._add()
            self._edit_open("trigger", len(self.triggers) - 1, state)
        elif kind_name in ("win", "lose"):
            self.conditions_panel.load()
            self.conditions_panel._add(kind_name)
            item_list = self.victories if kind_name == "win" else self.defeats
            self._edit_open(kind_name, len(item_list) - 1, state)

    def _trigger_rename(self, old_value: str, new_value: str) -> int:
        """createTrigger-Aktionen, die Trigger `alt` anlegen, auf `neu` umstellen."""
        n = self._refs_rename(("target",), old_value, new_value,
                                      lambda x: getattr(x, "kind", None) in ("createTrigger", "stopTrigger")
                                      or (isinstance(x, dict) and x.get("kind") in ("createTrigger", "stopTrigger")))
        if n:
            self.statusBar().showMessage(
                tr("outline.status_renamed_trigger", old_value=old_value, new_value=new_value, n=n))
        return n

    def _group_rename(self, old_value: str, new_value: str) -> int:
        """Alle Verweise auf Gruppe `alt` auf `neu` umstellen (rekursiv durch
        Trigger, Aktionen inkl. Wenn/Sonst, Bedingungen und Gruppen).
        Rename every reference to group `alt`; returns the count."""
        n = self._refs_rename(("group_name", "source_group_name"), old_value, new_value)
        if n:
            self.statusBar().showMessage(
                tr("outline.status_renamed", old_value=old_value, new_value=new_value, n=n))
            self.trigger_panel.refresh()
        return n

    def _refs_rename(self, field_list, old_value, new_value, fits=lambda _x: True) -> int:
        seen = set()
        n = 0

        def run_(x):
            nonlocal n
            if id(x) in seen or isinstance(x, (str, int, float, bool, type(None))):
                return
            seen.add(id(x))
            if isinstance(x, dict):
                for k, v in list(x.items()):
                    if k in field_list and v == old_value and fits(x):
                        x[k] = new_value
                        n += 1
                    else:
                        run_(v)
            elif isinstance(x, (list, tuple)):
                for v in x:
                    run_(v)
            elif hasattr(x, "__dict__"):
                for k, v in list(vars(x).items()):
                    if k in field_list and v == old_value and fits(x):
                        setattr(x, k, new_value)
                        n += 1
                    elif not k.startswith("_"):
                        run_(v)

        for item_list in (self.triggers, self.victories, self.defeats,
                      self.building_groups, self.reinforce_groups,
                      self.fight_groups, self.mining_groups):
            run_(item_list)
        return n

    # ------------------------------------------------------------------
    # Rechtsklick in der Gliederung, Trigger kopieren/duplizieren
    # Right-click in the outline, copy/duplicate triggers

    def _free_triggername(self, base: str) -> str:
        name_list = {t.name for t in self.triggers}
        if base not in name_list:
            return base
        n = 2
        while f"{base} {n}" in name_list:
            n += 1
        return f"{base} {n}"

    def _trigger_place(self, t, index=None) -> int:
        t.name = self._free_triggername(t.name)
        if index is None:
            index = len(self.triggers)
        self.triggers.insert(index, t)
        self.trigger_panel.refresh()
        self._refresh_overview()
        self._outline_refresh()
        self._selection = ("trigger", index)
        self.outline.choose("trigger", index, signal=False)
        return index

    def _to_trigger_jump(self, i: int):
        """Aus der Ablaufleiste: aktuellen Trigger uebernehmen, anderen oeffnen."""
        if 0 <= i < len(self.triggers):
            self._edit_open("trigger", i)

    def _trigger_duplicate(self, i: int) -> int:
        return self._trigger_place(copy.deepcopy(self.triggers[i]), i + 1)

    def _trigger_copy(self, i: int) -> None:
        self._trigger_storage = copy.deepcopy(self.triggers[i])
        self.statusBar().showMessage(tr("outline.status_copied", name=self.triggers[i].name))

    def _trigger_insert(self, after=None) -> int | None:
        if self._trigger_storage is None:
            return None
        return self._trigger_place(copy.deepcopy(self._trigger_storage),
                                       None if after is None else after + 1)

    def _outline_menu(self, kind_name, ref, pos):
        """Kontextmenue der Gliederung -- vor allem fuer Trigger."""
        from .style import TRIGGER_COLORS
        m = QMenu(self)
        insert_item = None
        if self._trigger_storage is not None:
            insert_item = m.addAction(tr("outline.menu_paste_trigger",
                                       name=self._trigger_storage.name))
        if kind_name != "trigger":
            if insert_item is None:
                return
            if m.exec(pos) is insert_item:
                self._trigger_insert()
            return
        t = self.triggers[ref]
        edit_item = m.addAction(tr("outline.menu_edit"))
        m.addSeparator()
        active = m.addAction(tr("outline.menu_active"))
        active.setCheckable(True)
        active.setChecked(t.enabled_at_start)
        once = m.addAction(tr("outline.menu_one_shot"))
        once.setCheckable(True)
        once.setChecked(t.one_shot)
        color_menu = m.addMenu(tr("outline.menu_color"))
        color_cur = {}
        no = color_menu.addAction(tr("triggers.color_none"))
        color_cur[no] = ""
        for key, hex_value in TRIGGER_COLORS.items():
            pm = QPixmap(12, 12)
            pm.fill(QColor(hex_value))
            a = color_menu.addAction(QIcon(pm), tr(f"triggers.color_{key}"))
            color_cur[a] = key
        m.addSeparator()
        dupl = m.addAction(tr("outline.menu_duplicate"))
        copy_ = m.addAction(tr("outline.menu_copy"))
        if insert_item is not None:
            m.removeAction(insert_item)
            m.addAction(insert_item)
        m.addSeparator()
        delete = m.addAction(tr("outline.menu_delete"))
        g = m.exec(pos)
        if g is None:
            return
        if g is edit_item:
            self._edit_open("trigger", ref)
            return
        if g is active:
            t.enabled_at_start = not t.enabled_at_start
        elif g is once:
            t.one_shot = not t.one_shot
        elif g in color_cur:
            t.color = color_cur[g]
        elif g is dupl:
            self._trigger_duplicate(ref)
            return
        elif g is copy_:
            self._trigger_copy(ref)
            return
        elif insert_item is not None and g is insert_item:
            self._trigger_insert(ref)
            return
        elif g is delete:
            if QMessageBox.question(self, tr("outline.delete_title"),
                                    tr("outline.delete_text"),
                                    QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.No) != QMessageBox.Yes:
                return
            del self.triggers[ref]
            self._selection = None
            self.trigger_panel.load()
        self.trigger_panel.refresh()
        self._refresh_overview()
        self._outline_refresh()

    def _outline_refresh(self):
        if getattr(self, "outline", None) is None:
            return
        # Waehrend des Bearbeitens ist die Gliederung verdeckt -- jeder
        # Tastendruck im Formular wuerde sie sonst neu aufbauen.
        if self._editing is not None:
            return
        self.outline.refresh_view()
        self._title_update()

    # ------------------------------------------------------------------
    # Auswahl und Karte / selection and map

    def _selection_from_list(self, kind_name: str, ref):
        self._selection = (kind_name, ref)
        self._selection_draw()
        self._place_show(self._selection_place(kind_name, ref))

    def _place_show(self, place):
        """Nur verschieben, wenn der Ort nicht schon zu sehen ist."""
        if place is None:
            return
        p = QPointF(place[0] * SCENE_TILE, place[1] * SCENE_TILE)
        visible = self.view.mapToScene(self.view.viewport().rect()).boundingRect()
        if not visible.adjusted(64, 64, -64, -64).contains(p):
            self.view.centerOn(p)

    def _group_after_name(self, name):
        for item_list in (self.building_groups, self.reinforce_groups,
                      self.fight_groups, self.mining_groups):
            for g in item_list:
                if g.name == name:
                    return g
        return None

    def _area_remember(self, g, old_value):
        """Bereichsaenderung einer Gruppe in Rueckgaengig/Verlauf eintragen."""
        new_value = self._groups_rect(g)
        if old_value is None or new_value is None or tuple(old_value) == tuple(new_value):
            return
        self._push_undo("bereich", {"g": g, "name": g.name,
                                    "alt": tuple(old_value), "neu": tuple(new_value)})

    def _area_apply(self, entry, back: bool):
        g = entry["g"]
        # Nach "Abbrechen" im Editor sind die Gruppen Kopien -- dann per Name.
        if g not in self._all_groups():
            g = self._group_after_name(entry["name"])
            if g is None:
                self.statusBar().showMessage(tr("outline.status_area_gone", name=entry["name"]))
                return
            entry["g"] = g
        self._area_set(g, *(entry["alt"] if back else entry["neu"]))
        if self._editing is not None and self._editing["art"] == "group" \
                and 0 <= self.groups_panel._idx < len(self.groups_panel.groups) \
                and self.groups_panel.groups[self.groups_panel._idx] is g:
            self.groups_panel._load(self.groups_panel._idx)
        x, y, w, h = self._groups_rect(g)
        self.statusBar().showMessage(tr("outline.status_area", name=g.name, x=x, y=y, w=w, h=h))

    def _all_groups(self):
        return (list(self.building_groups) + list(self.reinforce_groups)
                + list(self.fight_groups) + list(self.mining_groups))

    def _groups_rect(self, g):
        f = area_fields(g)
        if f is None:
            return None
        x, y, w, h = (getattr(g, n) for n in f)
        return (x, y, max(1, w), max(1, h))

    def _area_set(self, g, x, y, w=None, h=None):
        f = area_fields(g)
        setattr(g, f[0], x)
        setattr(g, f[1], y)
        if w is not None:
            setattr(g, f[2], w)
            setattr(g, f[3], h)

    def _selection_place(self, kind_name, ref):
        """Mittelpunkt (Kacheln) des Elements, oder None."""
        if kind_name == "object" and 0 <= ref < len(self.objects):
            o = self.objects[ref]
            return (o.tile_x + 0.5, o.tile_y + 0.5)
        if kind_name == "group":
            r = self._groups_rect(self._group_after_name(ref))
            if r:
                return (r[0] + r[2] / 2, r[1] + r[3] / 2)
        if kind_name == "trigger" and 0 <= ref < len(self.triggers):
            t = self.triggers[ref]
            if t.condition in ("rect", "point") or (t.x or t.y):
                return (t.x + max(1, t.width) / 2, t.y + max(1, t.height) / 2)
            for a in t.actions:
                if getattr(a, "x", 0) or getattr(a, "y", 0):
                    return (a.x + 0.5, a.y + 0.5)
        return None

    def _selection_path(self):
        for it in self._selection_items:
            try:
                self.scene.removeItem(it)
            except RuntimeError:
                pass
        self._selection_items = []

    def _new_item(self, item, z):
        item.setZValue(z)
        self.scene.addItem(item)
        self._selection_items.append(item)
        return item

    def _handle(self, tx, ty):
        """Eckkachel hervorheben: dort zieht man den Bereich auf."""
        T = SCENE_TILE
        g = QGraphicsRectItem(tx * T, ty * T, T, T)
        g.setBrush(QBrush(QColor(137, 180, 250, 150)))
        pen = QPen(QColor(205, 225, 255), 2)
        pen.setCosmetic(True)
        g.setPen(pen)
        return self._new_item(g, 960)

    def _selection_draw(self):
        self._selection_path()
        # Die Gruppenbereiche haengen an der Auswahl (nur gleicher Typ).
        type_name = None
        if self._selection and self._selection[0] == "group":
            type_name = type(self._group_after_name(self._selection[1]))
        if type_name is not getattr(self, "_overlay_type", None):
            self._overlay_type = type_name
            self._refresh_overlays()
        if self.map is None or self._selection is None or self._mode != "mission":
            return
        kind_name, ref = self._selection
        T = SCENE_TILE
        if kind_name == "group":
            r = self._groups_rect(self._group_after_name(ref))
            if r is None:
                return
            x, y, w, h = r
            rect = QGraphicsRectItem(x * T, y * T, w * T, h * T)
            rect.setPen(QPen(_SELECTION, 3))
            rect.setBrush(QBrush(QColor(137, 180, 250, 50)))
            self._new_item(rect, 950)
            for gx, gy in {(x, y), (x + w - 1, y), (x, y + h - 1), (x + w - 1, y + h - 1)}:
                self._handle(gx, gy)
        elif kind_name == "object" and 0 <= ref < len(self.objects):
            o = self.objects[ref]
            fw, fh = o.footprint
            x0, y0 = o.tile_x - fw // 2, o.tile_y - fh // 2
            rect = QGraphicsRectItem(x0 * T - 3, y0 * T - 3, fw * T + 6, fh * T + 6)
            pen = QPen(_SELECTION, 3)
            pen.setCosmetic(True)
            rect.setPen(pen)
            self._new_item(rect, 950)
            ring = QGraphicsEllipseItem(-11, -11, 22, 22)
            ring.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            ring.setPos((o.tile_x + 0.5) * T, (o.tile_y + 0.5) * T)
            ring.setPen(QPen(_SELECTION, 3))
            self._new_item(ring, 1095)
        elif kind_name == "trigger" and 0 <= ref < len(self.triggers):
            t = self.triggers[ref]
            if t.condition == "rect":
                rect = QGraphicsRectItem(t.x * T, t.y * T, max(1, t.width) * T,
                                         max(1, t.height) * T)
                rect.setPen(QPen(_TRIGGER, 3))
                rect.setBrush(QBrush(QColor(243, 139, 168, 50)))
                self._new_item(rect, 950)
            for a in t.actions:
                ax, ay = getattr(a, "x", 0), getattr(a, "y", 0)
                ax2, ay2 = getattr(a, "x2", 0), getattr(a, "y2", 0)
                if (ax2 or ay2) and (ax or ay) and getattr(a, "kind", "") in (
                        "defendArea", "repairBuildings", "fightGroupCmd"):
                    x0, y0 = min(ax, ax2), min(ay, ay2)
                    rect = QGraphicsRectItem(x0 * T, y0 * T, (abs(ax2 - ax) + 1) * T,
                                             (abs(ay2 - ay) + 1) * T)
                    rect.setPen(QPen(_TRIGGER, 2, Qt.DashLine))
                    self._new_item(rect, 950)
                elif ax or ay:
                    pin = QGraphicsEllipseItem(-9, -9, 18, 18)
                    pin.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
                    pin.setPos((ax + 0.5) * T, (ay + 0.5) * T)
                    pin.setBrush(QBrush(_TRIGGER))
                    pin.setPen(QPen(QColor(17, 17, 27), 2))
                    self._new_item(pin, 1095)
            # Gruppen, auf die sich Aktionen beziehen
            name_list = {getattr(a, "group_name", "") or "" for a in t.actions}
            name_list.add(getattr(t, "group_name", "") or "")
            for name in name_list - {""}:
                r = self._groups_rect(self._group_after_name(name))
                if r:
                    x, y, w, h = r
                    rect = QGraphicsRectItem(x * T, y * T, w * T, h * T)
                    rect.setPen(QPen(_TRIGGER, 2))
                    rect.setBrush(QBrush(QColor(243, 139, 168, 40)))
                    self._new_item(rect, 950)

    def _group_visible(self, g):
        """Ist eine Gruppe gewaehlt oder in Bearbeitung, zeigt die Karte nur
        Bereiche desselben Typs -- der Baubereich stoert beim Setzen eines
        Kampfgruppen-Bereichs. / With a group selected, only areas of the
        same type are shown."""
        if self._mode != "mission":
            return True
        active = None
        b = self._editing
        if b is not None and b["art"] == "group":
            idx = self.groups_panel._idx
            if 0 <= idx < len(self.groups_panel.groups):
                active = self.groups_panel.groups[idx]
        elif self._selection and self._selection[0] == "group":
            active = self._group_after_name(self._selection[1])
        return active is None or type(g) is type(active)

    def _hits(self, tx, ty):
        """Was liegt auf der Kachel? -> (art, bezug) | None."""
        # Ausgeblendete Ebenen sind auch nicht anklickbar.
        # Hidden layers are not clickable either.
        if self._objects_visible:
            for i in range(len(self.objects) - 1, -1, -1):
                if self.objects[i].covers(tx, ty):
                    return ("object", i)
        for g in self._all_groups():
            if not self._overlay_groups_on or not self._group_visible(g):
                continue
            r = self._groups_rect(g)
            if r and r[0] <= tx < r[0] + r[2] and r[1] <= ty < r[1] + r[3]:
                return ("group", g.name)
        for i, t in enumerate(self.triggers):
            if not self._overlay_triggers_on:
                break
            if t.condition == "rect" and t.x <= tx < t.x + max(1, t.width) \
                    and t.y <= ty < t.y + max(1, t.height):
                return ("trigger", i)
            if t.condition == "point" and (t.x, t.y) == (tx, ty):
                return ("trigger", i)
        return None

    def _map_click(self, tx, ty):
        """Linksklick mit dem Auswahlwerkzeug."""
        now = time.monotonic()
        previous_, when = self._last_click
        self._last_click = ((tx, ty), now)
        double = previous_ == (tx, ty) and \
            now - when < QApplication.doubleClickInterval() / 1000.0
        # Ziehen eines gewaehlten Gruppenbereichs beginnen?
        if self._selection and self._selection[0] == "group":
            g = self._group_after_name(self._selection[1])
            r = self._groups_rect(g)
            if r:
                x, y, w, h = r
                corners = {(x, y): (x + w - 1, y + h - 1), (x + w - 1, y): (x, y + h - 1),
                         (x, y + h - 1): (x + w - 1, y), (x + w - 1, y + h - 1): (x, y)}
                if (tx, ty) in corners and not double:
                    self._move = {"art": "ecke", "g": g, "fest": corners[(tx, ty)], "alt": r}
                    return
                # Ein Objekt im Bereich (z.B. Gebaeude in der Basis) geht vor:
                # Klick darauf waehlt das Objekt, statt den Bereich zu ziehen.
                on_object = self._objects_visible and any(
                    o.covers(tx, ty) for o in self.objects)
                if x <= tx < x + w and y <= ty < y + h and not double \
                        and not on_object:
                    self._move = {"art": "schieben", "g": g, "start": (tx, ty),
                                 "rect": (x, y), "alt": r}
                    return
        hits = self._hits(tx, ty)
        if hits is None:
            self._selection = None
            self.outline.choose("", None, signal=False)
            self._selection_draw()
            return
        if double:
            self._edit_open(*hits)
            return
        self._selection = hits
        self.outline.choose(*hits, signal=False)
        self._selection_draw()

    def _map_drag(self, tx, ty):
        z = self._move
        if z is None:
            return
        g = z["g"]
        if z["art"] == "schieben":
            dx, dy = tx - z["start"][0], ty - z["start"][1]
            self._area_set(g, max(0, z["rect"][0] + dx), max(0, z["rect"][1] + dy))
        else:
            fx, fy = z["fest"]
            tx, ty = max(0, tx), max(0, ty)
            self._area_set(g, min(fx, tx), min(fy, ty),
                                 abs(tx - fx) + 1, abs(ty - fy) + 1)
        self._refresh_overlays()
        self._selection_draw()
        x, y, w, h = self._groups_rect(g)
        self.statusBar().showMessage(
            tr("outline.status_area", name=g.name, x=x, y=y, w=w, h=h))

    def _map_release(self, _tx, _ty):
        if self._move is None:
            return
        z, self._move = self._move, None
        self._area_remember(z["g"], z["alt"])
        if self._editing is not None and self._editing["art"] == "group":
            self.groups_panel._load(self.groups_panel._idx)
        self._refresh_overview()

    # ------------------------------------------------------------------
    # Ebenen auf der Karte / map layers

    def _build_layer_bar(self):
        bar = QFrame(self.view)
        bar.setObjectName("ebenenleiste")
        bar.setStyleSheet(
            "QFrame#ebenenleiste { background: rgba(17,17,27,225);"
            " border: 1px solid #313244; border-radius: 6px; }")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)
        self._layers_buttons = {}
        for item_key, kind_name, on_ in (("window.layer_objects", "objekte", True),
                              ("window.layer_groups", "gruppen", True),
                              ("window.layer_triggers", "trigger", True),
                              ("window.layer_timeline", "zeitleiste", True)):
            b = QPushButton(tr(item_key))
            b.setCheckable(True)
            b.setChecked(on_)
            apply_role(b, "navtab")
            b.toggled.connect(lambda on, a=kind_name: self._layer_set(a, on))
            lay.addWidget(b)
            self._layers_buttons[kind_name] = b
        bar.adjustSize()
        from .timeline_bar import Timeline
        self.timeline_bar = Timeline(self.view, self)
        self.timeline_bar.chosen.connect(self._timeline_chosen)
        self.timeline_bar.opened.connect(lambda i: self._edit_open("trigger", i))
        self.view.top_ = self.timeline_bar
        self.timeline_bar.reload_view()
        self.view.bottom_links = bar
        self.view.corners_place()
        # Gruppen und Trigger-Orte von Anfang an zeigen.
        self.group_overlay_action.setChecked(True)
        self.trigger_overlay_action.setChecked(True)
        self.group_overlay_action.toggled.connect(
            lambda on: self._layers_buttons["gruppen"].setChecked(on))
        self.trigger_overlay_action.toggled.connect(
            lambda on: self._layers_buttons["trigger"].setChecked(on))

    def _timeline_chosen(self, i: int):
        if self._editing is not None:
            return
        self.outline.choose("trigger", i, signal=True)

    def _timeline_refresh(self):
        z = getattr(self, "timeline_bar", None)
        if z is not None:
            z.reload_view()
            self.view.corners_place()

    def _layer_set(self, kind_name, on_):
        if kind_name == "zeitleiste":
            self.timeline_bar.set_enabled(on_)
            self.view.corners_place()
            return
        if kind_name == "gruppen":
            self.group_overlay_action.setChecked(on_)
        elif kind_name == "trigger":
            self.trigger_overlay_action.setChecked(on_)
        else:
            self._objects_visible = on_
            for o in self.objects:
                for it in o.items:
                    it.setVisible(on_)
            self._update_label_zoom()
