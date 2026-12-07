"""Mission-Ordner: jede Mission ist ein eigener self-contained Ordner (OP2MissionSDK-Variante).

Inhalt:
  - mission.op2proj   (Editor-Projektdatei, JSON)
  - mission.cpp       (generiert -- Outpost2DLL + OP2Helper + HFL)
  - op2_log.hpp       (1:1 aus Template, file logging)
  - op2_crash.hpp     (1:1 aus Template, SEH guards)
  - version.rc.in     (Windows version info, von CMake befuellt)
  - CMakeLists.txt    (CMake-Projekt, SDK-Pfad einkonfiguriert)
  - <name>.map        (Karte-Kopie)
  - <NAME>TEK.TXT     (eigener Forschungsbaum der Mission, z. B. MEINETEK.TXT)
  - build.bat, README.md

Ziel: jeder kann mit `git clone --recursive` + `build.bat` die Mission
kompilieren, ohne den Editor zu brauchen. MSVC-Pflicht (Outpost2.lib).
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import uuid
from pathlib import Path
from typing import Any

import appconfig

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def _slugify(name: str) -> str:
    """Wandelt einen Mission-Namen in einen ordner-/dateisystemtauglichen Slug."""
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip())
    slug = slug.strip("_-")
    return slug or "Mission"


def _project_guid_from_folder(folder: Path) -> str:
    """Stabiler GUID pro Mission-Ordnernamen (so dass Re-Saves den Wert behalten)."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"op2-codegen-editor:{folder.name}")).upper()


def _apply_placeholders(text: str, repl: dict[str, str]) -> str:
    for key, val in repl.items():
        text = text.replace(key, val)
    return text


def _copy_template(name: str, dest: Path, repl: dict[str, str] | None = None) -> None:
    src = TEMPLATES_DIR / name
    text = src.read_text(encoding="utf-8")
    if repl:
        text = _apply_placeholders(text, repl)
    dest.write_text(text, encoding="utf-8")


# Die Forschungsbaeume des Spiels. Eine Mission bekommt immer eine eigene
# Datei mit anderem Namen: das Spiel laedt den Baum neben der Missions-DLL, und
# eine zweite multitek.txt dort koennte das Original fuer andere Partien
# ueberdecken. The game's own tech trees; a mission always gets its own file.
STOCK_TECHTREES = frozenset({"multitek.txt", "edentek.txt", "ply_tek.txt", "tutortek.txt"})


def project_techtree_name(mission_name: str, taken: set[str] | frozenset[str] = STOCK_TECHTREES) -> str:
    """8.3-Name fuer den Forschungsbaum einer Mission, z. B. "MEINETEK.TXT".

    8.3 name for a mission's tech tree, never one of `taken` (lower case)."""
    base = re.sub(r"[^A-Za-z0-9]", "", mission_name or "").upper()[:5] or "MISSN"
    name = f"{base}TEK.TXT"
    n = 1
    while name.lower() in {t.lower() for t in taken}:
        name = f"{base[:4]}{n}TEK.TXT"
        n += 1
    return name


def find_map_source(map_name: str, search_dirs: list[Path]) -> Path | None:
    """Sucht die Originalkarte (zum Kopieren in den Mission-Ordner)."""
    if not map_name:
        return None
    for d in search_dirs:
        if not d or not d.is_dir():
            continue
        cand = d / map_name
        if cand.is_file():
            return cand
        for sub in ("maps", "base/maps", "OPU/maps", "OPU/base/maps"):
            cand = d / sub / map_name
            if cand.is_file():
                return cand
    return None


