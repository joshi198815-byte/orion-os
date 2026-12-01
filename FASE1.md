# ORION OS — FASE 1
## Orden maestra de implementación: Fundación del proyecto

**Proyecto:** ORION OS  
**Fase:** 1 de 10  
**Nombre:** Project Foundation  
**Versión de especificación:** 1.0  
**Objetivo:** establecer una infraestructura de ingeniería sólida, verificable y mantenible para desarrollar ORION OS.

---

## 1. INSTRUCCIÓN PRINCIPAL

Actúa como ingeniero principal de infraestructura y arquitectura de sistemas operativos.

Tu responsabilidad es preparar la fundación técnica del proyecto ORION OS.

No debes construir todavía el escritorio, el kernel personalizado, el instalador ni las aplicaciones del sistema.

Debes preparar el repositorio, las herramientas, la documentación, los estándares, la automatización y los mecanismos de validación necesarios para comenzar su implementación.

Antes de modificar archivos:

1. Inspecciona el entorno de desarrollo.
2. Identifica el sistema operativo del equipo.
3. Identifica las herramientas instaladas.
4. Comprueba las versiones disponibles.
5. Inspecciona si ya existe un repositorio o trabajo previo de ORION OS.
6. Conserva cualquier implementación existente que sea válida.
7. Detecta incompatibilidades y riesgos.
8. Presenta un diagnóstico inicial antes de ejecutar operaciones destructivas.

No reemplaces archivos existentes sin inspeccionarlos.

No inventes resultados de pruebas.

---

## 2. IDENTIDAD Y PRINCIPIOS DEL PROYECTO

Nombre oficial: ORION OS.

Objetivo: desarrollar un sistema operativo independiente basado en Linux, con experiencia propia para escritorio y servidores.

Plataforma inicial:
- Arquitectura x86-64.
- Arranque UEFI.
- Entorno gráfico Wayland.
- Interfaz propia mediante Qt 6 y QML.
- Compatibilidad amplia con hardware Intel, AMD y NVIDIA, sujeta a validación.
- Perfiles Desktop y Server.

Principios:
- Modularidad.
- Seguridad por diseño.
- Rendimiento medible.
- Compatibilidad verificable.
- Documentación técnica.
- Código mantenible.
- Automatización reproducible.
- Independencia de la identidad visual y experiencia de usuario.

No conviertas ORION OS en una simple personalización visual de otra distribución.

No cambies las decisiones arquitectónicas maestras sin documentar el motivo y solicitar revisión.

---

## 3. ESTRUCTURA DEL REPOSITORIO

Implementa un monorepositorio con esta estructura inicial:

ORION-OS/
  README.md
  LICENSE
  CONTRIBUTING.md
  SECURITY.md
  CHANGELOG.md
  VERSION

  docs/
    architecture/
    development/
    decisions/
    roadmap/

  platform/
    kernel/
    boot/
    system-base/
    packages/
    configuration/

  desktop/
    compositor/
    shell/
    applications/
    themes/

  services/
    hardware/
    networking/
    power/
    updates/
    security/

  ai/
    core/
    interfaces/
    permissions/

  server/
  installer/

  tools/
    build/
    testing/
    development/

  tests/
    unit/
    integration/
    system/

  packaging/

  .github/
    workflows/

Los directorios vacíos deben incluir un README.md que explique su responsabilidad y su estado actual.

No crear código ficticio para llenar directorios.

No introducir dependencias innecesarias.

---

## 4. DOCUMENTACIÓN OBLIGATORIA

Crear los siguientes documentos:

### docs/architecture/

- MASTER-ARCHITECTURE.md
- SYSTEM-DESIGN.md
- SECURITY-ARCHITECTURE.md
- HARDWARE-COMPATIBILITY.md

La arquitectura maestra debe conservar las decisiones previamente establecidas para ORION OS y registrar explícitamente las cuestiones pendientes de validación.

### docs/development/

- DEVELOPMENT-ENVIRONMENT.md
- CODING-STANDARDS.md
- GIT-WORKFLOW.md
- BUILD-GUIDE.md

### docs/decisions/

Crear ADR-0001-monorepo.md.

Establecer una plantilla ADR para decisiones arquitectónicas futuras.

### docs/roadmap/

Crear IMPLEMENTATION-ROADMAP.md con las diez fases del proyecto.

Cada documento debe ser útil, específico y coherente con el proyecto. No utilizar contenido genérico para aparentar que está terminado.

---

## 5. ENTORNO DE DESARROLLO

Inspeccionar el equipo y determinar:

- Sistema operativo.
- Arquitectura del procesador.
- Compiladores disponibles.
- CMake.
- Ninja.
- Git.
- Python, si es necesario para herramientas.
- Qt 6 y herramientas QML, si están disponibles.
- QEMU/KVM o alternativas compatibles con el entorno.
- Espacio disponible en disco.

Documentar las versiones verificadas.

No instalar software automáticamente sin autorización del usuario.

Preparar instrucciones reproducibles para configurar un entorno compatible.

