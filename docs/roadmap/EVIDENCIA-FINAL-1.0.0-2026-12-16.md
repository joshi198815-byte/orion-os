# ORION OS - matriz de evidencia final 1.0.0 (2026-12-16)

Todo lo de abajo sale de runs de esta sesion. Sustituye a
`docs/roadmap/EVIDENCIA-FINAL-2026-12-15.md` (0.3.0).

## 1. Estado del repositorio

| Dato | Valor | Como se midio |
|---|---|---|
| Rama | `integracion`, tag `v1.0.0` sobre `146be72` (+ commit docs-only posterior) | `git log`, `git tag` |
| Version | `1.0.0` | `VERSION`, `profiledef.sh`, `os-release` |
| Tests locales | 531 passed / 21 skipped / 16 subtests passed | `python -m pytest tests -q -o addopts=""` |
| Release | `v1.0.0` publicada, 6 assets | `gh release view v1.0.0` |

## 2. ISO 1.0.0 en el live (run 49796185662, success)

| Medicion | Valor |
|---|---|
| Build | `BUILD=OK iso=/work/out/orion-os-1.0.0-x86_64.iso bytes=4405196800` |
| Piper en el sfs | `VOZ_BIN=OK piper modo=755`, `SFS_PIPER_MODO=-rwxr-xr-x` |
| Sonda de identidad | `SONDA_IDENTIDAD=OK checks=35` |
| Escritorio BIOS (KVM) | `ESCRITORIO=OK intento=5 evidencia=evidencia/escritorio.png` |
| Escritorio UEFI (OVMF) | `ESCRITORIO=OK intento=8 evidencia=evidencia-uefi/escritorio.png` |

## 3. Instalacion en disco (QEMU)

| Firmware | Run | ISO / version | Contrato | Escritorio medido |
|---|---|---|---|---|
| UEFI (OVMF) | 49791341622 | HEAD `95711f9` (mismo perfil que 1.0.0 salvo cadenas de version), cache HIT | `GUEST INSTALADO=OK disco=/dev/vda usuario=orion efi=si paquetes=154`; `FASE_A=OK paquetes=154` | `INTENTO=1` negra; `INTENTO=2 rc=0 DIM=1280x800 COLORES=4479 COBERTURA=93.18%`; `INSTALACION=OK firmware=uefi paquetes=154 cobertura=93.18` |
| BIOS | 49800533030 | ISO **1.0.0** cacheada (`version_instalada=1.0.0`) | `GUEST INSTALADO=OK disco=/dev/vda usuario=orion efi=no paquetes=154`; `FASE_A=OK paquetes=154` | `INTENTO=1` negra; `INTENTO=2 rc=0 DIM=1280x800 COLORES=4525 COBERTURA=93.20%`; `INSTALACION=OK firmware=bios paquetes=154 cobertura=93.20` |

Serial del disco instalado UEFI: OVMF `Boot0002 "ORION"` ->
`HD(2,GPT,...)/\EFI\ORION\grubx64.efi` -> systemd `hostname=orion` -> `orion login:`
en ttyS0. Capturas y logs en `docs/evidence/instalado/`. El escritorio del instalado
es el ORION completo (fondo, iconos, asistente, Bienvenida y barra en espanol); el
autologin del instalado usa el mismo mecanismo medido en el live (SDDM enmascarado,
`getty@tty1` con autologin y `startplasma-wayland` en `.bash_profile`), generado por
`orion-identidad` en el destino.

## 4. Release v1.0.0 (run 49800534880, success)

| Medicion | Valor |
|---|---|
| Build del tag | `BUILD=OK iso=/work/out/orion-os-1.0.0-x86_64.iso bytes=4405196800` |
| Assets | `RELEASE_ARCHIVOS=OK version=1.0.0 partes=3 bytes=4405196800 sha256=366ad752b66d96d1180505ff10a73c95e1f6d5b50689ac66990d7356a146d9be` |
| Publicacion | `RELEASE=OK version=1.0.0 tag=v1.0.0 assets=6` |
| URL | https://github.com/joshi198815-byte/orion-os/releases/tag/v1.0.0 |
| Assets (6) | part01 1,992,294,400 B; part02 1,992,294,400 B; part03 420,608,000 B; `SHA256SUMS` (389 B); `Unir-ORION.bat` (362 B); `Unir-ORION.sh` (267 B) |
| Descarga verificada | `part03` bajado con `gh release download` y su sha256 coincide con `SHA256SUMS` (`b776aa440721017e6f207fbc5ecf9c11ae8b79d0c2941c1da197da01a1e95d9f`); la suma de las 3 partes = 4,405,196,800 B = tamano del ISO |

