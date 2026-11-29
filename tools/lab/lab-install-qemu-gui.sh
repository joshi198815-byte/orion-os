#!/usr/bin/env bash
# ORION OS — instala el backend de display grafico de QEMU EN EL HOST WSL.
#
# Motivo: Ubuntu 26.04 empaqueta qemu-system-x86 SIN los modulos de UI. La sonda
# tools/lab/lab-env.sh confirmo que solo existen los backends `none` y `curses`,
# asi que no hay forma de abrir una ventana con -display gtk|sdl.
# El paquete qemu-system-gui aporta esos modulos. Se instala en el HOST WSL,
# nunca dentro de la imagen del guest (eso falsearia el build).
#
# No toca Windows, ni particiones, ni la distro (solo agrega un paquete apt).
#
# Uso: .jarvis/scripts/wsl-run.cmd tools/lab/lab-install-qemu-gui.sh
set -uo pipefail

LOG=/var/tmp/orion-lab-apt.log
mkdir -p /var/tmp

echo "### paquete qemu-system-gui"
if dpkg-query -W -f='${Status} ${Version}\n' qemu-system-gui 2>/dev/null | grep -q 'install ok installed'; then
    echo "OK   qemu-system-gui ya instalado: $(dpkg-query -W -f='${Version}' qemu-system-gui)"
else
    echo "     instalando qemu-system-gui (log: $LOG)"
    {
        apt-get update
        DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends qemu-system-gui
    } >"$LOG" 2>&1
    rc=$?
    if [ "$rc" -ne 0 ]; then
        echo "FAIL apt-get rc=$rc — ultimas lineas del log:"
        tail -n 25 "$LOG" | sed 's/^/     /'
        exit 1
    fi
    echo "OK   qemu-system-gui instalado: $(dpkg-query -W -f='${Version}' qemu-system-gui 2>/dev/null)"
fi

echo
echo "### backends de display despues de instalar"
if qemu-system-x86_64 -display help 2>&1 | grep -qw gtk; then
    echo "OK   backend gtk disponible"
    rc=0
else
    echo "FAIL backend gtk sigue sin aparecer"
    qemu-system-x86_64 -display help 2>&1 | sed 's/^/     /'
    rc=1
fi
if qemu-system-x86_64 -display help 2>&1 | grep -qw sdl; then
    echo "OK   backend sdl disponible (fallback)"
else
    echo "     backend sdl no disponible (no bloqueante si gtk funciona)"
fi

# GTK necesita librerias de cliente y un tema minimo para abrir la ventana.
echo
echo "### librerias GTK del host"
for lib in libgtk-3-0t64 libgtk-3-0 libepoxy0 libgbm1; do
    if dpkg-query -W -f='${Status}' "$lib" 2>/dev/null | grep -q 'install ok installed'; then
        echo "OK   $lib"
    else
        echo "     $lib ausente"
    fi
done

echo
[ "$rc" -eq 0 ] && echo "QEMU_GUI_OK" || echo "QEMU_GUI_FAIL"
exit "$rc"
