#!/bin/bash
# Sonda in-guest de T5 (regla polkit de Settings). Corre DENTRO del guest como
# root (unidad orion-t5.service) y escribe marcas `T5MARK` al serial.
#
# v3 — mide sobre la SESIÓN REAL de logind y no depende del journal ni del
# compositor:
#   * El sujeto medido es un proceso del usuario movido al cgroup de la sesión
#     de logind del escritorio (/sys/fs/cgroup<ControlGroup>/cgroup.procs), que
#     es exactamente la fuente con la que polkit resuelve PID -> sesión.
#   * Los atributos (local / active / grupo / asiento / sesión) se leen con
#     `pkcheck` sobre acciones de diagnóstico propias (org.orion.t5.diag.*),
#     cuya regla concede YES sólo si el atributo se cumple: exit 0 = atributo
#     presente, 126 = ausente. Nada de logs de depuración (polkitd 127 no tiene
#     `--debug`) ni de `su` creando una sesión paralela (error de la v1/v2).
#   * Sin `orion-shell` vivo se toma igual la sesión de logind del usuario: lo
#     que se mide es la sesión, no el proceso del compositor.
set -u

SERIAL=/dev/ttyS0
say() { printf 'T5MARK %s\n' "$*" >> "$SERIAL"; printf 'T5MARK %s\n' "$*"; }

ADMIN_USER=${ADMIN_USER:-orion}
PROBE_USER=${PROBE_USER:-t5probe}
DIAGRULE=/etc/polkit-1/rules.d/49-orion-t5-diag.rules
DIAGPOLICY=/usr/share/polkit-1/actions/org.orion.t5.diag.policy
TZ_ORIG=$(timedatectl show -p Timezone --value 2>/dev/null)
HOST_ORIG=$(hostnamectl --static 2>/dev/null)
NTP_ORIG=$(timedatectl show -p NTP --value 2>/dev/null)
TZ_TEST="Asia/Tokyo"
TZ_NOSESS="America/Bogota"
HOST_TEST="orion-t5-probe"
RSID=""
RCG=""

cleanup() {
  [ -n "${TZ_ORIG:-}" ] && timedatectl set-timezone "$TZ_ORIG" >/dev/null 2>&1
  [ -n "${HOST_ORIG:-}" ] && hostnamectl set-hostname "$HOST_ORIG" >/dev/null 2>&1
  [ -n "${NTP_ORIG:-}" ] && timedatectl set-ntp "$NTP_ORIG" >/dev/null 2>&1
  if id "$PROBE_USER" >/dev/null 2>&1; then
    userdel -r "$PROBE_USER" >/dev/null 2>&1 || userdel "$PROBE_USER" >/dev/null 2>&1
  fi
  rm -f /tmp/t5fifo /tmp/t5pid /tmp/t5out /tmp/t5move.err /tmp/t5sess.sh /tmp/t5diag.txt /tmp/t5d.*
  say "restore tz=$(timedatectl show -p Timezone --value 2>/dev/null) host=$(hostnamectl --static 2>/dev/null) ntp=$(timedatectl show -p NTP --value 2>/dev/null)"
  say "done"
}
trap cleanup EXIT

say "start utc=$(date -u '+%Y-%m-%dT%H:%M:%SZ')"

# --- 1. entorno -----------------------------------------------------------
RULE=/etc/polkit-1/rules.d/50-orion-settings.rules
if [ -f "$RULE" ]; then
  say "rule=PRESENTE lines=$(wc -l < "$RULE")"
  say "rule_criterio=$(grep -aE 'subject\.(local|active|isInGroup|seat)' "$RULE" | sed 's/^ *//' | tr '\n' '|')"
else
  say "rule=AUSENTE path=$RULE"
fi
say "diag_rule=$([ -f "$DIAGRULE" ] && echo PRESENTE || echo AUSENTE) diag_policy=$([ -f "$DIAGPOLICY" ] && echo PRESENTE || echo AUSENTE)"
say "rules_etc=$(ls -1 /etc/polkit-1/rules.d 2>/dev/null | tr '\n' ',')"
say "polkit_user=$(systemctl show polkit -p User --value 2>/dev/null) privtmp=$(systemctl show polkit -p PrivateTmp --value 2>/dev/null)"
say "polkit_version=$(pkaction --version 2>&1 | head -1)"
say "admin_user=$ADMIN_USER groups=$(id -nG "$ADMIN_USER" 2>/dev/null | tr ' ' ',')"
say "timedated=$(systemctl is-active systemd-timedated 2>/dev/null || echo inactivo) hostnamed=$(systemctl is-active systemd-hostnamed 2>/dev/null || echo inactivo)"
# polkit se activa por D-Bus; con la regla cambiada hay que reiniciarlo para que
# la lea de nuevo (polkitd cachea las reglas al arrancar).
if [ "$(systemctl is-active polkit 2>/dev/null)" != active ]; then
  systemctl start polkit >/dev/null 2>&1
