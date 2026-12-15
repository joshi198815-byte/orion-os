# Escritorio ORION OS — rediseño neón "Guided by Intelligence" (Plasma 6)

Evidencia: `escritorio-neon-1280x800.png` · Run **49444055394** (job `iso-y-escritorio`, success)
`verificar.log`: `ESCRITORIO=OK intento=5`, 1280x800, `COBERTURA=100%`.

## Qué se ve en la captura

- **wallpaper** espacial de ORION (`escritorio-futurista-orion-os-espacial.png`) con el
  texto «ORION OS · Guided by Intelligence».
- **barra superior flotante** (`Containments 10`, `floating=1`, `thickness=44`):
  orbe del menú ORION · pager con los 4 escritorios virtuales (Escritorio, Trabajo,
  Entretenimiento, Estudio) · spacer · bandeja · reloj con fecha (`15 dic, 2026 2:20 A.M.`).
- **dock inferior cápsula** (`Containments 20`, `floating=1`, `panelLengthMode=1`,
  `alignment=132`, `thickness=64`): menú ORION + tareas (`icontasks`) con lanzadores
  Firefox, Dolphin, VLC, Discover, Configuración + papelera.
- **iconos del escritorio a la izquierda**: Descargas, Imágenes, Mis Archivos, Música,
  Videos (`.desktop` `Type=Link` en `etc/skel/Desktop` y creados por `orion-live-setup`).
- **tarjeta del asistente a la derecha** (`org.orion.asistente`, applet 2 del
  `Containments 1`): orbe, «ORIÓN», «Tu asistente inteligente», campo «¿En qué puedo
  ayudarte?», botón de micrófono y onda de audio.
- **menú lateral ORION** (`org.orion.menu`): panel izquierdo con orbe + las 8 categorías
  («Inicio» en píldora azul) + «Apagar / Reiniciar»; panel derecho con saludo, buscador
  (`Ctrl + K`), «Aplicaciones Destacadas» y «Espacios de Trabajo».
- **panel de esquina** (`Containments 30`, `thickness=48`) con «Mostrar escritorio».

## Piezas nuevas o tocadas

| Archivo | Qué hace |
|---|---|
| `usr/share/plasma/plasmoids/org.orion.menu/` | plasmoid nuevo: `compactRepresentation` (orbe) + `fullRepresentation` (el menú); glassmorphism, bordes `#38BDF8` / `#A855F7` |
| `usr/share/plasma/plasmoids/org.orion.asistente/contents/ui/{main,Card}.qml` | tarjeta translúcida con `NoBackground`, orbe, consulta y onda de audio |
| `etc/skel/.config/plasma-org.kde.plasma.desktop-appletsrc` | containments 1 (escritorio+asistente), 10 (barra), 20 (dock), 30 (esquina) + `[ScreenMapping]` |
| `etc/skel/.config/kwinrc` | blur/contrast/translucency/slidingpopups + 4 escritorios virtuales; **sin** `Backend=` (obsoleto en KWin 6) |
| `usr/share/color-schemes/ORION.colors` | esquema «ORION Glass» (fondo `9,14,32`, acento `56,189,248`) |
| `etc/skel/.config/kdeglobals` | `AccentColor` cian + `[Icons] Theme=Papirus-Dark` |
| `packages.x86_64` | `papirus-icon-theme` (candy-icons/beautyline son AUR: no van en archiso) |
| `usr/local/bin/orion-wallpaper` + `etc/skel/.config/autostart/orion-wallpaper.desktop` | fija el fondo con `plasma-apply-wallpaperimage` (el `[Wallpaper]` del appletsrc no se aplicaba en el live) |
| `etc/skel/Desktop/*.desktop` + `orion-live-setup` | los 5 accesos de la columna izquierda |
| `tests/test_escritorio_layout.py` | 40+ casos: registra qué applet va en cada containment, un solo reloj, grosores, mapeo de pantallas, accentos y plasmoids |

## Lo que costó y cómo se midió (cada causa en el guest, no adivinada)

1. `immutability=1` en el containment del escritorio → Plasma lo descartaba y creaba un
   `[Containments][32]` nuevo, perdiendo la tarjeta del asistente (medido en
   `/home/orion/.config/...appletsrc` del vivo, run 49441135799). Se quitó.
2. `[ScreenMapping]` mal formado (`0;0;0;1;0;10;...`) dejaba los 4 containments apuntando
   al 0 → escritorio sin paneles (run 49426977986). Formato correcto:
   `screenMapping=1;0;10;0;20;0;30;0;`.
3. Sin `thickness` los paneles salían finos (run 49423554120).
4. Plasmoid de panel sin `compactRepresentation` dibujaba el menú entero inline en el dock
   (run 49420882472).
5. El `[Wallpaper]` del appletsrc no se aplicaba en el live → autostart con
   `plasma-apply-wallpaperimage`.
6. Los accesos como `*.dir.directory` se listaban con el nombre del archivo → pasaron a
   `.desktop`.
7. `dbus-run-session -- startplasma-wayland` dejaba a `systemd --user` fuera del bus
   → sesión caída; `exec startplasma-wayland` a secas.

## Verificación de esta iteración

- `python .jarvis/scripts/correr-suite.py` → `Ran 307 tests … OK` (exit=0).
- Run https://github.com/joshi198815-byte/orion-os/actions/runs/49444055394 → success,
  `ESCRITORIO=OK` con `COBERTURA=100%`.
