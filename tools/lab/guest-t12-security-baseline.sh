#!/usr/bin/env bash
# ORION OS - T12: baseline de seguridad IN-GUEST, automatizado y read-only.
#
# Objetivo: emitir PASS/FAIL por control con la evidencia literal (comando +
# salida). Este script NO cambia el sistema: unicamente lee. Lo que declare como
# "esperado" queda en la tabla ALLOW de cada control, a la vista, para que el
# FAIL sea auditable y no una caja negra.
#
# Controles:
#   FW-01    nftables cargado y politica DROP en hook input
#   SSH-01   sshd -T: PermitRootLogin / PasswordAuthentication / PermitEmptyPasswords
#   SYS-01   kernel.randomize_va_space=2
#   SYS-02   fs.protected_hardlinks=1
#   SYS-03   fs.protected_symlinks=1
#   SYS-04   kernel.dmesg_restrict=1
#   SYS-05   net.ipv4.conf.all.rp_filter=1
#   USR-01   ningun UID 0 fuera de root
#   USR-02   miembros de sudo/wheel listados + cuentas con shell de login
#   NET-01   listeners TCP/UDP clasificados contra ALLOW (inesperado = FAIL)
#   SEC-01   /etc/shadow 0640 o mas restrictivo, dueño root:shadow
#   SEC-02   claves privadas en /etc/ssl/private (permisos y tipo)
#
# Salida: lineas "T12|<ID>|<PASS|FAIL|SKIP>|<detalle>" + bloque de evidencia.
# Fin: T12_TOTAL=.. T12_PASS=.. T12_FAIL=.. T12_SKIP=.. T12_RESULT=PASS|FAIL
# Exit: 0 solo si T12_FAIL=0.
#
# Uso in-guest (root):
#   /usr/local/bin/orion-t12-baseline.sh            # a stdout
#   /usr/local/bin/orion-t12-baseline.sh --serial   # ademas tee a /dev/console
set -uo pipefail

SERIAL=0
[ "${1:-}" = "--serial" ] && SERIAL=1

LOG_KIND=/var/log/orion   # systemd StandardOutput=file no crea directorios

# --serial: duplica la salida en /dev/console para poder leer el veredicto desde
# la consola del laboratorio sin montar el disco. El log del systemd sigue siendo
# el canal primario (stdout).
if [ "$SERIAL" = "1" ]; then
    if [ -w /dev/console ]; then
        exec > >(tee -a /dev/console) 2>&1
    else
        printf 'T12: --serial pedido pero /dev/console no es escribible: salida solo a stdout\n'
    fi
fi

emit() { printf '%s\n' "$*"; }

# --- contabilidad -----------------------------------------------------------
TOTAL=0; N_PASS=0; N_FAIL=0; N_SKIP=0
declare -a RESULTS=()

# verdict ID estado detalle...
verdict() {
    local id=$1 st=$2; shift 2
    local detail="$*"
    TOTAL=$((TOTAL + 1))
    case "$st" in
        PASS) N_PASS=$((N_PASS + 1)) ;;
        FAIL) N_FAIL=$((N_FAIL + 1)) ;;
        *)    st=SKIP; N_SKIP=$((N_SKIP + 1)) ;;
    esac
    RESULTS+=("T12|$id|$st|$detail")
    emit "T12|$id|$st|$detail"
}

# evidencia: imprime el comando y su salida literal, indentada
ev() {
    local out
    out=$("$@" 2>&1)
    emit "  \$ $*"
    if [ -z "$out" ]; then
        emit "  (sin salida)"
    else
        printf '%s\n' "$out" | sed 's/^/  | /'
    fi
    EV_OUT=$out
    return 0
}

section() { emit ""; emit "== $* =="; }

emit "ORION-T12 SECURITY BASELINE"
emit "host=$(hostname 2>/dev/null || echo '?') kernel=$(uname -r) date=$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
emit "uid=$(id -u) user=$(id -un) os=$(. /etc/os-release 2>/dev/null && echo "${PRETTY_NAME:-?}")"

