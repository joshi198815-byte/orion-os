#!/usr/bin/env bash
# ORION OS - T1: veredicto CAPTURADO/AUSENTE del Dock con ventanas reales.
#
# Unica fuente del criterio T1. Lo llaman:
#   * tools/lab/desktop-prove.sh (al elegir frame y al cerrar la corrida)
#   * la re-evaluacion sobre evidencia ya capturada (sin QEMU)
#
# Criterio (no se ablanda para que pase):
#   CAPTURADO  <=> dock-activity.py DOCK_ACTIVITY=SI
#                  Y DOCK_DOTS > 0
#                  Y la marca `P6MARK windows_tracked t=<epoch>` aparece en el
#                    serial con t <= instante de captura del frame (--before).
# La marca demuestra que el shell estaba trackeando las ventanas de la sonda
# CUANDO se saco el frame; sin ella los puntos pueden ser de otra cosa. Si la
# unica marca es POSTERIOR al frame, no vale: seria "AUSENTE por orden" con
# otra cara (fue el falso positivo del pipeline anterior al pasarle el serial
# crudo sin acotar).
#
# Uso: t1-dock-gate.sh <frame.ppm> [--before <epoch-captura>] <marcas> [marcas...]
#   Las marcas son 1..N ficheros: el snapshot congelado en el frame y/o el
#   serial crudo de la corrida. Un fichero de marcas que no existe es ERROR
#   (exit 2), no un AUSENTE silencioso: un path mal escrito no puede
#   confundirse con un negativo real.
#   Sin --before se acepta cualquier marca (modo diagnostico) y se avisa.
#
# Salida: FRAME/DOCK_PEAK/DOCK_ACTIVITY/DOCK_DOTS/WINDOWS_TRACKED_MARK/
#         WINDOWS_TRACKED_SOURCE/MARK_EPOCH/CUTOFF + T1_DOCK.
# Exit 0 solo en CAPTURADO. Exit 2 = dependencia o insumo faltante (ruidoso).
set -uo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

# Dependencia faltante = error ruidoso, nunca un 0 silencioso.
fail() { printf 'GATE_ERROR=%s\n' "$*"; printf 'T1_DOCK=ERROR\n'; exit 2; }

PPM=${1:-}
[ $# -gt 0 ] && shift
BEFORE=""
MARKS_LIST=()
while [ $# -gt 0 ]; do
  case "$1" in
    --before) BEFORE=${2:-}; shift 2 2>/dev/null || shift ;;
    --before=*) BEFORE=${1#--before=}; shift ;;
    *) MARKS_LIST+=("$1"); shift ;;
  esac
done

[ -n "$PPM" ] || fail "falta el frame PPM (arg 1)"
[ -f "$PPM" ] || fail "no existe el frame: $PPM"
[ -f "$HERE/dock-activity.py" ] || fail "falta dependencia: $HERE/dock-activity.py"
[ -f "$HERE/desktop-verdict.py" ] || fail "falta dependencia: $HERE/desktop-verdict.py"
command -v python3 >/dev/null 2>&1 || fail "falta python3 en PATH"
if [ -n "$BEFORE" ] && ! printf '%s' "$BEFORE" | grep -qE '^[0-9]+$'; then
  fail "--before no es un epoch valido: $BEFORE"
fi

# ---- marca windows_tracked, acotada al instante de captura del frame -------
SAW_TRACKED=0
MARK_SRC=none
MARK_EPOCH=""
MARK_LATE=0
for m in ${MARKS_LIST[@]+"${MARKS_LIST[@]}"}; do
  [ -f "$m" ] || fail "no existe el fichero de marcas: $m"
  [ "$SAW_TRACKED" -eq 0 ] || continue
  while IFS= read -r t; do
    [ -n "$t" ] || continue
    if [ -n "$BEFORE" ] && [ "$t" -gt "$BEFORE" ]; then
      MARK_LATE=$((MARK_LATE+1))
      continue
    fi
    SAW_TRACKED=1
    MARK_SRC=$m
    MARK_EPOCH=$t
    break
  done < <(grep -ao 'P6MARK windows_tracked t=[0-9]*' "$m" 2>/dev/null | sed 's/.*t=//')
done

# desktop-verdict.py devuelve 1 cuando el frame no es un escritorio: eso es
# resultado, no fallo de dependencia. Solo >1 o salida vacia es error.
DV=$(python3 "$HERE/desktop-verdict.py" "$PPM" 2>&1)
DV_RC=$?
[ "$DV_RC" -le 1 ] || fail "desktop-verdict.py fallo (rc=$DV_RC) sobre $PPM: $(printf '%s' "$DV" | head -1)"
DOCKP=$(printf '%s\n' "$DV" | sed -n 's/^DOCK=.* peak=\([0-9.]*\)%.*/\1/p' | head -1)
[ -n "$DOCKP" ] || fail "desktop-verdict.py no imprimio DOCK peak (frame: $PPM)"

DA=$(python3 "$HERE/dock-activity.py" "$PPM" 2>&1)
DA_RC=$?
[ "$DA_RC" -eq 0 ] || fail "dock-activity.py fallo (rc=$DA_RC) sobre $PPM: $(printf '%s' "$DA" | head -1)"
DA_OK=$(printf '%s\n' "$DA" | sed -n 's/^DOCK_ACTIVITY=\([A-Z]*\).*/\1/p' | head -1)
DOTS=$(printf '%s\n' "$DA" | sed -n 's/.*DOCK_DOTS=\([0-9]*\).*/\1/p' | head -1)
[ -n "$DA_OK" ] || fail "dock-activity.py no imprimio DOCK_ACTIVITY (frame: $PPM)"
[ -n "$DOTS" ] || fail "dock-activity.py no imprimio DOCK_DOTS (frame: $PPM)"

P6_VERDICT=AUSENTE
if [ "$DA_OK" = SI ] && [ "$DOTS" -gt 0 ] && [ "$SAW_TRACKED" -eq 1 ]; then
  P6_VERDICT=CAPTURADO
fi

printf 'FRAME=%s\n' "$PPM"
printf 'DOCK_PEAK=%s%%\n' "$DOCKP"
printf 'DOCK_ACTIVITY=%s\n' "$DA_OK"
printf 'DOCK_DOTS=%s\n' "$DOTS"
printf 'WINDOWS_TRACKED_MARK=%s\n' "$SAW_TRACKED"
printf 'WINDOWS_TRACKED_SOURCE=%s\n' "$MARK_SRC"
printf 'MARK_EPOCH=%s\n' "${MARK_EPOCH:-none}"
printf 'CUTOFF=%s\n' "${BEFORE:-none}"
printf 'MARKS_POSTERIORES_IGNORADAS=%s\n' "$MARK_LATE"
printf 'T1_DOCK=%s\n' "$P6_VERDICT"
[ "$P6_VERDICT" = CAPTURADO ] || exit 1
