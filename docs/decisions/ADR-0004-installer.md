# ADR-0004 — Instalador propio sobre parted/sgdisk y debootstrap

- **Estado:** Aceptado
- **Fecha:** 2026-11-29
- **Decisores:** Arquitectura ORION OS
- **Reemplaza a:** ninguno

## Contexto

La Fase 2 entrega un rootfs y una imagen de disco armadas por scripts
(`tools/build/*`). La Fase 3 exige un instalador que escriba un disco virtual
desechable, instale el sistema, lo deje arrancable por UEFI y aplique una línea
base de seguridad verificable. No hay instalador previo, ni obligación de
compatibilidad con uno.

Las restricciones reales (FASE3 §10) son: no crear un particionador propio, no
tocar discos físicos, no ejecutar instalaciones reales, no prometer Secure Boot
ni cifrado, y no ocultar pruebas omitidas. El entorno de desarrollo es WSL2,
donde `udev`/partscan de loops no es fiable.

## Problema

¿Se escribe un instalador propio o se reutiliza/subclasea uno existente
(Subiquity, Calamares, `debian-installer`)?

## Opciones evaluadas

| Opción | Ventajas | Costos | Riesgos |
| --- | --- | --- | --- |
| A. Script bash propio sobre `parted`/`sgdisk`/`debootstrap`/`grub-install` | Control total de las guardas destructivas y de la comprobación de seguridad; auditable; reutiliza el mismo mecanismo de loop con `offset`/`sizelimit` que ya usa `build-disk-image.sh`; sin dependencias gráficas | Hay que mantener el código; sólo cubre el caso de disco virtual | Duplicar lógica de la Fase 2 (mitigado reutilizando payload y convenciones de etiquetas) |
| B. Subiquity (Ubuntu Server Installer) | Probado en hardware real; mantenido aguas arriba | Muy acoplado a snapd y a la ISO de Ubuntu; automatización por `autoinstall` sólo parcialmente compatible; difícil de instrumentar por control | Deriva de versión; difícil de correr en WSL2 sin ISO completa |
| C. Calamares | Modular, con GUI | Framework de instalación genérico: habría que escribir módulos propios igualmente; entorno gráfico necesario | Superficie y dependencias grandes para el alcance de la fase |

## Decisión

Se implementa un **instalador propio en bash** (`installer/orion-install.sh` +
`installer/lib/*.sh`) que:

- sólo escribe archivos de imagen o `/dev/loopN`, con guardas destructivas
  explícitas (`guard_target`, `confirm_destructive`) y `--disk`/`--yes`
  obligatorios;
- delega el particionado en `sgdisk`/`parted`, el formateo en
  `mkfs.*`/`mkswap`, la identidad en `chroot` + `useradd`/`chpasswd` y el
  arranque en `grub-install --removable`;
- monta cada partición con un loop de `offset`/`sizelimit` derivado de la GPT
  real (mismo patrón que la Fase 2), evitando depender de partscan;
- aplica el endurecimiento desde `installer/lib/hardening.sh`, que instala y
  **comprueba** cada control (ver ADR-0005).

Queda explícitamente fuera: instalación en hardware físico, Secure Boot,
cifrado de disco, rollback, y cualquier particionador/flujo gráfico propio.

## Consecuencias

**Positivas**

- Las guardas destructivas se pueden probar unitariamente (patrones aceptados,
  ausencia de selección automática, exigencia de confirmación).
- El flujo completo es automatizable y reproducible en WSL2/QEMU, lo que hace
  posible la prueba E2E con segundo arranque.
- Los perfiles Desktop/Server son datos (`installer/profiles/*.conf`), no código
  bifurcado; agregar un perfil no requiere tocar la lógica.

**Negativas y mitigaciones**

| Consecuencia | Mitigación |
| --- | --- |
| No sirve para hardware real todavía | Se documenta la limitación y el camino de migración (integrar un instalador de hardware sobre estos mismos contratos) |
| Duplicación parcial con `tools/build/build-disk-image.sh` | Ambos comparten el mecanismo de loop por offsets; la lógica común vive en librerías separadas por responsabilidad |
| Bash es frágil ante errores silenciosos | `set -euo pipefail` en todas las entradas y librerías; todo fallo pasa por `die()` con código ≠ 0 |

## Verificación

- `python -m unittest discover -s tests/unit -t .` → `tests/unit/test_installer.py`
  comprueba guardas, contraseñas, perfiles, políticas y contratos de scripts.
- `tools/testing/run-checks.sh` corre la suite completa más
  `validate_repo.py`.
- `tools/build/e2e-install.sh` instala sobre un disco desechable y arranca el
  sistema instalado en QEMU; sale 0 sólo con todos los pasos obligatorios en
  `PASS`, y la secuencia GRUB → kernel → systemd → login queda en el log.

## Referencias

- `docs/architecture/INSTALLER-ARCHITECTURE.md`
- `docs/development/INSTALLATION-GUIDE.md`
- `docs/development/SECURITY-TESTING.md`
- ADR-0003 (herramienta de bootstrap)
- FASE3 §2, §3, §9, §10
