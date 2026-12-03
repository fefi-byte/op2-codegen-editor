"""Outpost-2-Ordner beim Start pruefen und bei Bedarf waehlen lassen.

Gueltig ist ein Outpost-2-1.4.1-Ordner mit OPU/OPULauncher.exe. Fehlt er unter
``game_path`` aus der config.ini, waehlt der Nutzer ihn per Ordnerdialog; der
Pfad wird dann in die config.ini geschrieben.

Checks the Outpost 2 folder at start-up and lets the user choose it if needed.
A valid folder is an Outpost 2 1.4.1 folder with OPU/OPULauncher.exe. If it is
missing under ``game_path`` from config.ini, the user picks it in a folder
dialog and the path is written to config.ini.
"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent.parent
for _p in (_ROOT / "codegen", _ROOT / "mapview"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import appconfig
from PySide6.QtWidgets import QFileDialog, QMessageBox

from . import i18n
from .i18n import tr


def is_op2_folder(folder_: Path) -> bool:
    """True, wenn ``ordner`` OPU/OPULauncher.exe enthaelt (Outpost 2 1.4.1)."""
    return (folder_ / "OPU" / "OPULauncher.exe").is_file()


def _normalize(folder_: Path) -> Path:
    # Wer den OPU-Ordner selbst waehlt, meint dessen Elternordner.
    # Choosing the OPU folder itself means its parent.
    if folder_.name.lower() == "opu" and (folder_ / "OPULauncher.exe").is_file():
        return folder_.parent
    return folder_


def ensure() -> bool:
    """Gueltigen Spielordner sicherstellen. False = Nutzer hat abgebrochen.

    Make sure a valid game folder is configured. False = the user cancelled.
    """
    appconfig.ensure_default_file()
    i18n.init(appconfig.language())
    current = appconfig.game_path()
    if is_op2_folder(current):
        return True
    # Aeltere config.ini zeigen oft direkt auf den OPU-Ordner: still auf den Hauptordner umstellen.
    # Older config.ini files often point at the OPU folder itself: switch to the main folder quietly.
    top_ = _normalize(current)
    if top_ != current and is_op2_folder(top_):
        appconfig.set_game_path(str(top_))
        return True

    text = tr("op2_folder.missing_text", path=current)
    start = str(current if current.is_dir() else Path.home())
    while True:
        answer = QMessageBox.question(
            None, tr("op2_folder.title"), text,
            QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Ok)
        if answer != QMessageBox.Ok:
            return False
        chosen = QFileDialog.getExistingDirectory(
            None, tr("op2_folder.dialog_title"), start)
        if not chosen:
            continue
        folder_ = _normalize(Path(chosen))
        if is_op2_folder(folder_):
            appconfig.set_game_path(str(folder_))
            return True
        start = chosen
        text = tr("op2_folder.invalid_text", path=folder_)
