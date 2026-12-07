"""Startpunkt je Spieler (editor#60): Kamera auf den Startpunkt, op2-ki startet dort,
alte Projekte ohne Startpunkt bleiben wie bisher.

Start point per player: camera on the start point, op2-ki starts there, old
projects without a start point stay as before.
"""
from __future__ import annotations

import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "codegen"))

from codegen import generate_levelmain, player_start  # noqa: E402
from mission_model import Mission, PlayerSpec  # noqa: E402


def _mission(*player_, world=False):
    return Mission(name="Start Test", map="cm03.map", players=list(player_), world_map=world)


def test_without_start_no_camera():
    cpp = generate_levelmain(_mission(PlayerSpec(), PlayerSpec(is_human=False)))
    assert "CenterViewOn" not in cpp


def test_camera_on_start_point():
    cpp = generate_levelmain(_mission(PlayerSpec(start_x=40, start_y=60), PlayerSpec(is_human=False)))
    # Editor-Kacheln 0-basiert -> XYPos 1-basiert (Makro rechnet in Engine-Koordinaten um)
    assert "Player[0].CenterViewOn(XYPos(41, 61));" in cpp
    assert "Player[1].CenterViewOn" not in cpp
    # nach dem Aufbau der Basis, vor dem Ende von InitProc
    assert cpp.index("CenterViewOn") < cpp.index('op2::log::line("InitProc: done");')


def test_camera_world_map_uses_redefined_macro():
    cpp = generate_levelmain(_mission(PlayerSpec(start_x=500, start_y=10), world=True))
    assert "#define XYPos(x,y) (x)-1,(y)-1" in cpp
    assert "Player[0].CenterViewOn(XYPos(501, 11));" in cpp


def test_op2ki_starts_at_start_point():
    ai = PlayerSpec(is_human=False, op2ki=True, op2ki_rolle=0, op2ki_x=5, op2ki_y=6, start_x=120, start_y=80)
    cpp = generate_levelmain(_mission(PlayerSpec(start_x=20, start_y=30), ai))
    assert "op2ki::start(1, MkXY(1, 1), w, h, 120, 80, true, 3, 3, 500);" in cpp
    assert "Player[1].CenterViewOn(XYPos(121, 81));" in cpp


def test_op2ki_without_start_keeps_xy():
    ai = PlayerSpec(is_human=False, op2ki=True, op2ki_rolle=0, op2ki_x=5, op2ki_y=6)
    cpp = generate_levelmain(_mission(PlayerSpec(), ai))
    assert "op2ki::start(1, MkXY(1, 1), w, h, 5, 6, true, 3, 3, 500);" in cpp


def test_old_project_without_fields():
    d = asdict(PlayerSpec())
    d.pop("start_x"); d.pop("start_y")
    p = PlayerSpec(**d)
    assert player_start(p) is None
    assert player_start(PlayerSpec(start_x=0, start_y=0)) == (0, 0)
    assert player_start(PlayerSpec(start_x=3, start_y=-1)) is None
