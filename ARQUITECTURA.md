ORION OS — ARQUITECTURA MAESTRA 1.0
Documento técnico
Versión 1.0
Desktop + Server

Nombre: ORION OS
Base tecnológica: Linux
Arquitectura inicial: x86-64
Firmware: UEFI
Identidad: Sistema operativo independiente
Objetivo: Crear un sistema operativo moderno, seguro, potente, intuitivo y con una experiencia propia, capaz de competir con Windows 11 y macOS.
Este documento define la arquitectura objetivo de ORION OS. Las tecnologías candidatas deberán validarse mediante prototipos antes de considerarse decisiones definitivas.


1. Visión y objetivo del producto
ORION OS será un sistema operativo basado en Linux, con una interfaz gráfica propia, servicios propios y un ecosistema integrado de aplicaciones.

No queremos crear simplemente otra distribución Linux con un tema visual diferente.

Queremos construir un sistema con identidad independiente, en el que el usuario pueda trabajar, crear, programar, investigar, administrar sus dispositivos y utilizar inteligencia artificial desde un mismo entorno.
Los dos perfiles principales
ORION Desktop
- Computadoras personales.
- Laptops.
- Estaciones de trabajo.
- Desarrollo de software.
- Uso profesional y doméstico.
- Inteligencia artificial local y remota.
ORION Server
- Servidores empresariales.
- Hosting.
- Aplicaciones web.
- Bases de datos.
- Infraestructura de IA.
- Administración remota.
Ambos perfiles compartirán una misma base tecnológica.
Principios fundamentales
1. Identidad visual independiente.
2. Compatibilidad amplia con hardware.
3. Seguridad desde el diseño.
4. Arquitectura modular.
5. Rendimiento optimizado.
6. Actualizaciones controladas.
7. Recuperación ante fallos.
8. Inteligencia artificial integrada, pero no obligatoria.
9. Privacidad y control del usuario.
10. Escalabilidad a largo plazo.

2. Plataforma tecnológica
2.1 Base del sistema
La propuesta inicial es utilizar Ubuntu 26.04 LTS minimal como base, siempre que su disponibilidad, soporte y compatibilidad se validen al comenzar el desarrollo.
Componente	Tecnología propuesta
Arquitectura	x86-64
Firmware	UEFI
Base Linux	Ubuntu 26.04 LTS
Kernel	Linux
Inicialización	systemd
Paquetes	APT / dpkg
Aplicaciones	Flatpak
Arranque	GRUB
Sistema de archivos	ext4
Red	NetworkManager
Audio	PipeWire
Bluetooth	BlueZ
Impresión	CUPS

Decisión arquitectónica
ORION OS no desarrollará inicialmente un kernel propio ni un gestor de paquetes propio.

La prioridad será construir una plataforma independiente sobre componentes maduros, evitando duplicar infraestructura que ya está resuelta en Linux.

3. Arquitectura de hardware y GPU
Uno de los objetivos principales de ORION OS será ofrecer compatibilidad con distintas generaciones y fabricantes de hardware.

No se prometerá compatibilidad universal sin pruebas.
3.1 Intel
- Controladores DRM del kernel.
- Mesa para aceleración gráfica.
- OpenGL.
- Vulkan cuando el hardware lo permita.
- Validación de reproducción de vídeo y suspensión.
3.2 AMD
- Controlador amdgpu.
- Mesa.
- RADV para Vulkan cuando corresponda.
- RadeonSI para OpenGL cuando corresponda.
- Validación de aceleración y múltiples monitores.
3.3 NVIDIA
- Controladores propietarios cuando sean necesarios.
- Módulos abiertos en generaciones compatibles.
- Gestión de firma de módulos.
- Compatibilidad con Secure Boot cuando esté validada.
3.4 GPU virtuales
Se evaluará compatibilidad con:
- QEMU/KVM.
- virtio-gpu.
- VMware.
- Entornos virtualizados habituales.
3.5 Matriz de compatibilidad
Cada familia de hardware deberá superar pruebas de:
- Detección.
- Resolución.
- Aceleración.
- OpenGL.
- Vulkan.
- Suspensión.
- Reanudación.
- Consumo energético.
- Múltiples monitores.
- Secure Boot.
Objetivo: máxima compatibilidad práctica, con una matriz pública de dispositivos probados y limitaciones conocidas.

4. Arquitectura del escritorio
Esta es una de las partes más importantes de ORION OS.

