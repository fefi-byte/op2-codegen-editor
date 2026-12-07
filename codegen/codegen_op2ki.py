"""op2-ki-Befehle: aus den Daten einer Aktion "op2-ki-Befehl" den Befehlstext fuer op2ki::befehl bauen.

Die KI (eigenes Projekt op2-ki, Submodul op2-ki/) versteht Text, "name=wert" je Zeile (siehe op2-ki/EINBINDEN.md bzw.
INTEGRATION.md und kern/src/cpp/order.rs). Der Editor haelt die Daten als dict in TriggerAction.op2ki:

  spieler   int
  art       "phase" | "angriff" | "verteidigung" | "basis" | "drehbuchAus" | "befehl"
  phase:        id, bauen [{typ, n, x, y, r}] (x < 0 = ohne Ort), forschen [tech_id], fahrzeuge [{typ, waffe, n}],
                grund (bool), reihe (bool)
  angriff:      ziel ("basis" | "spieler" | "punkt" | "schwaechste"), zielspieler, x, y, angriffsart ("basis" | "ziel" |
                "ueberfall" | "halten"), parallel, emp ("" | "an" | "aus"), truppe ("auto" | "beste" | "liste" |
                "vorhanden"), anzahl, einheiten [{typ, waffe, n}], rueckzug, frist
  verteidigung: truppe ("auto" | "beste" | "liste"), anzahl, einheiten, bereich {x, y, width, height} oder leer,
                turm (Waffe, "" = selbst), patrouille ("" | "an" | "aus")
  basis:        x, y (Ort der neuen Basis), zweck ("" = KI entscheidet | "erz" | "platz" | "front" | "zuflucht"),
                bake_x, bake_y (Erz-Bake, < 0 = ohne; ohne Bake nimmt die KI alle Baken im Umkreis 8)
                -> "basis=x,y[,zweck][,bakeX,bakeY]" (op2-ki DOKU/gruendung.md). Wie weit ausgebaut wird, entscheidet
                die KI (kein Typ, keine Rolle, keine Groesse).
  befehl:       text (frei); eine alte Zeile "aussenposten=x,y,groesse[,bakeX,bakeY]" liest die op2-ki als
                "basis=x,y,erz[,bakeX,bakeY]" (Groesse ignoriert), siehe aussenposten_alt().

op2-ki commands: build the command text for op2ki::befehl from an "op2-ki command" action.
"""
from __future__ import annotations

PURPOSES = ["", "erz", "platz", "front", "zuflucht"]   # "" = KI entscheidet


def _name(m: str) -> str:
    """mapTokamak -> Tokamak"""
    m = (m or "").strip()
    return m[3:] if m.startswith("map") else m


def _units(item_list) -> str:
    parts = []
    for e in item_list or []:
        type_name = _name(e.get("typ", ""))
        if not type_name:
            continue
        w = _name(e.get("waffe", "") or "")
        n = int(e.get("n", 1) or 1)
        parts.append(f"{type_name}/{w}:{n}" if w and w != "None" else f"{type_name}:{n}")
    return ",".join(parts)


