# ADR-0003 — Herramienta de bootstrap del rootfs base

- **Estado:** Aceptado
- **Fecha:** 2026-11-29
- **Contexto de fase:** Fase 2 · Linux Base System
- **Decide:** ingeniería de plataforma ORION OS

## Contexto

La Fase 2 exige construir una raíz Linux mínima para `amd64` sobre Ubuntu 26.04 LTS
(`resolute`) sin instalar un sistema completo y recortarlo. La especificación (§3) obliga a
evaluar `debootstrap`, `mmdebstrap` y el uso de un root filesystem oficial, y a no adoptar una
herramienta incompatible sólo por cumplir el documento.

## Evidencia recogida (ejecutada, no asumida)

Host de construcción: WSL2 `Ubuntu 26.04.1 LTS (resolute)`, kernel `6.18.58.1-microsoft-standard-WSL2`,
`amd64`, root, `/dev/kvm` presente (`crw-rw---- root kvm 10,232`).

Comprobación del mirror:

| Recurso | Resultado |
|---|---|
| `dists/resolute/Release` | HTTP 200 |
| `dists/resolute/InRelease` | HTTP 200 |
| `Suite` / `Codename` | `resolute` / `resolute` |
| `Architectures` | incluye `amd64` |
| `Date` del Release | 2026-04-23T17:07:15Z |

Toolchain provisionada (`wsl-verify-toolchain.sh`, 10/10 OK): `mmdebstrap 1.5.7`,
`debootstrap 1.0.142ubuntu2`, `qemu 10.2.1`, `sgdisk 1.0.10`, `mke2fs 1.47.2`,
`grub-install 2.14`, `xorriso 1.5.6`, `python3 3.14.4`, `ovmf` presente.

Prueba real de bootstrap con `mmdebstrap` sobre `resolute`:

- `minbase`, `--arch=amd64`, `--components=main,universe`, mirror `archive.ubuntu.com`
- Resultado: `I: success in 29.4271 seconds`, rootfs de 114 MB, `/usr/bin/bash` y
  `/usr/lib/os-release` presentes.

## Opciones evaluadas

1. **`debootstrap`** — disponible y funcional, pero: sin soporte nativo de hooks de
   personalización, sin `merged-usr` por defecto, sin variantes declarativas y sensiblemente más
   lento. La personalización requeriría un script de post-proceso propio.
2. **Root filesystem oficial de Ubuntu (tarball/`.img`)** — reproducible pero opaco: arrastra
   paquetes no solicitados, obliga a podar (justo lo que §3 prohíbe) y su `os-release`/`apt`
   vienen preconfigurados, lo que ensucia la identidad ORION y el manifiesto de paquetes.
3. **`mmdebstrap`** — soporta `resolute` verificado, `variant=minbase`, `--include` declarativo,
   `--hook-dir` para `merged-usr`, `--apt-options` para `--no-install-recommends`, `mode=root`
   sin necesidad de `qemu-user` en amd64 nativo, y produce un árbol reproducible con manifiesto
   exacto de paquetes vía `dpkg-query`.

## Decisión

Se adopta **`mmdebstrap`** como herramienta de bootstrap del rootfs base, con:

- `--mode=root` (amd64 nativo, sin emulación),
- `--variant=minbase`,
- `--components=main,universe`,
- `--hook-dir=/usr/share/mmdebstrap/hooks/merged-usr`,
- lista de paquetes explícita en `platform/system-base/config/packages-base.txt`.

`debootstrap` permanece instalado como herramienta de diagnóstico/fallback documentada, no como
ruta principal de construcción.

## Consecuencias

- **Positivas:** construcción reproducible y auditable, manifiesto exacto de paquetes, sin
  arrastre de escritorio, soporte verificado de la suite objetivo.
- **Negativas:** `mmdebstrap` no está en todas las distribuciones anfitrionas; la toolchain queda
  fijada en `tools/development` y verificada por `wsl-verify-toolchain.sh`.
- **Riesgo residual:** la suite `resolute` es la versión LTS vigente del host; si el mirror rota
  a `resolute-updates`/`-security`, el build debe seguir funcionando porque `sources.list` del
  rootfs incluye ambas.

## Referencias

- FASE2.md §3
- ADR-0002 (base Linux)
- `tools/build/build-base-image.sh`, `tools/build/lib/common.sh`