## 5. Deudas declaradas (sin captura que las pruebe todavia)

- **Voz como experiencia de usuario**: la sonda prueba binarios + import de Vosk,
  no una sesion de voz de punta a punta.
- **Panel de Configuracion dibujado en el live**: el contrato es de texto (cada flag
  citado existe en el script que invoca).
- **Escritorio fino**: tarjeta del asistente duplicada y menu inline en la captura;
  el medidor pasa igual porque mira colores y cobertura, no el layout.
- **Kernel `linux-zen`** no adoptado (live e instalado usan `linux`).
- **Cache de CI**: el tag no hereda el cache de rama (el release construyo su ISO,
  ~29 min); `instalacion-vm-test.yml` en cache MISS puede llenar `/` (hoy se evita
  cacheando primero con `iso-vm-test.yml`).

### 5.1 Cierre de las deudas (mismo dia, commits posteriores al tag)

Sin re-publicar la release (`v1.0.0` sigue en `146be72`), los commits
`95034bf..7688ae0` en `integracion` cerraron las cinco deudas y se verificaron
en CI con capturas nuevas (`docs/evidence/cierre-deudas-1.0.0/`):

| Deuda | Como se cerro | Evidencia |
|-------|---------------|-----------|
| Voz de punta a punta | `orion-asistente --voz-prueba` (Piper -> ffmpeg 16 kHz -> Vosk) y sonda `asistente_modo_voz` + `voz_punta_a_punta` | run 49876838088: `SONDA_IDENTIDAD=OK checks=39` |
| Panel de Configuracion dibujado | `layout.js` agrega `org.orion.configuracion`; `orion-escritorio` cuenta `config=1`; QML con `MouseArea` y tamano explicito; captura por click QMP (`virtio-tablet-pci`, umbral 5%) | run 49876838088: `CONFIGURACION=OK cambio=20.98% click=1246,30` (live BIOS/UEFI); runs 49883259131/49883267205 en disco instalado (20.98-21.02%) |
| Escritorio fino | fondo por defecto `ORION_OS_Wallpaper_Identidad.jpg` (sin maqueta con UI pintada) | capturas `live-*-escritorio.png` e `instalado-*-escritorio.png` |
| Kernel `linux-zen` | `packages.x86_64` (`linux-zen`, `linux-zen-headers`), sed de entradas de arranque en `preparar.sh`, `orion-drivers`, extractores `arch/boot/x86_64` | instalado: `Linux version 7.3.8-zen1-1-zen`; sonda `CHK_ok=kernel_zen` |
| Cache/volumen CI | `build.sh` respeta `WORK`/`OUT` y limpia el work sin borrar el bind-mount; workflows con `/mnt/orion-ci` y caches absolutos; rama por defecto `integracion`; repo publico para desbloquear billing de Actions | run 49876838088 (build ~9 min con paccache cacheada) |

Corridas del cierre: `iso-vm-test` 49876838088 (success); `instalacion-vm-test`
49883259131 (uefi, success) y 49883267205 (bios, success); contrato 49872407520
(success). Falsos positivos corregidos en el camino: 49871868691 (`rm -rf` del
bind-mount), 49872407414 (tooltip de 2.19% aprobado como panel) y 49880513569 /
49880520619 (prompt de root con ANSI/audit intercalado).

## 6. Regla que costaron estas corridas

- **El instrumento se prueba antes de acusar**: el `Qmp` sin `qmp_capabilities`
  hacia que QEMU rechazara `screendump` y `quit` (runs 49777697219 y 49780680967).
- **No lanzar la instalacion con cache MISS** (ENOSPC en `/`): primero
  `iso-vm-test.yml` cachea la ISO, despues se despacha la instalacion.
