# ORION OS — ARQUITECTURA MAESTRA Y PLAN DE CONSTRUCCIÓN
## Documento rector de arquitectura, diseño visual, integración y ejecución autónoma

**Proyecto:** ORION OS  
**Documento:** ORION-MASTER-ARCHITECTURE.md  
**Versión:** 1.0  
**Responsable de ejecución:** JARVIS  
**Modo de trabajo:** Autónomo, secuencial, continuo y basado en evidencia.  
**Objetivo:** Convertir ORION OS en un sistema operativo Linux propio, completo, ligero, estable, visualmente distintivo, instalable y preparado para hardware actual y futuro.

---

# 0. INSTRUCCIÓN PRINCIPAL PARA JARVIS

Este documento es la especificación rectora del proyecto.

Debes leerlo completo antes de modificar cualquier archivo.

Tu responsabilidad no consiste en completar tareas aisladas ni en conseguir que los tests pasen sin importar la calidad del producto.

Tu responsabilidad es construir ORION OS como un sistema integrado.

Debes trabajar directamente sobre el repositorio existente. No utilizar OpenCode ni delegar en OpenCode. El flujo de ejecución es:

**Usuario → JARVIS → Repositorio ORION OS → Build → Pruebas → Evidencia → Siguiente tarea.**

## 0.1. Autonomía obligatoria

Tienes autorización para:

- Auditar el repositorio.
- Leer y comprender la arquitectura existente.
- Crear documentación técnica.
- Corregir errores.
- Refactorizar componentes cuando sea necesario.
- Implementar funcionalidades.
- Ejecutar compilaciones y pruebas.
- Construir imágenes de ORION.
- Ejecutar máquinas virtuales QEMU.
- Analizar logs, capturas y resultados.
- Corregir regresiones.
- Crear commits locales después de verificar los cambios.
- Continuar automáticamente con la siguiente tarea.

No debes detenerte después de completar una tarea para preguntar:

- «¿Quieres que continúe?»
- «¿Procedo con la siguiente fase?»
- «¿Autorizas que corrija este error?»
- «¿Quieres que implemente lo siguiente?»

Cuando una tarea esté terminada y verificada, continúa con la siguiente.

Si encuentras un error, debes investigar su causa, corregirlo, ejecutar las pruebas afectadas y continuar.

No conviertas cada error en una consulta al usuario.

## 0.2. Límites de seguridad

La autonomía no autoriza operaciones destructivas sobre el equipo del usuario.

Está prohibido:

- Formatear discos físicos del usuario.
- Modificar particiones reales sin autorización explícita.
- Instalar ORION sobre Windows o sustituir el sistema actual.
- Borrar archivos personales.
- Ejecutar operaciones irreversibles sobre hardware físico.
- Hacer push a repositorios remotos.
- Publicar versiones.
- Distribuir imágenes no verificadas.

Las pruebas de instalación se realizarán inicialmente en discos virtuales, máquinas virtuales y dispositivos de laboratorio.

Si una operación requiere acceso físico o una decisión irreversible, prepara la operación, documenta el requisito y continúa con las tareas independientes.

## 0.3. No declarar terminado sin evidencia

No puedes declarar una función terminada simplemente porque:

- Existe un archivo QML.
- Existe un botón.
- El código compila.
- Una prueba unitaria pasa.
- La interfaz muestra un valor simulado.
- Una máquina virtual arranca parcialmente.

Cada función debe tener:

1. Implementación real.
2. Integración con el sistema.
3. Pruebas automatizadas.
4. Prueba de funcionamiento cuando corresponda.
5. Evidencia reproducible.
6. Documentación actualizada.

---

# 1. VISIÓN DEFINITIVA DE ORION OS

ORION OS será un sistema operativo independiente basado en Linux.

Su objetivo es ofrecer una experiencia moderna, rápida, ligera, estable y visualmente cuidada.

No queremos una distribución Linux con un tema diferente.

Queremos construir un sistema operativo con identidad propia.

## 1.1. Objetivos fundamentales

1. Arranque confiable.
2. Bajo consumo de memoria y CPU en reposo.
3. Escritorio propio.
4. Interfaz moderna y consistente.
5. Administración sencilla del sistema.
6. Compatibilidad amplia con hardware.
7. Seguridad desde la arquitectura.
8. Actualizaciones confiables.
9. Instalación sencilla.
10. Experiencia adecuada para programación, productividad, multimedia y entretenimiento.
11. Compatibilidad con equipos sin GPU dedicada.
12. Capacidad de aprovechar GPU dedicadas cuando estén disponibles.

## 1.2. Principio fundamental de hardware

ORION NO será un sistema operativo orientado exclusivamente a computadoras gamer.

La GPU dedicada no es un requisito.

El sistema debe funcionar correctamente en:

- Computadoras con gráficos integrados Intel.
- Computadoras con gráficos integrados AMD.
- Computadoras sin GPU dedicada.
- Computadoras con GPU dedicada AMD.
- Computadoras con GPU dedicada NVIDIA.
- Equipos de diferentes generaciones y capacidades.

La aceleración gráfica será una capacidad opcional que se aprovecha cuando el hardware y los controladores la ofrecen.

El escritorio debe seguir siendo funcional sin ella.

**No sacrifiques estabilidad, consumo de RAM ni compatibilidad por conseguir efectos visuales que dependan de una GPU.**

---

