# ORION OS — FASE 3
## Instalador y endurecimiento de seguridad

**Proyecto:** ORION OS  
**Fase:** 3 de 10  
**Especificación:** 1.0  
**Objetivo:** desarrollar un mecanismo de instalación UEFI verificable y establecer una configuración inicial de seguridad para ORION OS.

---

# 1. INSTRUCCIÓN PRINCIPAL

Actúa como ingeniero principal de sistemas Linux, instaladores y seguridad del sistema operativo.

Debes implementar la Fase 3 sobre el repositorio existente de ORION OS.

Antes de modificar cualquier archivo:

1. Inspecciona el repositorio completo.
2. Identifica el commit actual.
3. Comprueba que el árbol Git esté limpio.
4. Lee la arquitectura maestra.
5. Inspecciona el sistema base construido en la Fase 2.
6. Identifica cómo se genera actualmente la imagen.
7. Inspecciona los scripts de construcción y pruebas.
8. Ejecuta los validadores existentes.
9. Documenta las capacidades reales y las limitaciones.

No reconstruyas componentes que ya funcionan sin una razón técnica demostrable.

No cambies silenciosamente las decisiones arquitectónicas.

No ejecutes operaciones destructivas sobre discos físicos.

---

# 2. OBJETIVO A: INSTALADOR ORION OS

Investiga y evalúa:

- Subiquity.
- Curtin.
- GRUB.
- UEFI.
- GPT.
- ext4.
- LUKS2.
- cloud-init, si resulta necesario.

Determina qué componentes pueden reutilizarse de forma segura para instalar ORION OS.

No crees un particionador propio.

La identidad visual del instalador podrá desarrollarse posteriormente, pero primero debe existir un proceso de instalación técnicamente fiable.

## 2.1 Requisitos de instalación

El instalador deberá contemplar:

- Detección de arranque UEFI.
- Detección de discos.
- Identificación del modelo y capacidad del disco seleccionado.
- Esquema GPT.
- Partición EFI.
- Partición raíz.
- Instalación del sistema base.
- Configuración de GRUB.
- Creación del usuario inicial.
- Configuración del hostname ORION.
- Configuración de red cuando corresponda.
- Reinicio posterior a la instalación.
- Verificación del primer arranque.

## 2.2 Protección contra operaciones destructivas

REGLA OBLIGATORIA:

Las pruebas automatizadas utilizarán exclusivamente discos virtuales desechables.

Antes de una instalación destructiva, el instalador debe:

1. Mostrar el disco seleccionado.
2. Mostrar modelo y capacidad.
3. Mostrar las particiones que serán modificadas.
4. Explicar que los datos existentes serán eliminados.
5. Solicitar confirmación explícita.
6. Rechazar selecciones ambiguas.

No permitir que un disco sea seleccionado automáticamente para borrado sin consentimiento explícito.

No ejecutar instalaciones reales en el equipo del usuario.

---

# 3. OBJETIVO B: ESQUEMA DE PARTICIONES

Implementar y documentar un esquema inicial compatible con UEFI.

Esquema de referencia:

- GPT.
- Partición EFI FAT32.
- Partición raíz ext4.
- Swap según evaluación técnica.

Documentar tamaños mínimos y recomendaciones.

No asumir que existe un tamaño universal adecuado.

Evaluar LUKS2 como opción de cifrado de la instalación.

Si el cifrado no está completamente implementado, debe aparecer como pendiente y no como característica disponible.

No declarar compatibilidad con Secure Boot sin pruebas de cadena de confianza, firma y arranque.

---

# 4. OBJETIVO C: ENDURECIMIENTO DE SEGURIDAD

Preparar una configuración de seguridad inicial.

## 4.1 AppArmor

- Comprobar disponibilidad.
- Configurar el servicio.
- Verificar perfiles activos.
- Documentar perfiles existentes.
- Evitar activar perfiles incompletos que puedan romper servicios esenciales.

## 4.2 Firewall

Evaluar nftables.

Establecer una política inicial de mínimo privilegio.

Para Desktop:
- No abrir servicios de red innecesarios.
- Permitir únicamente tráfico requerido.
- Documentar reglas y excepciones.

Para Server:
- Política restrictiva de entrada.
- SSH deshabilitado por defecto o sujeto a configuración explícita.
- Documentar puertos y servicios habilitados.

No bloquear conexiones necesarias para el funcionamiento normal.

## 4.3 Privilegios

Evaluar Polkit y sudo.

- Separar usuario normal y administrador.
- Evitar ejecutar aplicaciones gráficas como root.
- No almacenar contraseñas en texto plano.
- Documentar los permisos administrativos.

## 4.4 Actualizaciones

Verificar:

- Repositorios autenticados.
- Verificación de firmas.
- Gestión de actualizaciones de seguridad.
- Tratamiento de errores.
- Registro de operaciones.

No implementar actualizaciones automáticas destructivas.

No afirmar que existe rollback si todavía no está implementado y probado.

## 4.5 Servicios

Inspeccionar servicios habilitados.

Identificar:
- Servicios esenciales.
- Servicios opcionales.
- Servicios innecesarios.
- Servicios que dependen de Desktop.
- Servicios que dependen de Server.

No deshabilitar servicios basándose únicamente en listas genéricas de optimización.

---

# 5. PERFILES DESKTOP Y SERVER

