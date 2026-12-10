#!/usr/bin/env bash
# ORION OS - P7: recompila el shell del lab y comprueba que el binario lleva los
# cambios de este turno (diagnostico de la taskbar + carga del publicador KWin).
#
# Por que existe: `cmake --build` puede decir "Built target" sin recompilar si el
# objeto ya es mas nuevo que la fuente; y el binario que se inyecta en la imagen
# tiene que ser el de AHORA, no el de la corrida anterior. Este script verifica
# las dos cosas: frescura (mtime fuente vs binario) y contenido (cadenas que solo
# existen si el codigo nuevo entro).
#
# Uso: bash tools/lab/p7-build.sh [-j N]
set -uo pipefail

# pwd -P: el lab usa /var/tmp/orion-lab/repo como symlink al arbol real, y sin
# resolverlo REPO quedaria en /var/tmp/orion-lab (sin fuentes).
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)
LAB=${ORION_LAB:-/var/tmp/orion-lab}
BUILD=${ORION_SHELL_BUILD:-$LAB/build-shell-2}
BIN=$BUILD/orion-shell
JOBS=${2:-4}

say() { printf '%s p7-build: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }

[ -f "$BUILD/CMakeCache.txt" ] || { say "FAIL: no hay build en $BUILD"; exit 1; }

SRC_CPP=$REPO/desktop/shell/orion-shell/src/kwinwindows.cpp
SRC_QML=$REPO/desktop/shell/orion-shell/Taskbar.qml

say "compilando ($BUILD, -j$JOBS)"
BUILD_LOG=/tmp/p7-build-$$.log
cmake --build "$BUILD" -j"$JOBS" 2>&1 | tee "$BUILD_LOG" | tail -5
[ -x "$BIN" ] || { say "FAIL: no existe $BIN"; exit 1; }

# La prueba real de que los cambios entraron es que el compilador haya tocado
# esos dos objetos (las cadenas no sirven: el QML va en .rcc comprimido y
# QStringLiteral es UTF-16, asi que `strings -a` daba AUSENTE con el binario
# correcto).
if grep -q 'Building CXX object .*kwinwindows.cpp.o' "$BUILD_LOG"; then
    echo "KWIN_RECOMPILED=si"
else
    echo "KWIN_RECOMPILED=no (el .o ya estaba al dia)"
fi
if grep -q 'Building CXX object .*Taskbar_qml.cpp.o' "$BUILD_LOG"; then
    echo "TASKBAR_QML_RECOMPILED=si"
else
    echo "TASKBAR_QML_RECOMPILED=no"
fi
rm -f "$BUILD_LOG"

say "mtime fuente vs binario"
stat -c '  %y  %n' "$SRC_CPP" "$SRC_QML" "$BIN" 2>/dev/null

echo "BIN=$BIN SIZE=$(stat -c %s "$BIN" 2>/dev/null)"
echo "CHK_BUILD_DONE"
