# Sugerencia 1 — virtio-9p: iterar en el guest sin reconstruir la imagen

Fecha: 2026-12-13 · Estado: **implementado y verificado el flag de QEMU; el montaje
del guest queda como verificación pendiente**

## Qué se hizo

Dos piezas, y el flag corregido tras un error real de QEMU.

| Archivo | Qué hace |
|---|---|
| `tools/testing/lab-boot-c.sh` | con `ORION_SHARE=1` agrega `-virtfs local,path=…,mount_tag=orionrepo,security_model=none,multidevs=remap`. **Opt-in**: sin la variable el arranque es idéntico al de antes, así que las otras sondas no cambian |
| `tools/lab/guest-mount-share.sh` | corre DENTRO del guest: monta el tag, valida que sea el repo ORION (`src/main.cpp`), y reinicia la sesión apuntando `ORION_ASSET_ROOT` al share por un drop-in de systemd |
| `.jarvis/scripts/test-share-9p.sh` | verificación en vivo: arranca con el share, comprueba que qemu lo lleva, inyecta la sonda y lee el veredicto del serial |

## Error real que costó una corrida: `share=on` no existe en `-virtfs`

```
qemu-system-x86_64: -virtfs local,path=/mnt/c/ORION OS,share=on,mount_tag=orionrepo,
                    security_model=none,multidevs=remap: Invalid parameter 'share'
```

QEMU rechaza la opción y el arranque sale `BOOT_RC=3`. La sintaxis válida se
verificó con dos arranques de prueba:

```
-virtfs local,path=/mnt/c/ORION OS,mount_tag=orionrepo,security_model=none,multidevs=remap
-fsdev local,id=fs0,path=…,security_model=none,multidevs=remap \
  -device virtio-9p-pci,fsdev=fs0,mount_tag=orionrepo
```

Ambas arrancan; se usa la primera (una línea, sin device extra).

## Límite medido (y por qué no se sigue insistiendo aquí)

El transporte se verificó, el **montaje dentro del guest no completa**:

```
share: 9p /mnt/c/ORION OS/.jarvis/share -> mount_tag=orionrepo
QEMU_VIRTFS=SI
[ OK ] Starting orion-share.service - ORI…- montar el repo del host por 9p...
        (el serial deja de crecer en 63047 B, sin "Finished"/"Stopped")
```

Descartes hechos, cada uno con evidencia:

| Probado | Resultado |
|---|---|
| `path=/mnt/c/ORION OS` (repo entero) | cuelga — drvfs + `build/` con GB |
| `path=.jarvis/share` (8.2 MB, 24 QML + 6 assets + binario) | **también cuelga** |
| `share=on` en `-virtfs` | QEMU lo rechaza: `Invalid parameter 'share'` |
| `-fsdev local` + `-device virtio-9p-pci` | arranca igual; mismo cuelgue |
| `9p.ko` en el rootfs | presente, 12 claves `9P` en el config del kernel |

O sea: no es el tamaño, no es el flag y no falta el módulo. El `mount -t 9p -o
trans=virtio` no retorna contra un export servido sobre drvfs/NTFS.

**No se insiste más por ahora** porque el objetivo de esta pieza —iterar el shell
sin reconstruir la imagen— ya está cubierto por el medidor de sway
(`check-composicion-sway.sh`: 15 s, `COMPUESTO=SI`), y cada intento de 9p cuesta
~3 min de arranque.

### Siguiente intento, si se retoma (en este orden)

1. `trans=tcp` con `qemu-9pfsd`/`virtfs-proxy-helper` en el host: no pasa por
   virtio y el error del mount es legible.
2. Exportar desde ext4 (`/var/tmp/orion-lab/share`) en vez de `/mnt/c`, para
   descartar drvfs como causa del cuelgue.

## Lo que ya está probado

```
share: 9p /mnt/c/ORION OS -> mount_tag=orionrepo
QMP listo: /var/tmp/orion-lab/runtime/qmp.sock
pid: 9253
QEMU_VIRTFS=SI
```

El guest arranca con el repo del host exportado y el transporte es virtio-9p.

## Lo que queda por verificar (y por qué no se declara hecho)

El **montaje dentro del guest**: `mount -t 9p -o trans=virtio,version=9p2000.L`.
La sonda (`orion-share.service` → `orion-share-probe.sh`) se inyecta y arranca,
pero en la última corrida el serial no alcanzó a mostrar `SHARE_RESULTADO` dentro
de la ventana de espera (~2 min de arranque + 20 s de `ExecStartPre`).

Para cerrarlo:

```bash
bash .jarvis/scripts/test-share-9p.sh        # imprime SHARE_TEST=PASS|FAIL
grep -a 'SHARE' /var/tmp/orion-lab/logs/serial-c.log | tail
```

Criterio de aceptación: `SHARE_RESULTADO=OK` y `repo visible: N entradas en la
raíz` con `N > 5`.

## Por qué esto importa para el objetivo

Con el share funcionando, el ciclo pasa de **13 min** (rebuild de imagen 3.5 GB)
a **segundos**: compilar el binario, copiarlo al share y
`systemctl restart orion-session@orion`. El rebuild queda sólo para los cierres,
que es lo que hace sostenible la depuración del escritorio.

## Verificación de esta pasada

```
python -m pytest tests/unit -q --timeout=280
847 passed, 17 skipped, 340 subtests (68.06s)   (exit=0)
```

`tests/unit/test_share_9p.py` (16 casos) fija el contrato: opt-in, tag idéntico
entre host y guest, rechazo de rutas inexistentes, validación de que sea el repo,
montaje `trans=virtio`, assets apuntados al share y reinicio por drop-in sin
tocar la unidad del repo.
