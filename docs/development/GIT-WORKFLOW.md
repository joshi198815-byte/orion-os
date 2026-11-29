# ORION OS — Flujo de Trabajo con Git

- **Versión:** 1.0 (Fase 1)
- **Repositorio:** monorepositorio único (ver [ADR-0001](../decisions/ADR-0001-monorepo.md)).

## 1. Ramas

| Rama | Propósito | Reglas |
| --- | --- | --- |
| `main` | Código validado y liberable | Sólo merges desde `develop` o `fix/*` con CI verde. Sin commits directos una vez publicado el primer release. |
| `develop` | Integración de trabajo en curso | Requiere CI verde. Base de `feature/*`. |
| `feature/<tema>` | Funcionalidad nueva | Se abre desde `develop`, se integra a `develop`. |
| `fix/<tema>` | Corrección de defecto | Desde `develop`; para hotfix de release, desde `main` y merge a ambos. |
| `docs/<tema>` | Documentación | Mismo flujo que `feature/*`. |

Reglas:

1. Sin ramas de larga vida fuera de `main` y `develop`.
2. Una rama = un objetivo. Si el PR necesita dos temas, son dos PRs.
3. Ramas de release (`release/x.y.z`) sólo cuando el proceso de release lo requiera; no se crean "por completitud".

## 2. Convención de commits

Formato: **Conventional Commits** en español, modo imperativo.

```
<tipo>(<ámbito>): <descripción corta>

<cuerpo opcional: qué y por qué, no cómo>

<footer opcional: refs de issue, cambios incompatibles>
```

Tipos permitidos:

| Tipo | Uso |
| --- | --- |
| `feat` | Funcionalidad nueva. |
| `fix` | Corrección de defecto. |
| `docs` | Sólo documentación. |
| `build` | Build, toolchain, dependencias. |
| `ci` | Workflows y automatización. |
| `refactor` | Cambio interno sin cambio de comportamiento. |
| `test` | Pruebas nuevas o ajustadas. |
| `chore` | Mantenimiento menor. |
| `security` | Corrección o endurecimiento de seguridad. |

Ámbitos previstos: `repo`, `docs`, `platform`, `desktop`, `services`, `ai`, `server`, `installer`, `tools`, `tests`, `packaging`, `ci`.

Ejemplos:

```
docs(decisions): agregar ADR-0001 sobre monorepositorio
ci(repo): validar estructura y documentación obligatoria en cada PR
tools(dev): diagnóstico de entorno con timeouts por comando
```

Un commit no mezcla tipos: un cambio de formato y un cambio funcional van separados.

## 3. Ciclo de trabajo

1. Actualizar `develop`.
2. Crear rama con el prefijo correcto.
3. Commits pequeños y verificables; cada uno debe dejar el árbol coherente.
4. Ejecutar validación local antes de subir:
   ```bash
   python tools/testing/validate_repo.py
   python -m unittest discover tests
   ```
5. Abrir PR con: objetivo, qué cambió, cómo se verificó (comandos y resultado), riesgos y decisiones pendientes.
6. Revisión según `docs/development/CODING-STANDARDS.md` §9.
7. Merge con historia lineal (squash o rebase) hacia `develop`.

## 4. Mensajes de PR

Plantilla mínima:

```markdown
## Objetivo
## Cambios
## Verificación (comandos ejecutados + resultado real)
## Riesgos / limitaciones
## Decisiones pendientes
```

El apartado de verificación debe contener salida real o exit code. "Probado localmente" sin evidencia no cuenta.

## 5. Qué nunca entra al repositorio

- Binarios grandes, ISOs, imágenes de disco y artefactos de compilación.
- Credenciales, tokens, claves privadas, archivos `.env` con secretos.
- Dependencias vendorizadas sin justificación y sin registro de licencia.
- Archivos generados por herramientas (`build/`, `dist/`, `.cache/`, `node_modules/`).

Todo lo anterior está cubierto por `.gitignore` y por el escaneo de secretos de `tools/testing/validate_repo.py`.

## 6. Etiquetas y releases

- Versión semántica, con `VERSION` como única fuente de verdad del número en el árbol.
- Una release se etiqueta `vX.Y.Z` en `main` y agrega su entrada en `CHANGELOG.md`.
- Fase 1 no publica release: `VERSION` = `0.1.0` (versión inicial de desarrollo, no un producto distribuible).

## 7. Reglas de integridad

1. No reescribir historia de `main` ni de `develop` publicadas.
2. No eliminar trabajo ajeno sin autorización; se documenta la reversión.
3. No cambiar decisiones maestras en un commit de código: requiere ADR.
