# ORION OS — FASE 4
## Entorno gráfico ORION: especificación técnica e implementación

**Proyecto:** ORION OS  
**Fase:** 4  
**Nombre:** Entorno gráfico ORION  
**Estado:** AUTORIZADA PARA IMPLEMENTACIÓN  
**Dependencia:** Fases 1, 2 y 3 cerradas  
**Responsable de implementación:** Cursor / JARVIS  
**Responsable de validación:** ChatGPT + usuario

---

# 1. OBJETIVO

Implementar la primera sesión gráfica funcional de ORION OS.

El resultado debe permitir:

1. Arrancar ORION OS desde su medio de instalación o disco virtual.
2. Iniciar una sesión gráfica.
3. Mostrar un entorno visual propio de ORION.
4. Gestionar ventanas de aplicaciones.
5. Interactuar mediante teclado y ratón.
6. Cambiar entre ventanas.
7. Cerrar aplicaciones y ventanas.
8. Cerrar la sesión gráfica correctamente.
9. Volver a iniciar sesión sin romper el sistema.
10. Integrar el entorno gráfico con el proceso de arranque del sistema.

La meta de esta fase es obtener una plataforma gráfica funcional y estable sobre la que construiremos posteriormente el escritorio definitivo.

# 2. REGLAS OBLIGATORIAS

Antes de modificar archivos:

- Inspeccionar la arquitectura real del repositorio.
- Leer la arquitectura maestra y las decisiones técnicas existentes.
- Revisar las fases anteriores y sus contratos.
- Identificar los componentes existentes que puedan reutilizarse.
- Ejecutar la suite completa de pruebas actual.
- Verificar que Git esté limpio y registrar el commit inicial.
- No duplicar componentes que ya existan.
- No reemplazar tecnologías sin justificarlo y documentarlo.

No asumir rutas, módulos, servicios ni dependencias que no existan. Adaptar esta especificación a la estructura real del proyecto sin alterar sus decisiones fundamentales.

No realizar operaciones destructivas sobre discos físicos, particiones o instalaciones del usuario.

No modificar ni eliminar distribuciones WSL existentes.

No publicar cambios en repositorios remotos sin autorización.

# 3. ARQUITECTURA OBJETIVO

La arquitectura gráfica debe respetar las siguientes decisiones, verificando primero su compatibilidad con lo implementado.

## 3.1 Plataforma gráfica

- Protocolo principal: Wayland.
- Compatibilidad con aplicaciones X11 mediante XWayland, cuando sea viable.
- Framework de interfaz: Qt 6.
- Lenguaje de interfaz: QML.
- Compositor candidato: KWin, sujeto a evaluación e integración.
- Gestor de sesión integrado con systemd y el mecanismo de inicio de sesión que ya tenga el proyecto.

No construir un compositor propio en esta fase.

No implementar un servidor gráfico desde cero.

No sustituir KWin por otro compositor sin documentar una justificación técnica y solicitar autorización si implica cambiar una decisión arquitectónica ya aprobada.

## 3.2 Separación de componentes

Mantener separados:

1. Sistema operativo base.
2. Servidor gráfico y compositor.
3. Gestor de sesión.
4. Shell gráfico ORION.
5. Servicios de escritorio.
6. Aplicaciones.
7. Servicios de integración con el asistente ORIÓN.

El shell no debe controlar directamente el kernel ni ejecutar operaciones privilegiadas.

## 3.3 Estructura conceptual

La arquitectura deberá permitir que el entorno gráfico evolucione hacia estos módulos:

- ORION Shell.
- Top Bar.
- Dock.
- Launcher.
- Window Manager Integration.
- Notification Center.
- Control Center.
- Workspace Manager.
- File Manager.
- Settings.
- Assistant Bridge.

En esta fase se implementará solamente lo necesario para una sesión gráfica funcional. Los módulos futuros deben quedar documentados, no simularse como funcionalidades terminadas.

# 4. ALCANCE DE IMPLEMENTACIÓN

## ETAPA 0 — Auditoría y preparación

1. Inspeccionar el repositorio.
2. Leer los documentos de arquitectura.
3. Revisar el sistema base y los scripts de construcción.
4. Identificar el mecanismo de arranque actual.
5. Identificar cómo se generan las imágenes de ORION.
6. Identificar la infraestructura de pruebas QEMU.
7. Ejecutar todas las pruebas existentes.
8. Registrar los resultados de referencia.

Entregable: informe de auditoría con arquitectura real, dependencias, riesgos y plan de integración.

No comenzar la implementación hasta completar esta inspección.

## ETAPA 1 — Dependencias gráficas

Integrar las dependencias necesarias para ejecutar una sesión Wayland con Qt 6.

Evaluar e integrar, según disponibilidad y compatibilidad:

- KWin y sus componentes necesarios.
- Wayland.
- Qt 6.
- Qt Quick / QML.
- XWayland.
- Componentes de sesión.
- Servicios de integración con systemd.

Las dependencias deben formar parte del mecanismo reproducible de construcción de ORION.

No depender de paquetes instalados manualmente en el equipo de desarrollo.

