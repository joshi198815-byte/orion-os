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
#                  Y la marca `P6MARK windows_tracked` aparece en el puerto serie.
# La marca demuestra que el shell estaba trackeando las ventanas de la sonda
# cuando se saco el frame; sin ella los puntos pueden ser de otra cosa.
#
# Uso: t1-dock-gate.sh <frame.ppm> <serial-marks.txt> [serial-crudo.log ...]
#   Los ficheros de marcas son 1..N: vale el snapshot congelado al frame y
#   tambien el serial crudo de la corrida. La marca se busca en cualquiera de
#   ellos: el criterio es "la marca aparece en el serial/log de ESTA corrida".
#   Si no se pasa ninguno, WINDOWS_TRACKED_MARK=0 y el veredicto es AUSENTE
#   (nunca se asume la marca).
#
# Salida: FRAME/DOCK_PEAK/DOCK_ACTIVITY/DOCK_DOTS/WINDOWS_TRACKED_MARK + T1_DOCK.
# Exit 0 solo en CAPTURADO. Exit 2 = dependencia o insumo faltante (falla ruidosa).
set -uo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PPM=${1:-}
# Ficheros de marcas = argumentos 2..N (snapshot congelado primero, luego el
# serial crudo). Con `shift 2` se perdia el snapshot; se corta con ${@:2}.
MARKS_LIST=("${@:2}")

# Dependencia faltante = error ruidoso, nunca un 0 silencioso.
fail() { printf 'GATE_ERROR=%s\n' "$*"; printf 'T1_DOCK=ERROR\n'; exit 2; }

[ -n "$PPM" ] || fail "falta el frame PPM (arg 1)"
[ -f "$PPM" ] || fail "no existe el frame: $PPM"
[ -f "$HERE/dock-activity.py" ] || fail "falta dependencia: $HERE/dock-activity.py"
[ -f "$HERE/desktop-verdict.py" ] || fail "falta dependencia: $HERE/desktop-verdict.py"
command -v python3 >/dev/null 2>&1 || fail "falta python3 en PATH"

SAW_TRACKED=0
MARK_SRC=none
for m in ${MARKS_LIST[@]+"${MARKS_LIST[@]}"}; do
  [ -n "$m" ] && [ -f "$m" ] || continue
  if grep -aq 'P6MARK windows_tracked' "$m"; then
    SAW_TRACKED=1
    MARK_SRC=$m
    break
  fi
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
printf 'T1_DOCK=%s\n' "$P6_VERDICT"
[ "$P6_VERDICT" = CAPTURADO ] || exit 1
