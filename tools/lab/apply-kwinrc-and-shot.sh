#!/usr/bin/env bash
# Aplica el kwinrc del repo a una COPIA de laboratorio y captura el escritorio.
#
# Por qué existe: el cambio de [Compositing] Backend=Software sólo se puede
# verificar en el guest (KWin). Reconstruir la imagen cuesta ~13 min; parchear la
# copia de trabajo cuesta ~3 min y mide la misma hipótesis: si el fondo aparece
# con el renderer software, el problema era el scene graph GL de KWin.
#
# Reglas que respeta (todas aprendidas a golpes en este repo):
#   * monta con offset explícito y desmonta siempre, incluso en error;
#   * normaliza CRLF del kwinrc (un \r rompe el parser de KDE);
#   * refresca el sidecar sha DESPUÉS de modificar, o lab-boot-c aborta;
#   * no toca el artefacto de release (solo la copia de trabajo);
#
# Uso: bash tools/lab/apply-kwinrc-and-shot.sh
set -uo pipefail
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=${LAB:-/var/tmp/orion-lab}
RT=$LAB/runtime
IMG=${KWINRC_IMG:-$RT/orion-os-test.img}
OFFSET=${ORION_ROOT_OFFSET:-537919488}
MNT=$RT/kwinrc-patch
SRC=$REPO/desktop/compositor/kwin/kwinrc
say() { printf '%s KWINRC: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }

[ -f "$IMG" ] || { say "FALLA sin imagen $IMG"; exit 2; }
[ -f "$SRC" ] || { say "FALLA sin $SRC"; exit 2; }

say "== 1/2 parcheando /etc/xdg/kwinrc en la copia =="
mkdir -p "$MNT"
mountpoint -q "$MNT" && umount "$MNT"
if ! mount -o loop,rw,offset="$OFFSET" "$IMG" "$MNT" 2>/dev/null; then
    say "FALLA no se pudo montar (qemu vivo?)"
    # Defensivo: si quedo algo montado de una corrida anterior, se libera.
    umount "$MNT" 2>/dev/null || true
    exit 3
fi

# CRLF fuera: KDE lee claves INI y un \r deja "Enabled=true\r", que no aplica.
if ! tr -d '\r' <"$SRC" >"$MNT/etc/xdg/kwinrc"; then
    say "FALLA al escribir el kwinrc"
    umount "$MNT"
    exit 4
fi
# El publicador tiene que seguir habilitado en el kwinrc del usuario.
KPID=$(sed -n 's/.*"Id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' \
    "$REPO/desktop/shell/orion-shell/kwin/orion-windows/metadata.json" 2>/dev/null | head -1)
[ -n "${KPID:-}" ] || KPID=orion-windows
for u in home/orion root; do
    f="$MNT/$u/.config/kwinrc"
    [ -f "$f" ] || continue
    if grep -qa "^${KPID}Enabled=" "$f"; then
        sed -i "s/^${KPID}Enabled=.*/${KPID}Enabled=true/" "$f"
    else
        printf '\n[Plugins]\n%sEnabled=true\n' "$KPID" >>"$f"
    fi
done

echo "  Backend aplicado: $(grep -a '^Backend=' "$MNT/etc/xdg/kwinrc")"
umount "$MNT" || { say "FALLA umount"; exit 5; }
sync

# Sidecar: sin esto lab-boot-c aborta con "la copia no coincide con el sha".
sha=$(sha256sum "$IMG" | awk '{print $1}')
printf '%s  %s\n' "$sha" "$(basename "$IMG")" >"$IMG.sha256"
say "   sidecar actualizado: ${sha:0:16}"

say "== 2/2 captura del escritorio =="
bash "$REPO/tools/lab/desktop-shot.sh"