Documentar versiones y procedencia de los paquetes.

## ETAPA 2 — Sesión gráfica

Implementar el arranque de una sesión gráfica.

Requisitos:

- El sistema debe conservar el acceso a consola.
- Debe existir un mecanismo controlado de inicio de sesión.
- La sesión debe arrancar el compositor.
- Debe iniciar el shell ORION.
- Debe gestionar el cierre de sesión.
- Debe permitir recuperar una consola si la sesión gráfica falla.
- Un fallo gráfico no debe impedir el arranque del sistema base.

La sesión gráfica no debe ejecutarse con privilegios de root.

Utilizar el sistema de permisos y servicios disponible en la distribución.

## ETAPA 3 — Shell gráfico ORION

Crear la primera implementación real del shell gráfico mediante Qt 6 y QML.

La interfaz debe tener identidad visual ORION, no parecer una sesión genérica de Ubuntu.

Dirección visual:

- Minimalista.
- Moderna.
- Limpia.
- Profesional.
- Jerarquía visual clara.
- Animaciones moderadas.
- Sin elementos decorativos que perjudiquen el rendimiento.
- Diseño preparado para distintas resoluciones.

Implementar una primera pantalla funcional con:

1. Fondo de escritorio.
2. Identidad visual ORION.
3. Barra superior básica.
4. Área de escritorio.
5. Dock básico o mecanismo equivalente de acceso a aplicaciones.
6. Indicador de sesión.
7. Acceso al menú de aplicaciones disponible.

No implementar todavía un explorador de archivos completo, un centro de control avanzado ni un asistente autónomo.

Los elementos no implementados no deben presentarse como si fueran funcionales.

## ETAPA 4 — Gestión de ventanas

Integrar el shell con el compositor.

Comprobar:

- Apertura de aplicaciones.
- Aparición de ventanas.
- Enfoque de ventanas.
- Cambio entre ventanas.
- Minimización, cuando esté soportada.
- Maximización y restauración.
- Cierre de ventanas.
- Manejo básico de ventanas emergentes.
- Comportamiento al cambiar de resolución.

La gestión de ventanas debe aprovechar las capacidades del compositor. No implementar un gestor de ventanas paralelo dentro del shell.

## ETAPA 5 — Entrada y salida

Validar:

- Teclado.
- Ratón.
- Clic izquierdo y derecho.
- Movimiento del puntero.
- Enfoque de ventanas.
- Atajos básicos.
- Cambio entre ventanas.
- Cierre de sesión.
- Reinicio de sesión gráfica.

No afirmar compatibilidad con pantallas táctiles, gestos avanzados, Bluetooth o dispositivos especiales sin pruebas.

## ETAPA 6 — Integración con el sistema

Integrar la sesión gráfica con el arranque de ORION.

Requisitos:

- El sistema debe poder arrancar en modo consola.
- El modo gráfico debe poder habilitarse de forma controlada.
- El inicio de sesión gráfico debe tener registros.
- Los errores deben quedar registrados.
- Debe existir una ruta de recuperación.
- El sistema debe poder reiniciar la sesión gráfica sin reiniciar todo el equipo, cuando el diseño de servicios lo permita.

La integración no debe romper el arranque de la Fase 2 ni la instalación de la Fase 3.

# 5. DISEÑO DE SOFTWARE

Separar la implementación por responsabilidades.

Como mínimo, definir límites claros entre:

- Inicialización del shell.
- Gestión de configuración.
- Componentes QML.
- Integración con el compositor.
- Lanzamiento de aplicaciones.
- Gestión de sesión.
- Registro de errores.

Usar APIs documentadas.

Evitar dependencias circulares.

No crear una arquitectura excesivamente abstracta para una interfaz inicial.

Mantener una estructura que permita ampliar módulos sin reescribir el shell completo.

# 6. SEGURIDAD

La interfaz gráfica no debe introducir una vía para ejecutar comandos privilegiados sin autorización.

Reglas:

- No ejecutar directamente comandos construidos a partir de texto libre.
- No ejecutar respuestas de IA como instrucciones de sistema.
- No ejecutar procesos gráficos como root.
- Utilizar Polkit para operaciones que requieran privilegios.
- No guardar credenciales en código fuente.
- No exponer sockets de control sin autenticación o restricciones adecuadas.
- Registrar errores sin filtrar secretos.

La integración con ORIÓN AI se limitará a preparar una frontera de comunicación segura. No implementar todavía ejecución autónoma de operaciones del sistema.

# 7. PRUEBAS OBLIGATORIAS

Las pruebas deben ser reproducibles y ejecutarse desde los scripts oficiales del repositorio.

## 7.1 Pruebas automatizadas

Incluir pruebas para:

- Inicialización del shell.
- Carga de componentes QML.
- Configuración.
- Manejo de errores.
- Interfaces entre módulos.
- Integración de servicios.
- Comportamiento ante dependencias ausentes.

## 7.2 Pruebas de sesión gráfica

En QEMU, cuando el entorno disponible lo permita:

