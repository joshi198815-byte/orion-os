# hardware — `orion-hardware`

Servicio de sistema dueño del estado de hardware de ORION OS: **batería**, **brillo** y
**sensores**. Es el único proceso que lee (y, para brillo, escribe) sysfs; el shell lo
consulta por D-Bus en vez de tocar `/sys` por su cuenta.

**Estado:** implementado (T7). Contrato y permisos en
`docs/desktop/orion-hardware-service.md`.

## Interfaz D-Bus (bus de sistema)

- Nombre: `org.orion.Hardware1`
- Objeto: `/org/orion/Hardware1`
- Interfaz: `org.orion.Hardware1`
- Política: `data/org.orion.Hardware1.conf` (lectura para todo el sistema,
  `SetBrightness` sólo al grupo `video`)

Propiedades y métodos: ver `src/hardwareservice.h`. Regla invariante: **sin dispositivo no
se inventan datos** — `Available=false` y `Reason` con el motivo real (p. ej. QEMU sin
`/sys/class/backlight`).

## Build / ejecución

```sh
cmake -S services/hardware/orion-hardware -B out/orion-hardware-build -DCMAKE_BUILD_TYPE=Release
cmake --build out/orion-hardware-build -j"$(nproc)"

./out/orion-hardware-build/orion-hardware                 # servicio (systemd, bus de sistema)
./out/orion-hardware-build/orion-hardware --sysfs-root D  # misma lógica contra otra raíz (tests)
./out/orion-hardware-build/orion-hardware --print         # una lectura por stdout y sale
```

## Instalación en la imagen

`tools/build/build-base-image.sh` (§ "servicio orion-hardware (T7)") compila el binario en el
host, lo instala en `/usr/bin/orion-hardware`, copia `data/orion-hardware.service` y la
política D-Bus, y crea el wants de `multi-user.target`. Si el host no tiene cmake/Qt6 la
unidad se instala igual y el shell cae al fallback sysfs documentado (sin inventar datos).

Corre como `orion:video` sin privilegios; la escritura de brillo depende de la regla udev
`90-orion-backlight.rules` (T4).
