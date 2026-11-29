# ORION OS — Arquitectura de Seguridad

- **Versión:** 1.0 (Fase 1)
- **Alcance:** modelo de amenazas, fronteras de confianza y controles por capa. Ningún control de este documento se considera "implementado" hasta tener verificación registrada.

## 1. Principios

1. **Seguridad por diseño:** el modelo de permisos se define antes de implementar componentes.
2. **Mínimo privilegio:** cada servicio corre con el usuario y las capacidades mínimas necesarias; nada corre como root si puede evitarlo.
3. **Superficie explícita:** todo canal de entrada (D-Bus, sockets, archivos, red) está declarado y validado.
4. **Integridad verificable:** arranque, actualizaciones y artefactos se verifican con firma o checksum antes de ejecutarse.
5. **Privacidad por defecto:** sin telemetría ni acceso remoto de IA sin consentimiento explícito.
6. **Falla cerrada:** ante duda de autorización, se deniega.

## 2. Fronteras de confianza

| Frontera | Cruza | Control |
| --- | --- | --- |
| UEFI → cargador | Imagen de arranque | Secure Boot / firmas |
| Kernel → userspace | syscalls, módulos | Configuración de kernel, firma de módulos |
| Servicios → servicios | D-Bus | Políticas de bus + Polkit |
| Shell → servicios | D-Bus | Interfaces mínimas, validación de argumentos |
| Apps → sistema | Flatpak portals / D-Bus | Sandbox y permisos por portal |
| IA → sistema | D-Bus `os.orion.AI1` | Capacidades declaradas + consentimiento |
| Red → sistema | servicios de red | Firewall, bind explícito, TLS |

## 3. Modelo de permisos

- **Servicios del sistema:** unidades systemd con usuario dedicado, `NoNewPrivileges=yes`, `ProtectSystem=strict`, `PrivateTmp=yes` y `RestrictAddressFamilies` acotado.
- **Operaciones privilegiadas:** acción Polkit por operación (`os.orion.<dominio>.<accion>`), con mensaje y nivel de autorización definidos.
- **Aplicaciones de usuario:** sandbox Flatpak con permisos declarados en el manifiesto; ningún acceso amplio al sistema por defecto.
- **ORIÓN AI:** cada capacidad (leer archivos, ejecutar comandos, acceder a red, modificar configuración) es un permiso granular revocable; el usuario audita y revoca desde el centro de control. Las acciones sensibles requieren confirmación explícita por invocación o por sesión, según política elegida.

## 4. IA: reglas específicas

1. ORIÓN AI no recibe credenciales del sistema; opera con tokens propios de alcance limitado.
2. Toda acción con efecto sobre el sistema genera entrada de auditoría (quién, qué, cuándo, resultado).
3. Los modelos remotos se declaran y se habilitan por el usuario; las claves viven en el llavero del sistema, nunca en configuración versionada.
4. Contenido que entra al contexto del modelo se minimiza; datos sensibles se redactan antes de salir del equipo.

## 5. Cadena de suministro

| Aspecto | Política |
| --- | --- |
| Procedencia de dependencias | Sólo repositorios oficiales de Ubuntu, upstreams verificados o código propio. Toda dependencia nueva requiere justificación en el PR. |
| Registro de versiones | Versiones fijadas en manifiestos; archivos de bloqueo cuando el ecosistema lo permita. |
| Licencias | Revisión obligatoria de compatibilidad con Apache-2.0 antes de incorporar. |
| Escaneo de secretos | `validate_repo.py` bloquea patrones de credenciales en el árbol; CI lo ejecuta en cada cambio. |
| Auditoría de dependencias | Revisión periódica de vulnerabilidades conocidas en dependencias fijadas. |
| SBOM | Generación prevista al existir artefactos compilados (Fase 2 en adelante). |
| Verificación de artefactos | Checksums y firmas para imágenes y paquetes publicados. |
| Scripts externos | No se descargan ni ejecutan sin inspección previa y registro de su origen. |