def command_text(d: dict) -> str:
    """Befehlstext (Zeilen "name=wert") aus den Aktionsdaten."""
    d = d or {}
    kind_name = d.get("art", "phase")
    z: list[str] = []
    if kind_name == "phase":
        z.append(f"phase={int(d.get('id', 1) or 1)}")
        do_build = []
        for b in d.get("bauen") or []:
            type_name = _name(b.get("typ", ""))
            if not type_name:
                continue
            s = f"{type_name}:{int(b.get('n', 1) or 1)}"
            if int(b.get("x", -1)) >= 0 and int(b.get("y", -1)) >= 0:
                s += f"@{int(b['x'])},{int(b['y'])},{int(b.get('r', 6) or 6)}"
            do_build.append(s)
        if do_build:
            z.append("bauen=" + ",".join(do_build))
        research = [str(int(t)) for t in (d.get("forschen") or []) if int(t) > 0]
        if research:
            z.append("forschen=" + ",".join(research))
        fz = _units(d.get("fahrzeuge"))
        if fz:
            z.append("fahrzeuge=" + fz)
        z.append(f"grundversorgung={1 if d.get('grund', True) else 0}")
        z.append(f"reihenfolge={1 if d.get('reihe', False) else 0}")
    elif kind_name == "drehbuchAus":
        z.append("drehbuch=0")
    elif kind_name == "basis":
        if isinstance(d.get("bake"), dict) and "x" in d["bake"] and "y" in d["bake"]:   # Karten-Pick, noch nicht uebernommen
            d = dict(d, bake_x=d["bake"].get("x", -1), bake_y=d["bake"].get("y", -1))
        s = f"basis={max(0, int(d.get('x', 0) or 0))},{max(0, int(d.get('y', 0) or 0))}"
        purpose = (d.get("zweck", "") or "").strip()
        if purpose in PURPOSES and purpose:
            s += f",{purpose}"
        bx, by = int(d.get("bake_x", -1) if d.get("bake_x") is not None else -1), \
            int(d.get("bake_y", -1) if d.get("bake_y") is not None else -1)
        if bx >= 0 and by >= 0:
            s += f",{bx},{by}"
        z.append(s)
    elif kind_name == "angriff":
        z.append("angriff=1")
        target_ = d.get("ziel", "basis")
        if target_ == "spieler":
            z.append(f"ziel=basis:{int(d.get('zielspieler', 0) or 0)}")
        elif target_ == "punkt":
            z.append(f"ziel=punkt:{int(d.get('x', 0) or 0)},{int(d.get('y', 0) or 0)}")
        elif target_ == "schwaechste":
            z.append("ziel=schwaechste")
        else:
            z.append("ziel=basis")
        z.append(f"art={d.get('angriffsart', 'basis') or 'basis'}")
        if d.get("parallel"):
            z.append("parallel=1")
        emp = d.get("emp", "")
        if emp in ("an", "aus"):
            z.append(f"emp={1 if emp == 'an' else 0}")
        troop = d.get("truppe", "auto")
        if troop == "beste":
            z.append(f"einheiten=beste:{int(d.get('anzahl', 6) or 6)}")
        elif troop == "vorhanden":
            z.append("einheiten=vorhanden")
        elif troop == "liste" and _units(d.get("einheiten")):
            z.append("einheiten=" + _units(d.get("einheiten")))
        if int(d.get("rueckzug", 0) or 0) > 0:
            z.append(f"rueckzug={int(d['rueckzug'])}")
        if int(d.get("frist", 0) or 0) > 0:
            z.append(f"frist={int(d['frist'])}")
    elif kind_name == "verteidigung":
        z.append("verteidigung=1")
        troop = d.get("truppe", "auto")
        if troop == "beste":
            z.append(f"wache={int(d.get('anzahl', 6) or 6)}")
        elif troop == "liste" and _units(d.get("einheiten")):
            z.append("einheiten=" + _units(d.get("einheiten")))
        b = d.get("bereich") or {}
        if int(b.get("width", 0) or 0) > 0 and int(b.get("height", 0) or 0) > 0:
            x, y = int(b.get("x", 0)), int(b.get("y", 0))
            z.append(f"bereich={x},{y},{x + int(b['width']) - 1},{y + int(b['height']) - 1}")
        if _name(d.get("turm", "") or ""):
            z.append(f"turm={_name(d['turm'])}")
        if d.get("patrouille", "") in ("an", "aus"):
            z.append(f"patrouille={1 if d['patrouille'] == 'an' else 0}")
    else:
        for line in (d.get("text", "") or "").replace(";", "\n").splitlines():
            line = line.strip()
            if line and "=" in line and not line.startswith("#"):
                z.append(line)
    return "\n".join(z) + "\n"


def outpost_old(text: str) -> dict | None:
    """Alte Aktion: freier Befehl, der genau aus einer Zeile "aussenposten=x,y,groesse[,bakeX,bakeY]" besteht ->
    Daten fuer die Seite "Neue Basis" (Groesse faellt weg, Zweck Erz wie in der op2-ki). Sonst None.

    Old action: free command that is exactly one "aussenposten=" line -> data for the "new base" page."""
    line_list = [z.strip() for z in (text or "").replace(";", "\n").splitlines()]
    line_list = [z for z in line_list if z and not z.startswith("#")]
    if len(line_list) != 1:
        return None
    name, _, value_ = line_list[0].partition("=")
    if name.strip() != "aussenposten":
        return None
    try:
        parts = [int(t) for t in value_.split(",")]
    except ValueError:
        return None
    if len(parts) not in (3, 5) or min(parts) < 0:
        return None
    d = {"art": "basis", "x": parts[0], "y": parts[1], "zweck": "erz", "bake_x": -1, "bake_y": -1}
    if len(parts) == 5:
        d["bake_x"], d["bake_y"] = parts[3], parts[4]
    return d


def has_outpost(text: str) -> bool:
    """Steht im freien Befehl eine alte aussenposten=-Zeile? / Does the free command use the old aussenposten=?"""
    return any(z.strip().partition("=")[0].strip() == "aussenposten"
               for z in (text or "").replace(";", "\n").splitlines())


def short(d: dict) -> str:
    """Kurzbeschreibung fuer die Aktionskarte."""
    d = d or {}
    p = int(d.get("spieler", 1) or 0)
    kind_name = d.get("art", "phase")
    if kind_name == "phase":
        n = len(d.get("bauen") or []); f = len(d.get("forschen") or []); v = len(d.get("fahrzeuge") or [])
        return f"P{p}: Phase {int(d.get('id', 1) or 1)} -- {n} Bauten, {f} Forschungen, {v} Fahrzeuge"
    if kind_name == "drehbuchAus":
        return f"P{p}: Drehbuch aus"
    if kind_name == "angriff":
        return f"P{p}: Angriff ({d.get('ziel', 'basis')}, {d.get('angriffsart', 'basis')}{', zwei Wege' if d.get('parallel') else ''})"
    if kind_name == "verteidigung":
        return f"P{p}: Verteidigung"
    if kind_name == "basis":
        purpose = d.get("zweck", "") or "KI"
        beacon = f", Bake {int(d['bake_x'])},{int(d['bake_y'])}" if int(d.get("bake_x", -1) if d.get("bake_x") is not None else -1) >= 0 else ""
        return f"P{p}: Neue Basis {int(d.get('x', 0) or 0)},{int(d.get('y', 0) or 0)} ({purpose}{beacon})"
    t = (d.get("text", "") or "").replace("\n", "; ")
    return f"P{p}: {t[:44]}{'…' if len(t) > 44 else ''}"