else
  systemctl restart polkit >/dev/null 2>&1
fi
sleep 2
say "polkit_activo=$(systemctl is-active polkit 2>/dev/null || echo fallo)"
say "procesos_admin=$(ps -u "$ADMIN_USER" -o comm= 2>/dev/null | sort -u | tr '\n' ',')"

for sid in $(loginctl list-sessions --no-legend 2>/dev/null | awk '{print $1}'); do
  act=$(loginctl show-session "$sid" -p Active --value 2>/dev/null)
  rem=$(loginctl show-session "$sid" -p Remote --value 2>/dev/null)
  seat=$(loginctl show-session "$sid" -p Seat --value 2>/dev/null)
  typ=$(loginctl show-session "$sid" -p Type --value 2>/dev/null)
  uid=$(loginctl show-session "$sid" -p User --value 2>/dev/null)
  cg=$(loginctl show-session "$sid" -p ControlGroup --value 2>/dev/null)
  srv=$(loginctl show-session "$sid" -p Service --value 2>/dev/null)
  say "session $sid uid=$uid active=$act remote=$rem seat=${seat:-none} type=${typ:-none} service=${srv:-none} cg=${cg:-none}"
done

# --- 2. la sesión REAL del escritorio -------------------------------------
# Es la del user manager del usuario (user@1000.service) o la que contenga
# orion-shell/kwin. La sesión NUNCA la crea esta sonda: si no existe, se dice.
SHELL_PID=$(pgrep -u "$ADMIN_USER" -x orion-shell 2>/dev/null | head -1)
KWIN_PID=$(pgrep -x kwin_wayland 2>/dev/null | head -1)
SUBJ_PID=${SHELL_PID:-$KWIN_PID}
say "shell_pid=${SHELL_PID:-AUSENTE} kwin_pid=${KWIN_PID:-AUSENTE}"

if [ -n "$SUBJ_PID" ]; then
  RSID=$(grep -o 'session-[0-9]*\.scope' "/proc/$SUBJ_PID/cgroup" 2>/dev/null | head -1 | sed 's/session-//; s/\.scope//')
fi
if [ -z "${RSID:-}" ]; then
  # Sin compositor: la sesión del usuario es la del user manager de logind.
  for sid in $(loginctl list-sessions --no-legend 2>/dev/null | awk '{print $1}'); do
    [ "$(loginctl show-session "$sid" -p User --value 2>/dev/null)" = "$(id -u "$ADMIN_USER" 2>/dev/null)" ] || continue
    cg=$(loginctl show-session "$sid" -p ControlGroup --value 2>/dev/null)
    case "$cg" in
      *user@*|*session-*) RSID=$sid; RCG=$cg; break ;;
    esac
  done
fi
[ -n "${RSID:-}" ] && RCG=$(loginctl show-session "$RSID" -p ControlGroup --value 2>/dev/null)
say "sesion_real=${RSID:-AUSENTE} cgroup=${RCG:-none} origen=$([ -n "${SHELL_PID:-}" ] && echo orion-shell || echo user-manager)"
if [ -n "${RSID:-}" ]; then
  say "sesion_real_estado active=$(loginctl show-session "$RSID" -p Active --value 2>/dev/null) remote=$(loginctl show-session "$RSID" -p Remote --value 2>/dev/null) seat=$(loginctl show-session "$RSID" -p Seat --value 2>/dev/null) type=$(loginctl show-session "$RSID" -p Type --value 2>/dev/null) state=$(loginctl show-session "$RSID" -p State --value 2>/dev/null)"
  say "sesion_real_uid=$(loginctl show-session "$RSID" -p User --value 2>/dev/null) lider=$(loginctl show-session "$RSID" -p Leader --value 2>/dev/null) service=$(loginctl show-session "$RSID" -p Service --value 2>/dev/null)"
fi

