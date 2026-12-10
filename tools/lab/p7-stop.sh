#!/usr/bin/env bash
# ORION OS - P7: baja el guest del lab sin matarse a si mismo.
# (pkill -f 'p7-taskbar-prove.sh' desde un bash -lc que menciona ese texto mata
#  su propio shell: exit 15. Por eso el patron va bracketado y en un script.)
set -uo pipefail
pkill -f 'p7-taskbar-[p]rove' 2>/dev/null
pkill -f 'qemu-system-x86_64 .*[o]rion-os-test' 2>/dev/null
sleep 2
LEFT=$(pgrep -fc 'qemu-system-[x]86_64' 2>/dev/null || echo 0)
echo "QEMU_LEFT=$LEFT"
