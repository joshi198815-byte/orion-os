# Escritorio real de ORION OS — evidencia verificada en CI

Fecha: 2026-12-14 · Run: https://github.com/joshi198815-byte/orion-os/actions/runs/49400738947

## Que se ve en la captura

`escritorio-1280x800-2026-12-14.png` (1280x800) es el escritorio real del live:

- wallpaper de ORION OS;
- dock inferior con lanzadores (menú ORION, archivos, Firefox, terminal, ajustes);
- panel superior con bandeja y reloj (9:59 P.M. 14/12/26);
- tarjeta del asistente ORION: «¡Hola! ¿En qué puedo ayudarte?» + «Abrir asistente».

## Como se obtuvo (no es un mockup)

Job `iso-y-escritorio` de `.github/workflows/iso-vm-test.yml`, sobre el runner de GitHub
con `/dev/kvm`:

1. `orion-profile/build.sh` dentro de `archlinux:latest` → ISO nueva.
2. `tools/ci/verificar-escritorio.py` arranca la ISO en QEMU
   (`-enable-kvm -cpu host -m 4096 -smp 4 -device virtio-vga -display none`, QMP por
   socket unix) y pide `screendump` cada 12 s, con UNA conexión QMP persistente.
3. `tools/ci/medir-captura.py` decide si el frame es escritorio:
   resolución ≥1024x700, >24 colores y COBERTURA ≥20% de píxeles no negros.

Veredicto de esa corrida (en `verificar-run-49400738947.log`):

```
ACELERACION=kvm
INTENTO=1 ... DIM=640x480 COLORES=248 COBERTURA=62.62% MOTIVO=resolucion_baja
INTENTO=2 ... DIM=1280x800 COLORES=4  COBERTURA=2.01%  MOTIVO=pocos_colores
INTENTO=3 ... DIM=1280x800 COLORES=6  COBERTURA=5.62%  MOTIVO=pocos_colores
INTENTO=4 ... DIM=1280x800 COLORES=5  COBERTURA=5.96%  MOTIVO=pocos_colores
INTENTO=5 ... DIM=1280x800 COLORES=11 COBERTURA=0.01%  MOTIVO=pocos_colores
INTENTO=6 ... DIM=1280x800 COLORES=2143 COBERTURA=100.00% VEREDICTO=IMAGEN_CON_CONTENIDO
ESCRITORIO=OK intento=6 evidencia=evidencia/escritorio.png
```

Los intentos 1 a 5 son las pantallas intermedias (menú de syslinux, consola de arranque,
arranque de la sesión): el medidor las rechaza y por eso el OK del intento 6 vale.

## Por que antes no se veia (cadena de causas, todas medidas)

1. Autologin a `root` con `/usr/bin/zsh` sin `zsh` instalado → `pam_shells` lo rechaza →
   sddm cae a su greeter X11.
2. `KWIN_COMPOSE=Q` + `QT_QPA_PLATFORM=xcb` en `/etc/environment` → `kwin_wayland` 6.8
   segfault (Plasma 6.8 es Wayland-only).
3. `/etc/environment` forzaba render por software **global** (MoonOS no define ninguno).
4. Con el autologin ya arreglado, sddm seguia levantando su greeter X11 y moría con
   `sddm-helper exited with 127`, dejando el seat roto:
   `kwin_wayland: Applying output configuration failed: EACCESS`,
   `drmModeListLessees() failed: Permiso denegado`. Fix: live **sin display manager**.
5. `systemd-getty-generator` no crea `getty@tty1` si hay un display manager habilitado
   (medido: `enabled` pero `inactive (dead)`, `journalctl -u getty@tty1` sin entradas).
   Fix: `systemctl start --no-block getty@tty1.service` en `orion-live-setup`.

## Falsos positivos que se corrigieron en el camino

- «más de 12 colores» aprobaba el **menú de arranque** (640x480) → se exige resolución.
- El **splash** de Plasma tiene 220 colores y 0.71% de pantalla dibujada → se exige
  COBERTURA ≥20%.
- El primer `ESCRITORIO=OK` (run 49396205294) era el splash: por eso existe la cobertura.

Reproducir: `gh workflow run iso-vm-test.yml` en `joshi198815-byte/orion-os`.
