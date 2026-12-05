"""Zeitprotokoll und volle Rechenleistung fuer den Kartengenerator (editor#14).

Zeitprotokoll: Jede Rechnung des gelernten Generators schreibt eine Tabelle
nach ``logs/neue_karte.log`` (neben config.ini bzw. der EXE): Groesse, Stufe,
Threads, Prozessor, die Zeiten des Editors (Skizze, Generieren, Uebernehmen)
und die Stufentabelle der Bibliothek (OM_MAPGEN_TIMES). Die Bibliothek
schreibt ihre Tabelle nach stderr; das wird in die Datei umgeleitet:

- Windows: Die DLL hat eine eigene, statische C-Laufzeit, die ihr stderr beim
  Laden der DLL von GetStdHandle uebernimmt. Deshalb zeigt STD_ERROR_HANDLE
  waehrend ``import op2maplib`` auf die Protokolldatei (nur Anhaengen) und
  danach wieder auf den alten Wert.
  Die C-Laufzeit puffert stderr, wenn es keine Konsole ist (UCRT); die
  Tabellen der Bibliothek erscheinen daher erst, wenn der Puffer (4 KB) voll
  ist oder der Editor beendet wird -- hinter den Editor-Zeilen.
- sonst: Waehrend der Rechnung wird Dateideskriptor 2 auf die Datei gelegt.

Volle Leistung (nur Windows): Waehrend der Rechnung wird das Power Throttling
(EcoQoS, "Effizienzmodus" im Task-Manager) fuer den Prozess abgeschaltet und
eine Leerlauf-/niedrige Prioritaetsklasse auf "normal" gehoben; danach wird
der alte Zustand wiederhergestellt. Die Rechenthreads der Bibliothek entstehen
erst in der Rechnung und uebernehmen die Prozesseinstellung.

Timing log and full computing power for the map generator: each learned
computation appends a table (editor stages plus the library's
OM_MAPGEN_TIMES stage table, redirected from stderr) to logs/neue_karte.log.
On Windows, power throttling (efficiency mode) is switched off and an
idle/below-normal priority class raised while computing, then restored.
"""
from __future__ import annotations

import contextlib
import os
import platform
import sys
import time
from pathlib import Path

_MAX_BYTES = 1 << 20          # groessere Protokolle werden neu begonnen


def log_file() -> Path:
    """Pfad des Zeitprotokolls. Path of the timing log."""
    import appconfig
    return appconfig.base_dir() / "logs" / "neue_karte.log"


def _prepare() -> Path | None:
    """Protokollordner anlegen, zu grosse Datei neu beginnen -> Pfad oder None."""
    try:
        p = log_file()
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists() and p.stat().st_size > _MAX_BYTES:
            p.unlink()
        return p
    except OSError:
        return None


def write_(text: str) -> None:
    """Text an das Protokoll anhaengen (Fehler werden verschluckt)."""
    p = _prepare()
    if p is None:
        return
    try:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# stderr der Bibliothek / the library's stderr

def library_load(load_data):
    """`laden()` (importiert op2maplib) mit Zeittabelle und umgeleitetem stderr.

    Schaltet OM_MAPGEN_TIMES ein, wenn es nicht gesetzt ist ("0" schaltet es ab).
    Calls `laden()` with OM_MAPGEN_TIMES on and, on Windows, the DLL's stderr
    pointing at the log."""
    os.environ.setdefault("OM_MAPGEN_TIMES", "1")
    if sys.platform != "win32":
        return load_data()
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetStdHandle.restype = wintypes.HANDLE
    k32.GetStdHandle.argtypes = [wintypes.DWORD]
    k32.SetStdHandle.argtypes = [wintypes.DWORD, wintypes.HANDLE]
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    STD_ERROR_HANDLE = wintypes.DWORD(-12 & 0xFFFFFFFF)
    FILE_APPEND_DATA, SYNCHRONIZE = 0x0004, 0x00100000
    SHARE_ALL, OPEN_ALWAYS, NORMAL = 0x7, 4, 0x80
    INVALID = wintypes.HANDLE(-1).value
    p = _prepare()
    h = None
    if p is not None:
        # Nur Anhaengen: jede Schreibung landet am Dateiende, auch wenn der
        # Editor zwischendurch ueber einen eigenen Handle schreibt.
        # Append only: every write goes to the end of the file.
        h = k32.CreateFileW(str(p), FILE_APPEND_DATA | SYNCHRONIZE, SHARE_ALL, None,
                            OPEN_ALWAYS, NORMAL, None)
        if not h or h == INVALID:
            h = None
    old_value = k32.GetStdHandle(STD_ERROR_HANDLE)
    if h is not None:
        k32.SetStdHandle(STD_ERROR_HANDLE, h)   # der Handle bleibt offen (gehoert der DLL)
    try:
        return load_data()
    finally:
        if h is not None:
            k32.SetStdHandle(STD_ERROR_HANDLE, old_value)


