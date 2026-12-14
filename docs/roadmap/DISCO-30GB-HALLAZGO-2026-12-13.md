# Los 30 GB que faltaban: dónde estaban y cómo se recuperaron (2026-12-13)

## Pregunta del usuario

> "pero aún hay como 30 GB más consumidas por algo en el disco duro, revisa"

## Respuesta medida

Los ~30 GB estaban en **Ubuntu-26.04**, en dos formas distintas que hay que
separar porque se arreglan de maneras diferentes.

### Forma 1 — 21 GB de restos del ORION anterior en `/var/tmp`

| Carpeta | Tamaño | Qué era |
|---|---|---|
| `orion-lab` | 9.3 GB | laboratorio de QEMU con imágenes de prueba |
| `orion-live` | 3.2 GB | ISO y rootfs del ciclo Debian |
| `orion-e2e` | 2.6 GB | diez imágenes de disco de 6 GB (dispersas) |
| `orion-rootfs` | 2.1 GB | árbol de rootfs |
| `orion-out` | 1.6 GB | salidas de builds viejos |
| `orion-live-iso` | 1.3 GB | ISO parcial |
| `live-rootfs` | 434 MB | rootfs temporal |
| `orion-shell-build` | 130 MB | build del shell QML (archivado en git) |
| `orion-repo` | 121 MB | copia del repo |
| `p4-shots`, `probe-*.img`, `now.ppm` | decenas de MB | capturas y discos de prueba |

Todo pertenece al ciclo anterior, archivado en el tag `legacy-pre-rebuild`. El
repo actual vive en `C:\ORION OS` y no usa nada de esto.

**Borrado con guarda**: antes de tocar `/var/tmp` se verificó que el producto
siguiera en Windows (`profiledef.sh`, `preparar.sh`,
`test_arranque_grafico.py` e ISO con cabecera `CD001`). Resultado: `/var/tmp`
pasó de 21 GB a **128 KB**.

### Forma 2 — 18 GB de AIRE dentro del `ext4.vhdx`

Después de borrar los 21 GB, `df` dentro de Ubuntu decía **4 GB usados** pero el
`ext4.vhdx` seguía midiendo **22.56 GB**. Ese es el punto que se repite en WSL:

> un `.vhdx` **no se encoge** cuando Linux libera archivos. `fstrim` avisa que
> los bloques no se usan, pero el archivo de Windows conserva lo ya asignado.

Métodos probados y resultado:

| Método | Resultado |
|---|---|
| `wsl --manage --set-sparse true` | Marca el flag; no libera lo asignado |
| `fstrim -av` | Libera 1003 GiB *dentro* de ext4 |
| `diskpart compact vdisk` | Requiere administrador |
| `Optimize-VHD` | Requiere módulo Hyper-V |
| **export + unregister + import** | **Sí: 22.56 GB → 3.24 GB** |

**Procedimiento que funcionó** (sin permisos de administrador):

1. `wsl --export Ubuntu-26.04 <tar>` → 2.87 GB (lo que realmente hay).
2. Verificar el `.tar`: existe y pesa más de 1 GB. Si no, **no se toca la distro**.
3. `wsl --unregister` + `wsl --import` al vhdx nuevo.
4. Verificar que la distro arranca (`DISTRO_OK` + `df`).
5. Recién entonces borrar el tar.

El export tardó ~4 minutos y se cortó dos veces al morir el proceso del turno;
la tercera se lanzó con `Start-Process` desacoplado y log a archivo. Lección
aplicada: **los pasos largos de WSL van desacoplados** (ya estaba documentado
para `mkarchiso`, vale igual para `wsl --export`).

### Extra — 2.58 GB de temporales de Windows

`AppData\Local\Temp` (2.09 GB), `npm-cache` (0.21 GB) y `pnpm-store`. Se borró
solo el contenido; las carpetas quedaron.

## Resultado

| Métrica | Antes | Después |
|---|---|---|
| **C: libre** | 20.88 GB | **78.07 GB** (35 %) |
| **vhdx totales** | 57.88 GB | **3.24 GB** |
| **`/var/tmp` de Ubuntu** | 21 GB | 128 KB |
| **RAM libre** | 2.98 GB | 13.81 GB |

## Verificación de que no se rompió nada

- `ISO = 3558440960` bytes, cabecera `CD001` en el offset 32769. **Válida.**
- Repo: 5340 archivos.
- Distro Ubuntu: responde (`DISTRO_OK`, `df` OK).
- `python -m unittest discover -s tests -t .` → **228 passed**.

## Qué sigue ocupando (legítimo, no basura)

| Origen | Tamaño |
|---|---|
| `C:\Windows` | 25.49 GB |
| `AppData` del usuario | 29.76 GB (Chrome 5 GB, JARVIS 6.7 GB, Python…) |
| `Program Files (x86)` | 17.52 GB |
| `Program Files` | 6.59 GB |
| `C:\ORION OS` | 3.43 GB (código + ISO 3.3 GB) |

De acá en adelante no hay nada que borrar sin decisión del usuario: es software
instalado. Si hace falta más espacio, lo que se mide es qué aplicación es
prescindible, no qué archivo es viejo.

## Regla

Un build de la ISO deja ~13 GB de árbol de trabajo en `/root/orion-build` y
3.4 GB de salida. Antes de cada build: verificar espacio y, al terminar, borrar
el árbol **después** de comprobar que la ISO está sana. Y ante cualquier vhdx
que no baja: el único camino sin admin es export/import.
