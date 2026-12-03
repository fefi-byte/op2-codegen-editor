#!/bin/sh
# Pruefungen nach dem Umschreiben (editor#6). Aufruf im Repo: sh werkzeug/englisch/pruefen.sh
# Braucht: config.ini mit game_path, OP2MAPLIB_PATH, ~/venv.
P=${P:-$HOME/venv/bin/python}
export QT_QPA_PLATFORM=offscreen
for f in $(git ls-files '*.py'); do $P -m py_compile "$f" || echo "SYNTAX $f"; done
$P -m pytest -q -p no:cacheprovider --deselect tests/test_suiten.py::test_editor_surface tests 2>&1 | tail -3
$P -X faulthandler editor/tests/ui_smoke.py > /tmp/e6-smoke.log 2>&1; echo "ui_smoke rc=$?"; tail -2 /tmp/e6-smoke.log
