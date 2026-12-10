# .github/workflows

Workflows de CI (GitHub Actions).

**Estado:** activo.

| Workflow | Disparador | Qué valida |
| --- | --- | --- |
| `ci.yml` | push/PR a `main` y `develop`, manual | `tools/testing/validate_repo.py` (estructura, documentación obligatoria, JSON, secretos, VERSION), `unittest discover tests` y ausencia de artefactos binarios versionados. |
| `ci-iso.yml` | push a `main`/`develop` que toque `tools/build`, `tools/ci`, `installer`, `platform` o `packaging`; PR; manual | Construye la ISO y la **arranca** en QEMU con BIOS y UEFI hasta `orion login:` (`tools/ci/iso-boot.sh` → `tools/build/e2e-iso.sh`). Publica `build/ci-evidence/`. |

**Requisito del runner:** `ci-iso.yml` necesita virtualización anidada (`/dev/kvm`) y la habilita con
una regla udev. Si el runner no la expone, el script falla con un mensaje explícito antes de construir
nada, en vez de arrastrar un timeout de emulación que parecería un fallo del sistema.

**No hace:** compilar kernel ni compositor propios (no existen). Los jobs de build se agregan cuando
existan componentes reales (ver `docs/development/BUILD-GUIDE.md` §1).
