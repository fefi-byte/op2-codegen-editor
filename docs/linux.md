# Running OP2MissionBuilder on Linux

[English](#english) · [Deutsch](#deutsch)

<a id="english"></a>

## English

Every step below was run in a fresh folder on Debian 13 (trixie), starting from a
clone of `v0.14.0-alpha` from GitHub. The versions and timings in *Tested with* are
from that run. The machine was a 30-thread container that was **heavily loaded by
other jobs** (load average around 80), so expect your times to be shorter.

| Step | Result in the test run |
|---|---|
| Clone with submodules | 10 s |
| venv + `pip install` | 11 s, 131 MB (PySide6 6.12.1, numpy 2.5, Pillow 13) |
| Build OP2MappingLib (g++, Ninja) | 18 s |
| New map 1024x512, learned generator | 455 s (under the load mentioned above) |
| `xwin splat` (MSVC CRT + SDK, x86) | 47 s, 250 MB + 640 MB download cache |
| Build the example mission DLL | 2 s, 109 KB |
| Mission in Outpost 2 under Wine, fresh prefix | `InitProc: done` after 20 s |

### 1. Requirements

Debian/Ubuntu packages (names from Debian 13):

```sh
# editor
sudo apt install git python3 python3-venv
# OP2MappingLib (map functions)
sudo apt install cmake ninja-build g++
# Qt (PySide6) on X11: libraries the xcb platform plugin links against
sudo apt install libegl1 libgl1 libfontconfig1 libdbus-1-3 libxkbcommon-x11-0 \
    libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
    libxcb-render-util0 libxcb-shape0 libxcb-xkb1
# mission DLLs (optional, only for "Build → DLL")
sudo apt install clang lld llvm
# testing missions in the game (optional)
sudo dpkg --add-architecture i386 && sudo apt update && sudo apt install wine wine32
```

- Python 3.11 or newer (tested: 3.13.5).
- Tested with cmake 3.31, ninja 1.12, clang/lld/llvm 19, wine 10.0 (32-bit).
- `xwin` (for the mission DLLs) is not in Debian: download the Linux binary from
  <https://github.com/Jake-Shadle/xwin/releases> (tested: 0.10.0) and put it on your `PATH`.
- Outpost 2 itself: a 1.4.1 installation with **OPU** (the editor reads `OPU/base/` and
  `OPU/maps/`). The test used an existing installation copied from Windows; installing
  the game under Wine (GOG installer, then the OPU update) was not part of the test.

### 2. Clone and Python packages

```sh
git clone --recursive https://github.com/fefi-byte/op2-codegen-editor.git
cd op2-codegen-editor
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

`--recursive` fetches the submodules: `OP2MappingLib` (fork `fefi-byte/OP2MappingLib`,
branch `lokal`), `OP2MissionSDK` (with HFL, OP2Helper, Outpost2DLL) and `op2-ki`
(with its ready-built `op2-ki/fertig/op2ki.dll`). Already cloned without it?
`git submodule update --init --recursive`. Use `git clone --branch v0.14.0-alpha ...`
for a specific release.

### 3. Build OP2MappingLib

All map functions (*New map*, ground brush, cliffs) need the native library. On Linux
the editor does not build it itself, you build it once:

```sh
cd OP2MappingLib
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build
export OP2MAPLIB_PATH=$PWD/build/lib/libop2maplib.so
```

Optional, GPU (Vulkan) for the learned generator: install `libvulkan-dev` (headers) plus
your GPU's Vulkan driver (e.g. `mesa-vulkan-drivers`) and add `-DOP2MAPLIB_GPU=ON` to the
first `cmake` line. In *New map* choose *Compute on: automatic / CPU / GPU*; the map is
the same either way, `logs/neue_karte.log` says what was used.

Quick self-test (a few seconds each, each prints `all checks passed`):

```sh
python3 -I bindings/python/tests/test_blend.py
python3 -I bindings/python/tests/test_cliffs.py
```

The full C++ test `./build/bin/op2maplib_tests profiles/op2.json` also ends with
`all checks passed`, but takes several minutes (9 min in the test run).
`OP2MAPLIB_PATH` must be set every time the editor starts (see the start script below).

### 4. Configure and start the editor

```sh
cd ..                      # back to the repository root
cp config.example.ini config.ini
```

In `config.ini` set at least:

```ini
[paths]
game_path = /home/<you>/Outpost 2     ; folder with Outpost2.exe and OPU/
[ui]
language = en                          ; or auto / de
```

Leave `msvs_path`, `platform_toolset` and `windows_sdk` as they are, they are ignored
on Linux. Built mission DLLs go to `game_path/OPU` unless `[output] output_dir` says
otherwise.

Start (a small script is handy, e.g. `start-editor.sh`):

```sh
#!/bin/sh
cd "$(dirname "$0")/editor"
export OP2MAPLIB_PATH="$PWD/../OP2MappingLib/build/lib/libop2maplib.so"
export OP2_WINE="$HOME/bin/wine-op2"   # optional, see step 6
exec ../.venv/bin/python -m app
```

The editor must be started from the `editor/` folder with `python -m app`.

**Large map:** *File → New map…*, template *Like the originals (learned)*, size
`1024 x 512`, *Create map*. The sketch shows at once, painting the map takes a while
(the timings of each run are in `logs/neue_karte.log`). The tile hash of a map does not
depend on the number of threads.

### 5. Build mission DLLs on Linux

Outpost 2 loads 32-bit Windows DLLs that link against `Outpost2.lib` with MSVC C++ name
mangling. On Linux, `clang-cl` (clang in MSVC mode) with `lld-link` builds them; the
Microsoft C runtime and Windows SDK headers/libs come from `xwin`.

**a) MSVC CRT and Windows SDK** (once):

```sh
xwin --accept-license --arch x86 --cache-dir ~/xwin-cache splat --output ~/xwin
rm -rf ~/xwin-cache                    # optional, 640 MB download cache
```

> `--accept-license` accepts Microsoft's license terms for the Visual Studio build
> tools/Windows SDK (<https://go.microsoft.com/fwlink/?LinkId=2086102>). Read them first.
> The files are for your own use, do not redistribute them.

Put the cache on the same file system as the output (`/tmp` is often a tmpfs, which
gives a "cross-device link" error). Debug CRT libs are not included, which is fine:
missions are built in Release.

**b) Import libraries** (once): the `.lib` files in the SDK use an old format that
`lld-link` rejects (`section larger than 4 GiB`). Regenerate them from the `.def` files
in the repository:

```sh
tools/linux/make-importlibs.sh         # writes tools/linux/Outpost2.lib and odasl.lib
```

**c) Toolchain:** `tools/linux/clang-cl-x86.cmake`. The editor finds it by itself
(order: environment `OP2_CMAKE_TOOLCHAIN`, then `/opt/op2-toolchain/clang-cl-x86.cmake`,
then the repository's file). Tell it where xwin put the files:

```sh
export XWIN_DIR=~/xwin                 # default is /opt/xwin
```

Add that line to the start script. Then *Build → DLL* in the editor works as on Windows.

**Example without the editor** (builds the demo mission like the CI does):

```sh
XWIN_DIR=~/xwin .venv/bin/python werkzeug/ci/beispielmission.py /tmp/example
# -> [ok] DLL: /tmp/example/build/cCIBeispiel.dll  (109056 Bytes)
```

By hand, for a mission folder written by the editor:

```sh
cmake -S <mission> -B <mission>/build -G Ninja -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_TOOLCHAIN_FILE=$PWD/tools/linux/clang-cl-x86.cmake \
      -DXWIN_DIR=$HOME/xwin -DOP2SDK_DIR=$PWD/OP2MissionSDK
cmake --build <mission>/build
```

`-DOP2SDK_DIR` is needed when cross-compiling, because CMake's `find_path` does not look
on the host then (the editor passes it automatically).

### 6. Test the mission

**Under Wine.** A 32-bit prefix and one important DLL override: OPU's `winmm.dll` in the
game folder is the OPU loader, so it must win over Wine's own (`winmm=n,b`). Without OPU
(plain `Outpost2.exe`) the game view stays black.

```sh
export WINEARCH=win32 WINEPREFIX=$HOME/.wine-op2
wineboot -i
wine reg add 'HKCU\Software\Wine\Direct3D' /v renderer /t REG_SZ /d gdi /f
```

A wrapper `~/bin/wine-op2` (used by the editor as `OP2_WINE`):

```sh
#!/bin/sh
export WINEARCH=win32
export WINEPREFIX="${WINEPREFIX:-$HOME/.wine-op2}"
export WINEDLLOVERRIDES="mscoree,mshtml=;winmm=n,b"
export WINEDEBUG="${WINEDEBUG:--all}"
exec wine explorer /desktop=Outpost2,${OP2_DESKTOP:-1024x768} "$@"
```

The virtual desktop keeps the game from switching your screen's resolution. If the game
hangs at the intro, set `IntroAVI=0` in `OPU/outpost2.ini` (the intro video needs a
working audio device).

With `OP2_WINE` set, *Test in OP2* builds the mission and runs
`OPU/op2launcher.exe <dll>` through the wrapper. By hand:

```sh
cd "$HOME/Outpost 2/OPU"
cp /tmp/example/build/cCIBeispiel.dll .
~/bin/wine-op2 op2launcher.exe cCIBeispiel.dll
```

Every editor mission writes a log: `OPU/logs/<dll name>.log`. `InitProc: done` means the
mission has loaded. With an op2-ki opponent, `op2ki.dll` must be next to the mission DLL
(the editor copies it, see [op2-ki.md](op2-ki.md)).

**In op2-rs** (<https://gitlab.com/bufke/op2-rs>, native Linux engine that runs original
mission DLLs in a sandboxed x86 interpreter): put the DLL into the `OPU` folder of the
game op2-rs uses and start it with `op2-engine --mission cMyMission.dll`.
*Not tested in this run — open question to bufke:* which folder op2-engine looks in for
a mission DLL given by name, and whether it lists such colony DLLs in its menus.

### 7. Common problems

| Symptom | Cause / fix |
|---|---|
| `qt.qpa.plugin: Could not load the Qt platform plugin "xcb"` | Missing xcb libraries, usually `libxcb-cursor0` (needed since Qt 6.5). Install the list from step 1; `QT_DEBUG_PLUGINS=1` names the missing file. |
| Editor window does not appear on Wayland | PySide6 uses X11 through XWayland by default. If that fails, try `QT_QPA_PLATFORM=xcb` (XWayland) or `QT_QPA_PLATFORM=wayland` (needs `libwayland-*`). Headless tests: `QT_QPA_PLATFORM=offscreen`. |
| "Map functions unavailable" | `OP2MAPLIB_PATH` not set or wrong. It must name the `.so` file itself, not its folder. |
| "Outpost 2 not found" / no maps | `game_path` must be the folder with `Outpost2.exe` and `OPU/`, as a Linux path (`/home/...`), not `D:\...` or a Wine path. |
| UNC paths (`\\server\share`) | Do not work on Linux. Mount the share (e.g. `mount -t cifs`) and use the mount point. Avoid a `config.ini` copied from Windows. |
| `clang-cl toolchain not found` | Neither `/opt/op2-toolchain` nor `tools/linux/clang-cl-x86.cmake` was found, or `OP2_CMAKE_TOOLCHAIN` points to a wrong file. |
| `MSVC CRT/SDK not found in '/opt/xwin'` | Set `XWIN_DIR` to the `xwin splat` output folder. |
| `tools/linux/Outpost2.lib missing` | Run `tools/linux/make-importlibs.sh`. |
| `section larger than 4 GiB` from lld-link | The SDK's own `Outpost2.lib`/`odasl.lib` were used; use the toolchain file (it sets `OUTPOST2_LIB`/`ODASL_LIB`). |
| xwin: cross-device link error | Cache and output on different file systems; use `--cache-dir` next to `--output`. |
| Game window black under Wine | Not started through OPU or `winmm=n,b` missing. |
| Briefing dialog does not react to clicks under Wine | Use a current editor (the dialog is made topmost); run inside the virtual desktop. |
| Wine: "wine32 is missing" / 64-bit prefix | `dpkg --add-architecture i386`, install `wine32`, and create the prefix with `WINEARCH=win32`. |

---

<a id="deutsch"></a>

## Deutsch

Alle Schritte wurden in einem frischen Ordner unter Debian 13 (trixie) durchgespielt,
ausgehend von einem Klon von `v0.14.0-alpha` von GitHub. Versionen und Zeiten stammen
aus diesem Lauf. Der Rechner (Container mit 30 Threads) war dabei **stark durch andere
Aufgaben ausgelastet** (Last um 80), auf einem freien Rechner geht es schneller.

| Schritt | Ergebnis im Testlauf |
|---|---|
| Klonen mit Submodulen | 10 s |
| venv + `pip install` | 11 s, 131 MB (PySide6 6.12.1, numpy 2.5, Pillow 13) |
| OP2MappingLib bauen (g++, Ninja) | 18 s |
| Neue Karte 1024x512, gelernter Generator | 455 s (unter der genannten Last) |
| `xwin splat` (MSVC-CRT + SDK, x86) | 47 s, 250 MB + 640 MB Download-Cache |
| Beispiel-Missions-DLL bauen | 2 s, 109 KB |
| Mission in Outpost 2 unter Wine, frischer Prefix | `InitProc: done` nach 20 s |

### 1. Voraussetzungen

Pakete für Debian/Ubuntu (Namen aus Debian 13):

```sh
# Editor
sudo apt install git python3 python3-venv
# OP2MappingLib (Kartenfunktionen)
sudo apt install cmake ninja-build g++
# Qt (PySide6) unter X11: Bibliotheken, gegen die das xcb-Plugin gelinkt ist
sudo apt install libegl1 libgl1 libfontconfig1 libdbus-1-3 libxkbcommon-x11-0 \
    libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
    libxcb-render-util0 libxcb-shape0 libxcb-xkb1
# Missions-DLLs (optional, nur für "Build → DLL")
sudo apt install clang lld llvm
# Missionen im Spiel testen (optional)
sudo dpkg --add-architecture i386 && sudo apt update && sudo apt install wine wine32
```

- Python 3.11 oder neuer (getestet: 3.13.5).
- Getestet mit cmake 3.31, ninja 1.12, clang/lld/llvm 19, wine 10.0 (32 Bit).
- `xwin` (für die Missions-DLLs) gibt es nicht als Debian-Paket: Linux-Programm von
  <https://github.com/Jake-Shadle/xwin/releases> laden (getestet: 0.10.0) und in den `PATH` legen.
- Outpost 2 selbst: eine Installation 1.4.1 mit **OPU** (der Editor liest `OPU/base/` und
  `OPU/maps/`). Im Test wurde eine vorhandene, von Windows kopierte Installation benutzt;
  das Installieren unter Wine (GOG-Installer, dann OPU-Update) war nicht Teil des Tests.

### 2. Klonen und Python-Pakete

```sh
git clone --recursive https://github.com/fefi-byte/op2-codegen-editor.git
cd op2-codegen-editor
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

`--recursive` holt die Submodule: `OP2MappingLib` (Fork `fefi-byte/OP2MappingLib`,
Zweig `lokal`), `OP2MissionSDK` (mit HFL, OP2Helper, Outpost2DLL) und `op2-ki` (mit
fertiger `op2-ki/fertig/op2ki.dll`). Ohne geklont? `git submodule update --init --recursive`.
Für ein bestimmtes Release: `git clone --branch v0.14.0-alpha ...`.

### 3. OP2MappingLib bauen

Alle Kartenfunktionen (*Neue Karte*, Bodenpinsel, Klippen) brauchen die native
Bibliothek. Unter Linux baut der Editor sie nicht selbst, das geschieht einmal von Hand:

```sh
cd OP2MappingLib
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build
export OP2MAPLIB_PATH=$PWD/build/lib/libop2maplib.so
```

Optional, GPU (Vulkan) für den gelernten Generator: `libvulkan-dev` (Header) und den
Vulkan-Treiber der Grafikkarte (z. B. `mesa-vulkan-drivers`) installieren und an die erste
`cmake`-Zeile `-DOP2MAPLIB_GPU=ON` anhängen. In *Neue Karte* dann *Rechnen auf: automatisch /
CPU / GPU*; die Karte ist dieselbe, `logs/neue_karte.log` sagt, was benutzt wurde.

Kurzer Selbsttest (je wenige Sekunden, Ausgabe jeweils `all checks passed`):

```sh
python3 -I bindings/python/tests/test_blend.py
python3 -I bindings/python/tests/test_cliffs.py
```

Der volle C++-Test `./build/bin/op2maplib_tests profiles/op2.json` endet ebenfalls mit
`all checks passed`, dauert aber mehrere Minuten (im Test 9 min). `OP2MAPLIB_PATH` muss
bei jedem Editorstart gesetzt sein (siehe Startskript unten).

### 4. Editor einrichten und starten

```sh
cd ..                      # zurück ins Repo-Hauptverzeichnis
cp config.example.ini config.ini
```

In `config.ini` mindestens:

```ini
[paths]
game_path = /home/<du>/Outpost 2       ; Ordner mit Outpost2.exe und OPU/
[ui]
language = de                          ; oder auto / en
```

`msvs_path`, `platform_toolset` und `windows_sdk` so lassen, unter Linux werden sie
ignoriert. Gebaute Missions-DLLs landen in `game_path/OPU`, außer `[output] output_dir`
sagt etwas anderes.

Start (am besten als kleines Skript, z. B. `start-editor.sh`):

```sh
#!/bin/sh
cd "$(dirname "$0")/editor"
export OP2MAPLIB_PATH="$PWD/../OP2MappingLib/build/lib/libop2maplib.so"
export OP2_WINE="$HOME/bin/wine-op2"   # optional, siehe Schritt 6
exec ../.venv/bin/python -m app
```

Der Editor wird aus dem Ordner `editor/` mit `python -m app` gestartet.

**Große Karte:** *Datei → Neue Karte…*, Vorlage *Wie die Originale (gelernt)*, Größe
`1024 x 512`, *Karte erzeugen*. Die Skizze erscheint sofort, das Malen der Karte dauert
(Zeiten jedes Laufs in `logs/neue_karte.log`). Der Kachel-Hash einer Karte hängt nicht
von der Zahl der Threads ab.

### 5. Missions-DLLs unter Linux bauen

Outpost 2 lädt 32-Bit-Windows-DLLs, die gegen `Outpost2.lib` mit MSVC-Namensdekoration
linken. Unter Linux baut sie `clang-cl` (clang im MSVC-Modus) mit `lld-link`; die
Microsoft-C-Laufzeit und das Windows-SDK liefert `xwin`.

**a) MSVC-CRT und Windows-SDK** (einmal):

