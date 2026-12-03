#!/usr/bin/env python3
"""umbenennen.py: deutsche Code-Bezeichner der Python-Quellen ins Englische (editor#6, Vorbild op2-ki#6).

Aufruf: python3 werkzeug/englisch/umbenennen.py <repo> [--anwenden]
        python3 werkzeug/englisch/umbenennen.py --namen namen.tsv --nur DATEI|ORDNER... [--anwenden]

Liest glossar.tsv (Wortteil -> englisch) und ausnahmen.tsv (ganzer Bezeichner -> Ziel, "=" = bleibt) neben diesem Skript.
Ohne --anwenden: Bericht (namen.tsv, Kollisionen, betroffene Strings). Mit --anwenden: Quellen umschreiben, Module per git mv.

Umgeschrieben werden (per tokenize, Kommentare und Text bleiben):
- NAME-Token (auch in f-Ausdruecken),
- Platzhalter "{alt}" / "{alt:..}" / "{alt!..}" in String-Literalen und in den Werten von lang.*.ini (tr(..., alt=...)),
- das Attribut-Argument von getattr/setattr/hasattr/delattr/monkeypatch.setattr, wenn es ein umbenannter Name ist,
- Modulpfade in Strings und Nicht-Python-Dateien (z. B. editor/app/boeden.py, app.boeden).
- argparse: add_argument("--alt-name") legt das Attribut alt_name an; ist es umbenannt, bekommt der Aufruf dest="neu"
  (Optionen auf der Kommandozeile bleiben); Positionsargument "alt" -> "neu" mit metavar="alt"; vorhandenes dest="alt" -> "neu".
- pytest-Knoten in Strings und Nicht-Python-Dateien (tests/test_x.py::test_alt -> ::test_neu, z. B. --deselect in Workflows).
Nicht umbenannt: Fremdnamen (stdlib, PySide6, numpy ...; siehe inventar.fremd), Schluessel von lang/config/Projekt-JSON (Strings).
"""
import sys, io, re, tokenize, keyword, builtins, subprocess
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))
from inventar import fremd as fremd_namen

ATTR_FUNKS = {"getattr", "setattr", "hasattr", "delattr"}


def worte(seg):
    return re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z0-9]+|[A-Z]+[0-9]*", seg)


def lade_tsv(name):
    d = {}
    p = HIER / name
    if p.exists():
        for z in p.read_text().splitlines():
            if not z.strip() or z.startswith("#"): continue
            a, b = z.split("\t")[:2]
            d[a.strip()] = b.strip()
    return d


def uebersetze(ident, g):
    if not any(c.isalpha() for c in ident): return None
    if not any(c.islower() for c in ident): stil = "GROSS"
    elif ident.lstrip("_")[:1].isupper(): stil = "Pascal"
    else: stil = "snake"
    neu_segs, geaendert = [], False
    for seg in ident.split("_"):
        if not seg: neu_segs.append([]); continue
        ws = []
        for w in worte(seg):
            m = re.fullmatch(r"(.*?)([0-9]*)", w)
            basis, ziff = m.group(1), m.group(2)
            if basis and basis.lower() in g:
                en = g[basis.lower()].split(); en[-1] += ziff
                ws += [(e, False) for e in en]; geaendert = True
            else:
                ws.append((w, w.isupper() and len(w) > 1))
        neu_segs.append(ws)
    if not geaendert: return None
    cap = lambda w, akro: w if akro else w[:1].upper() + w[1:].lower()
    if stil == "GROSS":
        return "_".join("_".join(w.upper() for w, _ in ws) for ws in neu_segs)
    if stil == "Pascal":
        return "_".join("".join(cap(w, a) for w, a in ws) for ws in neu_segs)
    # snake, aber camelCase-Teile (z. B. Qt-artige Namen) beibehalten
    out = []
    for seg, ws in zip(ident.split("_"), neu_segs):
        if seg and any(c.isupper() for c in seg[1:]) and seg[0].islower():
            s = "".join(cap(w, a) for w, a in ws); out.append(s[:1].lower() + s[1:])
        else:
            out.append("_".join(w.lower() for w, _ in ws))
    return "_".join(out)


def dateien(repo):
    out = subprocess.check_output(["git", "ls-files", "*.py", "*.spec"], cwd=repo, text=True).split()
    return [repo / f for f in out if not f.startswith("werkzeug/englisch/")]