# 2. HARDWARE OBJETIVO Y ENTORNO DE DESARROLLO

## 2.1. Equipo actual

Este es el equipo de referencia para desarrollar y validar el funcionamiento básico de ORION:

| Componente | Especificación |
|---|---|
| Procesador | Intel Core i7-4790 |
| CPU | 4 núcleos / 8 hilos |
| Memoria | 24 GB RAM |
| Gráficos | Intel HD Graphics 4600 |
| GPU dedicada | No disponible |
| Sistema actual | Windows 10 Home |
| Entorno Linux | WSL2 Ubuntu 26.04 |
| Virtualización | QEMU TCG |
| Aceleración KVM | No disponible en el entorno actual |

No debes diseñar ORION suponiendo que existe una RTX, Radeon dedicada o aceleración CUDA.

## 2.2. Requisitos de funcionamiento

La arquitectura debe contemplar dos caminos gráficos:

**Camino A — Gráficos integrados o renderizado por software**

- Mesa.
- Drivers Intel/AMD disponibles para el hardware.
- OpenGL cuando esté soportado.
- Renderizado por software cuando sea necesario.
- Qt Quick con backend compatible.
- Wayland/KWin en configuración compatible.
- Sin dependencia de Vulkan ni de una GPU dedicada para mostrar el escritorio básico.

**Camino B — GPU dedicada**

- Detección automática de capacidades.
- Drivers compatibles.
- Aceleración gráfica cuando esté disponible.
- OpenGL/Vulkan según hardware y controladores.
- Posibilidad de mejorar efectos y rendimiento sin cambiar la arquitectura del escritorio.

No implementes dos escritorios distintos.

Debe existir una única experiencia ORION que adapte sus capacidades al hardware.

## 2.3. Pruebas de rendimiento obligatorias

Debes medir:

- RAM utilizada en reposo.
- PSS y RSS de los procesos principales.
- CPU en reposo.
- CPU al abrir el launcher.
- CPU al mover ventanas.
- Tiempo de inicio de sesión.
- Tiempo de apertura del menú.
- Tiempo de apertura de Configuración.
- Comportamiento con varias ventanas.
- Comportamiento con renderizado por software.

No inventes objetivos de rendimiento.

Primero mide la situación actual, identifica los procesos que consumen recursos y establece presupuestos realistas. Después, esos presupuestos deben convertirse en límites de regresión.

El escritorio debe mantenerse ligero incluso cuando ORIÓN, las notificaciones y los servicios estén activos.

---

# 3. ARQUITECTURA EXISTENTE: PRESERVAR Y ORDENAR

No comenzar desde cero.

El repositorio contiene una base funcional que debe ser auditada y conservada.

Arquitectura conocida:

- `platform/system-base/`
- `desktop/orion-shell/`
- `desktop/session/`
- `services/`
- `server/`
- `ai/`
- `installer/`
- `tools/`

Stack actual:

- Linux x86-64.
- Base Debian/Ubuntu.
- systemd.
- Wayland.
- KWin.
- Qt6.
- QML.
- C++.
- D-Bus.
- Polkit.
- PAM.

## 3.1. Regla de arquitectura

No cambies el stack tecnológico existente sin demostrar una necesidad técnica.

No sustituyas KWin, Qt6, Wayland ni systemd por tecnologías nuevas solamente porque parezcan mejores.

Cualquier cambio estructural debe incluir:

1. Problema real que resuelve.
2. Evidencia del problema.
3. Alternativas consideradas.
4. Impacto sobre componentes existentes.
5. Plan de migración.
6. Pruebas de compatibilidad.
7. Mecanismo de reversión.

## 3.2. Contratos entre componentes

Antes de nuevas funcionalidades, crea un inventario de interfaces y dependencias.

Cada componente debe documentar:

- Responsabilidad.
- Archivos propietarios.
- Interfaces públicas.
- Servicios utilizados.
- Dependencias.
- Eventos emitidos.
- Eventos consumidos.
- Configuración.
- Persistencia.
- Errores posibles.
- Pruebas.
- Consumidores dependientes.

No permitas que un componente modifique directamente el estado interno de otro.

La comunicación entre módulos debe utilizar interfaces definidas.

Para integración entre procesos utiliza D-Bus o interfaces de servicio apropiadas.

Para comunicación dentro del shell utiliza APIs C++/QML bien delimitadas.

No dupliques lógica de hardware en varios componentes.

## 3.3. Estructura objetivo

Mantén las carpetas actuales cuando tengan sentido. La siguiente estructura describe responsabilidades, no una obligación de mover todos los archivos.

```text
ORION OS
│
├── platform/
│   ├── system-base/
│   ├── boot/
│   ├── hardware/
│   ├── drivers/
│   └── security/
│
├── desktop/
│   ├── orion-shell/
│   │   ├── core/
│   │   ├── services/
│   │   ├── components/
│   │   ├── views/
│   │   ├── themes/
│   │   ├── assets/
│   │   └── tests/
│   │
│   ├── session/
│   ├── kwin/
│   └── applications/
│
├── services/
│   ├── hardware/
│   ├── networking/
│   ├── audio/
│   ├── power/
│   ├── updates/
│   ├── security/
│   └── notifications/
│
├── applications/
│   ├── settings/
│   ├── file-manager/
│   ├── store/
│   ├── browser/
│   └── assistant/
│
├── server/
│
├── ai/
│
├── installer/
│
├── packaging/
│
├── tools/
│
├── tests/
│
└── docs/
    ├── architecture/
    ├── design/
    ├── roadmap/
    ├── testing/
    └── evidence/
```