```sh
xwin --accept-license --arch x86 --cache-dir ~/xwin-cache splat --output ~/xwin
rm -rf ~/xwin-cache                    # optional, 640 MB Download-Cache
```

> Mit `--accept-license` nimmst du Microsofts Lizenzbedingungen für die Visual-Studio-
> Build-Tools/das Windows-SDK an (<https://go.microsoft.com/fwlink/?LinkId=2086102>), vorher
> lesen. Die Dateien sind für den eigenen Gebrauch, nicht weitergeben.

Cache und Ausgabe auf dasselbe Dateisystem legen (`/tmp` ist oft ein tmpfs, das gibt
einen „cross-device link“-Fehler). Debug-CRT fehlt, das macht nichts: Missionen werden
im Release-Modus gebaut.

**b) Import-Bibliotheken** (einmal): die `.lib`-Dateien im SDK haben ein altes Format,
an dem `lld-link` scheitert (`section larger than 4 GiB`). Aus den `.def`-Dateien im Repo
neu erzeugen:

```sh
tools/linux/make-importlibs.sh         # schreibt tools/linux/Outpost2.lib und odasl.lib
```

**c) Toolchain:** `tools/linux/clang-cl-x86.cmake`. Der Editor findet sie selbst
(Reihenfolge: Umgebung `OP2_CMAKE_TOOLCHAIN`, dann `/opt/op2-toolchain/clang-cl-x86.cmake`,
dann die Datei im Repo). Wo xwin die Dateien abgelegt hat:

