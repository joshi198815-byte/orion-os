# Workaround de DRM para hipervisores que no anuncian atomic modeset.
# Solo afecta a la SESION de Plasma (no al greeter ni al sistema): es el mismo
# criterio que usa MoonOS en moonos-vm.sh, que excluye QEMU a proposito
# (en QEMU/llvmpipe KWin funciona sin esto).
_virt="$(systemd-detect-virt 2>/dev/null || true)"
case "$_virt" in
    oracle|vmware)
        export KWIN_DRM_NO_AMS=1
        export KWIN_FORCE_SW_CURSOR=1
        ;;
esac
unset _virt