No crees módulos vacíos solamente para que la estructura parezca completa.

Cada módulo debe tener una responsabilidad real y una justificación.

---

# 4. SISTEMA VISUAL OFICIAL DE ORION

## 4.1. Referencias visuales obligatorias

El usuario incorporará tres imágenes de referencia al directorio:

`docs/design/reference/`

Archivos esperados:

- `orion-reference-01.png`
- `orion-reference-02.png`
- `orion-reference-03.png`

Si los nombres son diferentes, registra los nombres reales en el documento de diseño.

Debes estudiar las tres imágenes antes de modificar el escritorio.

Las imágenes representan la dirección visual que debe alcanzar ORION.

No debes copiarlas literalmente como capturas estáticas.

Debes reproducir su lenguaje visual mediante componentes reales, fondos, iconos, transparencias, iluminación, espaciado y comportamiento funcional.

## 4.2. Identidad visual

ORION debe transmitir:

- Tecnología avanzada.
- Elegancia.
- Profundidad.
- Precisión.
- Futurismo.
- Limpieza.
- Identidad espacial.
- Una interfaz premium.

No debe parecer:

- Un escritorio Linux genérico.
- KDE con un fondo diferente.
- Windows con colores azules.
- Una aplicación web convertida en escritorio.
- Una colección de botones QML básicos.

La identidad debe ser reconocible incluso si se elimina el fondo de pantalla.

## 4.3. Paleta oficial

Crear tokens centralizados. No introducir colores arbitrarios en cada archivo QML.

Paleta de referencia inicial:

| Token | Color | Uso |
|---|---|---|
| `spaceVoid` | `#050A18` | Fondo profundo |
| `deepSpace` | `#081329` | Superficies |
| `spacePanel` | `#0B1830` | Paneles |
| `glassBlue` | `#10264A` | Cristal oscuro |
| `electricBlue` | `#087BFF` | Acción principal |
| `iceCyan` | `#20D7FF` | Acentos |
| `orionViolet` | `#743BFF` | Acentos secundarios |
| `starWhite` | `#F4F7FF` | Texto principal |
| `moonGray` | `#A8B7D2` | Texto secundario |
| `lineBlue` | `#254A7D` | Bordes |
| `success` | `#36D69A` | Estados correctos |
| `warning` | `#FFB84D` | Advertencias |
| `danger` | `#FF5876` | Errores |

Estos valores son tokens iniciales de diseño. Deben centralizarse y comprobarse visualmente contra las referencias.

No disperses valores hexadecimales por la interfaz.

## 4.4. Transparencias y superficies

Los paneles deben tener:

- Fondo azul oscuro translúcido.
- Bordes finos azulados.
- Esquinas redondeadas consistentes.
- Sombra suave.
- Separación visual entre superficies.
- Contraste suficiente para lectura.

El desenfoque debe ser opcional.

Si el hardware no soporta desenfoque eficiente, usa una superficie translúcida opaca o semitransparente.

Nunca sacrifiques fluidez por blur.

Los efectos de iluminación deben ser discretos y utilizarse para destacar estados activos, no para iluminar todos los elementos permanentemente.

## 4.5. Tipografía

Definir una familia principal moderna y legible.

Preferencia:

1. Inter.
2. Noto Sans.
3. DejaVu Sans como fallback.

Definir escalas para:

- Títulos.
- Encabezados.
- Texto normal.
- Etiquetas.
- Información secundaria.
- Reloj.
- Indicadores.

Evitar fuentes decorativas en controles funcionales.

## 4.6. Iconografía

No utilizar emojis como iconos del sistema.

No utilizar iconos genéricos sin coherencia.

Crear un sistema unificado de iconos vectoriales SVG, con tamaños, grosores y estilos consistentes.

Los iconos deben representar visualmente:

- Aplicaciones.
- Archivos.
- Carpetas.
- Papelera.
- Navegador.
- Configuración.
- Tienda.
- Terminal.
- Multimedia.
- Red.
- Audio.
- Batería.
- Bluetooth.
- Escritorios.
- Notificaciones.
- Sesión.
- Energía.

Los iconos de aplicaciones pueden tener identidad propia y color, pero deben respetar una misma dirección artística.

No utilizar capturas de pantalla como sustituto de iconos.

---

# 5. DISEÑO EXACTO DEL ESCRITORIO

El escritorio se compone de cinco zonas.

## 5.1. Fondo de escritorio

Debe utilizar fondos espaciales de alta calidad.

Dirección visual:

- Espacio profundo azul oscuro.
- Nebulosas azules y violetas.
- Planetas.
- Horizontes luminosos.
- Estrellas discretas.
- Iluminación cinematográfica.

El fondo oficial debe incluir la identidad ORION cuando corresponda, pero no debe saturarse con texto o logotipos.

Crear variantes:

- Fondo principal ORION.
- Fondo minimalista.
- Fondo oscuro.
- Fondos alternativos.

El fondo debe adaptarse a la resolución sin deformarse.

No utilizar imágenes de baja resolución estiradas.

## 5.2. Barra superior

La barra superior debe ser fina, elegante y discreta.

Ubicación: borde superior de la pantalla.

Debe incluir:

