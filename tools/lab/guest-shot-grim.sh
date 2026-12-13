#!/usr/bin/env bash
# Captura el ESCRITORIO dentro del guest con grim (Wayland nativo) y lo deja en disco.
#
# Por qué no screendump: con KWin haciendo scanout por DRM, el framebuffer del
# virtio-vga emulado queda NEGRO (medido 2026-12-13: `lum=0.0 color=0.0
# bordes=0.0`) aunque el shell reporte `expuesta=1` y el wallpaper `status=1`.
# `grim` habla con el compositor y devuelve lo que realmente se compone.
#
# Corre DENTRO del guest, como el usuario de la sesión. Escribe:
#   /var/log/orion/escritorio.grim.png   (la captura)
#   /var/log/orion/escritorio.grim.txt   (dimensiones y salida de grim)
set -uo pipefail
U=${ORION_USER:-orion}
RT=${XDG_RUNTIME_DIR:-/run/user/1000}
OUT=/var/log/orion/escritorio.grim.png
LOG=/var/log/orion/escritorio.grim.txt
mkdir -p /var/log/orion
: >"$LOG"

log() { printf '%s\n' "$*" | tee -a "$LOG" >/dev/ttyS0 2>/dev/null || printf '%s\n' "$*" >>"$LOG"; }

# Esperar la sesión Wayland (hasta 150 s).
for _ in $(seq 1 50); do
    [ -S "$RT/wayland-0" ] && break
    sleep 3
done
if [ ! -S "$RT/wayland-0" ]; then
    log "SHOT_RESULTADO=FALLA sin $RT/wayland-0"
    exit 1
fi
log "wayland=OK socket=$RT/wayland-0"

# Esperar a que haya un PNG con contenido: la primera captura puede salir antes
# de que el compositor pinte el fondo (se midió que el Desktop se expone tarde).
for i in $(seq 1 20); do
    # Ruta absoluta: `runuser` resetea el PATH y `grim` a secas falla con
    # "env: 'grim': No such file or directory" (medido 2026-12-13, 15 intentos).
    runuser -u "$U" -- env XDG_RUNTIME_DIR="$RT" WAYLAND_DISPLAY=wayland-0 \
        /usr/bin/grim "$OUT" >>"$LOG" 2>&1 || { log "grim intento $i fallo"; sleep 4; continue; }
    if [ -s "$OUT" ]; then
        # Tamaño como proxy de contenido: un frame vacío pesa pocos KB.
        SZ=$(stat -c %s "$OUT")
        log "intento $i: $SZ B"
        # Con degradado y UI el PNG supera 60 KB; negro plano ronda 3-6 KB.
        if [ "$SZ" -gt 60000 ]; then
            log "SHOT_RESULTADO=OK bytes=$SZ"
            exit 0
        fi
    fi
    sleep 5
done

log "SHOT_RESULTADO=FALLA sin frame con contenido (ultimo $(stat -c %s "$OUT" 2>/dev/null || echo 0) B)"
exit 1