## 6. Arranque seguro

- UEFI con Secure Boot habilitado en hardware objetivo cuando el firmware lo permita.
- Módulos fuera de árbol (por ejemplo NVIDIA propietario) firmados o gestionados con MOK documentado.
- Estado de Secure Boot reportado por el sistema y visible en el centro de control.
- Arranque medido (TPM) evaluado como decisión pendiente; no prometido en Fase 1.

## 7. Actualizaciones y recuperación

- Canales separados (`stable`, `testing`) con metadatos firmados.
- Verificación de firma y checksum antes de aplicar.
- Mecanismo de rollback: pendiente de decisión (ver `docs/decisions/` y MASTER-ARCHITECTURE §7).
- Una actualización fallida no debe dejar el sistema inarrancable ni perder datos de usuario.

## 8. Gestión de vulnerabilidades

- Reporte privado según [`SECURITY.md`](../../SECURITY.md).
- Objetivo de respuesta: acuse en 72 h, triage en 7 días, corrección según severidad.
- Divulgación coordinada con crédito al reportero si lo desea.

## 9. Estado real en Fase 3

Controles tal como están implementados y verificados hoy (detalle y evidencias
en `docs/development/SECURITY-TESTING.md`):

| Control | Estado | Evidencia |
| --- | --- | --- |
| Firewall por perfil (nftables, política `drop`) | **Implementado y verificable** | `nftables-{desktop,server}.nft` + `verify-installed-system.sh` |
| AppArmor habilitado | **Implementado** (verificación condicionada al kernel) | `aa-status` en el sistema instalado; `SKIPPED` si el kernel no lo soporta |
| Sysctl endurecido | **Implementado y verificado** | `99-orion-hardening.conf` + lectura de `/proc/sys` |
| Privilegios (`sudo` con contraseña, auditado) | **Implementado y verificado** | `/etc/sudoers.d/orion` + journal |
| Política de actualizaciones | **Implementado**; cadena firmada y rollback **no** | `unattended-upgrades` + política de ventana |
| SSH endurecido (`PermitRootLogin no`, `AllowGroups sudo`) | **Implementado y verificado** | `sshd-orion.conf` + `sshd -T`; Desktop sin SSH |
| Manejo de contraseña del instalador | **Implementado y verificado** | `chpasswd` por pipe; el log E2E se escanea buscando el secreto |
| Guardas destructivas del instalador | **Implementado y verificado** | `guard_target`/`confirm_destructive` + pruebas unitarias |
| Secure Boot / firma de módulos | Pendiente de validación en hardware | No se promete |
| Cifrado de disco, rollback/snapshots | No implementados | No se declaran |
| ISO firmada y SBOM | Pendiente | Sin artefacto publicable |

## 10. Documentos de fase

- `docs/architecture/INSTALLER-ARCHITECTURE.md` — flujo, particiones y guardas del instalador.
- `docs/development/INSTALLATION-GUIDE.md` — uso de `installer/orion-install.sh` y verificación posterior.
- `docs/development/SECURITY-TESTING.md` — cómo se comprueba cada control.
- `docs/decisions/ADR-0004-installer.md` y `ADR-0005-security-baseline.md` — decisiones y límites.

## 11. Estado real en Fase 1

| Control | Estado |
| --- | --- |
| Escaneo de secretos en CI | **Implementado** (`tools/testing/validate_repo.py` + workflow) |
| `.gitignore` de artefactos y credenciales | Implementado |
| Modelo de permisos de servicios | Documentado, no implementado (no hay servicios aún) |
| Permisos de IA | Documentado, no implementado |
| Secure Boot / firma de módulos | Pendiente de validación en hardware |
| SBOM y firma de artefactos | Pendiente (sin artefactos compilados) |

No se declara ningún control como activo sin evidencia de verificación en este repositorio.
