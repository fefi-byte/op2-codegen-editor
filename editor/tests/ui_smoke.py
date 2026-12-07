"""Headless-Rauchtest der Editor-Oberflaeche.

Startet das echte ``EditorWindow`` (ohne Nutzerinteraktion), klickt sich per
Code durch die Kernbedienpfade und prueft die Zusicherungen, die beim
Uebersichtlichkeits-Umbau entstanden sind: Katalogsuche, Platzieren,
Trigger-Leerzustand, einklappbare Bedingung, Gruppen-Menue, zoomabhaengiges
Gitter/Beschriftungen, Statusleiste und Sprachdateien.

Aufruf:  python editor/tests/ui_smoke.py
Rueckgabe: Exit-Code 0 = alle Pruefungen gruen, 1 = mindestens eine rot.

Headless smoke test of the editor UI. Boots the real ``EditorWindow``, drives
the core interaction paths from code and verifies the guarantees introduced by
the clarity rework. Exit code 0 = all green, 1 = at least one failure.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EDITOR_DIR = HERE.parent
if str(EDITOR_DIR) not in sys.path:
    sys.path.insert(0, str(EDITOR_DIR))

# Die Oberflaeche enthaelt Zeichen wie "▸"; eine cp1252-Konsole (oder eine
# umgeleitete Ausgabe) soll daran nicht scheitern.
# The UI contains characters like "▸"; a cp1252 console (or redirected output)
# must not choke on them.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from PySide6.QtCore import Qt, QTimer                  # noqa: E402
from PySide6.QtWidgets import (QApplication,           # noqa: E402
                               QGraphicsLineItem, QPushButton)

_failures: list[str] = []


def check(name: str, ok, info: str = "") -> bool:
    """Eine Pruefung protokollieren. / Record one assertion."""
    ok = bool(ok)
    print(("OK  " if ok else "FAIL") + f"  {name}" + (f"  {info}" if info else ""))
    if not ok:
        _failures.append(name)
    return ok


def pump(app, times: int = 30) -> None:
    """Ereignisschleife kurz laufen lassen (kein echtes exec()).

    Spin the event loop briefly (no real exec())."""
    for _ in range(times):
        app.processEvents()


# --- Einzelpruefungen / individual checks -----------------------------------

def check_catalog_search(win, app) -> None:
    win._sidebar_tabs.setCurrentIndex(0)
    win.place_search.setText("")
    pump(app)
    total = win.list.count()
    win.place_search.setText("agri")
    pump(app)
    filtered = win.list.count()
    check("Katalogsuche filtert", 0 < filtered < total, f"({total} -> {filtered})")
    win.place_search.setText("zzz-kein-treffer")
    pump(app)
    check("Katalogsuche ohne Treffer leert die Liste", win.list.count() == 0)
    win.place_search.setText("")
    pump(app)
    check("Katalogsuche zuruecksetzen", win.list.count() == total)


def place_one_object(win, app):
    """Ein Gebaeude ueber den normalen Platzierpfad setzen.

    Place one building through the regular placement path."""
    win._sidebar_tabs.setCurrentIndex(0)
    win.list.setCurrentRow(0)
    win._activate_placement()
    pump(app)
    win.on_place(60, 60)
    pump(app)
    check("Objekt platziert", len(win.objects) == 1, f"({len(win.objects)})")
    return win.objects[0] if win.objects else None


def check_vehicle_direction(win, app) -> None:
    """Fahrzeug mit Blickrichtung platzieren -> Parameter und UnitSpec."""
    win._sidebar_tabs.setCurrentIndex(0)
    win.cat_combo.setCurrentIndex(win.cat_combo.findData("Fahrzeuge"))
    win.list.setCurrentRow(0)
    win._activate_placement()
    pump(app)
    check("Richtungsauswahl sichtbar", not win.direction_row.isHidden())
    win.direction_combo.setCurrentIndex(4)
    win._direction_rotate(1)
    check("R dreht weiter", win.direction_combo.currentData() == 5)
    win.on_place(70, 70)
    pump(app)
    fz = win.objects[-1]
    check("Richtung gespeichert", fz.params.get("rotation") == 5, str(fz.params))
    spec = next(u for u in win.build_mission().units if u.uid == fz.uid)
    check("UnitSpec traegt Richtung", spec.rotation == 5, str(spec.rotation))
    win._delete_object_silent(fz)
    win.cat_combo.setCurrentIndex(0)
    pump(app)


def check_placement_hover_trail(win, app) -> None:
    """Die Platzier-Vorschau folgt der Maus und hinterlaesst keine Spur
    (editor#33: Geisterbild und Planierflaeche blieben bei jedem Mausschritt
    stehen und sahen aus wie gesetzte Gebaeude).

    The placement preview follows the mouse and leaves no trail."""
    from PySide6.QtWidgets import QGraphicsPixmapItem

    win._sidebar_tabs.setCurrentIndex(0)
    win.cat_combo.setCurrentIndex(0)
    win.list.setCurrentRow(0)
    win._activate_placement()
    pump(app)
    win._clear_placement_preview()
    objects_before = len(win.objects)
    items_before = len(win.scene.items())
    win._on_tile_hover(40, 40)
    pump(app, 5)
    one = len(win.scene.items()) - items_before
    for i in range(30):
        win._on_tile_hover(40 + i % 10, 40 + i // 10 * 3)
    pump(app, 5)
    after = len(win.scene.items()) - items_before
    check("Vorschau beim Mausbewegen ohne Spur", one > 0 and after == one,
          f"(ein Schritt +{one}, 30 Schritte +{after})")
    check("Vorschau zeigt das Gebaeudebild",
          any(isinstance(it, QGraphicsPixmapItem) for it in win._placement_preview_items)
          or win._sprites() is None)
    check("Vorschau aendert die Objektliste nicht", len(win.objects) == objects_before)
    win._escape_pressed()
    pump(app, 5)
    check("Esc entfernt die ganze Vorschau", len(win.scene.items()) == items_before,
          f"({items_before} -> {len(win.scene.items())})")


def check_placement_persistence(win, app) -> None:
    """Platzieren darf nicht unsichtbar abschalten (Rechtsklick/Esc/Tabs)."""
    win._sidebar_tabs.setCurrentIndex(0)
    win.list.setCurrentRow(0)
    win._activate_placement()
    pump(app)

    before = len(win.objects)
    win.on_place(64, 64)
    pump(app)
    check("erstes Objekt platziert", len(win.objects) == before + 1)

    # Rechtsklick auf leere Flaeche darf das Platzieren NICHT beenden
    win.on_remove(90, 90)
    pump(app)
    check("Rechtsklick ins Leere lässt das Platzieren an", win._placement_active)
    win.on_place(66, 64)
    pump(app)
    check("zweites Objekt platziert", len(win.objects) == before + 2,
          f"({before} -> {len(win.objects)})")

    # Rechtsklick auf ein Objekt entfernt es -- und das Platzieren bleibt an
    win.on_remove(66, 64)
    pump(app)
    check("Rechtsklick auf ein Objekt entfernt es",
          len(win.objects) == before + 1, f"({len(win.objects)})")
    check("Platzieren nach dem Entfernen weiter aktiv", win._placement_active)
    win.on_place(68, 64)
    pump(app)
    check("drittes Objekt platziert", len(win.objects) == before + 2)

    # Schnelle Klickfolge: der zweite Klick kommt vom System als
    # MouseButtonDblClick -- er darf nicht verschluckt werden.
    # Fast click sequence: the system delivers the second click as
    # MouseButtonDblClick -- it must not be swallowed.
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    win.list.setCurrentRow(0)
    win._activate_placement()
    win.view.zoom_default()
    win.view.centerOn(64 * 32, 64 * 32)
    pump(app)
    vp = win.view.viewport()

    def send(etype, x, y):
        buttons = Qt.NoButton if etype == QEvent.MouseButtonRelease else Qt.LeftButton
        app.sendEvent(vp, QMouseEvent(etype, QPointF(x, y), vp.mapToGlobal(QPoint(x, y)),
                                      Qt.LeftButton, buttons, Qt.NoModifier))

    count = len(win.objects)
    send(QEvent.MouseButtonPress, 300, 300)
    send(QEvent.MouseButtonRelease, 300, 300)
    pump(app)
    first = len(win.objects)
    send(QEvent.MouseButtonDblClick, 306, 300)
    send(QEvent.MouseButtonRelease, 306, 300)
    pump(app)
    check("schneller Doppelklick platziert zweimal",
          first == count + 1 and len(win.objects) == count + 2,
          f"({count} -> {first} -> {len(win.objects)})")

    # Esc hebt die Auswahl sichtbar auf
    win._escape_pressed()
    pump(app)
    check("Esc beendet den Platziermodus", not win._placement_active)
    check("Esc hebt auch die Katalogauswahl auf", win.list.currentItem() is None)


def check_zoom_thresholds(win, app, obj) -> None:
    from app.mapview import MapView
    labels = [i for i in (obj.items if obj else []) if hasattr(i, "text")]
    if not check("Objekt hat eine Beschriftung", bool(labels)):
        return
    label = labels[0]

    win.view.zoom_fit()
    pump(app)
    px = win.view.tile_screen_px()
    check("Herausgezoomt: Beschriftung ausgeblendet", not label.isVisible(), f"Kachel={px:.1f}px")
    check("Herausgezoomt: Gitter unterdrueckt", px < MapView.GRID_MIN_TILE_PX, f"Kachel={px:.1f}px")

    win.view.zoom_default()
    pump(app)
    px = win.view.tile_screen_px()
    # Mit echter Spielgrafik bekommen nur benannte Einheiten eine Beschriftung.
    # With real game graphics only named units get a label.
    if label.data(1) == "ohne":
        check("1:1 : ohne Namen keine Beschriftung (Grafik zeigt den Typ)",
              not label.isVisible(), f"Kachel={px:.1f}px")
        obj.unit_name = "Zoomtest"
        win._redraw_object(obj)
        pump(app)
        label = next(i for i in obj.items if hasattr(i, "text"))
    check("1:1 : Beschriftung sichtbar", label.isVisible(), f"Kachel={px:.1f}px")
    check("1:1 : Gitter erlaubt", px >= MapView.GRID_MIN_TILE_PX, f"Kachel={px:.1f}px")
    check("Beschriftung zoomfest", bool(label.flags() & label.GraphicsItemFlag.ItemIgnoresTransformations))
    check("Zoomanzeige gefuellt", "%" in win.zoom_label.text(), repr(win.zoom_label.text()))
    if obj.unit_name == "Zoomtest":
        obj.unit_name = ""
        win._redraw_object(obj)
        pump(app)


def check_trigger_panel(win, app) -> None:
    from mission_model import TriggerDef
    from app.game_data import TRIGGER_CONDITIONS

    tp = win.trigger_panel
    win.edit_triggers()
    pump(app)

    # Leerzustand: keine Formularwand / empty state: no wall of fields
    check("Leerzustand: Hinweis sichtbar", tp.empty_hint.isVisible())
    check("Leerzustand: Namensfeld verborgen", not tp.form.isRowVisible(tp.name))
    check("Leerzustand: Bedingungskopf deaktiviert", not tp.cond_toggle.isEnabled())

    win.triggers.append(TriggerDef(name="SmokeTrigger"))
    tp.load()
    pump(app)
    check("Trigger ausgewaehlt", tp._idx == 0, f"(idx={tp._idx})")
    check("Auswahl: Hinweis verborgen", not tp.empty_hint.isVisible())
    check("Bedingungskopf nennt die Bedingung", ":" in tp.cond_toggle.text(),
          repr(tp.cond_toggle.text()))
    check("Bedingung standardmaessig eingeklappt", not tp._cond_section.isVisible())

    tp.cond_toggle.setChecked(True)
    pump(app)
    check("Bedingung klappt auf", tp._cond_section.isVisible())
    check("Zeit-Trigger: Marks sichtbar", tp.form.isRowVisible(tp.marks))
    check("Zeit-Trigger: Tech-ID verborgen", not tp.form.isRowVisible(tp.tech_id))

    # Auf eine Forschungsbedingung umschalten / switch to a research condition
    target = next((label for label, spec in TRIGGER_CONDITIONS.items()
                   if spec[0] == "research"), None)
    if check("Bedingung 'research' vorhanden", target is not None):
        tp.cond.setCurrentIndex(tp.cond.findData(target))
        pump(app)
        check("Forschungs-Trigger: Tech-ID sichtbar", tp.form.isRowVisible(tp.tech_id))
        check("Forschungs-Trigger: Marks verborgen", not tp.form.isRowVisible(tp.marks))

    # Punkt-Ausloeser: Karten-Pick setzt x/y / point trigger: map pick
    point = next((label for label, spec in TRIGGER_CONDITIONS.items() if spec[0] == "point"), None)
    if check("Bedingung 'point' vorhanden", point is not None) and win.map is not None:
        tp.cond.setCurrentIndex(tp.cond.findData(point))
        pump(app)
        check("Punkt-Trigger: Pick-Knopf sichtbar", tp.form.isRowVisible(tp.pick_btn))
        tp.pick_btn.click()
        pump(app)
        check("Punkt-Pick laeuft", (win._action_pick or {}).get("kind") == "cond_field")
        win.on_place(11, 13)
        pump(app)
        t0 = win.triggers[0]
        check("Punkt-Pick setzt Trigger-Position", (t0.x, t0.y) == (11, 13), f"({t0.x},{t0.y})")
        check("Formular zeigt neue Position", tp.x.value() == 11, str(tp.x.value()))
        check("Marker des offenen Triggers sichtbar", len(win._trigger_marker_items) > 0)
    # findUnit: Positions-Liste mit Pick / findUnit rows have a picker
    fu = next((label for label, spec in TRIGGER_CONDITIONS.items() if spec[0] == "findUnit"), None)
    if check("Bedingung 'findUnit' vorhanden", fu is not None) and win.map is not None:
        from mission_model import FindUnitCheck
        win.triggers[0].unit_checks.append(FindUnitCheck())
        tp.cond.setCurrentIndex(tp.cond.findData(fu))
        tp._load(tp._idx)
        pump(app)
        button_list = [b for b in tp.unit_checks_widget.findChildren(QPushButton) if b.text() == "📍"]
        if check("findUnit-Zeile hat Pick-Knopf", len(button_list) == 1):
            button_list[0].click()
            pump(app)
            win.on_place(20, 22)
            pump(app)
            c = win.triggers[0].unit_checks[0]
            check("findUnit-Pick setzt Position", (c.x, c.y) == (20, 22), f"({c.x},{c.y})")
    # Aktion "Nach Schwierigkeitsgrad" / by-difficulty action
    from mission_model import TriggerAction
    from app.dialogs.action_cards import ActionCard
    win.triggers[0].actions.append(TriggerAction(
        kind="byDifficulty", hard_actions=[TriggerAction(kind="message", text="x")]))
    tp.refresh_actions()
    pump(app)
    maps = [k for k in tp.act_scroll.widget().findChildren(ActionCard) if k.a.kind == "byDifficulty"]
    check("Schwierigkeits-Karte gebaut", len(maps) == 1)
    from app.validation import validate_mission
    from app.i18n import tr as _tr
    # Texte der Pruefung ueber tr() bilden, damit der Test in jeder Sprache laeuft.
    # Build the check texts via tr() so the test works in every UI language.
    diff_texts = {_tr("validation.diff_empty", t=win.triggers[0].name)} | {
        _tr("validation.diff_one_branch", t=win.triggers[0].name, grad=_tr(f"validation.diff_{g}"))
        for g in ("leicht", "normal", "schwer")}
    findings = [b for b in validate_mission(win) if b[1] in diff_texts]
    check("Pruefung: nur ein Zweig -> Hinweis", [b[0] for b in findings] == ["info"], str(findings))
    win.triggers[0].actions.clear()
    tp.refresh_actions()

    tp.cond_toggle.setChecked(False)
    pump(app)
    check("Bedingung klappt wieder zu", not tp._cond_section.isVisible())
    tp._set_form_enabled(False)
    check("Ohne Auswahl keine Trigger-Marker", not win._trigger_marker_items)
    tp._set_form_enabled(True)


def check_trigger_planned_objects(win, app) -> None:
    """Gebaeude/Einheiten aus Trigger-Aktionen erscheinen sofort nach dem
    Klick gestrichelt auf der Karte, mit Tooltip zum Trigger, sind
    ausblendbar und landen nie in der Startaufstellung (editor#34: das
    Gebaeude erschien erst nach Strg+Z).

    Buildings/units from trigger actions show up dashed right after the
    click, with a trigger tooltip, can be hidden and never become start
    objects (editor#34)."""
    from mission_model import TriggerAction, TriggerDef
    from app.common import SCENE_TILE

    tp = win.trigger_panel
    win.edit_triggers()
    win.triggers.append(TriggerDef(name="PlanTrigger", condition="time", marks=42))
    tp.load()
    tp._select_idx(len(win.triggers) - 1)
    pump(app)
    t = win.triggers[-1]
    rb = TriggerAction(kind="recordBuilding", building_type="mapAgridome", x=0, y=0)
    cu = TriggerAction(kind="createUnit", unit_type="mapLynx", player=1)
    t.actions += [rb, cu]
    tp.refresh_actions()
    pump(app)
    win._redraw_planned_actions()
    objects_before = len(win.objects)

    def tips():
        return [it.toolTip() for it in win._planned_items if it.toolTip()]

    # 1) Gebaeude ueber den Karten-Pick der Aktionskarte setzen
    tp._on_action_map_pick(rb, "primary")
    pump(app)
    win._on_tile_hover(30, 30)
    pump(app, 5)
    check("Trigger-Gebaeude: Vorschau am Mauszeiger",
          len(win._action_preview_items) > 0)
    win.on_place(30, 30)
    pump(app, 5)
    check("Trigger-Gebaeude: Position gesetzt", (rb.x, rb.y) == (30, 30), f"({rb.x},{rb.y})")
    def centre_x(name):
        r = [it for it in win._planned_items
             if name in it.toolTip() and hasattr(it, "rect")]
        return r[0].rect().center().x() / SCENE_TILE if r else None
    # Vorher stand das Gebaeude bei (0,0) und blieb dort bis zum naechsten
    # Neuzeichnen stehen. / It used to stay at (0,0) until the next redraw.
    cx = centre_x("Agridome")
    check("Trigger-Gebaeude sofort gestrichelt an neuer Stelle",
          cx is not None and 28 <= cx <= 32, f"x={cx}")
    check("Trigger-Gebaeude: Vorschau nach dem Klick weg", not win._action_preview_items)
    tip = next((x for x in tips() if "Agridome" in x), "")
    check("Tooltip nennt Trigger und Ausloeser",
          "PlanTrigger" in tip and "42" in tip, repr(tip))
    check("Trigger-Gebaeude ist kein Startobjekt", len(win.objects) == objects_before)

    # 2) Einheit ueber den Pick setzen (landet in unit_list)
    tp._on_action_map_pick(cu, "primary")
    pump(app)
    win.on_place(36, 31)
    pump(app, 5)
    ux = centre_x("Lynx")
    check("Trigger-Einheit sofort gestrichelt an neuer Stelle",
          ux is not None and 35 <= ux <= 38, f"x={ux}")
    check("Trigger-Einheit ist kein Startobjekt", len(win.objects) == objects_before)

    # 3) Ansicht-Menue blendet aus und wieder ein
    win.planned_objects_action.setChecked(False)
    pump(app)
    check("Ansicht: Trigger-Objekte ausblendbar", not win._planned_items)
    win.planned_objects_action.setChecked(True)
    pump(app)
    check("Ansicht: Trigger-Objekte wieder an", len(tips()) >= 2)

    # 4) Formular-Aenderung (Koordinate) zieht die Zeichnung nach
    rb.x = 50
    win._planned_redraw_later()
    pump(app, 5)
    rects = [it for it in win._planned_items
             if "Agridome" in it.toolTip() and hasattr(it, "rect")]
    check("Formular-Aenderung verschiebt das gestrichelte Gebaeude",
          bool(rects) and rects[0].rect().center().x() > 45 * SCENE_TILE,
          str([r.rect() for r in rects][:1]))

    del win.triggers[-1]
    tp.load()
    win._refresh_overview()
    pump(app)
    check("Trigger weg -> keine Trigger-Objekte mehr",
          not any("PlanTrigger" in x for x in tips()))


def check_groups_panel(win, app) -> None:
    win.edit_groups()
    pump(app)
    gp = win.groups_panel
    actions = gp.add_menu.actions()
    check("Gruppen-Menue hat vier Eintraege", len(actions) == 4,
          str([a.text() for a in actions]))
    before = len(gp.groups)
    if actions:
        actions[0].trigger()
        pump(app)
    check("Gruppe ueber Menue angelegt", len(gp.groups) == before + 1)


def unusable_ground(win) -> int:
    """Kacheln, deren Boden der Generator nirgends setzen kann.

    Schnee hat von 222 Kacheln keine einzige setzbare, Lava gar keine. Steht
    so etwas auf der Karte, hat es kein Pinsel dorthin gemalt -- gemessen kam
    es ueber den Klippenmaler herein, der beim Malen mit Erde ein Band von 28
    Schneekacheln quer ueber eine Sandkarte legte.

    Tiles whose ground the generator cannot place anywhere. Snow has not one
    placeable tile out of 222, lava none at all. If such a tile sits on the map,
    no brush painted it there -- measured, it came in through the cliff painter,
    which laid a band of 28 snow tiles across a sand map while painting dirt.
    """
    from app.grounds import grounds
    tm = grounds()
    bad = {f for f in range(len(tm.families)) if not tm.family_usable(f)}
    return sum(1 for y in range(win.map.height) for x in range(win.map.width)
               if int(tm.family_of[win.map.tile_mapping_index(x, y)]) in bad)


def check_mission_layout(win, app) -> None:
    """Neues Layout: Gliederung, Doppelklick-Editor, Abbrechen, Ziehen."""
    import copy
    from mission_model import TriggerDef
    win._edit_confirm() if win._editing else None
    win._mode_set("mission")
    pump(app)
    check("Gliederung sichtbar", win._left_side.currentIndex() == 0
          and win.outline.isVisible())
    check("rechte Docks aus", not win.overview_dock.isVisible())

    # Neue Baugruppe ueber "Neu" -> Editor links, Abbrechen entfernt sie.
    n = len(win.building_groups)
    win._new_create("group_building")
    pump(app)
    check("Neu oeffnet den Editor links", win._left_side.currentIndex() == 1
          and win.groups_panel.isVisible())
    check("Editor zeigt nur das Formular", not win.groups_panel._list_part.isVisible())
    win._edit_cancel()
    pump(app)
    check("Abbrechen verwirft die neue Gruppe", len(win.building_groups) == n,
          f"{n} -> {len(win.building_groups)}")
    check("zurueck in der Gliederung", win._left_side.currentIndex() == 0)

    # Trigger umbenennen, bestaetigen -> bleibt.
    win.triggers.append(TriggerDef(name="ZeitTest", condition="time", marks=10))
    win._refresh_overview()
    i = len(win.triggers) - 1
    win._edit_open("trigger", i)
    pump(app)
    win.trigger_panel.trigger_name.setText("ZeitTest2") \
        if hasattr(win.trigger_panel, "trigger_name") else None
    win.triggers[i].name = "ZeitTest2"
    win._edit_confirm()
    pump(app)
    check("Bestaetigen behaelt die Aenderung", win.triggers[i].name == "ZeitTest2")
    check("Auswahl nach Bestaetigen", win._selection == ("trigger", i))

    # Gruppenbereich auf der Karte ziehen.
    win._new_create("group_building")
    win._edit_confirm()
    g = win.building_groups[-1]
    x, y = g.rect_x, g.rect_y
    win._selection = ("group", g.name)
    win._last_click = (None, 0.0)
    win._map_click(x + 2, y + 2)
    win._map_drag(x + 5, y + 4)
    win._map_release(x + 5, y + 4)
    check("Gruppenbereich laesst sich verschieben", (g.rect_x, g.rect_y) == (x + 3, y + 2),
          f"({x},{y}) -> ({g.rect_x},{g.rect_y})")
    w0 = g.rect_width
    win._last_click = (None, 0.0)
    win._map_click(g.rect_x + g.rect_width - 1, g.rect_y + g.rect_height - 1)
    win._map_drag(g.rect_x + g.rect_width + 1, g.rect_y + g.rect_height - 1)
    win._map_release(0, 0)
    check("Ecke zieht den Bereich auf", g.rect_width == w0 + 2, f"{w0} -> {g.rect_width}")
    check("Auswahl gezeichnet", len(win._selection_items) > 0)

    # Kampfgruppe: Bereich heisst idle_*, muss genauso zieh- und sichtbar sein;
    # der Baubereich wird dabei ausgeblendet.
    win.list.setCurrentRow(0)
    check("verdeckter Katalog schaltet das Platzieren nicht scharf",
          not win._placement_active)
    win._new_create("group_fight")
    f = win.fight_groups[-1]
    pump(app)
    texts = [it.text() for it in win._overlay_items if hasattr(it, "text")]
    check("Kampfgruppen-Bereich auf der Karte", f.name in texts, str(texts))
    check("Baubereich beim Kampfgruppen-Bearbeiten ausgeblendet", g.name not in texts)
    win._edit_confirm()
    win._selection = ("group", f.name)
    x, y = f.idle_x, f.idle_y
    win._last_click = (None, 0.0)
    win._map_click(x + 2, y + 2)
    win._map_drag(x + 4, y + 3)
    win._map_release(0, 0)
    check("Kampfgruppen-Bereich laesst sich verschieben",
          (f.idle_x, f.idle_y) == (x + 2, y + 1), f"({x},{y}) -> ({f.idle_x},{f.idle_y})")
    check("nach Bestaetigen nicht im Platziermodus", not win._placement_active)

    # Neue Gruppe liegt im sichtbaren Ausschnitt, nicht oben links.
    win.view.centerOn(60 * 32, 60 * 32)
    pump(app)
    win._new_create("group_mining")
    m = win.groups_panel.groups[win.groups_panel._idx]
    check("neue Gruppe im Bildausschnitt", (m.idle_x, m.idle_y) != (0, 0),
          f"({m.idle_x},{m.idle_y})")
    win._edit_cancel()

    # Einheit erzeugen: Kartenklick traegt die Einheit in die Liste ein, und
    # die X/Y-Felder ohne Pfeile zeigen ihren Wert (Stylesheet-Falle).
    from mission_model import TriggerAction
    from app.dialogs.action_cards import ActionCard
    tu = TriggerDef(name="CU", condition="time", marks=5)
    tu.actions.append(TriggerAction(kind="createUnit"))
    win.triggers.append(tu)
    win._refresh_overview()
    win._edit_open("trigger", len(win.triggers) - 1)
    pump(app)
    map_ = win.trigger_panel.act_scroll.widget().findChildren(ActionCard)[0]
    map_.expand()
    pump(app)
    map_._form._request_pick("primary")
    win.on_place(33, 34)
    pump(app)
    check("Einheit per Kartenklick in der Liste", tu.actions[0].unit_list
          and tu.actions[0].unit_list[-1]["x"] == 33, str(tu.actions[0].unit_list))
    form = win.trigger_panel.act_scroll.widget().findChildren(ActionCard)[0]._form
    check("X-Feld zeigt seinen Wert", form.cu_x.lineEdit().width() > 10,
          f"{form.cu_x.lineEdit().width()} px")
    win._edit_confirm()

    # Umbenennen einer Gruppe zieht die Verweise in Triggern mit; Abbrechen
    # nimmt beides zurueck.
    bg = win.building_groups[0]
    old_value = bg.name
    tr_ = TriggerDef(name="Ref", condition="time", marks=5)
    tr_.actions.append(TriggerAction(kind="recordBuilding", group_name=old_value))
    win.triggers.append(tr_)
    win._refresh_overview()
    win._edit_open("group", old_value)
    pump(app)
    win.groups_panel.name.setText(old_value + "_neu")
    win._edit_confirm()
    check("Umbenennen zieht Aktions-Verweis mit",
          win.triggers[-1].actions[0].group_name == old_value + "_neu",
          win.triggers[-1].actions[0].group_name)
    win._edit_open("group", old_value + "_neu")
    pump(app)
    win.groups_panel.name.setText("Zwischen")
    win.groups_panel.rename_follow_up()
    win._edit_cancel()
    check("Abbrechen nimmt Umbenennung samt Verweisen zurueck",
          win.building_groups[0].name == old_value + "_neu"
          and win.triggers[-1].actions[0].group_name == old_value + "_neu",
          f"{win.building_groups[0].name} / {win.triggers[-1].actions[0].group_name}")
    target_ = TriggerDef(name="Ziel", condition="time", marks=5)
    tr_ = win.triggers[-1]
    win.triggers.append(target_)
    tr_.actions.append(TriggerAction(kind="createTrigger", target="Ziel"))
    win._refresh_overview()
    win._edit_open("trigger", len(win.triggers) - 1)
    pump(app)
    win.trigger_panel.name.setText("Ziel2")
    win._edit_confirm()
    check("Trigger umbenennen zieht createTrigger mit",
          tr_.actions[-1].target == "Ziel2", tr_.actions[-1].target)

    # Einheit umbenennen zieht unitCmd mit.
    o = win.objects[0]
    o.unit_name = "Held"
    tr_.actions.append(TriggerAction(kind="unitCmd", unit_ref="Held"))
    o.unit_name = "Held2"
    win._unit_renamed(o, "Held")
    check("Einheit umbenennen zieht unitCmd mit",
          tr_.actions[-1].unit_ref == "Held2", tr_.actions[-1].unit_ref)

    # Namen loeschen: Rueckfrage. "Behalten" stellt ihn her, "Leeren" leert.
    o.unit_name = ""
    win._name_delete_ask = lambda *_a: False
    win._unit_renamed(o, "Held2")
    check("Name loeschen -> behalten", o.unit_name == "Held2", o.unit_name)
    o.unit_name = ""
    win._name_delete_ask = lambda *_a: True
    win._unit_renamed(o, "Held2")
    check("Name loeschen -> Verweise geleert", tr_.actions[-1].unit_ref == "",
          tr_.actions[-1].unit_ref)
    del win._name_delete_ask

    # Wenn-Bloecke einklappbar; Zustand uebersteht den Neuaufbau der Liste,
    # und der Seitenbereich wird beim Trigger breiter und danach wieder schmal.
    if_part = TriggerAction(kind="if", then_actions=[TriggerAction(kind="message")])
    tw = TriggerDef(name="Wenn", condition="time", marks=5)
    tw.actions.append(if_part)
    win.triggers.append(tw)
    win._refresh_overview()
    b0 = win._mission_dock.width()
    win._edit_open("trigger", len(win.triggers) - 1)
    pump(app)
    check("Seitenbereich beim Trigger breiter", win._mission_dock.width() > b0,
          f"{b0} -> {win._mission_dock.width()}")
    win.trigger_panel.blocks_set(True)
    win.trigger_panel.refresh_actions()
    pump(app)
    maps = [k for k in win.trigger_panel.act_scroll.widget().findChildren(ActionCard)
              if k.a.kind == "if"]
    check("Wenn-Block bleibt nach Neuaufbau zu",
          maps and not maps[0]._if_body.isVisible() and maps[0]._if_short.isVisible())
    win._edit_confirm()
    pump(app)
    check("Seitenbereich danach wieder schmal", abs(win._mission_dock.width() - b0) < 30,
          f"{win._mission_dock.width()} vs {b0}")

    # Verschachtelte Schleifen: Titel/Namen je Ebene, Platzhalter aufgeloest,
    # und "je Einheit" filtert nicht stillschweigend auf Scouts.
    from mission_model import ActionCondition
    inner = TriggerAction(kind="if", loop_mode="forEach", unit_type="mapAny",
                          conditions=[ActionCondition(kind="loopUnitDamage", loop_level="outer")],
                          then_actions=[TriggerAction(kind="unitCmd", unit_ref="<loop:outer>")])
    outer = TriggerAction(kind="if", loop_mode="forEach", unit_type="mapAny", then_actions=[inner])
    new_if = TriggerAction(kind="if")
    ts = TriggerDef(name="Schleifen", condition="time", marks=5)
    ts.actions = [outer, new_if]
    win.triggers.append(ts)
    win._refresh_overview()
    win._edit_open("trigger", len(win.triggers) - 1)
    pump(app)
    maps = {id(k.a): k for k in win.trigger_panel.act_scroll.widget().findChildren(ActionCard)}
    ai = maps[id(inner)]
    check("innere Schleife heisst unit2", "unit2" in ai._title_lbl.text(), ai._title_lbl.text())
    command = maps[id(inner.then_actions[0])]
    check("aeussere Schleifen-Einheit aufgeloest", command._det.text().startswith("unit "),
          command._det.text())
    kn = maps[id(new_if)]
    kn._loop_mode.setCurrentIndex(kn._loop_mode.findData("forEach"))
    pump(app)
    check("neue je-Einheit-Schleife ohne Scout-Filter", new_if.unit_type == "mapAny", new_if.unit_type)
    win._edit_confirm()

    # --- Trigger-Funktionen: Beenden, Kopieren, Ziehen, Ablauf, Suche ---
    from app.dialogs import action_cards as ac
    t1 = TriggerDef(name="Welle", condition="time", marks=40, one_shot=False,
                    actions=[TriggerAction(kind="sendAttackWave", group_name="FG")])
    t2 = TriggerDef(name="Stopper", condition="time", marks=60,
                    actions=[TriggerAction(kind="stopTrigger", target="Welle"),
                             TriggerAction(kind="message", text="a"),
                             TriggerAction(kind="if", unit_type="mapAny",
                                           then_actions=[TriggerAction(kind="message", text="b")])])
    win.triggers += [t1, t2]
    win._refresh_overview()
    i2 = len(win.triggers) - 1
    win._edit_open("trigger", i2)
    pump(app)
    check("Ablaufleiste nennt beendeten Trigger", "Welle" in win.trigger_panel.flow_list.text(),
          win.trigger_panel.flow_list.text()[:120])
    item_list = win.trigger_panel.act_scroll.widget()
    # Nachricht "a" in den Wenn-Block ziehen
    inner = [w_ for w_ in item_list.findChildren(ac.ActionListWidget) if w_.actions is t2.actions[2].then_actions][0]
    inner.move_(t2.actions[1], t2.actions, 0)
    pump(app)
    check("Aktion in Wenn-Block gezogen", len(t2.actions) == 2 and
          [a_.text for a_ in t2.actions[1].then_actions] == ["a", "b"],
          str([a_.kind for a_ in t2.actions]))
    # Block nicht in sich selbst ziehen
    item_list = win.trigger_panel.act_scroll.widget()
    inner = [w_ for w_ in item_list.findChildren(ac.ActionListWidget) if w_.actions is t2.actions[1].then_actions][0]
    inner.move_(t2.actions[1], t2.actions, 0)
    check("Wenn-Block nicht in sich selbst", len(t2.actions) == 2)
    # Kopieren + Einfuegen in einen anderen Trigger
    ac.storage_set([t2.actions[1]])
    win._edit_confirm()
    win._edit_open("trigger", i2 - 1)
    pump(app)
    win.trigger_panel.act_scroll.widget().insert_item()
    check("Einfuegen in anderen Trigger", t1.actions[-1].kind == "if"
          and t1.actions[-1] is not t2.actions[1], str([a_.kind for a_ in t1.actions]))
    win._edit_confirm()
    # Trigger duplizieren / Suche nach Gruppe in Aktionen
    n = len(win.triggers)
    win._trigger_duplicate(i2 - 1)
    check("Trigger dupliziert mit freiem Namen", len(win.triggers) == n + 1
          and win.triggers[i2].name == "Welle 2", win.triggers[i2].name)
    from mission_model import ActionCondition as AC
    t1.extra_conditions.append(AC(kind="buildingCount", value=3))
    win.outline.search_.setText("fg")
    pump(app)
    tree_view = win.outline.tree_view
    visible = []
    def collect(it):
        for k_ in range(it.childCount()):
            c_ = it.child(k_)
            if not c_.isHidden() and c_.data(0, 256):
                visible.append(c_.text(0))
            collect(c_)
    collect(tree_view.invisibleRootItem())
    check("Suche findet Trigger ueber Gruppe in Aktion", any("Welle" in x for x in visible), str(visible))
    win.outline.search_.setText("")
    check("Zeitleiste zeigt Zeit-Trigger", win.timeline_bar.isVisible()
          and len(win.timeline_bar.entries()) >= 2)
    from app.validation import validate_mission
    texts = " ".join(t_ for _s, t_, _z in validate_mission(win))
    check("Validierung: gleiche Mark + Gruppe", "Mark 40" in texts or "mark 40" in texts, "")

    # Bereich ziehen landet in Rueckgaengig/Wiederholen.
    g = win.building_groups[0]
    win._selection = ("group", g.name)
    x, y = g.rect_x, g.rect_y
    win._last_click = (None, 0.0)
    win._map_click(x + 1, y + 1)
    win._map_drag(x + 4, y + 1)
    win._map_release(0, 0)
    check("Bereich verschoben", g.rect_x == x + 3)
    win.undo()
    check("Rueckgaengig setzt Bereich zurueck", (g.rect_x, g.rect_y) == (x, y),
          f"({g.rect_x},{g.rect_y})")
    win.redo()
    check("Wiederholen verschiebt erneut", g.rect_x == x + 3, str(g.rect_x))

    # SetRect einer Mining-Gruppe trifft idle_* (nicht rect_*).
    win._new_create("group_mining")
    mg = win.groups_panel.groups[win.groups_panel._idx]
    win._begin_rect_pick(mg)
    win._rect_drag_start(20, 21)
    win._rect_drag_finish(25, 24)
    check("SetRect Mining-Gruppe setzt idle_*",
          (mg.idle_x, mg.idle_y, mg.idle_width, mg.idle_height) == (20, 21, 6, 4)
          and not hasattr(mg, "rect_x"),
          f"{mg.idle_x},{mg.idle_y},{mg.idle_width},{mg.idle_height}")
    win._edit_cancel()
    check("Abbrechen entfernt Bereichs-Schritt",
          not any(op == "bereich" and e["name"] == mg.name for op, e in win._undo_stack))


def check_terrain(win, app) -> None:
    """Gelaende-Tab: Overlay am Tab, Stempeln, Zelltyp, Rueckgaengig."""
    tabs = win._sidebar_tabs
    terrain_idx = win._terrain_tab_index
    panel = win.terrain_panel
    win._unusable_before = unusable_ground(win)

    tabs.setCurrentIndex(0)
    pump(app)
    check("Overlay aus, solange der Tab zu ist", win._terrain_overlay_item is None)

    tabs.setCurrentIndex(terrain_idx)
    pump(app, 60)
    check("Geländemodus aktiv", win._terrain_active and win.view.terrain_paint_enabled)
    check("Overlay standardmaessig aus", win._terrain_overlay_item is None)
    check("Pinselleiste vorhanden", len(panel._buttons) >= 8,
          f"({len(panel._buttons)} Pinsel)")
    check("Erdpinsel ist vorausgewählt", panel.selected_brush() == "mud")

    # Overlay-Schalter / overlay toggle
    panel.overlay_toggle.setChecked(True)
    pump(app)
    check("Schalter blendet das Overlay ein", win._terrain_overlay_item is not None)
    panel.overlay_toggle.setChecked(False)
    pump(app)
    check("Schalter blendet das Overlay aus", win._terrain_overlay_item is None)
    check("Modusauswahl ist bei ausgeschaltetem Overlay gesperrt",
          not panel.overlay_mode.isEnabled())
    panel.overlay_toggle.setChecked(True)
    pump(app)
    check("Schalter blendet das Overlay wieder ein", win._terrain_overlay_item is not None)
    panel.overlay_mode.setCurrentIndex(1)      # nur Hindernisse
    pump(app, 40)
    check("Hindernis-Modus aktiv", win._overlay_mode == "blocked"
          and win._terrain_overlay_item is not None)
    panel.overlay_mode.setCurrentIndex(0)
    pump(app, 40)

    # Malen: Hochland setzen -> es muss ein Klippenband entstehen. Das ist der
    # Kern des Umbaus: nicht die Kachel wird gemalt, sondern die Absicht.
    # Painting: set highland -> a cliff band has to appear. That is the core of
    # the rework: the intent is painted, not the tile.
    from celltypes import (NORTH_CLIFFS, CLIFFS_HIGH_SIDE, CLIFFS_LOW_SIDE,
                           default_cell_type, speed_class)
    CLIFF = (NORTH_CLIFFS, CLIFFS_HIGH_SIDE, CLIFFS_LOW_SIDE)

    def cliffs_around(cx, cy, r=16):
        return sum(1 for yy in range(max(0, cy - r), min(win.map.height, cy + r))
                   for xx in range(max(0, cx - r), min(win.map.width, cx + r))
                   if win.map.cell_type(xx, yy) in CLIFF)

    # Einen Hochland-Pinsel gibt es nicht mehr -- Hochland kommt aus einer
    # gezeichneten Klippe (siehe den Klippenabschnitt weiter unten). Der Weg
    # dahinter, Hoehenebene -> `synth_region` -> Klippenband, bleibt aber
    # erreichbar: er laeuft an, sobald ein Bodenpinsel ueber eine Flaeche mit
    # Hochland geht. Deshalb wird hier eine Stelle der Karte gesucht, an der
    # schon Hochland liegt, und mit Erde darueber gemalt -- eine Handlung, die
    # es wirklich gibt.
    #
    # There is no highland brush any more; highland comes from a drawn cliff.
    # The path behind it stays reachable whenever a ground brush passes over an
    # area carrying highland, so a spot that already has highland is looked up
    # and painted over with dirt -- an action that actually exists.
    layers0 = win._paint_layers()
    target_ = next(((xx, yy)
                 for yy in range(8, win.map.height - 8)
                 for xx in range(8, win.map.width - 8)
                 if layers0.height_[yy, xx]), None)
    check("Hochland auf der Karte gefunden", target_ is not None, str(target_))
    x, y = target_ if target_ else (40, 40)
    before = win.map.tiles[win.map.tile_index(x, y)]
    # Mit einer Familie malen, die dort noch NICHT liegt -- sonst aendert der
    # Strich nichts und die Pruefungen darunter haetten nichts zu pruefen.
    # Paint with a family not already there, otherwise the stroke changes
    # nothing and the checks below would have nothing to check.
    _names = layers0.tm.families
    _here = int(layers0.family_[y, x])
    panel.set_brush(next((n for n in ("mud", "roc", "san")
                          if n in _names and _names.index(n) != _here), "mud"))
    panel.set_brush_size(9)
    win._terrain_stamp(x, y)
    pump(app)
    # Genau hier lag der Fehler: das Klippenband bestand aus Schneekacheln.
    # This is exactly where the bug sat: the cliff band consisted of snow tiles.
    after_unusable = unusable_ground(win)
    check("Malen an einer Klippe bringt keinen unbrauchbaren Boden mit",
          after_unusable <= getattr(win, "_unusable_before", 0),
          f"({getattr(win, '_unusable_before', 0)} -> {after_unusable})")
    check("Karte als geändert markiert", win.map_edited)
    check("bearbeitete Karte serialisierbar", win.terrain_map_bytes() is not None)

    # Tiefland malen nimmt das Hochland weg -- der Radierer fuer Klippen.
    # Painting lowland takes the highland away -- the eraser for cliffs.
    panel.set_brush("tief")
    win._terrain_stamp(x, y)
    pump(app)
    # Live nachfragen: `_paint_layers()` baut die Ebenen neu, sobald sich der
    # Karteninhalt geaendert hat -- ein festgehaltenes Objekt ist danach alt.
    # Ask live: `_paint_layers()` rebuilds the layers once the map content has
    # changed, so a held reference is stale afterwards.
    check("Tiefland malen senkt wieder ab", not win._paint_layers().height_[y, x])

    # Bodenpinsel wechselt das Biom
    panel.set_brush("san")
    win._terrain_stamp(70, 40)
    pump(app)
    from app.grounds import grounds
    tm = grounds()
    fam = tm.family_of[win.map.tile_mapping_index(70, 40)]
    check("Sandpinsel setzt Sandboden",
          fam == tm.families.index("san"),
          f"({tm.families[fam] if 0 <= fam < len(tm.families) else fam})")

    # Pinselgroesse / brush size
    panel.set_brush("mud")
    panel.set_brush_size(3)
    cells = win._terrain_cells(60, 60)
    check("Pinsel 3 deckt einen runden Fleck ab", 4 <= len(cells) <= 9,
          f"({len(cells)})")

    # Rueckgaengig / undo
    for _ in range(6):
        win.undo()
        pump(app)
    check("Rückgängig stellt die Ausgangskachel wieder her",
          win.map.tiles[win.map.tile_index(x, y)] == before,
          f"(0x{win.map.tiles[win.map.tile_index(x, y)]:08X} vs 0x{before:08X})")

    # Grossflaechig malen: waehrend des Ziehens wird nur gesammelt, gerechnet
    # wird einmal beim Loslassen. Sonst haengt der Editor bei jedem
    # Mausschritt ueber eine Sekunde.
    # Painting large areas: while dragging only the layers are collected, the
    # tiles are computed once on release. Otherwise the editor would stall for
    # over a second on every mouse step.
    from app.grounds import grounds
    tm2 = grounds()
    panel.set_brush("san")

    # Kleiner Pinsel: waehrend des Ziehens wird live gerechnet.
    # Der Strich muss auf einem FREMDEN Boden liegen, sonst aendert der Pinsel
    # die Ebenen gar nicht und `_terrain_stamp` steigt sofort wieder aus. Die
    # Pruefung lag vorher bei (40,70) -- dort ist schon Sand, und dass sich die
    # Kachel trotzdem aenderte, lag allein am Klippenmaler: der setzte dort
    # Schneekacheln, deren Klippen-Zelltypen beim naechsten Strich als Hochland
    # zurueckgelesen wurden. (100,100) ist reine Erde ohne Hochland.
    # Small brush: computed live while dragging. The stroke has to sit on a
    # FOREIGN ground, otherwise the brush does not change the layers at all and
    # `_terrain_stamp` bails out immediately. The check used to sit at (40,70)
    # -- that is sand already, and the tile only changed there because the cliff
    # painter placed snow tiles whose cliff cell types were read back as
    # highland on the next stroke. (100,100) is pure dirt without highland.
    panel.set_brush_size(9)
    before_ = win.map.tiles[win.map.tile_index(100, 100)]
    win._terrain_stroke_begin()
    win._terrain_stamp(100, 100)
    pump(app)
    check("kleiner Pinsel rechnet live",
          win.map.tiles[win.map.tile_index(100, 100)] != before_
          and win._stroke_rect is None)
    between = len(win.undo_stack) if hasattr(win, "undo_stack") else None
    win._terrain_stamp(104, 100)
    win._terrain_stroke_finish()
    pump(app, 30)
    fam = tm2.family_of[win.map.tile_mapping_index(100, 100)]
    check("live gemalte Flaeche traegt den Boden",
          fam == tm2.families.index("san"),
          f"{tm2.families[fam] if 0 <= fam < len(tm2.families) else fam}")

    # Grosser Pinsel: sammeln, erst beim Loslassen rechnen.
    # Large brush: collect, compute on release.
    panel.set_brush_size(41)
    check("grosser Pinsel einstellbar", panel.brush_size.value() == 41,
          str(panel.brush_size.value()))
    before_stroke = win.map.tiles[win.map.tile_index(60, 40)]
    win._terrain_stroke_begin()
    for step in range(3):
        win._terrain_stamp(54 + step * 4, 40)
    pump(app)
    check("grosser Pinsel sammelt waehrend des Ziehens",
          win._stroke_rect is not None
          and win.map.tiles[win.map.tile_index(60, 40)] == before_stroke)
    win._terrain_stroke_finish()
    pump(app, 40)
    fam = tm2.family_of[win.map.tile_mapping_index(60, 40)]
    check("nach dem Loslassen ist die Flaeche gemalt",
          fam == tm2.families.index("san"),
          f"{tm2.families[fam] if 0 <= fam < len(tm2.families) else fam}")
    check("Strich ist abgeschlossen", win._stroke_rect is None)

    # Der Pinsel muss genau das malen, was er soll: die beruehrten Zellen
    # tragen den gewaehlten Boden, der Uebergang bildet sich aussen herum.
    # The brush must paint exactly what it should: the touched cells carry the
    # chosen ground, the transition forms around them.
    panel.set_brush("san")
    panel.set_brush_size(7)
    win._terrain_stroke_begin()
    win._terrain_stamp(30, 90)
    win._terrain_stroke_finish()
    pump(app, 30)
    hit = [(x, y) for y in range(87, 94) for x in range(27, 34)
                 if (x - 30) ** 2 + (y - 90) ** 2 <= 9]
    isan = tm2.families.index("san")
    inside = sum(1 for x, y in hit
               if tm2.family_of[win.map.tile_mapping_index(x, y)] == isan)
    check("gemalte Zellen tragen zu 100 % den gewaehlten Boden",
          inside == len(hit), f"{inside}/{len(hit)}")

    # Klippenpinsel: Punkte klicken statt Flaeche malen, dann setzen.
    # Cliff brush: click points instead of painting an area, then place.
    panel.set_brush("klippe")
    check("Klippenfeld erscheint mit dem Pinsel", panel.cliffs_box.isVisible())
    check("Setzen ist ohne Punkte gesperrt",
          not panel.btn_cliff_set.isEnabled())
    for point in ((40, 100), (40, 118)):
        win._terrain_stroke_begin()
        win._terrain_stamp(*point)
        win._terrain_stroke_finish()
    pump(app)
    check("zwei Stuetzpunkte gesetzt", len(win._cliffs_points) == 2,
          str(win._cliffs_points))
    check("Ziehen legt keine weiteren Punkte an",
          len(win._cliffs_points) == 2)
    check("Vorschau zeigt Punkte und Linie", len(win._cliffs_items) >= 3,
          f"{len(win._cliffs_items)} Elemente")
    check("Setzen ist jetzt frei", panel.btn_cliff_set.isEnabled())
    previous_ = [win.map.tile_mapping_index(x, 109) for x in range(37, 44)]
    win._cliff_set()
    pump(app, 30)
    after = [win.map.tile_mapping_index(x, 109) for x in range(37, 44)]
    check("Klippe hat Kacheln veraendert", previous_ != after)
    cliffs = sum(1 for x in range(37, 44) for y in range(100, 118)
                  if win.map.cell_type(x, y) in CLIFF)
    check("Klippenzellen entstanden", cliffs > 20, f"{cliffs} Zellen")
    check("Punkte sind nach dem Setzen leer", not win._cliffs_points)
    # Die Stuetzpunkte sind weg, aber die offenen Enden bleiben als Anker
    # sichtbar -- daran zeichnet man die Klippe weiter.
    layers = win._paint_layers()
    check("offene Enden als Anker gemerkt", len(layers.cliffs_ends) == 2,
          str(layers.cliffs_ends))
    anchor = layers.open_ends()
    check("Anker auch fuer vorhandene Klippen der Karte",
          len(anchor) > len(layers.cliffs_ends), f"{len(anchor)} Anker")
    check("nur noch Ankerringe in der Vorschau",
          len(win._cliffs_items) == len(anchor),
          f"{len(win._cliffs_items)} Elemente, {len(anchor)} Anker")
    # Danebengeklickt muss der naechste Strich auf ein Ende einrasten.
    win._terrain_stroke_begin()
    win._terrain_stamp(43, 121)
    win._terrain_stroke_finish()
    pump(app)
    check("Klick daneben rastet auf das Klippenende ein",
          win._cliffs_points == [(40, 118)], str(win._cliffs_points))
    # Der gemerkte, kachelgenaue Endpunkt gewinnt gegen den abgeleiteten Ring.
    # Der sitzt auf einem 3x3-Raster und kann naeher am Klick liegen; wer nur
    # den naechsten von beiden nimmt, rastet bis zu zwei Kacheln hinter dem
    # Wandende ein, und die Fortsetzung setzt am falschen Block an. Genau so war
    # es gebaut -- `min` sortiert nach Abstand und ignoriert die Reihenfolge der
    # Quellen, obwohl der Kommentar den Vorrang behauptete.
    hits = [layers.cliffs_anchor(40 + dx, 118 + dy)
               for dx, dy in ((0, 0), (2, 0), (0, 3), (3, 3), (-2, 2))]
    check("gemerktes Ende gewinnt gegen den abgeleiteten Ring",
          all(t in layers.cliffs_ends for t in hits), str(hits))
    # Ein schon gesetzter Punkt zieht den naechsten Klick nicht auf sich
    # zurueck -- sonst waere jede kurze Linie ein Punkt.
    check("gesetzter Punkt rastet nicht erneut ein",
          layers.cliffs_anchor(41, 117, except_=[(40, 118)]) != (40, 118),
          str(layers.cliffs_anchor(41, 117, except_=[(40, 118)])))
    # Mitten auf eine Wand zielen. Einen dauerhaften Ring gibt es dort nicht --
    # das waeren auf cm04 1017 statt 51 -- aber der Klick rastet trotzdem ein,
    # und der Editor zeigt EINEN Ring unter dem Zeiger.
    # Ohne Stuetzpunkte -- mit einem gesetzten zeigt die Vorschau die
    # Baurichtung statt eines Rings.
    win._cliffs_discard()
    pump(app)
    center = layers.cliffs_anchor(37, 109)
    check("Klick neben der Wandmitte rastet auf die Wand ein",
          center is not None and win.map.cell_type(*center) in CLIFF, str(center))
    free = next(((x, y) for y in range(3, win.map.height - 3, 7)
                 for x in range(3, win.map.width - 3, 7)
                 if all(win.map.cell_type(px, py) not in CLIFF
                        for px in range(x - 3, x + 4)
                        for py in range(y - 3, y + 4))), None)
    check("ohne Klippe in Reichweite rastet nichts ein",
          free is not None and layers.cliffs_anchor(*free) is None,
          f"{free} -> {layers.cliffs_anchor(*free) if free else '-'}")
    win._update_terrain_preview(37, 109)
    check("Zielring erscheint neben der Wandmitte",
          getattr(win, "_terrain_preview_item", None) is not None)
    win._update_terrain_preview(*free)
    check("kein Zielring im freien Gelaende",
          getattr(win, "_terrain_preview_item", None) is None)
    win._clear_terrain_preview()

    # Baurichtungen: ab dem zweiten Punkt rastet der Klick auf eine der
    # gemessenen Neigungen, und solange ein Punkt steht, zeigt eine Linie
    # dorthin, wohin gebaut wuerde.
    import math

    from app import maplib as _ml
    win._cliffs_discard()
    win._terrain_stroke_begin()
    win._terrain_stamp(40, 60)
    win._terrain_stroke_finish()
    pump(app)
    check("erster Punkt gesetzt", len(win._cliffs_points) == 1,
          str(win._cliffs_points))
    win._update_terrain_preview(53, 66)
    check("nach dem ersten Klick zeigt eine Linie die Baurichtung",
          isinstance(getattr(win, "_terrain_preview_item", None),
                     QGraphicsLineItem))
    win._terrain_stroke_begin()
    win._terrain_stamp(53, 66)          # 13 rechts, 6 runter -> nicht erlaubt
    win._terrain_stroke_finish()
    pump(app)
    second = win._cliffs_points[-1]
    dx, dy = second[0] - 40, second[1] - 60
    divider = math.gcd(abs(dx), abs(dy)) or 1
    # Erlaubt sind waagrecht, senkrecht, 45 Grad, 2:1, 3:1, 4:1 (OP2MappingLib,
    # `snap_cliff_point`); ein erlaubter Punkt rastet nicht weiter.
    # Allowed: flat, vertical, 45 degrees, 2:1, 3:1, 4:1; an allowed point stays.
    slope = sorted((abs(dx) // divider, abs(dy) // divider))
    check("der zweite Punkt rastet auf eine erlaubte Richtung",
          slope in ([0, 1], [1, 1], [1, 2], [1, 3], [1, 4])
          and _ml.module().snap_cliff_point(40, 60, *second) == tuple(second),
          f"{win._cliffs_points} -> dx={dx}, dy={dy}")
    win._cliffs_discard()
    win._clear_terrain_preview()
    pump(app)
    win._cliffs_discard()
    pump(app)

    # Auffahrt: Tiefland quer ueber die Wand malen schneidet sie -- OP2MappingLib
    # (close_cliff_cut) laesst beide Enden sauber auslaufen. Die Wandzellen
    # neben dem Schnitt bekommen neue Kacheln, die Wand weiter weg bleibt.
    # Ramp: painting lowland across the wall cuts it; both ends are closed.
    if hasattr(_ml.module().BlendMap, "close_cliff_cut"):
        before_cut = list(win.map.tiles)
        was_cliff = {(x, y) for x in range(30, 50) for y in range(96, 122)
                      if win.map.cell_type(x, y) in CLIFF}
        n_undo = len(win._undo_stack)
        panel.set_brush("tief")
        panel.set_brush_size(3)
        pump(app)
        win._terrain_stroke_begin()
        for x in range(30, 50):
            win._terrain_stamp(x, 109)
        win._terrain_stroke_finish()
        pump(app, 10)

        def was_changed(y):
            return sum(1 for x in range(30, 50)
                       if win.map.tiles[win.map.tile_index(x, y)] != before_cut[win.map.tile_index(x, y)])
        near = sum(was_changed(y) for y in (105, 106, 112, 113))
        far = sum(1 for x, y in was_cliff if (y <= 101 or y >= 117)
                   and win.map.tiles[win.map.tile_index(x, y)] != before_cut[win.map.tile_index(x, y)])
        check("Schnitt durch die Wand schliesst die Enden", near > 0, f"{near} Zellen neben dem Schnitt")
        check("Wand weiter weg bleibt stehen", far == 0, f"{far} Wandzellen")
        while len(win._undo_stack) > n_undo:
            win.undo()
            pump(app, 5)
        check("Schnitt laesst sich rueckgaengig machen", list(win.map.tiles) == before_cut)
        panel.set_brush("klippe")
        pump(app)
    win.undo()
    pump(app, 30)
    check("Klippe laesst sich rueckgaengig machen",
          [win.map.tile_mapping_index(x, 109) for x in range(37, 44)] == previous_)
    panel.set_brush("san")
    check("Klippenfeld verschwindet wieder", not panel.cliffs_box.isVisible())

    # Pipette / eyedropper
    win._terrain_pick(70, 70)
    pump(app)
    check("Pipette übernimmt den Untergrund als Pinsel",
          panel.selected_brush() in ("mud", "roc", "san", "veg", "sno"),
          panel.selected_brush())

    tabs.setCurrentIndex(0)
    pump(app)
    check("Overlay verschwindet mit dem Tab", win._terrain_overlay_item is None)
    check("Geländemodus aus", not win.view.terrain_paint_enabled)

    # Regression: der Gelaendemodus darf das Platzieren nicht dauerhaft
    # abschalten (der Tab-Wechsel hatte die Auswahl geloescht).
    # Regression: terrain mode must not switch off placing for good.
    tabs.setCurrentIndex(0)
    win.list.setCurrentRow(0)
    win._activate_placement()
    pump(app)
    was_active = win._placement_active
    tabs.setCurrentIndex(terrain_idx)
    pump(app, 20)
    check("Geländemodus pausiert das Platzieren", not win._placement_active)
    tabs.setCurrentIndex(0)
    pump(app, 20)
    check("Platzieren ist nach dem Tab-Wechsel wieder aktiv",
          win._placement_active == was_active)
    before = len(win.objects)
    win.on_place(70, 40)
    pump(app)
    check("nach dem Geländemodus lässt sich wieder platzieren",
          len(win.objects) == before + 1, f"({before} -> {len(win.objects)})")


def check_tile_palette(win, app) -> None:
    """Kacheln & Gruppen: Filter nach Boden, Gruppe setzen, Pipette, Rueckgaengig."""
    tabs = win._sidebar_tabs
    tabs.setCurrentIndex(win._terrain_tab_index)
    pump(app, 30)
    tp = win.terrain_panel
    tp.set_brush("mud")
    tp.set_mode("kacheln")
    pump(app)
    pal = tp.palette
    check("Palette sichtbar, Malpinsel verborgen",
          not pal.isHidden() and tp.times_box.isHidden())
    check("Erde gewaehlt -> Palette zeigt Erde", pal._family == "mud", pal._family)
    all_items = [pal.raster.item(i).data(Qt.UserRole) for i in range(pal.raster.count())]
    check("Palette hat Gruppen und Einzelkacheln",
          any(s.group_ for s in all_items) and any(not s.group_ for s in all_items), pal.num.text())
    check("Nur Erde in der Liste", all("mud" in s.family_list for s in all_items))
    check("Erd-Uebergaenge dabei", any(s.kind_name == "uebergang" for s in all_items))
    # Roehren und Lava kennt das Profil nicht -- sie duerfen nicht als Boden
    # erscheinen. #270 = Roehre auf Erde (well0002), #1000 = Lava (well0007).
    from app.panels import tile_palette as _kp
    kind_from = {s.tile_list[0]: s.kind_name for s in _kp.catalog(win.map, win._paint_layers().tm)
               if s.single}
    check("Roehren stehen unter Bauwerk", kind_from.get(270) == "bauwerk", str(kind_from.get(270)))
    check("Lava steht unter Vulkan", kind_from.get(1000) == "vulkan", str(kind_from.get(1000)))
    pal.sort_.setCurrentIndex(pal.sort_.findData("gruppen"))
    pal.search_.setText("mudrock")
    pump(app)
    if check("Suche findet mudrock-Gruppen", pal.raster.count() > 0, pal.num.text()):
        pal.raster.setCurrentRow(0)
        pump(app)
        st = tp.tile_stamp()
        x, y = 150, 150
        previous_ = list(win.map.tiles)
        n_undo = len(win._undo_stack)
        win._terrain_stroke_begin()
        win._terrain_stamp(x, y)
        win._terrain_stroke_finish()
        pump(app)
        x0, y0 = x - (st.width_ - 1) // 2, y - (st.height_ - 1) // 2
        check("Gruppe am Stueck gesetzt",
              all(win.map.tile_mapping_index(x0 + dx, y0 + dy) == st.tile(dx, dy)
                  for dy in range(st.height_) for dx in range(st.width_)))
        check("Ein Rueckgaengig-Eintrag", len(win._undo_stack) == n_undo + 1)
        win._terrain_pick(x0, y0)
        pump(app)
        check("Rechtsklick nimmt die Kachel auf",
              tp.tile_stamp() is not None and tp.tile_stamp().tile_list[0] == st.tile(0, 0))
        win.undo()
        pump(app)
        check("Rueckgaengig stellt die Karte wieder her", list(win.map.tiles) == previous_)
    pal.search_.clear()
    pal.sort_.setCurrentIndex(0)
    check_packages(win, app, tp, pal)
    tp.set_mode("malen")
    pump(app)
    check("Zurueck im Malmodus", not tp.times_box.isHidden())


def check_packages(win, app, tp, pal) -> None:
    """Detail-Pakete: vorhanden, setzen nur Details, eigenes Paket speichern."""
    import packages
    from PySide6.QtWidgets import QInputDialog
    pal.set_family("alle")
    pal.sort_.setCurrentIndex(pal.sort_.findData("pakete"))
    pump(app)
    all_items = [pal.raster.item(i).data(Qt.UserRole) for i in range(pal.raster.count())]
    if not check("Pakete aus den Originalen in der Palette", len(all_items) >= 20, pal.num.text()):
        return
    package = next(s for s in all_items if s.package is not None and s.package.kind_name == "wrack")
    pal.raster.setCurrentRow(all_items.index(package))
    pump(app)
    x, y = 90, 90
    previous_ = list(win.map.tiles)
    win._terrain_stroke_begin()
    win._terrain_stamp(x, y)
    win._terrain_stroke_finish()
    pump(app)
    x0, y0 = x - (package.width_ - 1) // 2, y - (package.height_ - 1) // 2
    r = package.package.raster()
    details_ok = all(win.map.tile_mapping_index(x0 + dx, y0 + dy) == k
                     for dx, dy, k in package.package.parts)
    ground_ok = all(win.map.tiles[win.map.tile_index(x0 + dx, y0 + dy)]
                   == previous_[win.map.tile_index(x0 + dx, y0 + dy)]
                   for dy in range(package.height_) for dx in range(package.width_) if r[dy, dx] < 0)
    check("Paket setzt seine Details", details_ok)
    check("Paket laesst den Boden dazwischen stehen", ground_ok)
    # Eigenes Paket aus dem Bereich speichern
    file_path = packages._own_path()
    existed = file_path.exists()
    old_content = file_path.read_text("utf-8") if existed else None
    orig = QInputDialog.getText
    QInputDialog.getText = staticmethod(lambda *a, **k: ("Smoke-Paket", True))
    try:
        pal.package_btn.setChecked(True)
        win._terrain_stroke_begin()
        win._terrain_stamp(x0 - 1, y0 - 1)
        win._terrain_stamp(x0 + package.width_, y0 + package.height_)
        win._terrain_stroke_finish()
        pump(app)
    finally:
        QInputDialog.getText = orig
    own_list = [p for p in packages.load_data() if p.own_ and p.name == "Smoke-Paket"]
    check("Bereich als Paket gespeichert", len(own_list) == 1)
    if own_list:
        # Im Rahmen koennen auch schon vorhandene Details der Karte liegen --
        # die gesetzten muessen aber alle drin sein.
        from collections import Counter
        saved = Counter(k for _, _, k in own_list[0].parts)
        is_set = Counter(k for _, _, k in package.package.parts)
        check("Gespeichertes Paket enthaelt die gesetzten Details",
              not (is_set - saved), f"{len(own_list[0].parts)} / {len(package.package.parts)}")
        sel = pal.stamp()
        check("Neues Paket ist in der Palette gewaehlt", sel is not None and sel.name == "Smoke-Paket")
    check("Rahmenmodus danach aus", not pal.package_btn.isChecked())
    packages.own_delete("Smoke-Paket")
    if not existed:
        file_path.unlink(missing_ok=True)
    elif old_content is not None:
        file_path.write_text(old_content, "utf-8")
    pal.new_load()
    win.undo()
    pump(app)
    pal.sort_.setCurrentIndex(0)


def check_terrain_strokes(win, app) -> None:
    """Mehrere Malstriche hintereinander -- ueber echte Maus-Ereignisse.

    Direkt `_terrain_stamp()` aufzurufen prueft den Zeichenweg NICHT: der
    Fehler steckte im Loslassen der Maustaste, das den Malmodus abschaltete.

    Several strokes in a row -- via real mouse events. Calling `_terrain_stamp`
    directly does NOT exercise the drawing path: the defect was in the mouse
    release, which switched painting off."""
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    win._mode_set("map")
    pump(app, 40)
    panel = win.terrain_panel
    panel.set_brush("mud")
    panel.set_brush_size(5)
    pump(app)
    if not check("Pinsel für den Maltest gewählt", panel.selected_brush() == "mud"):
        return
    win.view.zoom_default()
    win.view.centerOn(64 * 32, 64 * 32)
    pump(app, 10)

    vp = win.view.viewport()

    def send(etype, x, y):
        buttons = Qt.NoButton if etype == QEvent.MouseButtonRelease else Qt.LeftButton
        app.sendEvent(vp, QMouseEvent(etype, QPointF(x, y), vp.mapToGlobal(QPoint(x, y)),
                                      Qt.LeftButton, buttons, Qt.NoModifier))

    strokes = 0
    for i in range(3):
        before = len(win._undo_stack)
        send(QEvent.MouseButtonPress, 300 + i * 60, 300)
        pump(app, 3)
        send(QEvent.MouseMove, 308 + i * 60, 300)
        pump(app, 3)
        send(QEvent.MouseButtonRelease, 308 + i * 60, 300)
        pump(app, 3)
        if len(win._undo_stack) > before:
            strokes += 1
    check("drei Malstriche nacheinander wirken", strokes == 3, f"({strokes}/3)")
    check("Malmodus bleibt nach dem Loslassen aktiv", win.view.rect_select_enabled)
    check("Cursor bleibt das Malkreuz",
          win.view.cursor().shape() == Qt.CrossCursor)


def check_new_map(win, app) -> None:
    """Erzeugte Karte in den Editor uebernehmen (Dialogweg ohne Dialog)."""
    import mapgen

    # Panel statt Dialog: es haengt in der Seitenleiste und baut die Karte
    # direkt in der grossen Ansicht auf.
    win.new_generated_map()
    pump(app, 20)
    panel = win.newmap_panel
    if not check("Karten-Panel in der Seitenleiste", panel is not None):
        return
    check("Panel als Bereich eingehaengt", win._sidebar_tabs.indexOf(panel) >= 0)
    # Standard ist die gelernte Vorlage (rechnet im Hintergrund); hier wird der
    # klassische Generator geprueft, der sofort fertig ist.
    # The learned template is the default; this checks the classic generator.
    panel.template.setCurrentIndex(panel.template.findData("plains"))
    panel.size_combo.setCurrentIndex(0)          # 64 x 64 -- schnell
    panel.spawns.setValue(2)
    panel._regenerate()
    pump(app, 30)
    check("Panel meldet Kennzahlen", "%" in panel.stats.text(), repr(panel.stats.text()))
    generated = panel.generated()
    params = panel.params()
    if not check("Karte erzeugt", generated is not None):
        return
    check("Karte steht sofort in der Ansicht",
          win.map.width == params.width and win.map.height == params.height)
    panel.keep()
    pump(app, 20)
    check("Panel nach Übernehmen wieder geschlossen", win.newmap_panel is None)
    check("Karte im Editor uebernommen",
          win.map.width == params.width and win.map.height == params.height,
          f"{win.map.width}x{win.map.height}")
    check("Startpunkte gemerkt", len(win.spawn_points) == len(generated.spawns))
    check("Seed im Projekt hinterlegt",
          (win.mapgen_params or {}).get("seed") == params.seed)
    check("erzeugte Karte gilt als bearbeitet", win.map_edited)

    # Vulkane: Lavafelder gehoeren zur Karte, NICHT zu einem Trigger.
    # Volcanoes: lava fields belong to the map, NOT to a trigger.
    trigger_before = len(win.triggers)
    win.new_generated_map()
    pump(app, 20)
    panel2 = win.newmap_panel
    panel2.template.setCurrentIndex(panel2.template.findData("plains"))
    panel2.size_combo.setCurrentIndex(0)
    panel2.volcanoes.setValue(1)
    # editor#50: ohne Schalter keine Lavazone um den Vulkan, der Vulkan bleibt.
    # Without the switch no lava zone around the volcano; the volcano stays.
    check("Lava-Zone um Vulkane: Standard aus", not panel2.volcano_lava.isChecked())
    check("Schalter Lava-Zone sichtbar",
          panel2._row_visible(panel2.volcano_lava))
    panel2._regenerate()
    pump(app, 30)
    check("Vulkan ohne Schalter gesetzt", len(win.volcano_points) == 1,
          str(len(win.volcano_points)))
    check("ohne Schalter keine Lavafelder", len(win.lava_fields) == 0,
          f"{len(win.lava_fields)} Kacheln")
    hash_before = win.terrain_map_bytes()
    panel2.volcano_lava.setChecked(True)
    pump(app, 10)
    check("Schalter an: Lavafelder sofort da", len(win.lava_fields) > 100,
          f"{len(win.lava_fields)} Kacheln")
    check("Schalter aendert das Kartenbild nicht", hash_before is not None and win.terrain_map_bytes() == hash_before)
    panel2.volcano_lava.setChecked(False)
    pump(app, 10)
    check("Schalter aus: Lavafelder wieder weg", len(win.lava_fields) == 0,
          f"{len(win.lava_fields)} Kacheln")
    panel2.volcano_lava.setChecked(True)
    pump(app, 10)
    panel2._regenerate()
    pump(app, 30)
    panel2.keep()
    pump(app, 20)
    check("Vulkan gesetzt", len(win.volcano_points) == 1, str(len(win.volcano_points)))
    check("Lavafelder gefuellt", len(win.lava_fields) > 100, f"{len(win.lava_fields)} Kacheln")
    check("KEIN Ausbruch-Trigger angelegt", len(win.triggers) == trigger_before,
          f"{trigger_before} -> {len(win.triggers)}")
    from codegen import generate_levelmain
    cpp = generate_levelmain(win.build_mission())
    check("SetLavaPossible steht im erzeugten Code",
          cpp.count("SetLavaPossible") == len(win.lava_fields),
          f"{cpp.count('SetLavaPossible')} Aufrufe")
    check("kein SetEruption erzwungen", cpp.count("SetEruption") == 0)

    # Eigenes Menue: Malmodus laedt die Felder und schreibt sie zurueck
    win.edit_lava_fields()
    pump(app, 10)
    check("Lavafeld-Malmodus aktiv", win.view.lava_paint_enabled)
    check("Malmodus laedt die vorhandenen Felder",
          len(win._lava_paint_set) == len(win.lava_fields))
    previous_ = len(win.lava_fields)
    # Freie Stelle suchen statt (20,20) zu raten: liegt dort schon Lava --
    # das haengt davon ab, wo der Vulkan gelandet ist --, waechst die Zahl
    # nicht und der Test schlaegt scheinbar zufaellig fehl.
    # Look for a free spot instead of guessing (20,20): if lava is already
    # there -- which depends on where the volcano landed -- the count does not
    # grow and the test fails seemingly at random.
    free = next(((x, y) for y in range(4, win.map.height - 4)
                 for x in range(4, win.map.width - 4)
                 if (x, y) not in win._lava_paint_set), None)
    if not check("freie Stelle zum Malen gefunden", free is not None):
        return
    win._lava_stamp(free[0], free[1], add=True)
    win._end_lava_paint()
    pump(app, 10)
    check("gemalte Kacheln landen in den Lavafeldern", len(win.lava_fields) > previous_,
          f"{previous_} -> {len(win.lava_fields)}")
    check("Malmodus beendet", not win.view.lava_paint_enabled)
    check("Karte laesst sich schreiben", win.terrain_map_bytes() is not None)
    check("Objekte der Mission ueberlebten den Kartenwechsel", isinstance(win.objects, list))


def check_new_map_resources(win, app) -> None:
    """Ressourcen automatisch setzen (editor#51): Erz-Baken, Magmaschlote,
    Fumarolen als normale Objekte, neu wuerfeln ohne neue Karte, Rueckgaengig,
    config.ini/Projekt, Code (Schlote/Fumarolen, Ertrag nach Schwierigkeit)."""
    import appconfig
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QWidget
    from app import maplib
    if not maplib.resources_available():
        check("Ressourcen: Bibliothek kann Ressourcen setzen", False, maplib.missing_text())
        return
    start_auto = list(win.auto_resources())
    win.new_generated_map()
    pump(app, 20)
    panel = win.newmap_panel
    if not check("Ressourcen: Panel offen", panel is not None):
        return
    for name in ("newmap_res_an", "newmap_res_grid", "newmap_res_erz_anzahl",
                 "newmap_res_selten_anzahl", "newmap_res_schlote_anzahl",
                 "newmap_res_fumarolen_anzahl", "newmap_res_erz_dichte", "newmap_res_erz_reich",
                 "newmap_res_fair", "newmap_res_schwierigkeit", "newmap_res_wuerfeln"):
        check(f"Ressourcen: Objektname {name}", panel.findChild(QWidget, name) is not None)
    check("Ressourcen: in der Gruppe Vulkane & Ressourcen",
          panel._groups["vulkane"][1].isAncestorOf(panel.res_grid))
    panel.res_on.setChecked(True)
    panel.template.setCurrentIndex(panel.template.findData("plains"))
    panel.size_combo.setCurrentIndex(2)          # 128 x 128
    panel.spawns.setValue(2)
    panel.volcanoes.setValue(0)
    for key, value in (("erz_anzahl", 7), ("selten_anzahl", 3), ("schlote_anzahl", 3),
                       ("fumarolen_anzahl", 3)):
        panel.res_fields[key].setValue(value)
    panel._regenerate()
    pump(app, 30)
    auto = win.auto_resources()
    kinds = sorted({(o.map_id, (o.params or {}).get("ore_type")) for o in auto})
    check("Ressourcen: nach dem Erzeugen gesetzt", len(auto) >= 10, f"{len(auto)} Objekte")
    check("Ressourcen: alle vier Arten", len(kinds) == 4, str(kinds))
    check("Ressourcen: normale Objekte (beacon, sichtbar)",
          all(o.kind == "beacon" and o in win.objects and o.items for o in auto))
    check("Ressourcen: Meldung im Panel", "Erz" in panel.res_status.text() or
          "Ore" in panel.res_status.text(), repr(panel.res_status.text()))
    # Bodenregel: Schlote nur auf Fels/Lavafels, Fumarolen nie auf Sand.
    _cells, grounds = maplib.map_cells_grounds(win.map)
    rock = 2 | 8
    def ground_(o):
        return int(grounds[o.tile_y, o.tile_x])
    vents_ok = all(ground_(o) & rock and not ground_(o) & ~rock
                   for o in auto if o.map_id == "mapMagmaVent")
    fum_ok = all(ground_(o) and not ground_(o) & 4 for o in auto if o.map_id == "mapFumarole")
    check("Ressourcen: Schlote auf Fels/Lavafels", vents_ok)
    check("Ressourcen: Fumarolen nicht auf Sand", fum_ok)
    check("Ressourcen: nicht auf Startpunkten",
          all(abs(o.tile_x - x) + abs(o.tile_y - y) > 4 for o in auto for x, y in win.spawn_points))
    map_before = win.map.to_bytes()
    places = sorted((o.tile_x, o.tile_y) for o in auto)
    panel.res_fields["erz_anzahl"].setValue(14)
    pump(app, 5)
    panel.place_resources()
    pump(app, 5)
    n_common = sum(1 for o in win.auto_resources() if (o.params or {}).get("ore_type") == 0)
    check("Ressourcen: Haeufigkeit wirkt ohne neue Karte",
          n_common > 7 and win.map.to_bytes() == map_before, f"{n_common} Erz")
    check("Ressourcen: Wert in config.ini", appconfig.resource_settings()["erz_anzahl"] == 14)
    panel.res_fields["erz_anzahl"].setValue(7)
    panel.place_resources()
    again = sorted((o.tile_x, o.tile_y) for o in win.auto_resources())
    check("Ressourcen: gleicher Seed, gleiche Fundorte", again == places)
    panel.res_reroll.click()
    pump(app, 5)
    rolled = sorted((o.tile_x, o.tile_y) for o in win.auto_resources())
    check("Ressourcen: Neu wuerfeln aendert die Fundorte, nicht die Karte",
          rolled != places and win.map.to_bytes() == map_before)
    panel.res_on.setChecked(False)
    pump(app, 5)
    panel.place_resources()
    check("Ressourcen: Schalter aus entfernt sie", not win.auto_resources())
    check("Ressourcen: Regler aus", not panel.res_grid.isEnabled())
    panel.res_on.setChecked(True)
    panel.res_difficulty.setChecked(True)
    panel.place_resources()
    kept = list(win.auto_resources())
    check("Ressourcen: wieder da", len(kept) >= 10)
    panel.keep()
    pump(app, 20)
    check("Ressourcen: Uebernehmen = ein Rueckgaengig-Schritt",
          win._undo_stack and win._undo_stack[-1][0] == "ressourcen")
    win.undo()
    check("Ressourcen: Rueckgaengig stellt die vorigen wieder her",
          win.auto_resources() == start_auto and not any(o in win.objects for o in kept))
    win.redo()
    check("Ressourcen: Wiederholen setzt sie wieder", win.auto_resources() == kept)
    from codegen import generate_levelmain
    cpp = generate_levelmain(win.build_mission())
    check("Ressourcen: Magmaschlote im Code", "CreateBeacon(mapMagmaVent" in cpp)
    check("Ressourcen: Fumarolen im Code", "CreateBeacon(mapFumarole" in cpp)
    check("Ressourcen: Ertrag nach Schwierigkeit im Code",
          cpp.count("Player[0].Difficulty() - 1") == sum(
              1 for o in kept if o.map_id == "mapMiningBeacon"))
    check("Ressourcen: Einstellungen im Projekt",
          (win._collect_project_data().get("ressourcen") or {}).get("nach_schwierigkeit") == 1)
    # Von Hand verschieben/loeschen wie jedes Objekt. Delete like any object.
    one = kept[0]
    win._mode_set("mission")
    pump(app, 5)
    win.on_remove(one.tile_x, one.tile_y)
    check("Ressourcen: loeschbar", one not in win.objects)
    win.undo()
    check("Ressourcen: Loeschen rueckgaengig", one in win.objects)
    win._mode_set("map")
    pump(app, 5)
    # Menue: neu wuerfeln auf der geladenen Karte, von Hand gesetzte bleiben.
    from app.placed_object import PlacedObject
    hand = PlacedObject("beacon", one.tile_x, one.tile_y, "mapMiningBeacon", (1, 1),
                        "Mining Beacon", 0, {"ore_type": 1, "yield_bars": 0},
                        win._new_object_uid())
    win._delete_object_silent(one)
    win._restore_object_silent(hand)
    act = win.findChild(QAction, "menu_ressourcen")
    check("Ressourcen: Menuepunkt neu wuerfeln", act is not None)
    stats = win.resources_reroll(seed=4711)
    check("Ressourcen: Menue wuerfelt neu", stats is not None and len(win.auto_resources()) >= 10)
    check("Ressourcen: von Hand gesetzte bleiben", hand in win.objects)
    check("Ressourcen: kein Fundort an der Hand-Bake",
          all(max(abs(o.tile_x - hand.tile_x), abs(o.tile_y - hand.tile_y)) > 1
              for o in win.auto_resources()))
    check("Ressourcen: Menue = Rueckgaengig-Schritt", win._undo_stack[-1][0] == "ressourcen")
    # Verwerfen stellt die vorigen Ressourcen wieder her. Discard restores them.
    before = list(win.auto_resources())
    win.new_generated_map()
    pump(app, 20)
    panel = win.newmap_panel
    panel.template.setCurrentIndex(panel.template.findData("plains"))
    panel.size_combo.setCurrentIndex(0)
    panel._regenerate()
    pump(app, 30)
    panel.discard()
    pump(app, 20)
    check("Ressourcen: Verwerfen stellt die vorigen wieder her", win.auto_resources() == before)
    win._delete_object_silent(hand)
    win.resources_swap(win.auto_resources(), [])
    win._clear_undo()


def check_resource_marks(win, app) -> None:
    """Ressourcen auf der Karte erkennbar (editor#57): eigenes Symbol je Art,
    farbige Unterlegung, Ertrag, Tooltip, zoomfeste Marke, Ansicht-Schalter
    und Legende. Nur Anzeige -- Objekte/Mission bleiben gleich."""
    import appconfig
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QGraphicsItem, QGraphicsPixmapItem
    from app import resource_marks as rm
    from app.i18n import tr
    from app.placed_object import PlacedObject
    from codegen import generate_levelmain
    if win.map is None:
        check("Ressourcen-Symbole: Karte geladen", False)
        return
    specs = [("mapMiningBeacon", {"ore_type": 0, "yield_bars": 0, "auto": True}, rm.ERZ, 3),
             ("mapMiningBeacon", {"ore_type": 1, "yield_bars": 2}, rm.SELTEN, 1),
             ("mapMiningBeacon", {"ore_type": -1, "yield_bars": -1}, rm.ERZ_ZUFALL, None),
             ("mapMagmaVent", {"auto": True}, rm.SCHLOT, None),
             ("mapFumarole", {}, rm.FUMAROLE, None)]
    objs = []
    for i, (mid, params, _k, _b) in enumerate(specs):
        o = PlacedObject("beacon", 6 + 4 * i, 6, mid, (1, 1), mid[3:], 0, dict(params),
                         win._new_object_uid())
        win._restore_object_silent(o)
        objs.append(o)
    pump(app, 5)
    check("Ressourcen-Symbole: Art je Objekt",
          [rm.kind_of(o) for o in objs] == [s[2] for s in specs],
          str([rm.kind_of(o) for o in objs]))
    check("Ressourcen-Symbole: Ertrag in Balken",
          [rm.bars_of(o) for o in objs] == [s[3] for s in specs],
          str([rm.bars_of(o) for o in objs]))
    images = [rm.icon_pixmap(k, 40).toImage() for k in rm.KINDS]
    check("Ressourcen-Symbole: fuenf verschiedene Symbole",
          all(images[i] != images[j] for i in range(5) for j in range(i + 1, 5)))
    def parts(o, tag):
        return [it for it in o.items if it.data(0) == tag]
    check("Ressourcen-Symbole: Symbol und Unterlegung je Objekt",
          all(parts(o, "ress_symbol") and parts(o, "ress_unterlage") for o in objs))
    marks = [parts(o, "marke") for o in objs]
    check("Ressourcen-Symbole: Marke ist zoomfestes Symbol",
          all(m and isinstance(m[0], QGraphicsPixmapItem)
              and m[0].flags() & QGraphicsItem.ItemIgnoresTransformations for m in marks))
    colors = {rm.COLORS[k].name() for k in rm.KINDS}
    check("Ressourcen-Symbole: Farben verschieden", len(colors) == 5, str(colors))
    tips = [parts(o, "ress_symbol")[0].toolTip() for o in objs]
    check("Ressourcen-Symbole: Tooltip Art", all(tr(f"ressourcen.art_{s[2]}") in tip
                                                 for s, tip in zip(specs, tips)), str(tips))
    check("Ressourcen-Symbole: Tooltip automatisch/von Hand",
          tr("ressourcen.auto") in tips[0] and tr("ressourcen.hand") in tips[1]
          and tr("ressourcen.auto") in tips[3])
    check("Ressourcen-Symbole: Tooltip Ertrag",
          tr("ressourcen.ertrag_balken", n=3) in tips[0]
          and tr("ressourcen.ertrag_zufall") in tips[2]
          and tr("ressourcen.ertrag", ertrag="").strip() not in tips[3], str(tips))
    objs[0].params["yield_by_difficulty"] = True
    win._redraw_object(objs[0])
    check("Ressourcen-Symbole: Tooltip nach Schwierigkeit",
          tr("ressourcen.ertrag_schwierigkeit", ertrag=tr("ressourcen.ertrag_balken", n=3))
          in parts(objs[0], "ress_symbol")[0].toolTip())
    # Zoom: weit draussen die Marke, 1:1 das Symbol. Zoom: mark far out, icon at 1:1.
    win.view.zoom_fit()
    pump(app, 5)
    far = win.view.tile_screen_px()
    check("Ressourcen-Symbole: herausgezoomt Marke sichtbar",
          all(m[0].isVisible() for m in marks), f"Kachel={far:.1f}px")
    win.view.zoom_default()
    pump(app, 5)
    check("Ressourcen-Symbole: 1:1 Symbol statt Marke",
          all(parts(o, "ress_symbol")[0].isVisible() and not parts(o, "marke")[0].isVisible()
              for o in objs))
    # Nur Anzeige: Mission unveraendert. Display only: same mission code.
    cpp = generate_levelmain(win.build_mission())
    # Ansicht-Schalter Symbole. View toggle.
    act = win.findChild(QAction, "menu_ressourcen_symbole")
    if check("Ressourcen-Symbole: Menuepunkt Ansicht", act is not None and act.isCheckable()):
        act.setChecked(False)
        pump(app, 5)
        check("Ressourcen-Symbole: aus = alte Darstellung",
              not any(parts(o, "ress_symbol") for o in objs)
              and appconfig.show_resource_icons() is False)
        check("Ressourcen-Symbole: Mission gleich ohne Symbole",
              generate_levelmain(win.build_mission()) == cpp)
        act.setChecked(True)
        pump(app, 5)
        check("Ressourcen-Symbole: wieder an",
              all(parts(o, "ress_symbol") for o in objs) and appconfig.show_resource_icons())
    leg = win.findChild(QAction, "menu_ressourcen_legende")
    if check("Ressourcen-Legende: Menuepunkt Ansicht", leg is not None and leg.isCheckable()):
        was = leg.isChecked()
        leg.setChecked(True)
        pump(app, 10)
        box = win.view.bottom_right
        vp = win.view.viewport().geometry()
        check("Ressourcen-Legende: sichtbar unten rechts",
              box is not None and box.isVisible() and box.geometry().right() <= vp.right()
              and box.geometry().right() > vp.center().x()
              and box.geometry().bottom() <= vp.bottom(),
              f"{box.geometry() if box else None} in {vp}")
        check("Ressourcen-Legende: Wert in config.ini", appconfig.show_resource_legend())
        leg.setChecked(False)
        pump(app, 5)
        check("Ressourcen-Legende: aus", not box.isVisible()
              and not appconfig.show_resource_legend())
        leg.setChecked(was)
    for o in objs:
        win._delete_object_silent(o)
    pump(app, 5)


def check_new_map_layout(win, app) -> None:
    """Panel Neue Karte aufgeraeumt (editor#52): oben fest Groesse/Vorlage/Seed,
    einklappbare Gruppen mit gemerktem Zustand, unten fest Vorschau und Knoepfe,
    auch bei kleiner Fensterhoehe bedienbar.

    Tidied New map panel: fixed top, collapsible groups remembered in
    config.ini, fixed bottom, usable at a small window height."""
    import appconfig
    from PySide6.QtWidgets import QLabel, QWidget
    saved = appconfig._load()
    before = (saved.get("ui", "neue_karte_offen")
              if saved.has_option("ui", "neue_karte_offen") else None)
    win.new_generated_map()
    pump(app, 20)
    panel = win.newmap_panel
    if not check("Neue Karte: Panel fuer den Aufbau", panel is not None):
        return
    names = ["newmap_size", "newmap_template", "newmap_seed", "newmap_dice",
             "newmap_scroll", "newmap_bottom", "newmap_keep", "newmap_discard",
             "newmap_good", "newmap_stop", "newmap_progress", "newmap_preview",
             "newmap_stats", "newmap_info_toggle", "newmap_info_copy"]
    keys = ["gelaende", "formen", "spieler", "vulkane", "rechnen"]
    names += [f"newmap_gruppe_{k}" for k in keys]
    missing = [n for n in names if panel.findChild(QWidget, n) is None]
    check("Neue Karte: Objektnamen der Bedienelemente", not missing, str(missing))
    inner = panel.scroll.widget()

    def in_scroll(w):
        return inner.isAncestorOf(w)
    check("Neue Karte: Groesse/Vorlage/Seed oben fest (nicht im Scrollbereich)",
          not any(in_scroll(w) for w in (panel.size_combo, panel.template, panel.seed)))
    check("Neue Karte: Knoepfe/Vorschau unten fest (nicht im Scrollbereich)",
          not any(in_scroll(w) for w in (panel.keep_btn, panel.cancel_btn, panel.net_good,
                                         panel.net_image, panel.net_bar, panel.stats)))
    check("Neue Karte: Regler in den Gruppen",
          all(in_scroll(w) for w in (panel.mix_sliders["mud"], panel.cliffs, panel.spawns,
                                     panel.volcano_lava, panel.net_threads, panel.net_device)))
    # Gruppen einklappen, Zustand in der config.ini, beim naechsten Oeffnen gleich.
    # Collapse groups; state in config.ini, same on the next open.
    panel.set_group_open("formen", False)
    panel.set_group_open("vulkane", True)
    panel.set_group_open("info", True)
    pump(app, 5)
    check("Neue Karte: zugeklappte Gruppe verbirgt ihre Regler",
          not panel.cliffs.isVisibleTo(panel) and panel.volcano_lava.isVisibleTo(panel))
    stored = appconfig.newmap_open_groups()
    check("Neue Karte: Gruppenzustand in config.ini",
          "formen" not in stored and {"vulkane", "info", "gelaende"} <= stored, str(sorted(stored)))
    panel.discard()
    pump(app, 20)
    win.new_generated_map()
    pump(app, 20)
    panel = win.newmap_panel
    check("Neue Karte: Gruppenzustand beim Wiederoeffnen",
          not panel.group_open("formen") and panel.group_open("vulkane")
          and panel.group_open("info"))
    # Klassischer Generator: Rechnen und Rechendetails weg, Zeilen wie bisher.
    # Classic generator: computation group and details hidden.
    panel.template.setCurrentIndex(panel.template.findData("plains"))
    panel._timer.stop()
    pump(app, 5)
    check("Neue Karte: Rechnen nur beim gelernten Generator",
          not panel.findChild(QWidget, "newmap_gruppe_rechnen").isVisibleTo(panel)
          and not panel.info_toggle.isVisibleTo(panel))
    check("Neue Karte: klassische Zeilen sichtbar",
          panel._row_visible(panel.roughness) and panel._row_visible(panel.volcanoes)
          and not panel._row_visible(panel.lava_rock))
    # Prozentanzeigen einheitlich. Uniform percentage labels.
    panel.cliffs.setValue(12)
    panel._timer.stop()
    box = panel._row_box[panel.cliffs]
    texts = [l.text() for l in box.findChildren(QLabel)]
    check("Neue Karte: Prozentanzeige an Reglern", "12 %" in texts, str(texts))
    # Kleine Fensterhoehe: Uebernehmen/Verwerfen bleiben im Panel sichtbar.
    # Small window height: keep/discard stay visible inside the panel.
    size_before = win.size()
    win.resize(size_before.width(), 560)
    pump(app, 30)

    def shown(w):
        if not w.isVisibleTo(panel):
            return False
        top_left = w.mapTo(panel, w.rect().topLeft())
        bottom_right = w.mapTo(panel, w.rect().bottomRight())
        return panel.rect().contains(top_left) and panel.rect().contains(bottom_right)
    check("Neue Karte: kleine Fensterhoehe, Knoepfe sichtbar",
          shown(panel.keep_btn) and shown(panel.cancel_btn) and shown(panel.seed),
          f"Panelhoehe {panel.height()}")
    win.resize(size_before)
    pump(app, 20)
    panel.discard()
    pump(app, 20)
    cp = appconfig._load()
    if before is None:
        cp.remove_option("ui", "neue_karte_offen")
    else:
        cp.set("ui", "neue_karte_offen", before)
    appconfig._save(cp)


def check_new_map_templates(win, app) -> None:
    """Jede Vorlage in 64, 128 und 256 ueber das Panel; gelernt mit Fortschritt und Abbruch.

    Every template in 64, 128 and 256 through the panel; learned with progress
    and cancel."""
    import time
    from app import maplib
    from app.i18n import tr as _tr
    win.new_generated_map()
    pump(app, 20)
    panel = win.newmap_panel
    if not check("Karten-Panel fuer die Vorlagen", panel is not None):
        return
    sizes = {(64, 64): None, (128, 128): None, (256, 256): None}
    for i in range(panel.size_combo.count()):
        if panel.size_combo.itemData(i) in sizes:
            sizes[panel.size_combo.itemData(i)] = i

    def wait_(seconds=120):
        end_part = time.time() + seconds
        while panel._worker is not None and time.time() < end_part:
            pump(app, 5)
            time.sleep(0.02)
        pump(app, 10)
        return panel._worker is None

    for k in range(panel.template.count()):
        template = panel.template.itemData(k)
        panel.template.setCurrentIndex(k)
        pump(app, 5)
        for (w, h), idx in sizes.items():
            panel._timer.stop()
            panel.size_combo.setCurrentIndex(idx)
            panel._timer.stop()
            panel._result = None
            wait_()                    # eine geplante Rechnung zu Ende laufen lassen
            panel._timer.stop()
            panel._result = None
            state = []
            if panel._is_net():
                panel.net_bar.valueChanged.connect(state.append)
            panel._regenerate()
            done = wait_()
            if panel._is_net():
                panel.net_bar.valueChanged.disconnect(state.append)
            gen = panel.generated()
            check(f"Panel: {template} {w}x{h}", done and gen is not None
                  and gen.tiles.shape == (h, w) and win.map.width == w,
                  repr(panel.stats.text())[:120])
            if panel._is_net():
                check(f"Panel: {template} {w}x{h} Fortschrittsbalken bis 100",
                      state and max(state) == 100, f"{len(state)} Stufen")
    # Abbruch: gelernte Vorlage starten und gleich stoppen.
    # Cancel: start the learned template and stop it right away.
    if maplib.learned_available():
        panel.template.setCurrentIndex(panel.template.findData("netz"))
        panel._timer.stop()
        panel.size_combo.setCurrentIndex(sizes[(256, 256)])
        panel._timer.stop()
        panel._result = None
        wait_()
        panel._timer.stop()
        panel._regenerate()
        pump(app, 5)
        check("Panel: Stopp-Knopf waehrend der Rechnung frei", panel.net_stop.isEnabled())
        panel._net_cancel()
        wait_(30)
        check("Panel: Abbruch beendet die Rechnung ohne Karte",
              panel._worker is None and panel._result is None
              and panel.stats.text() == _tr("newmap.netz_abgebrochen"),
              repr(panel.stats.text()))
    panel.discard()
    pump(app, 20)


def check_coarse_map(win, app) -> None:
    """Grobe Karte (editor#19): Skizze in der grossen Ansicht, waehrend die
    fertige Karte rechnet; Ersetzen, Abbruch und Groessenwechsel sauber. Die
    Karte wird aus genau dieser Skizze gemalt (editor#25), bitgleich.

    Rough map: the sketch in the main view while the finished map is computed;
    clean replace, cancel and size change."""
    import time
    import numpy as np
    from app import maplib
    from app.common import SCENE_TILE
    if not maplib.learned_available():
        print("  (grobe Karte uebersprungen: kein gelernter Generator)")
        return
    win.new_generated_map()
    pump(app, 20)
    panel = win.newmap_panel
    if not check("Grobe Karte: Panel offen", panel is not None):
        return
    idx = {panel.size_combo.itemData(i): i for i in range(panel.size_combo.count())}

    def wait_(cond_, seconds=180):
        end_part = time.time() + seconds
        while not cond_() and time.time() < end_part:
            pump(app, 3)
            time.sleep(0.01)
        pump(app, 5)
        return cond_()

    def compute(seed, size=(128, 128)):
        """Neue Rechnung starten (ohne Timer) und auf die grobe Karte warten."""
        panel._timer.stop()
        panel.size_combo.setCurrentIndex(idx[size])
        panel.seed.setValue(seed)
        panel._timer.stop()
        panel._regenerate()
        return wait_(lambda: win.coarse_map_active() or panel._worker is None)

    panel.template.setCurrentIndex(panel.template.findData("netz"))
    panel._timer.stop()
    wait_(lambda: panel._worker is None)
    compute(4711)
    wait_(lambda: panel._worker is None)
    check("Grobe Karte: erste Karte fertig, keine Vorschau mehr",
          panel._result is not None and not win.coarse_map_active())
    map1 = win.map.to_bytes()
    undo1 = len(win._undo_stack or [])

    # 1) Ersetzen: grobe Karte erscheint, die Karte selbst bleibt unberuehrt.
    to_see = compute(4712)
    check("Grobe Karte: erscheint vor der fertigen Karte", to_see and win.coarse_map_active())
    gk = win._coarse_map or {}
    item = gk.get("item")
    check("Grobe Karte: deckt die ganze Karte ab",
          item is not None and abs(item.sceneBoundingRect().width() - 128 * SCENE_TILE) < 1
          and abs(item.sceneBoundingRect().height() - 128 * SCENE_TILE) < 1,
          repr(item.sceneBoundingRect() if item is not None else None))
    check("Grobe Karte: alte Karte ausgeblendet",
          win._map_item is not None and not win._map_item.isVisible())
    check("Grobe Karte: Karte darunter unveraendert", win.map.to_bytes() == map1)
    check("Grobe Karte: Uebernehmen gesperrt", not panel.keep_btn.isEnabled())
    check("Grobe Karte: Fortschritt im Text", "%" in panel.stats.text(), repr(panel.stats.text()))
    win._terrain_stamp(10, 10)          # muss abgewiesen werden / must be refused
    check("Grobe Karte: Gelaende malen gesperrt", win.map.to_bytes() == map1)
    win.view.resetTransform()
    win.view.scale(3.0, 3.0)
    win.view.centerOn(40 * SCENE_TILE, 50 * SCENE_TILE)
    zoom = win.view.transform().m11()
    wait_(lambda: panel._worker is None)
    map2 = win.map.to_bytes()
    check("Grobe Karte: durch die fertige ersetzt",
          not win.coarse_map_active() and map2 != map1 and panel._result is not None
          and win._map_item is not None and win._map_item.isVisible())
    check("Grobe Karte: Ausschnitt bleibt beim Ersetzen",
          abs(win.view.transform().m11() - zoom) < 1e-6, f"{win.view.transform().m11()} / {zoom}")
    check("Grobe Karte: Rueckgaengig-Verlauf unberuehrt", len(win._undo_stack or []) == undo1)

    # 2) Abbruch: grobe Karte weg, die Karte davor wieder sichtbar.
    compute(4713)
    check("Grobe Karte: vor dem Abbruch sichtbar", win.coarse_map_active())
    panel._net_cancel()
    wait_(lambda: panel._worker is None, 60)
    check("Grobe Karte: Abbruch stellt die Karte davor wieder her",
          not win.coarse_map_active() and win.map.to_bytes() == map2
          and win._map_item.isVisible(), repr(panel.stats.text()))

    # 2b) Neustart nach dem Abbruch (editor#25): dieselbe Skizze wird weiter-
    # verwendet, die Bibliothek malt daraus; Karte = direkt erzeugte Karte.
    # Restart after cancel reuses the sketch; the map equals the direct one.
    old_sketch = panel._sketch[1] if panel._sketch else None
    check("Aus Skizze: Skizze aufgehoben (Bibliothek malt daraus)",
          old_sketch is not None and old_sketch.learned is not None
          and old_sketch.level_ == "schnell")
    panel._timer.stop()
    panel._regenerate()
    check("Aus Skizze: Neustart nimmt die Skizze von vorher",
          panel._worker is not None and panel._worker.sketch_ is old_sketch)
    wait_(lambda: panel._worker is None)
    direct = maplib.generate_map_learned(panel.params(), "schnell", 0)
    check("Aus Skizze: fertige Karte = direkt erzeugte Karte (bitgleich)",
          panel._result is not None and np.array_equal(panel._result.tiles, direct.tiles)
          and not win.coarse_map_active())
    map3 = win.map.to_bytes()
    # 2c) "Gut erzeugen" fuer dieselbe Karte: eigene Skizze (float-Netze), keine
    # grobe Karte darueber, Karte = direkt mit "gut".
    # "Good" for the same map: its own float sketch, no rough map on top.
    panel._net_start("gut")
    check("Aus Skizze: gut rechnet eine eigene Skizze",
          panel._worker is not None and panel._worker.sketch_ is None)
    wait_(lambda: panel._worker is None)
    direct_good = maplib.generate_map_learned(panel.params(), "gut", 0)
    check("Aus Skizze: gut = direkt erzeugte Karte (bitgleich)",
          panel._result is not None and np.array_equal(panel._result.tiles, direct_good.tiles)
          and panel._sketch[1].level_ == "gut" and win.map.to_bytes() != map3)

    # 2d) Rechnen auf automatisch / CPU / GPU (editor#41): Auswahl in config.ini
    # gemerkt, Anzeige was benutzt wurde, gleiche Karte auf CPU und GPU.
    # Compute on: kept in config.ini, shows what was used, same map either way.
    import appconfig
    check("Rechnen auf: drei Eintraege, Vorgabe aus config.ini",
          panel.net_device.count() == 3
          and panel.net_device.currentData() == appconfig.compute_device())
    check("Rechnen auf: Anzeige nach gut (CPU)",
          "CPU" in panel.net_device_used.text(), repr(panel.net_device_used.text()))
    old_device = panel.net_device.currentData()
    maps_device = {}
    for d in (1, 2):
        panel.net_device.setCurrentIndex(panel.net_device.findData(d))
        check(f"Rechnen auf {d}: in config.ini gemerkt", appconfig.compute_device() == d)
        panel._net_start("schnell")
        wait_(lambda: panel._worker is None)
        maps_device[d] = None if panel._result is None else panel._result.tiles.copy()
        shown = panel.net_device_used.text()
        check(f"Rechnen auf {d}: Anzeige", ("CPU" in shown) if d == 1
              else ("GPU " in shown or "CPU (" in shown), repr(shown))
    check("Rechnen auf: CPU und GPU gleiche Karte",
          maps_device[1] is not None and maps_device[2] is not None
          and np.array_equal(maps_device[1], maps_device[2]))
    # 2e) Skizze auf der GPU, dann Malen aus ihr mit CPU im selben Prozess
    # (editor#44, OML oml#22): Anzeige und Zeitprotokoll aus den tatsaechlichen
    # Netzlaeufen -> CPU, 0 GPU-Laeufe, gleiche Karte.
    # Sketch on the GPU, then painting from it on the CPU: shows CPU, no GPU runs.
    gpu = bool(maplib.gpu_name())
    panel.net_device.setCurrentIndex(panel.net_device.findData(2))
    panel._sketch = None
    panel._net_start("schnell")
    wait_(lambda: panel._worker is None)
    gpu_sketch = panel._sketch[1] if panel._sketch else None
    shown = panel.net_device_used.text()
    check("Skizze GPU: Netzlaeufe der Skizze auf der GPU, wenn eine da ist",
          gpu_sketch is not None and gpu_sketch.net_runs is not None
          and (gpu_sketch.net_runs[0] > 0) == gpu, repr(gpu_sketch and gpu_sketch.net_runs))
    check("Skizze GPU: Anzeige", ("GPU " in shown) if gpu else ("CPU (" in shown), repr(shown))
    panel.net_device.setCurrentIndex(panel.net_device.findData(1))
    panel._net_start("schnell")
    check("Skizze GPU, Malen CPU: Skizze weiterverwendet",
          panel._worker is not None and panel._worker.sketch_ is gpu_sketch)
    worker = panel._worker
    wait_(lambda: panel._worker is None)
    shown = panel.net_device_used.text()
    runs = None if panel._result is None else panel._result.net_runs
    check("Skizze GPU, Malen CPU: Anzeige CPU", "CPU" in shown and "GPU" not in shown, repr(shown))
    check("Skizze GPU, Malen CPU: 0 GPU-Laeufe", runs is not None and runs[0] == 0 and runs[1] > 0,
          repr(runs))
    notes = "\n".join(worker.log.notes) if worker.log is not None else ""
    check("Skizze GPU, Malen CPU: Zeitprotokoll", "Gerechnet auf: CPU" in notes
          and "Netzlaeufe Malen: GPU 0," in notes, repr(notes[-300:]))
    check("Skizze GPU, Malen CPU: gleiche Karte",
          panel._result is not None and np.array_equal(panel._result.tiles, maps_device[1]))
    # 2f) Hash der fertigen Karte und Zeiten (editor#45): unter 'Gerechnet auf',
    # markierbar, Kopieren-Knopf, Hash-Zeile im Zeitprotokoll; weiterverwendete
    # Skizze -> "Skizze weiterverwendet". Map hash and timings below 'Computed on'.
    from app.i18n import tr as _tr
    info = panel.net_info.text()
    want_hash = maplib.map_hash(panel._result.tiles) if panel._result is not None else "?"
    check("Info: Hash der Karte (16 Hex) und gesamt, Skizze weiterverwendet",
          len(worker.map_hash) == 16 and worker.map_hash == want_hash
          and _tr("newmap.info_hash", hash=want_hash) in info
          and _tr("newmap.info_skizze_weiter") in info and worker.sketch_seconds is None
          and _tr("newmap.info_gesamt", s="#").split("#")[0] in info, repr(info))
    check("Info: Zeitprotokoll mit Hash-Zeile", f"Hash: {worker.map_hash}" in notes, repr(notes[-200:]))
    check("Info: markierbar", bool(panel.net_info.textInteractionFlags() & Qt.TextSelectableByMouse))
    check("Info: gleiche Karte GPU/CPU -> gleicher Hash",
          maps_device[2] is not None and maplib.map_hash(maps_device[2]) == worker.map_hash)
    panel._sketch = None
    panel._net_start("schnell")
    worker = panel._worker
    wait_(lambda: panel._worker is None)
    info = panel.net_info.text()
    check("Info: frische Skizze -> Skizzenzeit und gesamt",
          worker.sketch_seconds is not None and worker.sketch_seconds > 0
          and _tr("newmap.info_skizze_weiter") not in info
          and _tr("newmap.info_skizze", s=panel._seconds(worker.sketch_seconds)) in info, repr(info))
    QApplication.clipboard().clear()
    check("Info: Kopieren-Knopf aktiv", panel.net_info_copy.isEnabled())
    panel.net_info_copy.click()
    clip = QApplication.clipboard().text()
    check("Info: Kopieren legt Rechenort, Hash und Zeiten ab",
          worker.map_hash in clip and panel.net_device_used.text() in clip, repr(clip))
    panel.net_device.setCurrentIndex(panel.net_device.findData(old_device))

    # 3) Andere Groesse, dann Abbruch: Szene wieder auf Kartengroesse.
    compute(4714, (256, 256))
    large = win.scene.sceneRect().width()
    panel._net_cancel()
    wait_(lambda: panel._worker is None, 60)
    check("Grobe Karte: Groessenwechsel und zurueck",
          abs(large - 256 * SCENE_TILE) < 1
          and abs(win.scene.sceneRect().width() - win.map.width * SCENE_TILE) < 1
          and win.map.width == 128, f"{large} / {win.scene.sceneRect().width()}")

    # 4) Verwerfen waehrend der Rechnung: nichts bleibt liegen.
    compute(4715)
    panel.discard()
    pump(app, 20)
    check("Grobe Karte: Verwerfen raeumt auf",
          win.newmap_panel is None and not win.coarse_map_active())


def check_terrain_save(win, app) -> None:
    """Bearbeitete Karte speichern, Mission neu oeffnen, Aenderung pruefen."""
    import shutil
    import tempfile

    folder = Path(tempfile.mkdtemp(prefix="op2_ui_smoke_"))
    try:
        win.mission_name = "Terrain Smoke"
        win._sidebar_tabs.setCurrentIndex(win._terrain_tab_index)
        pump(app, 40)
        panel = win.terrain_panel
        panel.set_brush("mud")
        panel.set_brush_size(5)
        pump(app)
        if not check("Pinsel für den Speichertest gewählt",
                     panel.selected_brush() == "mud"):
            return
        pump(app)
        x, y = 50, 50
        win._terrain_stamp(x, y)
        pump(app)
        edited = win.map.tiles[win.map.tile_index(x, y)]
        old_name = win.map.__class__ and win.map_name

        check("Mission gespeichert", win._save_to_folder(folder))
        pump(app, 40)
        check("Karte bekam einen eigenen Dateinamen", win.map_name != old_name,
              f"{old_name} -> {win.map_name}")
        check("bearbeitete Karte liegt im Missionsordner",
              (folder / win.map_name).is_file())
        cpp = (folder / "mission.cpp").read_text(encoding="utf-8", errors="replace")
        check("mission.cpp verweist auf die eigene Karte", win.map_name in cpp)

        win.open_project(str(folder / "mission.op2proj"))
        pump(app, 60)
        check("Geländeänderung überlebt Speichern + Öffnen",
              win.map.tiles[win.map.tile_index(x, y)] == edited,
              f"0x{win.map.tiles[win.map.tile_index(x, y)]:08X} vs 0x{edited:08X}")
    finally:
        win._sidebar_tabs.setCurrentIndex(0)
        pump(app)
        shutil.rmtree(folder, ignore_errors=True)


def check_map_beside_dll(win, app) -> None:
    """editor#31: Projekte standardmaessig unter OPU/base/maps; beim Bauen
    liegt die Karte (auch eine ungespeicherte Aenderung) neben jeder DLL.

    Projects default to OPU/base/maps; after a build the map (including an
    unsaved edit) sits next to every DLL copy. Runs in a temp folder only."""
    import shutil
    import tempfile
    import app.window_build as wb
    from app.common import CONTENT_ROOT, ROOT
    import os
    from app.i18n import tr

    expected = CONTENT_ROOT / "base" / "maps"
    if not expected.is_dir():
        expected = ROOT / "missions"
    check("Projekt-Vorgabeordner OPU/base/maps (sonst missions/)",
          win._missions_dir() == expected, str(win._missions_dir()))

    tmp = Path(tempfile.mkdtemp(prefix="op2_ui_smoke_dll_"))
    old = (wb.CONTENT_ROOT, wb.QMessageBox, win.output_dir, win.mission_folder,
           getattr(win, "_worker", None), getattr(win, "_progress", None))

    class _Box:
        Information = 0
        shown: list = []

        @staticmethod
        def information(*a, **k):
            _Box.shown.append(("info", a))

        @staticmethod
        def warning(*a, **k):
            _Box.shown.append(("warning", a))

    class _Closes:
        def close(self):
            pass

    try:
        folder = tmp / "missions" / "Karte_neben_DLL"
        opu, out = tmp / "OPU", tmp / "ausgabe"
        opu.mkdir()
        win.mission_name = "Karte neben DLL"
        win.map_edited = True
        check("Projekt außerhalb des Spiels gespeichert", win._save_to_folder(folder))
        pump(app)
        saved = (folder / win.map_name).read_bytes()
        # Nach dem Speichern noch etwas aendern: der Bau muss die neue Fassung
        # mitnehmen. Change something after saving; the build must take it.
        i = win.map.tile_index(20, 20)
        win.map.tiles[i] = win.map.tiles[i] ^ 0x20
        wb.CONTENT_ROOT, wb.QMessageBox = opu, _Box
        win.output_dir = str(out)
        win._worker = type("W", (), {"op2ki_dll": None})()
        win._progress = _Closes()
        dll = tmp / "gebaut.dll"
        dll.write_bytes(b"MZ")
        win._build_ok(str(dll))
        pump(app)
        now = win.map.to_bytes()
        for d in (out, opu):
            check(f"DLL und Karte liegen zusammen in {d.name}",
                  (d / win.dll_name).is_file() and (d / win.map_name).is_file())
            check(f"Karte in {d.name} ist der ungespeicherte Stand",
                  (d / win.map_name).is_file() and (d / win.map_name).read_bytes() == now
                  and now != saved)
        check("Bauen ohne Kopierfehler", not any(k == "warning" for k, _ in _Box.shown),
              str(_Box.shown))

        # editor#62: gesperrte Ziele (laufendes Outpost 2) und gleiche Dateien.
        # Sperre simuliert ueber target_locked, Rueckfrage ueber _ask_copy_retry.
        # Locked targets (running Outpost 2) and identical files.
        import app.mission_project as mp
        ki = tmp / "op2ki.dll"
        ki.write_bytes(b"MZ-op2ki")
        win._worker = type("W", (), {"op2ki_dll": str(ki)})()
        win._build_ok(str(dll))
        pump(app)
        check("op2ki.dll neben jeder DLL",
              all((d / "op2ki.dll").read_bytes() == b"MZ-op2ki" for d in (out, opu)))
        locked_now: set = set()
        asked: list = []
        answers: list = []
        real_locked, real_ask = mp.target_locked, win._ask_copy_retry
        mp.target_locked = lambda p: Path(p).name in locked_now or real_locked(p)

        def _ask(lst):
            asked.append([Path(x).name for x in lst])
            ok = answers.pop(0) if answers else False
            if ok:
                locked_now.clear()
            return ok
        win._ask_copy_retry = _ask
        try:
            # Gleiche op2ki.dll, aber gesperrt: nichts zu kopieren, keine Meldung.
            # Same op2ki.dll but locked: nothing to copy, no message.
            locked_now.add("op2ki.dll")
            _Box.shown.clear()
            win._build_ok(str(dll))
            pump(app)
            check("Gleiche op2ki.dll gesperrt: kein Kopieren, keine Meldung",
                  not asked and not any(k == "warning" for k, _ in _Box.shown),
                  f"{asked} {_Box.shown}")
            # Neue Missions-DLL + geaenderte Karte, Missions-DLL gesperrt:
            # Meldung, und gar nichts wird kopiert (auch die Karte nicht).
            # New mission DLL + changed map, DLL locked: message, nothing copied.
            locked_now.add(win.dll_name)
            dll.write_bytes(b"MZ-neu")
            before_map = (opu / win.map_name).read_bytes()
            i = win.map.tile_index(21, 21)
            win.map.tiles[i] = win.map.tiles[i] ^ 0x20
            win._build_ok(str(dll))
            pump(app)
            check("Gesperrte Missions-DLL: Meldung mit Erneut versuchen",
                  len(asked) == 1 and win.dll_name in asked[0], str(asked))
            check("Gesperrt: kein halbes Kopieren",
                  (opu / win.dll_name).read_bytes() == b"MZ"
                  and (out / win.dll_name).read_bytes() == b"MZ"
                  and (opu / win.map_name).read_bytes() == before_map)
            check("Gesperrt: Statuszeile nennt die Sperre",
                  win.statusBar().currentMessage() == tr("window.status_copy_locked"),
                  win.statusBar().currentMessage())
            # Erneut versuchen, nachdem Outpost 2 geschlossen ist: alles kopiert.
            # Retry after closing Outpost 2: everything copied.
            locked_now.update({win.dll_name, "op2ki.dll"})
            asked.clear()
            answers.append(True)
            win._build_ok(str(dll))
            pump(app)
            check("Erneut versuchen kopiert alles",
                  len(asked) == 1
                  and all((d / win.dll_name).read_bytes() == b"MZ-neu" for d in (out, opu))
                  and (opu / win.map_name).read_bytes() == win.map.to_bytes()
                  and (opu / win.map_name).read_bytes() != before_map, str(asked))
            check("Kopierfehler-Meldung bleibt aus",
                  not any(k == "warning" for k, _ in _Box.shown), str(_Box.shown))
        finally:
            mp.target_locked, win._ask_copy_retry = real_locked, real_ask
        # Echte Sperre der Hilfsfunktion: schreibgeschuetzte Datei (nicht als root).
        # Real check of the helper: read-only file (not as root).
        if hasattr(os, "geteuid") and os.geteuid() != 0:
            ro = tmp / "nur_lesen.dll"
            ro.write_bytes(b"x")
            ro.chmod(0o444)
            check("target_locked erkennt schreibgeschuetzte Datei",
                  mp.target_locked(ro) and not mp.target_locked(tmp / "fehlt.dll"))
            ro.chmod(0o644)
    finally:
        (wb.CONTENT_ROOT, wb.QMessageBox, win.output_dir, win.mission_folder,
         win._worker, win._progress) = old
        shutil.rmtree(tmp, ignore_errors=True)


def check_map_menu(win, app) -> None:
    """editor#32: Mission-Einstellungen haben kein Kartenfeld mehr -- OK laesst
    die offene Karte stehen. Karten kommen ueber Datei > Karte oeffnen /
    speichern / speichern unter. Laeuft nur im Temp-Ordner.

    The settings dialog has no map field any more; OK keeps the open map.
    Maps go through File > Open / Save / Save map as. Temp folder only."""
    import shutil
    import tempfile
    from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox
    from app.dialogs.setup import MissionSetupDialog

    tmp = Path(tempfile.mkdtemp(prefix="op2_ui_smoke_map32_"))
    saved_cls = {
        (MissionSetupDialog, "exec"): MissionSetupDialog.exec,
        (QFileDialog, "getSaveFileName"): QFileDialog.getSaveFileName,
        (QFileDialog, "getOpenFileName"): QFileDialog.getOpenFileName,
        (QInputDialog, "getItem"): QInputDialog.getItem,
        (QMessageBox, "question"): QMessageBox.question,
        (QMessageBox, "warning"): QMessageBox.warning,
    }
    old = (win.mission_folder, win.mission_name)
    warned: list = []
    try:
        # 1) Eigene (ungespeicherte) Karte wie nach "Neue Karte": Name nicht in
        #    der Liste des Spiels. Dialog oeffnen, OK -> Karte bleibt.
        win.mission_name = "Karte Menue"
        win.map_name = win._custom_map_name()
        win.map_edited = True
        win._map_file, win._map_name_pinned = None, False
        before_map, before_name = win.map, win.map_name
        before_bytes = win.map.to_bytes()
        MissionSetupDialog.exec = lambda self: QDialog.Accepted
        win.edit_setup()
        pump(app)
        check("Einstellungen + OK: Karte bleibt (kein Ashes.map)",
              win.map is before_map and win.map_name == before_name
              and win.map.to_bytes() == before_bytes, win.map_name)
        dlg = MissionSetupDialog(win, win.mission_name, win.mission_type, win.tech_tree,
                                 win.diff_setup, win.variables)
        check("Einstellungen ohne Kartenfeld", not hasattr(dlg, "map_combo"))
        dlg.deleteLater()

        # 2) Karte speichern ohne Projektordner -> speichern unter, Vorgabe
        #    <Projekt>.map. Save without project folder -> save as.
        win.mission_folder = None
        asked: list = []
        target = tmp / "eigen" / "meinekarte"

        def _save_name(*a, **k):
            asked.append(a[2] if len(a) > 2 else "")
            return str(target), ""
        QFileDialog.getSaveFileName = staticmethod(_save_name)
        ok = win.save_map()
        written = target.with_name("meinekarte.map")
        check("Karte speichern (unter): Vorgabe <Projekt>.map",
              bool(asked) and Path(asked[0]).name == win._custom_map_name(), str(asked))
        check("Karte speichern unter: Datei mit .map geschrieben",
              ok and written.is_file() and written.read_bytes() == win.map.to_bytes())
        check("Karte speichern unter: Name gilt fuer die Mission",
              win.map_name == "meinekarte.map" and win._map_name_pinned
              and not win.map_edited, win.map_name)
        check("Mission liest die gespeicherte Karte",
              win._read_map_bytes("meinekarte.map") == written.read_bytes())
        win._mark_map_edited()
        win._ensure_custom_map_name()
        check("Gewaehlter Kartenname bleibt nach Aenderung", win.map_name == "meinekarte.map")

        # 3) Mit Projektordner, Name nicht gewaehlt: Karte speichern schreibt
        #    <Projekt>.map in den Projektordner ohne Rueckfrage.
        proj = tmp / "projekt"
        proj.mkdir()
        win.mission_folder = proj
        win._map_name_pinned = False
        asked.clear()
        check("Karte speichern in den Projektordner",
              win.save_map() and not asked and (proj / win._custom_map_name()).is_file()
              and win.map_name == win._custom_map_name(), str(asked))

        # 4) Karte des Spiels nie ueberschreiben. Never overwrite a stock map.
        names = win.res.names()
        game_name = next((n for n in names if win._is_game_map(n)), None)
        if game_name:
            game_path = win.res._index[game_name.lower()]
            game_bytes = game_path.read_bytes()
            QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(game_path), ""))
            QMessageBox.warning = staticmethod(lambda *a, **k: warned.append(a))
            check("Karte des Spiels wird nicht ueberschrieben",
                  not win.save_map_as() and warned and game_path.read_bytes() == game_bytes)

            # 5) Karte oeffnen: aus der Liste des Spiels, mit Rueckfrage.
            win.map_edited = True
            questions: list = []

            def _yes(*a, **k):
                questions.append(a)
                return QMessageBox.Yes
            QMessageBox.question = staticmethod(_yes)
            QInputDialog.getItem = staticmethod(lambda *a, **k: (game_name, True))
            win.open_map()
            pump(app)
            check("Karte oeffnen (Spiel) mit Rueckfrage",
                  questions and win.map_name == game_name and win._map_file is None
                  and not win._map_name_pinned and not win.map_edited, win.map_name)

        # 6) Karte oeffnen: .map-Datei waehlen.
        from app.i18n import tr
        QInputDialog.getItem = staticmethod(
            lambda *a, **k: (tr("window.open_map_file_entry"), True))
        QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (str(written), ""))
        win.open_map()
        pump(app)
        check("Karte oeffnen (Datei)",
              win.map_name == "meinekarte.map" and win._map_file == written
              and win.map.to_bytes() == written.read_bytes(), win.map_name)
    finally:
        for (cls, attr), fn in saved_cls.items():
            setattr(cls, attr, fn)
        win.mission_folder, win.mission_name = old
        shutil.rmtree(tmp, ignore_errors=True)


