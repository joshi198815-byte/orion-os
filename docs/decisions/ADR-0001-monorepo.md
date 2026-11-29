# ADR-0001 — Monorepositorio único para ORION OS

- **Estado:** Aceptado
- **Fecha:** Fase 1 (Fundación)
- **Decisores:** equipo de arquitectura de ORION OS
- **Reemplaza a:** ninguno

## Contexto

ORION OS se compone de subsistemas con ciclos de vida distintos: configuración de plataforma (kernel, arranque, base, paquetes), escritorio (compositor, shell, aplicaciones, temas), servicios del sistema, IA, perfil servidor, instalador, herramientas y empaquetado.

Las alternativas de organización eran:

1. Un repositorio por subsistema (multi-repo).
2. Un monorepositorio con directorios por dominio.
3. Monorepo con submódulos git por componente.

Restricciones reales de la Fase 1:

- El proyecto es nuevo, sin historial que migrar ni equipos con permisos separados.
- Los contratos entre subsistemas (D-Bus, QML↔C++, interfaces de IA) cambian más rápido que los subsistemas mismos, y un cambio de contrato suele tocar dos o tres dominios a la vez.
- La validación exigida por la fase (estructura, documentación, versiones, secretos, pruebas) es transversal a todo el árbol.
- Se requiere un único punto de verdad para `VERSION`, `CHANGELOG.md` y estándares.

## Opciones evaluadas

| Opción | Ventajas | Costos |
| --- | --- | --- |
| **Multi-repo** | Aislamiento, permisos por equipo, builds independientes. | Cambios atómicos entre contratos se vuelven PRs cruzados; versionado de contratos distribuido; validación transversal duplicada. |
| **Monorepo único** | Cambio atómico de contrato + consumidor; una sola validación; un solo `VERSION`; refactors globales simples. | Repositorio crece; necesidad de que CI sea selectivo por ruta; menos aislamiento de permisos. |
| **Monorepo + submódulos** | Separación de código y build. | Complejidad de sincronización de submódulos; fricción alta para contribuyentes; reproducibilidad frágil. |

## Decisión

Se adopta **un monorepositorio único** con directorios por dominio (`platform/`, `desktop/`, `services/`, `ai/`, `server/`, `installer/`, `tools/`, `tests/`, `packaging/`, `docs/`), tal como define la especificación de Fase 1.

Razón principal: el valor de ORION OS está en la **integración** entre capas (shell ↔ servicios ↔ plataforma ↔ IA), y esa integración exige cambios atómicos verificables en un solo commit/PR. En esta etapa, el aislamiento entre repositorios aporta poco y cuesta mucho.

Reglas asociadas:

1. Los límites entre dominios son **contratos documentados** (interfaces D-Bus, tipos QML, bibliotecas), no paredes de repositorio. Un dominio no importa internals de otro.
2. CI es selectivo por ruta: cambia `desktop/**`, se valida y construye lo de escritorio; los chequeos transversales (estructura, docs, secretos) corren siempre.
3. Sin submódulos git, sin vendorización de binarios.
4. La salida a repositorios separados (por ejemplo, un componente que necesite permisos propios o licencia distinta) requiere nuevo ADR con criterio explícito.

## Consecuencias

**Positivas**

- Un PR puede cambiar un contrato y sus consumidores con CI verde en un solo paso.
- Validación y estándares centralizados: `validate_repo.py`, un solo `VERSION` (`0.1.0`), un solo `CHANGELOG.md`.
- Onboarding simple: un clone da todo el contexto (arquitectura, roadmap, ADRs, herramientas).

**Negativas y mitigaciones**

| Consecuencia | Mitigación |
| --- | --- |
| Repositorio crece con el tiempo | CI y tooling por ruta; prohibición de binarios e ISOs en el árbol (`.gitignore`). |
| Menos aislamiento de permisos | Revisión por CODEOWNERS cuando existan equipos por dominio. |
| Riesgo de dependencias cruzadas indiscriminadas | Reglas de capa en `docs/architecture/SYSTEM-DESIGN.md` §3 y revisión de PR. |
| Builds largos si se compila todo | Presets de CMake por perfil y objetivos por dominio. |

## Verificación

- La estructura del monorepositorio se valida automáticamente con `tools/testing/validate_repo.py` (directorios obligatorios + `README.md` por directorio).
- Esta decisión no requiere prototipo: es organizativa y su verificación es la estructura del árbol, comprobada en CI.

## Referencias

- `docs/architecture/MASTER-ARCHITECTURE.md`
- `docs/development/GIT-WORKFLOW.md`
- `FASE1.md` §3 (estructura del repositorio)
- Plantilla: [`ADR-TEMPLATE.md`](ADR-TEMPLATE.md)
