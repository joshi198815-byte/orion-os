# Consumo de recursos de ORION: qué pasó y qué se hizo (2026-12-13)

## Lo que reportó el usuario

> "tenés consumiendo todos los recursos de la computadora, y también ORION ha
> consumido como 50 GB del disco duro"

## Medición (antes de tocar nada)

### RAM
| Métrica | Valor |
|---|---|
| Total | 23.91 GB |
| Libre | **2.98 GB** |
| `vmmem` (WSL) | **12.24 GB** |
| `qemu-system-x86` | 3.2 GB + 120 % CPU |

Causa: no había límite. WSL por defecto toma hasta ~80 % de la RAM del host y no
la devuelve. Encima quedaban VMs de prueba encendidas con la ISO vieja (que
mostraba pantalla negra), quemando 4 núcleos en emulación pura.

### Disco
| Ubicación | Tamaño |
|---|---|
| `ext4.vhdx` de ArchWSL | **35.32 GB** |
| `ext4.vhdx` de Ubuntu | 22.59 GB |
| `C:\ORION OS` (repo) | 2.95 GB |
| Libre en C: | 20.88 GB de 223 GB |

Dentro de ArchWSL, de esos 35 GB:

| Qué | Tamaño | ¿Se puede borrar? |
|---|---|---|
| `/root/orion-build` (árbol de mkarchiso) | 13 GB | Sí, se regenera |
| `/root/orion-out` (ISO buena) | 3.4 GB | **NO** |
| 3 ISOs de diagnóstico | 9.4 GB | Sí, eran duplicados |
| `/var/cache/pacman/pkg` | 2.7 GB | Sí, se vuelve a bajar |
| `out/*.iso` (copia truncada) | 2.85 GB | Sí, estaba incompleta |

## Qué se hizo

### 1. Liberar CPU y RAM (procesos)
- VM de prueba y `websockify` terminados.
- `sync` + `drop_caches` para devolver la caché de página al host.

### 2. Liberar disco dentro de Linux (21 GB)
- `/root/orion-build` (13 GB).
- Las 3 ISOs de diagnóstico (9.4 GB).
- Caché de pacman (2.7 GB).
- La copia truncada de `out/` y se republicó la ISO buena verificada.

**Guarda**: antes de borrar se comprobó que la ISO a conservar existiera, pesara
exactamente lo que declaró el build y tuviera cabecera `CD001`. Sin eso, borrar
el árbol de trabajo habría dejado el proyecto sin ISO.

### 3. El vhdx no encoge solo (35 GB)
Esto es lo que costó entender: **un `.vhdx` no se achica cuando Linux libera
archivos**. Probado en orden:

| Método | Resultado |
|---|---|
| `wsl --manage --set-sparse true` | Marca el flag, no libera bloques ya asignados |
| `fstrim -av` dentro de Linux | Libera 1000 GiB *dentro* de ext4 |
| `diskpart compact vdisk` | Requiere administrador |
| `Optimize-VHD` | Requiere módulo Hyper-V (no instalado) |
| **Eliminar la distro** | Recupera los 35 GB |

Medido con `GetCompressedFileSize`: el archivo seguía ocupando 35.32 GB en disco
aunque adentro hubiera 7 GB usados.

**Decisión del usuario**: borrar ArchWSL, porque no se usa para el producto (el
repo vive en Windows y la ISO también).

### 4. Límite permanente de RAM
`%USERPROFILE%\.wslconfig`:

```ini
[wsl2]
memory=6GB
processors=4
swap=2GB

[experimental]
autoMemoryReclaim=gradual
```

Sin esto, cualquier distro vuelve a tomar hasta el 80 % del host.

## Resultado medido

| | Antes | Después | Diferencia |
|---|---|---|---|
| Libre en C: | 20.88 GB | **56.2 GB** | **+35.33 GB** |
| RAM libre | 2.98 GB | **15.27 GB** | +12.29 GB |
| Procesos de VM vivos | qemu + vmmem (15.4 GB) | **ninguno** | — |
| Repo (`C:\ORION OS`) | 2.95 GB | 3.43 GB | +0.48 GB (la ISO completa) |

La ISO (`out/orion-os-0.2.0-x86_64.iso`, 3.558.440.960 bytes, cabecera `CD001`)
**sobrevivió intacta** a toda la limpieza.

## Qué queda versionado para no repetirlo

- `tools/setup/reinstalar-archwsl.sh` — reinstala ArchWSL con todo lo que
  necesita el build, incluidas las tres trampas ya conocidas: keyring roto,
  mirror de Fastly que aborta, y multilib.
- `.jarvis/scripts/limpiar-disco.sh` — limpieza con guarda de ISO.
- `.jarvis/scripts/estado-final-recursos.ps1` — medición de disco/RAM.

## Regla para el futuro

Un build de la ISO cuesta ~13 GB de árbol de trabajo + 3.4 GB de salida. Con
56 GB libres hay margen para uno, no para cinco. Antes de cada build:
`bash tools/preview/estado-build.sh` y, si quedó un `/root/orion-build` viejo,
borrarlo **después** de verificar que la ISO a conservar está sana.