def check_rulers(win, app) -> None:
    """Kachelkoordinaten-Lineale oben/links (editor#46): sichtbar, folgen
    Zoom/Scrollen, Abstand einstellbar, Mausmarke, ein-/ausblendbar, ohne
    Einfluss auf Karte und Szene.

    Tile coordinate rulers (editor#46): visible, follow zoom/scroll,
    configurable spacing, mouse marker, toggleable, no effect on the map."""
    import appconfig
    from PySide6.QtCore import QEvent, QPoint, QPointF
    from PySide6.QtGui import QMouseEvent
    from app.common import SCENE_TILE
    from app.rulers import label_step, minor_step

    view = win.view
    top, left = view.ruler_top, view.ruler_left
    # Reine Rechenregeln. Pure rules.
    check("Lineal: auto 1:1 -> kleiner Abstand", label_step(32, 40) == 2, str(label_step(32, 40)))
    check("Lineal: auto herausgezoomt -> grosser Abstand", label_step(2, 40) == 32,
          str(label_step(2, 40)))
    check("Lineal: Wunsch 16 bleibt 16, wenn Platz", label_step(32, 40, 16) == 16)
    check("Lineal: Wunsch 8 wird bei Enge verdoppelt", label_step(1, 40, 8) == 64,
          str(label_step(1, 40, 8)))
    check("Lineal: kleine Striche teilen den Abstand", minor_step(16, 32) == 1
          and minor_step(16, 2) == 4 and minor_step(32, 0.5) == 16,
          f"{minor_step(16, 32)} {minor_step(16, 2)} {minor_step(32, 0.5)}")

    if not view.show_rulers:
        win.rulers_action.setChecked(True)
        pump(app)
    check("Lineale standardmaessig an (Menue Ansicht)", win.rulers_action.isChecked()
          and view.show_rulers and top.isVisible() and left.isVisible())
    vp = view.viewport().geometry()
    check("Lineale sitzen am Rand der Kartenflaeche",
          top.geometry().bottom() + 1 == vp.top() and top.width() == vp.width()
          and left.geometry().right() + 1 == vp.left() and left.height() == vp.height(),
          f"vp={vp} top={top.geometry()} left={left.geometry()}")

    scene_rect = view.sceneRect()
    # 1:1, Mitte auf Kachel (64, 64).
    view.set_ruler_spacing(0)
    view.zoom_default()
    view.centerOn(64 * SCENE_TILE + 16, 64 * SCENE_TILE + 16)
    pump(app)
    top.grab(); left.grab()
    lo, hi = top.visible_tiles()
    check("Lineal oben: sichtbarer Bereich enthaelt Kachel 64", lo <= 64 <= hi, f"{lo:.1f}..{hi:.1f}")
    labels = top.last_labels
    check("Lineal oben: Beschriftungen im sichtbaren Bereich",
          bool(labels) and all(lo - top.last_step <= t <= hi + 1 for t in labels), str(labels[:6]))
    check("Lineal 1:1 automatisch: dichter Abstand", top.last_step <= 4, str(top.last_step))
    ok_pos = True
    for t in labels[:5]:
        want = view.mapFromScene(QPointF(t * SCENE_TILE, 0)).x()
        if abs(top._to_px(t) - want) > 1.0:
            ok_pos = False
    check("Lineal oben: Strich liegt auf der Kachelkante der Karte", ok_pos)
    lo_y, hi_y = left.visible_tiles()
    check("Lineal links: sichtbarer Bereich enthaelt Kachel 64", lo_y <= 64 <= hi_y,
          f"{lo_y:.1f}..{hi_y:.1f}")
    # Scrollen zieht mit. Scrolling follows.
    before = list(top.last_labels)
    view.horizontalScrollBar().setValue(view.horizontalScrollBar().value() + 20 * SCENE_TILE)
    pump(app)
    top.grab()
    check("Lineal folgt dem Scrollen", top.last_labels and top.last_labels != before
          and top.last_labels[0] >= before[0] + 16, f"{before[:3]} -> {top.last_labels[:3]}")
    # Herausgezoomt: groesserer Abstand, keine Ueberlappung.
    view.zoom_fit()
    pump(app)
    top.grab(); left.grab()
    fm = top.fontMetrics()
    width_txt = fm.horizontalAdvance(str(max(top.last_labels or [0])))
    check("Lineal herausgezoomt: groesserer Abstand", top.last_step >= 8, str(top.last_step))
    check("Lineal herausgezoomt: Zahlen ueberlappen nicht",
          top.last_step * view.tile_screen_px() >= width_txt, f"{top.last_step}x{view.tile_screen_px():.2f}px")
    n_tiles = int(round(scene_rect.width() / SCENE_TILE))
    check("Lineal: Kacheln 0-basiert, letzte < Breite",
          top.last_labels and top.last_labels[0] == 0 and max(top.last_labels) < n_tiles,
          f"{top.last_labels[:3]}..{top.last_labels[-1:]} Breite {n_tiles}")

    # Abstand per Menue: alle 16 Kacheln.
    act = win.ruler_spacing_actions.get(16)
    check("Menue Lineal-Beschriftung hat 'Alle 16 Kacheln'", act is not None
          and "16" in act.text(), act.text() if act else "")
    act.trigger()
    view.zoom_default()
    view.centerOn(64 * SCENE_TILE, 64 * SCENE_TILE)
    pump(app)
    top.grab(); left.grab()
    check("Lineal 16: Abstand 16 bei 1:1", top.last_step == 16 and left.last_step == 16,
          f"{top.last_step}/{left.last_step}")
    check("Lineal 16: nur Vielfache von 16", top.last_labels
          and all(t % 16 == 0 for t in top.last_labels + left.last_labels), str(top.last_labels))
    check("Lineal 16: in config.ini gesichert", appconfig.ruler_spacing() == 16)
    win.ruler_spacing_actions[0].trigger()
    pump(app)
    check("Lineal automatisch: in config.ini 'auto'", appconfig.ruler_spacing() == 0
          and view.ruler_spacing == 0)

    # Mausmarke. Mouse marker.
    pos = view.mapFromScene(QPointF(70 * SCENE_TILE + 5, 61 * SCENE_TILE + 5))
    ev = QMouseEvent(QEvent.MouseMove, QPointF(pos), QPointF(view.viewport().mapToGlobal(pos)),
                     Qt.NoButton, Qt.NoButton, Qt.NoModifier)
    view.mouseMoveEvent(ev)
    pump(app)
    check("Mausmarke: Kachel unter dem Zeiger", view.hover_tile == (70, 61), str(view.hover_tile))
    check("Mausmarke = Statusleiste", "70, 61" in win.coord_label.text(), win.coord_label.text())
    img = top.grab().toImage()
    x_mid = int((top._to_px(70) + top._to_px(71)) / 2)
    c = img.pixelColor(int(x_mid * img.devicePixelRatio()), 2)
    check("Mausmarke im Lineal oben gezeichnet (gelblich)", c.red() > 150 and c.blue() < 120,
          c.name())
    img_l = left.grab().toImage()
    y_mid = int((left._to_px(61) + left._to_px(62)) / 2)
    c = img_l.pixelColor(2, int(y_mid * img_l.devicePixelRatio()))
    check("Mausmarke im Lineal links gezeichnet (gelblich)", c.red() > 150 and c.blue() < 120,
          c.name())
    view.leaveEvent(QEvent(QEvent.Leave))
    check("Mausmarke weg beim Verlassen", view.hover_tile is None)

    # Aus- und wieder einblenden; die Szene zaehlt erst hier (die Mausbewegung
    # oben darf Vorschau-Elemente des Platzierens erzeugen).
    # Toggle off and on; count scene items only now (the mouse move above may
    # create placement preview items).
    items = len(win.scene.items())
    win.rulers_action.setChecked(False)
    pump(app)
    check("Lineale aus: unsichtbar, kein Rand",
          not top.isVisible() and not left.isVisible()
          and view.viewport().geometry().top() == vp.top() - top.thickness(),
          str(view.viewport().geometry()))
    check("Lineale aus: in config.ini gesichert", appconfig.show_rulers() is False)
    win.rulers_action.setChecked(True)
    pump(app)
    check("Lineale wieder an", top.isVisible() and appconfig.show_rulers() is True)
    check("Lineale aendern die Szene nicht", view.sceneRect() == scene_rect
          and len(win.scene.items()) == items, f"{len(win.scene.items())} vs {items}")
    view.zoom_default()
    pump(app)