El escritorio debe tener una identidad visual propia y no depender de Plasma Shell, GNOME Shell o Windows Explorer como experiencia final.
4.1 Tecnologías
Componente	Tecnología
Protocolo gráfico	Wayland
Compositor candidato	KWin
Interfaz	Qt 6
Lenguaje visual	QML
Compatibilidad heredada	XWayland
Servicios de interfaz	Servicios ORION

KWin será inicialmente un candidato para gestionar ventanas y composición. Debe validarse mediante un prototipo antes de confirmar su adopción definitiva.
4.2 Concepto de escritorio






















12














La experiencia visual se organizará alrededor de:
- Escritorio despejado.
- Barra superior de estado.
- Dock flotante inferior.
- Launcher central.
- Explorador de archivos propio.
- Centro de control.
- Notificaciones.
- Espacios de trabajo.
- ORIÓN AI como asistente integrado.
Barra superior
Contendrá:
- Hora y fecha.
- Wi-Fi.
- Bluetooth.
- Audio.
- Batería.
- Estado del sistema.
- Accesos rápidos.
Dock
- Aplicaciones favoritas.
- Aplicaciones abiertas.
- Indicadores de ejecución.
- Ocultación automática.
- Personalización.
- Animaciones discretas.
Launcher
Permitirá:
- Buscar aplicaciones.
- Buscar archivos.
- Ejecutar acciones.
- Acceder a configuraciones.
- Buscar contenido local.
- Consultar ORIÓN AI.

5. Arquitectura de ORION Shell
ORION Shell será el entorno gráfico propio.

Se dividirá en módulos independientes.
Módulo	Responsabilidad
orion-shell	Núcleo de la interfaz
orion-topbar	Barra superior
orion-dock	Dock inferior
orion-launcher	Buscador y lanzador
orion-files	Explorador de archivos
orion-control-center	Configuración
orion-notifications	Notificaciones
orion-workspaces	Escritorios virtuales
orion-assistant-bridge	Integración con ORIÓN AI
orion-settings	Preferencias

Reglas
- Cada módulo tendrá responsabilidades definidas.
- Los módulos se comunicarán mediante interfaces documentadas.
- Los fallos de un módulo no deben derribar todo el sistema.
- El shell tendrá una ruta de recuperación.
- La interfaz funcionará sin conexión a Internet.

6. ORIÓN AI — Inteligencia artificial integrada
ORIÓN AI será uno de los componentes estratégicos del ecosistema.

No será simplemente un chatbot colocado dentro del escritorio.

Será un asistente capaz de interactuar con las funciones autorizadas del sistema operativo.
6.1 Arquitectura
ORIÓN AI

Interfaz del asistente


ORION AI SERVICE

Planificación · Contexto · Permisos · Auditoría


Modelo local
IA en el dispositivo

Modelo remoto
Servicios externos



APIs autorizadas de ORION OS

Archivos · Aplicaciones · Configuración · Sistema


6.2 Capacidades previstas
ORIÓN AI podrá:
- Buscar archivos.
- Organizar documentos.
- Abrir aplicaciones.
- Ayudar a configurar el sistema.
- Investigar información.
- Explicar errores.
- Ejecutar tareas autorizadas.
- Ayudar a programar.
- Administrar servicios.
- Asistir en tareas de mantenimiento.
6.3 Seguridad de la IA
La IA no tendrá acceso ilimitado al sistema.

Se implementará un modelo de permisos por capacidad:
- Lectura de archivos.
- Escritura de archivos.
- Ejecución de tareas.
- Acceso a red.
- Administración del sistema.
Las operaciones peligrosas exigirán autorización explícita.

Nunca se ejecutará directamente una respuesta del modelo como comando de terminal sin validación, aislamiento y consentimiento.

El sistema operativo deberá funcionar aunque ORIÓN AI esté desactivado.

7. Servicios propios de ORION OS
Se desarrollarán servicios independientes:
Servicio	Función
orion-firstboot	Configuración inicial
orion-update	Actualizaciones
orion-hardware	Detección de hardware
orion-power	Administración energética
orion-network-ui	Interfaz de red
orion-crash-report	Diagnóstico de fallos
orion-session	Gestión de sesión
orion-settings-daemon	Preferencias

Cada servicio tendrá:
- API documentada.
- Pruebas.
- Registro de errores.
- Gestión de permisos.
- Recuperación ante fallos cuando aplique.
La telemetría estará desactivada por defecto.

