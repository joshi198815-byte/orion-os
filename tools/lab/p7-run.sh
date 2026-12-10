#!/usr/bin/env bash
# ORION OS - P7: wrapper para no autodestruirse con pkill.
#
# Por que existe: `pkill -f 'p7-taskbar-[p]rove'` usa regex, y esa regex tambien
# coincide con la cadena "p7-taskbar-prove.sh" que aparece en la propia linea de
# comandos del `bash -lc` que la invoca -> el shell se mata a si mismo (exit 15).
# Aca el patron se arma por concatenacion ('p7-taskbar-' + 'prove') y este
# proceso tiene otro nombre, asi que solo mata a los runners reales.
#
# Uso: p7-run.sh stop | inject | start [args del prove]
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
PROVE=$REPO/tools/lab/p7-taskbar-prove.sh

kill_runners() {
    local pat="p7-taskbar-""prove"
    pkill -f "$pat" 2>/dev/null || true
    pkill -f 'qemu-system-x86_64 .*[o]rion-os-test' 2>/dev/null || true
    sleep 2
    echo "QEMU_LEFT=$(pgrep -fc 'qemu-system-[x]86_64' 2>/dev/null || echo 0)"
}

case "${1:-}" in
    stop)
        kill_runners
        ;;
    inject)
        kill_runners
        bash "$PROVE" --inject-only
        ;;
    start)
        shift
        kill_runners
        exec bash "$PROVE" "$@"
        ;;
    *)
        echo "uso: p7-run.sh stop|inject|start [args]" >&2
        exit 2
        ;;
esac
