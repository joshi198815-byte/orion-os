#!/usr/bin/env bash
# ORION OS — build + verificacion del servicio orion-hardware (T7).
#
# Compila el daemon (services/hardware/orion-hardware) y su test (tests/cpp),
# y corre los checks del backend/adaptador reales. No necesita hardware: el test
# arma un sysfs falso en QTemporaryDir (bateria, backlight y hwmon simulados) y
# ejerce el MISMO codigo que corre en la imagen.
#
# Uso:
#   bash tools/build/build-hardware-service.sh            # build + checks
#   BUILD_DIR=/var/tmp/hw bash tools/build/build-hardware-service.sh
#
# Salida: RESULTADO=PASS (exit 0) o RESULTADO=FAIL (exit 1).
set -u

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUILD_DIR="${BUILD_DIR:-${REPO}/out/orion-hardware-verify}"
SVC_SRC="${REPO}/services/hardware/orion-hardware"

log() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\nRESULTADO=FAIL\n' "$*" >&2; exit 1; }

[ -f "${SVC_SRC}/CMakeLists.txt" ] || die "no encuentro ${SVC_SRC}/CMakeLists.txt"
command -v cmake >/dev/null 2>&1 || die "cmake ausente: sin el no se puede compilar el servicio"
mkdir -p "${BUILD_DIR}" || die "no puedo crear ${BUILD_DIR}"

log "== configurando =="
cmake -S "${SVC_SRC}" -B "${BUILD_DIR}/service" -DCMAKE_BUILD_TYPE=Release >"${BUILD_DIR}/configure.log" 2>&1 \
  || die "cmake configure del servicio (ver ${BUILD_DIR}/configure.log)"

log "== compilando servicio =="
cmake --build "${BUILD_DIR}/service" -j"$(nproc)" >"${BUILD_DIR}/build.log" 2>&1 \
  || die "compilacion del servicio (ver ${BUILD_DIR}/build.log)"
[ -x "${BUILD_DIR}/service/orion-hardware" ] || die "no se genero el binario orion-hardware"
log "binario: ${BUILD_DIR}/service/orion-hardware"

log "== compilando test-hardware-service =="
cmake -S "${REPO}/tests/cpp" -B "${BUILD_DIR}/tests" -DCMAKE_BUILD_TYPE=Release \
  -DORION_REPO_DIR="${REPO}" \
  -DORION_SHELL_DIR="${REPO}/desktop/shell/orion-shell" >"${BUILD_DIR}/tests-configure.log" 2>&1 \
  || die "cmake configure del test (ver ${BUILD_DIR}/tests-configure.log)"
cmake --build "${BUILD_DIR}/tests" -j"$(nproc)" --target test-hardware-service >"${BUILD_DIR}/tests-build.log" 2>&1 \
  || die "compilacion del test (ver ${BUILD_DIR}/tests-build.log)"

log "== checks =="
"${BUILD_DIR}/tests/test-hardware-service"
rc=$?
if [ "$rc" -ne 0 ]; then
  printf 'RESULTADO=FAIL\n'
  exit 1
fi

log ""
log "Una lectura real con el binario recien compilado (--print):"
"${BUILD_DIR}/service/orion-hardware" --print 2>/dev/null | sed 's/^/  /' || true
printf 'RESULTADO=PASS\n'
