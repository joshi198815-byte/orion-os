# Changelog

Todos los cambios relevantes de ORION OS se documentan en este archivo.
Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Versionado [SemVer](https://semver.org/).

## [Unreleased]

### 0.1.0 — Project Foundation

- Monorepo `ORION-OS` inicializado con la estructura acordada (docs, platform, desktop, services, ai, server, installer, tools, tests, packaging, .github).
- Documentación obligatoria: arquitectura, diseño del sistema, seguridad, compatibilidad de hardware, entorno de desarrollo, estándares, flujo Git, guía de compilación, ADR y roadmap.
- Herramienta de diagnóstico de entorno (`tools/development/check-env`).
- Validación automatizada de repositorio (`tools/testing/validate_repo.py`).
- Pruebas unitarias de salud del repositorio (`tests/unit`).
- Workflow de CI en GitHub Actions (`.github/workflows/ci.yml`).
- Política de seguridad de la cadena de suministro documentada en `SECURITY.md` y `docs/architecture/SECURITY-ARCHITECTURE.md`.

### Base Image (Fase 2)

- Pipeline de rootfs e imagen de disco: `tools/build/build.sh`, `build-base-image.sh`, `build-disk-image.sh`, `run-qemu.sh`, `verify-image.sh`.
- Imagen GPT/UEFI arrancable con GRUB standalone (`BOOTX64.EFI`), raíz montada por `LABEL` y arranque validado en QEMU (`docs/building/BOOT-VALIDATION.md`).
- Verificación automática del arranque con secuencia GRUB → kernel → systemd → login.
- Wrappers de testing portables (`tools/testing/run-checks.sh|.cmd`) y configuración `pytest.ini`.

### Instalador y endurecimiento (Fase 3)

- Instalador UEFI sobre discos virtuales: `installer/orion-install.sh` y librerías `installer/lib/{common,partition,system,hardening}.sh`.
- Guardas destructivas: rechazo de discos físicos, prohibición de selección automática y doble opt-in (`--disk` + `--yes`, o escribir la ruta exacta).
- Perfiles de instalación `desktop` y `server` como datos (`installer/profiles/*.conf`).
- Línea base de seguridad aplicada y comprobada: nftables por perfil, AppArmor, sysctl (`99-orion-hardening.conf`), privilegios `sudo`, política de actualizaciones y `sshd-orion.conf`.
- Prueba E2E de instalación y segundo arranque (`tools/build/e2e-install.sh`) con resultados PASS/FAIL/BLOCKED/SKIPPED, y verificación del sistema instalado (`tools/build/verify-installed-system.sh`).
- Documentación: `INSTALLER-ARCHITECTURE.md`, `INSTALLATION-GUIDE.md`, `SECURITY-TESTING.md`, ADR-0004 y ADR-0005.
- Pruebas del instalador (`tests/unit/test_installer.py`) y soporte de host Windows/WSL en la suite.

### Entorno gráfico (Fase 4)

- Shell gráfico ORION en Qt 6 / QML (`desktop/shell/orion-shell`): top bar, dock, launcher, indicador de sesión, menú de sesión y tokens visuales derivados del brand kit.
- Sesión gráfica sobre KWin 6 Wayland con XWayland, entrada `/usr/share/wayland-sessions/orion.desktop`,
  unidad `orion-session@.service` (sin root), target `orion-graphical.target` no predeterminado y
  `orion-session-fallback` como ruta de recuperación a consola.
- Configuración de compositor en `desktop/compositor/kwin` y script de integración del shell.
- Dependencias gráficas reproducibles (`platform/system-base/config/packages-graphical.txt`) e
  instalador en el chroot (`tools/graphical/install-graphical.sh`) con mapa de assets
  (`tools/graphical/assets.map`) que instala el runtime completo del brand kit (50 assets: logos
  en SVG y PNG 800/1200/1600 px, 5 familias de iconos en 32/48/64/128/256/512 px para hicolor,
  splash de arranque y fondos) y el fondo oficial del paquete Desktop Visual Final 1.0.
  Un test garantiza que ningún asset del paquete quede sin destino ni se declare uno inexistente.
- Verificador `tools/graphical/verify-graphical.sh` (PASS/FAIL por chequeo sobre el rootfs) y
  capa gráfica opcional en `tools/build/build-base-image.sh`.
- Pruebas `tests/unit/test_desktop.py` y documentación de la fase
  (`GRAPHICAL-ARCHITECTURE.md`, `GRAPHICAL-SESSION.md`, `GRAPHICAL-TESTING.md`, ADR-0006,
  `PHASE4-AUDIT-REPORT.md`, `PHASE4-TECH-DEBT.md`, `PHASE4-FINAL-REPORT.md`).

## [0.1.0] — Sin publicar

Versión inicial de fundación. No es una versión publicable del sistema operativo.
