"""Projektordner unter OPU/base/maps und Karte neben der DLL (editor#31).

Project folder under OPU/base/maps and the map next to the DLL (editor#31).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "editor", ROOT / "codegen", ROOT / "mapview"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app import mission_project as mp  # noqa: E402


def test_default_dir_is_opu_base_maps(tmp_path):
    game = tmp_path / "Outpost 2"
    (game / "OPU" / "base" / "maps").mkdir(parents=True)
    fallback = tmp_path / "editor" / "missions"
    assert mp.default_projects_dir(game, fallback) == game / "OPU" / "base" / "maps"
    assert not fallback.exists(), "fallback must not be created when unused"


def test_default_dir_falls_back(tmp_path):
    fallback = tmp_path / "editor" / "missions"
    # Kein Spielordner, Spielordner ohne OPU, leerer Pfad: wie bisher missions/.
    for game in (None, "", tmp_path / "fehlt", tmp_path):
        assert mp.default_projects_dir(game, fallback) == fallback
    assert fallback.is_dir()


def test_folder_free_for_project(tmp_path):
    assert mp.folder_free_for_project(tmp_path / "neu")
    (tmp_path / "leer").mkdir()
    assert mp.folder_free_for_project(tmp_path / "leer")
    stock = tmp_path / "AxensHome"
    stock.mkdir()
    (stock / "mp6_01.map").write_bytes(b"x")
    assert not mp.folder_free_for_project(stock), "never write into an OPU map folder"
    proj = tmp_path / "Meins"
    proj.mkdir()
    (proj / "mission.op2proj").write_text("{}")
    assert mp.folder_free_for_project(proj)
    (tmp_path / "datei").write_text("x")
    assert not mp.folder_free_for_project(tmp_path / "datei")


def test_own_map_goes_next_to_every_dll(tmp_path):
    proj = tmp_path / "missions" / "Meins"
    proj.mkdir(parents=True)
    (proj / "meins.map").write_bytes(b"karte")
    opu = tmp_path / "OPU"
    out = tmp_path / "ausgabe"
    pairs = mp.map_copies_beside_dll(proj, "meins.map", None, [out, opu, opu])
    assert pairs == [(proj / "meins.map", out / "meins.map"), (proj / "meins.map", opu / "meins.map")]


def test_project_inside_opu_and_earlier_copies(tmp_path):
    opu = tmp_path / "OPU"
    proj = opu / "base" / "maps" / "Meins"
    proj.mkdir(parents=True)
    (proj / "meins.map").write_bytes(b"karte")
    # Das Spiel kennt die Karte im Projekt selbst oder eine fruehere Kopie
    # neben der DLL: trotzdem kopieren (frischer Stand).
    for game_map in (proj / "meins.map", opu / "meins.map"):
        assert mp.map_copies_beside_dll(proj, "meins.map", game_map, [opu]) == [
            (proj / "meins.map", opu / "meins.map")]
    # Die DLL im Projektordner selbst: nichts zu kopieren.
    assert mp.map_copies_beside_dll(proj, "meins.map", None, [proj]) == []


def test_stock_map_is_not_copied(tmp_path):
    opu = tmp_path / "OPU"
    stock = opu / "base" / "maps" / "AxensHome"
    stock.mkdir(parents=True)
    (stock / "mp6_01.map").write_bytes(b"x")
    proj = tmp_path / "missions" / "Meins"
    proj.mkdir(parents=True)
    (proj / "mp6_01.map").write_bytes(b"x")     # Kopie aus write_mission_folder
    assert mp.map_copies_beside_dll(proj, "mp6_01.map", stock / "mp6_01.map", [opu]) == []
    # Ohne Karte im Projekt oder ohne Namen: nichts.
    assert mp.map_copies_beside_dll(proj, "fehlt.map", None, [opu]) == []
    assert mp.map_copies_beside_dll(proj, "", None, [opu]) == []