def check_world_map_rulers(win, app) -> None:
    """Weltkarte (Breite >= 512) im Lineal: x bis Breite-1, y bis Hoehe-1,
    0-basiert, kein Umlauf in der Editor-Ansicht (Szene ohne Naht).
    World map (width >= 512) rulers: 0-based up to width-1, no wrap."""
    from app.common import SCENE_TILE
    view = win.view
    top, left = view.ruler_top, view.ruler_left
    if view.sceneRect().width() / SCENE_TILE < 512:
        check("Weltkarten-Lineal: Weltkarte geladen", False, str(view.sceneRect()))
        return
    w = int(round(view.sceneRect().width() / SCENE_TILE))
    h = int(round(view.sceneRect().height() / SCENE_TILE))
    view.zoom_fit()
    pump(app)
    top.grab(); left.grab()
    fm = top.fontMetrics()
    check("Weltkarten-Lineal: Zahlen ueberlappen nicht",
          top.last_step * view.tile_screen_px() >= fm.horizontalAdvance(str(w - 1)),
          f"Abstand {top.last_step}")
    check("Weltkarten-Lineal: x 0 .. < Breite", top.last_labels[0] == 0
          and max(top.last_labels) < w and max(top.last_labels) >= w - 2 * top.last_step,
          f"{top.last_labels[-2:]} Breite {w}")
    check("Weltkarten-Lineal: y 0 .. < Hoehe", left.last_labels[0] == 0
          and max(left.last_labels) < h, f"{left.last_labels[-2:]} Hoehe {h}")
    view.zoom_default()
    view.centerOn((w - 3) * SCENE_TILE, 10 * SCENE_TILE)
    pump(app)
    top.grab()
    check("Weltkarten-Lineal: rechter Rand zeigt hohe x-Werte ohne Umlauf",
          top.last_labels and max(top.last_labels) <= w - 1 and min(top.last_labels) > w // 2,
          str(top.last_labels[-3:]))


