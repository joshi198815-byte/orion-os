# H2 — Guardas del instalador (verificadas) y E2E por dispositivo de bloque

## Guardas: 6/6 PASS, con dos defectos reales encontrados al escribir las pruebas

`tools/build/e2e-install-guards.sh` corre el instalador contra cinco destinos que **deben** ser
rechazados antes de tocar el disco, y compara el sha256 del disco de prueba antes/después:

```
== guardas del instalador (2026-12-10T18:32:48Z)
   payload: /var/tmp/orion-live/live-rootfs
   disco de prueba: /var/tmp/orion-guards/guards-disk.img (sha256 18d43716ddf54992…)
PASS G1_sin_yes             rc=1 · [orion-install] ERROR: operación no confirmada: pasá --yes junto con --disk (no hay confirmación implícita)
PASS G2_comodin             rc=1 · [orion-install] ERROR: selección ambigua: '/var/tmp/orion-guards/*.img' contiene comodines
PASS G3_inexistente         rc=1 · [orion-install] ERROR: el destino no existe: /var/tmp/orion-guards/no-existe.img
PASS G4_no_soportado        rc=1 · [orion-install] ERROR: destino no soportado (ni bloque ni archivo regular): /var/tmp/orion-guards
PASS G5_loop_montado        rc=1 · [orion-install] ERROR: el destino tiene particiones montadas: /dev/loop0
PASS disco_intacto          sha256 sin cambios (18d43716ddf54992…)

RESUMEN GUARDAS PASS=6 FAIL=0
GUARDAS_OK
```

Una guarda que nunca se vio fallar no está verificada: los cinco casos se ejecutan de verdad, y el
`sha256` del disco de prueba demuestra que ninguna guarda escribe.

### Defecto 1 — el chequeo del "sistema en uso" era código muerto

`installer/lib/common.sh` (líneas 100-103 antes del fix):

```sh
if findmnt -no SOURCE -T "$target" >/dev/null 2>&1; then
  :
fi
```

No aborta nunca: un destino del que cuelga `/` pasaba la guarda. Ahora se compara el origen real del
rootfs contra el destino y sus particiones:

```sh
_root_src=$(findmnt -no SOURCE -T / 2>/dev/null || true)
if [ -n "$_root_src" ]; then
  case "$_root_src" in
    "$target"|"$target"[0-9]*|"$target"p[0-9]*)
      die "el destino contiene el sistema en uso (${_root_src}): elegí otro disco" ;;
  esac
fi
```

### Defecto 2 — la guarda de comodines era inalcanzable

`realpath -e` se ejecutaba antes de `guard_target`, así que un `--disk /var/tmp/*.img` moría con
"no pude resolver --disk a ruta absoluta" (medido: G2 y G3 fallaban con el mensaje equivocado). El
rechazo ocurría, pero el motivo era otro. Las guardas de forma van ahora antes de `realpath`:

```sh
case "$DISK" in
  *'*'*|*'?'*|*'['*) die "selección ambigua: '${DISK}' contiene comodines" ;;
esac
[ -e "$DISK" ] || die "el destino no existe: ${DISK}"
```

## E2E por dispositivo de bloque

`e2e-install.sh` acepta `--disk-kind file|loop`. Con `loop` crea un `/dev/loopN` sobre el `.img` y ese
`TARGET` se usa en los tres puntos donde antes se usaba el archivo — instalar, verificar y bootear —
y el loop se libera en el trap. `.jarvis/scripts/e2e-bg.sh` acepta `--payload` y `--disk-kind` y corre
desde un espejo en ext4, porque sobre drvfs el instalador se cae con rc=127.

Contrato estático: `tests/unit/test_install_guards_and_disk_kind.py` (19 tests, `unittest`). Falla si el
comodín vuelve a quedar después de `realpath`, si reaparece el bloque muerto, si se deja de usar
`TARGET`, si el E2E de sesión deja de exigir framebuffer o si el chequeo de systemd vuelve a exigir
solo su banner en ttyS0.

## E2E `--disk-kind loop`: instalación y verificación PASS, un FAIL que era del chequeo

Corrida del 2026-12-10T18:38 desde espejo ext4 (`.jarvis/scripts/e2e-bg.sh`):

```
PASS     install            instalación completa (kernel=7.0.0-14-generic, perfil=desktop)
PASS     verify_installed   PASS=15 FAIL=0 BLOCKED=0 SKIPPED=0
PASS     grub_menu / kernel_boot / login_prompt (orion login:)
FAIL     systemd            systemd no arrancó
RESUMEN E2E PASS=9 FAIL=1 BLOCKED=0 SKIPPED=3
```

Con `quiet` en la cmdline, `systemd[1]` no escribe su banner en ttyS0: el chequeo daba FAIL con el
sistema perfectamente arrancado (el prompt de login lo prueba). `tools/build/e2e-install.sh` ahora
acepta banner, unidades o prompt de login, e informa cuál usó; `systemd_target` deja de ser SKIPPED
cuando hay prompt. La corrida de cierre quedó bloqueada por la instancia WSL
(`Wsl/Service/WSAETIMEDOUT`), no por el instalador.
