"""Zeitmessung "Neue Karte" mit dem gelernten Generator (Issue editor#14).

Startet das echte ``EditorWindow`` ohne Bildschirm, oeffnet das Panel
"Neue Karte", stellt Vorlage "netz" und die Groesse ein und misst von
"Rechnung starten" bis zur fertig gezeichneten Karte, aufgeteilt in Skizze,
Generieren, Uebernehmen (apply_to_map, Szene, Uebersicht) und erstes Zeichnen.
Am Ende steht der Hash der Kacheln (gleich fuer jede Threadzahl).

Aufruf:  QT_QPA_PLATFORM=offscreen OP2MAPLIB_PATH=... \
         python editor/tests/neukarte_messung.py 1024 512 [threads] [schnell|gut]

Timing of "new map" with the learned generator: real window, offscreen, from
starting the computation to the painted map, split into stages; prints the
tile hash at the end (equal for every thread count).
"""
from __future__ import annotations

import hashlib
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EDITOR_DIR = HERE.parent
if str(EDITOR_DIR) not in sys.path:
    sys.path.insert(0, str(EDITOR_DIR))

from PySide6.QtCore import QTimer                      # noqa: E402
from PySide6.QtWidgets import QApplication             # noqa: E402

TIMES: dict[str, float] = {}


def stopwatch(obj, name: str, key_: str):
    """Methode/Funktion `name` von `objekt` mit Zeitmessung umhuellen."""
    old_value = getattr(obj, name)

    def new_value(*a, **k):
        t = time.perf_counter()
        try:
            return old_value(*a, **k)
        finally:
            TIMES[key_] = TIMES.get(key_, 0.0) + time.perf_counter() - t
    setattr(obj, name, new_value)


def main() -> int:
    w = int(sys.argv[1]) if len(sys.argv) > 1 else 1024
    h = int(sys.argv[2]) if len(sys.argv) > 2 else 512
    threads = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    level_ = sys.argv[4] if len(sys.argv) > 4 else "schnell"
    app = QApplication(sys.argv[:1])
    from app.window import EditorWindow
    from app import maplib
    import mapgen
    win = EditorWindow()
    win.resize(1600, 950)
    win.show()
    win._maybe_reopen_last_mission = lambda *_a, **_k: None
    code = {"c": 1}

    stopwatch(maplib, "sketch_", "Skizze (Vorschau)")
    stopwatch(maplib, "generate_map_learned", "Generieren")
    stopwatch(mapgen, "apply_to_map", "  apply_to_map")
    stopwatch(win, "_rebuild_scene_from_map", "  Szene neu")
    stopwatch(win, "_refresh_overview", "  Uebersicht")
    stopwatch(win, "apply_generated_map", "Uebernehmen gesamt")

    def end_part(panel, t0):
        if panel._worker is not None or panel._result is None:
            QTimer.singleShot(50, lambda: end_part(panel, t0))
            return
        try:
            t = time.perf_counter()
            win.view.viewport().grab()
            app.processEvents()
            TIMES["Erstes Zeichnen"] = time.perf_counter() - t
            total = time.perf_counter() - t0
            print(f"== Neue Karte {w}x{h} {level_}, Threads {maplib.threads_text(threads)}")
            for k, v in TIMES.items():
                print(f"  {k:<24} {v:8.2f} s")
            print(f"  {'GESAMT':<24} {total:8.2f} s")
            tile_list = panel._result.tiles
            print("Hash", hashlib.sha1(tile_list.tobytes()).hexdigest()[:16])
            code["c"] = 0
        except Exception:
            import traceback
            traceback.print_exc()
        finally:
            sys.stdout.flush()
            os._exit(code["c"])   # Absturz beim Beenden umgehen / skip exit crash

    def go():
        try:
            win.new_generated_map()
            panel = win.newmap_panel
            panel._timer.stop()
            panel.net_threads.setValue(threads)
            i = next(j for j in range(panel.size_combo.count())
                     if tuple(panel.size_combo.itemData(j)) == (w, h))
            panel.size_combo.blockSignals(True)
            panel.size_combo.setCurrentIndex(i)
            panel.size_combo.blockSignals(False)
            panel._timer.stop()
            TIMES.clear()
            t0 = time.perf_counter()
            panel._net_start(level_)
            QTimer.singleShot(50, lambda: end_part(panel, t0))
        except Exception:
            import traceback
            traceback.print_exc()
            sys.stdout.flush()
            os._exit(1)

    QTimer.singleShot(500, go)
    app.exec()
    return code["c"]


if __name__ == "__main__":
    sys.exit(main())
