# ORION OS

Sistema operativo independiente basado en Linux, con experiencia propia para escritorio y servidores.

- **Base tecnológica:** Linux (Ubuntu 26.04 LTS como candidata, pendiente de validación)
- **Arquitectura inicial:** x86-64 · UEFI
- **Escritorio:** Wayland + Qt 6 / QML (compositor KWin pendiente de prototipo)
- **Perfiles:** ORION Desktop y ORION Server
- **Licencia:** Apache-2.0

## Estado del proyecto

**Fase 1 de 10 — Project Foundation (en curso).** Este repositorio contiene la fundación técnica: estructura, documentación, estándares, automatización de validación y CI. Todavía no existe shell, kernel propio, instalador ni imagen del sistema (fuera del alcance de la Fase 1, por especificación).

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
