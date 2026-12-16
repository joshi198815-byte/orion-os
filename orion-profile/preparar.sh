#!/usr/bin/env bash
# Prepara el perfil antes de llamar a mkarchiso.
#
# Que resuelve
# ------------
# 1. **Enlaces de systemd.** Habilitar `sddm` requiere un symlink en
#    `multi-user.target.wants/`. Un symlink no se puede versionar desde Windows
#    (git falla al leerlo), asi que el repo trae un preset de texto
#    (`99-orion.preset`) y los enlaces se crean ACA, en Linux, antes del build.
#    Sin esto la ISO arranca en consola de texto y nunca llega al escritorio.
#
# 2. **Verificacion de la capa ORION.** Si el `airootfs` no se copio con su
#    contenido (el clasico `cp -a airootfs destino/` que anida
#    `airootfs/airootfs`), la ISO arranca vacia: sin locale, sin wallpaper y sin
#    asistente. Se comprueba archivo por archivo y se corta con motivo.
set -uo pipefail

PERFIL="$1"
[ -d "$PERFIL" ] || { echo "PREPARAR=FAIL falta el directorio $PERFIL"; exit 2; }

WAITS="$PERFIL/airootfs/etc/systemd/system/multi-user.target.wants"
mkdir -p "$WAITS"

# 1. Enlaces de systemd. `ln -sfn` es idempotente.
crear_enlace() {
  local unidad="$1"
  local destino="/usr/lib/systemd/system/$unidad"
  ln -sfn "$destino" "$WAITS/$unidad"
  if [ -L "$WAITS/$unidad" ] && [ "$(readlink "$WAITS/$unidad")" = "$destino" ]; then
    echo "ENLACE=OK $unidad"
  else
    echo "ENLACE=FALLA $unidad"
    return 1
  fi
}

crear_enlace sddm.service || exit 3

# Prepara el live antes de sddm: crea el usuario live y su autologin.
# Sin el enlace, la unit no corre y sddm busca un usuario que no existe.
crear_enlace orion-live-setup.service || exit 3
crear_enlace "getty@tty2.service" || exit 3

# El preset tiene que estar para que tambien quede habilitado en el sistema
# instalado (el live usa los enlaces de arriba; el instalado usa el preset).
PRESET="$PERFIL/airootfs/etc/systemd/system-preset/99-orion.preset"
if [ -f "$PRESET" ] && grep -q '^enable sddm.service' "$PRESET"; then
  echo "PRESET=OK"
else
  echo "PRESET=FALLA falta enable sddm.service en 99-orion.preset"
  exit 3
fi

# 2. La capa ORION tiene que estar completa en el perfil de trabajo.
OBLIGATORIOS=(
  "etc/locale.conf"
  "etc/locale.gen"
  "etc/mkinitcpio.conf"
  "etc/skel/.config/kdeglobals"
  "usr/local/bin/orion-asistente"
  "usr/share/color-schemes/ORION.colors"
  "usr/share/sddm/themes/orion/theme.conf"
  "usr/share/wallpapers/orion/ORION_OS_Wallpaper_Interfaz.jpg"
  "usr/share/wallpapers/orion/ORION_OS_Wallpaper_Identidad.jpg"
  "usr/share/orion/partes/escritorio-futurista-orion-os-espacial/dock-inferior.png"
  "usr/share/orion/iconos/escritorio-futurista-orion-os-espacial-icono-01.png"
  "usr/lib/firefox/distribution/policies.json"
)

FALTAN=0
for archivo in "${OBLIGATORIOS[@]}"; do
  if [ -f "$PERFIL/airootfs/$archivo" ]; then
    echo "CAPA=OK $archivo"
  else
    echo "CAPA=FALTA $archivo"
    FALTAN=$((FALTAN + 1))
  fi
done

if [ "$FALTAN" -gt 0 ]; then
  echo "PREPARAR=FAIL faltan $FALTAN archivos de la capa ORION"
  exit 4
fi

# 3. El locale espanol tiene que estar en locale.gen, o el sistema arranca en
#    ingles aunque locale.conf diga otra cosa.
if grep -q '^es_AR.UTF-8' "$PERFIL/airootfs/etc/locale.gen"; then
  echo "LOCALE_ES=OK"
else
  echo "LOCALE_ES=FALLA"
  exit 4
fi

