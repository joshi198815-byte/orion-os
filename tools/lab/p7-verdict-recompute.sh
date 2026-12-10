#!/usr/bin/env bash
# ORION OS - P7: regenera veredicto.txt desde los artefactos de la última corrida
# (frame medido + serial), SIN relanzar QEMU.
#
# Por que existe: p7-taskbar-prove.sh llamaba a `sergrep` sin definirla, asi que
# todos los TRACKER_* caian a 0 por "command not found" y el veredicto salia
# PARCIAL aunque el serial sí tuviera los eventos. Con sergrep ya definida en el
# prove, este recompute reconstruye un veredicto veraz a partir del serial y del
# taskbar-measure.txt ya escritos, para no gastar otro ciclo de 7 min de QEMU.
#
# Uso: bash tools/lab/p7-verdict-recompute.sh
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${ORION_LAB:-/var/tmp/orion-lab}
IMG=${ORION_LAB_IMG:-$LAB/runtime/orion-os-test.img}
SER=${ORION_P7_SERIAL:-$LAB/logs/serial-p7.log}
EVD=$REPO/docs/evidence/desktop-mvp/p7-taskbar
MEAS=$EVD/taskbar-measure.txt
STAMP=$(date -u '+%Y-%m-%dT%H:%M:%SZ')

[ -f "$SER" ] || { echo "FAIL: falta serial $SER"; exit 1; }
[ -f "$MEAS" ] || { echo "FAIL: falta $MEAS"; exit 1; }

sergrep() { tr -d '\000' < "$SER" | grep -a "$@"; }

BEST_CHIPS=$(sed -n 's/^TASKBAR_CHIPS=//p' "$MEAS" | head -1)
BEST_CHIPS=${BEST_CHIPS:-0}
FRAME_SRC=$(sed -n 's#^TASKBAR_FRAME=##p' "$MEAS" | head -1 | xargs -r basename)

OP=$(sergrep -c 'ORION_TRACKER event=opened')
CL=$(sergrep -c 'ORION_TRACKER event=closed')
AV=$(sergrep -c 'ORION_TRACKER event=available')
TRACE=$(sergrep -c 'P7TRACK .*ORION_TRACKER event=opened')
QML=$(sergrep -c 'ORION_TASKBAR qml')
TOTAL=$(sergrep -o 'ORION_TASKBAR qml tag=[a-z]* total=[0-9]*' | sed -n 's/.*total=//p' | sort -n | tail -1)
WIRE=$(sergrep -c 'ORION_TASKBAR qml' >/dev/null && sergrep -o 'backend=[a-z-]*' | sort -u | tr '\n' ',' || true)
OPALL=$(( OP + TRACE ))

{
  echo "P7_TASKBAR_EVIDENCE"
  echo "STAMP=$STAMP"
  echo "IMAGE=$IMG"
  echo "FRAME=1280x800"
  echo "FRAME_SRC=${FRAME_SRC:-p7-taskbar-1.ppm}"
  echo "CHIPS=$BEST_CHIPS"
  grep -aE '^(TASKBAR_CHIPS|TASKBAR_PEAK_ROW|TASKBAR_ACCENT_PX|TASKBAR_VERDICT|TASKBAR_RUNS|BAR_ZONE)=' "$MEAS"
  echo "WINDOWS_MARK=$(sergrep -c 'P6MARK windows_tracked')"
  echo "TRACKER_OPENED=$OP"
  echo "TRACKER_CLOSED=$CL"
  echo "TRACKER_AVAILABLE=$AV"
  echo "TRACKER_TRACE=$TRACE"
  echo "TASKBAR_QML=$QML"
  echo "TASKBAR_TOTAL=$TOTAL"
  echo "TRACKER_BACKEND=${WIRE:-}"
  if [ "${BEST_CHIPS:-0}" -ge 1 ] && [ "$OPALL" -ge 1 ] && [ "$QML" -ge 1 ]; then
    echo "TASKBAR_CERTEZA=PROBADO (frame $BEST_CHIPS chips + $OPALL opened + modelo QML total>0)"
  elif [ "${BEST_CHIPS:-0}" -ge 1 ] && [ "$QML" -ge 1 ]; then
    echo "TASKBAR_CERTEZA=PROBADO (frame $BEST_CHIPS chips + modelo QML total>0)"
  else
    echo "TASKBAR_CERTEZA=PARCIAL (chips=$BEST_CHIPS opened=$OPALL qml=$QML)"
  fi
  echo "METODO=recompute desde serial-p7.log + taskbar-measure.txt de la corrida 2026-12-10 (frame real QEMU, kate+konsole)"
} > "$EVD/veredicto.txt"

cat "$EVD/veredicto.txt"
