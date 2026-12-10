#!/usr/bin/env bash
# ORION OS - compila el shell Qt6/QML y corre los tests C++ del escritorio.
#
# Por que existe: el CI del repo solo validaba Python y estructura, asi que los
# 53 archivos de `desktop/shell/orion-shell/` podian estar rotos (o el QML
# invalido) y el job daba verde. Eso es el hallazgo S1 de
# `docs/audit/AUDITORIA-END-TO-END.md`. Este script es el mismo camino para el
# CI y para una maquina de desarrollo (tools/testing/orion-verify.sh delega aca):
#
#   1. configura y compila el ejecutable real (`orion-shell`), lo que ademas
#      empaqueta el modulo QML: un .qml con errores de sintaxis rompe el build;
#   2. configura y compila los binarios de `tests/cpp/`;
#   3. ejecuta los tests (los D-Bus dentro de `dbus-run-session`).
#
# No toca ninguna instalacion: todo el build vive en $ORION_CI_WORK.
#
# Uso: bash tools/ci/build-shell.sh
#   ORION_CI_WORK   directorio de build (default: $TMPDIR/orion-ci; debe terminar
#                   en /orion* porque se borra con rm -rf)
#   ORION_CI_KEEP=1 conserva el directorio entre corridas (rebuild incremental)
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
SHELL_DIR="$REPO/desktop/shell/orion-shell"
TESTS_DIR="$REPO/tests/cpp"
WORK=${ORION_CI_WORK:-${TMPDIR:-/tmp}/orion-ci}
SHELL_BUILD="$WORK/shell"
TESTS_BUILD="$WORK/tests"
HOME_CI="$WORK/home"
LOGS="$WORK/logs"

say() { printf 'CI-SHELL: %s\n' "$*"; }
die() { say "FALLO: $*"; echo "RESULTADO=FALLO"; exit 1; }

# --- 1. herramientas ---------------------------------------------------------
command -v cmake >/dev/null 2>&1 || die "falta cmake (apt install cmake)"
command -v g++ >/dev/null 2>&1 || command -v c++ >/dev/null 2>&1 ||
    die "falta un compilador de C++ (apt install g++)"
GENERATOR=()
if command -v ninja >/dev/null 2>&1; then
    GENERATOR=(-G Ninja)
fi

[ -f "$SHELL_DIR/CMakeLists.txt" ] || die "falta $SHELL_DIR/CMakeLists.txt"
[ -f "$TESTS_DIR/CMakeLists.txt" ] || die "falta $TESTS_DIR/CMakeLists.txt"

# $WORK viene del entorno y abajo se borra con rm -rf: se exige un nombre que
# empiece por orion para que un valor equivocado no destruya otra cosa.
[ -n "$WORK" ] && [ "$WORK" != "/" ] || die "ORION_CI_WORK vacio o es la raiz"
case "$WORK" in
    */orion*) ;;
    *) die "ORION_CI_WORK inseguro (no termina en /orion*): $WORK" ;;
esac

if [ "${ORION_CI_KEEP:-0}" = "1" ]; then
    mkdir -p "$SHELL_BUILD" "$TESTS_BUILD"
else
    rm -rf "$WORK"
    mkdir -p "$SHELL_BUILD" "$TESTS_BUILD"
fi
mkdir -p "$LOGS" "$HOME_CI"

# --- 2. shell de produccion --------------------------------------------------
# Qt6 6.4+ es el piso real del proyecto (qt_standard_project_setup(REQUIRES 6.4)).
say "configurando el shell ($SHELL_DIR)"
cmake -S "$SHELL_DIR" -B "$SHELL_BUILD" "${GENERATOR[@]}" \
    -DCMAKE_BUILD_TYPE=Release > "$LOGS/shell-configure.log" 2>&1 ||
    {
        grep -iE 'could not|not found|error|requires|missing' "$LOGS/shell-configure.log" |
            head -n 20
        die "cmake no pudo configurar el shell (faltan qt6-base-dev/qt6-declarative-dev/qt6-wayland-dev?)"
    }

