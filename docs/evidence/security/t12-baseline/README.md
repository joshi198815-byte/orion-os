# T12 — baseline de seguridad in-guest (evidencia)

Baseline automatizado que corre **dentro** del guest ORION y emite `PASS`/`FAIL`/`SKIP`
por control con la evidencia literal (comando + salida).

## Artefactos

| Archivo | Rol |
|---|---|
| `tools/lab/guest-t12-security-baseline.sh` | El baseline. **Read-only**: sólo lee (`/proc/sys`, `nft list`, `sshd -T`, `ss`, `/etc/passwd`, `/etc/shadow`). No instala, no habilita servicios, no escribe sysctl. `--serial` duplica la salida en `/dev/console`. |
| `tools/lab/t12-run-baseline.sh` | Runner: inyecta el baseline + su unit en la copia de trabajo, arranca el guest con el pipeline de laboratorio, recupera el log y refresca el sidecar sha. |
| `platform/system-base/config/security/` | Configuración **declarada** del repo (nftables desktop/server, `99-orion-hardening.conf`, `sshd-orion.conf`) que el baseline verifica contra el sistema real. |
| `tests/unit/test_security_baseline.py` | Contrato estático: sintaxis, read-only, los 12 control IDs, formato de salida, sshd ausente ⇒ SKIP (nunca PASS), coherencia del resumen y de la evidencia recuperada. |
| `guest-t12.txt` | Log del guest de la última corrida (lo que el sistema reporta, sin retocar). |

## Controles

| ID | Control | Criterio |
|---|---|---|
| FW-01 | nftables | ruleset cargado y cadena con `hook input ... policy drop` |
| SSH-01 | sshd | `sshd -T`: `PermitRootLogin no`, `PasswordAuthentication no`, `PermitEmptyPasswords no`; sshd ausente ⇒ `SKIP` con motivo |
| SYS-01 | `kernel.randomize_va_space` | `= 2` |
| SYS-02 | `fs.protected_hardlinks` | `= 1` |
| SYS-03 | `fs.protected_symlinks` | `= 1` |
| SYS-04 | `kernel.dmesg_restrict` | `= 1` |
| SYS-05 | `net.ipv4.conf.all.rp_filter` | `= 1` |
| USR-01 | UID 0 | sólo `root` |
| USR-02 | grupos/shells | miembros de `sudo`/`wheel` listados; cuentas con shell de login; sin contraseñas vacías |
| NET-01 | listeners | `ss -tulnp` clasificado contra ALLOW (sshd/dns/dhcp/loopback); inesperado ⇒ FAIL con el proceso |
| SEC-01 | `/etc/shadow` | modo `0640` o más restrictivo, `root:shadow` |
| SEC-02 | `/etc/ssl/private` | claves privadas sin acceso para `otros`; directorio vacío ⇒ `SKIP` |

Salida por control: `T12|<ID>|<PASS|FAIL|SKIP>|<detalle>` y cierre
`T12_TOTAL= T12_PASS= T12_FAIL= T12_SKIP= T12_RESULT=PASS|FAIL`.
Exit code `0` sólo si `T12_FAIL=0`.

## Resultado (última corrida)

```
T12_TOTAL=12 T12_PASS=10 T12_FAIL=0 T12_SKIP=2
T12_RESULT=PASS
```

`SKIP` no son PASS disfrazados: son los dos controles que la imagen no puede
ejercer, con el motivo real leído del guest (`openssh-server` no instalado,
`/etc/ssl/private` sin claves). Si algún día se instala `openssh-server`
(`--enable-ssh`), la config declarada ya cumple el control: `sshd-orion.conf`
declara `PermitRootLogin no`, `PasswordAuthentication no` y
`PermitEmptyPasswords no` (autenticación sólo por clave).

## Reproducir

```bash
# en WSL, root
cd "/mnt/c/ORION OS"
tools/lab/t12-run-baseline.sh                 # inyecta + arranca + recupera + tabla
tools/lab/t12-run-baseline.sh --inject-only   # sólo prepara la imagen
tools/lab/t12-run-baseline.sh --extract-only  # sólo recupera el log del guest
tools/lab/t12-run-baseline.sh --apply-declared # deja en la copia la config del repo
```

Verificación sin laboratorio:

```bash
python -m unittest tests.unit.test_security_baseline -v
```

## Hallazgos cerrados

1. **FW-01 FAIL falso** (corrida 2026-12-08T04:37Z): el patrón buscaba
   `hook input[^;]*policy drop`, pero `nft` imprime
   `type filter hook input priority filter; policy drop;` — la política va
   **después** del `;`. El guest tenía el firewall correcto y el baseline lo
   reprobaba. Corregido a `hook input.*policy drop` y fijado con
   `test_fw01_acepta_la_salida_real_de_nft`, que corre el patrón real contra una
   salida real de `nft`.
2. **Ruleset vacío y `rp_filter=2`** (primera corrida, `guest-t12-before-fix.txt`):
   `nftables.service` no estaba habilitado y el hardening no se aplicaba. Se
   dejó en la copia de trabajo la configuración declarada del repo
   (`nftables-desktop.nft` + unit vía `t12-run-baseline.sh --apply-declared`,
   `99-orion-hardening.conf`) y el guest pasó a reportar el ruleset `inet orion`
   con `policy drop` y `net.ipv4.conf.all.rp_filter=1` — la misma config que
   instala `tools/build/build-base-image.sh`.

El log de esa primera corrida queda en `guest-t12-before-fix.txt` como
referencia: el baseline no se maquilla, se corrige el script o la imagen.
