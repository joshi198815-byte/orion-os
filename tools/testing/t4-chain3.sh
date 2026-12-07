#!/usr/bin/env bash
# T4 — corrida 2: instala la regla udev de backlight en el rootfs del lab,
# reempaqueta la imagen, verifica su contenido y repite la sonda in-guest.
set -uo pipefail
# Copia versionada de la cadena usada en la corrida 2026-12-07. Se autoubica
# (tools/testing/../../ = raiz del repo); ORION_REPO permite forzar otra.
# Requiere los helpers locales .jarvis/scripts/build-phase3-image.sh y
# .jarvis/scripts/boot-prepare.sh (envoltorios del pipeline, no versionados).
REPO="${ORION_REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"
RFS=/var/tmp/orion-lab/rootfs
LOGS=/var/tmp/orion-lab/logs
EV="$REPO/docs/evidence/desktop-mvp/t4-audio-brightness"
OUT="$REPO/build/out-graphical/orion-os-0.1.0-amd64.img"
ILOG="$REPO/build/logs/image-graphical.log"
OFF=537919488
say() { printf '%s t4-chain3: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }

say "== 0. regla udev en el rootfs del lab =="
install -d -m 0755 "$RFS/etc/udev/rules.d"
install -m 0644 "$REPO/platform/system-base/config/90-orion-backlight.rules" \
    "$RFS/etc/udev/rules.d/90-orion-backlight.rules"
say "OK   $(wc -l < "$RFS/etc/udev/rules.d/90-orion-backlight.rules") lineas en $RFS"

say "== 1. archivar evidencia de la corrida 1 (audio OK) =="
mkdir -p "$EV"
[ -f "$EV/guest-t4.txt" ] && cp -f "$EV/guest-t4.txt" "$EV/guest-t4-audio-ok.txt" && say "archivada guest-t4-audio-ok.txt"

say "== 2. imagen (log fresco) =="
mv -f "$ILOG" "$ILOG.prev" 2>/dev/null
START=$(date +%s)
nohup bash "$REPO/.jarvis/scripts/build-phase3-image.sh" >"$LOGS/t4-chain3-image.out" 2>&1 &
BPID=$!
say "build pid=$BPID"
ok=0
for i in $(seq 1 90); do
  sleep 10
  if grep -qa 'BUILD_DONE_OK' "$ILOG" 2>/dev/null; then ok=1; say "BUILD_DONE_OK a los $((i*10))s"; break; fi
  if ! kill -0 "$BPID" 2>/dev/null && ! pgrep -f 'phase-run.sh image-graphical' >/dev/null; then
     say "build termino sin BUILD_DONE_OK"; break
  fi
done
[ "$ok" = 1 ] || { say "IMAGE=FAIL"; tail -25 "$ILOG" 2>/dev/null; echo "T4_CHAIN3=IMAGE_FAIL"; exit 3; }
IMG_MT=$(stat -c %Y "$OUT")
[ "$IMG_MT" -ge "$START" ] || { say "MISS imagen no se refresco"; echo "T4_CHAIN3=IMAGE_STALE"; exit 4; }
say "sha=$(sha256sum "$OUT" | cut -c1-16)"

say "== 3. contenido dentro de la imagen =="
fail=0
for p in /etc/udev/rules.d/90-orion-backlight.rules /var/lib/systemd/linger/orion \
         /usr/lib/systemd/system/orion-session@.service /usr/bin/wpctl /usr/bin/brightnessctl; do
  if debugfs -R "stat $p" "$OUT?offset=$OFF" 2>/dev/null | grep -qa 'Inode:'; then
    say "IMG OK   $p"; else say "IMG MISS $p"; fail=1; fi
done
debugfs -R "cat /etc/udev/rules.d/90-orion-backlight.rules" "$OUT?offset=$OFF" 2>/dev/null | grep -a 'SUBSYSTEM==' | sed 's/^/  rule /'
[ "$fail" = 0 ] || { echo "T4_CHAIN3=IMAGE_CONTENT_FAIL"; exit 5; }

say "== 4. boot-prepare =="
bash "$REPO/.jarvis/scripts/boot-prepare.sh" 2>&1 | grep -aE 'BOOT_(SRC_SHA|DEST_SHA|DEST_MATCH|RESULT)' | sed 's/^/  /'

say "== 5. corrida in-guest (sonda T4, corrida 2) =="
bash "$REPO/tools/testing/t4-probe-verify.sh" 2>&1 | sed 's/^/  /'
echo "T4_CHAIN3=DONE"