def check_world_map_clip(win, app) -> None:
    """Weltkarte (512 breit) mit dem Clip-Rechteck einer normalen Karte laden:
    der Editor repariert es, meldet es und schreibt die Karte beim Speichern
    als eigene Karte (editor#29).

    Load a 512-wide world map carrying a normal map's clip rect: the editor
    repairs it, says so and writes it as the mission's own map (editor#29)."""
    import shutil
    import tempfile
    import mapgen
    from app import maplib
    from op2map import Op2Map

    folder = Path(tempfile.mkdtemp(prefix="op2_ui_smoke_welt_"))
    old_search = win._map_search_folder
    try:
        gen = maplib.generate_map(mapgen.MapGenParams.from_template(
            "plains", width=512, height=256, seed=5))
        m = mapgen.apply_to_map(Op2Map(win._read_map_bytes("cm02.map")), gen)
        m.clip_rect = (32, 0, 31 + 512, 254)          # wie vor editor#29
        (folder / "weltkarte_alt.map").write_bytes(m.to_bytes())
        win._map_search_folder = folder
        win.load_map("weltkarte_alt.map")
        pump(app, 30)
        check_world_map_rulers(win, app)
        check("Weltkarte: Clip-Rechteck beim Laden repariert",
              win.map.clip_rect == (-1, 0, 0x7FFFFFFF, 254), str(win.map.clip_rect))
        check("Weltkarte: als bearbeitet markiert", win.map_edited)
        msg = win.statusBar().currentMessage()
        check("Weltkarte: Hinweis in der Statusleiste", "Clip" in msg, repr(msg))
        data = win.terrain_map_bytes()
        check("Weltkarte: gespeicherte Bytes tragen das neue Rechteck",
              data is not None and Op2Map(data).clip_rect == (-1, 0, 0x7FFFFFFF, 254))
        win.mission_name = "Weltkarte Smoke"
        check("Weltkarte: Mission gespeichert", win._save_to_folder(folder))
        pump(app, 30)
        saved = folder / win.map_name
        check("Weltkarte: reparierte Karte als eigene Karte gespeichert",
              win.map_name != "weltkarte_alt.map" and saved.is_file()
              and Op2Map(saved.read_bytes()).clip_rect == (-1, 0, 0x7FFFFFFF, 254),
              win.map_name)
        check("Weltkarte: Original unangetastet",
              Op2Map((folder / "weltkarte_alt.map").read_bytes()).clip_rect[0] == 32)
        win.load_map("cm02.map")
        pump(app, 30)
        check("normale Karte: Rechteck unveraendert, nicht bearbeitet",
              not win.map_edited and win.map.clip_rect[0] == 32, str(win.map.clip_rect))
    finally:
        # Die Karte davor lag im schon geloeschten Ordner des Speichertests --
        # zurueckladen wuerde einen modalen Fehlerdialog oeffnen; es bleibt cm02.
        # The previous map lived in the save test's deleted folder; reloading it
        # would open a modal error dialog, so cm02 stays loaded.
        win._map_search_folder = old_search
        if win.map_name != "cm02.map":
            win.load_map("cm02.map")
            pump(app, 30)
        shutil.rmtree(folder, ignore_errors=True)


