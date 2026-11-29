# .github/workflows

Workflows de CI (GitHub Actions).

**Estado:** activo.

| Workflow | Disparador | Qué valida |
| --- | --- | --- |
| `ci.yml` | push/PR a `main` y `develop`, manual | `tools/testing/validate_repo.py` (estructura, documentación obligatoria, JSON, secretos, VERSION), `unittest discover tests` y ausencia de artefactos binarios versionados. |

**No hace:** compilar el sistema operativo. En Fase 1 no existen kernel, shell ni instalador que compilar; simular esas compilaciones está prohibido por la especificación. Los jobs de build se agregan cuando existan componentes reales (ver `docs/development/BUILD-GUIDE.md` §1).
