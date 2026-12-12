#!/usr/bin/env bash
# Cierra los 5 pendientes que exigen sesion grafica en el guest.
#
# Corre los closers en orden, guarda la salida LITERAL en docs/evidence/cierre/<id>/
# y recien despues intenta cerrar el pendiente en el ledger con
# `tools/ci/pendientes.py --ingest`. Si un closer falla o no deja marca de OK, el
# pendiente queda bloqueado: no hay cierre a mano.
#
# Cada closer lista sus scripts separados por espacio; se ejecutan en orden y se
# corta en el primer fallo. Un .py se corre con $PYTHON y un .sh con bash: no se
# depende del bit de ejecucion (en este repo hay scripts en git como 100644).
#
# Uso (desde WSL, con la imagen base construida):
#   tools/lab/close-pendientes.sh            # los cinco
#   tools/lab/close-pendientes.sh p6 p12     # solo esos
#   tools/lab/close-pendientes.sh --dry-run  # muestra el plan y preflight
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT_DIR="$REPO_ROOT/docs/evidence/cierre"
LEDGER="$REPO_ROOT/docs/roadmap/pendientes.json"
PY="${PYTHON:-python3}"
DRY_RUN=0

declare -A CLOSER=(
  # p6: el closer es el DRIVER (stagea la sonda en la imagen y arranca QEMU).
  # t4-guest-audio.sh es la sonda que corre DENTRO del guest: en el host
  # devuelve MISS de todo y no mide nada.
  [p6]="tools/testing/t4-probe-verify.sh"
  # p8: primero se arranca el guest (up) y despues se abre el selector por
  # QMP; lab-graphical-shot.sh solo observa un guest que ya existe.
  [p8]="tools/testing/lab-graphical-up.sh tools/testing/lab-selector-shot.sh"
  [p9]="tools/lab/desktop-prove.sh tools/lab/taskbar-activity.py"
  [p10]="tools/lab/t2-run-journal.sh"
  [p12]="tools/testing/t6-chain.sh"
)
declare -A RESULT=(
  [p6]="audio real medido en el guest (wpctl 42->63, mute toggle, sink por defecto); brillo sin HW en QEMU (0 dispositivos /sys/class/backlight)"
  [p8]="frame del selector de escritorios capturado en el guest"
  [p9]="dos ventanas reales visibles en la taskbar"
  [p10]="cadena systemd -> orion-session -> kwin_wayland en journalctl"
  [p12]="RAM/CPU en reposo y tiempo de arranque medidos"
)

ORDEN=(p6 p8 p9 p10 p12)
SELECCION=()
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    p6|p8|p9|p10|p12) SELECCION+=("$arg") ;;
    *) echo "argumento desconocido: $arg" >&2; exit 64 ;;
  esac
done
[ ${#SELECCION[@]} -eq 0 ] && SELECCION=("${ORDEN[@]}")

preflight() {
  local faltan=0
  command -v qemu-system-x86_64 >/dev/null 2>&1 || { echo "FALTA qemu-system-x86_64" >&2; faltan=1; }
  local ovmf=""
  for cand in /usr/share/ovmf/OVMF.fd /usr/share/qemu/OVMF.fd /usr/share/OVMF/OVMF_CODE.fd; do
    [ -f "$cand" ] && ovmf="$cand" && break
  done
  [ -n "$ovmf" ] || { echo "FALTA firmware OVMF" >&2; faltan=1; }
  # La imagen puede estar en tools/lab (re-stage para pruebas) o en build/out
  # (salida del build real). Buscar solo en tools/lab reportaba "sin imagen"
  # con la imagen presente en build/out: dos sitios, un solo criterio.
  local imagenes
  imagenes="$(find "$REPO_ROOT/tools/lab" "$REPO_ROOT/build/out" -maxdepth 2 \
      -name 'orion-os-*.img' -print -quit 2>/dev/null)"
  if [ -z "$imagenes" ]; then
    echo "FALTA imagen base del guest (tools/build/build-base-image.sh)" >&2
    faltan=1
  fi
  echo "PREFLIGHT qemu=$(command -v qemu-system-x86_64 || echo NO) ovmf=${ovmf:-NO} imagen=${imagenes:-NO}"
  return $faltan
}

# Ejecuta UN closer respetando su interprete. No se apoya en el bit de ejecucion
# del archivo: en este repo los .py suelen estar en git como 100644, asi que
# invocarlos como `./script.py` daria Permission denied.
run_step() {
  local step="$1"
  case "$step" in
    *.py) "$PY" "$step" ;;
    *.sh) bash "$step" ;;
    *) bash -c "$step" ;;
  esac
}

# Corre una lista de closers separados por espacio, cortando en el primer fallo.
run_chain() {
  local rest="$1" step rc=0
  for step in $rest; do
    ( cd "$REPO_ROOT" && run_step "$step" ) || { rc=$?; break; }
  done
  return $rc
}

if ! preflight; then
  if [ "$DRY_RUN" = "1" ]; then
    echo "PREFLIGHT=FALLA: el plan de abajo no se puede ejecutar en este host" >&2
    for id in "${SELECCION[@]}"; do
      echo "DRY_RUN $id -> docs/evidence/cierre/$id.txt <- ${CLOSER[$id]}"
    done
    exit 3
  fi
  echo "PREFLIGHT=FALLA (no se puede medir sin guest: ver docs/roadmap/CIERRE-PENDIENTES-2026-12-11.md)" >&2
  exit 3
fi
echo "PREFLIGHT=OK"

mkdir -p "$OUT_DIR"
fallos=0
for id in "${SELECCION[@]}"; do
  cmd="${CLOSER[$id]}"
  destino="$OUT_DIR/$id.txt"
  echo "== $id: $cmd"
  if [ "$DRY_RUN" = "1" ]; then
    echo "DRY_RUN $id -> $destino"
    continue
  fi
  # shellcheck disable=SC2086
  if run_chain "$cmd" >"$destino" 2>&1; then
    echo "EVIDENCIA $id -> ${destino#$REPO_ROOT/}"
  else
    echo "FALLA $id: el closer devolvio error (ver ${destino#$REPO_ROOT/})" >&2
    fallos=$((fallos + 1))
    continue
  fi
  if "$PY" "$REPO_ROOT/tools/ci/pendientes.py" --ledger "$LEDGER" \
      --ingest "$id" --evidence "docs/evidence/cierre/$id.txt" --result "${RESULT[$id]}"; then
    echo "CERRADO $id"
  else
    echo "FALLA $id: la evidencia no alcanza para cerrar" >&2
    fallos=$((fallos + 1))
  fi
done

"$PY" "$REPO_ROOT/tools/ci/pendientes.py" --ledger "$LEDGER" --json
echo "FALLOS=$fallos"
exit $(( fallos > 0 ))
