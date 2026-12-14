#!/usr/bin/env bash
# Instala lo minimo para ver el escritorio en el NAVEGADOR, con timeouts cortos.
#
# Estado medido: `pip3` esta presente, pero ni websockify ni noVNC quedaron
# instalados (la descarga de GitHub no llego a completarse en la corrida previa,
# que fue interrumpida). Se hace por partes, cada una verificada:
#
#   1. websockify por pip (con --break-system-packages: en Arch el Python del
#      sistema esta marcado como gestionado externamente).
#   2. noVNC: zip oficial de GitHub. Si GitHub no responde, se deja constancia y
#      NO se promete la URL del navegador.
set -uo pipefail

LOG=/root/novnc2.log
: > "$LOG"

echo "=== 1. pip ===" | tee -a "$LOG"
command -v pip3 >/dev/null 2>&1 && echo "PIP3=OK $(pip3 --version 2>&1 | head -1)" | tee -a "$LOG" \
  || { echo "PIP3=FALTA" | tee -a "$LOG"; exit 1; }

echo "=== 2. websockify ===" | tee -a "$LOG"
if command -v websockify >/dev/null 2>&1; then
  echo "WEBSOCKIFY=ya_esta" | tee -a "$LOG"
else
  timeout 180 pip3 install --break-system-packages --no-cache-dir websockify >>"$LOG" 2>&1
  CODIGO=$?
  echo "PIP_EXIT=$CODIGO" | tee -a "$LOG"
fi
if command -v websockify >/dev/null 2>&1; then
  echo "WEBSOCKIFY=OK $(command -v websockify)" | tee -a "$LOG"
else
  echo "WEBSOCKIFY=FALLA" | tee -a "$LOG"
  tail -15 "$LOG"
  exit 1
fi

echo "=== 3. noVNC ===" | tee -a "$LOG"
if [ -f /opt/novnc/vnc.html ]; then
  echo "NOVNC=ya_esta" | tee -a "$LOG"
else
  command -v curl >/dev/null 2>&1 || pacman -S --noconfirm --needed curl >>"$LOG" 2>&1
  command -v unzip >/dev/null 2>&1 || pacman -S --noconfirm --needed unzip >>"$LOG" 2>&1

  rm -f /tmp/nv.zip
  URL="https://codeload.github.com/novnc/noVNC/zip/refs/tags/v1.5.0"
  echo "DESCARGANDO=$URL" | tee -a "$LOG"
  # --max-time acotado: si GitHub no responde no se cuelga el turno entero.
  timeout 150 curl -sSL --max-time 120 "$URL" -o /tmp/nv.zip >>"$LOG" 2>&1
  echo "CURL_EXIT=$? BYTES=$(stat -c %s /tmp/nv.zip 2>/dev/null || echo 0)" | tee -a "$LOG"

  if [ -s /tmp/nv.zip ]; then
    rm -rf /opt/novnc /tmp/noVNC-1.5.0
    unzip -q /tmp/nv.zip -d /tmp >>"$LOG" 2>&1
    if [ -d /tmp/noVNC-1.5.0 ]; then
      mv /tmp/noVNC-1.5.0 /opt/novnc
      echo "NOVNC=descomprimido" | tee -a "$LOG"
    fi
  fi
fi

echo "=== 4. verificacion ===" | tee -a "$LOG"
fallas=0
[ -f /opt/novnc/vnc.html ] && echo "CHECK_VNC_HTML=OK" | tee -a "$LOG" \
  || { echo "CHECK_VNC_HTML=FALTA" | tee -a "$LOG"; fallas=$((fallas+1)); }
[ -f /opt/novnc/vnc_lite.html ] || [ -f /opt/novnc/core/rfb.js ] \
  && echo "CHECK_CLIENTE=OK" | tee -a "$LOG" \
  || { echo "CHECK_CLIENTE=FALTA" | tee -a "$LOG"; fallas=$((fallas+1)); }
command -v websockify >/dev/null 2>&1 && echo "CHECK_WEBSOCKIFY=OK" | tee -a "$LOG" \
  || { echo "CHECK_WEBSOCKIFY=FALTA" | tee -a "$LOG"; fallas=$((fallas+1)); }

echo "FALLAS=$fallas" | tee -a "$LOG"
if [ "$fallas" -gt 0 ]; then
  echo "NOVNC_LISTO=NO"
  exit 1
fi
echo "NOVNC_LISTO=SI carpeta=/opt/novnc"
