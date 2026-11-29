# tools/build

Automatización de compilación de ORION OS: configuración reproducible de CMake/Ninja, generación de imágenes de sistema y empaquetado de artefactos.

**Estado:** vacío — placeholder. No contiene código todavía: en la Fase 1 no hay componentes del sistema que compilar (kernel, shell e instalador están fuera de alcance). La guía de compilación de referencia es [`docs/development/BUILD-GUIDE.md`](../../docs/development/BUILD-GUIDE.md).

**Responsabilidad prevista:**
- Presets de CMake (`CMakePresets.json`) y toolchain común para componentes C++ de escritorio y plataforma.
- Scripts de build por perfil (`desktop`, `server`) que no dependan de estado manual.
- Invocación de la construcción de imágenes y verificación de artefactos.

**Reglas:**
- Nada de builds "simbólicos": un script de este directorio sólo se agrega cuando produce un artefacto verificable.
- Los artefactos de compilación nunca se versionan (ver `.gitignore`).