def check_status_and_overview(win, app) -> None:
    win._refresh_overview()
    pump(app)
    check("Validierungszaehler in der Statusleiste", win.validation_label.text() != "",
          repr(win.validation_label.text()))
    stats = win.overview_stats.text()
    check("Kennzahlenzeile gefuellt", stats.strip() != "", repr(stats))
    check("Uebersicht zeigt nur den Ablauf", win.overview.topLevelItemCount() == 1,
          f"({win.overview.topLevelItemCount()} Abschnitte)")
    check("Validierungsdock liegt unten",
          win.dockWidgetArea(win.validation_dock).name.lower().startswith("bottom"),
          win.dockWidgetArea(win.validation_dock).name)


def check_techtree(win, app) -> None:
    """Modus Tech Tree: Baum statt Karte, waehlen, + anlegen, Werte-Tabelle."""
    import techtree_model as tm
    win._mode_set("techtree")
    pump(app)
    w = win._techtree_side
    check("Tech Tree ersetzt die Karte", w is not None and w.isVisible()
          and not win.view.isVisible() and not win._mission_dock.isVisible())
    check("Forschungsbaum hat Karten", len(w.tree.cards) > 50, str(len(w.tree.cards)))
    first_ = min(w.tree.cards)
    w.select(first_)
    pump(app)
    check("Auswahl fuellt das Feld links", w.form.tech is not None and w.form.tech.id == first_)
    n = len(w.tf.techs)
    w.tree.plusClicked.emit(first_)
    pump(app)
    new_value = w.form.tech
    check("+ legt ein Folgethema an", len(w.tf.techs) == n + 1 and new_value.requires == [first_])
    w.form._prop_add()
    pump(app)
    check("Werteaenderung angelegt", len(new_value.props) == 1 and w.form.table.rowCount() == 1)
    w.form.name_edit.setText("x" * 10)
    pump(app)
    check("Restzeichen angezeigt", str(tm.MAX_NAME - 10) in w.form.name_count.text())
    # Projekt speichern: eigener Forschungsbaum im Projektordner, Mission
    # verweist darauf, das Original bleibt unveraendert.
    import json
    import tempfile
    from app.common import TECHS_DIR
    original = (TECHS_DIR / "multitek.txt").read_bytes()
    old_folder, old_tree = win.mission_folder, win.tech_tree
    with tempfile.TemporaryDirectory() as tmp:
        folder_ = Path(tmp) / "Testprojekt"
        check("Projekt speichern ok", win._save_to_folder(folder_))
        name = win.tech_tree
        file_ = folder_ / name
        check("Eigener Forschungsbaum im Projekt", file_.is_file()
              and name.lower() not in ("multitek.txt", "edentek.txt", "ply_tek.txt"), name)
        read = tm.load(file_) if file_.is_file() else None
        check("Aenderung im Projekt-Baum", read is not None and read.get(new_value.id) is not None)
        check("mission.cpp nennt den eigenen Baum", name in (folder_ / "mission.cpp").read_text())
        proj = json.loads((folder_ / "mission.op2proj").read_text(encoding="utf-8"))
        check("Projektdatei nennt den eigenen Baum", proj.get("tech_tree") == name)
        check("Original-Baum unveraendert", (TECHS_DIR / "multitek.txt").read_bytes() == original)
        check("Seite zeigt auf die Projektdatei", w.tf.path == file_ and not w.tf.changed())
    win.mission_folder, win.tech_tree = old_folder, old_tree
    try:
        import appconfig
        appconfig.set_last_mission("")
    except Exception:
        pass
    w.open_path(TECHS_DIR / "multitek.txt")
    win._mode_set("mission")
    pump(app)
    check("Zurueck zur Mission zeigt die Karte", win.view.isVisible()
          and win._mission_dock.isVisible() and not w.isVisible())

