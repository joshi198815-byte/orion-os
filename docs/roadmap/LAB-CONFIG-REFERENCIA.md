# ORION OS — configuración gráfica de referencia del laboratorio

Estado: **congelada el 2026-12-01** tras la verificación in-guest
(`docs/evidence/phase4-verify/VERIFICACIONES.md`). Cualquier cambio en esta
configuración debe venir con evidencia nueva; la cadena funcional no se toca
"por prolijidad".

## La cadena que funciona

```
systemd (orion-graphical.target)
  └─ orion-session@orion.service            (usuario orion, nunca root)
       └─ kwin_wayland --xwayland --no-lockscreen --exit-with-session=…
            └─ orion-session-shell           (relanza el shell si crashea)
                 └─ orion-shell              (Qt 6 / QML, cliente Wayland)
                      ├─ ORION Desktop       layer-shell: background
                      ├─ ORION Top Bar       layer-shell: top panel, 34 px @1280x800
                      ├─ ORION Dock          layer-shell: bottom panel (top=56 px)
                      ├─ ORION Overlay       layer-shell: overlay (launcher/paneles)
                      └─ ORION Lock Screen   layer-shell: overlay (bloqueo, PAM)
```

Evidencia: `guest-probe.txt` V2 (árbol de procesos) y la cadena `expuesta=1` de
`shell-diag.log`.

## Configuración de referencia (no negociable)

| Parámetro | Valor de referencia | Motivo |
|---|---|---|
| GPU del guest | `-device virtio-gpu-pci,edid=on,xres=1280,yres=800` | expone `/dev/dri/renderD128` **y** un scanout real de 1280x800 (medido) |
| Aceleración | `-machine q35,accel=tcg` | no requiere KVM en el host de laboratorio |
| Disco | `-device virtio-blk-pci` sobre la copia de trabajo | no toca la imagen prístina |
| Unidad de arranque | `systemd.unit=orion-graphical.target` | entra directo a la sesión, sin display-manager |
| Cmdline | `root=LABEL=ORIONROOT rw console=tty0 console=ttyS0,115200 …` | consola serie para evidencia |
| Serial | `-serial file:…` | evidencia aunque el guest no apague limpio |

## Por qué `-vga std` produce pantalla negra (y no se usa como referencia)

Con `-vga std` el driver es `bochs-drm`, que **no crea nodo de render**
(`/dev/dri/renderD128` no existe). La sesión lo detecta y se repliega:

```
orion-session: sin render node (/dev/dri/renderD*): el backend DRM no puede crear contexto GBM
orion-session: ORION_FORCE_VIRTUAL=1 implicito: sin render node no se intenta DRM
orion-session: backend DRM omitido por ORION_FORCE_VIRTUAL=1
orion-session: backend elegido: virtual (software/llvmpipe)
```

Con ese backend KWin compone **sin scanout**: el shell corre, sus superficies
existen (`expuesta=1` en el log del cliente) pero nada llega al framebuffer.
Medición del framebuffer en esa corrida: `UNIQUE_COLORS_SAMPLED=3` y muestras
`#010101` en todas las filas (`frame-bands2.txt`).

Código responsable: `desktop/session/orion-session:149-161` (detección del
render node → `ORION_FORCE_VIRTUAL=1`) y `orion-session:246` (invocación con
`--virtual`). **No se modifica**: es el comportamiento correcto ante hardware
sin render node. Lo que cambia es la configuración del laboratorio.

## Por qué el scanout quedaba en 640×480 (medido, no supuesto)

La resolución no se fija en el guest: la pide el conector DRM. Tres corridas
in-guest con la misma imagen y el mismo binario, cambiando solo el dispositivo:

| Dispositivo | Framebuffer medido | Evidencia |
|---|---|---|
| `-device virtio-gpu-pci,edid=on,xres=1280,yres=800` | **1280x800** | `docs/evidence/desktop-mvp/1280x800/frame-bands.txt` |
| `-device virtio-vga,edid=on,xres=1280,yres=800` | **640x480** | `docs/evidence/desktop-mvp/dock-favs/frame-bands.txt` |
| `-vga std` (bochs-drm) | sin scanout (negro) | `docs/evidence/phase4-virgl/frame-bands2` |

`virtio-vga` es un adaptador **compatible VGA**: el firmware deja el head
legacy en 640x480 y ese modo sobrevive a la sesión aunque se pasen
`edid=on,xres/yres`, así que KWin compone sobre el modo BIOS y el escritorio
sale en miniatura. `virtio-gpu-pci` no tiene ese head VGA: el único modo posible
es el que publica el EDID del dispositivo (`xres`/`yres`).

Consecuencia operativa: **el EDID viene con el dispositivo, no con el guest**.
Por eso la resolución de referencia del laboratorio es 1280x800 vía
`virtio-gpu-pci` y el shell sigue derivando su geometría del output real
(`Theme.applyOutput`, `Main.qml:38-41`) para no romperse en otras resoluciones.

La hipótesis anterior ("virtio-vga con EDID da 1280x800") quedó **refutada** por
la medición del 2026-12-01T23:39Z: misma orden, mismo EDID, 640x480 en pantalla.

## Respaldo

Antes de cualquier cambio de esta fase se guardó respaldo del árbol del shell y
de la imagen de trabajo:

- `.jarvis/scripts/lab-config-freeze.sh` → `docs/evidence/desktop-mvp/backup/`
  (sha256 de la imagen, del binario `orion-shell` instalado y de los QML).

Para volver atrás: reinstalar el `orion-shell` respaldado con
`img-inject-shell.sh` (no hace falta reconstruir la imagen).