# Script que se ejecuta DENTRO del cgroup de la sesión real. $1 = acción.
cat > /tmp/t5sess.sh <<'EOS'
#!/bin/sh
A=$1
case "$A" in
  tz)   timedatectl set-timezone Asia/Tokyo 2>&1; echo "rc=$?" ;;
  host) hostnamectl set-hostname orion-t5-probe 2>&1; echo "rc=$?" ;;
  ntp)  timedatectl set-ntp false 2>&1; echo "rc=$?" ;;
  diag)
    : > /tmp/t5diag.txt
    for a in local active group seat session; do
      o=$(pkcheck --action-id "org.orion.t5.diag.$a" --process $$ 2>&1); r=$?
      echo "diag_$a exit=$r $(printf '%s' "$o" | tr '\n' ' ')" >> /tmp/t5diag.txt
    done
    o=$(pkcheck --action-id org.freedesktop.timedate1.set-timezone --process $$ 2>&1); r=$?
    echo "pkcheck_set_timezone exit=$r $(printf '%s' "$o" | tr '\n' ' ')" >> /tmp/t5diag.txt
    o=$(pkcheck --action-id org.freedesktop.hostname1.set-hostname --process $$ 2>&1); r=$?
    echo "pkcheck_set_hostname exit=$r $(printf '%s' "$o" | tr '\n' ' ')" >> /tmp/t5diag.txt
    echo "self_cgroup=$(cat /proc/$$/cgroup | tr '\n' '|')" >> /tmp/t5diag.txt
    ;;
esac
EOS
chmod 0755 /tmp/t5sess.sh

# Ejecuta /tmp/t5sess.sh <accion> como $1 (usuario) DENTRO de la sesión real.
# El proceso se detiene ANTES de la llamada D-Bus (lee un fifo), se lo mueve al
# cgroup de la sesión y recién entonces se le permite continuar.
run_in_session() {
  local user="$1" action="$2" tag="$3" move="${4:-si}"
  local cgp="/sys/fs/cgroup${RCG}/cgroup.procs"
  rm -f /tmp/t5pid /tmp/t5out /tmp/t5fifo /tmp/t5move.err
  mkfifo /tmp/t5fifo
  runuser -u "$user" -- sh -c "echo \$\$ > /tmp/t5pid; cat /tmp/t5fifo >/dev/null; /tmp/t5sess.sh $action" > /tmp/t5out 2>&1 &
  local waiter=$!
  local p="" moved="NO"
  for _ in $(seq 1 100); do [ -s /tmp/t5pid ] && break; sleep 0.1; done
  p=$(cat /tmp/t5pid 2>/dev/null)
  if [ -n "$p" ] && [ "$move" = si ]; then
    if echo "$p" > "$cgp" 2>/tmp/t5move.err; then moved="SI"; else moved="FALLO:$(tr '\n' '|' < /tmp/t5move.err)"; fi
  fi
  sleep 0.3
  echo go > /tmp/t5fifo 2>/dev/null
  wait "$waiter" 2>/dev/null
  say "${tag}=pid=${p:-none} moved=$moved out=$(tr '\n' '|' < /tmp/t5out 2>/dev/null)"
}

# --- 3. atributos del sujeto (local / active / grupo / asiento / sesión) ---
report_attrs() {
  for line in Local Active Group Seat Session; do
    key=$(echo "$line" | tr 'A-Z' 'a-z')
    v=$(grep -a "^diag_$key " /tmp/t5diag.txt 2>/dev/null | head -1)
    if [ -n "$v" ]; then
      exitc=$(printf '%s' "$v" | sed 's/.*exit=\([0-9]*\).*/\1/')
      [ "$exitc" = 0 ] && say "ATRIBUTO_${line}=SI" || say "ATRIBUTO_${line}=NO"
      say "detalle_${key}=$(printf '%s' "$v" | cut -c1-140)"
    else
      say "ATRIBUTO_${line}=DESCONOCIDO (sin lectura)"
    fi
  done
  say "detalle_pkcheck_tz=$(grep -a '^pkcheck_set_timezone' /tmp/t5diag.txt 2>/dev/null | cut -c1-160)"
  say "detalle_pkcheck_host=$(grep -a '^pkcheck_set_hostname' /tmp/t5diag.txt 2>/dev/null | cut -c1-160)"
  say "detalle_self_cgroup=$(grep -a '^self_cgroup' /tmp/t5diag.txt 2>/dev/null | cut -c1-200)"
}

if [ -n "${RCG:-}" ]; then
  say "session_probe=cgroup_de_sesion_real"
  run_in_session "$ADMIN_USER" diag "diag_admin_en_sesion"
  report_attrs
  MODE=cgroup_de_sesion_real
else
  # No hay sesión de logind del escritorio: el criterio adoptado (solo grupo)
  # no la exige, así que se mide igual el atributo que sí se usa.
  say "session_probe=proceso_del_usuario (sin sesion de logind del escritorio)"
  rm -f /tmp/t5diag.txt
  runuser -u "$ADMIN_USER" -- /tmp/t5sess.sh diag >/dev/null 2>&1
  say "diag_lineas=$(wc -l < /tmp/t5diag.txt 2>/dev/null || echo 0)"
  report_attrs
  MODE=proceso_sin_sesion
