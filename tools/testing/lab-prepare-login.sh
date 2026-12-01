#!/usr/bin/env bash
# ORION OS - Fase 4 / Escenario C: prepara una COPIA DEDICADA de laboratorio
# (orion-os-login.img) a partir de la copia pristina verificada, para poder
# entrar por consola serie y diagnosticar la sesion grafica.
# NO toca la copia pristina ni la imagen original.
set -uo pipefail

LAB=/var/tmp/orion-lab
RT=$LAB/runtime
LOGS=$LAB/logs
PRIS="/mnt/c/ORION OS/build/out-graphical/orion-os-0.1.0-amd64.img"
LAB2=$RT/orion-os-login.img
ROOT_OFF=537919488
EXPECT=7b4a01d1d998676fa797bcfd5eb88cc63b47ed3ac9d8f9d1155fd9e5dab6d2f3
MNT=$RT/root-rw
PLOG=$LOGS/prepare-login.log

mkdir -p "$MNT" "$LOGS"
exec > >(tee -a "$PLOG") 2>&1
echo "== preparacion de copia de login $(date -Is) =="

[ -f "$PRIS" ] || { echo "FATAL: falta la imagen original"; exit 2; }
P=$(sha256sum "$PRIS" | awk '{print $1}')
[ "$P" = "$EXPECT" ] || { echo "FATAL: la imagen original no coincide ($P)"; exit 3; }
echo "OK: imagen original intacta ($P)"

rm -f "$LAB2"
echo "creando copia dedicada $LAB2 desde el original"
cp --sparse=always "$PRIS" "$LAB2" || { echo "FATAL: cp"; exit 4; }
L2=$(sha256sum "$LAB2" | awk '{print $1}')
[ "$L2" = "$EXPECT" ] || { echo "FATAL: la copia dedicada no coincide ($L2)"; exit 4; }
echo "OK: copia dedicada identica al original"
echo "sha256 de la copia de login: $(sha256sum "$LAB2" | awk '{print $1}')"

mountpoint -q "$MNT" && umount "$MNT"
mount -o rw,loop,offset=$ROOT_OFF "$LAB2" "$MNT" || { echo "FATAL: mount rw de la copia de login"; exit 5; }

cleanup() { sync; umount "$MNT" 2>/dev/null; }
trap cleanup EXIT

# 1) contrasena conocida para root y orion (solo en esta copia de laboratorio)
HASH=$(openssl passwd -6 'orion')
echo "hash generado: ${HASH:0:12}..."
for u in root orion; do
  if grep -q "^$u:" "$MNT/etc/shadow"; then
    python3 - "$MNT" "$u" "$HASH" <<'PY'
import sys, pathlib
mnt, user, h = sys.argv[1], sys.argv[2], sys.argv[3]
p = pathlib.Path(mnt, "etc/shadow")
out = []
for line in p.read_text().splitlines():
    f = line.split(":")
    if f[0] == user:
        f[1] = h
        line = ":".join(f)
    out.append(line)
p.write_text("\n".join(out) + "\n")
print(f"  contrasena fijada para {user}")
PY
  fi
done

# 2) PAM para la sesion grafica (la unidad usa PAMName=orion-session)
cat >"$MNT/etc/pam.d/orion-session" <<'PAM'
# ORION OS - laboratorio Escenario C: sesion grafica lanzada por systemd.
# Sin auth interactiva: la unidad la arranca systemd, no un login.
@include common-session
PAM
echo "creado /etc/pam.d/orion-session"

# 3) evidencias de configuracion
echo "-- pam.d/orion-session --"; cat "$MNT/etc/pam.d/orion-session"
echo "-- default.target --"; readlink -f "$MNT/etc/systemd/system/default.target" 2>/dev/null || echo "(no es symlink)"
echo "-- display-manager.service --"; ls -l "$MNT/etc/systemd/system/display-manager.service" 2>/dev/null || echo "(no existe)"
echo "-- modulos drm disponibles --"; ls -1 "$MNT/usr/lib/modules/"*/kernel/drivers/gpu/drm/virtio/ 2>/dev/null || echo "(virtio_gpu no como modulo; puede ser builtin)"

echo "== fin preparacion =="
