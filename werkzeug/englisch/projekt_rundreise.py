#!/usr/bin/env python3
"""Projektdateien laden, gesammelte Projektdaten und erzeugten Missionscode als JSON ausgeben (editor#6).
Aufruf im Repo: QT_QPA_PLATFORM=offscreen python werkzeug/englisch/projekt_rundreise.py <ausgabe.json> <op2proj>...
Vergleich: dasselbe auf dem deutschen Stand (main) laufen lassen, Ausgaben muessen gleich sein."""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / "editor"))
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication(sys.argv[:1])
for n in ("critical", "warning", "information"):
    setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
from app.window import EditorWindow
win = EditorWindow()
win._maybe_reopen_last_mission = lambda *_a, **_k: None
out = {}
for p in sys.argv[2:]:
    win.open_project(str(Path(p).resolve()))
    d = win._collect_project_data()
    from codegen import generate_levelmain
    out[p] = {"projekt": d, "cpp": generate_levelmain(win.build_mission())}
Path(sys.argv[1]).write_text(json.dumps(out, indent=1, sort_keys=True, default=str, ensure_ascii=False))
print(len(out), "Projekte")