def text_dateien(repo):
    out = subprocess.check_output(["git", "ls-files"], cwd=repo, text=True).split("\n")
    erl = (".yml", ".yaml", ".bat", ".sh", ".spec", ".ini", ".txt", ".cmake", ".toml", ".cfg")
    return [repo / f for f in out if f and f.endswith(erl) and not f.startswith("werkzeug/englisch/")
            and not f.startswith("lang.")]


def tokens(src):
    return list(tokenize.generate_tokens(io.StringIO(src).readline))


def zuordnung(repo, g, aus):
    ids = set()
    for f in dateien(repo):
        ids.update(t.string for t in tokens(f.read_text()) if t.type == tokenize.NAME)
    fremd = fremd_namen()
    karte = {}
    for i in sorted(ids):
        if i in aus:
            if aus[i] != i: karte[i] = aus[i]
            continue
        if i in fremd: continue
        n = uebersetze(i, g)
        if n and n != i: karte[i] = n
    # Kollisionen
    ziel = {}
    for a, n in karte.items(): ziel.setdefault(n, []).append(a)
    unveraendert = ids - set(karte)
    BUILT = set(dir(builtins))
    koll = []
    for n, alts in sorted(ziel.items()):
        grund = []
        if len(alts) > 1: grund.append("mehrfach")
        if n in unveraendert: grund.append("vorhanden")
        if keyword.iskeyword(n) or keyword.issoftkeyword(n): grund.append("schluesselwort")
        if n in BUILT: grund.append("builtin")
        elif n in fremd: grund.append("fremd")
        if grund: koll.append((n, alts, grund))
    return karte, koll


PH = re.compile(r"(?<!\{)\{([A-Za-z_][A-Za-z0-9_]*)(?=[}:!.\[])")


def platzhalter(s, karte):
    return PH.sub(lambda m: "{" + karte.get(m.group(1), m.group(1)), s)


def attr_strings(tl):
    """Indizes der String-Token, die zweites Argument von getattr/setattr/... sind."""
    out = set()
    for i, t in enumerate(tl):
        if t.type == tokenize.NAME and t.string in ATTR_FUNKS and i + 1 < len(tl) and tl[i + 1].string == "(":
            tiefe, komma = 0, 0
            for j in range(i + 1, len(tl)):
                s = tl[j].string
                if s in "([{" and tl[j].type == tokenize.OP: tiefe += 1
                elif s in ")]}" and tl[j].type == tokenize.OP:
                    tiefe -= 1
                    if tiefe == 0: break
                elif s == "," and tiefe == 1:
                    komma += 1
                    if komma > 1: break
                elif komma == 1 and tiefe == 1 and tl[j].type == tokenize.STRING:
                    out.add(j); break
    return out


def parametrize_strings(tl):
    """Indizes der ersten String-Argumente von pytest.mark.parametrize (Parameternamen, durch Komma getrennt)."""
    out = set()
    for i, t in enumerate(tl):
        if t.type == tokenize.NAME and t.string == "parametrize" and i + 2 < len(tl) and tl[i + 1].string == "(" \
                and tl[i + 2].type == tokenize.STRING:
            out.add(i + 2)
    return out


STR_RE = re.compile(r"^([rbuRBUfF]*)(['\"]{3}|['\"])(.*)\2$", re.S)