```sh
export XWIN_DIR=~/xwin                 # Standard ist /opt/xwin
```

Die Zeile ins Startskript aufnehmen. Dann geht *Build → DLL* im Editor wie unter Windows.

**Beispiel ohne Editor** (baut die Demo-Mission wie die CI):

```sh
XWIN_DIR=~/xwin .venv/bin/python werkzeug/ci/beispielmission.py /tmp/beispiel
# -> [ok] DLL: /tmp/beispiel/build/cCIBeispiel.dll  (109056 Bytes)
```

Von Hand, für einen vom Editor geschriebenen Missionsordner:

```sh
cmake -S <mission> -B <mission>/build -G Ninja -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_TOOLCHAIN_FILE=$PWD/tools/linux/clang-cl-x86.cmake \
      -DXWIN_DIR=$HOME/xwin -DOP2SDK_DIR=$PWD/OP2MissionSDK
cmake --build <mission>/build
```

`-DOP2SDK_DIR` ist beim Cross-Compile nötig, weil CMakes `find_path` dann nicht auf dem
Host sucht (der Editor übergibt es selbst).

### 6. Mission testen

**Unter Wine.** Ein 32-Bit-Prefix und ein wichtiger DLL-Override: die `winmm.dll` im
Spielordner ist der OPU-Lader und muss vor Wines eigener geladen werden (`winmm=n,b`).
Ohne OPU (nacktes `Outpost2.exe`) bleibt die Spielansicht schwarz.

