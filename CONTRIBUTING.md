# Contribuir a ORION OS

ORION OS se construye como un sistema operativo completo. Toda contribución debe ser específica, probada y documentada.

## Principios

- No se acepta código ficticio ni placeholders que aparenten funcionalidad.
- No se introducen dependencias sin justificación.
- No se reemplazan decisiones arquitectónicas sin documentar el motivo (ver `docs/decisions/`).
- No se acumulan artefactos regenerables: cada hito se cierra con
  `python tools/development/clean-artifacts.py` (dry-run) y, si libera más de 1 GB,
  con `--apply`. Regla completa en `docs/development/DISK-HYGIENE.md`.

## Flujo de contribución

1. Abre un issue describiendo el problema o la mejora.
2. Crea una rama desde `develop`: `feature/<tema>` o `fix/<tema>`.
3. Implementa siguiendo `docs/development/CODING-STANDARDS.md`.
4. Añade o actualiza pruebas.
5. Ejecuta localmente `python tools/testing/validate_repo.py` y `python -m unittest discover tests`.
6. Abre un Pull Request hacia `develop` con descripción y evidencia de validación.
7. La revisión de código es obligatoria; el merge requiere CI en verde y aprobación.

## Commits

Usa [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `chore:`, `ci:`, `test:`, `refactor:`.

## Política de ramas

- `main`: código validado y estable.
- `develop`: integración.
- `feature/*`: nuevas funcionalidades.
- `fix/*`: correcciones.

## Conducta

Se espera respeto, revisión técnica objetiva y comunicación constructiva en issues y Pull Requests.