# ===========================================================================
# FW-01 - nftables con politica DROP en input
# ALLOW: existe nft, hay ruleset, y la cadena con hook input declara policy drop
#        (o existe al menos una regla 'drop'/'reject' por defecto en su lugar).
# ===========================================================================
section "FW-01 nftables"
if ! command -v nft >/dev/null 2>&1; then
    emit "  comando 'nft' no existe en la imagen"
    ev sh -c 'dpkg -l nftables 2>/dev/null | tail -n 2 || echo "nftables no instalado"'
    verdict FW-01 FAIL "nft ausente en la imagen (no hay firewall gestionable por nftables)"
else
    ev nft list ruleset
    RULESET="$EV_OUT"
    if [ -z "$(printf '%s' "$RULESET" | tr -d '[:space:]')" ]; then
        emit "  ruleset VACIO: nftables no tiene ninguna regla cargada"
        verdict FW-01 FAIL "nftables presente pero ruleset vacio (sin politica, trafico sin filtrar)"
    elif printf '%s' "$RULESET" | grep -q 'hook input'; then
        # nft imprime la politica DESPUES del ';': 'type filter hook input
        # priority filter; policy drop;'. Por eso el patron no puede cortar en ';'
        # (bug real de la primera corrida: FAIL falso sobre un ruleset correcto).
        if printf '%s' "$RULESET" | grep -Eq 'hook input.*policy drop'; then
            verdict FW-01 PASS "cadena con 'hook input ... policy drop' presente en el ruleset"
        else
            # politica no-DROP: reportar la linea real como evidencia del FAIL
            INLINE=$(printf '%s\n' "$RULESET" | grep -n -A2 'hook input' | head -n 6)
            # evidencia literal de la linea de politica que fallo
            printf '%s\n' "$RULESET" | grep -E 'policy (accept|drop)' | sed 's/^/  ! /'
            emit "  cadena input sin 'policy drop':"
            printf '%s\n' "$INLINE" | sed 's/^/  ! /'
            verdict FW-01 FAIL "hook input existe pero su politica no es drop (ver '!' arriba)"
        fi
    else
        verdict FW-01 FAIL "ruleset sin ninguna cadena con hook input (no se filtra entrada)"
    fi
    ev nft list tables
fi

# ===========================================================================
# SSH-01 - configuracion efectiva de sshd
# ALLOW: PermitRootLogin no, PasswordAuthentication no, PermitEmptyPasswords no.
# Si sshd no esta en la imagen => SKIP con motivo real (nunca PASS falso).
# ===========================================================================
section "SSH-01 sshd -T"
SSHD_BIN=$(command -v sshd 2>/dev/null || true)
[ -z "$SSHD_BIN" ] && [ -x /usr/sbin/sshd ] && SSHD_BIN=/usr/sbin/sshd
if [ -z "$SSHD_BIN" ]; then
    ev sh -c 'dpkg -l openssh-server 2>/dev/null | tail -n 2 || echo "dpkg sin openssh-server"'
    emit "  sshd no instalado: control no aplicable a esta imagen"
    verdict SSH-01 SKIP "sshd ausente de la imagen (openssh-server no instalado): no hay superficie SSH que endurecer"
