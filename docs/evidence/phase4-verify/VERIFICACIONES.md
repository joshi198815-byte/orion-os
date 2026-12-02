# ORION OS — verificación de la sesión gráfica (5 preguntas)

Corrida verificada: 2026-12-01T22:38Z, QEMU `-device virtio-vga` (renderD128), imagen
`/var/tmp/orion-lab/runtime/orion-os-test.img`, `systemd.unit=orion-graphical.target`.
Sonda in-guest: `.jarvis/scripts/guest-probe.sh` → `/var/log/orion-probe.txt`
(orquestada por `.jarvis/scripts/probe-verify.sh`, servicio `orion-probe.service`).

Artefactos: `guest-probe.txt`, `serial-verify.log`, `frame-verify.ppm`,
`frame-verify2.ppm`, `frame-bands.txt`, `frame-bands2.txt`, `DESKTOP-VERIFY.png`.

---

## 1. ¿`orion-session@orion.service` está activo? — SÍ

`guest-probe.txt` (V1):

```
is_active=active rc=0
ActiveState=active
SubState=running
Result=success
NRestarts=0
ExecMainPID=557
ActiveEnterTimestamp=Tue 2026-12-01 22:38:13 UTC
CGroup: /system.slice/system-orion\x2dsession.slice/orion-session@orion.service
        ‣ 557 /bin/bash /usr/bin/orion-session
```

El proceso principal es el lanzador `orion-session`, no el compositor: la unidad sigue
"running" porque el shell se mantiene vivo dentro de la misma sesión (contrato de
`orion-session-shell`: nunca devuelve el control a consola).

## 2. ¿`orion-shell` corre como proceso? — SÍ

`guest-probe.txt` (V2):

```
628   557  orion  kwin_wayland    kwin_wayland --xwayland --no-lockscreen --exit-with-session=/usr/bin/orion-session-shell
640   628  orion  orion-session-s /bin/sh /usr/bin/orion-session-shell
645   640  orion  orion-shell     /usr/bin/orion-shell
orion_shell_pids=645
645 /usr/bin/orion-shell
```

Cadena real: `orion-session` → `kwin_wayland` → `orion-session-shell` → `orion-shell`.
El shell es cliente Wayland del compositor; su estado lo publica él mismo en
`/home/orion/.local/state/orion/shell-stderr.log`:

```
orion-shell:   win=0x639efe121bb0 tipo=1 visible=1 expuesta=1 geo=640x34+0+0 pantalla=Virtual-1 titulo=ORION Top Bar
orion-shell:   win=0x639efe161eb0 tipo=1 visible=1 expuesta=1 geo=640x72+0+0 pantalla=Virtual-1 titulo=ORION Dock
orion-shell:   win=0x639efe173d40 tipo=1 visible=0 expuesta=0 geo=640x480+0+0 titulo=ORION Overlay
orion layerv1: anchors=13 size=1024x34 resolved=13 exclusive=34
orion layerv1: anchors=14 size=1024x72 resolved=14 exclusive=72
```

## 3. ¿Qué proceso dibuja el panel superior? — `orion-shell` (ventana "ORION Top Bar")

Evidencia convergente:

1. `orion-shell` crea una `QQuickWindow` titulada **ORION Top Bar**, `visible=1`,
   `expuesta=1`, geometría `Anchox34+0+0`, y la registra como layer surface
   (`xdg_popup`/layer-shell del propio shell: `LayerShell.configure(topBarWindow,
   OrionLayerShell.TopPanel)` en `desktop/shell/orion-shell/Main.qml:141-156`).
2. Altura declarada: `Theme.topBarHeight = 34` (`desktop/shell/orion-shell/Theme.qml:36`).
3. Framebuffer: la banda `y=0..33` tiene contenido propio y la fila `33` es el divider
   (`#2d3447`); desde `y=34` empieza el fondo del escritorio (`#060f24`).
   `frame-bands2.txt`: `row=33 colors=13 ... row=34 colors=45`, `UNIQUE_COLORS_SAMPLED=457`.