def check_languages() -> None:
    """Beide Sprachdateien muessen denselben Schluesselvorrat haben.

    Both language files must carry the same set of keys."""
    from app import i18n
    missing = sorted(i18n.missing_keys())
    check("Keine fehlenden Uebersetzungsschluessel", not missing, str(missing[:8]))

    de = set(i18n._load_lang("de"))
    en = set(i18n._load_lang("en"))
    only_de, only_en = sorted(de - en), sorted(en - de)
    check("Sprachdateien deckungsgleich (nur de)", not only_de, str(only_de[:8]))
    check("Sprachdateien deckungsgleich (nur en)", not only_en, str(only_en[:8]))


def check_config_template() -> None:
    """Vorlage config.lokal.ini des lokalen Baus (editor#53): ohne config.ini
    wird sie beim Start als config.ini uebernommen, eine vorhandene config.ini
    bleibt unangetastet, fehlende Schluessel behalten ihre Vorgaben. Laeuft in
    einem Temp-Ordner (CONFIG_PATH/TEMPLATE_PATH umgebogen), die config.ini
    des Tests bleibt unberuehrt.

    Template config.lokal.ini of the local build (editor#53): without
    config.ini it becomes config.ini at start, an existing config.ini stays
    untouched, missing keys keep their defaults. Runs in a temp folder."""
    import tempfile
    import appconfig
    # Die Vorlage liegt nur im Forgejo-Stand (.forgejo/), GitHub hat kein
    # .forgejo (editor#59): fehlt sie, wird die Pruefung uebersprungen.
    # The template only exists in the Forgejo tree; GitHub has no .forgejo
    # (editor#59), so the check is skipped when it is missing.
    template = EDITOR_DIR.parent / ".forgejo" / "config.lokal.ini"
    if not template.is_file():
        print("  (config.lokal.ini-Vorlage uebersprungen: kein .forgejo/config.lokal.ini)")
        return
    old_config, old_template = appconfig.CONFIG_PATH, appconfig.TEMPLATE_PATH
    try:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            config, tpl = d / "config.ini", d / "config.lokal.ini"
            appconfig.CONFIG_PATH, appconfig.TEMPLATE_PATH = config, tpl
            tpl.write_bytes(template.read_bytes())

            # 1) keine config.ini: Vorlage gilt schon vor dem Anlegen (schreibgeschuetzt)
            check("Vorlage ohne config.ini gelesen (game_path)",
                  appconfig.game_path() == Path(r"C:\Program Files (x86)\GOG Galaxy\Games\Outpost 2"),
                  str(appconfig.game_path()))
            # 2) erster Start: config.ini = Kopie der Vorlage
            appconfig.ensure_default_file()
            check("Erster Start: config.ini aus der Vorlage",
                  config.is_file() and config.read_bytes() == template.read_bytes())
            check("Vorlage: msvs_path",
                  str(appconfig.msvs_path()) == r"C:\Program Files\Microsoft Visual Studio\18\Community",
                  str(appconfig.msvs_path()))
            check("Vorlage: [ui] Werte",
                  appconfig.language() == "auto" and appconfig.show_grid() is False
                  and appconfig.show_rulers() is True and appconfig.ruler_spacing() == 0
                  and appconfig.dll_name() == "cEditorMission.dll"
                  and appconfig.platform_toolset() == "" and appconfig.windows_sdk() == "")
            check("Vorlage: fehlende Schluessel behalten Vorgaben (rechnen_auf, netz_threads)",
                  appconfig.compute_device() == 0 and appconfig.net_threads() == 0
                  and appconfig.last_mission() == "")
            # 3) vorhandene config.ini wird nie ersetzt, Speichern geht in sie
            appconfig.set_show_grid(True)
            own = config.read_bytes()
            appconfig.ensure_default_file()
            check("Vorhandene config.ini bleibt (zweiter Start)",
                  config.read_bytes() == own and appconfig.show_grid() is True)
            config.write_text("[paths]\ngame_path = D:\\Eigenes\\OP2\n", encoding="utf-8")
            appconfig.ensure_default_file()
            check("Eigene config.ini ohne Vorlagen-Schluessel bleibt",
                  appconfig.game_path() == Path(r"D:\Eigenes\OP2")
                  and appconfig.show_rulers() is True and "msvs_path" not in config.read_text(),
                  config.read_text())
            # 4) ohne Vorlage (GitHub-ZIP, Dev-Checkout): alte Standard-config.ini
            config.unlink()
            tpl.unlink()
            appconfig.ensure_default_file()
            text = config.read_text() if config.is_file() else ""
            check("Ohne Vorlage: Standard-config.ini wie bisher",
                  "[ui]" in text and "show_rulers = true" in text and "GOG" not in text, text)
    finally:
        appconfig.CONFIG_PATH, appconfig.TEMPLATE_PATH = old_config, old_template


