"""Threads-Vorgabe des gelernten Generators (Issue editor#18).

"automatisch" muss alle logischen Kerne ergeben, auch wenn eine Quelle fehlt
oder None liefert (Windows: kein sched_getaffinity; aeltere Pythons ohne
os.process_cpu_count; process_cpu_count() kann None liefern). Das
Zeitprotokoll zeigt "Threads: automatisch -> N" bzw. "Threads: N (fest)".

Default thread count of the learned generator: all logical processors, also
when a source is missing or returns None (Windows path simulated).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
for p in (WURZEL / "mapview", WURZEL / "codegen", WURZEL / "editor"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app import maplib, rechenzeit     # noqa: E402


def _ohne(monkeypatch, name):
    if hasattr(os, name):
        monkeypatch.delattr(os, name)


def test_process_cpu_count_gewinnt(monkeypatch):
    monkeypatch.setattr(os, "process_cpu_count", lambda: 16, raising=False)
    monkeypatch.setattr(os, "cpu_count", lambda: 32)
    assert rechenzeit.logische_kerne() == 16
    assert maplib.threads_vorgabe() == 16


def test_windows_process_cpu_count_none(monkeypatch):
    """Windows-Pfad: kein sched_getaffinity, process_cpu_count() -> None."""
    monkeypatch.setattr(os, "process_cpu_count", lambda: None, raising=False)
    _ohne(monkeypatch, "sched_getaffinity")
    monkeypatch.setattr(os, "cpu_count", lambda: 16)
    assert rechenzeit.logische_kerne() == 16
    assert maplib.threads_vorgabe() == 16
    assert maplib.threads_text(0) == "automatisch -> 16"


def test_altes_python_ohne_process_cpu_count(monkeypatch):
    _ohne(monkeypatch, "process_cpu_count")
    _ohne(monkeypatch, "sched_getaffinity")
    monkeypatch.setattr(os, "cpu_count", lambda: 12)
    assert maplib.threads_vorgabe() == 12


@pytest.mark.skipif(not hasattr(os, "sched_getaffinity"), reason="nur mit sched_getaffinity")
def test_affinitaet_wenn_process_cpu_count_none(monkeypatch):
    monkeypatch.setattr(os, "process_cpu_count", lambda: None, raising=False)
    monkeypatch.setattr(os, "sched_getaffinity", lambda pid: {0, 1, 2, 3, 4, 5})
    monkeypatch.setattr(os, "cpu_count", lambda: 32)
    assert rechenzeit.logische_kerne() == 6


def test_affinitaet_fehler_faellt_auf_cpu_count(monkeypatch):
    def kaputt(pid):
        raise OSError("nicht erlaubt")
    monkeypatch.setattr(os, "process_cpu_count", lambda: None, raising=False)
    monkeypatch.setattr(os, "sched_getaffinity", kaputt, raising=False)
    monkeypatch.setattr(os, "cpu_count", lambda: 8)
    assert rechenzeit.logische_kerne() == 8


def test_alles_none_gibt_4(monkeypatch):
    monkeypatch.setattr(os, "process_cpu_count", lambda: None, raising=False)
    _ohne(monkeypatch, "sched_getaffinity")
    monkeypatch.setattr(os, "cpu_count", lambda: None)
    assert maplib.threads_vorgabe() == 4


def test_ein_kern(monkeypatch):
    monkeypatch.setattr(os, "process_cpu_count", lambda: 1, raising=False)
    assert maplib.threads_vorgabe() == 1


def test_threads_text_fest():
    assert maplib.threads_text(16) == "16 (fest)"
    assert maplib.threads_text(-3).startswith("automatisch -> ")


def test_vorgabe_teilt_sich_auf_8_stuecke(monkeypatch):
    """Die Bibliothek malt bis zu 8 Stuecke mit threads // 8 Threads je Stueck:
    die Vorgabe soll auf 16 Kernen alle 16 nutzen (15 lief dort wie 8)."""
    monkeypatch.setattr(os, "process_cpu_count", lambda: 16, raising=False)
    n = maplib.threads_vorgabe()
    assert (n // 8) * 8 == 16


class _Prot:
    def __init__(self):
        self.notizen = []

    def notiz(self, t):
        self.notizen.append(t)


@pytest.mark.parametrize("threads, zeile", [(0, "Threads: automatisch -> 16"),
                                            (7, "Threads: 7 (fest)")])
def test_protokollzeile_und_uebergabe(monkeypatch, threads, zeile):
    """_gelernt reicht bei 0 die Vorgabe an die Bibliothek und schreibt die Zeile."""
    monkeypatch.setattr(os, "process_cpu_count", lambda: 16, raising=False)
    angekommen = []

    class Einst:
        def generate_learned(self, profil, m, q, t, melde):
            angekommen.append(t)
            return "ok"

    class Om:
        class Op2MapLibError(Exception):
            pass

    monkeypatch.setattr(maplib, "modell", lambda: object())
    monkeypatch.setattr(maplib, "modul", lambda: Om)
    monkeypatch.setattr(maplib, "profil", lambda: None)
    monkeypatch.setattr(maplib, "_einstellungen", lambda p, gelernt: Einst())
    prot = _Prot()
    assert maplib._gelernt(None, 1, threads, None, None, prot) == "ok"
    assert angekommen == [16 if threads == 0 else threads]
    assert prot.notizen == [zeile]