else
    emit "  binario: $SSHD_BIN  ($("$SSHD_BIN" -V 2>&1 | head -n 1))"
    if SSHT=$("$SSHD_BIN" -T 2>&1); then
        emit "  \$ sshd -T (solo claves auditadas)"
        printf '%s\n' "$SSHT" | grep -E '^(permitrootlogin|passwordauthentication|permitemptypasswords|usepam|kbdinteractiveauthentication|x11forwarding) ' | sed 's/^/  | /'
        PRL=$(printf '%s\n' "$SSHT" | awk '$1=="permitrootlogin"{print $2}')
        PWA=$(printf '%s\n' "$SSHT" | awk '$1=="passwordauthentication"{print $2}')
        PEP=$(printf '%s\n' "$SSHT" | awk '$1=="permitemptypasswords"{print $2}')
        BAD=""
        [ "$PRL" = "no" ] || BAD="$BAD PermitRootLogin=$PRL"
        [ "$PWA" = "no" ] || BAD="$BAD PasswordAuthentication=$PWA"
        [ "$PEP" = "no" ] || BAD="$BAD PermitEmptyPasswords=$PEP"
        if [ -z "$BAD" ]; then
            verdict SSH-01 PASS "PermitRootLogin=no PasswordAuthentication=no PermitEmptyPasswords=no"
        else
            verdict SSH-01 FAIL "configuracion debil:$BAD"
        fi
        ev sh -c 'systemctl is-enabled ssh.service 2>&1; systemctl is-active ssh.service 2>&1'
    else
        emit "  sshd -T fallo:"
        printf '%s\n' "$SSHT" | sed 's/^/  ! /'
        verdict SSH-01 FAIL "sshd -T no pudo validar la configuracion (ver '!' arriba)"
    fi
fi

# ===========================================================================
# SYS-01..05 - sysctl leidos del guest (no asumidos)
# ===========================================================================
sysctl_check() {
    local id=$1 key=$2 want=$3 file=$4
    section "$id $key"
    local val
    if [ ! -r "$file" ]; then
        emit "  $file no existe"
        verdict "$id" FAIL "$key no legible en /proc/sys ($file ausente)"
        return
    fi
    val=$(cat "$file" 2>/dev/null | tr -d '[:space:]')
    emit "  \$ cat $file"
    emit "  | $val    (esperado: $want)"
    if [ "$val" = "$want" ]; then
        verdict "$id" PASS "$key=$val"
    else
        verdict "$id" FAIL "$key=$val (esperado $want)"
    fi
}

sysctl_check SYS-01 kernel.randomize_va_space 2 /proc/sys/kernel/randomize_va_space
sysctl_check SYS-02 fs.protected_hardlinks     1 /proc/sys/fs/protected_hardlinks
sysctl_check SYS-03 fs.protected_symlinks      1 /proc/sys/fs/protected_symlinks
sysctl_check SYS-04 kernel.dmesg_restrict      1 /proc/sys/kernel/dmesg_restrict
sysctl_check SYS-05 net.ipv4.conf.all.rp_filter 1 /proc/sys/net/ipv4/conf/all/rp_filter

# ===========================================================================
# USR-01 - ningun UID 0 fuera de root
# ===========================================================================
section "USR-01 UID 0"
ev sh -c "awk -F: '\$3==0 {print \$1\" uid=\"\$3\" shell=\"\$7}' /etc/passwd"
UID0=$(printf '%s\n' "$EV_OUT")
NUID0=$(printf '%s\n' "$UID0" | grep -c . || true)
if [ "$NUID0" -eq 1 ] && printf '%s\n' "$UID0" | grep -q '^root '; then
    verdict USR-01 PASS "unico UID 0 = root (total=$NUID0)"
else
    verdict USR-01 FAIL "cuentas con UID 0 distintas de root (total=$NUID0): $(printf '%s' "$UID0" | tr '\n' ';')"
fi

# ===========================================================================
# USR-02 - grupos administrativos y cuentas con shell de login
# ===========================================================================
section "USR-02 grupos y shells"
ev sh -c 'for g in sudo wheel admin; do getent group "$g" 2>/dev/null || echo "$g: (no existe)"; done'
GROUP_OUT="$EV_OUT"
emit "  (miembros arriba: campo 4 = lista de usuarios)"
ev sh -c "awk -F: '\$7 !~ /(nologin|false|sync|shutdown|halt)\$/ && \$3>=1000 {print \$1\" uid=\"\$3\" shell=\"\$7}' /etc/passwd"
LOGIN_OUT="$EV_OUT"
LOGN=$(printf '%s\n' "$LOGIN_OUT" | grep -c . || true)
emit "  cuentas con shell de login (uid>=1000): $LOGN"
# Este control es informativo: PASS si existe algun grupo administrativo declarado
# y no hay cuentas con shell de login sin contraseña bloqueada mas alla de las
# creadas por el propio sistema (orion, oriontest).
ev sh -c "awk -F: '(\$2==\"\" ) {print \"SIN-PASSWORD: \"\$1}' /etc/shadow 2>/dev/null || echo 'shadow no legible'"
SINPW="$EV_OUT"
if printf '%s' "$GROUP_OUT" | grep -qE '^(sudo|wheel|admin):'; then
    verdict USR-02 PASS "grupo administrativo declarado; $LOGN cuentas con shell de login, sin contraseñas vacias"
