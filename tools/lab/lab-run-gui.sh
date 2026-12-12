#!/usr/bin/env bash
# ORION OS — runner GRAFICO del laboratorio WSL2 (QEMU + TCG + WSLg).
#
# Arranca la imagen de ORION OS con QEMU usando EXCLUSIVAMENTE aceleracion TCG
# (KVM no esta disponible en este host: su init ya fallo) y un backend de
# display grafico (gtk/sdl) sobre WSLg. Registra la sesion en disco para que
# tools/lab/lab-monitor.py pueda diagnosticarla sin modificar nada.
#
# Uso:
#   .jarvis/scripts/wsl-run.cmd tools/lab/lab-run-gui.sh
#   wsl -d Ubuntu-26.04 -- bash tools/lab/lab-run-gui.sh --mem 3072
#
# Opciones:
#   --image <ruta>        imagen .img a arrancar
#                         (default ${ORION_OUT}/orion-os-<ver>-<arch>.img)
#   --accel tcg           unico acelerador aceptado; kvm se rechaza con error
#   --smp <n>             vCPUs (default 2)
#   --mem <MiB>           RAM en MiB (default 2048)
#   --display gtk|sdl     backend grafico; default auto = gtk, si no sdl
#   --sessions-dir <dir>  raiz de sesiones (default /var/tmp/orion/lab/sessions)
#   -h, --help            esta ayuda
#
# Variables de entorno (equivalentes a las opciones):
#   ORION_LAB_IMAGE, ORION_LAB_ACCEL, ORION_LAB_SMP, ORION_LAB_MEM_MB,
#   ORION_LAB_DISPLAY, ORION_LAB_SESSIONS, ORION_OUT, ORION_ARCH
#
# Overrides de rutas no estandar (y para las pruebas automatizadas):
#   ORION_LAB_QEMU_BIN     binario de QEMU (default qemu-system-x86_64 en PATH)
#   ORION_LAB_OVMF_CODE    firmware OVMF_CODE (default: rutas estandar del host)
#   ORION_LAB_OVMF_VARS    plantilla OVMF_VARS (default: rutas estandar del host)
#   ORION_LAB_X11_SOCKET   socket X11 de WSLg (default /mnt/wslg/.X11-unix/X<n>)
#   ORION_LAB_STARTUP_GRACE  segundos para confirmar que QEMU sigue vivo (def. 2)
#   ORION_LAB_ASSUME_WSL=1 solo pruebas: omite el chequeo de kernel WSL y lo
#                          deja anotado como WARN en la traza.
#
# Codigos de salida (significativos, documentados):
#   0  OK — QEMU lanzado y sesion registrada
#   2  uso / argumentos invalidos (incluye rechazo de kvm)
#   3  no se ejecuta dentro de WSL
#   4  QEMU ausente, no ejecutable o sin TCG
#   5  entorno grafico WSLg ausente (DISPLAY / socket X11 / backend gtk|sdl)
#   6  imagen ausente o invalida
#   7  firmware OVMF ausente
#   8  QEMU no quedo en ejecucion (fallo de lanzamiento)
#
# Garantias de no destruccion: la imagen se arranca con snapshot=on (el guest no
# escribe el archivo), no se crean discos, no se borra nada, no se usa KVM.
set -uo pipefail

SCRIPT_NAME=$(basename "$0")
REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
ARGV="$*"

EX_OK=0
EX_USAGE=2
EX_NOT_WSL=3
EX_QEMU=4
EX_DISPLAY=5
EX_IMAGE=6
EX_FIRMWARE=7
EX_LAUNCH=8

TRACE=()
FAILURE_REASON=""

trace() { printf '%s\n' "$*"; TRACE+=("$*"); }
ok()    { printf 'OK   %s\n' "$*"; TRACE+=("OK   $*"); }
warn()  { printf 'WARN %s\n' "$*"; TRACE+=("WARN $*"); }
info()  { printf '     %s\n' "$*"; TRACE+=("     $*"); }

