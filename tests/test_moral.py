"""Moral am Start (editor#61): standardmaessig KEIN ForceMorale im InitProc.

Morale at start (editor#61): by default NO ForceMorale in InitProc.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "codegen"))

from codegen import generate_levelmain  # noqa: E402
from mission_model import Mission, PlayerSpec, TriggerAction, TriggerDef  # noqa: E402


def _mission(**kw):
    return Mission(name="Moral Test", map="cm03.map",
                   players=[PlayerSpec(), PlayerSpec(is_human=False)], **kw)


def _init_proc(cpp: str) -> str:
    start = cpp.index("InitProc: starting")
    return cpp[start:cpp.index('op2::log::line("InitProc: done");', start)]


def test_default_no_forced_morale():
    cpp = generate_levelmain(_mission())
    assert "ForceMorale" not in cpp
    assert "FreeMoraleLevel" not in cpp


def test_empty_or_unknown_value_no_forced_morale():
    for v in ("", None, "free", "quatsch"):
        assert "ForceMorale" not in generate_levelmain(_mission(start_morale=v))


@pytest.mark.parametrize("mode,fn", [
    ("great", "ForceMoraleGreat"), ("good", "ForceMoraleGood"), ("ok", "ForceMoraleOK"),
    ("poor", "ForceMoralePoor"), ("rotten", "ForceMoraleRotten"),
])
def test_start_morale_for_all_players(mode, fn):
    cpp = generate_levelmain(_mission(start_morale=mode))
    init = _init_proc(cpp)
    assert f"TethysGame::{fn}(PlayerNum::PlayerAll);" in init
    # nur einmal und nie mit konkreter Spielernummer (Engine-Bug)
    assert len(re.findall(r"ForceMorale\w+\(", cpp)) == 1


def test_trigger_setMorale_unchanged():
    t = TriggerDef(name="m", actions=[TriggerAction(kind="setMorale", player=1, morale_mode="poor")])
    cpp = generate_levelmain(_mission(triggers=[t]))
    assert cpp.count("TethysGame::ForceMoralePoor(1);") == 2   # Engine-Bug-Workaround wie bisher
    assert "(PlayerNum::PlayerAll)" not in "".join(
        l for l in cpp.splitlines() if "ForceMorale" in l)


def test_old_project_without_key_is_off():
    # Rueckwaertsleser: alte Projekte ohne "start_morale" -> aus
    src = (ROOT / "editor" / "app" / "window_project.py").read_text(encoding="utf-8")
    assert 'data.get("start_morale", "")' in src
    assert '"start_morale": self.start_morale' in src