8. Seguridad del sistema
La seguridad será una característica estructural.
Controles principales
- Secure Boot, sujeto a validación.
- Actualizaciones autenticadas.
- AppArmor.
- nftables.
- Cifrado de disco opcional.
- PolicyKit.
- Separación de privilegios.
- Protección de credenciales.
- Auditoría de operaciones sensibles.
Seguridad de distribución
Cada versión publicable incluirá:
- Manifiesto de paquetes.
- SBOM.
- Hashes.
- Firmas digitales.
- Registro de cambios.
- Vulnerabilidades conocidas y mitigaciones.
Se incorporarán builds reproducibles progresivamente.

9. ORION Desktop y ORION Server
Ambos perfiles utilizarán la misma base.










ORION Desktop
- Interfaz gráfica.
- ORION Shell.
- Audio y Bluetooth.
- Aplicaciones.
- IA integrada.
- Herramientas de recuperación.











ORION Server
- Sin GUI por defecto.
- SSH opcional.
- Firewall.
- Servicios web.
- Bases de datos.
- Administración remota.


La diferencia estará en los paquetes y servicios instalados, no en mantener dos sistemas independientes.

10. Instalador y recuperación
ORION OS tendrá un instalador propio en experiencia e identidad visual, reutilizando un backend probado.
Flujo de instalación
1. Selección de idioma.
2. Distribución del teclado.
3. Conexión de red opcional.
4. Selección Desktop o Server.
5. Selección de disco.
6. Particionado.
7. Cifrado opcional.
8. Creación de usuario.
9. Resumen de instalación.
10. Confirmación.
11. Instalación.
12. Reinicio.
Reglas críticas
La instalación por defecto reemplazará el sistema operativo existente, según la decisión tomada para el proyecto.

Por eso:
- Se identificará claramente el disco seleccionado.
- Se mostrará modelo y capacidad.
- Se explicará qué datos serán eliminados.
- Se exigirá confirmación explícita.
- Se evitarán selecciones ambiguas.
El dual boot solo se incorporará después de validar la preservación de particiones y los mecanismos de recuperación.
Recuperación
El medio Live deberá permitir:
- Diagnóstico de discos.
- Diagnóstico de red.
- Revisión de registros.
- Reparación del arranque.
- Recuperación del sistema cuando sea técnicamente posible.

11. Sistema de actualizaciones
Las actualizaciones se dividirán en tres grupos:
1. Base Linux.
2. Componentes propios de ORION.
3. Aplicaciones del usuario.
Características
- Actualizaciones firmadas.
- Verificación de integridad.
- Comprobación de espacio disponible.
- Registro de versiones.
- Canales Stable y Testing.
- Recuperación ante fallos.
El rollback no se anunciará como característica hasta implementar y probar el mecanismo. ext4 por sí solo no proporciona snapshots transaccionales.

12. Compatibilidad de aplicaciones
ORION OS buscará ofrecer un ecosistema amplio de aplicaciones.
Tecnología	Uso
DEB	Componentes del sistema
Flatpak	Aplicaciones de terceros
AppImage	Alternativa opcional
XWayland	Aplicaciones X11
Wine	Compatibilidad Windows opcional
Proton	Compatibilidad de juegos opcional

No se prometerá compatibilidad universal con software Windows.
Navegador
Se integrará un navegador existente basado en Chromium o Firefox después de evaluar seguridad, rendimiento, licencias y mantenimiento.

No se construirá un motor de navegador propio para la primera versión.
Android
La ejecución de aplicaciones Android queda fuera del alcance inicial de ORION OS 1.0.

13. Rendimiento y accesibilidad
No se establecerán cifras de rendimiento sin pruebas reales.

Se medirán:
- RAM en reposo.
- CPU en reposo.
- Tiempo de arranque.
- Tiempo de apertura de aplicaciones.
- Consumo energético.
- Fluidez gráfica.
- Tiempo de actualización.
Accesibilidad
- Navegación por teclado.
- Lectores de pantalla.
- Alto contraste.
- Escalado de texto e interfaz.
- Foco visible.
- Animaciones desactivables.
- Controles accesibles.

14. Arquitectura de desarrollo y repositorios
Tecnologías candidatas
Área	Tecnología
Interfaz	C++ / Qt 6 / QML
Servicios	C++ o Rust
Construcción	CMake / Ninja
Paquetes	DEB
CI	GitHub Actions o runner propio
Virtualización	QEMU / KVM
Pruebas finales	Hardware físico

