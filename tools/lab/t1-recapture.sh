#!/usr/bin/env bash
# ORION OS - T1 recaptura. Versionado en tools/lab/ junto al resto del pipeline
# (antes vivia en .jarvis/scripts/, fuera de git: la corrida dependia de un
# fichero que no viajaba con el repo).
#
# Hace, en orden:
#   0) PREFLIGHT: la copia de trabajo del lab tiene que tener la sonda
#      /usr/local/bin/orion-p6-dock.sh y el sidecar sha al dia. Si falta, se
#      aborta RUIDOSO: sin sonda cargada no hay marca P6MARK windows_tracked y
#      el gate (tools/lab/t1-dock-gate.sh) devolveria AUSENTE por infraestructura,
#      que es exactamente el falso negativo que esta tarea tiene que descartar.
#   1) archiva TODA la evidencia de la corrida anterior como prev-run-<stamp>
#      (identificada por timestamp de corrida: la evidencia nueva no se mezcla
#      con la vieja, ni se reutiliza el PNG anterior como si fuera de esta).
#   2) limpia frames P6 viejos que el glob del pipeline podria mezclar.
#   3) lanza el pipeline VERSIONADO tools/lab/desktop-prove.sh en background.
#
# Uso: bash tools/lab/t1-recapture.sh            (lanza y vuelve)
#      bash tools/lab/t1-recapture.sh --fg       (corre en primer plano)
set -uo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
LAB=/var/tmp/orion-lab
P6="$REPO/docs/evidence/desktop-mvp/p6-dock"
ED="$REPO/docs/evidence/phase4-desktop"
STAMP=$(date -u '+%Y-%m-%dT%H%MZ')
PREV="$LAB/archive/p6-dock-prev-run-$STAMP"
LOG=$LAB/logs/t1-recapture-$STAMP.log
FOREGROUND=${1:-}

say() { printf '%s t1-recapture: %s\n' "$(date -u '+%H:%M:%SZ')" "$*"; }
die() { say "FAIL: $*"; echo "T1_RECAPTURE=ABORT $*"; exit 2; }

# ---------------------------------------------------------- 0. preflight
say "== 0. preflight: sonda del Dock dentro de la imagen =="
[ -f "$REPO/tools/lab/desktop-prove.sh" ]       || die "falta tools/lab/desktop-prove.sh"
[ -f "$REPO/tools/lab/t1-dock-gate.sh" ]        || die "falta tools/lab/t1-dock-gate.sh"
[ -f "$REPO/tools/lab/guest-p6-dock.sh" ]       || die "falta tools/lab/guest-p6-dock.sh"
[ -f "$REPO/tools/lab/img-inject-p6-dock.sh" ]  || die "falta tools/lab/img-inject-p6-dock.sh"
mkdir -p "$LAB/logs"

PF=$(bash "$REPO/tools/lab/lab-refresh-image-sha.sh" 2>&1)
PF_RC=$?
printf '%s\n' "$PF" | sed 's/^/   /'
if [ "$PF_RC" -ne 0 ]; then
  # La sonda no esta en la imagen: se inyecta desde la fuente versionada.
  say "sonda ausente o imagen no montable (rc=$PF_RC); reinyectando desde tools/lab/guest-p6-dock.sh"
  INJ=$(bash "$REPO/tools/lab/img-inject-p6-dock.sh" 2>&1)
  INJ_RC=$?
  printf '%s\n' "$INJ" | tail -12 | sed 's/^/   /'
  [ "$INJ_RC" -eq 0 ] || die "la inyeccion de la sonda fallo (rc=$INJ_RC)"
  PF=$(bash "$REPO/tools/lab/lab-refresh-image-sha.sh" 2>&1)
  PF_RC=$?
  printf '%s\n' "$PF" | sed 's/^/   /'
  [ "$PF_RC" -eq 0 ] || die "tras inyectar, la imagen sigue sin la sonda"
fi
printf '%s\n' "$PF" | grep -q 'probe_p6=si' || die "la imagen no declara probe_p6=si"
printf '%s\n' "$PF" | grep -q 'SIDECAR_REFRESH=OK' || die "sidecar sha no quedo al dia"
say "PREFLIGHT=OK probe_p6=si sidecar al dia"

# ------------------------------------------ 1. archivar corrida anterior
# El archivo va FUERA del arbol de trabajo (/var/tmp/orion-lab/archive): la
# evidencia versionada (dock-ventanas.png, t1-dock-verdict.txt...) tiene que
# seguir en su ruta, que es la que citan docs/evidence/.../README.md y
# DESKTOP-MVP-STATUS.md. Moverla dentro del repo dejaba rutas muertas y metia
# copias nuevas de PPM/PNG en cada corrida (el repo crecia sin techo).
say "== 1. archivo corrida anterior en $PREV =="
mkdir -p "$PREV"
moved=0
for f in "$P6"/*; do
  [ -e "$f" ] || continue
  case "$(basename "$f")" in
    README.md|prev-run-*) continue ;;
  esac
  cp -a "$f" "$PREV/" 2>/dev/null && moved=$((moved+1))
done
say "   copiados $moved elementos: $(ls -1 "$PREV" | tr '\n' ' ')"
say "   (copia, no movido: las rutas versionadas de p6-dock/ siguen vivas)"

# ------------------------------ 2. limpiar frames P6 viejos del arbol
say "== 2. limpiando frames P6 previos en phase4-desktop =="
rm -f "$ED"/desk-p6-*.ppm "$ED"/desk-p6-*.png
say "   quedan $(ls -1 "$ED"/desk-p6-* 2>/dev/null | wc -l) frames P6 en $ED"

# ------------------------------------------------ 3. lanzar pipeline
say "== 3. pipeline versionado tools/lab/desktop-prove.sh (log $LOG) =="
cd "$REPO" || die "no se pudo entrar en $REPO"
if [ "$FOREGROUND" = "--fg" ]; then
  bash tools/lab/desktop-prove.sh 2>&1 | tee "$LOG"
  RC=${PIPESTATUS[0]}
  echo "T1_RECAPTURE=DONE rc=$RC log=$LOG prev=$PREV"
  exit "$RC"
fi
setsid nohup bash tools/lab/desktop-prove.sh > "$LOG" 2>&1 &
say "   launched pid=$! log=$LOG"
echo "T1_RECAPTURE=LAUNCHED log=$LOG prev=$PREV"
