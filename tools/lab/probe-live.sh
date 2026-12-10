#!/usr/bin/env bash
# Sonda rápida: qué hay disponible para correr ORION Shell en vivo.
set -u
echo "== os =="; . /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-?} $(uname -r)"
echo "== sesion =="; echo "WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-}"; echo "DISPLAY=${DISPLAY:-}"; echo "XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-}"
ls -1 "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}" 2>/dev/null | tr '\n' ' '; echo
echo "== runtimes =="
for b in qml qml6 qmlscene qmlscene6 orion-shell cmake g++ ninja make; do
  printf '%-12s %s\n' "$b" "$(command -v "$b" || echo -)"
done
echo "== qt6 =="
command -v qmake6 >/dev/null && qmake6 -query QT_VERSION
dpkg -l 2>/dev/null | awk '/qt6-(base|declarative|wayland)-dev|layer-shell|^ii  qml6/{print $2, $3}'
echo "== shell src =="
ls -1 /mnt/c/jarvis/desktop/shell/orion-shell 2>/dev/null | tr '\n' ' '; echo
echo "== build previo =="
ls -d /mnt/c/jarvis/desktop/shell/orion-shell/build* 2>/dev/null || echo none