def argparse_aenderungen(tl, karte):
    """add_argument(...): Attributname (dest) aus den Optionsnamen ableiten wie argparse; ist er umbenannt, dest setzen.
    Rueckgabe: ({Token-Index: neuer String}, [(Token-Index, einzufuegender Text hinter dem Token)])."""
    ersatz, einfueg = {}, []
    for i, t in enumerate(tl):
        if not (t.type == tokenize.NAME and t.string == "add_argument" and i + 1 < len(tl) and tl[i + 1].string == "("):
            continue
        tiefe, pos_str, kw, j = 0, [], {}, i + 1
        while j < len(tl):
            s = tl[j].string
            if tl[j].type == tokenize.OP and s in "([{": tiefe += 1
            elif tl[j].type == tokenize.OP and s in ")]}":
                tiefe -= 1
                if tiefe == 0: break
            elif tiefe == 1 and tl[j].type == tokenize.STRING and not kw and tl[j - 1].string in ("(", ","):
                pos_str.append(j)
            elif tiefe == 1 and tl[j].type == tokenize.NAME and j + 1 < len(tl) and tl[j + 1].string == "=" \
                    and tl[j - 1].string in ("(", ","):
                kw[s] = j + 2
            j += 1
        werte = [STR_RE.match(tl[k].string) for k in pos_str]
        if not werte or not all(werte): continue
        namen = [m.group(3) for m in werte]
        if "dest" in kw:
            k = kw["dest"]; m = STR_RE.match(tl[k].string) if tl[k].type == tokenize.STRING else None
            if m and m.group(3) in karte:
                ersatz[k] = m.group(1) + m.group(2) + karte[m.group(3)] + m.group(2)
            continue
        lang_ = [n for n in namen if n.startswith("--")]
        if lang_: dest = lang_[0][2:]
        elif namen[0].startswith("-"): dest = namen[0][1:]
        else: dest = namen[0]
        dest = dest.replace("-", "_")
        if dest not in karte: continue
        q = werte[0].group(2)
        if namen[0].startswith("-"):
            zusatz = f", dest={q}{karte[dest]}{q}"
            if "action" not in kw and "metavar" not in kw:  # Hilfe-Anzeige wie vorher (ZIEL statt TARGET_)
                zusatz += f", metavar={q}{dest.upper()}{q}"
            einfueg.append((pos_str[-1], zusatz))
        else:  # Positionsargument: kein dest erlaubt, der Name selbst ist dest; Hilfe-Anzeige bleibt per metavar
            ersatz[pos_str[0]] = werte[0].group(1) + q + karte[dest] + q
            if "metavar" not in kw:
                einfueg.append((pos_str[0], f", metavar={q}{namen[0]}{q}"))
    return ersatz, einfueg


def dict_kwargs(tl):
    """Indizes der Schluesselwort-Namen in dict(...)/x.update(...): das sind Daten-Schluessel (Projekt-JSON), bleiben."""
    out = set()
    for i, t in enumerate(tl):
        if t.type == tokenize.NAME and t.string in ("dict", "update") and i + 1 < len(tl) and tl[i + 1].string == "(":
            if t.string == "dict" and i and tl[i - 1].string == ".": continue
            if t.string == "update" and not (i and tl[i - 1].string == "."): continue
            tiefe = 0
            for j in range(i + 1, len(tl)):
                s = tl[j].string
                if tl[j].type == tokenize.OP and s in "([{": tiefe += 1
                elif tl[j].type == tokenize.OP and s in ")]}":
                    tiefe -= 1
                    if tiefe == 0: break
                elif tiefe == 1 and tl[j].type == tokenize.NAME and j + 1 < len(tl) and tl[j + 1].string == "=" \
                        and tl[j - 1].string in ("(", ","):
                    out.add(j)
    return out


def umschreiben(src, karte, log, datei, modpfade):
    tl = tokens(src)
    attr = attr_strings(tl)
    dkw = dict_kwargs(tl)
    par = parametrize_strings(tl)
    argp, argp_einfueg = argparse_aenderungen(tl, karte)
    zeilen = src.splitlines(keepends=True)
    aend = []  # (zeile, spalte_start, spalte_ende(bei einzeiligen), neu) -- mehrzeilige Strings ueber Offsets
    offs = [0]
    for z in zeilen: offs.append(offs[-1] + len(z))
    pos = lambda r, c: offs[r - 1] + c
    for i, t in enumerate(tl):
        neu = None
        if t.type == tokenize.NAME and t.string in karte:
            if i in dkw:
                log.append(f"{datei}:{t.start[0]}: DICT-SCHLUESSEL bleibt {t.string}"); continue
            neu = karte[t.string]
        elif t.type in (tokenize.STRING, getattr(tokenize, "FSTRING_MIDDLE", -1)):
            s = t.string
            m = STR_RE.match(s) if t.type == tokenize.STRING else None
            if i in argp:
                neu = argp[i]
            elif i in attr and m and m.group(3) in karte:
                neu = m.group(1) + m.group(2) + karte[m.group(3)] + m.group(2)
            elif i in par and m:
                y = ",".join(re.sub(r"[A-Za-z_][A-Za-z0-9_]*", lambda n: karte.get(n.group(0), n.group(0)), x)
                             for x in m.group(3).split(","))
                if y != m.group(3): neu = m.group(1) + m.group(2) + y + m.group(2)
            else:
                y = platzhalter(s, karte) if t.type == tokenize.STRING else s
                y = modpfade(y)
                if y != s: neu = y
            if neu is not None: log.append(f"{datei}:{t.start[0]}: {s[:120]} -> {neu[:120]}")
        if neu is not None:
            aend.append((pos(*t.start), pos(*t.end), neu))
    for k, n in argp_einfueg:
        log.append(f"{datei}:{tl[k].start[0]}: ARGPARSE {tl[k].string} + {n}")
        aend.append((pos(*tl[k].end), pos(*tl[k].end), n))
    for a, e, n in sorted(aend, reverse=True):
        src = src[:a] + n + src[e:]
    return src