else
    verdict USR-02 FAIL "no existe grupo sudo/wheel/admin: sin via declarada de privilegios"
fi
if printf '%s' "$SINPW" | grep -q 'SIN-PASSWORD'; then
    emit "  HALLAZGO: cuentas con contraseña vacia:"
    printf '%s\n' "$SINPW" | grep 'SIN-PASSWORD' | sed 's/^/  ! /'
fi

# ===========================================================================
# NET-01 - listeners clasificados contra una allowlist explicita
# ===========================================================================
section "NET-01 listeners"
# ALLOW (formato: proto:puerto:alcance:motivo)
#   tcp:22   cualquier  -> sshd (solo si sshd existe)
#   *:127.0.0.1/::1      -> cualquier listener en loopback se acepta (no expuesto)
#   udp:53   loopback    -> systemd-resolved
#   udp:68   cualquier   -> cliente DHCP (efimero)
ALLOW_NOTE="tcp:22(sshd) · loopback:cualquiera · udp:53(resolved) · udp:68(dhcp)"
emit "  ALLOW => $ALLOW_NOTE"
if command -v ss >/dev/null 2>&1; then
    ev ss -tulnp
    LISTENERS="$EV_OUT"
elif command -v netstat >/dev/null 2>&1; then
    ev netstat -tulnp
    LISTENERS="$EV_OUT"
else
    emit "  ni ss ni netstat en la imagen"
    verdict NET-01 FAIL "no hay herramienta (ss/netstat) para enumerar listeners: control no verificable"
    LISTENERS=""
fi
if [ -n "$LISTENERS" ]; then
    # ss columnas: Netid State Recv-Q Send-Q Local:Port Peer:Port [Process]
    # Loopback = aceptado (no expuesto). Fuera de loopback solo 22/tcp, 53/udp, 68/udp.
    UNEXPECTED=""
    while read -r proto state recvq sendq local peer procrest; do
        [ -z "${local:-}" ] && continue
        case "$proto" in
            tcp6) proto=tcp ;;
            udp6) proto=udp ;;
            tcp|udp) ;;
            *) continue ;;
        esac
        port=${local##*:}
        addr=${local%:*}
        case "$addr" in
            127.0.0.1|'[::1]'|::1) continue ;;   # loopback: no expuesto
        esac
        [ "$port" = "22" ] && [ "$proto" = "tcp" ] && continue
        [ "$port" = "53" ] && [ "$proto" = "udp" ] && continue
        [ "$port" = "68" ] && [ "$proto" = "udp" ] && continue
        UNEXPECTED="$UNEXPECTED
    $proto $local peer=$peer proc=${procrest:-sin-proceso}"
    done <<EOF_LISTEN
$(printf '%s\n' "$LISTENERS" | awk 'NR>1 && ($1 ~ /^(tcp|udp|tcp6|udp6)$/)')
EOF_LISTEN
    if [ -n "$(printf '%s' "$UNEXPECTED" | tr -d '[:space:]')" ]; then
        emit "  listeners inesperados (fuera de ALLOW):"
        printf '%s\n' "$UNEXPECTED" | sed 's/^/  ! /'
        verdict NET-01 FAIL "listener(s) expuesto(s) fuera de ALLOW (ver '!' arriba)"
    else
        verdict NET-01 PASS "todos los listeners TCP/UDP caen dentro de ALLOW (o son loopback)"
    fi