usage() {
    sed -n '2,60p' "${BASH_SOURCE[0]}" | sed -e 's/^# \{0,1\}//'
}

emit_trace() { # emit_trace <archivo> <cabecera...>
    local dest=$1; shift
    mkdir -p -- "$(dirname -- "$dest")" 2>/dev/null || return 0
    {
        printf '# %s\n' "$*"
        printf 'when=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
        printf 'host=%s\n' "$(uname -sr 2>/dev/null || echo desconocido)"
        printf 'argv=%s\n' "$ARGV"
        if [ "${#TRACE[@]}" -gt 0 ]; then printf '%s\n' "${TRACE[@]}"; fi
    } >"$dest" 2>/dev/null || true
}

fail() { # fail <mensaje> <codigo>
    local msg=$1 code=$2
    FAILURE_REASON=$msg
    printf 'FAIL %s\n' "$msg" >&2
    printf 'FAIL %s\n' "$msg"
    TRACE+=("FAIL $msg")
    emit_trace "${SESSIONS_DIR}/last-failed-run.log" "orion lab-run-gui — ejecucion fallida (exit=${code})"
    exit "$code"
}

# --- argumentos -------------------------------------------------------------
SESSIONS_DIR="${ORION_LAB_SESSIONS:-/var/tmp/orion/lab/sessions}"
QEMU_BIN="${ORION_LAB_QEMU_BIN:-qemu-system-x86_64}"
ACCEL="${ORION_LAB_ACCEL:-tcg}"
SMP="${ORION_LAB_SMP:-2}"
MEM_MB="${ORION_LAB_MEM_MB:-2048}"
DISPLAY_BACKEND="${ORION_LAB_DISPLAY:-auto}"
IMAGE="${ORION_LAB_IMAGE:-}"
ASSUME_WSL="${ORION_LAB_ASSUME_WSL:-0}"
OVMF_CODE_OVERRIDE="${ORION_LAB_OVMF_CODE:-}"
OVMF_VARS_OVERRIDE="${ORION_LAB_OVMF_VARS:-}"
X11_SOCKET_OVERRIDE="${ORION_LAB_X11_SOCKET:-}"
STARTUP_GRACE="${ORION_LAB_STARTUP_GRACE:-2}"

while [ $# -gt 0 ]; do
    case "$1" in
        --image)
            [ $# -ge 2 ] || fail "falta el valor de --image" "$EX_USAGE"
            IMAGE=$2; shift ;;
        --accel)
            [ $# -ge 2 ] || fail "falta el valor de --accel" "$EX_USAGE"
            ACCEL=$2; shift ;;
        --smp)
            [ $# -ge 2 ] || fail "falta el valor de --smp" "$EX_USAGE"
            SMP=$2; shift ;;
        --mem)
            [ $# -ge 2 ] || fail "falta el valor de --mem" "$EX_USAGE"
            MEM_MB=$2; shift ;;
        --display)
            [ $# -ge 2 ] || fail "falta el valor de --display" "$EX_USAGE"
            DISPLAY_BACKEND=$2; shift ;;
        --sessions-dir)
            [ $# -ge 2 ] || fail "falta el valor de --sessions-dir" "$EX_USAGE"
            SESSIONS_DIR=$2; shift ;;
        -h|--help)
            usage; exit "$EX_OK" ;;
        *)
            fail "flag desconocida: $1 (ver --help)" "$EX_USAGE" ;;
    esac
    shift
done

case "$SMP" in ''|*[!0-9]*) fail "--smp invalido: ${SMP} (entero positivo)" "$EX_USAGE" ;; esac
case "$MEM_MB" in ''|*[!0-9]*) fail "--mem invalido: ${MEM_MB} (MiB, entero positivo)" "$EX_USAGE" ;; esac
case "$STARTUP_GRACE" in ''|*[!0-9]*) fail "ORION_LAB_STARTUP_GRACE invalido: ${STARTUP_GRACE}" "$EX_USAGE" ;; esac
# El backend de display es error de USO y se valida antes de tocar disco: si se
# dejaba para despues del checksum de la imagen, un valor invalido hacia correr
# el sha256sum completo (imagen de varios GiB) antes de rechazarlo — el test de
# argumentos se colgaba >120s en vez de devolver 2.
case "$DISPLAY_BACKEND" in
    auto|gtk|sdl) ;;
    *) fail "backend de display invalido: ${DISPLAY_BACKEND} (validos: gtk, sdl)" "$EX_USAGE" ;;