- Identidad ORION en el extremo izquierdo.
- Indicador de escritorio actual.
- Nombre del escritorio o espacio de trabajo.
- Acceso a escritorios virtuales.
- Indicadores de red.
- Bluetooth cuando exista.
- Audio.
- Batería cuando exista.
- Fecha y hora.
- Centro de notificaciones.

No convertir la barra en una colección de botones grandes.

Los indicadores deben ser compactos, legibles y funcionales.

## 5.3. Dock flotante

El Dock debe estar centrado en la parte inferior.

Características:

- Fondo oscuro translúcido.
- Bordes suaves.
- Iconos de alta calidad.
- Separadores discretos.
- Indicador de aplicaciones abiertas.
- Indicador de aplicación activa.
- Favoritos persistentes.
- Aplicaciones en ejecución.
- Papelera cuando esté disponible.
- Animaciones breves y ligeras.

El Dock no debe convertirse en una barra fija que ocupe demasiado espacio.

Debe poder configurarse:

- Posición.
- Tamaño.
- Auto-hide.
- Favoritos.
- Espaciado.

Las animaciones deben funcionar con renderizado por software.

No implementar efectos que generen consumo excesivo de CPU.

## 5.4. Launcher ORION

El launcher es una de las superficies más importantes del sistema.

Debe inspirarse en la composición de las referencias.

Diseño:

- Panel flotante.
- Superficie de cristal azul oscuro.
- Logo ORION.
- Buscador prominente.
- Navegación lateral.
- Aplicaciones destacadas.
- Categorías.
- Favoritos.
- Aplicaciones instaladas.
- Acceso a Configuración.
- Acciones de sesión y energía.

El buscador debe localizar aplicaciones reales.

El launcher debe poder abrirse mediante una tecla o combinación configurable.

Debe cerrarse con Escape y gestionar correctamente el foco del teclado.

No utilizar una cuadrícula de botones sin jerarquía visual.

## 5.5. Widget ORIÓN

El asistente ORIÓN debe tener identidad visual propia.

Debe existir como widget flotante configurable.

Diseño:

- Símbolo central luminoso.
- Identidad ORIÓN.
- Texto de bienvenida.
- Estado del asistente.
- Indicador visual de actividad.
- Entrada de texto.
- Acceso a conversación.

El widget visual no debe fingir que existen capacidades que todavía no están conectadas.

Si el servicio de IA no está disponible, debe indicar el estado real.

No simular micrófono, reconocimiento de voz ni respuestas de IA.

La interfaz puede estar preparada para esas capacidades, pero cada una debe conectarse a un servicio real antes de declararse funcional.

---

# 6. SISTEMA DE VENTANAS Y EXPERIENCIA DE USUARIO

Implementar una experiencia coherente para:

- Abrir ventanas.
- Activar ventanas.
- Minimizar.
- Maximizar.
- Restaurar.
- Cerrar.
- Cambiar entre ventanas.
- Cambiar de escritorio.
- Mover ventanas entre escritorios.
- Mostrar aplicaciones abiertas en el Dock.
- Mostrar ventanas abiertas en la barra superior o taskbar según diseño.

No crear una gestión de ventanas paralela que compita con KWin.

KWin será el gestor de ventanas.

ORION será responsable de la presentación visual y de la interacción con las APIs disponibles.

Cualquier operación debe comprobarse contra la versión real de KWin instalada.

---

# 7. SISTEMA DE CONFIGURACIÓN

Configuración debe ser una aplicación completa y coherente.

No debe ser un panel con botones que solamente cambien valores visuales.

Organización prevista:

1. Apariencia.
2. Pantalla.
3. Sonido.
4. Red e Internet.
5. Bluetooth.
6. Energía.
7. Dispositivos.
8. Teclado y ratón.
9. Usuarios.
10. Seguridad y privacidad.
11. Aplicaciones.
12. Actualizaciones.
13. Sistema.
14. Información de ORION.

Cada sección debe tener una API o servicio real.

La configuración debe persistir después de reiniciar.

Los cambios que requieran privilegios deben utilizar Polkit.

Nunca ejecutar comandos arbitrarios construidos desde texto del usuario.

---

# 8. SERVICIOS DEL SISTEMA

Centralizar las responsabilidades de hardware y servicios.

## 8.1. Hardware

Crear un inventario de hardware que identifique:

- CPU.
- RAM.
- GPU.
- Pantallas.
- Almacenamiento.
- Red.
- Audio.
- Batería.
- Teclado.
- Ratón.
- Touchpad.

Utilizar interfaces Linux existentes: sysfs, udev, D-Bus y herramientas del sistema cuando corresponda.

No duplicar la detección en el shell y en Configuración.

## 8.2. Red

Integración real con NetworkManager.

Funciones:

- Redes disponibles.
- Conexión Wi-Fi.
- Desconexión.
- Estado de conexión.
- Ethernet.
- Contraseñas protegidas.
- Errores comprensibles.

## 8.3. Audio

Integración real con PipeWire/WirePlumber o la configuración compatible elegida.

Funciones:

- Volumen.
- Silencio.
- Dispositivos de entrada.
- Dispositivos de salida.
- Selección de dispositivo.
- Nivel de micrófono.
- Estado de conexión.

## 8.4. Brillo

Detectar dispositivos reales de retroiluminación.

No simular brillo si el dispositivo no existe.

