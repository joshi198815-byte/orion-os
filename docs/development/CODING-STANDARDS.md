# ORION OS — Estándares de Código

- **Versión:** 1.0 (Fase 1)
- **Aplica a:** todo código incorporado al monorepo, en cualquier lenguaje.

## 1. Reglas generales

1. Una responsabilidad por módulo; un módulo no importa detalles internos de otro (sólo su interfaz pública).
2. Sin código muerto ni "por si acaso": lo que no se usa se borra.
3. Sin dependencias nuevas sin justificación en el PR (qué problema resuelve, por qué no la biblioteca estándar, licencia).
4. Todo error se maneja explícitamente: no se ignoran valores de retorno de operaciones que pueden fallar.
5. Documentación de interfaz obligatoria: qué hace, qué recibe, qué devuelve, qué errores puede producir.
6. Sin secretos, tokens, claves ni rutas personales en el código o en la configuración versionada.

## 2. Nombres

| Elemento | Convención |
| --- | --- |
| Archivos C++ | `snake_case.cpp` / `snake_case.h` |
| Clases y tipos | `PascalCase` |
| Funciones y variables | `snake_case` |
| Constantes | `kPascalCase` |
| Miembros privados | sufijo `_` (`window_count_`) |
| Archivos QML | `PascalCase.qml` (componentes), `camelCase.qml` para vistas compuestas |
| Componentes QML | `PascalCase`, prefijo `Orion` en componentes de sistema (`OrionDock.qml`) |
| Interfaces D-Bus | `os.orion.<Dominio>1`, métodos `PascalCase` |
| Archivos Rust | `snake_case.rs`, tipos `PascalCase` |
| Scripts y docs | `kebab-case` en scripts, `SCREAMING-KEBAB.md` en documentos normativos |
| Unidades systemd | `orion-<servicio>.service` |

Nombres en inglés para código y APIs; documentación en español. No se mezclan idiomas dentro de un mismo identificador.

## 3. C++

- **Estándar:** C++20 (fijado por decisión de Fase 1; revisable por ADR si una dependencia lo exige).
- **Formato:** `clang-format` con estilo del repositorio (`.clang-format` se agrega al primer código C++); 4 espacios, 100 columnas, sin tabs.
- **Análisis estático:** `clang-tidy` con checks del proyecto; warnings del compilador como errores (`-Wall -Wextra -Werror`) en CI de componentes.
- **Memoria:** RAII; punteros inteligentes; prohibido `new`/`delete` explícito en código de aplicación.
- **Errores:** excepciones sólo en fronteras documentadas o `std::expected`/códigos de error; nunca excepciones atravesando ABI C o límites QML.
- **Headers:** include guards vía `#pragma once`; includes ordenados (propio, proyecto, sistema) y mínimos en headers (forward declarations cuando aplique).
- **Concurrencia:** preferir señales/slots de Qt o abstracciones probadas antes que hilos manuales; documentar el modelo de hilos de cada componente.

## 4. Rust

- Se usa cuando hay justificación técnica (seguridad de memoria en parsing, servicios de alto riesgo, herramientas de línea de comandos).
- Versión de toolchain fijada en `rust-toolchain.toml`; dependencias fijadas en `Cargo.lock` versionado para binarios.
- `cargo fmt` y `cargo clippy -- -D warnings` obligatorios antes de PR.
- Prohibido `unsafe` sin comentario `// SAFETY:` que justifique la invariante.

## 5. Qt / QML

- **Separación estricta:** QML sólo presenta y delega; la lógica de negocio vive en C++.
- Nada de lógica en QML más allá de binding y presentación: sin acceso a red, archivos o procesos desde QML.
- Cada objeto expuesto a QML es un tipo registrado documentado (`QML_ELEMENT`), con propiedades `Q_PROPERTY` y señales de cambio.
- Archivos QML acotados: un componente por archivo; se rechaza un archivo que concentre pantallas, modelo y controladores.
- Estilos y medidas por tokens (`desktop/themes`), no números mágicos dispersos.
- Evitar `Component.onCompleted` con lógica de negocio; usar estados y bindings declarativos.

## 6. Logging

- Backend: `journald` (`SYSLOG_IDENTIFIER=orion-<componente>`); en herramientas de consola, stderr estructurado.
- Niveles: `error` (requiere acción), `warning` (degradación), `info` (eventos de ciclo de vida), `debug` (diagnóstico, apagado por defecto).
- Mensajes: qué falló, con qué datos de contexto, qué se intentó. Sin datos personales ni contenido de usuario.
- Prohibido `print`/`std::cout` como logging en código de producción.

## 7. Gestión de dependencias

1. Preferir biblioteca estándar y componentes ya presentes en la base.
2. Fijar versiones (manifiesto + lockfile). Sin rangos abiertos en dependencias de producción.
3. Revisar licencia (compatible con Apache-2.0) antes de incorporar.
4. Registrar la dependencia y su motivo en el PR; si es estructural, en un ADR.

## 8. Pruebas

| Nivel | Dónde | Regla |
| --- | --- | --- |
| Unitaria | `tests/unit` | Rápida, sin red ni hardware; obligatoria para lógica nueva. |
| Integración | `tests/integration` | Interacción entre componentes o servicios (D-Bus, archivos). |
| Sistema | `tests/system` | Arranque, sesión, actualizaciones; requiere VM o hardware. |

- Todo bug corregido agrega una prueba que falla sin la corrección.
- Nombres de test descriptivos del comportamiento observable, no del método interno.
- No se declara una prueba "pasada" sin salida real registrada (ver `validate_repo.py` y CI).

## 9. Revisión de código

Criterios de aprobación:

1. Hace lo que dice el PR, y sólo eso.
2. Cumple estos estándares.
3. Tests presentes y pasando en CI.
4. Sin secretos, sin artefactos binarios, sin TODOs sin dueño.
5. Documentación actualizada si cambia comportamiento o interfaz.

Un PR que cambia arquitectura sin ADR no se aprueba.

## 10. Política de cambios arquitectónicos

Cualquier cambio en decisiones de la arquitectura maestra requiere:

1. ADR nuevo en `docs/decisions/` (contexto, opciones, decisión, consecuencias).
2. Prototipo o medición que respalde la decisión, si es técnica.
3. Revisión explícita antes del merge.

Los cambios silenciosos de decisiones maestras son rechazados por proceso.
