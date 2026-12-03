#!/usr/bin/env python3
"""Bestandsaufnahme: alle NAME-Token der eigenen Python-Quellen, ohne Fremdnamen."""
import sys, io, tokenize, keyword, builtins, subprocess, re, collections
from pathlib import Path

def dateien(repo):
    out = subprocess.check_output(["git", "ls-files", "*.py", "*.spec"], cwd=repo, text=True).split()
    return [repo / f for f in out]

def namen(src):
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        if t.type == tokenize.NAME:
            yield t.string

def fremd():
    ids = set(keyword.kwlist) | set(keyword.softkwlist) | set(dir(builtins))
    import importlib
    mods = ["os", "sys", "re", "json", "pathlib", "math", "time", "struct", "ctypes", "collections", "dataclasses", "typing",
            "shutil", "subprocess", "traceback", "copy", "zlib", "uuid", "tempfile", "platform", "hashlib", "configparser",
            "functools", "itertools", "threading", "queue", "io", "argparse", "enum", "random", "statistics", "string",
            "textwrap", "datetime", "glob", "heapq", "bisect", "pytest", "numpy", "contextlib", "weakref", "gc",
            "concurrent.futures", "multiprocessing", "logging", "unittest", "unittest.mock", "array", "zipfile", "urllib.request",
            "PySide6.QtWidgets", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtSvg"]
    for m in mods:
        try: mod = importlib.import_module(m)
        except Exception: continue
        ids.update(m.split("."))
        for n in dir(mod):
            ids.add(n)
            try: ids.update(dir(getattr(mod, n)))
            except Exception: pass
    # Python-Quellen der Submodule/Abhaengigkeiten (OP2MappingLib-Binding op2maplib): deren Namen sind fremd.
    # Weitere Ordner: Umgebungsvariable FREMD_QUELLEN (durch ":" getrennt).
    import os
    ordner = [Path(__file__).resolve().parents[2] / "OP2MappingLib" / "bindings" / "python"]
    ordner += [Path(x) for x in os.environ.get("FREMD_QUELLEN", "").split(":") if x]
    for o in ordner:
        for f in (o.rglob("*.py") if o.is_dir() else []):
            try: ids.update(namen(f.read_text()))
            except Exception: pass
    return ids

if __name__ == "__main__":
    repo = Path(sys.argv[1]).resolve()
    z = collections.Counter()
    for f in dateien(repo):
        z.update(namen(f.read_text()))
    fr = fremd()
    eigen = {n: c for n, c in z.items() if n not in fr}
    for n, c in sorted(eigen.items()):
        print(f"{n}\t{c}")