fi

# Ejecuta la acción como el usuario, por el modo disponible.
run_mode() {
  local user="$1" action="$2" tag="$3"
  if [ "$MODE" = cgroup_de_sesion_real ]; then
    run_in_session "$user" "$action" "$tag"
  else
    local o
    o=$(runuser -u "$user" -- /tmp/t5sess.sh "$action" 2>&1)
    say "${tag}=pid=- moved=no out=$(printf '%s' "$o" | tr '\n' '|')"
  fi
}

# --- 4. funcional desde la sesión real (el camino del SettingsPanel) ------
say "modo_funcional=$MODE"
run_mode "$ADMIN_USER" tz "real_tz"
TZ_AFTER=$(timedatectl show -p Timezone --value 2>/dev/null)
say "timezone_after=$TZ_AFTER"
[ "$TZ_AFTER" = "$TZ_TEST" ] && say "SET_TIMEZONE=OK" || say "SET_TIMEZONE=FAIL"

run_mode "$ADMIN_USER" host "real_host"
HOST_AFTER=$(hostnamectl --static 2>/dev/null)
say "hostname_after=$HOST_AFTER"
[ "$HOST_AFTER" = "$HOST_TEST" ] && say "SET_HOSTNAME=OK" || say "SET_HOSTNAME=FAIL"

run_mode "$ADMIN_USER" ntp "real_ntp"
NTP_AFTER=$(timedatectl show -p NTP --value 2>/dev/null)
say "ntp_after=$NTP_AFTER"
[ "$NTP_AFTER" != "${NTP_ORIG:-}" ] && say "SET_NTP=OK" || say "SET_NTP=SIN_CAMBIO"

# --- 5. control negativo: mismo usuario, fuera de toda sesión -------------
# runuser sin pty: el proceso no pertenece a ninguna sesión de logind.
[ "$TZ_ORIG" = "$TZ_NOSESS" ] && TZ_NOSESS="Europe/Madrid"
NOSESS=$(runuser -u "$ADMIN_USER" -- timedatectl set-timezone "$TZ_NOSESS" 2>&1); NOSESS_RC=$?
say "sin_sesion_out=$(printf '%s' "$NOSESS" | tr '\n' '|') rc=$NOSESS_RC"
case "$NOSESS" in
  *"Interactive authentication required"*|*"authentication required"*|*"Access denied"*) say "SIN_SESION=BLOQUEADO" ;;
  *"timed out"*|*"Failed to activate service"*) say "SIN_SESION=INDEFINIDO(polkit no respondio)" ;;
  *) say "SIN_SESION=PERMITIDO (tradeoff del criterio solo-grupo: el grupo sudo ya equivale a root)" ;;
esac

# --- 6. control negativo: usuario fuera del grupo administrador -----------
UADD=$(useradd -m -s /bin/bash "$PROBE_USER" 2>&1)
if id "$PROBE_USER" >/dev/null 2>&1; then
  say "probe_user=$PROBE_USER groups=$(id -nG "$PROBE_USER" 2>/dev/null | tr ' ' ',')"
  if [ -n "${RCG:-}" ]; then
    run_in_session "$PROBE_USER" diag "diag_fuera_grupo"
    say "detalle_fuera_grupo=$(grep -a '^diag_group' /tmp/t5diag.txt 2>/dev/null | cut -c1-140)"
  fi
  run_mode "$PROBE_USER" tz "fuera_grupo_tz"
  OUTSIDE=$(runuser -u "$PROBE_USER" -- timedatectl set-timezone Europe/Lisbon 2>&1)
  say "fuera_grupo_sin_sesion=$(printf '%s' "$OUTSIDE" | tr '\n' '|')"
  say "fuera_grupo_timezone=$(timedatectl show -p Timezone --value 2>/dev/null)"
  case "$OUTSIDE" in
    *"Interactive authentication required"*|*"authentication required"*|*"Access denied"*) say "FUERA_GRUPO=BLOQUEADO" ;;
    *"timed out"*|*"Failed to activate service"*) say "FUERA_GRUPO=INDEFINIDO(polkit no respondio)" ;;
    *) say "FUERA_GRUPO=PERMITIDO" ;;
  esac
  userdel -r "$PROBE_USER" >/dev/null 2>&1 || userdel "$PROBE_USER" >/dev/null 2>&1
else
  say "FUERA_GRUPO=NO_PROBADO (useradd: $(printf '%s' "$UADD" | tr '\n' '|'))"
fi

say "journal_polkit=$(journalctl -u polkit -b --no-pager 2>/dev/null | grep -aiE 'error|refused|not authorized|Cannot' | tail -5 | tr '\n' '|')"
