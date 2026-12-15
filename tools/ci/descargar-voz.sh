#!/usr/bin/env bash
# Descarga la voz offline de ORION OS dentro del airootfs antes de mkarchiso.
#
# Que baja (mismas piezas que usa MoonOS en moonos/luna-recursos.sh, medido):
#   Todo va bajo $ROOT/usr/share/orion/voz (un solo arbol, el que la ISO
#   demostro conservar; usr/lib/orion-voz no llegaba al airootfs.sfs):
#   1. vosk (rueda oficial de PyPI) -> voz/python/vosk (libvosk.so adentro)
#   2. modelo chico de espanol de Vosk -> voz/modelo
#   3. Piper (texto -> voz) -> voz/piper/piper
#   4. voces es_AR/daniela y es_MX/claude -> voz/voces
#
# Contrato de salida (se lee, no se asume):
#   VOZ=OK libvosk=<si> modelo=<si> piper=<si> voces=<n>
#   VOZ=FAIL motivo=<cual>
# exit 0 solo si imprimio VOZ=OK. Idempotente: si ya esta descargado no rebaja
# (salvo ORION_VOZ_FORZAR=1), asi que repetir el build no cuesta red.
set -uo pipefail

ROOT="${1:?falta la carpeta airootfs}"
LIB="$ROOT/usr/share/orion/voz"
PKGDIR="$LIB/python"
DAT="$ROOT/usr/share/orion/voz"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$PKGDIR" "$DAT/voces" "$LIB/piper"

# Se descomprime con bsdtar (libarchive trae pacman en Arch base). `unzip` NO
# esta en el contenedor archlinux:latest: el primer build murio con
# `modelo_sin_am` sin decir que faltaba la herramienta (run 49614768782).
command -v bsdtar >/dev/null 2>&1 || { echo "VOZ=FAIL motivo=sin_bsdtar"; exit 1; }

VOSK_WHL="https://files.pythonhosted.org/packages/fc/ca/83398cfcd557360a3d7b2d732aee1c5f6999f68618d1645f38d53e14c9ff/vosk-0.3.45-py3-none-manylinux_2_12_x86_64.manylinux2010_x86_64.whl"
VOSK_WHL_SHA="25e025093c4399d7278f543568ed8cc5460ac3a4bf48c23673ace1e25d26619f"
MODELO_ZIP="https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip"
PIPER_TGZ="https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_linux_x86_64.tar.gz"
HF="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/es"
VOCES=("es_AR/daniela/high/es_AR-daniela-high" "es_MX/claude/high/es_MX-claude-high")

bajar() {  # bajar <url> <destino> [sha256]
  local url="$1" dst="$2" sum="${3:-}" i
  for i in 1 2 3; do
    if curl -fsSL --retry 2 --connect-timeout 30 -o "$dst" "$url"; then
      if [ -z "$sum" ] || echo "$sum  $dst" | sha256sum -c --status; then
        return 0
      fi
      echo "VOZ: huella incorrecta en $(basename "$dst")"
      return 1
    fi
    sleep 3
  done
  echo "VOZ: no se pudo bajar $url"
  return 1
}

# comprobar que un zip/tar no quedo a medias: el tamano minimo lo atrapa
por_tamano() {  # por_tamano <archivo> <min bytes>
  local f="$1" min="$2"
  [ -f "$f" ] && [ "$(stat -c %s "$f")" -ge "$min" ]
}

# 1) vosk (rueda) -> paquete python para importar en el asistente
if [ "${ORION_VOZ_FORZAR:-0}" != "1" ] && [ -f "$PKGDIR/vosk/__init__.py" ] && [ -f "$PKGDIR/vosk/libvosk.so" ]; then
  echo "VOZ: vosk ya esta"
else
  if bajar "$VOSK_WHL" "$TMP/vosk.whl" "$VOSK_WHL_SHA" && por_tamano "$TMP/vosk.whl" 1000000; then
    rm -rf "$PKGDIR/vosk"
    bsdtar -xf "$TMP/vosk.whl" -C "$TMP" 'vosk/*' 2>/dev/null || bsdtar -xf "$TMP/vosk.whl" -C "$TMP"
    [ -f "$TMP/vosk/__init__.py" ] || { echo "VOZ=FAIL motivo=vosk_sin_init"; exit 1; }
    mv "$TMP/vosk" "$PKGDIR/vosk"
    echo "VOZ: vosk listo"
  else
    echo "VOZ=FAIL motivo=vosk"; exit 1
  fi
fi

