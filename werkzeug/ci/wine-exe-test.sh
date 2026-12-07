#!/bin/bash
# Starttest der gebauten EXE unter Wine (eigener Xvfb): erscheint binnen
# $FRIST Sekunden das Hauptfenster des Editors und laeuft er 15 s spaeter
# noch ohne Python-Fehler, gilt der Test als bestanden.
# Bildschirmfoto als xwd nach $2 (optional). Erwartet WINE/WINEPREFIX aus
# werkzeug/ci/wine-umgebung.sh.
#
# Smoke test of the built EXE under Wine (own Xvfb): passes when an editor
# main window shows up within $FRIST seconds. Optional xwd screenshot to $2.
set -euo pipefail
exe="$1"
bild="${2:-}"
FRIST="${FRIST:-120}"
# Fenstertitel, auf den gewartet wird (Hauptfenster; ohne config.ini kaeme
# stattdessen die Ordnerwahl "Choose the Outpost 2 folder").
# Window title to wait for (main window; without config.ini the folder
# chooser would show up instead).
MUSTER="${MUSTER:-OP2MissionBuilder}"
: "${WINE:?WINE fehlt / missing}" "${WINEPREFIX:?WINEPREFIX fehlt / missing}"

# Freie Display-Nummer ab 140 (die Chats nutzen :100/:101).
# Free display number from 140 up (the chats use :100/:101).
d=140
while [ -e "/tmp/.X11-unix/X$d" ] || [ -e "/tmp/.X$d-lock" ]; do d=$((d + 1)); done
Xvfb ":$d" -screen 0 1600x1000x24 -nolisten tcp >/dev/null 2>&1 &
xvfb=$!
export DISPLAY=":$d"
log="$(mktemp)"
ende() {
  [ -n "${exe_pid:-}" ] && kill "$exe_pid" 2>/dev/null || true
  "${WINESERVER:-$(dirname "$WINE")/wineserver}" -k 2>/dev/null || true
  kill "$xvfb" 2>/dev/null || true
  rm -f "$log"
}
trap ende EXIT
sleep 2

"$WINE" "$exe" >"$log" 2>&1 &
exe_pid=$!
ok=""
for _ in $(seq "$FRIST"); do
  sleep 1
  if ! kill -0 "$exe_pid" 2>/dev/null; then
    echo "EXE beendet sich vorzeitig / exited early:"
    tail -n 40 "$log"
    exit 1
  fi
  namen=$(xwininfo -root -tree 2>/dev/null | grep -oE "\"$MUSTER[^\"]*\"" || true)
  if [ -n "$namen" ]; then
    ok=1
    break
  fi
done
if [ -z "$ok" ]; then
  echo "kein Editor-Fenster nach $FRIST s / no editor window after $FRIST s"
  xwininfo -root -tree | head -n 40
  tail -n 40 "$log"
  exit 1
fi
echo "Fenster / windows:"
echo "$namen" | sort -u
# Etwas Zeit zum Zeichnen, dann pruefen, ob es noch laeuft (kein Absturz).
# Give it time to draw, then check that it is still running (no crash).
sleep 15
if ! kill -0 "$exe_pid" 2>/dev/null; then
  echo "EXE nach dem Start abgestuerzt / crashed after start:"
  tail -n 40 "$log"
  exit 1
fi
if [ -n "$bild" ]; then
  xwd -root -silent >"$bild" || true
fi
# Python-Fehler im Wine-Protokoll? / Python errors in the Wine log?
if grep -qE 'Traceback|Unhandled exception|unimplemented function' "$log"; then
  echo "Fehler im Protokoll / errors in the log:"
  grep -nE -A5 'Traceback|Unhandled exception|unimplemented function' "$log" | head -n 60
  exit 1
fi
echo "EXE-Starttest bestanden / EXE smoke test passed"
