#!/usr/bin/env bash
# ORION OS - P7: diagnostico de empaquetado de la taskbar en el binario.
# Responde una sola pregunta: el orion-shell que corre en el guest, ¿tiene el
# QML de la taskbar compilado o no? Si las cadenas estan y la barra no pinta,
# el problema es de datos/estado; si no estan, es de empaquetado.
set -uo pipefail

B=${1:-/var/tmp/orion-lab/build-shell-2/orion-shell}
IMG=${ORION_LAB_IMG:-/var/tmp/orion-lab/runtime/orion-os-test.img}
O=${ORION_ROOT_OFFSET:-537919488}

echo "BIN=$B SIZE=$(stat -c %s "$B" 2>/dev/null || echo ausente)"
echo "--- cadenas QML (taskbar) en el binario ---"
for s in Minimizar Activar TASKBAR_STATE "WindowTracker.windows" centerCluster Taskbar; do
    N=$(strings "$B" 2>/dev/null | grep -c -- "$s" || true)
    echo "  $s=$N"
done

echo "--- ruta de orion-shell dentro de la imagen ---"
for d in /usr/bin /usr/local/bin /usr/lib/orion /opt/orion; do
    HIT=$(debugfs -R "ls -l $d" "$IMG?offset=$O" 2>/dev/null | grep -i 'orion-shell' || true)
    [ -n "$HIT" ] && echo "  $d: $HIT"
done

echo "--- que ejecuta la sesion ---"
debugfs -R "cat /usr/bin/orion-session" "$IMG?offset=$O" 2>/dev/null \
    | strings | grep -i -E 'orion-shell|orion-session-shell' | head -5
echo "--- unit de sesion ---"
for u in /etc/systemd/system/orion-session@.service /etc/systemd/system/orion-graphical.target; do
    debugfs -R "cat $u" "$IMG?offset=$O" 2>/dev/null | strings | grep -i -E 'Exec|orion-shell' | head -4
done
echo "CHK_TASKBAR_DONE"