Si el equipo principal es Windows, evaluar las alternativas de desarrollo Linux mediante WSL2 o una máquina virtual. No asumir que WSL2 sustituye todas las pruebas de hardware, arranque UEFI o GPU.

Separar claramente:
- Entorno de desarrollo.
- Entorno de compilación.
- Entorno de pruebas.
- Hardware de validación.

---

## 6. ESTÁNDARES DE CÓDIGO

Establecer:

- Convenciones de nombres.
- Organización de módulos.
- Gestión de errores.
- Logging.
- Documentación de interfaces.
- Gestión de dependencias.
- Revisión de código.
- Criterios de pruebas.
- Política de cambios arquitectónicos.

C++:
- Adoptar un estándar C++ moderno compatible con las dependencias elegidas.
- Configurar análisis estático cuando sea viable.
- Aplicar formato consistente.
- Evitar dependencias globales innecesarias.

Rust:
- Utilizarlo cuando exista una justificación técnica.
- Fijar versiones y dependencias.
- Activar comprobaciones y análisis correspondientes.

Qt/QML:
- Separar lógica de negocio e interfaz.
- Evitar concentrar toda la aplicación en un único archivo.
- Definir interfaces claras entre C++ y QML.

No introducir una segunda tecnología solo por preferencia personal.

---

## 7. GIT Y CONTROL DE VERSIONES

Preparar:

- .gitignore apropiado.
- VERSION inicial 0.1.0.
- CHANGELOG.md.
- Política de ramas.
- Convenciones de commits.
- Procedimiento de revisión.

Propuesta de ramas:
- main: código validado.
- develop: integración.
- feature/*: funcionalidades.
- fix/*: correcciones.

Documentar el flujo y no crear ramas innecesarias si el repositorio existente utiliza otro flujo justificado.

No guardar binarios grandes, ISOs o artefactos de compilación dentro del repositorio salvo que exista una justificación explícita.

---

## 8. AUTOMATIZACIÓN Y VALIDACIÓN

Preparar un sistema inicial de validación automatizada.

Debe comprobar:

1. Estructura del repositorio.
2. Presencia de documentación obligatoria.
3. Formato y validez de archivos de configuración.
4. Ausencia de secretos detectables.
5. Consistencia del archivo VERSION.
6. Ejecución de las pruebas disponibles.

Preparar CI para validar cambios en el repositorio.

Si se utiliza GitHub Actions, configurar workflows adecuados. Si el repositorio está alojado en otro proveedor, utilizar su mecanismo equivalente.

No simular compilaciones del sistema operativo.

No declarar que el kernel, el shell o el instalador compilan si todavía no existen.

---

## 9. SEGURIDAD DE LA CADENA DE SUMINISTRO

Documentar:

- Procedencia de dependencias.
- Registro de versiones.
- Uso de archivos de bloqueo cuando corresponda.
- Revisión de licencias.
- Escaneo de secretos.
- Auditoría de dependencias.
- Generación futura de SBOM.
- Verificación de artefactos.

No descargar ni ejecutar scripts externos sin inspeccionarlos.

No incorporar claves privadas ni tokens al repositorio.

---

## 10. CRITERIOS DE ACEPTACIÓN

La fase solo podrá declararse terminada cuando:

- El repositorio tenga la estructura acordada.
- Los documentos obligatorios existan.
- La documentación sea coherente entre sí.
- El entorno esté inspeccionado y documentado.
- Las herramientas tengan versiones verificadas.
- Las reglas de contribución estén definidas.
- Git esté configurado.
- La automatización inicial funcione.
- Las validaciones pasen.
- No existan errores críticos pendientes sin documentar.
- Exista un informe final de auditoría.

No utilizar porcentajes de progreso inventados.

No declarar completa una tarea que solamente tenga archivos creados pero no haya sido validada.

---

## 11. RESTRICCIONES

- No desarrollar el shell todavía.
- No implementar el kernel todavía.
- No construir el instalador todavía.
- No instalar o reemplazar sistemas operativos.
- No modificar particiones.
- No ejecutar comandos destructivos.
- No introducir dependencias sin justificación.
- No eliminar trabajo previo sin autorización.
- No cambiar el nombre ORION OS.
- No reemplazar decisiones maestras silenciosamente.

---

## 12. INFORME FINAL OBLIGATORIO

Al finalizar, entregar:

1. Diagnóstico del entorno inicial.
2. Árbol real del repositorio.
3. Archivos creados y modificados.
4. Herramientas detectadas y versiones.
5. Dependencias incorporadas.
6. Automatizaciones configuradas.
7. Pruebas ejecutadas.
8. Resultados reales de cada prueba.
9. Problemas encontrados.
10. Decisiones pendientes.
11. Riesgos técnicos.
12. Veredicto de aceptación de la Fase 1.

Clasificar cada criterio como:
- PASS
- FAIL
- BLOCKED
- NOT APPLICABLE

Si algún criterio obligatorio falla, la fase no está terminada.

**REGLA FINAL: primero inspeccionar, después implementar, luego probar y finalmente auditar. No avanzar a la Fase 2 sin aceptación explícita de la Fase 1.**