Preparar dos configuraciones de seguridad diferenciadas.

## Desktop

- Experiencia de escritorio prevista.
- Firewall habilitado.
- AppArmor activo cuando los perfiles sean compatibles.
- Administración con privilegios controlados.
- Actualizaciones autenticadas.
- Sin servicios de servidor innecesarios.

## Server

- Sin entorno gráfico por defecto.
- Firewall restrictivo.
- SSH configurable.
- Servicios mínimos.
- Administración remota documentada.
- Actualizaciones autenticadas.

No es necesario construir todavía el escritorio de ORION ni todas las aplicaciones del servidor.

---

# 6. PRUEBAS AUTOMATIZADAS

Crear pruebas para:

1. Validación del esquema GPT.
2. Presencia de la partición EFI.
3. Presencia del sistema raíz.
4. Integridad del sistema instalado.
5. Configuración de GRUB.
6. Detección de arranque UEFI.
7. Usuario inicial.
8. Hostname.
9. Estado de AppArmor.
10. Estado del firewall.
11. Servicios habilitados.
12. Verificación de paquetes y firmas.

Las pruebas deben distinguir:

- PASS.
- FAIL.
- BLOCKED.
- SKIPPED.

Un test omitido no se debe contabilizar como aprobado.

## 6.1 Prueba E2E

Ejecutar el siguiente recorrido en QEMU:

1. Crear un disco virtual desechable.
2. Iniciar el entorno de instalación mediante UEFI.
3. Seleccionar el disco virtual.
4. Ejecutar el instalador.
5. Completar la instalación.
6. Reiniciar la máquina virtual.
7. Arrancar desde el disco instalado.
8. Comprobar GRUB.
9. Comprobar el kernel.
10. Comprobar systemd.
11. Comprobar la consola de inicio de sesión.
12. Comprobar los controles básicos de seguridad.

Guardar logs completos.

No utilizar únicamente la detección de texto para afirmar que toda la instalación funciona.

---

# 7. AUTOMATIZACIÓN Y REPRODUCIBILIDAD

Integrar la fase con:

- tools/testing/run-checks.sh
- tools/testing/run-checks.cmd
- tools/testing/validate_repo.py
- La suite de pruebas existente.

No romper las validaciones anteriores.

Crear scripts de instalación y pruebas que:

- Tengan códigos de salida fiables.
- Registren stdout y stderr.
- Detecten dependencias ausentes.
- Rechacen discos físicos.
- Utilicen nombres y rutas explícitas.
- Permitan reproducir los resultados.

La instalación de paquetes o dependencias debe estar documentada.

No ejecutar scripts remotos sin inspeccionarlos.

---

# 8. DOCUMENTACIÓN OBLIGATORIA

Crear o actualizar:

- docs/architecture/INSTALLER-ARCHITECTURE.md
- docs/architecture/SECURITY-ARCHITECTURE.md
- docs/development/INSTALLATION-GUIDE.md
- docs/development/SECURITY-TESTING.md
- docs/decisions/ADR-0002-installer.md
- docs/decisions/ADR-0003-security-baseline.md

Documentar decisiones, limitaciones y características pendientes.

---

# 9. CRITERIOS DE ACEPTACIÓN

La Fase 3 no puede declararse terminada hasta que:

1. Exista un método de instalación documentado.
2. El entorno de instalación arranque en UEFI.
3. El disco virtual pueda instalar ORION OS.
4. El sistema instalado arranque nuevamente.
5. GRUB funcione.
6. El usuario inicial pueda iniciar sesión.
7. El sistema de archivos sea verificable.
8. Las configuraciones de seguridad estén comprobadas.
9. Los perfiles Desktop y Server estén documentados.
10. Las pruebas automatizadas funcionen.
11. Las validaciones de las fases anteriores sigan pasando.
12. Exista un informe de auditoría con evidencias.

Si el instalador solamente inicia, pero no completa la instalación, la fase no está aprobada.

Si el sistema instala, pero no arranca desde el disco instalado, la fase no está aprobada.

Si una característica de seguridad está configurada pero no comprobada, no se puede declarar implementada.

---

# 10. RESTRICCIONES

- No modificar discos físicos.
- No ejecutar instalaciones reales.
- No borrar datos del usuario.
- No sustituir Ubuntu sin justificación.
- No crear un particionador propio.
- No prometer Secure Boot sin validación.
- No prometer cifrado si no funciona.
- No declarar rollback inexistente.
- No romper las fases anteriores.
- No ocultar errores ni pruebas omitidas.

---

# 11. INFORME FINAL

Entregar:

1. Diagnóstico inicial.
2. Arquitectura elegida para el instalador.
3. Componentes reutilizados.
4. Archivos creados y modificados.
5. Esquema de particiones.
6. Configuración de seguridad.
7. Pruebas ejecutadas.
8. Evidencias de instalación.
9. Evidencias del segundo arranque.
10. Resultados de la suite completa.
11. Pruebas omitidas y sus motivos.
12. Problemas encontrados.
13. Riesgos pendientes.
14. Veredicto de aceptación.

Clasificar cada criterio:

- PASS.
- FAIL.
- BLOCKED.
- SKIPPED.

**REGLA FINAL: ORION OS debe instalarse realmente en un disco virtual y arrancar desde él. No confundir un instalador que inicia con un sistema operativo instalado correctamente.**