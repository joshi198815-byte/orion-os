# Aprobar ORION sin construir la ISO (2026-12-13)

El usuario pidió no compilar la ISO para cada ajuste visual: hay que poder mirar y
aprobar, y compilar una sola vez al final.

## Los tres niveles

| Nivel | Qué prueba | Cuánto tarda | Cuándo |
|---|---|---|---|
| **1. Estático** | QML válido, configs bien formados, paleta, rutas de assets | segundos | en cada cambio |
| **2. Preview real** | Plasma con el tema ORION, capturado con `grim` | 1-3 min | antes de aprobar visualmente |
| **3. ISO** | arranque BIOS/UEFI, instalación, todo el sistema | 20-40 min + VM | una sola vez, al final |

Lo que **no** se puede aprobar en el nivel 2: arranque, instalador, drivers, Steam.
Eso solo existe en el nivel 3 y no tiene atajo.

## Nivel 1 — comandos

```bash
python -m unittest discover -s tests -t .          # configs, identidad, perfil
wsl -d archlinux -u root -- bash -lc "/usr/lib/qt6/bin/qmllint <archivo.qml>"
```

Cubre: que el esquema declare `ColorScheme=ORION`, que cada `file:///` del wallpaper
exista, que el acento sea `#3D8BFF`, que `sddm.service` esté enlazado, que los
paquetes existan en los repos. Es lo que detectó los cuatro defectos que antes solo
aparecían booteando.

## Nivel 2 — preview real (lo que se pidió)

`preview-setup.sh` instala Plasma en ArchWSL y aplica **el mismo `airootfs` del
perfil** sobre él. No hay copia duplicada: si cambia el perfil, cambia el preview.

`preview-capturar.sh` arranca KWin con output virtual (`--virtual`, sin GPU ni DRM),
levanta `plasmashell` y captura con `grim`. Si Wayland falla, cae a Xvfb + X11.

```bash
wsl -d archlinux -u root -- bash "/mnt/c/ORION OS/.jarvis/scripts/preview-setup.sh"
wsl -d archlinux -u root -- bash "/mnt/c/ORION OS/.jarvis/scripts/preview-capturar.sh"
```

Salida: `.jarvis/preview-escritorio.png`. El script reporta `PREVIEW=OK` solo si el
archivo es PNG válido y pesa más de 20 KB; un PNG en negro o un frame vacío no pasa.

## Qué se ve y qué no

Se ve: wallpaper, esquema de colores, tipografía Inter, panel de Plasma, ventanas,
el tema de login (arrancando `sddm` en el preview).

No se ve: el instalador, el arranque real, Steam, Wine, drivers de GPU. Declararlo
evita aprobar algo que después falla en la máquina.

## Costo que se ahorra

Antes: ~40 min de build + ~10 min de arranque TCG por cada ajuste de color.
Ahora: ~2 min, y el build se paga una vez cuando el escritorio ya está aprobado.

## Por qué los primeros rebuilds eran necesarios

Los cuatro defectos encontrados no eran estéticos y ningún preview los habría
mostrado, porque no eran del escritorio:

1. `bootmodes` con nombres obsoletos → mkarchiso abortaba.
2. Faltaban `mkinitcpio-archiso`, `syslinux`, `arch-install-scripts` → initramfs
   incompleto y "image may not be complete".
3. `calamares` y `libva-mesa-driver` no existen en repos oficiales → resolución de
   dependencias fallaba.
4. `sddm.service` sin enlazar en `multi-user.target.wants` → la ISO arrancaba en
   consola de texto, nunca en escritorio.

El 4 es el que explicaba "arranca pero no se ve nada".