# 4. Branding del menu de arranque (isolinux/syslinux/grub/systemd-boot).
#    El perfil NO versiona isolinux/ ni efiboot/: build.sh copia la base releng
#    y esos archivos dicen "Arch Linux install medium". Se reescribe el TITULO
#    en los .cfg/.conf de arranque (nunca los kernel params: no llevan esa
#    frase). Si archiso cambia la redaccion se avisa y no se corta el build.
CAMBIO=0
for cfg in "$PERFIL"/isolinux/*.cfg \
           "$PERFIL"/syslinux/*.cfg \
           "$PERFIL"/grub/*.cfg \
           "$PERFIL"/efiboot/loader/loader.conf \
           "$PERFIL"/efiboot/loader/entries/*.conf; do
  [ -f "$cfg" ] || continue
  if grep -qi 'Arch Linux' "$cfg" 2>/dev/null; then
    sed -i 's/Arch Linux install medium/ORION OS live/g; s/Arch Linux/ORION OS/g' "$cfg"
    CAMBIO=$((CAMBIO + 1))
  fi
done
if [ "$CAMBIO" -gt 0 ]; then
  echo "ARRANQUE_MARCA=OK archivos=$CAMBIO"
else
  echo "ARRANQUE_MARCA=AVISO sin_cambios (revisar redaccion de la base archiso)"
fi

# 4b. Kernel linux-zen: la base releng referencia vmlinuz-linux e
#     initramfs-linux.img en sus .cfg/.conf. mkarchiso copia el kernel real por
#     glob (linux-zen deja vmlinuz-linux-zen + initramfs-linux-zen.img), pero
#     las entradas de arranque son estaticas: sin este sed el menu pide un
#     kernel que la ISO no trae y el live no arranca.
KERNEL_MARCA=0
for cfg in "$PERFIL"/isolinux/*.cfg \
           "$PERFIL"/syslinux/*.cfg \
           "$PERFIL"/grub/*.cfg \
           "$PERFIL"/efiboot/loader/loader.conf \
           "$PERFIL"/efiboot/loader/entries/*.conf; do
  [ -f "$cfg" ] || continue
  sed -i -E 's/vmlinuz-linux([^-A-Za-z0-9_]|$)/vmlinuz-linux-zen\1/g; s/initramfs-linux\.img/initramfs-linux-zen.img/g' "$cfg"
  if grep -q 'vmlinuz-linux-zen' "$cfg"; then
    KERNEL_MARCA=$((KERNEL_MARCA + 1))
  fi
done
if [ "$KERNEL_MARCA" -gt 0 ]; then
  echo "ARRANQUE_KERNEL=OK archivos=$KERNEL_MARCA"
else
  echo "ARRANQUE_KERNEL=AVISO sin_referencias_vmlinuz (revisar base archiso)"
fi

# 5. Voz offline (FASE 2): vosk + modelo es + piper + voces es dentro del
#    airootfs. Sin esto `orion-asistente` cae a texto y la promesa de voz no
#    existe. El script es idempotente y publica su propio veredicto (VOZ=OK):
#    si no baja algo, el build se corta aca y no se publica una ISO sin voz.
VOZ_SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/tools/ci/descargar-voz.sh"
if [ ! -f "$VOZ_SCRIPT" ]; then
  echo "VOZ=FAIL motivo=falta_$VOZ_SCRIPT"
  exit 5
fi
bash "$VOZ_SCRIPT" "$PERFIL/airootfs" || {
  CODIGO_VOZ=$?
  echo "PREPARAR=FAIL voz salio $CODIGO_VOZ"
  exit 5
}
# Los binarios de voz tienen que quedar ejecutables en el perfil: el guest
# exige `[ -x .../voz/piper/piper ]` (run 49633068349: CHK_FAIL=voz,
# VOZ_FALTA=:piper; el archivo estaba y el bit no). Se reafirma aca por si el
# perfil se usa sin mkarchiso (el instalador copia el airootfs tal cual).
# OJO: en la ISO este chmod NO alcanza — archiso rearma los modos del airootfs.
# El registro que si se aplica es profiledef.sh -> file_permissions
# (medido en el run 49641168232: aca dio VOZ_BIN=OK modo=755 y el guest vio 644).
for bin_voz in "$PERFIL/airootfs/usr/share/orion/voz/piper/piper" \
               "$PERFIL/airootfs/usr/share/orion/voz/piper/espeak-ng"; do
  if [ -f "$bin_voz" ]; then
    chmod 755 "$bin_voz"
    echo "VOZ_BIN=OK $(basename "$bin_voz") modo=$(stat -c %a "$bin_voz")"
  else
    echo "VOZ_BIN=FALTA $bin_voz"
  fi
done

# 6. Lista de paquetes del instalado (FASE 3): `orion-instalar --auto` instala
#    con pacstrap EN EL LIVE, donde packages.x86_64 no existe. Se copia la
#    lista al airootfs sin los paquetes que solo tienen sentido dentro del ISO
#    (archiso/memtest/syslinux/mkinitcpio-archiso) ni los identificadores de
#    hardware ucode que se agregan igual (no hacen dano, se dejan).
LISTA_DEST="$PERFIL/airootfs/usr/share/orion/instalar/paquetes-base.txt"
mkdir -p "$(dirname "$LISTA_DEST")"
grep -v -E '^\s*(archiso|memtest86\+\+(-efi)?|syslinux|mkinitcpio-archiso)\s*$' \
    "$PERFIL/packages.x86_64" > "$LISTA_DEST"
PKGS_BASE=$(grep -c -v -E '^\s*(#|$)' "$LISTA_DEST")
if [ "$PKGS_BASE" -lt 100 ]; then
  echo "PREPARAR=FAIL lista_instalado_corta=$PKGS_BASE ($LISTA_DEST)"
  exit 6
fi
echo "LISTA_INSTALADO=OK paquetes=$PKGS_BASE"

# 7. Version de la ISO dentro del airootfs (FASE 4): `orion-actualizar --estado`
#    lee /etc/orion/version para decir que version esta instalada. Se toma del
#    archivo VERSION de la raiz del repo: una sola fuente de verdad.
VERSION_REPO="$(tr -d ' \n\r' < "$(dirname "${BASH_SOURCE[0]}")/../VERSION")"
if [ -z "$VERSION_REPO" ]; then
  echo "PREPARAR=FAIL VERSION vacio"
  exit 7
fi
mkdir -p "$PERFIL/airootfs/etc/orion" "$PERFIL/airootfs/usr/share/orion/instalar"
echo "$VERSION_REPO" > "$PERFIL/airootfs/etc/orion/version"
# Copia en el arbol que la ISO demostro conservar (usr/share/orion):
# el run 49622575682 perdio etc/orion/version en el airootfs.sfs.
echo "$VERSION_REPO" > "$PERFIL/airootfs/usr/share/orion/instalar/version"
echo "VERSION_ISO=OK $VERSION_REPO"

echo "PREPARAR=OK enlaces + capa + locale + marca"