def write_mission_folder(
    folder: Path,
    *,
    mission_name: str,
    map_name: str,
    project_data: dict[str, Any],
    level_main_cpp: str,
    map_source: Path | None,
    techtree_source: Path | None = None,
    techtree_name: str = "",
    dll_basename: str = "cMission",
    briefing: str = "",
) -> dict[str, Path]:
    """Schreibt eine vollstaendige OP2MissionSDK-Mission in den Ordner.

    `level_main_cpp` wird als `mission.cpp` geschrieben. Eine leere oder
    nicht-SDK-Eingabe faellt auf das `mission.cpp.template` zurueck.
    """
    folder.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}

    namespace = _slugify(mission_name)
    repl = {
        "__MISSION_NAMESPACE__": namespace,
        "__MISSION_NAME__": mission_name,
        "__DLL_BASENAME__": dll_basename,
        "__MAP_FILENAME__": map_name or "on1_01.map",
        "__TECHTREE_FILENAME__": techtree_name or "MULTITEK.TXT",
        # Absoluter Pfad statt fixem relativen Pfad -- funktioniert im
        # Dev-Checkout genauso wie in einer aus dem Release-ZIP entpackten
        # Mission (siehe appconfig.op2sdk_dir()).
        # Absolute path instead of a fixed relative path -- works in the dev
        # checkout the same as in a mission extracted from the release ZIP
        # (see appconfig.op2sdk_dir()).
        "__OP2SDK_DIR__": appconfig.op2sdk_dir().as_posix(),
    }

    # 1) Editor-Projektdatei
    proj_path = folder / "mission.op2proj"
    proj_path.write_text(json.dumps(project_data, indent=2), encoding="utf-8")
    written["project"] = proj_path

    # 2) mission.cpp -- wenn der Codegen schon SDK-Code liefert, nehmen wir
    #    den; sonst die platzhalter-gefuellte Template-Datei.
    mcpp = folder / "mission.cpp"
    if level_main_cpp and level_main_cpp.lstrip().startswith("//") and "Outpost2DLL.h" in level_main_cpp:
        mcpp.write_text(level_main_cpp, encoding="utf-8")
    else:
        _copy_template("mission.cpp.template", mcpp, repl)
    written["mission_cpp"] = mcpp

    # 3) Logging/Crash-Scaffolding (1:1 kopiert) + version.rc.in
    for name in ("op2_log.hpp", "op2_crash.hpp", "version.rc.in"):
        target = folder / name
        _copy_template(name, target)
        written[name] = target

    # 3a) op2-ki (eigenes Projekt): ihre Schnittstelle (zwei Header) aus dem
    #     op2-ki-Ordner aus config.ini -- nur, wenn ein Spieler sie nutzt.
    # 3a) op2-ki (separate project): its interface (two headers) from the
    #     op2-ki folder in config.ini -- only when a player uses it.
    if '#include "op2ki.hpp"' in (level_main_cpp or ""):
        from .i18n import tr
        file_list = appconfig.op2ki_files()
        if file_list is None:
            raise SystemExit(tr("op2ki.fehlt", file_path=str(appconfig.op2ki_dir() or "")))
        for name in ("op2ki.hpp", "op2ki_bruecke.hpp"):
            target = folder / name
            shutil.copy2(file_list[name], target)
            written[name] = target

    # 3b) Vor-Spielstart-Briefing: Dialog-Quelle, Ressourcen-Skript und der
    #     Text als ANSI-Datei (RICHEDIT erwartet cp1252 + CRLF).
    # 3b) Pre-game briefing: dialog source, resource script and the text as
    #     an ANSI file (RICHEDIT expects cp1252 + CRLF).
    if (briefing or "").strip():
        for tpl, out_name in (("briefing_dialog.cpp.template", "briefing_dialog.cpp"),
                              ("briefing.rc.template", "briefing.rc"),
                              ("briefing_resource.h.template", "resource.h")):
            target = folder / out_name
            _copy_template(tpl, target)
            written[out_name] = target
        crlf = "\r\n"
        text = briefing.replace(crlf, "\n").replace("\n", crlf)
        btxt = folder / "briefing.txt"
        btxt.write_bytes(text.encode("cp1252", errors="replace"))
        written["briefing.txt"] = btxt
    else:
        # Briefing entfernt: alte Dateien loeschen, sonst baut CMake den
        # Dialog weiter mit ein und zeigt den veralteten Text.
        # Briefing removed: delete stale files, otherwise CMake keeps
        # building the dialog and shows the outdated text.
        for out_name in ("briefing_dialog.cpp", "briefing.rc",
                         "resource.h", "briefing.txt"):
            try:
                (folder / out_name).unlink()
            except FileNotFoundError:
                pass

    # 4) Karte kopieren (sofern gefunden)
    if map_source and map_source.is_file():
        target = folder / map_name
        if not target.exists() or target.stat().st_mtime < map_source.stat().st_mtime:
            shutil.copy2(map_source, target)
        written["map"] = target

    # 5) Forschungsbaum: die Datei gehoert dem Projekt. Nur anlegen, wenn sie
    #    noch fehlt (neues Projekt, "Speichern unter"); danach aendert sie nur
    #    der Forschungsbaum-Editor.
    # 5) Tech tree: the file belongs to the project. Only created when missing.
    if techtree_name:
        target = folder / techtree_name
        if not target.exists() and techtree_source and techtree_source.is_file():
            shutil.copy2(techtree_source, target)
        if target.exists():
            written["techtree"] = target

    # 6) CMakeLists.txt
    _copy_template("CMakeLists.txt.template", folder / "CMakeLists.txt", repl)
    written["cmake"] = folder / "CMakeLists.txt"

    # 7) build.bat (MSVC-Pflicht -- kein Linux-Build moeglich) + README
    _copy_template("build.bat.template", folder / "build.bat", repl)
    _copy_template("README.md.template", folder / "README.md", repl)
    written["build_bat"] = folder / "build.bat"
    written["readme"] = folder / "README.md"

    return written


