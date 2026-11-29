#!/usr/bin/env bash
# ORION OS — pre-flight READ-ONLY de la lista de paquetes graficos contra el archivo apt.
#
# Por que existe: mmdebstrap construye el rootfs de una sola pasada con --include.
# Un solo nombre de paquete inexistente aborta el build entero despues de varios
# minutos. Este script verifica los nombres ANTES, con `apt-get install -s`
# (simulacion: no instala nada en el host).
#
# El host (Ubuntu 26.04 resolute) usa el mismo archivo apt que el guest, asi que
# la simulacion es representativa de lo que el chroot podra resolver.
#
# Uso: .jarvis/scripts/wsl-run.cmd tools/lab/lab-check-packages.sh
# Salida: OK/MISS por paquete; exit 0 solo si todos resuelven.
set -uo pipefail

REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
PKG_FILE="${PKG_FILE:-$REPO/platform/system-base/config/packages-graphical.txt}"

sec() { printf '\n### %s\n' "$*"; }
sec "pre-flight de $(basename "$PKG_FILE")"

[ -f "$PKG_FILE" ] || { echo "FAIL no existe $PKG_FILE"; exit 1; }
echo "     host: $(. /etc/os-release && echo "$PRETTY_NAME") ($(. /etc/os-release && echo "$VERSION_CODENAME"))"

mapfile -t pkgs < <(sed -e 's/#.*//' -e 's/[[:space:]]//g' "$PKG_FILE" | grep -v '^$')
echo "     paquetes declarados: ${#pkgs[@]}"
if [ "${#pkgs[@]}" -eq 0 ]; then
    echo "FAIL la lista esta vacia"
    exit 1
fi

# apt-cache decide si el nombre existe en el archivo; apt-get -s confirma que
# ademas es instalable (dependencias resueltas), que es lo que hace mmdebstrap.
missing=()
uninstallable=()
for p in "${pkgs[@]}"; do
    if ! apt-cache show "$p" >/dev/null 2>&1; then
        printf 'MISS %-34s (el nombre no existe en el archivo apt)\n' "$p"
        missing+=("$p")
        continue
    fi
    if apt-get install -s --no-install-recommends "$p" >/dev/null 2>&1; then
        ver="$(apt-cache policy "$p" 2>/dev/null | awk '/Candidate:/{print $2; exit}')"
        printf 'OK   %-34s %s\n' "$p" "${ver:-?}"
    else
        printf 'FAIL %-34s (existe pero no se resuelve solo)\n' "$p"
        uninstallable+=("$p")
    fi
done

sec "resumen"
echo "     OK: $(( ${#pkgs[@]} - ${#missing[@]} - ${#uninstallable[@]} ))/${#pkgs[@]}"

sec "simulacion conjunta (igual que mmdebstrap --include)"
include="$(IFS=,; echo "${pkgs[*]}")"
if apt-get install -s --no-install-recommends ${include//,/ } >/tmp/orion-lab-pkg-sim.log 2>&1; then
    echo "OK   la lista completa se resuelve en una sola transaccion"
    grep -E '^(Inst|[0-9]+ upgraded|E:)' /tmp/orion-lab-pkg-sim.log | head -n 3 | sed 's/^/     /'
    rc=0
else
    echo "FAIL la lista completa NO se resuelve:"
    grep -E 'E:|Unable|depends|but it is not' /tmp/orion-lab-pkg-sim.log | head -n 20 | sed 's/^/     /'
    rc=1
fi

if [ "${#missing[@]}" -gt 0 ]; then
    sec "dependencias faltantes (documentar, NO instalar a mano en la imagen)"
    printf '     %s\n' "${missing[@]}"
    rc=1
fi
if [ "${#uninstallable[@]}" -gt 0 ]; then
    sec "nombres que existen pero no resuelven"
    printf '     %s\n' "${uninstallable[@]}"
fi

echo
[ "$rc" -eq 0 ] && echo "PAQUETES_OK" || echo "PAQUETES_INCOMPLETOS"
exit "$rc"