@contextlib.contextmanager
def stderr_ins_log():
    """Ausserhalb von Windows: fd 2 waehrend der Rechnung auf das Protokoll legen."""
    if sys.platform == "win32":
        yield
        return
    p = _prepare()
    if p is None:
        yield
        return
    try:
        sys.stderr.flush()
    except Exception:
        pass
    try:
        old_value = os.dup(2)
        fd = os.open(p, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    except OSError:
        yield
        return
    try:
        os.dup2(fd, 2)
        yield
    finally:
        os.dup2(old_value, 2)
        os.close(old_value)
        os.close(fd)


# ---------------------------------------------------------------------------
# Effizienzmodus / power throttling (Windows)

def _kernel32():
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    for name in ("SetProcessInformation", "GetProcessInformation"):
        fn = getattr(k32, name, None)
        if fn is not None:
            fn.restype = wintypes.BOOL
            fn.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
    k32.GetPriorityClass.restype = wintypes.DWORD
    k32.GetPriorityClass.argtypes = [wintypes.HANDLE]
    k32.SetPriorityClass.restype = wintypes.BOOL
    k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    return k32


_PROCESS_POWER_THROTTLING = 4            # PROCESS_INFORMATION_CLASS ProcessPowerThrottling
_EXECUTION_SPEED = 0x1                   # PROCESS_POWER_THROTTLING_EXECUTION_SPEED
_IDLE, _BELOW_NORMAL, _NORMAL = 0x40, 0x4000, 0x20


def _throttle_structure():
    import ctypes
    from ctypes import wintypes

    class PowerThrottlingState(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG),
                    ("StateMask", wintypes.ULONG)]
    return PowerThrottlingState


@contextlib.contextmanager
def full_performance(note: list | None = None):
    """Waehrend des Blocks: kein Power Throttling, mindestens normale Prioritaet.

    `notiz` bekommt eine Zeile ueber den vorherigen Zustand (fuer das Protokoll).
    Ausserhalb von Windows ohne Wirkung.
    During the block: no power throttling, at least normal priority (Windows)."""
    if sys.platform != "win32":
        yield
        return
    import ctypes
    try:
        k32 = _kernel32()
        proc = k32.GetCurrentProcess()
        State = _throttle_structure()
        previous_ = State(1, 0, 0)
        read = bool(getattr(k32, "GetProcessInformation", None)) and bool(
            k32.GetProcessInformation(proc, _PROCESS_POWER_THROTTLING,
                                      ctypes.byref(previous_), ctypes.sizeof(previous_)))
        output = State(1, _EXECUTION_SPEED, 0)     # gesteuert: Drosselung aus / HighQoS
        is_set = bool(k32.SetProcessInformation(proc, _PROCESS_POWER_THROTTLING,
                                                 ctypes.byref(output), ctypes.sizeof(output)))
        category = k32.GetPriorityClass(proc)
        raised = category in (_IDLE, _BELOW_NORMAL) and bool(k32.SetPriorityClass(proc, _NORMAL))
    except Exception as e:                       # alte Windows-Versionen, fehlende Funktionen
        if note is not None:
            note.append(f"Effizienzmodus: nicht steuerbar ({type(e).__name__}: {e})")
        yield
        return
    if note is not None:
        eco = ("an" if previous_.ControlMask & _EXECUTION_SPEED and previous_.StateMask & _EXECUTION_SPEED
               else "aus/System" if read else "unbekannt")
        note.append(f"Effizienzmodus vorher: {eco}, Prioritaetsklasse 0x{category:x}; "
                     f"waehrend der Rechnung: Drosselung {'aus' if is_set else 'NICHT abgeschaltet'}"
                     f"{', Prioritaet normal' if raised else ''}")
    try:
        yield
    finally:
        try:
            if is_set:
                back = State(1, previous_.ControlMask, previous_.StateMask) if read else State(1, 0, 0)
                k32.SetProcessInformation(proc, _PROCESS_POWER_THROTTLING,
                                          ctypes.byref(back), ctypes.sizeof(back))
            if raised:
                k32.SetPriorityClass(proc, category)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Rechner / machine