def default_projects_dir(game_dir: Path | str | None, fallback: Path) -> Path:
    """Vorgabe-Ordner fuer neue Projekte (editor#31).

    Ist der Spielordner bekannt und hat er OPU/base/maps (OPU 1.4), dann
    dieser: dort liegen auch die OPU-Karten je Unterordner (z. B.
    AxensHome/mp6_01.map), und das Spiel findet die Karte eines Projekts dort
    fuer jede Mission. Sonst wie bisher `fallback` (missions/ im Editor).

    Default folder for new projects: <game>/OPU/base/maps when the game folder
    is known and has it (like the OPU maps, one subfolder each), else
    `fallback` as before."""
    if game_dir:
        for opu in ("OPU", "opu"):
            maps = Path(game_dir) / opu / "base" / "maps"
            if maps.is_dir():
                return maps
    fallback = Path(fallback)
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def folder_free_for_project(folder: Path) -> bool:
    """Darf ein Projekt hierhin? Ja, wenn der Ordner fehlt, leer ist oder
    schon ein Editor-Projekt ist -- nie in einen fremden Ordner wie die
    OPU-Karte AxensHome. May a project go here? Yes when missing, empty or
    already an editor project; never into a foreign folder."""
    folder = Path(folder)
    if not folder.exists():
        return True
    if not folder.is_dir():
        return False
    return is_mission_folder(folder) or not any(folder.iterdir())


def map_copies_beside_dll(folder: Path, map_name: str, game_map: Path | None,
                          dll_dirs: list[Path]) -> list[tuple[Path, Path]]:
    """(Quelle, Ziel)-Paare: die Karte des Projekts neben jede DLL-Kopie.

    Das Original sucht die Karte einer Mission zuerst im Ordner der DLL, dann
    in OPU/base und OPU/maps (mit Unterordnern), dann im OPU-Ordner
    (op2-rs catalog.rs `mission_file`). Liegt das Projekt woanders (z. B.
    missions/ im Editor), fand das Spiel die Karte nicht und die Mission
    startete nicht. Eine Karte des Spiels (`game_map` liegt weder im Projekt
    noch neben einer DLL) wird nicht kopiert -- die findet das Spiel selbst.

    (source, target) pairs: the project's map next to each DLL copy, as the
    original looks beside the DLL first. A stock map of the game is not copied."""
    folder = Path(folder)
    if not map_name:
        return []
    src = folder / map_name
    if not src.is_file():
        return []
    own = {folder.resolve(), *(Path(d).resolve() for d in dll_dirs)}
    if game_map is not None and Path(game_map).resolve().parent not in own:
        return []
    out = []
    for d in dll_dirs:
        d = Path(d)
        if d.resolve() != folder.resolve() and (src, d / map_name) not in out:
            out.append((src, d / map_name))
    return out