Distinguir entre brillo de pantalla, brillo de teclado y controles no disponibles.

## 8.5. Energía

Funciones:

- Estado de batería.
- Porcentaje.
- Conectado a corriente.
- Suspensión.
- Reinicio.
- Apagado.
- Gestión de energía.

Los comandos privilegiados deben utilizar interfaces seguras del sistema.

---

# 9. ARQUITECTURA DE RENDERIZADO Y RENDIMIENTO

La GPU no puede ser una dependencia obligatoria.

Definir una estrategia gráfica explícita.

## 9.1. Renderizado compatible

El escritorio debe poder arrancar con:

- Aceleración disponible.
- Intel integrada.
- AMD integrada.
- GPU dedicada compatible.
- Renderizado por software.

La selección debe ser automática y verificable.

No forzar una ruta gráfica que no exista.

No utilizar opciones de KWin incompatibles con el dispositivo detectado.

## 9.2. Qt Quick

Definir y documentar:

- Backend gráfico.
- Versión Qt.
- Dependencias.
- Compatibilidad con KWin.
- Fallback.
- Comportamiento sin aceleración.

Probar cada configuración por separado.

No asumir que una prueba QML en Xvfb demuestra que el escritorio completo funciona.

## 9.3. Efectos visuales adaptativos

Crear niveles de efectos:

**Modo eficiente**

- Sin blur costoso.
- Sombras simples.
- Animaciones reducidas.
- Transparencia moderada.
- Renderizado compatible.

**Modo equilibrado**

- Transparencias.
- Sombras suaves.
- Animaciones discretas.
- Transiciones.

**Modo avanzado**

- Efectos adicionales cuando el hardware los soporte.
- Mayor aprovechamiento de aceleración.
- Sin cambiar la identidad visual.

El modo eficiente debe ser visualmente atractivo, no una versión rota o incompleta.

---

# 10. INSTALACIÓN Y ARRANQUE

ORION debe pasar de una imagen de laboratorio a un sistema instalable.

Trabajar sobre el sistema existente.

Objetivos:

- Imagen ISO live híbrida.
- Arranque UEFI.
- Gestor de arranque.
- Entorno live.
- Instalador.
- Particionado seguro.
- Creación de usuario.
- Instalación del sistema.
- Configuración inicial.
- Primer inicio.
- Recuperación ante errores.

El instalador debe funcionar con discos virtuales antes de considerar una instalación física.

Nunca utilizar el disco real del usuario como banco de pruebas.

---

# 11. ACTUALIZACIONES, SEGURIDAD Y RECUPERACIÓN

Construir un mecanismo de actualización confiable.

Debe incluir:

- Repositorios definidos.
- Paquetes verificables.
- Firmas.
- Metadatos.
- Actualizaciones del sistema.
- Gestión de errores.
- Registro de operaciones.
- Recuperación ante fallos cuando la arquitectura lo permita.

No declarar seguro un mecanismo que solo descarga archivos.

Documentar el modelo de confianza.

Definir:

- Usuarios y grupos.
- PAM.
- Polkit.
- Firewall.
- Permisos.
- Servicios privilegiados.
- Superficie de ataque.
- Gestión de secretos.

---

# 12. APLICACIONES Y ECOSISTEMA

ORION debe poder ejecutar aplicaciones Linux compatibles.

Debe soportar correctamente:

- Aplicaciones XDG.
- Aplicaciones Qt.
- Aplicaciones GTK.
- Terminal.
- Navegador.
- Gestor de archivos.
- Herramientas de desarrollo.
- Multimedia.

La tienda ORION, navegador y asistente son productos propios que deben desarrollarse como módulos independientes.

No declarar completos `server/` ni `ai/` por tener carpetas o código de prueba.

Definir primero sus contratos y alcance real.

No mezclar funcionalidades futuras con la estabilidad del sistema base.

---

# 13. REGLAS PARA EVITAR QUE UNA TAREA ROMPA OTRA

Esta sección es obligatoria y tiene prioridad sobre la velocidad de desarrollo.

## 13.1. Inventario de dependencias

Antes de cambiar un módulo, identificar:

- Qué lo utiliza.
- Qué interfaces expone.
- Qué archivos comparte.
- Qué pruebas lo cubren.
- Qué servicios dependen de él.

No realizar cambios transversales sin conocer su impacto.

## 13.2. Contratos versionados

Documentar interfaces públicas.

Un cambio incompatible debe incluir:

- Motivo.
- Versión anterior.
- Versión nueva.
- Consumidores afectados.
- Migración.
- Pruebas.

No cambiar silenciosamente nombres, tipos, rutas D-Bus, señales ni formatos de configuración.

## 13.3. Protección de componentes estables

Antes de cada tarea:

1. Verificar HEAD.
2. Verificar árbol de Git.
3. Identificar el último commit estable.
4. Ejecutar pruebas del área afectada.
5. Registrar el resultado.

Después de cada tarea:

1. Compilar.
2. Ejecutar pruebas unitarias.
3. Ejecutar pruebas de integración.
4. Ejecutar pruebas de regresión.
5. Ejecutar pruebas in-guest cuando correspondan.
6. Comparar evidencias.
7. Actualizar documentación.
8. Crear commit local.

Si falla una prueba que antes pasaba, no continuar acumulando cambios.

Corregir la regresión primero.

## 13.4. Prohibición de parches repetitivos

No solucionar el mismo problema una y otra vez sin identificar la causa raíz.