esac
[ "$SMP" -gt 0 ] || fail "--smp debe ser >= 1 (recibido: ${SMP})" "$EX_USAGE"
[ "$MEM_MB" -ge 512 ] || fail "--mem debe ser >= 512 MiB (recibido: ${MEM_MB})" "$EX_USAGE"

# Rechazo explicito de KVM: en este host su init falla, no se intenta nunca.
if [ "$ACCEL" != "tcg" ]; then
    fail "acelerador '${ACCEL}' rechazado: este laboratorio usa exclusivamente TCG (KVM no esta disponible en el host y su init ya fallo)" "$EX_USAGE"
fi

# Imagen por defecto segun el contrato de tools/build/lib/common.sh.
ORION_ARCH="${ORION_ARCH:-amd64}"
ORION_OUT="${ORION_OUT:-${REPO_ROOT}/build/out}"
if [ -z "$IMAGE" ]; then
    ORION_VERSION="desconocida"
    [ -r "${REPO_ROOT}/VERSION" ] && ORION_VERSION=$(tr -d '[:space:]' <"${REPO_ROOT}/VERSION")
    IMAGE="${ORION_OUT}/orion-os-${ORION_VERSION}-${ORION_ARCH}.img"
fi

trace "=== orion lab-run-gui — sesion grafica TCG/WSLg ==="
trace "repo=${REPO_ROOT}"
info "imagen:  ${IMAGE}"
info "accel:   tcg (kvm rechazado por diseno)"
info "recursos: -smp ${SMP} -m ${MEM_MB}"
info "sesiones: ${SESSIONS_DIR}"

# --- 1. WSL -----------------------------------------------------------------
kernel=$(uname -r 2>/dev/null || echo desconocido)
case "$kernel" in
    *microsoft*) ok "kernel WSL: ${kernel}" ;;
    *)
        if [ "$ASSUME_WSL" = "1" ]; then
            warn "chequeo de WSL omitido por ORION_LAB_ASSUME_WSL=1 (kernel=${kernel})"
        else
            fail "no se ejecuta dentro de WSL (kernel=${kernel}); este runner es del laboratorio WSL2" "$EX_NOT_WSL"
        fi ;;
esac

