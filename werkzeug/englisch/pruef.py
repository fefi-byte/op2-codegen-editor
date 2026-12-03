#!/usr/bin/env python3
"""Kollisionspruefung je Datei fuer namen.tsv (editor#6).
Je Datei werden Vorkommen getrennt nach Art gezaehlt: 'attr' (nach '.', oder def/Klassenattribut in class) und 'frei'.
Konflikt, wenn alter und neuer Name in derselben Datei in derselben Art vorkommen, wenn der neue Name ein Schluesselwort ist,
ein Builtin, das in der Datei frei benutzt wird, oder (bei attr) ein Attribut der Qt-Klassen."""
import sys, io, tokenize, keyword, builtins, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from umbenennen import dateien, lade_tsv, tokens, HIER

def arten(src):
    tl = [t for t in tokens(src) if t.type not in (tokenize.NL, tokenize.COMMENT)]
    occ = collections.defaultdict(set)
    klassen_tiefe = []  # einfache Naeherung: def direkt in class -> attr
    for i, t in enumerate(tl):
        if t.type != tokenize.NAME: continue
        prev = tl[i - 1].string if i else ""
        if prev == ".": occ[t.string].add("attr")
        elif prev == "def" and t.start[1] > 0: occ[t.string].add("attr")
        else: occ[t.string].add("frei")
        if prev == "def" and t.start[1] > 0: occ[t.string].add("frei")  # Methode auch als Name im Zweifel
    return occ

def qt_attrs():
    s = set()
    from PySide6 import QtWidgets, QtCore, QtGui
    for m in (QtWidgets, QtCore, QtGui):
        for n in dir(m):
            o = getattr(m, n)
            if isinstance(o, type): s.update(dir(o))
    return s

if __name__ == "__main__":
    repo = Path(sys.argv[1]).resolve()
    karte = lade_tsv("namen.tsv")
    qt = qt_attrs(); BUILT = set(dir(builtins))
    ziel_alle = collections.defaultdict(set)
    konf = collections.defaultdict(list)
    for f in dateien(repo):
        occ = arten(f.read_text())
        neu_in_datei = collections.defaultdict(list)
        for alt in occ:
            if alt in karte: neu_in_datei[karte[alt]].append(alt)
        rel = str(f.relative_to(repo))
        for alt, a in occ.items():
            if alt not in karte: continue
            n = karte[alt]
            if keyword.iskeyword(n) or n in ("match", "case", "type", "_"): konf[alt].append(f"{rel}:schluesselwort"); continue
            if n in occ and n not in karte and (occ[n] & a): konf[alt].append(f"{rel}:vorhanden({','.join(sorted(occ[n] & a))})")
            if len(set(neu_in_datei[n])) > 1: konf[alt].append(f"{rel}:mehrfach({','.join(sorted(set(neu_in_datei[n])))})")
            if "frei" in a and n in BUILT and n in occ: konf[alt].append(f"{rel}:builtin")
            if "attr" in a and n in qt and not alt.startswith("_"): konf[alt].append(f"{rel}:qt")
            if "frei" in a and n in BUILT: konf[alt].append(f"{rel}:verdeckt_builtin")
    for alt in sorted(konf):
        print(f"{alt}\t{karte[alt]}\t{' '.join(sorted(set(konf[alt]))[:6])}")
    print(len(konf), "Konflikte", file=sys.stderr)
    sys.exit(1 if konf else 0)
