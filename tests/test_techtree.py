"""Forschungsbaum: Tech-Datei lesen, aendern, schreiben, pruefen.

Braucht die Spielinstallation (config.ini -> game_path); ohne sie werden die
Tests mit den Originaldateien uebersprungen.

Tech tree model tests; the ones using the stock files need the game install.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "editor", ROOT / "codegen", ROOT / "mapview"):
    sys.path.insert(0, str(p))

import techtree_model as tm  # noqa: E402

EXAMPLE = '''; Kopf
BEGIN_TECH "Alpha" 03401
    CATEGORY        4   ; Kommentar
    COST            800
    MAX_SCIENTISTS  10
    LAB             2
END_TECH

BEGIN_TECH "Beta" 05110
    CATEGORY        6
    DESCRIPTION     "Zwei
Zeilen"
    REQUIRES        03401
    EDEN_COST       2800
    PLYMOUTH_COST   -1
    MAX_SCIENTISTS  12
    LAB             3
    UNIT_PROP CON_TRUCK Hit_Points 375
    PLAYER_PROP Foo 1
END_TECH
; Anhang
'''


def _techs_dir() -> Path | None:
    try:
        import appconfig
        from op2res import content_root
        d = content_root(appconfig.game_path()) / "base" / "techs"
        return d if (d / "multitek.txt").is_file() else None
    except Exception:
        return None


def test_example_round_trip_and_values():
    tf = tm.parse(EXAMPLE)
    assert tf.text() == EXAMPLE
    a, b = tf.techs
    assert (a.eden_cost, a.plymouth_cost, a.same_cost) == (800, 800, True)
    assert b.description == "ZweiZeilen"
    assert b.requires == [3401] and b.plymouth_cost == -1
    assert b.props == [tm.UnitProp("CON_TRUCK", "Hit_Points", 375)]
    assert any(x.startswith("PLAYER_PROP") for x in b.extra_lines)
    assert not tf.changed()


def test_change_writes_only_the_theme_new(tmp_path):
    tf = tm.parse(EXAMPLE)
    b = tf.get(5110)
    b.props[0].value = 400
    assert tf.changed()
    text = tf.text()
    assert "; Kopf" in text and "; Anhang" in text and "CATEGORY        4   ; Kommentar" in text
    assert "UNIT_PROP CON_TRUCK Hit_Points 400" in text and "PLAYER_PROP Foo 1" in text
    p = tmp_path / "X.TXT"
    p.write_text("alt")
    tf.save(p)
    assert (tmp_path / "X.TXT.bak").read_text() == "alt"
    again = tm.load(p)
    assert again.get(5110).props[0].value == 400 and not again.changed()


def test_number_change_and_delete_drag_prerequisites_with():
    tf = tm.parse(EXAMPLE)
    tf.change_id(tf.get(3401), 3402)
    assert tf.get(5110).requires == [3402]
    tf.remove(tf.get(3402))
    assert tf.get(5110).requires == []


def test_new_theme_insert_and_check():
    tf = tm.parse(EXAMPLE)
    t = tm.Tech(id=tf.free_id(5110), name="Gamma", category=7, requires=[5110],
                eden_cost=1000, plymouth_cost=1000, same_cost=True, max_scientists=10, lab=2)
    tf.add(t, after=tf.get(5110))
    assert t.id == 5111
    text = tf.text()
    assert text.index('"Beta"') < text.index('"Gamma"') < text.index("; Anhang")
    assert "    COST            1000" in tm.format_tech(t, "\n")
    codes = {p.code for p in tm.validate(tm.parse(text))}
    # Plymouth kann Beta nicht erforschen, also Gamma nie erreichen.
    assert "unreachable" in codes


def test_check_finds_error():
    tf = tm.parse(EXAMPLE)
    b = tf.get(5110)
    b.requires.append(9999)
    b.props.append(tm.UnitProp("LIGHT_TANK", "Armor", 7))
    b.lab = 5
    a = tf.get(3401)
    a.requires.append(5110)                    # Kreis
    a.name = "x" * (tm.MAX_NAME + 1)
    codes = {p.code for p in tm.validate(tf)}
    assert {"req_missing", "armor", "lab", "cycle", "name_long"} <= codes


def test_arrangement_from_links_after_right():
    tf = tm.parse(EXAMPLE)
    pos = tm.layout(tf.techs)
    assert pos[3401][0] == 0 and pos[5110][0] == 1


@pytest.mark.skipif(_techs_dir() is None, reason="keine Spielinstallation")
@pytest.mark.parametrize("name", ["multitek.txt", "edentek.txt", "ply_tek.txt", "tutortek.txt"])
def test_originals_byte_exact(name):
    d = _techs_dir()
    raw = (d / name).read_bytes()
    tf = tm.load(d / name)
    assert tf.text().encode("latin-1") == raw
    assert not tf.load_problems
    # Neu formatiert ergibt dieselben Werte.
    for t in tf.techs:
        t.raw = None
    again = tm.parse(tf.text())
    assert [t.key() for t in again.techs] == [t.key() for t in tf.techs]
    assert not [p for p in tm.validate(tf) if p.level == "error"]


@pytest.mark.skipif(_techs_dir() is None, reason="keine Spielinstallation")
def test_base_values_from_the_tables():
    sheets = tm.read_sheets(_techs_dir().parent / "sheets")
    assert tm.base_value(sheets, "CON_TRUCK", "Hit_Points") is not None
    assert tm.base_value(sheets, "LASER", "Rate_Of_Fire") is not None
    assert "EMP_MISSILE" in sheets


@pytest.mark.skipif(_techs_dir() is None, reason="keine Spielinstallation")
def test_properties_fit_to_kind():
    """Jede UNIT_PROP-Zeile der Originale passt zur Art ihrer Einheit; die
    Auswahl im Editor bietet also alles an, was das Spiel selbst nutzt."""
    d = _techs_dir()
    sheets = tm.read_sheets(d.parent / "sheets")
    kinds = {c: k for c, (k, _r) in sheets.items()}
    for name in ("multitek.txt", "edentek.txt", "ply_tek.txt", "tutortek.txt"):
        tf = tm.load(d / name)
        wrong = [(t.id, p.unit, p.prop) for t in tf.techs for p in t.props
                  if not tm.prop_fits(kinds.get(p.unit), p.prop)]
        assert not wrong, (name, wrong[:5])
        assert not [p for p in tm.validate(tf, kinds) if p.code == "prop_kind"]
    assert kinds["SCOUT"] == "vehicle" and kinds["LASER"] == "weapon"
    assert kinds["TOWER_GUARD"] == "building" and kinds["EMP_MISSILE"] == "space"


def test_kind_without_table_offers_all():
    assert len(tm.props_for(None)) == len(tm.PROPERTY_NAMES)
    assert tm.prop_fits("weapon", "Sight_Range") and not tm.prop_fits("weapon", "Hit_Points")


def test_project_gets_own_research_tree(tmp_path):
    """Projektordner: eigener 8.3-Name, nie einer der Spiel-Baeume; die Datei
    wird nur angelegt, wenn sie fehlt (danach gehoert sie dem Projekt)."""
    sys.path.insert(0, str(ROOT / "editor"))
    from app import mission_project as mp
    name = mp.project_techtree_name("Meine Mission")
    assert name == "MEINETEK.TXT"
    assert mp.project_techtree_name("Multi-Spaß").lower() not in mp.STOCK_TECHTREES
    assert mp.project_techtree_name("multi").lower() != "multitek.txt"
    source_name = tmp_path / "multitek.txt"
    source_name.write_text(EXAMPLE)
    folder_ = tmp_path / "Meine_Mission"
    kw = dict(mission_name="Meine Mission", map_name="", project_data={}, level_main_cpp="",
              map_source=None, techtree_source=source_name, techtree_name=name)
    mp.write_mission_folder(folder_, **kw)
    assert (folder_ / name).read_text() == EXAMPLE
    (folder_ / name).write_text("geaendert")
    mp.write_mission_folder(folder_, **kw)
    assert (folder_ / name).read_text() == "geaendert"


def test_separator_and_wrap():
    assert len(tm.RULE) == 39 and set(tm.RULE) == {"_"}
    text, pos = tm.insert_rule("Kurz.   Lang", 6)
    assert text == "Kurz.  " + tm.RULE + " Lang" and text[pos:] == "Lang"
    text, pos = tm.insert_rule("", 0)
    assert text == tm.RULE + " "
    # Umbruch nur an Leerzeichen, die Linie steht allein, lange Woerter bleiben ganz.
    fits = lambda z: len(z) <= 39
    line_list = tm.wrap_text("The Laser weapon is now available.  " + tm.RULE + " Industrial laser torches", fits)
    assert tm.RULE in line_list and all(len(z) <= 39 for z in line_list)
    assert tm.wrap_text("x" * 50 + " y", fits) == ["x" * 50, "y"]