def check_player_start(win, app) -> None:
    """Startpunkt je Spieler (editor#60): Auswahl S1..Sn im Spieler-Dialog,
    "📍 auf Karte" (nahe Startpunkt = diesen nehmen, sonst neuer), Anzeige
    "S1 → Spieler 0" auf der Karte, Kamera-Code, Projekt-Daten."""
    from dataclasses import asdict
    from PySide6.QtWidgets import QGraphicsSimpleTextItem
    from app.dialogs.players import PlayersDialog
    from codegen import generate_levelmain
    from mission_model import PlayerSpec
    if win.map is None:
        check("Startpunkt: Karte geladen", False)
        return
    old_players = [PlayerSpec(**asdict(p)) for p in win.players]
    old_spawns = [list(p) for p in win.spawn_points]
    old_edit = win.__dict__.get("edit_players")
    w, h = win.map.width, win.map.height
    try:
        win.spawn_points = [[5, 5], [w - 6, h - 6]]
        win.players = [PlayerSpec(), PlayerSpec(is_human=False)]
        dlg = PlayersDialog(win, win.players, spawn_points=win.spawn_points)
        check("Startpunkt-Auswahl: keiner + S1..Sn", dlg.start.count() == 3,
              str([dlg.start.itemText(i) for i in range(dlg.start.count())]))
        check("Ohne Zuweisung: 'keiner' gewaehlt", dlg.start.currentIndex() == 0)
        dlg.start.setCurrentIndex(2)
        check("S2 Spieler 0 zugewiesen",
              (dlg.players[0].start_x, dlg.players[0].start_y) == (w - 6, h - 6),
              str(asdict(dlg.players[0])))
        dlg.plist.setCurrentRow(1)
        pump(app, 3)
        check("Anderer Spieler sieht 'auch Spieler 0'", "0" in dlg.start.itemText(2)
              and dlg.start.itemText(2) != dlg.start.itemText(1), dlg.start.itemText(2))
        dlg._pick_start()
        check("📍 auf Karte beendet den Dialog fuer Spieler 1",
              dlg.result() == PlayersDialog.PICK_START and dlg.pick_player == 1)
        dlg.deleteLater()
        win.players = dlg.players
        calls = []
        win.edit_players = lambda start_index=0: calls.append(start_index)
        win._begin_action_pick({"kind": "player_start", "player": 1})
        win.on_place(6, 4)                      # nahe S1 -> S1
        pump(app, 5)
        check("Klick nahe S1 nimmt S1",
              (win.players[1].start_x, win.players[1].start_y) == (5, 5) and len(win.spawn_points) == 2,
              str(win.spawn_points))
        check("Danach oeffnet sich der Spieler-Dialog wieder (Spieler 1)", calls == [1], str(calls))
        win._begin_action_pick({"kind": "player_start", "player": 1})
        win.on_place(w // 2, h // 2)            # weit weg -> neuer Startpunkt S3
        pump(app, 5)
        check("Klick abseits legt S3 an",
              win.spawn_points[-1] == [w // 2, h // 2] and len(win.spawn_points) == 3
              and (win.players[1].start_x, win.players[1].start_y) == (w // 2, h // 2))
        win._begin_action_pick({"kind": "player_start", "player": 0})
        win._escape_pressed()
        pump(app, 5)
        check("Esc: zurueck zum Dialog, nichts geaendert",
              calls[-1] == 0 and (win.players[0].start_x, win.players[0].start_y) == (w - 6, h - 6))
        texts = [i.text() for i in win._spawn_items if isinstance(i, QGraphicsSimpleTextItem)]
        check("Karte zeigt Zuordnung", "S1" in texts and "S2 → " + tr_player(0) in texts
              and "S3 → " + tr_player(1) in texts, str(texts))
        cpp = generate_levelmain(win.build_mission())
        check("Kamera auf Startpunkt im Missionscode",
              f"Player[0].CenterViewOn(XYPos({w - 5}, {h - 5}));" in cpp
              and f"Player[1].CenterViewOn(XYPos({w // 2 + 1}, {h // 2 + 1}));" in cpp)
        data = win._collect_project_data()
        check("Startpunkt im Projekt gespeichert",
              data["players"][1].get("start_x") == w // 2 and data["players"][0].get("start_y") == h - 6)
    finally:
        if old_edit is None:
            win.__dict__.pop("edit_players", None)
        else:
            win.edit_players = old_edit
        win.players = old_players
        win.spawn_points = old_spawns
        win._draw_spawn_points()


def tr_player(i: int) -> str:
    from app.i18n import tr
    return tr("players.map_player", i=i)


# --- Ablauf / driver --------------------------------------------------------

def run_checks(win, app) -> None:
    pump(app, 40)
    check_catalog_search(win, app)
    obj = place_one_object(win, app)
    check_zoom_thresholds(win, app, obj)
    check_rulers(win, app)
    check_vehicle_direction(win, app)
    check_placement_hover_trail(win, app)
    check_placement_persistence(win, app)
    check_trigger_panel(win, app)
    check_trigger_planned_objects(win, app)
    check_groups_panel(win, app)
    check_terrain(win, app)
    check_terrain_strokes(win, app)
    check_tile_palette(win, app)
    win._mode_set("mission")
    check_mission_layout(win, app)
    check_new_map(win, app)
    check_player_start(win, app)
    check_new_map_layout(win, app)
    check_new_map_resources(win, app)
    check_resource_marks(win, app)
    check_new_map_templates(win, app)
    check_coarse_map(win, app)
    check_terrain_save(win, app)
    check_map_beside_dll(win, app)
    check_world_map_clip(win, app)
    check_status_and_overview(win, app)
    check_techtree(win, app)
    check_map_menu(win, app)
    check_languages()
    check_config_template()


def main() -> int:
    app = QApplication(sys.argv)
    from app.style import build_stylesheet
    from app.window import EditorWindow

    app.setStyleSheet(build_stylesheet())
    win = EditorWindow()
    win.resize(1600, 950)
    win.show()

    # Ein zuletzt geoeffnetes Projekt wuerde einen Dialog aufmachen -- der Test
    # laeuft bewusst auf einer frischen, leeren Mission.
    # A last-opened project would pop up a dialog -- the test deliberately runs
    # on a fresh, empty mission.
    win._maybe_reopen_last_mission = lambda *_a, **_k: None

    result = {"code": 1}

    def go():
        try:
            run_checks(win, app)
        except Exception:
            import traceback
            traceback.print_exc()
            _failures.append("Ausnahme waehrend des Tests / exception during test")
        finally:
            print("\n" + ("Alle Pruefungen gruen." if not _failures
                          else f"{len(_failures)} Pruefung(en) rot: {_failures}"))
            result["code"] = 0 if not _failures else 1
            app.quit()

    QTimer.singleShot(1500, go)
    app.exec()
    return result["code"]


if __name__ == "__main__":
    sys.exit(main())
