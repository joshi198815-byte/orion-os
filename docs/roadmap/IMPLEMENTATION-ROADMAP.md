# ORION OS — Roadmap de Implementación

- **Versión:** 1.0 (Fase 1)
- **Regla del roadmap:** una fase no empieza sin aceptación explícita de la anterior. Cada fase termina con criterios PASS/FAIL/BLOCKED verificados, no con porcentajes estimados.

## Resumen de fases

| # | Fase | Resultado esperado | Estado |
| --- | --- | --- | --- |
| 1 | Project Foundation | Repositorio, estándares, documentación y validación automatizada | **Completada** |
| 2 | Base Image | Imagen base ORION arrancable en VM con perfil mínimo | **Completada** (rootfs + imagen GPT/UEFI con arranque validado) |
| 3 | Boot & Graphics Session | Arranque UEFI validado y sesión gráfica Wayland mínima | **Parcial**: arranque UEFI validado; sesión gráfica no iniciada |
| 4 | ORION Shell Prototype | Shell propio (Qt 6/QML) sobre el compositor candidato | No iniciada |
| 5 | System Services | Servicios ORION (hardware, red, energía, updates, seguridad) | No iniciada |
| 6 | Installer | Instalador UEFI con perfiles Desktop/Server y recuperación | **Implementada** (instalador + perfiles + hardening verificado); sin recuperación/rollback |
| 7 | ORIÓN AI | Asistente integrado con permisos y auditoría | No iniciada |
| 8 | Server Profile | Perfil servidor endurecido y administrable | No iniciada |
| 9 | Security & Updates | Cadena de actualización firmada, rollback, hardening | No iniciada |
| 10 | Integration & First Release | Pruebas integrales, matriz de hardware, primera versión publicable | No iniciada |

> Mapeo con los documentos de fase: `FASE2.md` corresponde a la Fase 2 de este
> roadmap (base image) y `FASE3.md` aporta el instalador y la línea base de
> seguridad, que aquí corresponden a la Fase 6 más la parte de hardening de la
> Fase 9. Los estados se registran por criterio verificado, no por porcentaje.

---

## Fase 1 — Project Foundation

**Objetivo:** dejar la base de ingeniería del proyecto.

**Entregables:** monorepositorio con estructura por dominio; documentación obligatoria (arquitectura, desarrollo, ADR, roadmap); estándares de código y Git; `.gitignore`, `VERSION` 0.1.0, `CHANGELOG.md`; diagnóstico de entorno real; `tools/testing/validate_repo.py`; pruebas del repositorio; CI de GitHub Actions; informe de auditoría de la fase.

**Criterios de aceptación:** estructura completa validada por script; documentación obligatoria presente y no genérica; validación y pruebas en verde; entorno inspeccionado y documentado con versiones; sin secretos en el árbol; ningún componente inexistente declarado como compilando.

**Riesgos:** toolchain ausente en el host (gcc/clang/CMake/Qt/QEMU) — documentado como riesgo y no bloqueante para esta fase.

---

## Fase 2 — Base Image

**Objetivo:** construir una imagen base ORION mínima y reproducible que arranque en VM.

**Alcance:** selección y validación de la base Ubuntu 26.04 LTS (o alternativa justificada por ADR); lista de paquetes base; configuración de kernel y módulos para el hardware objetivo; construcción de imagen por pipeline reproducible; arranque UEFI en QEMU/OVMF.

**Entregables:** definición de imagen versionada, script de build reproducible, imagen arrancable en VM, documentación de la lista de paquetes y del proceso.

**Criterios de aceptación:** imagen construida desde árbol limpio con un comando; arranque UEFI en QEMU hasta consola usable; `systemd-analyze` con tiempos registrados; ninguna modificación manual dentro de la imagen.

**Depende de:** Fase 1 aceptada; decisión de base tecnológica validada (ADI/ADR).

---

## Fase 3 — Boot & Graphics Session

**Objetivo:** arranque UEFI completo y sesión gráfica Wayland mínima propia.

**Alcance:** GRUB y entradas UEFI; initramfs; Secure Boot (validación o decisión documentada); gestor de sesión ORION; sesión Wayland con el compositor candidato; XWayland; audio (PipeWire) y red (NetworkManager) operativos en sesión.

**Entregables:** pipeline de arranque reproducible, sesión gráfica mínima con cliente de prueba, logs de arranque y de sesión, documentación del flujo de arranque.

**Criterios de aceptación:** arranque y login en VM con UEFI; sesión Wayland estable 30 min sin crash; audio y red funcionales; suspensión probada en hardware físico (o declarada BLOCKED con motivo).

---

## Fase 4 — ORION Shell Prototype

**Objetivo:** prototipo funcional del shell propio.

**Alcance:** prototipo de compositor con KWin (validación de la decisión); estructura Qt 6/QML del shell (barra de estado, dock, launcher, notificaciones, centro de control); token system visual; medición de rendimiento y consumo; interfaz C++↔QML documentada.

