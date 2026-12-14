# Escritorio de ORION OS en Plasma — evidencia del run 49415299852

Fecha: 2026-12-14 · Run: https://github.com/joshi198815-byte/orion-os/actions/runs/49415299852
(job `iso-y-escritorio`, `conclusion=success`)

## Que se ve en la captura

`escritorio-1280x800-2026-12-14.png` (1280x800) es el escritorio real del live, armado
**dentro de Plasma** (no hay shell QML aparte; `desktop/shell/orion-shell` quedo archivado
en el tag `legacy-pre-rebuild`):

- **barra superior**: «Espacios de Trabajo» a la izquierda (plasmoid propio
  `org.orion.espacios`), reloj centrado y bandeja de sistema a la derecha;
- **dock inferior flotante** con los lanzadores (menu ORION, archivos, Firefox, terminal,
  ajustes);
- **panel derecho del asistente**: «¡Hola! ¿En qué puedo ayudarte?» + «Abrir asistente»;
- wallpaper `escritorio-futurista-orion-os-espacial.png`.

Esto ya no es Plasma de fabrica: es la configuracion del perfil
(`etc/skel/.config/plasma-org.kde.plasma.desktop-appletsrc`, identica en `root/`) mas dos
plasmoids propios.

## Como se arma

| Pieza | Archivo | Que aporta |
|---|---|---|
| Plasmoid propio | `usr/share/plasma/plasmoids/org.orion.espacios/` (`metadata.json` + `contents/ui/main.qml`) | etiqueta «Espacios de Trabajo» + un chip por escritorio virtual (`workspace.desktops`); defensivo si `workspace` no existe |
| Plasmoid propio | `usr/share/plasma/plasmoids/org.orion.asistente/` | tarjeta del asistente (panel derecho) |
| Barra superior | appletsrc `[Containments][3]` · `AppletOrder=4;5;16;23;6` | 4=espacios, 5=spacer, 16=reloj (`showDate=true`), 23=spacer, 6=bandeja |
| Dock flotante | appletsrc `[Containments][17]` · `floating=true`, `thickness=64` | separado del borde, con kickoff + icontasks y su lista de lanzadores |
| Sesion | `usr/local/bin/orion-live-setup` → `~/.bash_profile` | `exec startplasma-wayland` (sin `dbus-run-session`) |

## Veredicto medido (en `verificar-run-49415299852.log`)

```
ACELERACION=kvm
INTENTO=1 ... DIM=640x480  COLORES=248  COBERTURA=62.62% MOTIVO=resolucion_baja
INTENTO=2 ... DIM=1280x800 COLORES=6    COBERTURA=5.33%  MOTIVO=pocos_colores
INTENTO=3 ... DIM=1280x800 COLORES=5    COBERTURA=5.96%  MOTIVO=pocos_colores
INTENTO=4 ... DIM=1280x800 COLORES=221  COBERTURA=0.70%  MOTIVO=sin_cobertura (es el splash)
INTENTO=5 ... DIM=1280x800 COLORES=2198 COBERTURA=100.00% VEREDICTO=IMAGEN_CON_CONTENIDO
ESCRITORIO=OK intento=5 evidencia=evidencia/escritorio.png
```

El medidor (`tools/ci/medir-captura.py`) exige resolucion >=1024x700, >24 colores y
COBERTURA >=20% de pixeles no negros; por eso los intentos 1 a 4 (menu de syslinux,
consola, splash) quedan rechazados y el OK del intento 5 vale.

## Cadena de causas que habia que resolver antes (todas medidas)

1. Autologin a `root` con `/usr/bin/zsh` sin zsh -> `pam_shells` rechaza -> greeter X11.
2. `KWIN_COMPOSE=Q` + `QT_QPA_PLATFORM=xcb` -> `kwin_wayland` 6.8 segfault.
3. `/etc/environment` forzaba render por software global (MoonOS no define ninguno).
4. sddm autologueaba pero ademas levantaba su greeter X11 (`sddm-helper exited with 127`)
   -> `kwin_wayland: Applying output configuration failed: EACCESS` y
   `drmModeListLessees()`. Fix: live **sin display manager**.
5. `systemd-getty-generator` no crea `getty@tty1` si hay un display manager habilitado
   -> `systemctl start --no-block getty@tty1.service` en `orion-live-setup`.
6. `dbus-run-session -- startplasma-wayland` creaba un bus privado que dejaba de lado al
   gestor de usuario: `Activated service 'org.freedesktop.systemd1' failed: exited with
   status 1` y la sesion se caia a consola. Fix: `exec startplasma-wayland` a secas.

## Falsos positivos corregidos en el camino

- «mas de 12 colores» aprobaba el menu de arranque (640x480) -> se exige resolucion.
- El splash de Plasma tiene 220 colores y 0.70% dibujado -> se exige COBERTURA >=20%.
- Dos relojes en la barra (el appletsrc ya traia `digitalclock` 16 y se agrego un 22)
  -> hoy hay uno solo, con fecha.

## Tests de contrato

`tests/test_escritorio_layout.py` (17 casos) fija el registro, no la presencia de archivos:
que applet va en cada panel y con que plugin, que hay un solo reloj, que el dock es
flotante, que el orden centra el reloj, que el plasmoid `org.orion.espacios` es un
KPackage `Plasma/Applet` valido y que no rompe si no hay escritorios virtuales.

Reproducir: `gh workflow run iso-vm-test.yml` en `joshi198815-byte/orion-os`.
