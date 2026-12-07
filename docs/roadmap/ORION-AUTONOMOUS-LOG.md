# ORION OS — Diario de la misión autónoma

Bitácora cronológica. Una entrada por tarea ejecutada, con el resultado medido (comando + salida) y
los próximos pasos. No se anotan planes sin evidencia.

---

## 2026-12-07 · FASE 1 · Auditoría real del repositorio y backlog maestro

**Tarea.** Inspeccionar el estado real del repo, clasificar cada componente con evidencia,
detectar el punto donde `docs/roadmap/DESKTOP-MVP-STATUS.md` quedó obsoleto y escribir el backlog
priorizado. Sin implementar funcionalidad nueva.

**Base auditada.** HEAD `969c325`, rama `main`, árbol limpio. 31 entradas en la raíz; módulos de
trabajo: `desktop/` (shell QML/C++, sesión, compositor, lock, aplicaciones, temas), `installer/`,
`packaging/`, `platform/`, `services/`, `server/`, `ai/`, `tools/` y `tests/` (unidad Python +
funcionales C++).

**Resultado.**

- 42 ítems clasificados: **17 IMPLEMENTADO Y VERIFICADO**, **11 IMPLEMENTADO PARCIALMENTE**,
  **1 IMPLEMENTADO SIN PRUEBA REAL** (Controles rápidos), **10 PENDIENTE**, **1 BLOQUEADO POR
  DEPENDENCIA**, **2 BLOQUEADO POR LIMITACIÓN DEL LABORATORIO**, 0 por hardware.
- 13 de los 15 componentes del Desktop MVP quedaron verificados o verificados con deuda menor; el
  Dock (2) y la gestión de ventanas (6) son parciales **por falta de captura in-guest**, no por falta
  de código.
- **Stale detectado en `DESKTOP-MVP-STATUS.md`** (fecha 2026-12-02): daba §6 "Gestión de ventanas"
  como BLOQUEADO con el scripting de KWin "no implementado", cuando el commit `5ca9b44` ya entregó el
  proveedor (`kwin/orion-windows`), el backend (`src/kwinwindows.*`), el modelo
  (`src/windowtracker.*`) y tres tests C++ en verde. También estaban desactualizadas §2 (dock, que ya
  consume `WindowTracker`), §8 (toast y acciones) y §4 (búsqueda difusa, acentos y acciones del
  sistema). Se corrigieron sólo esas clasificaciones, con nota del porqué y el commit que las cambió.
- **Hallazgo de honestidad de evidencia**: `docs/evidence/desktop-mvp/p6-dock/{frame-verify.ppm,
  serial-windows.log,guest-probe.txt}` son de una corrida sin runtime QML (`P4=SKIP`), tal como aclara
  el propio README del directorio. Queda marcado como riesgo de falso positivo.
- **Huella de comandos fallidos en el repo**: existe el archivo rastreado `$LOG` (nombre corrupto,
  27 B) en la raíz, además de `$M` y `tools/graphical/C?` sin rastrear. No se tocaron en esta tarea
  (no son documentación); se anotan para limpieza en P0.

**Verificaciones ejecutadas en esta sesión.**

- `dir /b` de todos los módulos y `git log` de los últimos 40 commits → estructura y cronología.
- `git log --oneline - desktop/shell/orion-shell/src/kwinwindows.cpp src/windowtracker.cpp` → `5ca9b44`.
- `findstr` sobre `docs/**/*.md` por `kwinwindows|windowtracker` → `docs/desktop/kwin-window-tracking.md`
  y `docs/evidence/desktop-mvp/p6-dock/README.md`.
- `python -m unittest discover tests` → **`Ran 294 tests in 76.609s` / `OK (skipped=10)`** (exit=0).
  El `DESKTOP-MVP-STATUS.md` sigue declarando `Ran 216 tests`: stale confirmado, +78 tests desde
  el 2026-12-02.

**Archivos creados.**

- `docs/roadmap/ORION-AUTONOMOUS-MISSION.md` (estado, clasificación de 42 ítems, fases §4–§13,
  backlog T1–T15 con dependencias, bloqueos, riesgos, próxima tarea).
- `docs/roadmap/ORION-AUTONOMOUS-LOG.md` (esta entrada).

**Archivos modificados en `DESKTOP-MVP-STATUS.md`.** Ninguno: las correcciones se documentan en el
capítulo §2 de `ORION-AUTONOMOUS-MISSION.md` como tabla de diff, para no reescribir el informe
histórico sin una corrida de verificación que respalde los números nuevos.

**Próximos pasos.**

1. **T1 — captura in-guest del Dock con una ventana real** (`mvp-run-one.sh` + `orion-p5-visual.service`):
   sin dependencias, cierra la deuda de evidencia de §2 y §6, y si falla entrega el diagnóstico de T2.
2. **T2 — causa raíz de `session=DOWN`** (el guest cae a `fbcon` ~1 min después de arrancar la sesión).
3. **T3 — regenerar `DESKTOP-MVP-STATUS.md`** con el conteo real de la suite vigente.
4. Limpieza de los archivos basura de la raíz (`$LOG` rastreado, `$M`, `tools/graphical/C?`).
