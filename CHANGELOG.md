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

## [0.1.0] — Sin publicar

Versión inicial de fundación. No es una versión publicable del sistema operativo.
