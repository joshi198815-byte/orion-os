# Identidad visual de ORION OS (F2, 2026-12-13)

Objetivo del usuario: "las fotos de referencia es como tiene que quedar ORION".
Referencia: `referencia-visual/Interfaz futurista de ORION OS en el espacio.png`
y el resto de `referencia-visual/`.

## Qué quedó aplicado en la imagen

Todo esto está dentro de `orion-profile/airootfs/` y entra a la ISO:

| Pieza | Archivo | Valor |
|---|---|---|
| Wallpapers | `usr/share/wallpapers/orion/` | 5 archivos (4 JPG + 1 SVG), 1,2 MB |
| Fondo por defecto | `etc/skel/.config/plasma-org.kde.plasma.desktop-appletsrc` | `ORION_OS_Wallpaper_Interfaz.jpg`, `FillMode=2` |
| Esquema de color | `usr/share/color-schemes/ORION.colors` | fondo `#10141E`, acento `#3D8BFF`, texto `#E8EEF8` |
| Acento y fuentes | `etc/skel/.config/kdeglobals` | `ColorScheme=ORION`, `Inter`, mono `JetBrains Mono` |
| Tema de widgets | `etc/xdg/plasmarc` | `breeze-dark` (base neutra para que el color lo ponga ORION) |
| Login | `etc/sddm.conf.d/orion.conf` + `usr/share/sddm/themes/orion/` | autologin root en el live, mismo wallpaper, título ORION OS |
| Tipografías | `packages.x86_64` | `inter-font`, `ttf-jetbrains-mono` |

Se aplica en **dos** perfiles: `/etc/skel` (usuario nuevo que crea Calamares) y
`/root` (el live). Sin el segundo, el live arranca con Breeze y la identidad
recién aparece después de instalar.

## Decisión sobre el dock y el panel de asistente

Las fotos muestran un dock flotante de 7 iconos y un panel de asistente. En Plasma
eso se arma con plasmoides y Latte, que **son estado de usuario** (se generan al
primer arranque), no archivos estáticos copiables. Se resuelve en un paso
posterior, no en la ISO:

1. Arrancar el live.
2. Configurar el dock a mano una vez.
3. Copiar el `plasma-org.kde.plasma.desktop-appletsrc` resultante a
   `orion-profile/airootfs/etc/skel/.config/`.

Ese archivo sí se puede versionar y es el que hace que la próxima ISO ya venga con
el dock. Inventar ese panel a mano sin verlo funcionando es exactamente el tipo de
trabajo que se abandonó con el shell QML.

## Qué verifica el contrato y qué no

`tests/test_identidad_visual.py` (27 casos) verifica:
- el arte de referencia está en la imagen y no está truncado (< 50 KB falla);
- el escritorio y el login usan **el mismo** archivo de fondo;
- el acento es `61,139,255` (`#3D8BFF`) y no el azul de Breeze (`61,174,233`);
- `FillMode=2` (recorta, no deforma);
- autologin en el live apunta a `root` con sesión `plasma`;
- las fuentes que declara existen en `packages.x86_64` (si no, se ignoran en
  silencio).

**No verifica cómo se ve.** Eso necesita un frame del live arrancado, que requiere
la ISO, que requiere host Arch. Declarado, no simulado.

## Ajuste de rendimiento que NO se aplicó

`plasma-desktop` con 16 GB de RAM es correcto. Si el equipo resulta lento, los
candidatos medibles son: desactivar efectos de composición en KWin, y cambiar
`squashfs` de `xz` a `zstd` en `profiledef.sh` (descomprime más rápido al arrancar).
Ninguno se aplicó porque todavía no hay una medición real del live.