```sh
export WINEARCH=win32 WINEPREFIX=$HOME/.wine-op2
wineboot -i
wine reg add 'HKCU\Software\Wine\Direct3D' /v renderer /t REG_SZ /d gdi /f
```

Ein Wrapper `~/bin/wine-op2` (vom Editor als `OP2_WINE` benutzt):

```sh
#!/bin/sh
export WINEARCH=win32
export WINEPREFIX="${WINEPREFIX:-$HOME/.wine-op2}"
export WINEDLLOVERRIDES="mscoree,mshtml=;winmm=n,b"
export WINEDEBUG="${WINEDEBUG:--all}"
exec wine explorer /desktop=Outpost2,${OP2_DESKTOP:-1024x768} "$@"
```

Der virtuelle Desktop verhindert, dass das Spiel die Bildschirmauflösung umstellt. Hängt
das Spiel beim Intro, in `OPU/outpost2.ini` `IntroAVI=0` setzen (das Intro-Video braucht
ein funktionierendes Audiogerät).

Mit gesetztem `OP2_WINE` baut *In OP2 testen* die Mission und startet
`OPU/op2launcher.exe <dll>` über den Wrapper. Von Hand:

```sh
cd "$HOME/Outpost 2/OPU"
cp /tmp/beispiel/build/cCIBeispiel.dll .
~/bin/wine-op2 op2launcher.exe cCIBeispiel.dll
```

