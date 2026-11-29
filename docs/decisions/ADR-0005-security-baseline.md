# ADR-0005 — Línea base de seguridad por perfil, con comprobación obligatoria

- **Estado:** Aceptado
- **Fecha:** 2026-11-29
- **Decisores:** Arquitectura ORION OS
- **Reemplaza a:** ninguno

## Contexto

La Fase 3 exige que el sistema instalado tenga una línea base de seguridad: firewall,
AppArmor, parámetros de kernel, política de privilegios, de actualizaciones y de
SSH. La regla de aceptación es dura: *si un control está configurado pero no
comprobado, no puede declararse implementado*. Además existe un perfil Desktop
(estación de trabajo, SSH apagado) y uno Server (SSH expuesto, puertos
declarados), y no se pueden prometer Secure Boot ni cifrado.

## Problema

¿Se aplica una única configuración endurecida para todos los perfiles, se delega
en un framework externo (CIS/OpenSCAP), o se define una línea base propia por
perfil con comprobación integrada?

## Opciones evaluadas

| Opción | Ventajas | Costos | Riesgos |
| --- | --- | --- | --- |
| A. Línea base propia por perfil, con comprobación | Control exacto de qué se aplica; cada control tiene su prueba; sin dependencias pesadas; perfiles como datos | Hay que mantener reglas y pruebas | Cobertura menor que un benchmark completo |
| B. Configuración única para todos los perfiles | Simple | Desktop quedaría con SSH abierto o Server sin SSH; inaceptable | Contradice los requisitos de §5 |
| C. Adoptar OpenSCAP/CIS con perfiles | Estándar reconocido, cobertura amplia | Reporta hallazgos pero no aplica; integración y volumen de contenido grandes; difícil de verificar por control en la E2E | Falsa sensación de cumplimiento si no hay remediación verificada |

## Decisión

Se define una **línea base propia**, declarativa y aplicada por
`installer/lib/hardening.sh` a partir de:

- `platform/system-base/config/security/nftables-{desktop,server}.nft`
  (política `drop` por defecto; sólo los puertos declarados),
- `nftables.service`, `apparmor.service`,
- `99-orion-hardening.conf` (sysctl),
- `sshd-orion.conf` (`PermitRootLogin no`, `AllowGroups sudo`, sin contraseñas
  vacías),
- política de privilegios (grupo `sudo` con contraseña, `sudo` auditado) y de
  actualizaciones (ventana y `unattended-upgrades`).

Cada control se aplica **y se comprueba**; `tools/build/verify-installed-system.sh`
reporta `PASS`/`FAIL`/`SKIPPED` por control y un `SKIPPED` nunca cuenta como
`PASS`. El instalador publica el resultado en el resumen final.

Queda fuera: certificación CIS/STIG, Secure Boot y cifrado de disco (no
validados en esta fase; no se prometen).

## Consecuencias

**Positivas**

- Los perfiles Desktop/Server cambian política de red y SSH sin bifurcar código.
- Cada afirmación de seguridad es rastreable a una prueba concreta.
- Un host sin soporte de AppArmor produce `SKIPPED` explícito en lugar de un
  falso `PASS`.

**Negativas y mitigaciones**

| Consecuencia | Mitigación |
| --- | --- |
| Cobertura menor que un benchmark completo | Se documenta el alcance y se deja la puerta abierta a sumar OpenSCAP como verificación adicional, sin reemplazar las pruebas por control |
| Riesgo de deriva entre `.conf` del repo y sistema instalado | `verify-installed-system.sh` lee el estado efectivo del sistema instalado, no el archivo del repo |
| Reglas nftables por perfil pueden quedar obsoletas | Las pruebas unitarias verifican política `drop` y puertos declarados en ambos perfiles |

## Verificación

- `tests/unit/test_installer.py`: valida política `drop`, ausencia de
  `PermitEmptyPasswords yes`, ausencia de valores peligrosos en sysctl, y que
  Desktop y Server difieran.
- `tools/build/verify-installed-system.sh`: comprueba en el sistema instalado
  `nft list ruleset`, `aa-status`, valores de `/proc/sys`, `/etc/sudoers.d/`,
  `sshd -T` y estado de unidades; sale ≠ 0 con `FAIL`/`BLOCKED`.
- `tools/build/e2e-install.sh`: ejecuta esa verificación sobre el disco instalado
  y además escanea el log buscando la contraseña de prueba.

## Referencias

- `docs/architecture/SECURITY-ARCHITECTURE.md`
- `docs/development/SECURITY-TESTING.md`
- `docs/architecture/INSTALLER-ARCHITECTURE.md` §6
- ADR-0004
- FASE3 §4, §5, §9