# 2) modelo espanol de Vosk
if [ "${ORION_VOZ_FORZAR:-0}" != "1" ] && [ -f "$DAT/modelo/am/final.mdl" ]; then
  echo "VOZ: modelo ya esta"
else
  if bajar "$MODELO_ZIP" "$TMP/modelo.zip" && por_tamano "$TMP/modelo.zip" 10000000; then
    rm -rf "$TMP/dm" "$DAT/modelo"
    mkdir -p "$TMP/dm"
    bsdtar -xf "$TMP/modelo.zip" -C "$TMP/dm" || { echo "VOZ=FAIL motivo=modelo_tar"; exit 1; }
    CANDIDATO="$(find "$TMP/dm" -maxdepth 3 -type d -name am | head -1)"
    [ -n "$CANDIDATO" ] || { echo "VOZ=FAIL motivo=modelo_sin_am"; exit 1; }
    mv "$(dirname "$CANDIDATO")" "$DAT/modelo"
    echo "VOZ: modelo listo"
  else
    echo "VOZ=FAIL motivo=modelo"; exit 1
  fi
fi

# 3) Piper: binario con sus librerias (el tar trae piper/piper)
if [ "${ORION_VOZ_FORZAR:-0}" != "1" ] && [ -x "$LIB/piper/piper" ]; then
  echo "VOZ: piper ya esta"
else
  if bajar "$PIPER_TGZ" "$TMP/piper.tgz" && por_tamano "$TMP/piper.tgz" 1000000; then
    rm -rf "$LIB/piper" && mkdir -p "$LIB"
    tar -xzf "$TMP/piper.tgz" -C "$LIB" || { echo "VOZ=FAIL motivo=piper_tar"; exit 1; }
    [ -f "$LIB/piper/piper" ] || { echo "VOZ=FAIL motivo=piper_sin_bin"; exit 1; }
    chmod +x "$LIB/piper/piper"
    echo "VOZ: piper listo"
  else
    echo "VOZ=FAIL motivo=piper"; exit 1
  fi
fi

# 4) voces en espanol (onnx + onnx.json)
for voz in "${VOCES[@]}"; do
  nombre="$(basename "$voz")"
  if [ "${ORION_VOZ_FORZAR:-0}" != "1" ] && [ -f "$DAT/voces/$nombre.onnx" ] && [ -f "$DAT/voces/$nombre.onnx.json" ]; then
    echo "VOZ: $nombre ya esta"
    continue
  fi
  if bajar "$HF/$voz.onnx" "$DAT/voces/$nombre.onnx" && por_tamano "$DAT/voces/$nombre.onnx" 10000000 \
     && bajar "$HF/$voz.onnx.json" "$DAT/voces/$nombre.onnx.json"; then
    echo "VOZ: voz $nombre lista"
  else
    echo "VOZ=FAIL motivo=voz_$nombre"; exit 1
  fi
done

# 4b) PYTHONPATH para `import vosk` fuera del asistente. NO se puede escribir
#     un .pth en preparar.sh: los site-packages de python todavia no existen
#     (los instala mkarchiso despues de copiar el airootfs). Medido en el run
#     49622575682: el .pth no se escribio en ningun lado.
mkdir -p "$ROOT/etc/profile.d"
cat > "$ROOT/etc/profile.d/orion-voz.sh" <<'PERFIL'
export PYTHONPATH="/usr/share/orion/voz/python${PYTHONPATH:+:$PYTHONPATH}"
PERFIL
echo "VOZ: profile.d orion-voz.sh listo"

# 5) veredicto: se comprueba el resultado, no la intencion
VOCES_OK=$(ls "$DAT/voces"/*.onnx 2>/dev/null | wc -l)
if [ -f "$PKGDIR/vosk/__init__.py" ] && [ -f "$PKGDIR/vosk/libvosk.so" ] \
   && [ -f "$DAT/modelo/am/final.mdl" ] && [ -x "$LIB/piper/piper" ] \
   && [ "$VOCES_OK" -ge 1 ]; then
  du -sh "$LIB" "$DAT" 2>/dev/null || true
  echo "VOZ=OK libvosk=si modelo=si piper=si voces=$VOCES_OK"
  exit 0
fi
echo "VOZ=FAIL motivo=incompleto libvosk=$([ -f "$PKGDIR/vosk/libvosk.so" ] && echo si || echo no) modelo=$([ -f "$DAT/modelo/am/final.mdl" ] && echo si || echo no) piper=$([ -x "$LIB/piper/piper" ] && echo si || echo no) voces=$VOCES_OK"
exit 1
