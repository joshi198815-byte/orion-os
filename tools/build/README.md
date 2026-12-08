# tools/build

Automatización de compilación de ORION OS: compilación de componentes propios, generación de
imágenes de sistema y verificación de artefactos.

**Estado:** activo (ya no es un placeholder). Scripts versionados:

| Script | Qué hace |
|---|---|
| `build.sh` | build del escritorio (shell Qt/QML + compositor) |
| `build-base-image.sh` | imagen base Ubuntu + sesión ORION; instala unidades systemd, políticas D-Bus y servicios propios (p. ej. `orion-hardware`, T7) |
| `build-disk-image.sh` | disco GPT/UEFI a partir de la imagen base |
| `build-hardware-service.sh` | compila `services/hardware/orion-hardware` y corre sus 39 checks (`RESULTADO=PASS`) |
| `e2e-install.sh` | instalación end-to-end sobre el disco generado |
| `run-qemu.sh` / `verify-image.sh` / `verify-installed-system.sh` | arranque en QEMU y verificación de la imagen y del sistema instalado |
| `lib/common.sh` | helpers compartidos (logs, `die`) |

Guía de compilación de referencia: [`docs/development/BUILD-GUIDE.md`](../../docs/development/BUILD-GUIDE.md).

**Reglas:**
- Nada de builds "simbólicos": un script de este directorio sólo se agrega cuando produce un
  artefacto verificable y una salida con veredicto (`RESULTADO=PASS|FAIL`) o exit code honesto.
- Los artefactos de compilación nunca se versionan (ver `.gitignore`: `out/`, `CMakeFiles/`, `*.o`…).
- Nada de `rm -rf` sobre rutas del usuario: los builds van a `out/` o a un `BUILD_DIR` explícito.
