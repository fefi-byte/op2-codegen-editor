"""Wo liegt Outpost 2? -- einmal fuer alle Werkzeuge in `mapview`.

Reihenfolge: Umgebungsvariable `OP2_GAME`, dann `game_path` aus der
`config.ini` des Editors (`codegen/appconfig.py`), dann die GOG-Standard-
installation. Frueher stand der GOG-Pfad fest in Tests und Lernskripten --
auf jedem anderen Rechner war die Suite dadurch dauerhaft rot.

Where Outpost 2 lives, for every tool in `mapview`: env var `OP2_GAME`, then
the editor's config.ini, then the GOG default.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

GOG = Path(r"C:\Program Files (x86)\GOG Galaxy\Games\Outpost 2")
_ROOT = Path(__file__).resolve().parent.parent


def game_folder() -> Path:
    candidates = []
    if os.environ.get("OP2_GAME"):
        candidates.append(Path(os.environ["OP2_GAME"]))
    try:
        sys.path.insert(0, str(_ROOT / "codegen"))
        import appconfig
        p = str(appconfig.game_path())
        if p and p != ".":
            candidates.append(Path(p))
    except Exception as e:                       # config fehlt/kaputt
        print(f"spielpfad: config.ini nicht lesbar ({e})", file=sys.stderr)
    candidates.append(GOG)
    for k in candidates:
        if (k / "maps.vol").exists() or (k / "OPU").exists():
            return k
    return candidates[0]


def map_read(name: str) -> bytes | None:
    """Eine Originalkarte als Bytes -- lose Datei oder aus `maps.vol`."""
    folder_ = game_folder()
    lose = next(folder_.rglob(name), None) if folder_.exists() else None
    if lose is not None:
        return lose.read_bytes()
    vol = folder_ / "maps.vol"
    if vol.exists():
        from vol import VolFile
        try:
            return VolFile(str(vol)).read_file(name)
        except Exception:
            return None
    return None