def cpu_avx2() -> str:
    """Kann der Prozessor AVX2? ("ja"/"nein"/"?") -- die Wahl trifft die Bibliothek."""
    try:
        if sys.platform == "win32":
            import ctypes
            PF_AVX2_INSTRUCTIONS_AVAILABLE = 40
            return "ja" if ctypes.windll.kernel32.IsProcessorFeaturePresent(
                PF_AVX2_INSTRUCTIONS_AVAILABLE) else "nein"
        if Path("/proc/cpuinfo").exists():
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.startswith("flags"):
                    return "ja" if " avx2" in line else "nein"
    except Exception:
        pass
    return "?"


def logical_cores() -> int:
    """Nutzbare logische Prozessoren (Affinitaet beachtet, wo Python es kann).
    Jede Quelle darf fehlen oder None liefern (z. B. aeltere Pythons ohne
    os.process_cpu_count, Windows ohne sched_getaffinity); dann die naechste,
    zuletzt 4. Usable logical processors; every source may be missing/None."""
    for source_name in (getattr(os, "process_cpu_count", None),
                   lambda: len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
                   os.cpu_count):
        if source_name is None:
            continue
        try:
            n = source_name()
        except (OSError, ValueError, TypeError):
            n = None
        if n and int(n) > 0:
            return int(n)
    return 4


class Log:
    """Eine Rechnung im Zeitprotokoll: Kopf, Zeiten je Schritt, Abschluss.
    One computation in the timing log."""

    def __init__(self, title_: str):
        self.t0 = time.perf_counter()
        self.times: list[tuple[str, float]] = []
        self.notes: list[str] = []
        write_(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')}  {title_}\n"
                  f"    {platform.platform()}, Python {platform.python_version()}, "
                  f"logische Kerne {logical_cores()}, CPU AVX2 {cpu_avx2()}\n")

    @contextlib.contextmanager
    def step(self, name: str):
        t = time.perf_counter()
        try:
            yield
        finally:
            self.times.append((name, time.perf_counter() - t))

    def note(self, text: str) -> None:
        self.notes.append(text)

    def elapsed(self) -> float:
        """Sekunden seit Beginn der Rechnung. Seconds since the start."""
        return time.perf_counter() - self.t0

    def step_time(self, name: str) -> float | None:
        """Dauer eines Schritts in Sekunden oder None. Duration of a step or None."""
        for n, s in self.times:
            if n == name:
                return s
        return None

    def completion(self, name: str = "gesamt") -> float:
        """Protokoll abschliessen -> Gesamtzeit in Sekunden. Close the log -> total seconds."""
        total = self.elapsed()
        line_list = [f"    {t}\n" for t in self.notes]
        line_list += [f"    {n:<34} {s:9.2f} s\n" for n, s in self.times]
        line_list.append(f"    {name:<34} {total:9.2f} s\n")
        write_("--- Editor:\n" + "".join(line_list))
        return total
