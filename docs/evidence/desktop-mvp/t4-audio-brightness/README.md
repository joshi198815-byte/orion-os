# T4 — controles de audio y brillo reales en el guest

Tarea T4 del backlog P0 (`docs/roadmap/ORION-AUTONOMOUS-MISSION.md` §5). Objetivo:
que el control rápido del shell mueva el volumen y el brillo REALES dentro de la
imagen de ORION OS, y dejar la evidencia de la corrida in-guest.

## Qué se cambió (repo)

| Archivo | Cambio |
| --- | --- |
| `platform/system-base/config/packages-graphical.txt` | `pipewire-bin`, `pipewire-pulse`, `wireplumber` (trae `wpctl`), `pulseaudio-utils` (trae `pactl`), `libspa-0.2-modules` (plugin `spa-0.2/alsa`) y `brightnessctl`. Sin el plugin de ALSA WirePlumber no publica sink y `wpctl get-volume` falla. |
| `platform/system-base/config/90-orion-backlight.rules` | Regla udev: nodo de backlight al grupo `video` con 0664 para que `brightnessctl set` funcione sin privilegios (en QEMU no hay nodo que la dispare). |
| `tools/build/build-base-image.sh` | `loginctl enable-linger orion` (`var/lib/systemd/linger/orion`), unidades de usuario de PipeWire en `etc/systemd/user/default.target.wants` e instalación de la regla udev. Sin linger no existe `/run/user/1000` y la pila no tiene bus ni socket. |
| `desktop/session/orion-session` | La sesión detecta `systemctl --user is-active pipewire.socket`; sólo si el user manager no la gestiona lanza `pipewire`, `wireplumber` y `pipewire-pulse`, y registra en `session.log` qué quedó activo. |
| `.jarvis/scripts/t4-guest-audio.sh` → `tools/testing/t4-guest-audio.sh` | Sonda in-guest: ejercita el mismo argv que `SystemStatus` (`wpctl set-volume @DEFAULT_AUDIO_SINK@ N%`, `wpctl set-mute … toggle`, `brightnessctl set N%`) y verifica con `wpctl get-volume` (copia versionada en `tools/testing/`). |
| `.jarvis/scripts/t4-probe-verify.sh` → `tools/testing/t4-probe-verify.sh` | Stagea sesión + sonda en la copia de trabajo de la imagen, arranca QEMU con HDA (`-audiodev none`) y extrae el informe. |
| `.jarvis/scripts/t4-chain3.sh` → `tools/testing/t4-chain3.sh` | Cadena completa: rootfs → imagen con log fresco → verificación del contenido dentro de la imagen (`debugfs`/`blkid`) → `boot-prepare` → sonda. |

## Cómo se ejercita el control (mismo camino que el shell)

`desktop/shell/orion-shell/src/systemstatus.cpp`:

- lectura de volumen: `wpctl get-volume @DEFAULT_AUDIO_SINK@`, parsea el segundo
  campo como fracción y busca `MUTED` (líneas 143-162);
- lectura alternativa: `pactl get-sink-volume|get-sink-mute @DEFAULT_SINK@`
  (líneas 163-187);
- escritura: `wpctl set-volume` / `wpctl set-mute` si existe `wpctl`, si no
  `pactl set-sink-volume|set-sink-mute` (líneas 261-300);
- brillo: `brightnessctl set <n>%` (líneas 316-327).

La sonda usa exactamente esos argv bajo el usuario de la sesión (`orion`) con el
`XDG_RUNTIME_DIR` y el bus de sesión reales.

## Evidencia de esta corrida

- `guest-t4.txt` — informe completo generado dentro del guest (`/var/log/orion-t4.txt`).
- `serial-t4.log` — consola serie de la corrida (marcas de arranque y de sesión).

Veredicto y detalle: ver el bloque `### 7. veredicto` de `guest-t4.txt`.