def modul_umbenennungen(repo, karte):
    """alte Pfade (relativ) -> neue, fuer .py-Dateien deren Stamm in der Karte steht."""
    mv = {}
    for f in dateien(repo):
        rel = f.relative_to(repo)
        if rel.suffix == ".py" and rel.stem in karte:
            mv[rel] = rel.with_name(karte[rel.stem] + ".py")
    return mv


def modpfad_ersetzer(mv):
    paare = []
    for alt, neu in mv.items():
        paare.append((str(alt), str(neu)))                       # editor/app/boeden.py
        paare.append((str(alt.with_suffix("")).replace("/", "."), str(neu.with_suffix("")).replace("/", ".")))
        # app.boeden, .boeden (Teilpfad ab jedem Ordner)
        teile_a, teile_n = alt.with_suffix("").parts, neu.with_suffix("").parts
        for k in range(1, len(teile_a)):
            if len(teile_a) - k >= 2:  # nur gepunktete Pfade (app.boeden), kein nackter Stamm
                paare.append((".".join(teile_a[k:]), ".".join(teile_n[k:])))
            paare.append(("/".join(teile_a[k:]) + ".py", "/".join(teile_n[k:]) + ".py"))
    paare = sorted(set(paare), key=lambda p: -len(p[0]))
    def ersetze(s):
        for a, n in paare:
            s = re.sub(r"(?<![A-Za-z0-9_])" + re.escape(a) + r"(?![A-Za-z0-9_])", n, s)
        return s
    return ersetze


KNOTEN = re.compile(r"(?<=\.py)((?:::[A-Za-z_][A-Za-z0-9_]*)+)")


def pytest_knoten(s, karte):
    """tests/test_x.py::Klasse::test_alt -> Namen hinter '::' umbenennen."""
    return KNOTEN.sub(lambda m: "".join("::" + karte.get(x, x) for x in m.group(1).split("::")[1:]), s)


def main():
    a = sys.argv[1:]
    anwenden = "--anwenden" in a
    repo = Path([x for x in a if not x.startswith("--")][0]).resolve()
    g, aus = lade_tsv("glossar.tsv"), {k: (k if v == "=" else v) for k, v in lade_tsv("ausnahmen.tsv").items()}
    karte, koll = zuordnung(repo, g, aus)
    (HIER / "namen.tsv").write_text("# alt\tneu (erzeugt von umbenennen.py)\n" + "".join(f"{k}\t{v}\n" for k, v in sorted(karte.items())))
    print(f"{len(karte)} Bezeichner -> namen.tsv")
    for n, alts, grund in koll: print("KOLLISION", n, "<-", ",".join(alts), "[" + ",".join(grund) + "]")
    mv = modul_umbenennungen(repo, karte)
    for x, y in mv.items(): print("MODUL", x, "->", y)
    ersetze_pfade = modpfad_ersetzer(mv)
    ersetze = lambda s: pytest_knoten(ersetze_pfade(s), karte)
    log = []
    for f in dateien(repo):
        s = f.read_text(); n = umschreiben(s, karte, log, f.relative_to(repo), ersetze)
        if anwenden and n != s: f.write_text(n)
    for f in list(text_dateien(repo)) + [repo / "lang.de.ini", repo / "lang.en.ini"]:
        s = f.read_text(errors="surrogateescape")
        n = ersetze(s)
        if f.name.startswith("lang."):
            n = "".join((z.split("=", 1)[0] + "=" + platzhalter(z.split("=", 1)[1], karte)) if "=" in z and not z.lstrip().startswith((";", "#", "[")) else z
                        for z in n.splitlines(keepends=True))
        if n != s:
            log.append(f"DATEI {f.relative_to(repo)} geaendert")
            if anwenden: f.write_text(n, errors="surrogateescape")
    for l in log: print("STRING", l)
    if anwenden:
        for z in (HIER / "nachlauf.tsv").read_text().splitlines():
            if not z.strip() or z.startswith("#"): continue
            d, alt, neu = z.split("\t")
            f = repo / d
            t = f.read_text()
            if alt not in t: print("NACHLAUF fehlt", d, alt)
            f.write_text(t.replace(alt, neu))
        for x, y in mv.items():
            subprocess.check_call(["git", "mv", str(x), str(y)], cwd=repo)


if __name__ == "__main__":
    main()
