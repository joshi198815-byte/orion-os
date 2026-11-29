# ORION OS — Entorno de Desarrollo

- **Versión:** 1.0 (Fase 1)
- **Método:** inspección real del host con `tools/development/check-env.ps1` (no versiones supuestas).

## 1. Host inspeccionado

| Campo | Valor detectado |
| --- | --- |
| Sistema operativo | Microsoft Windows 10 Home 10.0.19045 |
| Arquitectura | x86-64 |
| CPU | Intel Core i7-4790 @ 3.60 GHz |
| Disco | 41.6 GB libres de 222.97 GB (unidad C:) |

## 2. Herramientas: resultado del diagnóstico

Salida real de `tools\development\check-env.cmd` en este equipo:

```
OK OS Microsoft Windows 10 Home 10.0.19045
OK CPU_ARCH x86-64
OK CPU Intel(R) Core(TM) i7-4790 CPU @ 3.60GHz
NOT FOUND gcc
NOT FOUND clang
OK rustc rustc 1.100.0 (0ef1bc386 2026-11-09)
NOT FOUND cmake
NOT FOUND ninja
NOT FOUND make
OK git git version 2.53.0.windows.2
OK python Python 3.12.3
OK node v22.23.5
NOT FOUND qmake6
NOT FOUND qml
NOT FOUND qemu-system-x86_64
NOT FOUND qemu-img
OK wsl Versión predeterminada: 2
OK DISK_C 41.6 GB libre de 222.97 GB
RESUMEN 9 OK, 9 NOT FOUND
```

Traducción a capacidades:

| Capacidad | Estado | Implicación para Fase 1 |
| --- | --- | --- |
| Git | Disponible (2.53.0) | Control de versiones operativo. |
| Python | Disponible (3.12.3) | Herramientas de validación y pruebas ejecutables. |
| Node | Disponible (22.23.5) | Scripts auxiliares, no dependencia del producto. |
| Rust | Disponible (1.100.0) | Compilable ya; sin componentes que lo usen aún. |
| WSL2 | Disponible | Entorno Linux utilizable para toolchain y pruebas de software. |
| C/C++ toolchain | **Ausente** (gcc, clang, make) | Necesario recién en Fase 2/4 (servicios y shell). |
| CMake / Ninja | **Ausente** | Necesario para componentes C++ del escritorio. |
| Qt 6 / QML | **Ausente** | Requerido en Fase 4 (prototipo de ORION Shell). |
| QEMU/KVM | **Ausente** | Requerido en Fase 2/3 para arranque en VM. |

**Conclusión honesta:** el host alcanza para la Fase 1 (documentación, estructura, automatización y CI). **No** alcanza para compilar componentes C++/Qt ni para arrancar imágenes. Esas carencias están registradas como riesgos y no bloquean esta fase.

## 3. Recomendación de entorno por etapa

| Etapa | Entorno | Motivo |
| --- | --- | --- |
| Desarrollo (Fase 1) | Windows + Git + Python | Estructura, docs, validación y CI. |
| Compilación (Fase 2+) | WSL2 con Ubuntu, o host Linux nativo | APT, gcc/clang, CMake, Ninja, `debootstrap`, `mksquashfs`. |
| Pruebas funcionales | QEMU/KVM con aceleración (WHPX/Hyper-V en Windows, KVM en Linux) | Arranque UEFI OVMF, sin riesgo en hardware real. |
| Validación de hardware | Equipo físico x86-64 UEFI | GPU, suspensión, Secure Boot reales. |

### Por qué WSL2 no alcanza para todo

WSL2 no expone firmware UEFI propio, no gestiona GPU del host con los drivers objetivo ni permite probar suspensión o Secure Boot reales. Sirve como entorno de compilación y de herramientas, **no** como entorno de validación de hardware.

## 4. Preparación reproducible (sin instalar nada automáticamente)

Estos comandos **no** se ejecutaron; son el procedimiento documentado para que un desarrollador prepare el entorno cuando la fase lo requiera. Requieren autorización explícita del usuario.

Dentro de WSL2 (Ubuntu, versión alineada con la base elegida):

```bash
sudo apt update
sudo apt install -y build-essential cmake ninja-build git python3 \
    qt6-base-dev qt6-declarative-dev qt6-wayland \
    qemu-system-x86 qemu-utils ovmf dosfstools
rustup default stable   # si el componente usa Rust
```

Verificación posterior (el mismo criterio del diagnóstico):

```bash
gcc --version; clang --version; cmake --version; ninja --version
qmake6 -query QT_VERSION; qemu-system-x86_64 --version
```

Un entorno se declara listo sólo cuando cada herramienta requerida por la fase responde con versión. El script `tools/development/check-env.ps1` cubre el lado Windows; para Linux debe existir un equivalente antes de la Fase 2.

## 5. Riesgos del entorno actual

| Riesgo | Impacto | Mitigación |
| --- | --- | --- |
| Sin toolchain C/C++ en el host | Fase 2+ bloqueada en Windows nativo | WSL2 o VM Linux (documentado en §3). |
| Sin Qt 6/QML | Prototipo de shell imposible localmente | Instalar Qt 6 en el entorno Linux elegido. |
| Sin QEMU | No se puede probar arranque | Instalar QEMU + OVMF antes de Fase 2. |
| Espacio libre 41.6 GB | Imágenes y VMs consumen decenas de GB | Reservar/ampliar disco antes de construir imágenes. |
| Validación en virtual ≠ hardware | Falsos positivos de compatibilidad | Matriz de hardware física (`HARDWARE-COMPATIBILITY.md`). |

## 6. Reproducir el diagnóstico

```bat
tools\development\check-env.cmd
```

Guarda esa salida al abrir un issue de entorno. Toda actualización de este documento debe acompañarse de una nueva corrida del script: las versiones aquí escritas tienen fecha (Fase 1) y caducan.
