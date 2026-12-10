# ORION OS

Sistema operativo independiente basado en Linux, con experiencia propia para escritorio y servidores.

- **Base tecnológica:** Linux (Ubuntu 26.04 LTS, kernel de Ubuntu; sin kernel propio)
- **Arquitectura inicial:** x86-64 · UEFI
- **Escritorio:** Wayland (KWin como compositor) + shell propio en Qt 6 / QML + C++
- **Perfiles:** ORION Desktop (funcional) · ORION Server (vacío)
- **Licencia:** Apache-2.0

## Estado del proyecto

**v0.1 — escritorio propio + ISO *live* arrancable en QEMU; todavía no es un producto instalable
en hardware real.** Lo que existe y se verifica en laboratorio:

- Shell propio (`desktop/shell/orion-shell/`, 24 QML + 29 C++/H) con dock, taskbar con ventanas
  reales, launcher, panel de configuración, notificaciones y sesión.
- ISO *live* (`build/out/orion-os-0.1.0-amd64.iso`) que arranca en **BIOS y UEFI** hasta
  `orion login:` (hito H1), sobre un pipeline de imagen de disco GPT/UEFI con rootfs Ubuntu real.
- Instalador (`installer/orion-install.sh`) con guardas de destino y verificación post-instalación
  más segundo arranque (hito H2).
- Canal de actualizaciones firmado y firma de artefactos con Ed25519 (hitos H3/H4,
  `services/updates/` y `tools/release/sign-artifacts.py`), en stdlib puro y con tests.
- Servicios de hardware con D-Bus/sysfs reales; evidencia in-guest en `docs/evidence/`.

Lo que **no** existe todavía: ORIÓN AI (`ai/`), perfil Server (`server/`), compositor y kernel
propios, empaquetado DEB, instalación validada en hardware físico, repositorio de paquetes con
descarga por red y el servicio `orion-update` en systemd/D-Bus (la verificación y la aplicación ya
existen y tienen contrato). Estado medible en `docs/UPDATES.md`; recomendaciones en
[la auditoría end-to-end](docs/audit/AUDITORIA-END-TO-END.md).

## Estructura

- `docs/` — arquitectura, desarrollo, decisiones (ADR) y roadmap.
- `platform/` — kernel, arranque, base del sistema, paquetes y configuración.
- `desktop/` — compositor, shell, aplicaciones y temas.
- `services/` — hardware, red, energía, actualizaciones y seguridad.
- `ai/` — ORIÓN AI (core, interfaces, permisos).
- `server/` — perfil ORION Server.
- `installer/` — instalador y recuperación.
- `tools/` — build, testing y desarrollo.
- `tests/` — unitarias, integración y sistema.
- `packaging/` — empaquetado DEB/ISO.

## Documentación clave

- [Arquitectura maestra](docs/architecture/MASTER-ARCHITECTURE.md)
- [Diseño del sistema](docs/architecture/SYSTEM-DESIGN.md)
- [Entorno de desarrollo](docs/development/DEVELOPMENT-ENVIRONMENT.md)
- [Estándares de código](docs/development/CODING-STANDARDS.md)
- [Guía de compilación](docs/development/BUILD-GUIDE.md)
- [Roadmap de implementación](docs/roadmap/IMPLEMENTATION-ROADMAP.md)
- [Contribución](CONTRIBUTING.md) · [Seguridad](SECURITY.md)

## Validación

```bash
python tools/testing/validate_repo.py
python -m unittest discover tests
```

La especificación de la fase vigente está en `FASE1.md`; la arquitectura maestra de referencia en `ARQUITECTURA.md`.
