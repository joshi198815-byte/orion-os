# ORION OS — Informe de auditoría de la Fase 4 (ETAPA 0)

Fecha de auditoría: implementación de la Fase 4
Ámbito: repositorio completo antes de tocar la capa gráfica.

---

## 1. Arquitectura real encontrada

| Área | Estado auditado | Ubicación |
|---|---|---|
| Monorepo + docs canónicos | Fases 1–3 cerradas, ADR-0001…0005 | `docs/` |
| Imagen base + rootfs | Build por `mmdebstrap`/debootstrap con listas de paquetes | `platform/system-base/config/`, `tools/build/` |
| Imagen de disco | GPT + QEMU, verificador propio | `tools/build/build-disk-image.sh`, `verify-image.sh` |
| Instalador | Perfiles desktop/server, particionado, hardening | `installer/`, ADR-0004 |
| Seguridad base | nftables, sysctl, sshd | `platform/system-base/config/security/`, ADR-0005 |
| Pruebas | suite unittest + validador de estructura + E2E QEMU | `tests/unit/`, `tools/testing/` |
| CI | GitHub Actions existente | `.github/workflows/ci.yml` |

No existía ninguna capa gráfica: `desktop/` solo contenía los paquetes de marca
sin explotar. No había compositor, sesión, shell ni dependencias Qt declaradas.

## 2. Mecanismo de arranque y de imágenes

- Arranque por BIOS/UEFI vía QEMU sobre la imagen generada por
  `tools/build/run-qemu.sh`.
- Rootfs reproducible generado por `tools/build/build-base-image.sh` a partir de
  listas de paquetes; publicación por `rsync` con reintento para evitar
  `code 24` cuando el rootfs se publica mientras se copia.
- Verificación de imagen con `tools/build/verify-image.sh` y E2E de instalación
  con `tools/build/e2e-install.sh`.

## 3. Baseline de pruebas (antes de la Fase 4)

| Prueba | Comando | Resultado |
|---|---|---|
| Suite unitaria | `python3 -m unittest discover -s tests -t .` | 59 OK (baseline registrado al iniciar la fase) |
| Validador de estructura | `python3 tools/testing/validate_repo.py` | 7/7 categorías PASS |
| E2E de instalación | `tools/build/e2e-install.sh` (QEMU, WSL) | ejecutado en Fase 3; ver `PHASE3-AUDIT-REPORT.md` |

## 4. Dependencias y riesgos detectados

| Riesgo | Impacto | Mitigación aplicada |
|---|---|---|
| Sin GPU/aceleración en el entorno de build (Windows + WSL) | imposible validar sesión real | pruebas automatizadas + verificación estática del rootfs; sesión real reportada BLOCKED |
| Qt 6 / KWin no instalados en el host de desarrollo | no se puede compilar el shell fuera del rootfs | compilación dentro del chroot (`install-graphical.sh`) con paquetes del rootfs |
| Assets de marca sin ruta de instalación | shell sin identidad ORION | `tools/graphical/assets.map` + validación de existencia |
| Riesgo de escalado de privilegios desde la UI | brecha de seguridad | shell sin `system`/`popen`/`sudo`/`pkexec`, rechazo de root, logind/Polkit para operaciones privilegiadas |
| Arranque gráfico que bloquee el sistema | pérdida de consola | target gráfico nunca default; fallback con log y reintentos acotados |

## 5. Plan de integración aprobado

1. Declarar dependencias gráficas en `platform/system-base/config/packages-graphical.txt`
   e integrarlas al build (`ORION_WITH_GRAPHICAL`).
2. Implementar `orion-shell` en Qt 6/QML reutilizando el brand kit y el Desktop
   Visual Final, sin crear assets nuevos.
3. Configurar KWin (reglas y script) y la sesión systemd con ruta de recuperación.
4. Instalar todo dentro del rootfs con un script idempotente y verificarlo.
5. Añadir pruebas automatizadas y documentación canónica; no duplicar documentos.
