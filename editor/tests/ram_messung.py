"""Speicher- und Zeitmessung der Kartenansicht (Issue editor#3).

Startet das echte ``EditorWindow`` ohne Bildschirm, erzeugt eine Karte der
angegebenen Groesse (klassischer Generator, OP2MappingLib), zeigt sie an,
scrollt und zoomt durch und malt ein paar Bloecke. Gemessen werden die
Spitze des Arbeitsspeichers (ru_maxrss) und die Zeiten je Schritt.

Aufruf:  QT_QPA_PLATFORM=offscreen OP2MAPLIB_PATH=... \
         python editor/tests/ram_messung.py 1024 512

Memory and timing measurement of the map view (issue editor#3): generate a
map of the given size, show it, scroll/zoom across it and paint a few blocks.
Reports peak RSS (ru_maxrss) and timings per step.
"""
from __future__ import annotations

import resource
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EDITOR_DIR = HERE.parent
if str(EDITOR_DIR) not in sys.path:
    sys.path.insert(0, str(EDITOR_DIR))

from PySide6.QtCore import QTimer                      # noqa: E402
from PySide6.QtWidgets import QApplication             # noqa: E402


def rss_mb() -> float:
    """Aktueller Arbeitsspeicher in MB. Current resident set in MB."""
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return 0.0


def peak_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def pump(app, n=5):
    for _ in range(n):
        app.processEvents()


def zeichnen(win, app) -> float:
    """Sichtbaren Ausschnitt einmal wirklich rendern, Dauer in ms."""
    t = time.perf_counter()
    win.view.viewport().grab()
    pump(app, 2)
    return (time.perf_counter() - t) * 1000


def messen(win, app, w: int, h: int) -> None:
    import mapgen
    from app import maplib

    print(f"Start: RSS {rss_mb():.0f} MB, Spitze {peak_mb():.0f} MB")
    t = time.perf_counter()
    params = mapgen.MapGenParams(width=w, height=h, seed=1)
    gen = maplib.generieren(params)
    t_gen = (time.perf_counter() - t) * 1000
    t = time.perf_counter()
    win.apply_generated_map(gen, params)
    pump(app)
    t_apply = (time.perf_counter() - t) * 1000
    t_fit = zeichnen(win, app)
    print(f"Generieren {t_gen:.0f} ms, Uebernehmen {t_apply:.0f} ms, "
          f"Gesamtansicht zeichnen {t_fit:.0f} ms; RSS {rss_mb():.0f} MB, "
          f"Spitze {peak_mb():.0f} MB")

    # Scrollen bei 1:1 / scrolling at 1:1
    from tileset import TILE
    view = win.view
    view.zoom_default()
    zeiten = []
    for i in range(12):
        x = (i * 0.37 % 1.0) * w * TILE
        y = (i * 0.61 % 1.0) * h * TILE
        view.centerOn(x, y)
        zeiten.append(zeichnen(win, app))
    print(f"Scrollen 1:1: Mittel {sum(zeiten)/len(zeiten):.1f} ms, "
          f"max {max(zeiten):.1f} ms; RSS {rss_mb():.0f} MB")

    # Zoomstufen / zoom levels
    zeiten = []
    for s in (0.5, 0.25, 0.125, 0.06, 1.0, 2.0):
        view.resetTransform()
        view.scale(s, s)
        view.centerOn(w * TILE / 2, h * TILE / 2)
        zeiten.append(zeichnen(win, app))
    print("Zoomen 0.5/0.25/0.125/0.06/1/2: "
          + " ".join(f"{z:.0f}" for z in zeiten) + f" ms; RSS {rss_mb():.0f} MB")

    # Malen: Bloecke mit einer vorhandenen Kachel / paint blocks
    view.resetTransform()
    m = win.map
    kachel = m.tile_mapping_index(w // 2, h // 2)
    zelle = m.cell_type(w // 2, h // 2)
    zeiten = []
    for i in range(8):
        x0 = int((i * 0.29 % 1.0) * (w - 24))
        y0 = int((i * 0.47 % 1.0) * (h - 24))
        aend = [(x, y, kachel, zelle) for y in range(y0, y0 + 24)
                for x in range(x0, x0 + 24)]
        view.centerOn((x0 + 12) * TILE, (y0 + 12) * TILE)
        t = time.perf_counter()
        win._terrain_uebernehmen(aend, "Messung")
        win.view.viewport().grab()
        pump(app, 2)
        zeiten.append((time.perf_counter() - t) * 1000)
    print(f"Malen 24x24: Mittel {sum(zeiten)/len(zeiten):.1f} ms, "
          f"max {max(zeiten):.1f} ms; RSS {rss_mb():.0f} MB")
    t = time.perf_counter()
    for _ in range(8):
        win.undo()
    zeichnen(win, app)
    print(f"8x Rueckgaengig {(time.perf_counter() - t) * 1000:.0f} ms")
    mb = getattr(win._map_item, "zwischenspeicher_mb", None)
    if mb is not None:
        print(f"Block-Zwischenspeicher {mb():.0f} MB")
    print(f"ERGEBNIS {w}x{h}: Spitze {peak_mb():.0f} MB, Ende RSS {rss_mb():.0f} MB")


def main() -> int:
    w = int(sys.argv[1]) if len(sys.argv) > 1 else 128
    h = int(sys.argv[2]) if len(sys.argv) > 2 else w
    app = QApplication(sys.argv[:1])
    from app.window import EditorWindow
    win = EditorWindow()
    win.resize(1600, 950)
    win.show()
    win._maybe_reopen_last_mission = lambda *_a, **_k: None
    code = {"c": 1}

    def go():
        try:
            messen(win, app, w, h)
            code["c"] = 0
        except Exception:
            import traceback
            traceback.print_exc()
        finally:
            sys.stdout.flush()
            import os
            os._exit(code["c"])   # Absturz beim Beenden umgehen / skip exit crash

    QTimer.singleShot(500, go)
    app.exec()
    return code["c"]


if __name__ == "__main__":
    sys.exit(main())