4. Ningún otro cliente puede pintarlo: `plasmashell_bin=AUSENTE`,
   `startplasma_bin=AUSENTE`; el único proceso gráfico además de `orion-shell` es
   `kwin_wayland` (que solo compone) y `kglobalacceld` (autostart, sin superficies).

Captura: `DESKTOP-VERIFY.png` (640x480, `no_negras=3162/3168`).

## 4. ¿KDE Plasma arranca como escritorio por defecto? — NO

`guest-probe.txt` (V4):

```
default_target=graphical.target      (override por systemd.unit=orion-graphical.target)
ls: cannot access '/etc/systemd/system/display-manager.service': No such file or directory
wants_orion_graphical:
orion-probe.service
orion-session@orion.service
wayland_sessions:
orion.desktop
xsessions:
  (ninguna)
running_services: dbus, NetworkManager, orion-session@orion, serial-getty@ttyS0,
                  systemd-journald, systemd-logind, systemd-timesyncd, systemd-udevd, user@1000
```

- No hay display-manager (ni SDDM ni GDM): la sesión la arranca systemd.
- La única sesión Wayland ofertada es `orion.desktop`; `xsessions` está vacío → no
  existe entrada de sesión Plasma que alguien pueda elegir.
- KDE está presente **solo como piezas**: `kde_frameworks_pkgs=108` y `plasma_pkgs=5`
  (librerías/protocolos); `kwin_wayland` se usa como compositor, `plasmashell` y
  `startplasma-wayland` no están instalados.

## 5. ¿Qué falta para el shell propio sin romper el escritorio que ya funciona?

El shell propio **ya arranca y dibuja** (puntos 2 y 3). Lo que falta es que eso ocurra
en el hardware/modo correcto y que haya sesión de usuario completa:

1. **Render node (bloqueante real).** Con `-vga std` (bochs-drm) el guest no expone
   `/dev/dri/renderD128`; `desktop/session/orion-session:140-161` detecta la ausencia y
   fuerza `ORION_FORCE_VIRTUAL=1`, y termina en `kwin_wayland --virtual`
   (`orion-session:246`). Medido: framebuffer `#010101` con
   `UNIQUE_COLORS_SAMPLED=3` (`frame-bands2.txt`) → **pantalla negra aunque el shell
   corra**. Con `-device virtio-vga` (renderD128) kwin usa DRM y la pantalla se pinta
   (`kwin_wayland --xwayland`). Acción: que el perfil por defecto del laboratorio use la
   GPU con render node, o que el instalador exija uno.
2. **Modo de video.** El scanout queda en **640x480** (`frame-bands.txt: FB=640x480`);
   topbar y dock se adaptan pero el escritorio sale en miniatura. Falta fijar modo
   (p. ej. `video=1280x800` en el cmdline o un modo KMS por defecto).
3. **Login / greeter.** No hay `display-manager.service` ni greetd/sddm: hoy la sesión
   entra directa por `orion-graphical.target`. Para multiusuario hace falta un greeter que
   lance `orion.desktop` (la entrada ya existe en `/usr/share/wayland-sessions/`).
4. **Lockscreen.** La sesión corre con `--no-lockscreen` porque `kscreenlocker` no está
   instalado (`probe-lockscreen.txt`: `MISS` en los 3 binarios y en los servicios D-Bus).
   Sin locker no hay bloqueo de pantalla ni política de inactividad.
5. **Salida y apps desde el shell.** `orion-session-shell` define el contrato de logout
   (shell con estado 0 → cierra sesión), pero el shell no expone una superficie que lo
   dispare ni un lanzador de aplicaciones; solo pinta Top Bar/Dock/Overlay.

Ninguno de estos puntos modifica la cadena que hoy funciona (`orion-session` →
`kwin_wayland` → `orion-session-shell` → `orion-shell`): 1 y 2 son configuración de
arranque, 3 y 4 son paquetes añadidos, 5 es UI del propio shell.

---

Reproducir: `wsl -u root -e bash -lc "cd '/mnt/c/ORION OS' && ORION_GPU_ARGS='-device virtio-vga,id=gpu0' bash .jarvis/scripts/probe-verify.sh"`
