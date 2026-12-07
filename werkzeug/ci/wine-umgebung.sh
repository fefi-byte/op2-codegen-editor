#!/bin/bash
# Wine-Bauumgebung fuer die Windows-EXE (Forgejo-Runner in CT 104, Host-Modus).
# Legt alles nur im eigenen Cache an ($CI_CACHE, Standard ~/ci-cache-editor),
# nichts am System, nicht ~/.wine* (die nutzen Spiel und Harness):
#   wine-dist/  64-bit-Wine aus den Debian-Paketen wine64 + libwine:amd64,
#               nur entpackt (apt-get download + dpkg-deb -x, keine Installation;
#               installiert ist im CT nur wine32, PySide6 gibt es nur fuer x64)
#   wine/       Prefix (win64) mit Windows-Python 3.11 (NuGet-Paket von
#               python.org) und pip install PySide6 numpy Pillow pyinstaller
#               wie im GitHub-Release-Workflow
# Drei Luecken von Wine 10 werden nur im Prefix geschlossen (nichts davon kommt
# in die ZIP, PyInstaller laesst system32 aus):
#   ucrtbase.dll  nativ (aus dem NuGet-Paket der .NET-Core-2.2-Laufzeit), weil
#                 Wines eingebaute ucrtbase kein crealf hat (numpy 2.4 bricht ab)
#   icuuc.dll     Stub (wine-icuuc-stub.c), Qt6Core importiert das Windows-ICU
#   mscms.dll     Stub (wine-mscms-stub.c), qwindows.dll braucht WcsCreateIccProfile
# Meldungen gehen nach stderr. / Messages go to stderr.
# Schreibt WINE, WINESERVER, WINEPREFIX, WINEDEBUG, WINEDLLOVERRIDES, WINEPY nach
# $GITHUB_ENV (im Runner) bzw. gibt sie als export-Zeilen aus (lokal: eval).
#
# Wine build environment for the Windows EXE, kept entirely in our own cache:
# 64-bit Wine unpacked from the Debian packages (not installed), a win64
# prefix with Windows Python 3.11 and the same pip packages as the GitHub
# release workflow, plus three prefix-only fixes for gaps in Wine 10 (native
# ucrtbase, ICU and mscms stubs). Nothing of that ends up in the ZIP.
set -euo pipefail
hier="$(cd "$(dirname "$0")" && pwd)"
cache="${CI_CACHE:-$HOME/ci-cache-editor}"
dist="$cache/wine-dist"
prefix="$cache/wine"
dl="$cache/dl"
mkdir -p "$cache" "$dl"

# Python 3.11 wie im GitHub-Workflow (setup-python 3.11); 3.11.9 ist die
# letzte 3.11 mit Windows-Binaerpaket. / Last 3.11 with Windows binaries.
PY_NUPKG_URL="https://www.nuget.org/api/v2/package/python/3.11.9"
PY_NUPKG_SHA=9283876d58c017e0e846f95b490da3bca0fc0a6ee1134b2870677cfb7eec3c67
UCRT_NUPKG_URL="https://www.nuget.org/api/v2/package/runtime.win-x64.Microsoft.NETCore.App/2.2.8"
UCRT_DLL_SHA=8a91052ef261b5fbf3223ae9ce789af73dfe1e9b0ba5bdbc4d564870a24f2bae

holen() {  # holen URL ZIEL SHA256 / fetch URL TARGET SHA256
  if [ ! -f "$2" ] || ! echo "$3  $2" | sha256sum -c --quiet - >/dev/null 2>&1; then
    curl -sSfL --retry 3 -o "$2.neu" "$1"
    mv "$2.neu" "$2"
  fi
}