**Entregables:** shell ejecutable en la sesión de la Fase 3, mediciones de rendimiento, ADR de compositor resultante (aceptar/reemplazar KWin con evidencia).

**Criterios de aceptación:** shell usable como sesión diaria de prueba (abrir apps, cambiar espacios, notificaciones); sin fugas de memoria en 2 h de uso; latencia de interacción medida; decisión de compositor registrada en ADR.

**Estado real (implementación Fase 4):** código, dependencias, sesión, configuración de KWin y assets entregados; suite y validador en verde; ADR-0006 registrado. La sesión gráfica real en QEMU queda BLOCKED por falta de aceleración gráfica en el host de desarrollo. Notificaciones, centro de control, mediciones de rendimiento y prueba de fugas siguen pendientes: ver `docs/roadmap/PHASE4-FINAL-REPORT.md` y `docs/roadmap/PHASE4-TECH-DEBT.md`.

---

## Fase 5 — System Services

**Objetivo:** servicios ORION con contratos estables.

**Alcance:** servicios de hardware, red, energía, actualizaciones y seguridad sobre D-Bus; políticas Polkit por operación; persistencia declarada por servicio; pruebas de integración por contrato.

**Entregables:** servicios con interfaces `os.orion.*` versionadas, pruebas de integración, documentación de cada contrato y su modelo de permisos.

**Criterios de aceptación:** cada servicio arranca con systemd, sobrevive reinicio, expone errores tipados y pasa sus pruebas de integración; ninguna operación privilegiada sin Polkit; el shell consume sólo interfaces documentadas.

---

## Fase 6 — Installer

**Objetivo:** instalador UEFI con perfiles Desktop y Server.

**Alcance:** selección de backend (ADR pendiente); particionado guiado y manual; instalación en VM y hardware; verificación de imagen; modo recuperación.

**Entregables:** instalador ejecutable, imagen instalable, documentación de recuperación y de requisitos de firmware.

**Criterios de aceptación:** instalación limpia en VM UEFI sin intervención manual; arranque posterior correcto; reinstalación y recuperación tras fallo simulado; ningún dato de usuario destruido sin confirmación explícita.

---

## Fase 7 — ORIÓN AI

**Objetivo:** asistente integrado con modelo de permisos.

**Alcance:** especificación de API en `ai/interfaces`; core de orquestación; permisos granulares con consentimiento y auditoría; integración con shell y servicios; soporte local y remoto opcional.

**Entregables:** documentación de API, implementación de core y permisos, panel de control de capacidades, registro de auditoría.

**Criterios de aceptación:** el sistema opera completo con IA deshabilitada; cada acción sensible requiere autorización y queda auditada; ninguna credencial del sistema expuesta al modelo; pruebas de revocación de permisos.

---

## Fase 8 — Server Profile

**Objetivo:** perfil ORION Server listo para administración.

**Alcance:** preset de instalación servidor (sin escritorio por defecto); hardening base; administración remota (SSH y herramientas); contenedores/virtualización según decisión; monitoreo y logs.

**Entregables:** preset de servidor, guía de hardening, procedimiento de administración remota, pruebas de instalación desatendida.

**Criterios de aceptación:** instalación desatendida reproducible; servicios base monitoreados; hardening verificado con checklist; administración remota funcionando sin escritorio presente.

---

## Fase 9 — Security & Updates

**Objetivo:** ciclo de actualización seguro con recuperación.

**Alcance:** decisión e implementación de rollback; metadatos y paquetes firmados; canales `stable`/`testing`; SBOM de artefactos; escaneo continuo de vulnerabilidades; Secure Boot y firma de módulos en hardware real.

**Entregables:** pipeline de actualización firmado, mecanismo de rollback probado, SBOM publicado, procedimiento de respuesta a vulnerabilidades operativo.

**Criterios de aceptación:** actualización aplicada y revertida en VM sin dejar sistema inarrancable; imágenes y paquetes verificados por firma; SBOM generado por build; auditoría de dependencias sin críticos abiertos sin documentar.

---

## Fase 10 — Integration & First Release

**Objetivo:** primera versión publicable con evidencia.

**Alcance:** pruebas integrales de escritorio y servidor; matriz de hardware física con el protocolo de `HARDWARE-COMPATIBILITY.md`; documentación de usuario; proceso de release y firma de artefactos; criterios de calidad cerrados.

**Entregables:** ISO firmada, matriz de compatibilidad poblada con evidencia, notas de release, guía de instalación y de recuperación.

**Criterios de aceptación:** instalación y uso diario en al menos N equipos físicos con resultados registrados; sin defectos críticos abiertos; actualización y rollback probados en hardware real; todo criterio de las fases 1–9 en PASS o con desviación aprobada por ADR.

---

## Reglas de gobernanza del roadmap

1. Cambiar el alcance de una fase requiere ADR y aprobación explícita.
2. Un criterio BLOCKED se documenta con motivo y plan, nunca se marca como PASS.
3. No se avanza de fase sin aceptación registrada de la anterior.
4. Los porcentajes de progreso no se usan: el estado es por fase y por criterio.