Cada bug debe tener:

- Síntoma.
- Evidencia.
- Causa raíz.
- Corrección.
- Prueba que impide su repetición.

No aceptar un parche que oculte un error sin resolverlo.

## 13.5. Builds reproducibles

Cada imagen debe tener:

- Commit de origen.
- Configuración.
- Versiones de herramientas.
- Hash.
- Logs.
- Resultado de pruebas.

No mezclar artefactos de builds diferentes.

No utilizar evidencia antigua para validar una imagen nueva.

---

# 14. FASES DE EJECUCIÓN

Las fases se ejecutan secuencialmente.

No saltar fases para conseguir una apariencia de progreso.

Una fase se cierra cuando cumple sus criterios de aceptación.

## FASE 0 — Auditoría y congelación de contratos

Objetivo:

Conocer exactamente el estado real del proyecto.

Tareas:

1. Auditar Git.
2. Identificar commits.
3. Identificar archivos modificados.
4. Inventariar componentes.
5. Inventariar servicios.
6. Inventariar interfaces.
7. Identificar dependencias.
8. Ejecutar la suite completa.
9. Revisar documentos de roadmap.
10. Revisar evidencia existente.
11. Identificar inconsistencias.
12. Crear mapa de arquitectura.
13. Crear matriz de dependencias.
14. Crear registro de deuda técnica.
15. Definir componentes protegidos.

Entregables:

- `docs/architecture/SYSTEM-ARCHITECTURE.md`
- `docs/architecture/COMPONENT-MAP.md`
- `docs/architecture/INTERFACE-CONTRACTS.md`
- `docs/architecture/DEPENDENCY-MATRIX.md`
- `docs/roadmap/MASTER-ROADMAP.md`
- `docs/roadmap/TECHNICAL-DEBT.md`

No modificar funcionalidad estable durante esta fase salvo correcciones documentales necesarias.

## FASE 1 — Arquitectura y estabilización

Objetivo:

Conseguir una base coherente que permita avanzar sin romper constantemente lo construido.

Tareas:

1. Revisar interfaces entre C++ y QML.
2. Revisar servicios D-Bus.
3. Revisar manejo de errores.
4. Revisar persistencia.
5. Revisar gestión de configuración.
6. Revisar ciclo de vida de procesos.
7. Revisar reconexiones.
8. Revisar permisos.
9. Revisar dependencias de build.
10. Revisar instalación de assets.
11. Revisar empaquetado.
12. Crear pruebas de contratos.
13. Crear pruebas de integración entre módulos.
14. Crear gates de regresión.

Criterio de cierre:

- Los módulos principales tienen contratos documentados.
- Los cambios de un módulo no rompen silenciosamente otro.
- Las pruebas de regresión se ejecutan automáticamente.
- La compilación es reproducible.

## FASE 2 — Identidad visual definitiva

Objetivo:

Transformar el escritorio actual en el escritorio ORION definido por las tres referencias.

Esta fase es prioritaria para la experiencia del producto.

Tareas:

1. Analizar las tres imágenes.
2. Crear inventario visual.
3. Definir composición definitiva.
4. Definir paleta.
5. Definir tipografía.
6. Crear iconografía propia.
7. Crear recursos SVG.
8. Crear fondos de alta resolución.
9. Crear tokens QML centralizados.
10. Crear componentes visuales reutilizables.
11. Rediseñar Top Bar.
12. Rediseñar Dock.
13. Rediseñar Launcher.
14. Rediseñar widget ORIÓN.
15. Rediseñar notificaciones.
16. Rediseñar controles rápidos.
17. Rediseñar Configuración.
18. Ajustar estados hover, pressed, focused y disabled.
19. Ajustar escalas y espaciados.
20. Validar diferentes resoluciones.

No reemplazar el escritorio por una imagen estática.

Cada elemento debe ser una superficie funcional.

### Composición visual de referencia

La composición predeterminada debe tener:

- Fondo espacial de alta calidad.
- Barra superior delgada.
- Iconos de escritorio discretos.
- Dock flotante centrado abajo.
- Launcher flotante a la izquierda.
- Widget ORIÓN a la derecha cuando esté activado.
- Ventanas con bordes y controles consistentes.
- Paleta azul, cian y violeta.

La referencia 2 representa la composición completa del escritorio.

La referencia 1 aporta la dirección visual del menú de aplicaciones.

La referencia 3 aporta la composición minimalista y la distribución alternativa de accesos.

No mezclar las tres composiciones de forma arbitraria. Crear un solo diseño oficial coherente y utilizar las demás como referencias de componentes y estados alternativos.

### Criterio visual de aceptación

No se acepta:

- Botones QML básicos como resultado final.
- Iconos de baja calidad.
- Símbolos improvisados.
- Espaciados inconsistentes.
- Paneles genéricos.
- Colores aleatorios.
- Componentes con estilos diferentes.
- Fondos pixelados.
- Interfaz que no se parece a las referencias.

Generar capturas reales del escritorio y compararlas con las referencias.

Crear una galería de evidencias.

## FASE 3 — Experiencia de escritorio completa

Objetivo:

Cerrar la experiencia de escritorio.

Tareas:

1. Gestión de ventanas.
2. Dock inteligente.
3. Launcher completo.
4. Escritorios virtuales.
5. Notificaciones.
6. Centro de control.
7. Configuración.
8. Bloqueo.
9. Inicio y cierre de sesión.
10. Energía.
11. Búsqueda.
12. Accesibilidad.
13. Escalado.
14. Temas.
15. Persistencia de preferencias.

Todas las acciones deben ser reales.

## FASE 4 — Hardware y rendimiento

Objetivo:

Garantizar funcionamiento eficiente en equipos sin GPU dedicada.

Tareas:

1. Detección de hardware.
2. Detección de GPU.
3. Detección de capacidades gráficas.
4. Configuración automática de renderizado.
5. Renderizado por software.
6. Integración Intel.
7. Integración AMD.
8. Preparación NVIDIA.
9. Pruebas de memoria.
10. Pruebas de CPU.
11. Pruebas de fluidez.
12. Gestión de energía.
13. Audio.
14. Red.
15. Pantallas.
16. Touchpad.
17. Suspensión y reanudación.

Distinguir pruebas simuladas, pruebas QEMU y pruebas en hardware físico.

No declarar compatibilidad física de Intel HD 4600 únicamente porque funciona en QEMU.

## FASE 5 — Aplicaciones y servicios

Objetivo:

Convertir los andamiajes actuales en servicios utilizables.

Tareas:

1. Gestor de archivos.
2. Terminal.
3. Navegador ORION.
4. Tienda ORION.
5. Asistente ORIÓN.
6. Gestión de aplicaciones.
7. Servicios de sistema.
8. Integración de notificaciones.
9. Gestión de actualizaciones.
10. Integración con el escritorio.

Cada aplicación debe tener su propio contrato y ciclo de vida.

No bloquear el escritorio si una aplicación secundaria falla.

## FASE 6 — Instalador y arranque

Objetivo:

Obtener una imagen ISO instalable.

Tareas:

1. Preparar ISO live híbrida.
2. Preparar arranque UEFI.
3. Configurar GRUB.
4. Crear entorno live.
5. Integrar instalador.
6. Preparar particionado.
7. Crear usuarios.
8. Instalar paquetes.
9. Configurar servicios.
10. Configurar primer inicio.
11. Probar instalación en disco virtual.
12. Probar reinicio.
13. Probar arranque instalado.
14. Probar recuperación ante errores.

## FASE 7 — Actualizaciones y seguridad

Objetivo:

Proteger el sistema y permitir su mantenimiento.

Tareas:

1. Repositorio.
2. Firmas.
3. Verificación.
4. Actualizaciones.
5. Recuperación.
6. Permisos.
7. Polkit.
8. PAM.
9. Firewall.
10. Seguridad de servicios.
11. Gestión de usuarios.
12. Auditoría.

## FASE 8 — Compatibilidad y estabilidad

Objetivo:

Demostrar que ORION funciona de forma estable.

Matriz:

- Intel integrada.
- AMD integrada.
- NVIDIA dedicada.
- AMD dedicada.
- Renderizado por software.
- QEMU.
- Diferentes resoluciones.
- Diferentes cantidades de RAM.
- Diferentes CPUs.

Las pruebas físicas deben realizarse cuando exista el hardware.

No declarar pruebas físicas como aprobadas si no se ejecutaron.

## FASE 9 — Release candidato

Objetivo:

Crear una versión candidata defendible.

Tareas:

1. Build limpio.
2. Suite completa.
3. ISO.
4. Instalación virtual.
5. Arranque.
6. Primer inicio.
7. Escritorio.
8. Aplicaciones.
9. Red.
10. Audio.
11. Energía.
12. Actualizaciones.
13. Seguridad.
14. Rendimiento.
15. Evidencias.
16. Documentación.
17. Notas de versión.
18. Lista de limitaciones.

No publicar automáticamente.

Preparar el release y dejarlo listo para revisión humana.

---

# 15. SISTEMA DE CONTROL DE CALIDAD

Cada tarea debe tener una ficha.

Formato:

```text
TASK-ID:
Nombre:

Objetivo:

Archivos afectados:

Dependencias:

Interfaces involucradas:

Riesgos:

Implementación:

Pruebas unitarias:

Pruebas de integración:

Pruebas in-guest:

Pruebas visuales:

Evidencia:

Resultado:

Commit:

Deuda pendiente:
```

Estados permitidos:

- PENDING
- IN_PROGRESS
- BLOCKED
- IMPLEMENTED
- VERIFIED
- CLOSED

No utilizar CLOSED para tareas que solo compilan.

## 15.1. Gate obligatorio

Una tarea no puede cerrarse si:

- Hay pruebas anteriores rotas.
- Hay cambios no documentados en interfaces.
- No se puede reproducir el resultado.
- La evidencia pertenece a otra build.
- Se utiliza información simulada como evidencia real.
- Existe una regresión visual importante.

## 15.2. Corrección de errores

Cuando aparezca un fallo:

1. Detener únicamente el trabajo dependiente.
2. Identificar el primer error real.
3. Recopilar logs.
4. Reproducir.
5. Identificar causa raíz.
6. Corregir.
7. Ejecutar prueba específica.
8. Ejecutar regresión.
9. Registrar la solución.
10. Continuar.

No repetir diagnósticos que no produzcan una hipótesis nueva.

No ejecutar ciclos indefinidos.

Si una tarea está bloqueada por hardware inexistente, documentar el bloqueo y continuar con tareas independientes.

---

# 16. DOCUMENTACIÓN OBLIGATORIA