1. Arrancar ORION.
2. Llegar al mecanismo de inicio de sesión.
3. Iniciar una sesión gráfica.
4. Comprobar que el compositor está activo.
5. Comprobar que el shell ORION está visible.
6. Abrir una aplicación gráfica de prueba.
7. Interactuar con su ventana.
8. Cerrar la aplicación.
9. Cerrar la sesión.
10. Volver a iniciar la sesión.

Guardar logs y evidencias.

Si QEMU, la aceleración gráfica o el entorno de ejecución impiden una prueba, marcarla como BLOCKED o SKIPPED con su motivo. No convertirla en PASS por haber compilado el código.

## 7.3 Pruebas de regresión

Ejecutar:

- Suite completa del repositorio.
- Validador de estructura.
- Pruebas de construcción.
- Verificación de la imagen del sistema.
- Pruebas de arranque de consola.
- Pruebas de instalación que ya existan.
- Pruebas gráficas nuevas.

Las fases anteriores deben seguir funcionando.

# 8. CRITERIOS DE ACEPTACIÓN

La Fase 4 solo podrá declararse completada si:

1. La construcción del sistema incluye las dependencias gráficas necesarias.
2. ORION puede arrancar en modo consola.
3. ORION puede iniciar una sesión Wayland.
4. El compositor se inicia correctamente.
5. El shell gráfico ORION se muestra realmente.
6. El shell está implementado con Qt 6/QML.
7. Se puede abrir al menos una aplicación gráfica real.
8. La ventana puede enfocarse y cerrarse.
9. Teclado y ratón funcionan en el entorno probado.
10. La sesión puede cerrarse correctamente.
11. Existe una ruta de recuperación ante fallos gráficos.
12. Las pruebas automatizadas pasan.
13. Las pruebas de regresión de fases anteriores pasan.
14. La imagen del sistema se construye correctamente.
15. La documentación refleja exactamente lo implementado.

Una captura de pantalla aislada no demuestra que la sesión sea funcional.

Una compilación exitosa no demuestra que el entorno gráfico arranque.

Un entorno gráfico genérico no satisface el requisito de shell propio ORION.

# 9. LIMITACIONES Y DEUDA TÉCNICA

No incluir en el alcance de esta fase:

- Explorador de archivos definitivo.
- Centro de control completo.
- Sistema avanzado de notificaciones.
- Gestión avanzada de escritorios virtuales.
- Tienda de aplicaciones.
- Navegador ORION.
- Asistente ORIÓN integrado de forma autónoma.
- Sincronización en la nube.
- Gestos multitáctiles avanzados.
- Compatibilidad universal con GPU.
- Aceleración gráfica universal.
- Optimización final de rendimiento.

Crear una lista de deuda técnica para estas funcionalidades.

No afirmar compatibilidad con NVIDIA, AMD o Intel en hardware físico si no se ha probado cada combinación relevante.

# 10. DOCUMENTACIÓN Y ENTREGABLES

Crear o actualizar los documentos siguiendo la estructura real del repositorio:

- Documento de arquitectura gráfica.
- Diagrama de componentes.
- Decisiones técnicas y justificación.
- Dependencias y versiones.
- Procedimiento de construcción.
- Procedimiento de arranque gráfico.
- Procedimiento de recuperación.
- Procedimiento de pruebas.
- Informe final de la Fase 4.
- Registro de deuda técnica.

Guardar logs y evidencias en el directorio oficial de resultados de pruebas.

No duplicar documentos existentes. Actualizar los documentos canónicos cuando corresponda.

# 11. INFORME FINAL OBLIGATORIO

Al terminar, entregar un informe con:

**A. Estado**
- COMPLETADA
- PARCIAL
- BLOQUEADA

**B. Cambios**
- Archivos creados.
- Archivos modificados.
- Dependencias incorporadas.
- Servicios creados o modificados.
- Componentes implementados.

**C. Arquitectura**
- Compositor utilizado.
- Versión de Wayland.
- Versión de Qt.
- Tecnología del shell.
- Gestión de sesión.
- Integración con systemd.

**D. Pruebas**
Para cada prueba indicar:
- Comando ejecutado.
- Resultado.
- Exit code.
- Log.
- Evidencia.

Separar claramente:
- PASS
- FAIL
- BLOCKED
- SKIPPED

**E. Validación visual y funcional**
- Evidencia de arranque.
- Evidencia de sesión gráfica.
- Evidencia del shell ORION.
- Evidencia de una aplicación abierta.
- Evidencia de interacción con ventanas.

**F. Riesgos**
- Problemas conocidos.
- Limitaciones de QEMU.
- Hardware no probado.
- Deuda técnica.

**G. Git**
- Commit final.
- Estado del árbol.
- Confirmación de que no se publicaron cambios remotos.

# 12. CONDICIÓN DE CIERRE

No declarar la Fase 4 cerrada por decisión propia.

Presentar el informe y esperar revisión y aceptación del usuario.

No comenzar la Fase 5 sin autorización explícita.

**Orden final:** construir una sesión gráfica real, estable, comprobable y recuperable. Priorizar la integración correcta con ORION OS sobre la cantidad de elementos visuales. No simular funcionalidades ni ocultar pruebas pendientes.