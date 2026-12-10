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

Contrato estático: `tests/unit/test_install_guards_and_disk_kind.py` (21 tests, `unittest`). Falla si el
comodín vuelve a quedar después de `realpath`, si reaparece el bloque muerto, si se deja de usar
`TARGET`, si el E2E de sesión deja de exigir framebuffer, si el chequeo de systemd vuelve a exigir
solo su banner en ttyS0 o si `attach_part` vuelve a rechazar un dispositivo de bloque.

## Defecto 3 — `attach_part` rechazaba `/dev/loopN` como si fuera un archivo perdido

Con `--disk-kind loop` el destino es un dispositivo de bloque, y `attach_part()` comprobaba:

```sh
[ -f "$img" ] || die "la imagen de disco desapareció antes del losetup: $img"
```

`[ -f ]` da **NO** sobre un nodo de bloque, así que el instalador abortaba con un mensaje falso
("la imagen de disco desapareció") cuando el loop existía. Medido con `h2-loop-exp.sh`:

```
-f=NO (esto es lo que rompía attach_part)   -e=SI   -b=SI
losetup --find --show --offset 1048576 --sizelimit 33553920 /dev/loop0 → /dev/loop1   (anidado OK)
mkfs.vfat -F 32 /dev/loop1 → OK
```

Efecto en el E2E: `ERROR: losetup falló en la ESP` tras tres reintentos, los tres con el mensaje de
"imagen desaparecida" sobre `/dev/loop0`.

Fix: `[ -f "$img" ] || [ -b "$img" ] || die "el destino no es ni una imagen de disco ni un
dispositivo de bloque: ${img}"`. Contrato: `TestAttachPartAceptaBloque` (2 tests).

## Límite del entorno: `--disk-kind loop` colapsa WSL2

Aun con el fix, el camino loop no se puede cerrar en este host. El anidamiento loop-sobre-loop
funciona a nivel kernel, pero al encadenar `parted` + dos `losetup --offset` + `mkfs` + `mount` bajo
carga, el servicio WSL muere con `Wsl/Service/E_UNEXPECTED`: **3 corridas de 3**, siempre en el mismo
punto. En la última, `losetup` ya no falla (`/dev/loop2` para la raíz creado) y el que falla es
`mount()` con `No such file or directory` porque el nodo desapareció junto con el servicio.

Por eso el cierre de H2 se hace por el camino `file`, el que completa las tres fases (instalación,
verificación post-instalación y segundo arranque). El camino loop queda implementado y probado
estáticamente, documentado como **no ejecutable en WSL2** hasta correr sobre un host con KVM.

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
