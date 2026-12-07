"""op2-ki-Anbindung: der Codegen bindet die KI nur fuer markierte KI-Spieler ein.

op2-ki link: the codegen only wires the AI in for marked AI players.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "codegen"))

from codegen import generate_levelmain  # noqa: E402
from mission_model import Colony, Mission, PlayerSpec  # noqa: E402


def _mission(*player_):
    return Mission(name="KI Test", map="cm03.map", players=list(player_))


def test_without_op2ki_no_include():
    cpp = generate_levelmain(_mission(PlayerSpec(), PlayerSpec(is_human=False)))
    assert "op2ki" not in cpp
    assert "Player[1].GoAI();" in cpp


def test_op2ki_player():
    ai = PlayerSpec(colony=Colony.Plymouth, is_human=False, op2ki=True, op2ki_rolle=2, op2ki_x=160, op2ki_y=145,
                    op2ki_parameter="testPosten=60000\ntestPostenX=10;testPostenY=20\n# Kommentar\nohneGleich")
    cpp = generate_levelmain(_mission(PlayerSpec(), ai))
    assert '#include "op2ki.hpp"' in cpp
    assert "Player[1].GoHuman();" in cpp   # op2-ki-Spieler laufen als "Human"
    assert ('op2ki::parameterText[1] = "missionsModus=1\\nrolle=2\\ntestPosten=60000\\ntestPostenX=10\\n'
            'testPostenY=20\\n";') in cpp
    assert "op2ki::start(1, MkXY(1, 1), w, h, 160, 145, true, 3, 3, 500);" in cpp
    assert "op2ki::schritt(1);" in cpp


def test_op2ki_multiplayer_and_map_center():
    ai = PlayerSpec(is_human=False, op2ki=True, op2ki_rolle=0, op2ki_startbasis=False)
    cpp = generate_levelmain(_mission(PlayerSpec(), ai))
    assert "op2ki::parameterText" not in cpp   # Mehrspieler-Gegner ohne Stellschrauben
    assert "op2ki::start(1, MkXY(1, 1), w, h, w / 2, h / 2, false, 3, 3, 500);" in cpp


def test_human_player_never_op2ki():
    cpp = generate_levelmain(_mission(PlayerSpec(op2ki=True)))
    assert "op2ki" not in cpp


# ---------------------------------------------------------------------------------------- Befehle (Drehbuch/Angriff)
from codegen_op2ki import command_text, short  # noqa: E402
from mission_model import ActionCondition, TriggerAction, TriggerDef  # noqa: E402


def test_command_phase():
    t = command_text({"art": "phase", "id": 2, "bauen": [{"typ": "mapTokamak", "n": 2, "x": -1, "y": -1},
                                                       {"typ": "mapGuardPost", "n": 3, "x": 50, "y": 60, "r": 4}],
                     "forschen": [2104, 0], "fahrzeuge": [{"typ": "mapLynx", "waffe": "mapLaser", "n": 4}],
                     "grund": False, "reihe": True})
    assert t == ("phase=2\nbauen=Tokamak:2,GuardPost:3@50,60,4\nforschen=2104\nfahrzeuge=Lynx/Laser:4\n"
                 "grundversorgung=0\nreihenfolge=1\n")


def test_command_attack_defense_free():
    a = command_text({"art": "angriff", "ziel": "spieler", "zielspieler": 0, "angriffsart": "ueberfall",
                     "parallel": True, "emp": "aus", "truppe": "beste", "anzahl": 6, "rueckzug": 40, "frist": 0})
    assert a == "angriff=1\nziel=basis:0\nart=ueberfall\nparallel=1\nemp=0\neinheiten=beste:6\nrueckzug=40\n"
    v = command_text({"art": "verteidigung", "truppe": "beste", "anzahl": 5,
                     "bereich": {"x": 10, "y": 20, "width": 8, "height": 6}, "turm": "mapEMP", "patrouille": "an"})
    assert v == "verteidigung=1\nwache=5\nbereich=10,20,17,25\nturm=EMP\npatrouille=1\n"
    assert command_text({"art": "befehl", "text": "rolle=2; # aus\nzbWache=6\nkaputt"}) == "rolle=2\nzbWache=6\n"
    assert command_text({"art": "drehbuchAus"}) == "drehbuch=0\n"
    assert short({"spieler": 1, "art": "angriff", "ziel": "punkt", "angriffsart": "halten"}).startswith("P1: Angriff")


def test_command_action_condition_and_savegame():
    ai = PlayerSpec(is_human=False, op2ki=True, op2ki_rolle=2)
    m = _mission(PlayerSpec(), ai)
    act = TriggerAction(kind="op2ki", op2ki={"spieler": 1, "art": "phase", "id": 1,
                                                 "bauen": [{"typ": "mapTokamak", "n": 1}]})
    if_part = TriggerAction(kind="if", conditions=[ActionCondition(kind="op2kiStatus", player=1, op2ki_code=101,
                                                                compare="cmpGreaterEqual", value="1")],
                         then_actions=[TriggerAction(kind="op2ki", op2ki={"spieler": 1, "art": "drehbuchAus"})])
    m.triggers = [TriggerDef(name="phasen", condition="time", marks=1, actions=[act, if_part])]
    cpp = generate_levelmain(m)
    assert 'op2ki::befehl(1, "phase=1\\nbauen=Tokamak:1\\ngrundversorgung=1\\nreihenfolge=0\\n");' in cpp
    assert "op2ki::status(1, 101) >= 1" in cpp
    assert 'op2ki::befehl(1, "drehbuch=0\\n");' in cpp
    assert "op2ki::Speicher op2ki;" in cpp          # Befehle ueberleben Speichern/Laden
    assert "op2ki::speicher(&g_save.op2ki);" in cpp
    assert "op2ki::fortsetzen();" in cpp


# ---------------------------------------------------------------------------------------- Neue Basis (editor#7)
from codegen_op2ki import outpost_old, has_outpost  # noqa: E402


def test_command_new_base():
    assert command_text({"art": "basis", "x": 10, "y": 20}) == "basis=10,20\n"
    assert command_text({"art": "basis", "x": 10, "y": 20, "zweck": "front", "bake_x": -1, "bake_y": -1}) == "basis=10,20,front\n"
    assert command_text({"art": "basis", "x": 10, "y": 20, "zweck": "erz", "bake_x": 26, "bake_y": 6}) == "basis=10,20,erz,26,6\n"
    assert command_text({"art": "basis", "x": 10, "y": 20, "zweck": "", "bake_x": 26, "bake_y": 6}) == "basis=10,20,26,6\n"
    assert command_text({"art": "basis", "x": 10, "y": 20, "zweck": "quatsch"}) == "basis=10,20\n"
    # Karten-Pick der Bake, noch nicht ins Formular uebernommen
    assert command_text({"art": "basis", "x": 1, "y": 2, "bake": {"x": 3, "y": 4}}) == "basis=1,2,3,4\n"
    assert short({"spieler": 2, "art": "basis", "x": 10, "y": 20, "zweck": "erz", "bake_x": 26, "bake_y": 6}) == \
        "P2: Neue Basis 10,20 (erz, Bake 26,6)"
    assert short({"spieler": 1, "art": "basis", "x": 5, "y": 6}) == "P1: Neue Basis 5,6 (KI)"


def test_old_outpost():
    # Freier Befehl bleibt unveraendert gueltig (op2-ki liest ihn als Basis, Groesse ignoriert)
    assert command_text({"art": "befehl", "text": "aussenposten=10,20,4"}) == "aussenposten=10,20,4\n"
    assert has_outpost("rolle=1\naussenposten=10,20,4")
    assert not has_outpost("basis=10,20")
    assert outpost_old("aussenposten=10,20,4") == {"art": "basis", "x": 10, "y": 20, "zweck": "erz",
                                                        "bake_x": -1, "bake_y": -1}
    assert outpost_old(" aussenposten=10,20,2,26,6 \n# alt") == {"art": "basis", "x": 10, "y": 20, "zweck": "erz",
                                                                    "bake_x": 26, "bake_y": 6}
    new_value = outpost_old("aussenposten=10,20,2,26,6")
    assert command_text(new_value) == "basis=10,20,erz,26,6\n"
    assert outpost_old("rolle=1\naussenposten=10,20,4") is None   # weitere Zeilen gingen verloren
    assert outpost_old("aussenposten=10,20") is None
    assert outpost_old("aussenposten=a,b,c") is None


def test_base_status_condition():
    ai = PlayerSpec(is_human=False, op2ki=True, op2ki_rolle=2)
    m = _mission(PlayerSpec(), ai)
    act = TriggerAction(kind="op2ki", op2ki={"spieler": 1, "art": "basis", "x": 40, "y": 50, "zweck": "front"})
    if_part = TriggerAction(kind="if", conditions=[ActionCondition(kind="op2kiStatus", player=1, op2ki_code=201,
                                                                compare="cmpEqual", value="2")],
                         then_actions=[TriggerAction(kind="op2ki", op2ki={"spieler": 1, "art": "drehbuchAus"})])
    m.triggers = [TriggerDef(name="basen", condition="time", marks=1, actions=[act, if_part])]
    cpp = generate_levelmain(m)
    assert 'op2ki::befehl(1, "basis=40,50,front\\n");' in cpp
    assert "op2ki::status(1, 201) == 2" in cpp


def test_status_codes_texts():
    """Prueft die Texte in fest gesetzter Sprache, unabhaengig von config.ini.

    Checks the texts in a fixed language, independent of config.ini.
    """
    sys.path.insert(0, str(ROOT / "editor"))
    from app import i18n
    from app.game_data import OP2_AI_STATUS_CODES, op2ki_status_text
    assert {10, 11, 12, 201, 209} <= set(OP2_AI_STATUS_CODES)
    expected = {"de": "verloren", "en": "lost"}
    before_langs, before_active = dict(i18n._langs), i18n._active
    try:
        for language, word in expected.items():
            i18n.init(language)
            assert i18n.active() == language
            for code in OP2_AI_STATUS_CODES:
                assert not op2ki_status_text(code).startswith("op2ki_status."), (language, code)
            assert "3" in op2ki_status_text(203) and word in op2ki_status_text(203), language
            assert "7" in op2ki_status_text(107), language
    finally:
        # Vorherigen Sprachzustand wiederherstellen / restore previous language state
        i18n._langs.clear()
        i18n._langs.update(before_langs)
        i18n._active = before_active


# --- Missionsende (editor#66): Absturzfilter zuruecksetzen, op2-ki freigeben ---

def _dllmain(cpp: str) -> str:
    return cpp[cpp.index('extern "C" int __stdcall DllMain'):]


def test_dllmain_restores_crash_filter_without_op2ki():
    cpp = generate_levelmain(_mission(PlayerSpec(), PlayerSpec(is_human=False)))
    d = _dllmain(cpp)
    assert "op2::crash::installHandler();" in d
    assert "DLL_PROCESS_DETACH" in d and "op2::crash::uninstallHandler();" in d
    assert "op2kiEnde" not in cpp


def test_dllmain_releases_op2ki_on_unload():
    ai = PlayerSpec(is_human=False, op2ki=True)
    cpp = generate_levelmain(_mission(PlayerSpec(), ai))
    assert "static void op2kiEnde()" in cpp
    assert 'GetProcAddress(m, "ki2_ende")' in cpp and "FreeLibrary(m);" in cpp
    d = _dllmain(cpp)
    # nur beim Entladen der Mission (FreeLibrary), nicht beim Prozessende; Filter danach zuruecksetzen
    assert d.index("if (!reserved) op2kiEnde();") < d.index("op2::crash::uninstallHandler();")


def test_crash_header_chains_and_copies_match():
    root = Path(__file__).resolve().parents[1]
    templates = root / "editor" / "app" / "templates"
    tpl = (templates / "op2_crash.hpp").read_text(encoding="utf-8")
    assert "g_vorher = vorher" in tpl and "inline void uninstallHandler()" in tpl
    assert "return g_vorher ? g_vorher(exceptionPointers) : 0;" in tpl
    assert "op2::crash::uninstallHandler();" in (templates / "mission.cpp.template").read_text(encoding="utf-8")
    for d in ("Rebellen", "Editor_Mission", "Demo_Showcase"):
        if d != "Demo_Showcase" and not (root / "missions" / d).is_dir():
            continue   # GitHub-Zweig ohne Rebellen/Editor_Mission / GitHub branch without them
        assert (root / "missions" / d / "op2_crash.hpp").read_text(encoding="utf-8") == tpl, d
        assert "op2::crash::uninstallHandler();" in (root / "missions" / d / "mission.cpp").read_text(encoding="utf-8")
