#!/bin/sh
# Regenerates Outpost2.lib and odasl.lib (32-bit import libs) from the .def
# files next to this script, for clang-cl-x86.cmake. Needed once after cloning.
# The SDK's own .lib files use an old MSVC format that lld-link rejects
# ("section larger than 4 GiB").
#
# Erzeugt Outpost2.lib und odasl.lib (32-bit-Import-Libs) aus den .def-Dateien
# neben diesem Skript, fuer clang-cl-x86.cmake. Einmal nach dem Klonen noetig.
set -e
cd "$(dirname "$0")"
DLLTOOL=$(command -v llvm-dlltool-19 || command -v llvm-dlltool || true)
if [ -z "$DLLTOOL" ]; then
    echo "llvm-dlltool not found (Debian/Ubuntu: apt install llvm)" >&2
    exit 1
fi
for name in Outpost2 odasl; do
    "$DLLTOOL" -m i386 -d "$name.def" -l "$name.lib"
    echo "ok: $(pwd)/$name.lib"
done
