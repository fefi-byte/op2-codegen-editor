"""Die drei Pruefsuiten unter pytest.

Die Suiten bleiben eigenstaendige Skripte (`python mapview/tests/mapgen_test.py`
usw.). Diese Datei macht sie zusaetzlich mit `pytest` lauffaehig -- jede
`check_*`-Gruppe der Kartensuite als eigener Test, damit `pytest -n auto`
(pytest-xdist) sie parallel abarbeiten kann:

    pip install -r requirements-dev.txt
    pytest -n auto

Runs the three check suites under pytest; every check group of the map suite
is its own test so pytest-xdist can run them in parallel.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "mapview"))


def _module(file_path: Path):
    spec = importlib.util.spec_from_file_location(file_path.stem, file_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_MAPS = _module(ROOT / "mapview" / "tests" / "mapgen_test.py")
_GROUPS = [n for n in vars(_MAPS) if n.startswith("check_")]


@pytest.mark.parametrize("group_", _GROUPS)
def test_maps(group_):
    # Karten erzeugt OP2MappingLib; ohne gebaute Bibliothek (unter Linux
    # OP2MAPLIB_PATH) gibt es nichts zu pruefen.
    # Maps come from OP2MappingLib; without a built library nothing to test.
    if not _MAPS.library_present():
        pytest.skip(_MAPS.maplib.missing_text())
    previous_ = len(_MAPS._failures)
    getattr(_MAPS, group_)()
    new_value = _MAPS._failures[previous_:]
    assert not new_value, f"rot: {new_value}"


def _script(file_path: Path, **env):
    env_ = dict(os.environ, **env)
    r = subprocess.run([sys.executable, str(file_path)], cwd=file_path.parent.parent,
                       capture_output=True, text=True, env=env_)
    red = [z for z in r.stdout.splitlines() if z.startswith("FAIL")]
    assert r.returncode == 0, "\n".join(red) or r.stderr[-2000:]


def test_map_file_round_trip():
    _script(ROOT / "mapview" / "tests" / "map_roundtrip.py")


def test_editor_surface():
    _script(ROOT / "editor" / "tests" / "ui_smoke.py", QT_QPA_PLATFORM="offscreen")