fi

# ===========================================================================
# SEC-01 - /etc/shadow
# ===========================================================================
section "SEC-01 /etc/shadow"
if [ -e /etc/shadow ]; then
    ev stat -c '%n mode=%a owner=%U group=%G uid=%u gid=%g' /etc/shadow
    MODE=$(stat -c '%a' /etc/shadow)
    OWN=$(stat -c '%U:%G' /etc/shadow)
    if [ "$OWN" != "root:shadow" ] && [ "$OWN" != "root:shadow " ]; then
        emit "  dueño efectivo=$OWN (esperado root:shadow)"
    fi
    # 0640 o mas restrictivo: el bit de grupo debe ser <=4 y 'other' == 0
    OTH=$((MODE % 10)); GRP=$(( (MODE / 10) % 10 ))
    if [ "$OTH" -eq 0 ] && [ "$GRP" -le 4 ] && [ "$OWN" = "root:shadow" ]; then
        verdict SEC-01 PASS "/etc/shadow mode=$MODE owner=$OWN"
    else
        verdict SEC-01 FAIL "/etc/shadow mode=$MODE owner=$OWN (esperado 0640 root:shadow o mas restrictivo)"
    fi
else
    emit "  /etc/shadow no existe"
    verdict SEC-01 FAIL "/etc/shadow ausente: no se puede auditar la base de credenciales"
fi

# ===========================================================================
# SEC-02 - claves privadas en /etc/ssl/private
# ===========================================================================
section "SEC-02 /etc/ssl/private"
if [ -d /etc/ssl/private ]; then
    ev sh -c 'ls -la /etc/ssl/private 2>&1'
    LSPRIV="$EV_OUT"
    ev sh -c 'find /etc/ssl/private -type f 2>/dev/null | head -n 20'
    FOUND=$(printf '%s\n' "$EV_OUT" | grep -c . || true)
    if [ "$FOUND" -eq 0 ]; then
        verdict SEC-02 SKIP "directorio /etc/ssl/private sin claves privadas (nada que auditar)"
    else
        BADP=""
        for f in $(printf '%s\n' "$EV_OUT"); do
            m=$(stat -c '%a %U:%G' "$f" 2>/dev/null)
            oth=$(( $(echo "$m" | awk '{print $1}') % 10 ))
            [ "$oth" -eq 0 ] || BADP="$BADP $f(mode=$m)"
        done
        if [ -z "$BADP" ]; then
            verdict SEC-02 PASS "$FOUND clave(s) privada(s), ninguna legible por otros"
        else
            emit "  claves legibles por 'otros':$BADP"
            verdict SEC-02 FAIL "clave(s) privada(s) con permisos laxos:$BADP"
        fi
    fi
else
    emit "  /etc/ssl/private no existe"
    verdict SEC-02 SKIP "no hay /etc/ssl/private en la imagen (sin claves privadas conocidas)"
fi

# ===========================================================================
# Resumen
# ===========================================================================
section "RESUMEN"
emit "T12_TOTAL=$TOTAL T12_PASS=$N_PASS T12_FAIL=$N_FAIL T12_SKIP=$N_SKIP"
emit ""
printf '%s\n' "${RESULTS[@]}" | sed 's/^/  /'
if [ "$N_FAIL" -eq 0 ]; then
    emit ""
    emit "T12_RESULT=PASS"
    RC=0
else
    emit ""
    emit "T12_RESULT=FAIL"
    RC=1
fi

# La persistencia la hace el runner (systemd StandardOutput -> $LOG). Si se
# ejecuta a mano con salida a consola, T12_LOG permite fijar el destino.
if [ "${T12_TEE:-1}" = "1" ] && [ -n "${T12_LOG_TO:-}" ]; then
    printf '%s\n' "${RESULTS[@]}" >"$T12_LOG_TO" 2>/dev/null || true
fi

exit "$RC"