def same_content(src: Path, dst: Path) -> bool:
    """True, wenn `dst` schon existiert und byteweise gleich `src` ist (erst
    Groesse, dann Inhalt). Zeitstempel zaehlen nicht: eine frisch gebaute,
    aber gleiche Datei muss nicht noch einmal kopiert werden.

    True if `dst` exists and equals `src` byte for byte (size first, then
    content). Timestamps do not count."""
    import filecmp
    src, dst = Path(src), Path(dst)
    try:
        if not dst.is_file() or src.stat().st_size != dst.stat().st_size:
            return False
        return filecmp.cmp(src, dst, shallow=False)
    except OSError:
        return False


def pending_copies(pairs) -> list[tuple[Path, Path]]:
    """Aus (Quelle, Ziel)-Paaren die, die wirklich kopiert werden muessen:
    doppelte Ziele und Ziele mit gleichem Inhalt fallen weg (editor#62).

    The (source, target) pairs that really need copying: duplicate targets
    and targets with identical content are dropped (editor#62)."""
    out, seen = [], set()
    for src, dst in pairs:
        src, dst = Path(src), Path(dst)
        key = str(dst.resolve()).lower() if sys.platform == "win32" else str(dst.resolve())
        if key in seen:
            continue
        seen.add(key)
        try:
            if src.resolve() == dst.resolve():
                continue
        except OSError:
            pass
        if not same_content(src, dst):
            out.append((src, dst))
    return out


def target_locked(dst: Path) -> bool:
    """Kann `dst` nicht zum Schreiben geoeffnet werden? Unter Windows haelt ein
    laufendes Outpost 2 seine Missions-DLL und op2ki.dll offen -- dann
    scheitert schon das Oeffnen (Permission denied). Geoeffnet wird im
    Anhaengemodus, der Inhalt bleibt unberuehrt. Fehlt die Datei, ist sie
    nicht gesperrt.

    Can `dst` not be opened for writing? On Windows a running Outpost 2 keeps
    its mission DLL and op2ki.dll open, so opening fails (Permission denied).
    Opened in append mode, the content is untouched. A missing file is not
    locked."""
    dst = Path(dst)
    if not dst.exists():
        return False
    try:
        with open(dst, "ab"):
            pass
        return False
    except OSError:
        return True


def locked_targets(pairs) -> list[Path]:
    """Ziele aus (Quelle, Ziel)-Paaren, die gerade gesperrt sind.
    Targets of (source, target) pairs that are locked right now."""
    return [Path(dst) for _src, dst in pairs if target_locked(dst)]


def outpost2_running() -> bool:
    """Laeuft Outpost2.exe? Nur unter Windows (tasklist); sonst False.
    Is Outpost2.exe running? Windows only (tasklist); False elsewhere."""
    if sys.platform != "win32":
        return False
    import subprocess
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Outpost2.exe", "/NH"],
                           capture_output=True, text=True, timeout=5,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return "outpost2.exe" in r.stdout.lower()
    except Exception:
        return False


def is_mission_folder(path: Path) -> bool:
    return path.is_dir() and (path / "mission.op2proj").is_file()


def find_op2proj(path: Path) -> Path | None:
    """Gibt die op2proj-Datei zurueck, egal ob `path` der Ordner oder die Datei ist."""
    p = Path(path)
    if p.is_file() and p.suffix.lower() in (".op2proj", ".json"):
        return p
    if p.is_dir() and (p / "mission.op2proj").is_file():
        return p / "mission.op2proj"
    return None


def default_dll_basename(dll_name: str) -> str:
    """`cEditorMission.dll` -> `cEditorMission`. Faellt auf `cMission` zurueck."""
    name = (dll_name or "").strip()
    if not name:
        return "cMission"
    if name.lower().endswith(".dll"):
        name = name[:-4]
    return name or "cMission"
