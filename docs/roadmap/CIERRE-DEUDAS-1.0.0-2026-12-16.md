# Cierre de deudas de ORION OS 1.0.0 (2026-12-16)

La release `v1.0.0` (tag `146be72`) quedo publicada con cinco deudas declaradas
en `docs/roadmap/EVIDENCIA-FINAL-1.0.0-2026-12-16.md` §5. Este documento registra
el cierre en commits posteriores sobre `integracion` (sin re-publicar la release)
y la evidencia medida en CI.

## Corridas

| Run | Workflow | Commit | Resultado |
|-----|----------|--------|-----------|
| [49876838088](https://github.com/joshi198815-byte/orion-os/actions/runs/49876838088) | `iso-vm-test.yml` | `cb68a32` | success: `SONDA_IDENTIDAD=OK checks=39`; live BIOS `ESCRITORIO=OK intento=4`, `CONFIGURACION=OK ... cambio=20.98% click=1246,30`; live UEFI `ESCRITORIO=OK intento=9`, `CONFIGURACION=OK ... cambio=20.98%` |
| [49883259131](https://github.com/joshi198815-byte/orion-os/actions/runs/49883259131) | `instalacion-vm-test.yml` (uefi) | `7688ae0` | success: `INSTALACION=OK firmware=uefi paquetes=154 cobertura=80.52`; `CONFIGURACION=OK ... cambio=21.02% click=1246,30` |
| [49883267205](https://github.com/joshi198815-byte/orion-os/actions/runs/49883267205) | `instalacion-vm-test.yml` (bios) | `7688ae0` | success: `INSTALACION=OK firmware=bios paquetes=154 cobertura=80.52`; `CONFIGURACION=OK ... cambio=20.98% click=1246,30` |
| [49872407520](https://github.com/joshi198815-byte/orion-os/actions/runs/49872407520) | `pruebas.yml` | `3e92732` | success (contrato en runner; tambien 49876838113 en `cb68a32` y 49883261670 en `7688ae0`) |

Corridas fallidas que ensenaron el camino:

- **49871868691**: `rm -rf "$WORK_DIR"` sobre un bind-mount fallo con
  `Device or resource busy`; ahora `build.sh` limpia solo el contenido
  (`find "$WORK_DIR" -mindepth 1 -maxdepth 1 -exec rm -rf`).
- **49872407414**: el job no arrancaba por billing de Actions; se paso el repo a
  publico (decision del usuario) y se relanzo con exito. Esa misma corrida mostro
  `CONFIGURACION=OK cambio=2.19%`: era el tooltip del boton, no el panel. Se
  subio el umbral a 5% y se corrigio el QML (`MouseArea` + tamano explicito).
- **49880513569 / 49880520619**: el instalador no detectaba el shell de root
  porque los mensajes de audit se intercalaban en la linea del prompt; ahora se
  limpian las secuencias ANSI y se busca `orion#`/`root#` sobre 4000 bytes.

## Deudas cerradas

### 1. Voz como experiencia de usuario

- `orion-asistente --voz-prueba` sintetiza la frase «hola orion» con Piper
  (`--output-raw`), la remuestrea a 16 kHz mono con ffmpeg y la reconoce con
  Vosk (`reconocer_wav`), imprimiendo `VOZ_PRUEBA=OK reconocido=...` o
  `VOZ_PRUEBA=FAIL motivo=...` (exit 1).
- La sonda agrega `asistente_modo_voz` y `voz_punta_a_punta`; el live dio
  `SONDA_IDENTIDAD=OK checks=39`.
- Limite real: QEMU no aporta microfono, asi que no hay captura de audio del
  host. La tarjeta QML del asistente sigue siendo visual (muestra la animacion,
  no graba ni ejecuta comandos); el contrato de voz es el autotest del CLI.

### 2. Panel de Configuracion dibujado en el live

- `layout.js` agrega `org.orion.configuracion` a la barra superior;
  `orion-escritorio` lo cuenta en `medir()` (`CONFIGS=1`) y converge con
  `PANELES;ASISTENTES;CONFIGS`; la sonda comprueba `config=1` (`panel_config`).
- El QML usa `MouseArea` para abrir el popup y `fullRepresentation` declara
  tamano explicito (440x540). El `ToolButton` solo dejaba foco y tooltip.
- Los verificadores agregan `virtio-tablet-pci`, click QMP absoluto sobre la
  barra y captura `configuracion.png`; el cambio contra el escritorio debe
  superar 5% (el panel real mide ~21%).

### 3. Escritorio fino

- El fondo por defecto pasa de la maqueta `escritorio-futurista-*` (que trae
  tarjeta del asistente, menu e iconos pintados) a
  `/usr/share/wallpapers/orion/ORION_OS_Wallpaper_Identidad.jpg`.
- En las capturas nuevas hay una sola barra, un solo dock, una sola tarjeta del
  asistente y un solo menu (el real). El dialogo de bienvenida se muestra una
  vez y es esperado.
- `orion-wallpaper` usa el mismo fondo de identidad.

### 4. Kernel `linux-zen`

- `packages.x86_64`: `linux` -> `linux-zen` y `linux-zen-headers` (una sola vez);
  `orion-drivers` instala `linux-zen-headers`.
- `preparar.sh` reescribe `vmlinuz-linux` -> `vmlinuz-linux-zen` e
  `initramfs-linux.img` -> `initramfs-linux-zen.img` en
  isolinux/syslinux/grub/efiboot (imprime `ARRANQUE_KERNEL=OK archivos=6`).
- `diagnosticar-arranque.py` y `verificar-instalacion.py` extraen
  `arch/boot/x86_64` completo con bsdtar y prefieren el initramfs no fallback.
- Medido: live e instalado arrancan `Linux version 7.3.8-zen1-1-zen`; la sonda
  imprime `CHK_ok=kernel_zen`.

### 5. Cache y volumenes de CI

- `build.sh` respeta `OUT`/`WORK`; `construir-iso.sh` pasa la salida a `build.sh`.
- Los tres workflows preparan `/mnt/orion-ci/{build,paccache,out}`, montan
  `WORKHOST`, `PACCACHE` y `OUTHOST` en Docker y usan rutas absolutas en
  `actions/cache` (con fallback a `$PWD`).
- La rama por defecto del repo es `integracion`. El repositorio es publico
  (Actions gratis) porque el billing de la cuenta bloqueaba los jobs.

## Validacion local

- `python -m pytest tests -q -p no:warnings -o addopts=""`: 548 passed,
  21 skipped, 21 subtests passed.
- `bash -n` en `build.sh`, `preparar.sh`, `construir-iso.sh` y binarios shell.
- `python -m py_compile` en `orion-asistente` y los scripts de `tools/ci/`.
- YAML valido en `iso-vm-test.yml`, `instalacion-vm-test.yml`,
  `release-iso.yml`.

## Evidencia

`docs/evidence/cierre-deudas-1.0.0/`:

- `live-bios-escritorio.png`, `live-bios-configuracion.png`
- `live-uefi-escritorio.png`, `live-uefi-configuracion.png`
- `instalado-bios-escritorio.png`, `instalado-bios-configuracion.png`
- `instalado-uefi-escritorio.png`, `instalado-uefi-configuracion.png`
- `live-sonda.log`, `live-bios-verificar.log`, `live-uefi-verificar.log`
- `instalado-bios-instalar.log`, `instalado-bios-serial.log`
- `instalado-uefi-instalar.log`, `instalado-uefi-serial.log`

Las capturas son PPM P6 de 1280x800 con extension `.png` (formato crudo de
`screendump`, igual que el resto de la evidencia del repo).

## Nota sobre la release

La release `v1.0.0` no se re-publico: sus assets (ISO y `SHA256SUMS`) siguen
siendo los del tag `v1.0.0` (`146be72`, sha256
`366ad752b66d96d1180505ff10a73c95e1f6d5b50689ac66990d7356a146d9be`). El cierre
de deudas vive en `integracion` y se reconstruyo/verifico en CI; si se quiere
una ISO publicada con estos cambios hay que bumpear version y crear un tag
nuevo.