Jede Editor-Mission schreibt ein Protokoll `OPU/logs/<dll-name>.log`; `InitProc: done`
heißt, die Mission ist geladen. Mit op2-ki-Gegner muss `op2ki.dll` neben der Missions-DLL
liegen (kopiert der Editor, siehe [op2-ki.md](op2-ki.md)).

**In op2-rs** (<https://gitlab.com/bufke/op2-rs>, native Linux-Engine, die Original-
Missions-DLLs in einem abgeschotteten x86-Interpreter ausführt): DLL in den `OPU`-Ordner
des Spiels legen, das op2-rs benutzt, und mit `op2-engine --mission cMeineMission.dll`
starten. *In diesem Durchlauf nicht getestet – offene Frage an bufke:* in welchem Ordner
op2-engine eine per Namen angegebene Missions-DLL sucht und ob es solche Kolonie-DLLs in
seinen Menüs anbietet.

### 7. Häufige Fehler

| Meldung / Verhalten | Ursache / Abhilfe |
|---|---|
| `qt.qpa.plugin: Could not load the Qt platform plugin "xcb"` | xcb-Bibliotheken fehlen, meist `libxcb-cursor0` (seit Qt 6.5 nötig). Liste aus Schritt 1 installieren; `QT_DEBUG_PLUGINS=1` nennt die fehlende Datei. |
| Editorfenster erscheint unter Wayland nicht | PySide6 nimmt standardmäßig X11 über XWayland. Sonst `QT_QPA_PLATFORM=xcb` (XWayland) oder `QT_QPA_PLATFORM=wayland` (braucht `libwayland-*`) probieren. Ohne Bildschirm: `QT_QPA_PLATFORM=offscreen`. |
| „Kartenfunktionen nicht verfügbar“ | `OP2MAPLIB_PATH` fehlt oder ist falsch. Es muss die `.so`-Datei selbst nennen, nicht den Ordner. |
| „Outpost 2 nicht gefunden“ / keine Karten | `game_path` muss der Ordner mit `Outpost2.exe` und `OPU/` sein, als Linux-Pfad (`/home/...`), nicht `D:\...` oder ein Wine-Pfad. |
| UNC-Pfade (`\\server\freigabe`) | Gehen unter Linux nicht. Freigabe einhängen (z. B. `mount -t cifs`) und den Einhängepunkt benutzen. Keine von Windows kopierte `config.ini` verwenden. |
| `clang-cl-Toolchain nicht gefunden` | Weder `/opt/op2-toolchain` noch `tools/linux/clang-cl-x86.cmake` gefunden, oder `OP2_CMAKE_TOOLCHAIN` zeigt auf eine falsche Datei. |
| `MSVC CRT/SDK not found in '/opt/xwin'` | `XWIN_DIR` auf den Ausgabeordner von `xwin splat` setzen. |
| `tools/linux/Outpost2.lib missing` | `tools/linux/make-importlibs.sh` ausführen. |
| `section larger than 4 GiB` von lld-link | Es wurden die SDK-eigenen `Outpost2.lib`/`odasl.lib` benutzt; die Toolchain-Datei verwenden (sie setzt `OUTPOST2_LIB`/`ODASL_LIB`). |
| xwin: „cross-device link“ | Cache und Ausgabe auf verschiedenen Dateisystemen; `--cache-dir` neben `--output` legen. |
| Spielfenster unter Wine schwarz | Nicht über OPU gestartet oder `winmm=n,b` fehlt. |
| Briefing-Dialog reagiert unter Wine nicht auf Klicks | Aktuellen Editor benutzen (Dialog steht im Vordergrund); im virtuellen Desktop starten. |
| Wine: „wine32 is missing“ / 64-Bit-Prefix | `dpkg --add-architecture i386`, `wine32` installieren, Prefix mit `WINEARCH=win32` anlegen. |
