# Cómo resuelve MoonOS el arranque gráfico (y qué adoptar en ORION OS)

Fuente: `github.com/Himplacencio/mi-p-gina` rama `main`, carpeta `moonos/` (árbol leído vía API de
GitHub; archivos descargados a `.jarvis/tmp/moonos/`). Fecha: 2026-12-14.

## TL;DR

MoonOS **no pelea** contra la pantalla negra: consigue que **nunca se ejecute el greeter**. El live
autologuea a un **usuario normal** (`liveuser`, shell `/bin/bash`), así que SDDM no levanta Xorg ni
KWin-como-greeter; el primer compositor que abre `/dev/dri` es el de la sesión `plasma`. Todo lo
demás (Wayland, llvmpipe, `DisplayServer=x11` por defecto de Arch) es stock.

## Evidencia (archivos y líneas)

| Pieza | Archivo en el repo de MoonOS | Qué hace |
|---|---|---|
| Autologin a usuario normal | `moonos/profile/airootfs/usr/local/bin/moonos-live-setup` | crea `liveuser` con `-s /bin/bash`, `passwd -d`, sudo NOPASSWD, y escribe `/etc/sddm.conf.d/90-live-autologin.conf` con `User=liveuser` / `Session=plasma` |
| Orden de arranque | `.../etc/systemd/system/moonos-live-setup.service` | `ConditionKernelCommandLine=archisobasedir`, `Before=display-manager.service systemd-user-sessions.service`, `WantedBy=multi-user.target` |
| SDDM | `.../etc/sddm.conf.d/10-moonos.conf` | **solo** `[Theme] Current=moonos`. No toca `DisplayServer`, ni `[X11]`, ni greeter |
| Sin `/etc/environment` | (no existe en el perfil) | no hay `LIBGL_ALWAYS_SOFTWARE`, `GALLIUM_DRIVER`, `QT_QUICK_BACKEND`, `MESA_GL_*` globales |
| Workaround por VM | `.../etc/xdg/plasma-workspace/env/moonos-vm.sh` | si `systemd-detect-virt` es `oracle|vmware` → `KWIN_DRM_NO_AMS=1` + `KWIN_FORCE_SW_CURSOR=1`. En QEMU **no aplica** |
| Paquetes | `moonos/profile/packages.x86_64` | `plasma-desktop`, `sddm`, `mesa`, `xdg-desktop-portal-kde`, `powerdevil`, `kscreen`, `kwallet-pam`. **No lista** `xorg-server`/`xf86-video-vesa` (entran igual: `sddm` depende de `xorg-server`) |
| Test en QEMU | `.github/scripts/moonos-vm-test.py` + `.github/workflows/moonos-instalacion.yml` | `-device virtio-vga -enable-kvm -cpu host -smp 4 -m 4096 -display none -serial unix:… -monitor unix:…`; login `liveuser` por consola serie; verifica `loginctl`, `pgrep kwin_wayland`, `pgrep plasmashell`, `systemctl --failed`, y capturas por `screendump` |
| Extras live | `.../etc/systemd/system/ldconfig.service.d/moonos-live.conf`, `.../usr/lib/systemd/user-environment-generators/60-moonos-demo-lento` | `ConditionKernelCommandLine=!archisobasedir` ahorra ~20 s de `ldconfig` en live; el generador solo enciende animaciones con `moonos.demo=lento` |

## Medido en el guest de ORION (misma pila: sddm 0.21.0-7, plasma-desktop 6.8.4-1)

- `/usr/lib/sddm/sddm.conf.d/default.conf:15` → **`DisplayServer=x11` es el default de Arch**. MoonOS
  lo hereda tal cual: no es "un fix", es lo que hay si no lo tocás.
- `pacman -Qi sddm` → `Depends On: … xorg-server xorg-xauth`. MoonOS tiene Xorg en la ISO aunque no
  lo liste; lo que no tiene es **un greeter ejecutándose**.
- `/usr/share/xsessions` no existe (Plasma 6.8 es Wayland-only): la sesión `plasma` es Wayland con
  `xorg-xwayland`, no X11.

## Por qué ORION se peleaba con esto

1. `[Autologin] User=root` + `/etc/passwd` de archiso con `/usr/bin/zsh` y `zsh` fuera de
   `packages.x86_64` → `pam_shells` rechaza (`User has an invalid shell`) → SDDM **cae al greeter
   X11** → Xorg toma el DRM master → `kwin_wayland` de la sesión muere con
   `Atomic commit failed: EACCES` y plasmashell reporta `There are no outputs - creating placeholder
   screen`. Es una cadena, no tres bugs.
2. `/etc/environment` de ORION fuerza render por software *global* (`LIBGL_ALWAYS_SOFTWARE=1`,
   `GALLIUM_DRIVER=llvmpipe`, `QT_QUICK_BACKEND=software`, `MESA_GL_VERSION_OVERRIDE=4.5`,
   `KWIN_DRM_USE_MODIFIERS=0`). MoonOS no fuerza nada: en QEMU Mesa ya elige llvmpipe, y el único
   workaround de DRM va por sesión (`plasma-workspace/env`) y solo en VirtualBox/VMware.

## Plan concreto para ORION OS

1. **`orion-live-setup` + unit** (copia del contrato de MoonOS):
   `orion-profile/airootfs/usr/local/bin/orion-live-setup`,
   `orion-profile/airootfs/etc/systemd/system/orion-live-setup.service`
   (`ConditionKernelCommandLine=archisobasedir`, `Before=display-manager.service`, `WantedBy=multi-user.target`,
   symlink en `multi-user.target.wants/`).
   Crea usuario live con `-s /bin/bash`, sin contraseña, sudo NOPASSWD; `mkdir -p
   /home/<user>/.local/share/sddm` (la deuda detectada en el chat); escribe
   `/etc/sddm.conf.d/90-live-autologin.conf` (`User=<user>`, `Session=plasma`, `Relogin=false`).
   `etc/sddm.conf.d/orion.conf` deja de tener `[Autologin] User=root`.
2. **`/etc/environment` mínimo**: quitar los overrides globales de Mesa/Qt (MoonOS vive sin
   ninguno). Si se quiere el workaround de DRM, va en
   `orion-profile/airootfs/etc/xdg/plasma-workspace/env/orion-vm.sh` con `systemd-detect-virt` →
   `KWIN_DRM_NO_AMS=1` + `KWIN_FORCE_SW_CURSOR=1`.
3. Mantener `zsh` en `packages.x86_64` (ya está) como red, y el timeout de `pacman-init` (ya está).
4. Rebuild de la ISO y verificación con el método de ellos: QEMU `virtio-vga`, esperar sesión
   (no greeter), `loginctl list-sessions` debe mostrar la sesión de `<user>`, `pgrep
   kwin_wayland`/`plasmashell` vivos, y captura QMP con >1 color.
5. Actualizar `tests/test_arranque_grafico.py` y `tests/test_video_software.py` al contrato nuevo
   (autologin no-root + sin overrides globales), en vez de exigir `DisplayServer=x11`.
6. Después: F4 (instalador `archinstall` + prueba BIOS/UEFI).