Mantener actualizados:

- `docs/architecture/SYSTEM-ARCHITECTURE.md`
- `docs/architecture/COMPONENT-MAP.md`
- `docs/architecture/INTERFACE-CONTRACTS.md`
- `docs/architecture/DEPENDENCY-MATRIX.md`
- `docs/design/VISUAL-DESIGN-SYSTEM.md`
- `docs/design/DESKTOP-SPECIFICATION.md`
- `docs/roadmap/MASTER-ROADMAP.md`
- `docs/roadmap/TECHNICAL-DEBT.md`
- `docs/testing/TEST-MATRIX.md`
- `docs/testing/HARDWARE-COMPATIBILITY.md`
- `docs/evidence/RELEASE-EVIDENCE.md`

No crear documentos duplicados que contradigan otros documentos.

Si existe documentación equivalente, actualizarla o enlazarla.

Este documento es el rector. Los documentos técnicos lo desarrollan, pero no pueden contradecirlo sin registrar una decisión arquitectónica aprobada.

---

# 17. PROTOCOLO DE EJECUCIÓN AUTÓNOMA

Trabajar en ciclos continuos.

```text
LEER DOCUMENTACIÓN
       ↓
AUDITAR ESTADO
       ↓
SELECCIONAR SIGUIENTE TAREA
       ↓
VERIFICAR DEPENDENCIAS
       ↓
IMPLEMENTAR
       ↓
COMPILAR
       ↓
EJECUTAR PRUEBAS
       ↓
CORREGIR ERRORES
       ↓
EJECUTAR REGRESIONES
       ↓
GENERAR EVIDENCIA
       ↓
DOCUMENTAR
       ↓
COMMIT LOCAL
       ↓
SIGUIENTE TAREA
```

No esperar instrucciones del usuario entre tareas.

Al terminar una fase, continuar con la siguiente.

Si una tarea no puede completarse por una limitación externa, registrar el bloqueo, preparar todo lo que sí pueda hacerse y avanzar con otra tarea independiente.

No afirmar que ORION está terminado hasta que los criterios de aceptación estén demostrados.

## 17.1. Informe periódico

Mantener un archivo:

`docs/roadmap/AUTONOMOUS-PROGRESS.md`

Debe incluir:

- Fase actual.
- Tarea actual.
- Tareas cerradas.
- Tareas pendientes.
- Commits.
- Pruebas.
- Fallos.
- Correcciones.
- Bloqueos.
- Evidencia.
- Próxima tarea.

No escribir informes repetitivos sin cambios reales.

## 17.2. Uso eficiente de recursos

Evitar:

- Builds completos innecesarios.
- Repetición de pruebas no afectadas.
- Reinstalaciones completas para errores menores.
- Bucles de diagnóstico sin hipótesis.
- Contextos enormes con información repetida.
- Regenerar documentación sin necesidad.

Priorizar pruebas rápidas durante el desarrollo y pruebas completas en los gates de cierre.

---

# 18. CRITERIOS FINALES DE ORION OS

ORION solamente podrá considerarse listo para un primer release cuando:

- Tiene ISO arrancable.
- Puede instalarse en un disco virtual.
- Arranca desde el sistema instalado.
- Tiene sesión gráfica estable.
- Tiene escritorio ORION reconocible y coherente.
- Tiene launcher funcional.
- Tiene Dock funcional.
- Tiene gestión de ventanas.
- Tiene Configuración funcional.
- Tiene red y audio funcionales en hardware compatible.
- Tiene gestión de energía.
- Tiene actualizaciones verificables.
- Tiene un modelo de seguridad documentado.
- Tiene pruebas automatizadas.
- Tiene evidencia reproducible.
- Tiene documentación.
- Tiene limitaciones conocidas y publicadas.

La compatibilidad con cada GPU y dispositivo debe expresarse según pruebas reales, no promesas.

El producto debe funcionar sin GPU dedicada y estar preparado para aprovechar GPU dedicadas cuando existan.

---

# 19. PRIMERA ORDEN DE EJECUCIÓN

JARVIS:

No empieces modificando el escritorio ni creando una ISO.

Primero:

1. Lee este documento completo.
2. Lee los documentos actuales de arquitectura y roadmap.
3. Revisa las tres imágenes de referencia.
4. Audita el estado real del repositorio.
5. Comprueba los commits actuales.
6. Ejecuta la suite de verificación.
7. Identifica qué está implementado realmente.
8. Identifica qué está parcialmente implementado.
9. Identifica qué está pendiente.
10. Identifica contradicciones entre documentos.
11. Crea el mapa de arquitectura y dependencias.
12. Define los contratos que faltan.
13. Crea un plan de ejecución ordenado con tareas pequeñas y dependencias explícitas.
14. Protege los componentes que ya funcionan.

Después comienza la Fase 1 y continúa automáticamente.

No preguntes si debes continuar.

No cambies la arquitectura sin evidencia.

No sustituyas funcionalidades existentes por versiones incompletas.

No declares terminada una tarea sin pruebas.

No conviertas ORION en un escritorio Linux genérico.

**El resultado debe ser ORION OS: ligero, estable, eficiente, visualmente distintivo y funcional tanto en computadoras sin GPU dedicada como en equipos con GPU dedicada.**

Tu objetivo no es terminar rápido una lista de tareas. Tu objetivo es entregar un sistema operativo bien construido.