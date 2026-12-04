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

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "mapview", ROOT / "codegen", ROOT / "editor"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app import maplib, compute_time     # noqa: E402


def _without(monkeypatch, name):
    if hasattr(os, name):
        monkeypatch.delattr(os, name)


def test_process_cpu_count_wins(monkeypatch):
    monkeypatch.setattr(os, "process_cpu_count", lambda: 16, raising=False)
    monkeypatch.setattr(os, "cpu_count", lambda: 32)
    assert compute_time.logical_cores() == 16
    assert maplib.threads_preset() == 16


def test_windows_process_cpu_count_none(monkeypatch):
    """Windows-Pfad: kein sched_getaffinity, process_cpu_count() -> None."""
    monkeypatch.setattr(os, "process_cpu_count", lambda: None, raising=False)
    _without(monkeypatch, "sched_getaffinity")
    monkeypatch.setattr(os, "cpu_count", lambda: 16)
    assert compute_time.logical_cores() == 16
    assert maplib.threads_preset() == 16
    assert maplib.threads_text(0) == "automatisch -> 16"


def test_old_python_without_process_cpu_count(monkeypatch):
    _without(monkeypatch, "process_cpu_count")
    _without(monkeypatch, "sched_getaffinity")
    monkeypatch.setattr(os, "cpu_count", lambda: 12)
    assert maplib.threads_preset() == 12


@pytest.mark.skipif(not hasattr(os, "sched_getaffinity"), reason="nur mit sched_getaffinity")
def test_affinity_if_process_cpu_count_none(monkeypatch):
    monkeypatch.setattr(os, "process_cpu_count", lambda: None, raising=False)
    monkeypatch.setattr(os, "sched_getaffinity", lambda pid: {0, 1, 2, 3, 4, 5})
    monkeypatch.setattr(os, "cpu_count", lambda: 32)
    assert compute_time.logical_cores() == 6


def test_affinity_error_falls_on_cpu_count(monkeypatch):
    def broken(pid):
        raise OSError("nicht erlaubt")
    monkeypatch.setattr(os, "process_cpu_count", lambda: None, raising=False)
    monkeypatch.setattr(os, "sched_getaffinity", broken, raising=False)
    monkeypatch.setattr(os, "cpu_count", lambda: 8)
    assert compute_time.logical_cores() == 8


def test_all_none_gives_4(monkeypatch):
    monkeypatch.setattr(os, "process_cpu_count", lambda: None, raising=False)
    _without(monkeypatch, "sched_getaffinity")
    monkeypatch.setattr(os, "cpu_count", lambda: None)
    assert maplib.threads_preset() == 4


def test_one_core(monkeypatch):
    monkeypatch.setattr(os, "process_cpu_count", lambda: 1, raising=False)
    assert maplib.threads_preset() == 1


def test_threads_text_fixed():
    assert maplib.threads_text(16) == "16 (fest)"
    assert maplib.threads_text(-3).startswith("automatisch -> ")


def test_preset_splits_self_on_8_pieces(monkeypatch):
    """Die Bibliothek malt bis zu 8 Stuecke mit threads // 8 Threads je Stueck:
    die Vorgabe soll auf 16 Kernen alle 16 nutzen (15 lief dort wie 8)."""
    monkeypatch.setattr(os, "process_cpu_count", lambda: 16, raising=False)
    n = maplib.threads_preset()
    assert (n // 8) * 8 == 16


class _Prot:
    def __init__(self):
        self.notes = []

    def note(self, t):
        self.notes.append(t)


@pytest.mark.parametrize("threads, line", [(0, "Threads: automatisch -> 16"),
                                            (7, "Threads: 7 (fest)")])
def test_log_line_and_handover(monkeypatch, threads, line):
    """_gelernt reicht bei 0 die Vorgabe an die Bibliothek und schreibt die Zeile."""
    monkeypatch.setattr(os, "process_cpu_count", lambda: 16, raising=False)
    arrived = []

    class Setting:
        def generate_learned(self, profile_, m, q, t, report):
            arrived.append(t)
            return "ok"

    class Om:
        class Op2MapLibError(Exception):
            pass

    monkeypatch.setattr(maplib, "model_", lambda: object())
    monkeypatch.setattr(maplib, "module", lambda: Om)
    monkeypatch.setattr(maplib, "profile_", lambda: None)
    monkeypatch.setattr(maplib, "_settings", lambda p, learned, device=0: Setting())
    prot = _Prot()
    assert maplib._learned(None, 1, threads, None, None, prot) == "ok"
    assert arrived == [16 if threads == 0 else threads]
    assert prot.notes == [line]
