# ORION OS — Guía de Compilación

- **Versión:** 1.0 (Fase 1)
- **Estado:** define el procedimiento objetivo. **En Fase 1 no hay componentes compilables**: este documento no describe un build que hoy exista, y no debe interpretarse como evidencia de que algo compila.

## 1. Qué se puede construir y cuándo

| Artefacto | Fase | Estado actual |
| --- | --- | --- |
| Validación del repositorio (`validate_repo.py`) | 1 | **Disponible y ejecutable** |
| Pruebas del repositorio (`tests/`) | 1 | **Disponible y ejecutable** |
| Imagen base ORION | 2 | No existe |
| Sesión gráfica / arranque | 3 | No existe |
| ORION Shell (Qt 6 / QML) | 4 | No existe |
| Servicios ORION | 5 | No existen |
| Instalador | 6 | No existe |
| ISO publicable | 10 | No existe |

## 2. Build del repositorio en Fase 1

Requisitos: Python 3.10+ (detectado: 3.12.3). Sin dependencias externas.

```bash
python tools/testing/validate_repo.py     # estructura, docs, VERSION, secretos, config
python -m unittest discover tests -v      # pruebas del repositorio
```

Criterio de éxito: ambos con exit code `0`. `validate_repo.py` imprime un resumen por categoría y falla si falta un documento obligatorio o hay un patrón de secreto.

## 3. Toolchain objetivo (fases posteriores)

Según `docs/development/DEVELOPMENT-ENVIRONMENT.md`, el host actual **no** tiene gcc, clang, CMake, Ninja, Qt 6 ni QEMU. El build de componentes requiere completar el entorno (§3 de ese documento).

| Componente | Toolchain |
| --- | --- |
| Base del sistema | `debootstrap`, APT, `squashfs-tools`, GRUB, `ovmf` para VM |
| Servicios C++ | gcc/clang, CMake ≥ 3.25, Ninja |
| ORION Shell | Qt 6 (Core, Gui, Quick, Wayland), CMake, `qmllint` |
| Servicios en Rust | toolchain fijado + `cargo build --release` |
| Imagen/ISO | `mksquashfs`, `xorriso`, `grub-mkrescue` |
| Pruebas de arranque | QEMU + OVMF (UEFI), KVM/WHPX |

## 4. Forma prevista de un build

```
tools/build/
  CMakePresets.json       # presets: desktop-debug, desktop-release, server-release
  <perfil>/               # scripts por perfil
```

Reglas que se aplicarán cuando existan artefactos:

1. Un comando por perfil, reproducible desde árbol limpio.
2. Sin pasos manuales ni variables de entorno ocultas: todo en preset o script versionado.
3. El build falla ruidosamente si falta una dependencia; no degrada en silencio.
4. Los artefactos se generan fuera del árbol versionado (`build/` ignorado).
5. Cada artefacto publicado debe poder reconstruirse desde un commit identificable.

## 5. Verificación de artefactos

| Artefacto | Verificación mínima |
| --- | --- |
| Paquete DEB | `dpkg-deb --info` + instalación en VM limpia |
| Imagen | Arranque UEFI en QEMU con OVMF y login de sesión |
| Kernel config | `make olddefconfig` sin cambios + arranque en VM |
| Shell | Inicio de sesión Wayland sin crash y sin fallback inesperado |

Nada se publica sin esa verificación registrada con build ID.

## 6. CI

El workflow de GitHub Actions de Fase 1 valida estructura, documentación y pruebas en cada push/PR (ver `.github/workflows/`). La compilación de componentes se agrega cuando existan componentes; no se simula un build del sistema operativo.

## 7. Solución de problemas del entorno

| Síntoma | Causa probable | Acción |
| --- | --- | --- |
| `cmake: command not found` | Toolchain no instalada en el host | Completar entorno Linux (§3 de DEVELOPMENT-ENVIRONMENT). |
| Qt no encontrado por CMake | Falta `qt6-base-dev`/`qt6-declarative-dev` o `CMAKE_PREFIX_PATH` | Instalar paquetes Qt 6 y fijar `CMAKE_PREFIX_PATH` en el preset. |
| QEMU arranca lento | Sin aceleración | Habilitar WHPX (Windows) o KVM (Linux). |
| `validate_repo.py` falla por documento | Documento obligatorio ausente | Crear el documento con contenido real, no un placeholder. |
