# tools/development

Herramientas de inspección y preparación del entorno de desarrollo.

**Estado:** activo — contiene el diagnóstico de entorno de la Fase 1.

| Archivo | Responsabilidad |
| --- | --- |
| `check-env.ps1` | Diagnóstico de host en Windows/PowerShell: SO, CPU, compiladores, CMake/Ninja/Make, Git, Python, Node, Qt/QML, QEMU, WSL y espacio libre en disco. Timeouts por comando para no colgarse con binarios interactivos. |
| `check-env.cmd` | Envoltura para ejecutar `check-env.ps1` desde `cmd.exe`. |

Uso:

```bat
tools\development\check-env.cmd
```

Salida esperada: una línea por herramienta con estado `OK`/`NOT FOUND`, la versión detectada y un resumen final (`RESUMEN N OK, M NOT FOUND`). El código de salida es `0` si Git y Python están presentes; `1` en caso contrario.

Los resultados se documentan en [`docs/development/DEVELOPMENT-ENVIRONMENT.md`](../../docs/development/DEVELOPMENT-ENVIRONMENT.md). Este script no instala nada: sólo mide.
