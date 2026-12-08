# T5 — regla polkit de Configuración: evidencia in-guest

Corrida 2026-12-08 (guest `orion-os-test.img`, QEMU TCG, `systemd.unit=orion-graphical.target`).
Cadena: `tools/testing/t5-probe-verify.sh` → unidad `orion-t5.service` →
`tools/testing/t5-guest-polkit.sh` (v3).

| Archivo | Qué es |
|---|---|
| `guest-t5.txt` | Evidencia **vigente**: marcas `T5MARK` del serial de la corrida v4 (01:33:31Z). |
| `guest-t5-v1-sonda-su-SUPERADO.txt` | Evidencia **superada** de la primera sonda (2026-12-07, `SET_TIMEZONE=FAIL`). No vale: medía con `su`, que crea una sesión de logind propia y distinta de la del escritorio, y en esa corrida `polkitd` estaba mal arrancado. Se conserva sólo como historia del método descartado. |
| `serial-t5.log` | Serial completo de la corrida vigente (ignorado por git: `*.log`). |

## Cómo se mide (y por qué así)

1. **Atributos del sujeto, sin depender de logs.** `tools/testing/t5-polkit-diag.policy`
   declara acciones `org.orion.t5.diag.{local,active,group,seat,session}` y
   `tools/testing/t5-polkit-diag.rules` concede `YES` sólo si el atributo se
   cumple. Un proceso del usuario ejecuta `pkcheck` sobre cada acción: exit 0 =
   atributo presente, exit 1 `Not authorized` = ausente. `polkitd` 127 no tiene
   `--debug` (la v2 lo intentó: `Error parsing options: Unknown option --debug`
   y dejó `polkit.service` fallando en bucle), así que el journal no sirve para
   esto.
2. **Sujeto real, no `su`.** Si hay compositor vivo, el proceso de prueba se
   mueve al cgroup de la sesión de logind del shell
   (`/sys/fs/cgroup<ControlGroup>/cgroup.procs`, la misma fuente que usa polkit
   para resolver PID → sesión). Si no hay compositor, se mide un proceso del
   usuario tal como queda hoy: fuera de toda sesión de logind (salida
   `session_probe=proceso_del_usuario`).
3. **Funcional**: `timedatectl set-timezone`, `hostnamectl set-hostname` y
   `timedatectl set-ntp` como el usuario, con restauración al final.

## Resultado (literal, `guest-t5.txt`)

```
session 1 uid=1000 active=yes remote=no seat=none type=unspecified service=systemd-user cg=none
diag_lineas=8
ATRIBUTO_Local=NO      detalle_local=diag_local exit=1 Not authorized.
ATRIBUTO_Active=NO     detalle_active=diag_active exit=1 Not authorized.
ATRIBUTO_Group=SI      detalle_group=diag_group exit=0 polkit.result=yes
ATRIBUTO_Seat=NO       detalle_seat=diag_seat exit=1 Not authorized.
ATRIBUTO_Session=NO    detalle_session=diag_session exit=1 Not authorized.
detalle_pkcheck_tz=pkcheck_set_timezone exit=0 polkit.result=yes
detalle_pkcheck_host=pkcheck_set_hostname exit=0 polkit.result=yes
SET_TIMEZONE=OK  timezone_after=Asia/Tokyo
SET_HOSTNAME=OK  hostname_after=orion-t5-probe
SET_NTP=OK       ntp_after=no
SIN_SESION=PERMITIDO (tradeoff del criterio solo-grupo: el grupo sudo ya equivale a root)
FUERA_GRUPO=BLOQUEADO  fuera_grupo_sin_sesion=... Access denied as the requested operation requires interactive authentication ...
restore tz=Etc/UTC host=orion ntp=yes
```

## Diagnóstico

- Para polkit, los procesos del usuario **no tienen sesión de logind**: la única
  sesión (`1`, del user manager) tiene `Seat` vacío, `ControlGroup` vacío y
  `Type=unspecified`; `subject.session` es falso y por lo tanto tampoco hay
  asiento que pueda ser `seat0`.
- Consecuencia: `subject.local` y `subject.active` son **false** en el camino
  real del escritorio. El criterio `local && active` de la primera versión de la
  regla negaba **todo**, incluido el panel legítimo; y una sesión `ssh` habría
  quedado igual de negada. La regla se cambió a **solo grupo administrador**
  (`sudo`/`wheel`), tradeoff documentado en el encabezado de
  `platform/system-base/config/polkit/50-orion-settings.rules`.
- El control que importa se mantiene: un usuario fuera de `sudo`/`wheel`
  (`t5probe`) es rechazado (`FUERA_GRUPO=BLOQUEADO`), y el usuario administrador
  opera sin autenticación interactiva (los tres `SET_*=OK`).

## Reproducir

```bash
# en WSL, con la imagen del laboratorio en /var/tmp/orion-lab/runtime/
bash tools/testing/t5-probe-verify.sh          # ~4 min
grep -a 'T5MARK' /var/tmp/orion-lab/logs/t5-serial.log
```

## Deuda asociada

- `orion-session@orion.service` no crea sesión de logind con asiento
  (`PAMName=orion-session` sin `pam_systemd` con `seat0`). Arreglarlo es cambio
  de arranque de sesión (T2/T7), no de la regla.
- En esta corrida el compositor no llegó a arrancar (sin `orion-shell` ni
  `kwin_wayland` en el guest, `procesos_admin` sólo pipewire/wireplumber): es la
  misma deuda `session=DOWN` de T2, medida desde otro ángulo.
