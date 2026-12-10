#!/usr/bin/env bash
# ORION OS - P7: mide TODOS los frames p7 de la corrida en curso y deja el mas
# reciente como PNG en la evidencia. Sirve para inspeccionar sin cortar el guest.
set -uo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
SHOTS=${1:-/var/tmp/orion-lab/shots}
EVD=$REPO/docs/evidence/desktop-mvp/p7-taskbar
mkdir -p "$EVD"
LAST=""
for f in "$SHOTS"/p7-*.ppm; do
  [ -s "$f" ] || continue
  OUT=$(python3 "$REPO/tools/lab/taskbar-activity.py" "$f" 2>/dev/null)
  CH=$(printf '%s\n' "$OUT" | awk -F= '/^TASKBAR_CHIPS=/{print $2}')
  W=$(printf '%s\n' "$OUT" | awk -F= '/^FRAME=/{print $2}')
  printf 'SCAN frame=%s size=%s chips=%s\n' "$(basename "$f")" "${W:-?}" "${CH:-?}"
  LAST=$f
  if [ "${CH:-0}" -ge 1 ]; then
    cp -f "$f" "$EVD/frame-chips.ppm"
    python3 "$REPO/tools/lab/ppm2png.py" "$f" "$EVD/frame-chips.png" >/dev/null 2>&1 && \
      echo "CHIPS_FOUND=$f"
  fi
done
if [ -n "$LAST" ]; then
  python3 "$REPO/tools/lab/ppm2png.py" "$LAST" "$EVD/scan-last.png" >/dev/null 2>&1
  echo "LAST_FRAME=$LAST"
  echo "PNG=$EVD/scan-last.png"
fi
