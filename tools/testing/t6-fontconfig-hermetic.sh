#!/usr/bin/env bash
# T6 — prueba hermética de la regla fontconfig de ORION.
#
# No arranca QEMU: construye un directorio de config temporal que contiene las
# MISMAS reglas de la imagen (las de conf.d del rootfs del laboratorio) MAS
# 60-orion-inter.conf, apunta FONTCONFIG_PATH ahí y consulta fc-match. Sirve
# para demostrar que la regla promueve Inter, con los nombres de familia REALES
# que declaran los OTF de fonts-inter (no con lo que suponemos que se llaman).
set +e

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
ROOTFS="${ORION_ROOTFS:-/var/tmp/orion-lab/rootfs}"
RULE="$REPO/platform/system-base/config/fontconfig/60-orion-inter.conf"
WORK="${TMPDIR:-/tmp}/t6-fontconfig"
CONFD="$WORK/conf.d"

echo "=== T6 FONTCONFIG HERMETIC ==="
echo "ROOTFS=$ROOTFS"
echo "RULE=$RULE"
[ -f "$RULE" ] || { echo "RULE=MISSING"; exit 1; }
[ -d "$ROOTFS/usr/share/fonts" ] || { echo "FONTS=MISSING"; exit 1; }
echo "RULE=OK"

echo
echo "--- familias / estilos declarados por los OTF de fonts-inter ---"
FAMILIES="$(fc-query --format='%{family}\n' "$ROOTFS"/usr/share/fonts/opentype/inter/Inter-Regular.otf 2>/dev/null | tr '\n' '|')"
echo "FAMILIES_Inter-Regular=$FAMILIES"
FC_QUERY_COUNT="$(fc-query --format='%{family}\n' "$ROOTFS"/usr/share/fonts/opentype/inter/*.otf 2>/dev/null | sort -u | wc -l)"
echo "FAMILY_TOKENS_DISTINCT=$FC_QUERY_COUNT"
fc-query --format='  family=%{family} style=%{style} file=%{file}\n' \
    "$ROOTFS"/usr/share/fonts/opentype/inter/Inter-Regular.otf \
    "$ROOTFS"/usr/share/fonts/opentype/inter/Inter-Medium.otf 2>/dev/null

rm -rf "$CONFD"
mkdir -p "$CONFD"
# Reglas de serie de la imagen (mismas que conf.d del rootfs), para que la
# comparación "antes / después" no dependa de la distro del host.
cp -a "$ROOTFS"/etc/fonts/conf.d/*.conf "$CONFD"/ 2>/dev/null
echo
echo "CONF_D_COPIES=$(ls -1 "$CONFD" | wc -l)"

run_match() { # $1 = etiqueta, $2 = patron
    printf '%-34s -> ' "$1"
    FONTCONFIG_PATH="$WORK" FONTCONFIG_FILE="$WORK/fonts.conf" \
        fc-match "$2" 2>&1 | head -n 1
}

# fonts.conf mínimo: conf.d del rootfs + la carpeta de fuentes del rootfs.
cat >"$WORK/fonts.conf" <<EOF
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">
<fontconfig>
  <dir>$ROOTFS/usr/share/fonts</dir>
  <cachedir>$WORK/cache</cachedir>
  <include ignore_missing="yes">$CONFD</include>
</fontconfig>
EOF

echo
echo "--- ANTES: sin 60-orion-inter.conf ---"
rm -f "$CONFD/60-orion-inter.conf"
run_match "sans-serif" "sans-serif"
run_match "Inter" "Inter"
run_match "Noto Sans" "Noto Sans"

echo
echo "--- DESPUES: con 60-orion-inter.conf installada ---"
cp "$RULE" "$CONFD/60-orion-inter.conf"
run_match "sans-serif" "sans-serif"
run_match "sans" "sans"
run_match "Inter" "Inter"
run_match "Inter:weight=bold" "Inter:weight=bold"
run_match "DejaVu Sans" "DejaVu Sans"
# La regla NO debe reescribir una familia existente pedida por nombre.
run_match "Noto Sans (explicita)" "Noto Sans"
run_match "Noto Sans Mono (explicita)" "Noto Sans Mono"

echo
echo "--- familias realmente instaladas en el rootfs (para leer los fallbacks) ---"
for fam in "DejaVu Sans" "Noto Sans" "Noto Sans Mono" "Noto Color Emoji" "Inter"; do
    n="$(FONTCONFIG_PATH="$WORK" FONTCONFIG_FILE="$WORK/fonts.conf" fc-list ":family=$fam" 2>/dev/null | wc -l)"
    echo "INSTALLED \"$fam\" archivos=$n"
done

echo
echo "--- regla efectiva (fc-match -v family) ---"
FONTCONFIG_PATH="$WORK" FONTCONFIG_FILE="$WORK/fonts.conf" \
    fc-match -v sans-serif 2>/dev/null | grep -E '^\s+(family|file|index):' | head -n 6

echo
echo "--- autoalias generico que NO debe romperse ---"
for g in serif monospace emoji; do
    printf '%-34s -> ' "$g"
    FONTCONFIG_PATH="$WORK" FONTCONFIG_FILE="$WORK/fonts.conf" fc-match "$g" 2>&1 | head -n 1
done

echo
echo "=== END ==="
exit 0
