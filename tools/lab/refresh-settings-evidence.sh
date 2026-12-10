#!/usr/bin/env bash
# ORION OS - regenera la evidencia in-guest del panel de Configuracion con el
# binario actual. La evidencia versionada (settings/in-guest) se colecto el
# 2026-12-09T22:04Z, ANTES de 6fcb2d4 (2026-12-10T08:08Z), que cambio lo que el
# panel muestra; la imagen build/out del 2026-12-10 08:28 si incluye ese commit,
# asi que esta corrida es la que vale.
#
# Hace lo que falta cuando /var/tmp/orion-lab se limpio (memoria: higiene de
# disco): re-stagea la imagen del lab y encadena sonda + captura + recoleccion.
set -uo pipefail

REPO="/mnt/c/ORION OS"
RT=/var/tmp/orion-lab/runtime
IMG="$RT/orion-os-test.img"
LOG=/var/tmp/orion-lab/logs
mkdir -p "$RT" "$LOG"

say() { printf 'SETTINGS-REFRESH: %s\n' "$*"; }

# La imagen del lab tiene que ser la GRAFICA. build/out/*.img es solo
# system-base: trae orion-session@.service pero no kwin_wayland, ni
# orion-shell, ni pam_systemd.so, asi que el guest nunca abre sesion y la
# corrida termina en VERDICT=NO_SESSION gastando ~4 min de QEMU (medido:
# serial-c.log del 2026-12-10T17:03Z, user@1000.service FAILED por falta de
# /etc/pam.d/systemd-user). La imagen con escritorio es build/out-graphical.
pick_source() {
  local cand
  for cand in "${ORION_SRC_IMG:-}" \
              "$REPO/build/out-graphical/orion-os-0.1.0-amd64.img" \
              "$REPO/build/out/orion-os-0.1.0-amd64.img"; do
    [ -n "$cand" ] && [ -f "$cand" ] && { printf '%s\n' "$cand"; return 0; }
  done
  return 1
}

# Verifica, sin arrancar QEMU, que la imagen puede abrir sesion grafica.
preflight_image() {
  local img="$1" off mnt rc=0 f
  off=$(sgdisk -i 2 "$img" 2>/dev/null | awk '/First sector/ {print $3}')
  [ -n "${off:-}" ] || { say "preflight FAIL: sin particion 2 en $img"; return 1; }
  mnt=$(mktemp -d) || return 1
  if ! mount -o ro,loop,offset=$((off * 512)) "$img" "$mnt" 2>/dev/null; then
    rmdir "$mnt" 2>/dev/null
    say "preflight FAIL: no se pudo montar ORIONROOT de $img"
    return 1
  fi
  # Ojo con las rutas: systemd 256+/Ubuntu 26.04 instala los PAM de los
  # servicios en el directorio vendor /usr/lib/pam.d, no en /etc/pam.d, y
  # pam_systemd se engancha en common-session (session optional pam_systemd.so)
  # mas que como archivo propio.
  for f in /usr/bin/kwin_wayland /usr/bin/orion-shell \
           /usr/lib/x86_64-linux-gnu/security/pam_systemd.so; do
    if [ -e "$mnt$f" ]; then say "preflight OK   $f"; else say "preflight FALTA $f"; rc=1; fi
  done
  if [ -e "$mnt/etc/pam.d/systemd-user" ] || [ -e "$mnt/usr/lib/pam.d/systemd-user" ]; then
    say "preflight OK   pam.d/systemd-user"
  else
    say "preflight FALTA pam.d/systemd-user"
    rc=1
  fi
  if grep -q pam_systemd "$mnt/etc/pam.d/common-session" 2>/dev/null; then
    say "preflight OK   common-session -> pam_systemd"
  else
    say "preflight FALTA pam_systemd en common-session"
    rc=1
  fi
  if [ -e "$mnt/etc/pam.d/orion-session" ] || [ -e "$mnt/usr/lib/pam.d/orion-session" ]; then
    say "preflight OK   pam.d/orion-session"
  else
    say "preflight FALTA pam.d/orion-session (orion-session@.service usa PAMName=orion-session)"
    rc=1
  fi
  umount "$mnt" && rmdir "$mnt"
  return "$rc"
}

say "== 0. preflight de la imagen =="
SRC=$(pick_source) || { say "FAIL: no hay imagen candidata (build/out-graphical ni build/out)"; exit 1; }
say "origen=$SRC"

say "== 1. imagen base =="
[ -f "$SRC" ] || { say "FAIL: falta $SRC"; exit 1; }
if [ ! -f "$IMG" ] || [ "$(stat -c %s "$IMG")" != "$(stat -c %s "$SRC")" ]; then
  say "copiando $(stat -c %s "$SRC") bytes a $IMG"
  rm -f "$IMG"
  cp --reflink=auto "$SRC" "$IMG" || cp "$SRC" "$IMG" || { say "FAIL: cp"; exit 1; }
fi
stat -c 'IMG=%n SZ=%s' "$IMG" || exit 1

# El preflight corre sobre la COPIA del lab: /mnt/c es drvfs y no admite
# loop-mount, asi que validar el origen fallaria siempre.
say "== 1b. preflight de la copia =="
preflight_image "$IMG" || { say "FAIL: la imagen no trae la pila grafica; no se arranca QEMU"; exit 1; }
if [ "${1:-}" = "--preflight-only" ]; then
  say "PREFLIGHT_ONLY=OK"
  exit 0
fi

say "== 2. sonda in-guest (inject + boot QEMU + captura + colecta) =="
SET_IMG="$IMG" bash "$REPO/tools/lab/settings-evidence.sh" 2>&1 | tee "$LOG/settings-refresh.log" | grep -a -E 'SETTINGS|VERDICT|SETTINGS_RUN|SETTINGS_COLLECT|FAIL' || true

grep -a -q 'SETTINGS_COLLECT=OK' "$LOG/settings-refresh.log" && {
  say "RESULTADO=OK"
  exit 0
}
say "RESULTADO=FAIL (ver $LOG/settings-refresh.log)"
exit 1