Estructura inicial
orion-os/
│
├── docs/
│   ├── architecture/
│   ├── decisions/
│   ├── security/
│   ├── testing/
│   └── release/
│
├── platform/
│   ├── base-image/
│   ├── boot/
│   ├── installer/
│   └── recovery/
│
├── desktop/
│   ├── shell/
│   ├── topbar/
│   ├── dock/
│   ├── launcher/
│   ├── files/
│   ├── control-center/
│   └── notifications/
│
├── services/
│   ├── firstboot/
│   ├── update/
│   ├── hardware/
│   ├── power/
│   └── session/
│
├── ai/
│   ├── service/
│   ├── providers/
│   └── permissions/
│
├── server/
│   └── profiles/
│
├── packaging/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── installer/
│   ├── hardware/
│   └── security/
│
└── tools/


Reglas de ingeniería
- Revisiones de código obligatorias.
- Pruebas unitarias.
- Pruebas de integración.
- Análisis estático.
- Escaneo de dependencias.
- Versiones fijadas.
- Artefactos de CI trazables.
- Documentación de decisiones arquitectónicas.
Una fase no estará terminada simplemente porque el código compile. Debe cumplir sus criterios de aceptación y pruebas.

15. Definición de ORION OS 1.0
ORION OS 1.0 estará listo para publicarse cuando cumpla los siguientes requisitos.
Instalación
- ISO instalable en hardware x86-64 UEFI soportado.
- Instalación Desktop.
- Instalación Server.
- Confirmaciones destructivas correctas.
- Arranque y recuperación probados.
Escritorio
- Wayland estable.
- ORION Shell funcional.
- Barra superior.
- Dock.
- Launcher.
- Explorador de archivos.
- Centro de control.
- Notificaciones.
- Red y audio.
- Bluetooth compatible.
- Suspensión y reanudación.
- Múltiples monitores.
- Escalado de pantalla.
Server
- Instalación mínima.
- Administración remota.
- Firewall.
- Actualizaciones de seguridad.
Seguridad
- Actualizaciones verificadas.
- SBOM.
- Hashes.
- Sin vulnerabilidades críticas conocidas sin mitigación.
- Recuperación probada.
Publicación
- ISO.
- Firmas y checksums.
- Notas de versión.
- Lista de hardware probado.
- Limitaciones conocidas.
- Manual de instalación y recuperación.

16. Decisiones arquitectónicas pendientes de validación
Estas decisiones no deben darse por definitivas hasta tener pruebas técnicas:
Decisión	Estado
Base Ubuntu 26.04 LTS	Candidata
KWin como compositor	Pendiente de prototipo
Qt 6 / QML	Candidata principal
ext4	Propuesta inicial
Secure Boot	Pendiente de validación
Estrategia de rollback	Pendiente
Backend del instalador	Pendiente de selección final
API de ORIÓN AI	Pendiente de especificación
Matriz de GPU	Pendiente de pruebas


17. Regla de cierre del proyecto
La prioridad de ORION OS no será acumular funciones, sino construir una plataforma que funcione de manera confiable.

Cada componente deberá tener:
- Una responsabilidad clara.
- Una arquitectura definida.
- Interfaces documentadas.
- Pruebas reproducibles.
- Criterios de aceptación.
- Documentación técnica.
ORION OS debe construirse como un sistema operativo completo, no como una colección de aplicaciones independientes.

La arquitectura maestra es la referencia central para las decisiones de ingeniería, la organización de repositorios, el desarrollo con Cursor y las pruebas de cada fase.

Siguiente etapa técnica
Una vez aprobada esta arquitectura, el siguiente documento debe ser el Plan Maestro de Implementación de ORION OS, que convertirá esta arquitectura en fases ejecutables para Cursor:
1. Preparación de repositorios y entorno.
2. Construcción de la imagen base.
3. Arranque y sesión gráfica.
4. Prototipo de ORION Shell.
5. Servicios del sistema.
6. Instalador.
7. ORIÓN AI.
8. Perfil Server.
9. Seguridad y actualizaciones.
10. Pruebas integrales y primera versión publicable.
La arquitectura queda como referencia propuesta; todavía no significa que ORION OS esté implementado ni que sus componentes hayan superado las pruebas.