say "compilando orion-shell (incluye el modulo QML: valida los 24 .qml)"
cmake --build "$SHELL_BUILD" -j "$(nproc 2>/dev/null || echo 2)" \
    > "$LOGS/shell-build.log" 2>&1 ||
    {
        tail -n 40 "$LOGS/shell-build.log"
        die "el shell no compila"
    }
SHELL_BIN=$(find "$SHELL_BUILD" -maxdepth 3 -type f -name 'orion-shell' -perm -u+x | head -n1)
[ -n "$SHELL_BIN" ] || die "el build termino pero no encuentro el binario orion-shell"
say "shell compilado: ${SHELL_BIN#"$WORK"/}"

# --- 3. tests C++ ------------------------------------------------------------
say "configurando tests/cpp"
cmake -S "$TESTS_DIR" -B "$TESTS_BUILD" "${GENERATOR[@]}" \
    -DCMAKE_BUILD_TYPE=Release \
    -DORION_SHELL_DIR="$SHELL_DIR" > "$LOGS/tests-configure.log" 2>&1 ||
    {
        tail -n 30 "$LOGS/tests-configure.log"
        die "cmake no pudo configurar tests/cpp"
    }

say "compilando tests C++"
cmake --build "$TESTS_BUILD" -j "$(nproc 2>/dev/null || echo 2)" \
    > "$LOGS/tests-build.log" 2>&1 ||
    {
        tail -n 40 "$LOGS/tests-build.log"
        die "los tests C++ no compilan"
    }

# --- 4. ejecucion ------------------------------------------------------------
# Un bus privado evita depender de la sesion del runner y de cualquier KWin vivo.
have_dbus=0
command -v dbus-run-session >/dev/null 2>&1 && have_dbus=1

# Un binario ausente es un FALLO, no un "se omite": si un target se renombra o
# desaparece de tests/cpp/CMakeLists.txt, contarlo como OK volveria a dejar el
# CI en verde sin haber corrido los tests (el mismo engano que cierra S1).
run_bin() {
    local name=$1; shift
    local bin="$TESTS_BUILD/$name"
    if [ ! -x "$bin" ]; then
        printf 'FALLO: no se compilo %s (target ausente o build incompleto)\n' \
            "$name" > "$LOGS/$name.log"
        return 1
    fi
    if [ "${NEEDS_BUS:-0}" = "1" ] && [ "$have_dbus" = "1" ]; then
        ( cd "$TESTS_BUILD" && QT_QPA_PLATFORM=offscreen HOME="$HOME_CI" \
            dbus-run-session -- "$bin" "$@" ) > "$LOGS/$name.log" 2>&1
    else
        ( cd "$TESTS_BUILD" && QT_QPA_PLATFORM=offscreen HOME="$HOME_CI" \
            "$bin" "$@" ) > "$LOGS/$name.log" 2>&1
    fi
}

TOTAL=0
FAILED=0
check() {
    local name=$1; shift
    local needs_bus=$1; shift
    TOTAL=$((TOTAL + 1))
    NEEDS_BUS=$needs_bus
    local rc=0
    if run_bin "$name" "$@"; then
        say "OK   $name"
    else
        # rc se captura en la misma linea, antes de cualquier otra asignacion:
        # si no, $? seria el de FAILED=$((FAILED + 1)) y el diagnostico diria rc=0.
        rc=$?
        FAILED=$((FAILED + 1))
        say "FAIL $name (rc=$rc)"
        [ -s "$LOGS/$name.log" ] && tail -n 25 "$LOGS/$name.log" | sed 's/^/    /'
    fi
    return 0
}

say "ejecutando tests (dbus-run-session: $([ "$have_dbus" = 1 ] && echo si || echo no))"
check test-applauncher 0
check test-virtualdesktops 0
check test-windowtracker 0
check test-virtualdesktops-dbus 1
check test-kwinwindows-dbus 1
check test-notifications 1
check test-hardware-service 1
check test-kwin-script-provider 0 "$SHELL_DIR/kwin/orion-windows/contents/code/main.js"

say "tests: $((TOTAL - FAILED))/$TOTAL OK"
if [ "$FAILED" -ne 0 ]; then
    echo "RESULTADO=FALLO ($FAILED de $TOTAL tests)"
    exit 1
fi

echo "RESULTADO=PASS"
