#!/usr/bin/env bash
# ORION OS — corre los tests C++ del escritorio en WSL (o en el guest).
# Compila src/applauncher.cpp con el main() de prueba y lo ejecuta contra un
# catálogo .desktop temporal. No toca ninguna instalación.
#
# Uso: bash .jarvis/scripts/orion-desktop-cpp-tests.sh
set -uo pipefail

REPO_WIN=${ORION_REPO:-/mnt/c/ORION\ OS}
WORK=/tmp/orion-desktop-cpp-tests

echo "== sync =="
# ORION_CPP_TESTS_REUSE=1 conserva el directorio de build entre corridas: sirve
# para verificar en segundos cuando solo cambiaron las fuentes (los objetos se
# reconstruyen por timestamp). Sin la variable se parte de cero.
if [ "${ORION_CPP_TESTS_REUSE:-0}" = "1" ]; then
    mkdir -p "$WORK"
else
    rm -rf "$WORK"
    mkdir -p "$WORK"
fi
cp -r "$REPO_WIN/tests/cpp/." "$WORK/" 2>/dev/null || {
    echo "FALLO: no se pudo copiar tests/cpp"; exit 1;
}
SHELL_DIR="$REPO_WIN/desktop/shell/orion-shell"

echo "== configure =="
cmake -S "$WORK" -B "$WORK/build" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DORION_SHELL_DIR="$SHELL_DIR" > /tmp/orion-cpp-cmake.log 2>&1
CFG=$?
echo "CONFIGURE_EXIT=$CFG"
if [ "$CFG" -ne 0 ]; then
    tail -20 /tmp/orion-cpp-cmake.log
    exit 1
fi

echo "== build =="
cmake --build "$WORK/build" -j"$(nproc)" > /tmp/orion-cpp-build.log 2>&1
BLD=$?
echo "BUILD_EXIT=$BLD"
if [ "$BLD" -ne 0 ]; then
    tail -25 /tmp/orion-cpp-build.log
    exit 1
fi

echo "== run =="
cd "$WORK/build"
QT_QPA_PLATFORM=offscreen HOME=/tmp ./test-applauncher
RUN=$?
echo "TEST_EXIT=$RUN"
if [ "$RUN" -ne 0 ]; then
    echo "RESULTADO=FALLO (test-applauncher)"
    exit "$RUN"
fi

# Escritorios virtuales: logica pura.
QT_QPA_PLATFORM=offscreen HOME=/tmp ./test-virtualdesktops
RUN2=$?
echo "TEST_EXIT_DESKTOPS=$RUN2"
if [ "$RUN2" -ne 0 ]; then
    echo "RESULTADO=FALLO (test-virtualdesktops)"
    exit "$RUN2"
fi

# Escritorios virtuales: D-Bus real. Se ejecuta dentro de un bus privado para no
# depender del bus de la sesion de WSL ni de ningun KWin vivo.
if command -v dbus-run-session >/dev/null 2>&1; then
    QT_QPA_PLATFORM=offscreen HOME=/tmp dbus-run-session -- ./test-virtualdesktops-dbus
    RUN3=$?
else
    QT_QPA_PLATFORM=offscreen HOME=/tmp ./test-virtualdesktops-dbus
    RUN3=$?
fi
echo "TEST_EXIT_DBUS=$RUN3"
if [ "$RUN3" -ne 0 ]; then
    echo "RESULTADO=FALLO (test-virtualdesktops-dbus)"
    exit "$RUN3"
fi
# Seguimiento de ventanas del Dock: logica pura (sin bus).
QT_QPA_PLATFORM=offscreen HOME=/tmp ./test-windowtracker
RUN4=$?
echo "TEST_EXIT_WINDOWS=$RUN4"
if [ "$RUN4" -ne 0 ]; then
    echo "RESULTADO=FALLO (test-windowtracker)"
    exit "$RUN4"
fi

# Ventanas por D-Bus: KWin simulado en un bus privado (loadScript/start,
# activateWindow, Script.run y eventos del script hacia org.orion.WindowTracker).
if command -v dbus-run-session >/dev/null 2>&1; then
    QT_QPA_PLATFORM=offscreen HOME=/tmp dbus-run-session -- ./test-kwinwindows-dbus
    RUN5=$?
else
    QT_QPA_PLATFORM=offscreen HOME=/tmp ./test-kwinwindows-dbus
    RUN5=$?
fi
echo "TEST_EXIT_WINDOWS_DBUS=$RUN5"
if [ "$RUN5" -ne 0 ]; then
    echo "RESULTADO=FALLO (test-kwinwindows-dbus)"
    exit "$RUN5"
fi

# Publicador real de KWin: se evalua el main.js del script en un motor JS con
# los globals del compositor simulados (sin QEMU ni KWin vivo).
QT_QPA_PLATFORM=offscreen HOME=/tmp ./test-kwin-script-provider \
    "$SHELL_DIR/kwin/orion-windows/contents/code/main.js"
RUN6=$?
echo "TEST_EXIT_KWIN_SCRIPT=$RUN6"
if [ "$RUN6" -ne 0 ]; then
    echo "RESULTADO=FALLO (test-kwin-script-provider)"
    exit "$RUN6"
fi

# Servidor de notificaciones: bus D-Bus privado, QTimer reales. Verifica el §8
# del Desktop MVP (toast, expiracion con razon 1, descarte con razon 2, cierre
# por llamada con razon 3, acciones y contador del centro).
if command -v dbus-run-session >/dev/null 2>&1; then
    QT_QPA_PLATFORM=offscreen HOME=/tmp dbus-run-session -- ./test-notifications
    RUN7=$?
else
    QT_QPA_PLATFORM=offscreen HOME=/tmp ./test-notifications
    RUN7=$?
fi
echo "TEST_EXIT_NOTIFICATIONS=$RUN7"
if [ "$RUN7" -ne 0 ]; then
    echo "RESULTADO=FALLO (test-notifications)"
    exit "$RUN7"
fi
# Servicio orion-hardware (T7): bateria/brillo/sensores contra un sysfs falso y
# la interfaz D-Bus real en un bus privado. Verifica Available=false + motivo
# cuando no hay dispositivo y que los valores fuera de rango se rechacen.
if command -v dbus-run-session >/dev/null 2>&1; then
    QT_QPA_PLATFORM=offscreen HOME=/tmp dbus-run-session -- ./test-hardware-service
    RUN8=$?
else
    QT_QPA_PLATFORM=offscreen HOME=/tmp ./test-hardware-service
    RUN8=$?
fi
echo "TEST_EXIT_HARDWARE=$RUN8"
if [ "$RUN8" -ne 0 ]; then
    echo "RESULTADO=FALLO (test-hardware-service)"
    exit "$RUN8"
fi
# Preferencias del shell (T1.6): persiste con los setters reales y relee con una
# segunda instancia (arranque nuevo). Aisla su config en un temporal: no toca el
# HOME del que corre el test.
QT_QPA_PLATFORM=offscreen HOME=/tmp ./test-settings-service
RUN9=$?
echo "TEST_EXIT_SETTINGS_SERVICE=$RUN9"
if [ "$RUN9" -ne 0 ]; then
    echo "RESULTADO=FALLO (test-settings-service)"
    exit "$RUN9"
fi
echo "RESULTADO=PASS"
