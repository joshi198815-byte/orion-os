#!/usr/bin/env bash
# ORION OS - P7: lee los logs del shell DENTRO de la imagen del lab SIN montar
# (debugfs): la imagen la tiene abierta QEMU con cache=none y un mount ro falla
# con "cannot mount /dev/loop0 read-only".
set -uo pipefail

IMG=${ORION_LAB_IMG:-/var/tmp/orion-lab/runtime/orion-os-test.img}
O=${ORION_ROOT_OFFSET:-537919488}
IMGARG="$IMG?offset=$O"

echo "== /home/orion/.local/state/orion"
debugfs -R "ls -l /home/orion/.local/state/orion" "$IMGARG" 2>/dev/null || echo "  (sin directorio)"

for f in /home/orion/.local/state/orion/shell-diag.log \
         /home/orion/.local/state/orion/orion-shell.log; do
    SIZE=$(debugfs -R "stat $f" "$IMGARG" 2>/dev/null | sed -n 's/.*Size: \([0-9]*\).*/\1/p' | head -1)
    [ -n "${SIZE:-}" ] || continue
    echo "== $f (${SIZE}B)"
    debugfs -R "cat $f" "$IMGARG" 2>/dev/null \
        | grep -aE 'ORION_TRACKER|ORION_TASKBAR|kwin|script|error' | tail -30
done