# --- 1. 64-bit-Wine entpacken / unpack 64-bit Wine -------------------------
if [ ! -x "$dist/usr/lib/wine/wine64" ]; then
  echo "Wine64 aus Debian-Paketen entpacken / unpacking wine64 debs" >&2
  mkdir -p "$cache/debs" "$dist"
  (cd "$cache/debs" && apt-get download wine64 libwine:amd64 >&2)
  for d in "$cache"/debs/*.deb; do dpkg-deb -x "$d" "$dist"; done
  # Das Debian-Skript wineserver waehlt /usr/lib/wine/wineserver32 (System,
  # 32 bit) -> direkt auf das entpackte wineserver64 zeigen.
  # The Debian wineserver script picks the system's 32-bit server.
  w="$dist/usr/lib/wine"
  mv "$w/wineserver" "$w/wineserver.debian-skript"
  ln -s wineserver64 "$w/wineserver"
  # zlib1.dll wie im postinst von libwine aus libz-mingw-w64 (installiert)
  # erzeugen. / Create zlib1.dll like libwine's postinst does.
  for p in "i686 i386" "x86_64 x86_64"; do
    set -- $p
    in="/usr/$1-w64-mingw32/lib/zlib1.dll"
    out="$dist/usr/lib/x86_64-linux-gnu/wine/$2-windows/zlib1.dll"
    { head -c 64 "$in"; printf '%b' "Wine builtin DLL"
      printf '%b' "\0\0\0\0\0\0\0\0"; printf '%b' "\0\0\0\0\0\0\0\0"
      tail -c +97 "$in"; } > "$out"
  done
fi

export WINE="$dist/usr/lib/wine/wine64"
export WINESERVER="$dist/usr/lib/wine/wineserver64"
export WINEPREFIX="$prefix"
export WINEARCH=win64
export WINEDEBUG=-all
export WINEDLLOVERRIDES="ucrtbase,mscms=n,b;mscoree,mshtml="
WINEPY='C:\Python311\python.exe'

# --- 2. Prefix + Python / prefix + Python ----------------------------------
if [ ! -f "$prefix/system.reg" ]; then
  echo "Wine-Prefix anlegen / creating prefix" >&2
  xvfb-run -a "$WINE" wineboot -i >/dev/null 2>&1 || true
  "$WINESERVER" -w
fi
py="$prefix/drive_c/Python311"
if [ ! -f "$py/python.exe" ]; then
  echo "Windows-Python 3.11 einrichten / installing Windows Python 3.11" >&2
  holen "$PY_NUPKG_URL" "$dl/python-3.11.9.nupkg" "$PY_NUPKG_SHA"
  python3 -I - "$dl/python-3.11.9.nupkg" "$py" <<'EOF'
import sys, zipfile, pathlib
z = zipfile.ZipFile(sys.argv[1])
ziel = pathlib.Path(sys.argv[2])
for n in z.namelist():
    if n.startswith("tools/") and not n.endswith("/"):
        p = ziel / n[len("tools/"):]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(z.read(n))
EOF
fi

# --- 3. Wine-Luecken im Prefix schliessen / patch Wine gaps in the prefix --
sys32="$prefix/drive_c/windows/system32"
if ! echo "$UCRT_DLL_SHA  $sys32/ucrtbase.dll" | sha256sum -c --quiet - >/dev/null 2>&1; then
  if [ ! -f "$dl/ucrtbase-x64.dll" ] || \
     ! echo "$UCRT_DLL_SHA  $dl/ucrtbase-x64.dll" | sha256sum -c --quiet - >/dev/null 2>&1; then
    curl -sSfL --retry 3 -o "$dl/netcore-win-x64-2.2.8.nupkg" "$UCRT_NUPKG_URL"
    python3 -I -c 'import sys, zipfile; open(sys.argv[2], "wb").write(zipfile.ZipFile(sys.argv[1]).read("runtimes/win-x64/native/ucrtbase.dll"))' \
      "$dl/netcore-win-x64-2.2.8.nupkg" "$dl/ucrtbase-x64.dll"
    echo "$UCRT_DLL_SHA  $dl/ucrtbase-x64.dll" | sha256sum -c --quiet -
  fi
  cp "$dl/ucrtbase-x64.dll" "$sys32/ucrtbase.dll"
fi
for s in icuuc mscms; do
  mkdir -p "$cache/stubs"
  clang-cl-19 --target=x86_64-pc-windows-msvc -fuse-ld=lld /nologo /O2 /LD /Zl /GS- \
    "$hier/wine-$s-stub.c" "/Fo$cache/stubs/$s.obj" "/Fe$cache/stubs/$s.dll" \
    /link /noentry /nodefaultlib >/dev/null
  cp "$cache/stubs/$s.dll" "$sys32/$s.dll"
done

# --- 4. Pakete wie release.yml (ohne feste Versionen, also wie dort jeweils
#        die neuesten) / packages as in release.yml (latest, unpinned) -------
"$WINE" "$WINEPY" -m pip install -q --disable-pip-version-check \
  --no-warn-script-location --upgrade PySide6 numpy Pillow pyinstaller >&2
"$WINE" "$WINEPY" -c "import sys, numpy, PySide6, PyInstaller, PIL; from PySide6 import QtWidgets; print('Python', sys.version.split()[0], '| numpy', numpy.__version__, '| PySide6', PySide6.__version__, '| PyInstaller', PyInstaller.__version__, '| Pillow', PIL.__version__)" >&2

for v in WINE WINESERVER WINEPREFIX WINEDEBUG WINEDLLOVERRIDES WINEPY; do
  if [ -n "${GITHUB_ENV:-}" ]; then
    echo "$v=${!v}" >> "$GITHUB_ENV"
  else
    printf 'export %s=%q\n' "$v" "${!v}"
  fi
done