# --- 2. QEMU + TCG ----------------------------------------------------------
case "$QEMU_BIN" in
    */*) [ -x "$QEMU_BIN" ] || fail "QEMU no ejecutable: ${QEMU_BIN}" "$EX_QEMU" ;;
    *)   command -v "$QEMU_BIN" >/dev/null 2>&1 \
             || fail "QEMU no disponible: ${QEMU_BIN} no esta en PATH (instalar qemu-system-x86)" "$EX_QEMU" ;;
esac
QEMU_VERSION="$("$QEMU_BIN" --version 2>/dev/null | head -n 1 | tr -d '\r')"
[ -n "$QEMU_VERSION" ] || fail "no se pudo leer la version de ${QEMU_BIN}" "$EX_QEMU"
ok "qemu: ${QEMU_VERSION}"
if "$QEMU_BIN" -accel help 2>/dev/null | tr -d '\r' | grep -qx 'tcg'; then
    ok "TCG disponible"
else
    fail "TCG no disponible en ${QEMU_BIN} (-accel help no lista tcg)" "$EX_QEMU"
fi

# --- 3. imagen --------------------------------------------------------------
[ -e "$IMAGE" ] || fail "no existe la imagen: ${IMAGE} (construirla con: ORION_WITH_GRAPHICAL=1 tools/build/build.sh)" "$EX_IMAGE"
[ -f "$IMAGE" ] || fail "la imagen no es un archivo regular: ${IMAGE}" "$EX_IMAGE"
IMG_BYTES=$(wc -c <"$IMAGE" 2>/dev/null | tr -d ' ')
case "$IMG_BYTES" in ''|*[!0-9]*) fail "no se pudo medir la imagen: ${IMAGE}" "$EX_IMAGE" ;; esac
[ "$IMG_BYTES" -gt 0 ] || fail "la imagen esta vacia (0 bytes): ${IMAGE}" "$EX_IMAGE"

IMG_SHA=""
if [ -f "${IMAGE}.sha256" ]; then
    if command -v sha256sum >/dev/null 2>&1; then
        if ( cd -- "$(dirname -- "$IMAGE")" && sha256sum -c --status "$(basename -- "${IMAGE}").sha256" ); then
            IMG_SHA=$(cut -d' ' -f1 "${IMAGE}.sha256" 2>/dev/null)
            ok "checksum de imagen verificado (${IMG_SHA})"
        else
            fail "checksum invalido: ${IMAGE}.sha256 no coincide con la imagen" "$EX_IMAGE"
        fi
    else
        warn "sha256sum no disponible: no se verifica ${IMAGE}.sha256"
    fi
else
    warn "sin ${IMAGE}.sha256: no se verifica integridad de la imagen"
fi
if [ -z "$IMG_SHA" ] && command -v sha256sum >/dev/null 2>&1; then
    IMG_SHA=$(sha256sum "$IMAGE" 2>/dev/null | cut -d' ' -f1)
fi

if command -v parted >/dev/null 2>&1; then
    LAYOUT=$(parted -s -- "$IMAGE" unit MiB print 2>&1)
    if [ $? -ne 0 ]; then
        printf '%s\n' "$LAYOUT" | sed 's/^/     /'
        fail "la imagen no tiene una tabla de particiones legible (parted fallo): ${IMAGE}" "$EX_IMAGE"
    fi
    if printf '%s\n' "$LAYOUT" | grep -q 'ORIONROOT'; then
        ok "GPT valida con particion ORIONROOT"
    elif printf '%s\n' "$LAYOUT" | grep -q 'ORIONESP'; then
        ok "GPT valida con particion ORIONESP"
    else
        printf '%s\n' "$LAYOUT" | sed 's/^/     /'
        fail "la imagen no contiene particiones de ORION OS (ORIONESP/ORIONROOT): ${IMAGE}" "$EX_IMAGE"
    fi
else
    warn "parted no disponible: solo se valido tamano y checksum de la imagen"
fi
ok "imagen: ${IMAGE} ($(( IMG_BYTES / 1048576 )) MiB)"

# --- 4. firmware OVMF -------------------------------------------------------
OVMF_CODE=""
if [ -n "$OVMF_CODE_OVERRIDE" ]; then
    [ -f "$OVMF_CODE_OVERRIDE" ] || fail "OVMF_CODE indicado no existe: ${OVMF_CODE_OVERRIDE}" "$EX_FIRMWARE"
    OVMF_CODE=$OVMF_CODE_OVERRIDE
else
    for c in /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/OVMF/OVMF_CODE.fd /usr/share/ovmf/OVMF.fd; do
        [ -f "$c" ] && { OVMF_CODE=$c; break; }
    done
fi
[ -n "$OVMF_CODE" ] || fail "no se encontro el firmware OVMF (paquete ovmf); usar ORION_LAB_OVMF_CODE" "$EX_FIRMWARE"
ok "firmware: ${OVMF_CODE}"

OVMF_VARS_SRC=""
if [ -n "$OVMF_VARS_OVERRIDE" ]; then
    if [ -f "$OVMF_VARS_OVERRIDE" ]; then OVMF_VARS_SRC=$OVMF_VARS_OVERRIDE;
    else warn "OVMF_VARS indicado no existe: ${OVMF_VARS_OVERRIDE} (se arranca sin NVRAM persistente)"; fi
else
    for c in /usr/share/OVMF/OVMF_VARS_4M.fd /usr/share/OVMF/OVMF_VARS.fd; do
        [ -f "$c" ] && { OVMF_VARS_SRC=$c; break; }
    done
fi

# --- 5. entorno grafico WSLg ------------------------------------------------
if [ "$DISPLAY_BACKEND" = "auto" ]; then
    DISPLAY_BACKEND=""
    for b in gtk sdl; do
        if "$QEMU_BIN" -display help 2>/dev/null | tr -d '\r' | grep -qw "$b"; then
            DISPLAY_BACKEND=$b; break
        fi
    done
    [ -n "$DISPLAY_BACKEND" ] || fail "QEMU no expone backend grafico (gtk/sdl). Instalar qemu-system-gui con: tools/lab/lab-install-qemu-gui.sh" "$EX_DISPLAY"
else
    case "$DISPLAY_BACKEND" in
        gtk|sdl) ;;
        *) fail "backend de display invalido: ${DISPLAY_BACKEND} (validos: gtk, sdl)" "$EX_USAGE" ;;
    esac
    if ! "$QEMU_BIN" -display help 2>/dev/null | tr -d '\r' | grep -qw "$DISPLAY_BACKEND"; then
        fail "el backend '${DISPLAY_BACKEND}' no esta disponible en ${QEMU_BIN} (instalar qemu-system-gui)" "$EX_DISPLAY"
    fi
fi
ok "backend de display: ${DISPLAY_BACKEND}"

[ -n "${DISPLAY:-}" ] || fail "DISPLAY vacio: no hay servidor grafico (WSLg no esta expuesto a esta shell)" "$EX_DISPLAY"
ok "DISPLAY=${DISPLAY}"

X11_SOCKET="${X11_SOCKET_OVERRIDE:-/mnt/wslg/.X11-unix/X${DISPLAY##*:}}"
if [ -e "$X11_SOCKET" ]; then
    ok "socket X11 presente: ${X11_SOCKET}"
else
    fail "socket X11 ausente: ${X11_SOCKET} (WSLg no expone el servidor X11; la ventana no podria abrirse)" "$EX_DISPLAY"
fi
if [ -n "${WAYLAND_DISPLAY:-}" ]; then
    ok "WAYLAND_DISPLAY=${WAYLAND_DISPLAY}"
else
    warn "WAYLAND_DISPLAY vacio (no bloqueante: el backend es X11/gtk)"
fi
if [ -d /mnt/wslg ]; then
    ok "/mnt/wslg montado"
else
    warn "/mnt/wslg no esta montado (WSLg parcial)"
fi

# --- 6. sesion --------------------------------------------------------------
mkdir -p -- "$SESSIONS_DIR" || fail "no se pudo crear el directorio de sesiones: ${SESSIONS_DIR}" "$EX_LAUNCH"

SESSION_ID="$(date -u +%Y%m%dT%H%M%SZ)-$$-${RANDOM}"
SESSION_DIR="${SESSIONS_DIR}/${SESSION_ID}"
mkdir -p -- "$SESSION_DIR" || fail "no se pudo crear la sesion: ${SESSION_DIR}" "$EX_LAUNCH"

QEMU_LOG="${SESSION_DIR}/qemu.log"
SERIAL_LOG="${SESSION_DIR}/serial.log"
RUN_LOG="${SESSION_DIR}/run.log"
VARS_DST="${SESSION_DIR}/ovmf-vars.fd"

: >"$QEMU_LOG"
: >"$SERIAL_LOG"

if [ -n "$OVMF_VARS_SRC" ]; then
    cp -f -- "$OVMF_VARS_SRC" "$VARS_DST" || fail "no se pudo preparar la NVRAM de OVMF: ${VARS_DST}" "$EX_LAUNCH"
fi

# --- 7. arranque ------------------------------------------------------------
qemu_args=(
    -machine "q35,accel=tcg"
    -cpu max
    -smp "$SMP"
    -m "$MEM_MB"
    -drive "if=pflash,format=raw,readonly=on,file=${OVMF_CODE}"
    -drive "if=virtio,format=raw,file=${IMAGE},snapshot=on"
    -netdev user,id=net0
    -device virtio-net-pci,netdev=net0
    -display "$DISPLAY_BACKEND"
    -vga virtio
    -no-reboot
    -serial "file:${SERIAL_LOG}"
)
[ -n "$OVMF_VARS_SRC" ] && qemu_args+=( -drive "if=pflash,format=raw,file=${VARS_DST}" )

info "--- comando QEMU"
info "qemu-system-x86_64 ${qemu_args[*]}"

nohup "$QEMU_BIN" "${qemu_args[@]}" >>"$QEMU_LOG" 2>&1 &
QPID=$!

sleep "$STARTUP_GRACE"

STATUS="started"
EXIT_FINAL="$EX_OK"
if kill -0 "$QPID" 2>/dev/null; then
    ok "QEMU en ejecucion (pid ${QPID})"
else
    wait "$QPID" 2>/dev/null
    QRC=$?
    STATUS="failed_to_start"
    EXIT_FINAL="$EX_LAUNCH"
    warn "QEMU termino durante el arranque (rc=${QRC}); ver ${QEMU_LOG}"
    if [ -s "$QEMU_LOG" ]; then
        tail -n 15 -- "$QEMU_LOG" | sed 's/^/     qemu| /'
    fi
fi

CMDLINE="${QEMU_BIN} ${qemu_args[*]}"
STARTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)

cat >"${SESSION_DIR}/session.json" <<JSON
{
  "schema": 1,
  "session_id": "${SESSION_ID}",
  "status": "${STATUS}",
  "pid": ${QPID},
  "started_at_utc": "${STARTED_AT}",
  "accel": "tcg",
  "smp": ${SMP},
  "mem_mb": ${MEM_MB},
  "display_backend": "${DISPLAY_BACKEND}",
  "display_env": "${DISPLAY}",
  "x11_socket": "${X11_SOCKET}",
  "image": "${IMAGE}",
  "image_bytes": ${IMG_BYTES},
  "image_sha256": "${IMG_SHA}",
  "ovmf_code": "${OVMF_CODE}",
  "ovmf_vars": "${OVMF_VARS_SRC}",
  "qemu_bin": "${QEMU_BIN}",
  "qemu_version": "${QEMU_VERSION}",
  "kernel": "$(uname -r 2>/dev/null || echo desconocido)",
  "repo": "${REPO_ROOT}",
  "cmdline": "${CMDLINE}",
  "qemu_log": "${QEMU_LOG}",
  "serial_log": "${SERIAL_LOG}",
  "run_log": "${RUN_LOG}",
  "sessions_dir": "${SESSIONS_DIR}"
}
JSON

trace "session_id=${SESSION_ID}"
trace "pid=${QPID} status=${STATUS}"
trace "qemu.log=${QEMU_LOG}"
trace "serial.log=${SERIAL_LOG}"

# Marca de "ultima sesion" para el monitor (archivo de texto + symlink best-effort).
printf '%s\n' "$SESSION_ID" >"${SESSIONS_DIR}/latest.session"
ln -sfn -- "$SESSION_ID" "${SESSIONS_DIR}/latest" 2>/dev/null || true

emit_trace "$RUN_LOG" "orion lab-run-gui — sesion ${SESSION_ID} (exit=${EXIT_FINAL})"
trace "run.log=${RUN_LOG}"

if [ "$EXIT_FINAL" -eq "$EX_OK" ]; then
    printf '\nSESION_ABIERTA %s (pid %s)\n' "$SESSION_ID" "$QPID"
    printf 'diagnostico: .jarvis/scripts/wsl-run.cmd tools/lab/lab-monitor.py\n'
    exit "$EX_OK"
fi

fail "QEMU no quedo en ejecucion (sesion ${SESSION_ID} registrada como failed_to_start)" "$EX_LAUNCH"
