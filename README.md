# ORION OS

Sistema operativo independiente basado en Linux, con experiencia propia para escritorio y servidores.

- **Base tecnológica:** Linux (Ubuntu 26.04 LTS, kernel de Ubuntu; sin kernel propio)
- **Arquitectura inicial:** x86-64 · UEFI
- **Escritorio:** Wayland (KWin como compositor) + shell propio en Qt 6 / QML + C++
- **Perfiles:** ORION Desktop (funcional) · ORION Server (vacío)
- **Licencia:** Apache-2.0

## Estado del proyecto

**v0.1 — Desktop funcional en QEMU, lejos todavía de un producto instalable.** Lo que existe y se
verifica en laboratorio: shell propio (`desktop/shell/orion-shell/`, 24 QML + 29 C++/H) con dock,
taskbar con ventanas reales, launcher, panel de configuración, notificaciones y sesión; pipeline de
imagen de disco GPT/UEFI (`tools/build/build-disk-image.sh`) con rootfs Ubuntu real; instalador
(`installer/orion-install.sh`); servicios de hardware con D-Bus/sysfs reales; evidencia in-guest en
`docs/evidence/desktop-mvp/`.

Lo que **no** existe: ORIÓN AI (`ai/`), perfil Server (`server/`), compositor y kernel propios,
ISO *live* arrancable desde USB, empaquetado DEB/ISO, canal de actualizaciones y repositorio de
paquetes. El CI valida estructura y tests Python, **no compila el shell**. Diagnóstico completo y
recomendaciones en [la auditoría end-to-end](docs/audit/AUDITORIA-END-TO-END.md).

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
