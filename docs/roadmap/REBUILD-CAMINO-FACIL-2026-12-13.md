# Reconstrucción limpia por el camino fácil (2026-12-13)

Decisión del usuario: rehacer ORION limpio y por el camino que ya está probado
(base lista + identidad propia), en lugar de seguir escribiendo escritorio desde cero.

## Medición del "está lleno de basura" (no es opinión)

`pwsh -NoProfile -File .jarvis/scripts/repo-usage.ps1` → `USAGE=OK`:

| Carpeta | Archivos | MB |
|---|---:|---:|
| `build/` | 592 | **10.277,5** |
| `.jarvis/` | 2.244 | 710,0 |
| `docs/` | 579 | 120,8 |
| `tools/` | 2.231 | 1,7 |
| `tests/` | 285 | 3,2 |
| `desktop/` | 134 | 3,1 |
| `services/` | 42 | 0,2 |
| **TOTAL** | **6.249** | **11.126,4** |

`.git` pesa sólo **23,3 MB**. Conclusión: el 99,9 % del peso son imágenes QEMU y
bitácora, no código. El código real de ORION (desktop + tests + tools + services)
son **~8 MB**. No hay que tirar el código: hay que tirar los artefactos y reusar
lo que sirve.

## Qué se reusa tal cual (valor real ya pagado)

- `desktop/ORION_OS_Desktop_Visual_Final/assets/` — wallpapers y arte de marca.
- Brands kits (`real arquitectura/ORION_OS_Brand_Kit_1.0.zip`) — logo, tipografía Inter.
- Textos en español y decisiones de UX (dock, escritorios, notificaciones).
- `tests/` de contrato que siguen siendo válidos (idioma, marca, assets).
- El conocimiento documentado en `.jarvis/memory.md` (lecciones de KWin, QMP, evidencia).

## Qué se descarta

- `build/` completo (10 GB de `.img`, `iso/`, árboles de archiso viejos).
- `.jarvis/` salvo `memory.md` y `scripts/` útiles (710 MB de runs y logs).
- `docs/` históricos: se conserva sólo `docs/roadmap/` de decisiones y este plan.
- El shell QML propio como **fin**: deja de ser el producto y pasa a ser opcional.
- La cadena Debian (`build-base-image.sh`, debootstrap) como camino principal.

## Arquitectura propuesta: "ORION sobre base que ya instala"

El atajo que usa MoonOS y que resuelve los 9 requisitos del usuario sin escribir
escritorio, sesión ni instalador:

1. **Base**: perfil `releng` de `archiso` (Arch Linux) + `mkarchiso`.
   Da arranque BIOS/UEFI e instalador **el mismo día**.
2. **Escritorio**: KDE Plasma 6 afinado (tema oscuro, acentos ORION, tipografía Inter)
   en vez de shell propio. Cumple "moderno, fácil, ligero" sin meses de QML.
3. **Identidad**: wallpaper + logo del Brand Kit, nombre "ORION OS", español por
   defecto (`locale.gen`, teclado `latam`, Plasma en es).
4. **Asistente propio**: servicio Python (Vosk para voz + Piper para TTS) con micrófono
   en el panel. Es el mismo enfoque que `moonos-luna`, ~2 scripts, no un framework.
5. **Navegador propio**: perfil de Firefox preconfigurado (motor de búsqueda ORION, home
   propia, motor de IA apuntando al asistente). Declarado, no "browser from scratch".
6. **Juegos y GPU**: `mesa`, `vulkan-radeon`, `nvidia`/`nvidia-dkms` según detección,
   `gamemode`, `steam`; X11/Wayland elegible. Con base Arch esto viene resuelto.
7. **Instalador**: Calamares con branding ORION (slides, particiones, usuario `orion`).

## Fases (cada una con artefacto verificable)

- **F0 — Limpieza con evidencia** (30 min): archivar `build/` fuera del repo o borrarlo
  con el script de limpieza ya probado; dejar `.git` <30 MB y árbol de código <15 MB.
  Verify: `repo-usage.ps1` → `TOTAL_MB` < 100 y `git status` limpio.
- **F1 — Esqueleto archiso** (1 sesión, requiere Linux/Arch o contenedor): `orion-profile/`
  con `packages.x86_64`, `profiledef.sh`, `airootfs/` y `build.sh` derivado de `releng`.
  Verify: `mkarchiso` produce `.iso` y `isoinfo` lista el volumen ORION.
- **F2 — Identidad + español** (1 sesión): tema Plasma, Inter, wallpaper, locale.
  Verify: frame del live (QEMU) con escritorio ORION en español.
- **F3 — Asistente + navegador** (1-2 sesiones): `orion-asistente` (Vosk/Piper) y perfil
  Firefox. Verify: script responde por micrófono y Firefox abre con home ORION.
- **F4 — Instalador + pruebas** (1 sesión): Calamares con branding; boot BIOS y UEFI.
  Verify: `INSTALADOR=OK` en las dos firmas + captura del escritorio instalado.

## Riesgo declarado

F1–F4 necesitan **host Linux con Arch** (o Docker con privilegios). Este host es Windows
con WSL; si `mkarchiso` no corre acá, F1 se ejecuta en el contenedor `archlinux` y el
resultado se copia al repo. Ninguna fase promete ISO sin esa corrida.

## Lo que NO se promete

- No será "más liviano que KDE" por escribir QML propio: al contrario.
- No será un SO con kernel propio: es una distribución, igual que MoonOS.
- El shell QML actual no se borra; queda archivado como rama hasta decidir.
