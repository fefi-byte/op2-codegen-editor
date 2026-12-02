# Cross toolchain for mission DLLs on Linux: clang-cl (MSVC ABI) builds the
# 32-bit Windows DLL that Outpost 2 loads. CRT and Windows SDK come from
# "xwin splat" (default /opt/xwin, or -DXWIN_DIR=... / environment XWIN_DIR).
# The import libs Outpost2.lib and odasl.lib are regenerated next to this file
# by make-importlibs.sh (the SDK's own .lib files are in an old format that
# lld-link rejects with "section larger than 4 GiB").
#
# Cross-Toolchain fuer Missions-DLLs unter Linux: clang-cl (MSVC-ABI) baut die
# 32-bit-Windows-DLL. CRT/SDK aus "xwin splat" (Standard /opt/xwin, sonst
# -DXWIN_DIR=... oder Umgebung XWIN_DIR). Outpost2.lib/odasl.lib erzeugt
# make-importlibs.sh neben dieser Datei (die SDK-Libs mag lld-link nicht).
#
# Use / Aufruf:
#   cmake -S <mission> -B <mission>/build -G Ninja -DCMAKE_BUILD_TYPE=Release \
#         -DCMAKE_TOOLCHAIN_FILE=<repo>/tools/linux/clang-cl-x86.cmake \
#         -DOP2SDK_DIR=<repo>/OP2MissionSDK
set(CMAKE_SYSTEM_NAME Windows)
set(CMAKE_SYSTEM_VERSION 10.0)
set(CMAKE_SYSTEM_PROCESSOR X86)

# try_compile runs need the same settings.
list(APPEND CMAKE_TRY_COMPILE_PLATFORM_VARIABLES XWIN_DIR)

if(NOT XWIN_DIR)
  if(DEFINED ENV{XWIN_DIR})
    set(XWIN_DIR "$ENV{XWIN_DIR}")
  else()
    set(XWIN_DIR "/opt/xwin")
  endif()
endif()
if(NOT EXISTS "${XWIN_DIR}/crt/include")
  message(FATAL_ERROR "MSVC CRT/SDK not found in '${XWIN_DIR}'. Run 'xwin --accept-license --arch x86 splat --output <dir>' and pass -DXWIN_DIR=<dir> (or set XWIN_DIR).")
endif()

find_program(_clangcl NAMES clang-cl-19 clang-cl REQUIRED)
set(CMAKE_C_COMPILER   ${_clangcl})
set(CMAKE_CXX_COMPILER ${_clangcl})
find_program(CMAKE_LINKER NAMES lld-link-19 lld-link REQUIRED)
find_program(CMAKE_RC_COMPILER NAMES llvm-rc-19 llvm-rc REQUIRED)
find_program(CMAKE_MT NAMES llvm-mt-19 llvm-mt REQUIRED)
find_program(CMAKE_AR NAMES llvm-lib-19 llvm-lib REQUIRED)
set(CMAKE_C_COMPILER_TARGET   i686-pc-windows-msvc)
set(CMAKE_CXX_COMPILER_TARGET i686-pc-windows-msvc)

set(_inc "/imsvc ${XWIN_DIR}/crt/include /imsvc ${XWIN_DIR}/sdk/include/ucrt /imsvc ${XWIN_DIR}/sdk/include/um /imsvc ${XWIN_DIR}/sdk/include/shared")
set(CMAKE_C_FLAGS_INIT   "--target=i686-pc-windows-msvc -fms-compatibility-version=19.40 ${_inc}")
set(CMAKE_CXX_FLAGS_INIT "--target=i686-pc-windows-msvc -fms-compatibility-version=19.40 ${_inc} /EHsc")
set(CMAKE_RC_FLAGS_INIT  "/I ${XWIN_DIR}/sdk/include/um /I ${XWIN_DIR}/sdk/include/shared /I ${XWIN_DIR}/crt/include /I ${XWIN_DIR}/sdk/include/ucrt")

# Outpost2.lib is not SAFESEH capable.
set(_lib "/libpath:${XWIN_DIR}/crt/lib/x86 /libpath:${XWIN_DIR}/sdk/lib/um/x86 /libpath:${XWIN_DIR}/sdk/lib/ucrt/x86 /SAFESEH:NO")
set(CMAKE_EXE_LINKER_FLAGS_INIT    "${_lib}")
set(CMAKE_SHARED_LINKER_FLAGS_INIT "${_lib}")
set(CMAKE_MODULE_LINKER_FLAGS_INIT "${_lib}")

set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
# xwin has no debug CRT (msvcrtd.lib), so try_compile uses Release.
set(CMAKE_TRY_COMPILE_CONFIGURATION Release)

# Regenerated import libs (see make-importlibs.sh); the mission template uses
# OUTPOST2_LIB / ODASL_LIB instead of the SDK's own files when they are set.
foreach(_l Outpost2 odasl)
  if(NOT EXISTS "${CMAKE_CURRENT_LIST_DIR}/${_l}.lib")
    message(FATAL_ERROR "${CMAKE_CURRENT_LIST_DIR}/${_l}.lib missing. Run ${CMAKE_CURRENT_LIST_DIR}/make-importlibs.sh once.")
  endif()
endforeach()
set(OUTPOST2_LIB "${CMAKE_CURRENT_LIST_DIR}/Outpost2.lib")
set(ODASL_LIB "${CMAKE_CURRENT_LIST_DIR}/odasl.lib")
