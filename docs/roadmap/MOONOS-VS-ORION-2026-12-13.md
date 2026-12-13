# MoonOS vs ORION OS: qué hace que el otro parezca "más fácil" (2026-12-13)

Revisión de `github.com/Himplacencio/mi-p-gina` (rama `main`, 1788 archivos, 466 MB).
Método: API de árbol de GitHub + lectura de `CLAUDE.md`, `moonos/build.sh` y listado de
`moonos/profile/airootfs/usr/local/bin`. No se clonó (el repo pesa 146 MB+ y el clone
superficial falla con "current branch appears to be broken").

## Qué es MoonOS

No es un sistema operativo escrito desde cero: es una **distribución Arch Linux
empaquetada con `archiso`**.

- `moonos/build.sh` hace lo estándar de archiso: copia los menús de arranque del perfil
  `releng` oficial (`/usr/share/archiso/configs/releng`), copia encima
  `moonos/profile/`, agrega paquetes y corre `mkarchiso`. El escritorio lo aporta
  **KDE Plasma 6** ya hecho.
- 33 scripts propios en `airootfs/usr/local/bin` (Python + PyQt6): bienvenida, tienda
  Flathub, `moonos-luna` (voz, Vosk + Piper), turbo, drivers, firewall, gamemode.
- Instalador: **Calamares** (ya existente), con pruebas en BIOS y UEFI.
- "Cenit", su navegador, es **Firefox reconfigurado** (lo dice su propio `CLAUDE.md`).
- 1022 SVG + 220 PNG + 63 MP4: la mayor parte de los 466 MB es marketing.

## Qué cambia el esfuerzo (no el mérito)

| Aspecto | MoonOS | ORION OS |
|---|---|---|
| Escritorio | KDE Plasma 6 heredado | Shell QML propio (50 `.qml`: TopBar, Dock, Launcher, SettingsPanel) + backend C++/D-Bus |
| Base | Arch + `releng` de archiso | Debian + imagen propia (`build-base-image.sh`) |
| Instalador | Calamares de fábrica | propio (T5.2, contrato `INSTALADOR=OK`) |
| ISO que instala | **sí, hoy** (BIOS y UEFI) | **no**: falta host Linux root con `debootstrap` |
| Verificación | 191 capturas en `moonos/test-results/` + 1 test unitario (`moonai/test_core.py`) | 953 tests pytest + `validate_repo.py` 8 categorías |
| Deuda declarada | paquetes WhiteSur fuera de `depends=`; bloqueo de Plasma 6.8 | ISO en Linux root; virgl; setters polkit |

## La conclusión incómoda

Ellos no resolvieron el problema difícil: **lo heredaron**. `archiso` + KDE + Calamares
entregan escritorio, sesión e instalador sin escribir uno. ORION escribió el escritorio
y por eso paga el costo en el lugar donde ellos no lo pagan.

Pero hay un punto donde ellos están objetivamente adelante: **tienen una ISO que
arranca e instala en BIOS y UEFI**. Es exactamente la deuda FASE 5 de ORION. Su
`build.sh` muestra el camino corto (perfil `releng` + capa propia) y que ese camino
sólo necesita un host Arch, no un `debootstrap` completo.

Su verificación es más débil (capturas manuales contra 953 tests automáticos), pero
verifica **el artefacto que el usuario final usa**: la ISO instalada. ORION mide
frames in-guest de una imagen que todavía no se instala sola.

## Decisión pendiente (no técnica)

1. **Mantener Debian + shell propio** y conseguir el host Linux para el ISO: es el
   camino que no tira nada de lo hecho.
2. **Adoptar el atajo archiso** para el instalador: acelera FASE 5 pero cambia la base
   y descarta parte de `build-base-image.sh`.
3. **Bajar el alcance**: aceptar la ISO como bloqueada y cerrar el resto del plan.

Compararse por "facilidad" sin este cuadro lleva a la conclusión equivocada: no es que
ellos sean más rápidos escribiendo un SO; es que no están escribiendo uno.
