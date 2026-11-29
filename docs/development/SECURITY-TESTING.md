# ORION OS — Pruebas de seguridad

- Aplica a: Fase 3 (instalador + línea base)
- Automatización: `tools/testing/run-checks.sh`, `tools/build/e2e-install.sh`
- Política: un control configurado pero no comprobado **no** se declara implementado

## 1. Niveles de prueba

| Nivel | Herramienta | Requiere | Qué demuestra |
|-------|-------------|----------|----------------|
| Estático | `tests/unit/test_installer.py` | Python | contratos de los scripts y de la configuración |
| Repo | `tools/testing/validate_repo.py` | Python | estructura, docs, secretos, suite completa |
| Sistema | `tools/build/verify-installed-system.sh` | root + disco instalado | cada control en el sistema instalado |
| Extremo a extremo | `tools/build/e2e-install.sh` | root + QEMU + OVMF | instalación y **segundo arranque** reales |

Un `SKIPPED` no es `PASS`. `verify-installed-system.sh` sale distinto de 0 si
hay algún `FAIL` o `BLOCKED`; `e2e-install.sh` sólo sale 0 si todos los pasos
obligatorios son `PASS`.

## 2. Controles y su comprobación

### 2.1 Firewall

- **Configurado:** `platform/system-base/config/security/nftables-{desktop,server}.nft`
  instalado como `/etc/nftables.conf`, `nftables.service` habilitado.
- **Comprobado:** `nft list ruleset` en el sistema instalado; la política por
  defecto de `input`/`forward` debe ser `drop` y sólo deben aparecer los puertos
  declarados por el perfil.
- **Falla si:** la política es `accept`, el ruleset está vacío o el servicio no
  está activo.

### 2.2 AppArmor

- **Configurado:** `apparmor` instalado, `apparmor.service` habilitado.
- **Comprobado:** `aa-status` con el módulo cargado y al menos un perfil en
  modo *enforce*.
- **Limitación:** si el kernel del host de prueba no soporta AppArmor, el
  resultado es `SKIPPED` (nunca `PASS`), y la fase lo reporta así.

### 2.3 Sysctl

- **Configurado:** `99-orion-hardening.conf`.
- **Comprobado:** lectura de `/proc/sys/...` de cada clave declarada
  (por ejemplo `kernel.kptr_restrict`, `net.ipv4.conf.all.rp_filter`).
- **Falla si:** el valor efectivo difiere del declarado.

### 2.4 Privilegios

- **Configurado:** grupo `sudo` con contraseña obligatoria, `sudo` auditado en
  el journal, sin shell root interactiva por defecto.
- **Comprobado:** `/etc/sudoers.d/orion` sin `NOPASSWD`, usuario inicial
  presente en el grupo `sudo`, contraseña de root bloqueada.
- **Falla si:** aparece `NOPASSWD` o el usuario no está en `sudo`.

### 2.5 SSH

- **Configurado:** `sshd-orion.conf` (`PermitRootLogin no`, `AllowGroups sudo`,
  sin `PermitEmptyPasswords yes`). Desktop deja SSH deshabilitado.
- **Comprobado:** `sshd -T` en el sistema instalado; el perfil Desktop no debe
  tener `ssh.service` activo.
- **Falla si:** root puede loguearse, hay contraseñas vacías o Desktop expone
  el puerto 22.

### 2.6 Manejo de contraseñas

- La contraseña se entrega por `chpasswd` en un pipe (`printf '%s:%s\n'`), nunca
  como argumento de proceso ni en el log.
- **Comprobado (estático):** el test verifica que no exista `-p <password>` ni
  escritura en archivos, y que el log del instalador no contenga el valor.
- **Comprobado (E2E):** el log completo de `e2e-install.sh` se escanea buscando
  la contraseña de prueba; encontrarla es `FAIL`.

### 2.7 Operaciones destructivas

- `guard_target` rechaza discos físicos y selecciones ambiguas.
- **Comprobado:** pruebas unitarias sobre los patrones aceptados, más la
  ausencia de selección automática de disco. En la E2E, el destino siempre es
  un archivo de imagen creado con `truncate -s`.

## 3. Ejecución

```bash
bash tools/testing/run-checks.sh                 # estático + repo
sudo tools/build/verify-installed-system.sh --disk <disco>
sudo tools/build/e2e-install.sh                  # completo, con QEMU
```

## 4. Evidencias

Cada ejecución produce un log con el estado por paso. Un informe de auditoría de
la fase debe incluir:

- salida de `run-checks.sh` (conteo de pruebas y resultado del validador);
- tabla de controles de `verify-installed-system.sh` (`PASS`/`FAIL`/`SKIPPED`);
- secuencia de arranque capturada por `e2e-install.sh` (GRUB → kernel →
  systemd → login) y su código de salida.

Las pruebas que no puedan ejecutarse se documentan como `SKIPPED` con el motivo
y la limitación asociada; no se omiten del informe.
