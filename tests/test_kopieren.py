"""Kopieren nach dem Bauen: gleiche Dateien auslassen, Sperren erkennen (editor#62).

Copying after a build: skip identical files, detect locks (editor#62).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "editor", ROOT / "codegen", ROOT / "mapview"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app import mission_project as mp  # noqa: E402


def test_gleiche_dateien_fallen_weg(tmp_path):
    src = tmp_path / "op2ki.dll"
    src.write_bytes(b"MZ-1")
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (a / "op2ki.dll").write_bytes(b"MZ-1")      # gleich / identical
    (b / "op2ki.dll").write_bytes(b"MZ-2")      # anders, gleiche Groesse / differs
    pairs = [(src, a / "op2ki.dll"), (src, b / "op2ki.dll"),
             (src, tmp_path / "c" / "op2ki.dll"), (src, b / "op2ki.dll"), (src, src)]
    assert mp.pending_copies(pairs) == [(src, b / "op2ki.dll"),
                                        (src, tmp_path / "c" / "op2ki.dll")]


def test_gleicher_inhalt_trotz_anderer_zeit(tmp_path):
    src, dst = tmp_path / "s.dll", tmp_path / "d.dll"
    src.write_bytes(b"abc")
    dst.write_bytes(b"abc")
    os.utime(dst, (1, 1))
    assert mp.same_content(src, dst)
    assert not mp.same_content(src, tmp_path / "fehlt.dll")


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0,
                    reason="root darf schreibgeschuetzte Dateien schreiben")
def test_gesperrtes_ziel(tmp_path):
    frei, ro = tmp_path / "frei.dll", tmp_path / "ro.dll"
    frei.write_bytes(b"x")
    ro.write_bytes(b"y")
    ro.chmod(0o444)
    try:
        assert not mp.target_locked(frei)
        assert not mp.target_locked(tmp_path / "fehlt.dll")
        assert mp.target_locked(ro)
        assert ro.read_bytes() == b"y"
        assert mp.locked_targets([(frei, frei), (frei, ro)]) == [ro]
    finally:
        ro.chmod(0o644)


def test_outpost2_running_ohne_windows():
    if sys.platform != "win32":
        assert mp.outpost2_running() is False
