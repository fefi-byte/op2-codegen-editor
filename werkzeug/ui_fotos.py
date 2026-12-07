"""UI-Fotos: die ganze Editor-Oberflaeche offscreen fotografieren.

Startet das echte ``EditorWindow`` ohne Bildschirm (Qt-Plattform offscreen),
oeffnet ein Beispielprojekt (Kopie von missions/Demo_Showcase) und speichert
nummerierte Bilder aller Bereiche: Hauptfenster, Menues, Gliederung,
Platzieren, Gruppen, Trigger mit Aktionskarten (auch op2-ki-Befehle),
Sieg & Niederlage, Dialoge, Kartenmodus, Neue Karte, Forschungsbaum,
Docks, Statusleiste und kleine Fensterhoehen. Gedacht fuer UI-Durchsichten
und Vorher/Nachher-Vergleiche (editor#68).

Aufruf (Linux, aus dem Repo-Wurzelordner):
    QT_QPA_PLATFORM=offscreen OP2MAPLIB_PATH=.../libop2maplib.so \\
        python werkzeug/ui_fotos.py --ziel ~/bilder/ui [--nur trigger]

Nichts wird gebaut, gespeichert oder ins Spiel kopiert; Dialoge werden nach
dem Foto mit "Abbrechen" geschlossen. Das Projekt wird in einen temporaeren
Ordner kopiert, das Original bleibt unberuehrt.

UI photos: grab every part of the editor UI offscreen (see above). Nothing is
built, saved or copied; dialogs are cancelled after the photo.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "editor"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect, QTimer   # noqa: E402
from PySide6.QtGui import QPainter, QPixmap        # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu  # noqa: E402

app = None
win = None
ZIEL: Path = Path(".")
NUR: str = ""
_nr = [0]
_liste: list[str] = []
_modal_aktiv = [0]          # modal() laeuft: Wachhund haelt still


def pump(n: int = 30) -> None:
    for _ in range(n):
        app.processEvents()


def save(pix: QPixmap, name: str) -> None:
    _nr[0] += 1
    datei = ZIEL / f"{_nr[0]:03d}-{name}.png"
    pix.save(str(datei))
    _liste.append(f"{datei.name}  {pix.width()}x{pix.height()}")
    print("Foto", datei.name, f"{pix.width()}x{pix.height()}", flush=True)


def shot(widget, name: str, rect: QRect | None = None) -> None:
    pump()
    save(widget.grab(rect) if rect is not None else widget.grab(), name)


def with_popup(base, popup, name: str) -> None:
    """Fenster plus aufgeklapptes Menue/Popup in einem Bild."""
    pump()
    pix = base.grab()
    p = QPainter(pix)
    pos = base.mapFromGlobal(popup.mapToGlobal(QPoint(0, 0)))
    p.drawPixmap(pos, popup.grab())
    p.end()
    save(pix, name)


def modal(fn, name: str, max_n: int = 4) -> None:
    """fn oeffnet modale Dialoge/Popups (exec): jeden fotografieren, abbrechen."""
    state = {"ende": False, "n": 0}

    def tick():
        if state["ende"]:
            return
        w = QApplication.activePopupWidget() or QApplication.activeModalWidget()
        if w is not None and w is not win:
            pump(10)
            state["n"] += 1
            suffix = "" if state["n"] == 1 else f"-{state['n']}"
            shot(w, name + suffix)
            if isinstance(w, QMenu):
                w.close()
            elif hasattr(w, "done"):
                w.done(0)
            else:
                w.close()
            if state["n"] >= max_n:
                state["ende"] = True
                return
        QTimer.singleShot(250, tick)

    QTimer.singleShot(400, tick)
    _modal_aktiv[0] += 1
    try:
        fn()
    finally:
        state["ende"] = True
        _modal_aktiv[0] -= 1
    pump()


def schritt(fn):
    """Bereich ausfuehren; Fehler protokollieren statt abbrechen."""
    if NUR and NUR not in fn.__name__:
        return
    print(f"--- {fn.__name__}", flush=True)
    try:
        fn()
    except Exception:
        traceback.print_exc()
        print(f"FEHLER in {fn.__name__}", flush=True)
    # Aufraeumen: offene Bearbeitung schliessen, Missionsmodus
    try:
        if win._editing is not None:
            win._edit_cancel()
        if win._mode != "mission":
            win._mode_set("mission")
        win.resize(1600, 950)
        pump()
    except Exception:
        traceback.print_exc()


def fertig_warten(panel, timeout: float = 120.0) -> None:
    t0 = time.time()
    while getattr(panel, "_worker", None) is not None and time.time() - t0 < timeout:
        pump(5)
        time.sleep(0.05)
    pump(30)


# --- Bereiche ---------------------------------------------------------------

def leer_start():
    shot(win, "hauptfenster-leer-1600x950")


def menues():
    bar = win.menuBar()
    for act in bar.actions():
        m = act.menu()
        if m is None:
            continue
        geo = bar.actionGeometry(act)
        m.popup(bar.mapToGlobal(geo.bottomLeft()))
        pump()
        name = act.text().replace("&", "").lower()
        with_popup(win, m, f"menue-{name}")
        # Untermenues (z. B. Linealabstand)
        for sub in m.actions():
            if sub.menu() is not None:
                sm = sub.menu()
                sm.popup(m.mapToGlobal(m.actionGeometry(sub).topRight()))
                pump()
                pix = win.grab()
                p = QPainter(pix)
                p.drawPixmap(win.mapFromGlobal(m.mapToGlobal(QPoint(0, 0))), m.grab())
                p.drawPixmap(win.mapFromGlobal(sm.mapToGlobal(QPoint(0, 0))), sm.grab())
                p.end()
                save(pix, f"menue-{name}-{sub.text().replace('&', '').lower()}")
                sm.close()
        m.close()
        pump()


def projekt_laden():
    tmp = Path(tempfile.mkdtemp(prefix="ui_fotos_"))
    ziel = tmp / "Demo_Showcase"
    shutil.copytree(ROOT / "missions" / "Demo_Showcase", ziel)
    win.open_project(str(ziel / "mission.op2proj"))
    pump(60)
    win.view.zoom_fit()
    shot(win, "hauptfenster-projekt-gliederung")


def gliederung():
    o = win.outline
    shot(o, "gliederung-voll")
    # Kontextmenue eines Triggers (falls vorhanden)
    if win.triggers:
        modal(lambda: win._outline_menu("trigger", 0, win.mapToGlobal(QPoint(200, 300))),
              "gliederung-kontextmenue-trigger")


def platzieren():
    win._tool_set("platzieren")
    pump()
    shot(win, "platzieren-katalog")
    shot(win._left_side, "platzieren-seitenleiste")
    win._tool_set("auswahl")


def objekt_dialog():
    if win.objects:
        o = win.objects[0]
        modal(lambda: win._edit_object_at(o.tile_x, o.tile_y), "dialog-objekt-bearbeiten")


def gruppen():
    for attr, kurz in (("building_groups", "bau"), ("reinforce_groups", "verstaerkung"),
                       ("fight_groups", "kampf"), ("mining_groups", "bergbau")):
        lst = getattr(win, attr)
        if not lst:
            continue
        win._edit_open("group", lst[0].name)
        pump()
        shot(win, f"gruppe-{kurz}")
        win._edit_cancel()
        pump()
    win._edit_open("groups", None)
    shot(win, "gruppen-liste")


def _trigger_fotos(i: int, prefix: str, done: set):
    win._edit_open("trigger", i)
    pump()
    tp = win.trigger_panel
    t = win.triggers[i]
    shot(win, f"{prefix}-zu")
    tp.cond_toggle.setChecked(True)
    pump()
    shot(win, f"{prefix}-bedingung-offen")
    tp.cond_toggle.setChecked(False)
    for k, a in enumerate(t.actions):
        kind = a.kind if a.kind != "op2ki" else "op2ki-" + str((a.op2ki or {}).get("art", ""))
        if kind in done:
            continue
        done.add(kind)
        tp.refresh_actions(expand_index=k)
        pump()
        shot(win, f"{prefix}-aktion-{kind}")
        inhalt = tp.act_scroll.widget()
        if inhalt is not None and inhalt.height() > tp.act_scroll.viewport().height() + 20:
            shot(inhalt, f"{prefix}-aktion-{kind}-ganz")
        # Wenn-Dann: Bedingungsdialog
        if a.kind == "if" and getattr(a, "conditions", None):
            from app.dialogs.condition_dialog import ConditionEditDialog
            c = a.conditions[0]
            modal(lambda: ConditionEditDialog(win, c, variables=win.variables).exec(),
                  "dialog-wenn-bedingung")
    win._edit_cancel()
    pump()


def trigger():
    done: set = set()
    for i in range(len(win.triggers)):
        _trigger_fotos(i, f"trigger{i + 1}", done)


def trigger_op2ki():
    from mission_model import TriggerAction, TriggerDef
    daten = [
        {"spieler": 1, "art": "phase", "id": 1,
         "bauen": [{"typ": "mapCommonOreSmelter", "n": 2, "x": 40, "y": 30, "r": 6}],
         "forschen": [3401], "fahrzeuge": [{"typ": "mapLynx", "waffe": "mapMicrowave", "n": 4}],
         "grund": True, "reihe": False},
        {"spieler": 1, "art": "angriff", "ziel": "basis", "zielspieler": 0, "x": 50, "y": 50,
         "angriffsart": "basis", "parallel": False, "emp": "", "truppe": "auto", "anzahl": 8,
         "einheiten": [], "rueckzug": 30, "frist": 20000},
        {"spieler": 1, "art": "verteidigung", "truppe": "auto", "anzahl": 6, "einheiten": [],
         "bereich": {"x": 30, "y": 30, "width": 10, "height": 8}, "turm": "", "patrouille": ""},
        {"spieler": 1, "art": "basis", "x": 60, "y": 40, "zweck": "erz", "bake_x": -1, "bake_y": -1},
        {"spieler": 1, "art": "drehbuchAus"},
        {"spieler": 1, "art": "befehl", "text": "phase=2\nbauen=Tokamak:1"},
    ]
    t = TriggerDef(name="KI_Befehle")
    t.actions = [TriggerAction(kind="op2ki", op2ki=d) for d in daten]
    win.triggers.append(t)
    win.trigger_panel.load()
    win._outline_refresh()
    _trigger_fotos(len(win.triggers) - 1, "trigger-op2ki", set())


def bedingungen():
    win._edit_open("conditions", None)
    shot(win, "sieg-niederlage-liste")
    win._edit_cancel()
    if win.victories:
        win._edit_open("win", 0)
        shot(win, "sieg-bedingung")
        win._edit_cancel()
    if win.defeats:
        win._edit_open("lose", 0)
        shot(win, "niederlage-bedingung")
        win._edit_cancel()


def dialoge():
    modal(win.edit_setup, "dialog-mission-einstellungen")
    modal(win.edit_players, "dialog-spieler")
    modal(win.choose_output, "dialog-ausgabe")
    modal(win.edit_custom_actions, "dialog-eigene-aktionen")
    modal(win.show_about, "dialog-ueber")
    modal(win.show_code, "dialog-code-anzeigen")
    modal(win.save_project_as, "dialog-speichern-unter")
    modal(win.save_map_as, "dialog-karte-speichern-unter")
    modal(win.open_map, "dialog-karte-oeffnen")


def bauen():
    """Bauen ohne echten Bau: Arbeiter durch Attrappe ersetzt."""
    import app.window_build as wb
    from PySide6.QtCore import QObject, Signal

    class _Attrappe(QObject):
        ok = Signal(object)
        err = Signal(str)

        def __init__(self, *a, **k):
            super().__init__()

        def start(self):
            pass

    alt = wb.BuildWorker
    wb.BuildWorker = _Attrappe
    try:
        modal(win.do_build, "bauen-luecken-rueckfrage")   # nur falls TODO-Luecken
        if getattr(win, "_progress", None) is not None and win._progress.isVisible():
            shot(win._progress, "bauen-fortschritt")
            with_popup(win, win._progress, "bauen-fortschritt-im-fenster")
            modal(lambda: win._build_err("cl.exe: error C2065: 'x': nicht deklarierter Bezeichner\n"
                                         "(Beispielfehler fuer das Foto)"), "bauen-fehler")
    finally:
        wb.BuildWorker = alt


def ansicht():
    for a in (win.trigger_overlay_action, win.group_overlay_action,
              win.planned_objects_action, win.resource_icons_action, win.resource_legend_action):
        if a.isCheckable() and not a.isChecked():
            a.trigger()
    pump()
    shot(win, "ansicht-alle-ebenen-an")
    for d in (win.overview_dock, win.history_dock, win.validation_dock):
        d.show()
    pump(40)
    shot(win, "docks-uebersicht-verlauf-pruefung")
    for d in (win.overview_dock, win.history_dock, win.validation_dock):
        d.hide()
    for a in (win.trigger_overlay_action, win.group_overlay_action,
              win.planned_objects_action, win.resource_legend_action):
        if a.isCheckable() and a.isChecked():
            a.trigger()
    pump()


def statusleiste():
    sb = win.statusBar()
    shot(sb, "statusleiste")
    from PySide6.QtWidgets import QToolBar
    tb = win.findChild(QToolBar, "toolbar_mission")
    if tb is not None:
        shot(tb, "kopfleiste")


def kartenmodus():
    win._mode_set("map")
    pump(40)
    shot(win, "kartenmodus-gelaende")
    shot(win._left_side, "kartenmodus-seitenleiste")
    shot(win.terrain_panel, "kartenmodus-gelaende-panel")


def neue_karte():
    win.new_generated_map()
    pump(20)
    p = win.newmap_panel
    if p is None:
        print("kein Neue-Karte-Panel")
        return
    # Erzeugen sofort anstossen statt auf den Entprell-Timer zu warten.
    # Trigger generation right away instead of waiting for the debounce timer.
    fertig_warten(p)
    p._timer.stop()
    p._regenerate()
    fertig_warten(p)
    shot(win, "neue-karte-standard")
    keys = list(p._groups) + ["info"]
    for k in keys:
        p.set_group_open(k, True)
    pump(20)
    shot(win, "neue-karte-alle-gruppen-offen")
    shot(p, "neue-karte-panel-alle-offen")
    for hh in (800, 600):
        win.resize(1600, hh)
        pump(40)
        shot(win, f"neue-karte-alle-offen-hoehe{hh}")
    win.resize(1600, 950)
    for k in keys:
        p.set_group_open(k, False)
    pump(20)
    shot(win, "neue-karte-alle-gruppen-zu")
    for k in keys:
        p.set_group_open(k, k in ("gelaende", "spieler"))
    pump()
    try:
        p.discard()
    except Exception:
        traceback.print_exc()
    pump(30)


def forschungsbaum():
    win._mode_set("techtree")
    pump(40)
    shot(win, "forschungsbaum")
    w = win._techtree_side
    if w is not None and w.tree.cards:
        w.select(sorted(w.tree.cards)[5])
        pump()
        shot(win, "forschungsbaum-thema-gewaehlt")
    win._mode_set("mission")


def klein():
    for (bw, hh) in ((1280, 800), (1024, 600)):
        win.resize(bw, hh)
        pump(40)
        shot(win, f"klein-{bw}x{hh}-gliederung")
        if win.triggers:
            win._edit_open("trigger", 0)
            win.trigger_panel.refresh_actions(expand_index=0)
            pump(30)
            shot(win, f"klein-{bw}x{hh}-trigger")
            win._edit_cancel()
        win._mode_set("map")
        pump(30)
        shot(win, f"klein-{bw}x{hh}-kartenmodus")
        win._mode_set("mission")
    win.resize(1600, 950)


def breit():
    win.resize(1920, 1080)
    pump(40)
    shot(win, "breit-1920x1080-gliederung")
    win.resize(1600, 950)


def main() -> int:
    global app, win, ZIEL, NUR
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ziel", required=True, help="Ordner fuer die Bilder")
    ap.add_argument("--nur", default="", help="nur Bereiche, deren Name dies enthaelt")
    args = ap.parse_args()
    ZIEL = Path(os.path.expanduser(args.ziel))
    ZIEL.mkdir(parents=True, exist_ok=True)
    NUR = args.nur

    app = QApplication(sys.argv)
    from app.style import build_stylesheet
    from app.window import EditorWindow
    import appconfig            # liegt in codegen/, Pfad setzt app.common
    app.setStyleSheet(build_stylesheet())
    # Kein "zuletzt geoeffnetes Projekt wieder oeffnen?" beim Start (der
    # Aufruf ist schon im Konstruktor geplant, daher an der Klasse ersetzen);
    # den Eintrag der config.ini am Ende wiederherstellen.
    # No reopen prompt at start-up; restore the config.ini entry at the end.
    letzte_mission = appconfig.last_mission()
    EditorWindow._maybe_reopen_last_mission = lambda *_a, **_k: None
    win = EditorWindow()
    win.resize(1600, 950)
    win.show()
    pump(80)
    time.sleep(0.5)
    pump(40)

    # Wachhund: unerwartete modale Dialoge fotografieren und schliessen,
    # damit der Lauf nicht haengt. Watchdog for unexpected modal dialogs.
    def wachhund():
        w = QApplication.activeModalWidget()
        if _modal_aktiv[0] == 0 and w is not None and w is not win and w.isVisible():
            shot(w, "unerwartet-" + (w.windowTitle() or type(w).__name__).replace(" ", "_")[:30])
            w.done(0) if hasattr(w, "done") else w.close()
    global _wachhund
    _wachhund = QTimer()
    _wachhund.timeout.connect(wachhund)
    _wachhund.start(4000)

    schritt(leer_start)
    schritt(menues)
    schritt(neue_karte)
    # Ab hier mit Beispielprojekt / from here on with the sample project
    NUR_alt, NUR = NUR, ""
    schritt(projekt_laden)
    NUR = NUR_alt
    for fn in (gliederung, platzieren, objekt_dialog, gruppen, trigger, trigger_op2ki,
               bedingungen, dialoge, ansicht, statusleiste, kartenmodus,
               forschungsbaum, breit, klein, bauen):
        schritt(fn)
    try:
        appconfig.set_last_mission(letzte_mission)
    except Exception:
        traceback.print_exc()
    (ZIEL / "liste.txt").write_text("\n".join(_liste) + "\n", encoding="utf-8")
    print(f"{len(_liste)} Bilder in {ZIEL}")
    sys.stdout.flush()
    # Beim normalen Beenden stuerzt PySide offscreen gelegentlich ab (Segfault
    # im Aufraeumen); die Bilder sind dann schon geschrieben.
    # PySide sometimes segfaults while tearing down offscreen; skip teardown.
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
