# ORION OS — FASE 2
## Orden maestra: construcción del sistema base Linux

**Proyecto:** ORION OS  
**Fase:** 2 de 10  
**Nombre técnico:** Linux Base System  
**Versión de especificación:** 1.0  
**Estado:** Autorizada para implementación  
**Plataforma inicial:** x86-64 / UEFI  
**Distribución base propuesta:** Ubuntu 26.04 LTS (Resolute Raccoon)

---

# 1. MISIÓN

Construir el primer sistema ORION OS funcional sobre una base Linux mantenida.

El resultado debe ser una imagen de disco arrancable mediante UEFI en QEMU, con:

- Kernel Linux.
- Initramfs.
- GRUB EFI.
- systemd.
- Sistema de archivos raíz.
- Configuración de red básica.
- Gestión de usuarios preparada.
- Paquetes esenciales.
- Identidad inicial de ORION OS.
- Herramientas de diagnóstico.
- Proceso de construcción automatizado.

El sistema debe arrancar sin depender de una instalación previa de Ubuntu en la máquina virtual.

No construir todavía el escritorio ORION, el compositor, el shell gráfico ni el instalador definitivo.

---

# 2. REGLAS PREVIAS OBLIGATORIAS

Antes de comenzar:

1. Inspeccionar todo el repositorio existente.
2. Leer MASTER-ARCHITECTURE.md y los ADR existentes.
3. Revisar el resultado de la Fase 1.
4. Confirmar el commit inicial c1eef2c o el historial equivalente.
5. Revisar git status.
6. Detectar si Git tiene configurado el autor "Tu Nombre".

Si el autor sigue siendo un placeholder:
- No inventar nombre ni correo.
- No modificar la identidad por cuenta propia.
- Solicitar al usuario los datos necesarios antes de realizar nuevos commits.

No sobrescribir documentos válidos de la Fase 1.

No publicar ni subir código sin autorización.

---

# 3. DECISIÓN DE DISTRIBUCIÓN BASE

Adoptar Ubuntu 26.04 LTS como distribución base inicial, sujeto a comprobar su disponibilidad y compatibilidad real con las herramientas de construcción.

Identidad de la distribución:
- Nombre: ORION OS.
- Base: Ubuntu.
- Codename de base: resolute.
- Arquitectura inicial: amd64.
- Gestor de paquetes: APT/dpkg.
- Init: systemd.
- Arranque: UEFI.
- Bootloader inicial: GRUB EFI.
- Sistema de archivos inicial: ext4.
- Kernel: paquete Linux mantenido por Ubuntu.

No instalar Ubuntu Desktop.
No instalar GNOME.
No instalar KDE Plasma.
No instalar una distribución completa y después intentar eliminar todos sus componentes gráficos.

Construir una raíz mínima desde los paquetes necesarios.

Antes de seleccionar la herramienta de bootstrap:
- Verificar soporte de Ubuntu 26.04.
- Evaluar debootstrap y mmdebstrap.
- Evaluar el uso de un root filesystem oficial de Ubuntu.
- Comparar reproducibilidad, mantenimiento y complejidad.
- Documentar la decisión en un ADR.

No utilizar una herramienta incompatible solamente para seguir la especificación.

Si ninguna herramienta disponible soporta correctamente la distribución, detener esa parte y presentar el problema con evidencia.

---

# 4. ARQUITECTURA DEL SISTEMA BASE

Separar el sistema en las siguientes capas:

## 4.1 Boot layer

Responsabilidades:
- Inicialización UEFI.
- GRUB EFI.
- Selección del kernel.
- Carga del initramfs.
- Transferencia del control al kernel.

Configurar:
- Entrada UEFI para ORION OS.
- Kernel Linux.
- Initramfs.
- Parámetros de arranque documentados.
- Consola de diagnóstico.

No prometer compatibilidad Secure Boot todavía. Dejar su implementación y validación para una etapa posterior.

## 4.2 Kernel layer

Utilizar inicialmente el kernel mantenido por Ubuntu.

Configurar y verificar:
- Arquitectura amd64.
- Soporte UEFI.
- ACPI.
- PCI.
- USB.
- SATA/NVMe.
- Ext4.
- Networking.
- Drivers virtuales para QEMU.

No modificar código fuente del kernel sin una necesidad demostrada.

Registrar:
- Versión exacta del kernel.
- Paquete de origen.
- Configuración disponible.
- Módulos relevantes.
- Parámetros de arranque.

No afirmar que todos los dispositivos Intel, AMD y NVIDIA funcionan hasta validarlos en hardware real.

## 4.3 Initramfs

Preparar initramfs con:
- Drivers necesarios para detectar el disco.
- Soporte de ext4.
- Soporte de almacenamiento virtual.
- Mecanismo de montaje de root.
- Herramientas de diagnóstico de emergencia.

Validar que el kernel pueda montar la raíz y continuar el arranque.

## 4.4 Init y servicios

Usar systemd.

Preparar:
- systemd.
- udev.
- journald.
- systemd-logind.
- systemd-resolved cuando corresponda.
- getty para consola.
- NetworkManager para gestión de red inicial.

Los servicios deben tener responsabilidades claras.

No activar servicios innecesarios.

No iniciar SSH por defecto.

No crear servicios que simulen funcionalidades todavía inexistentes.

## 4.5 Sistema de archivos

Crear una imagen de disco virtual con:

- Tabla de particiones GPT.
- Partición EFI FAT32.
- Partición raíz ext4.

Propuesta inicial:
- Disco virtual: 16 GiB.
- Partición EFI: 512 MiB.
- Partición raíz: espacio restante.

Estos tamaños deben ser configurables.

Preparar:
- /etc/fstab.
- Identificadores UUID.
- Montaje correcto de EFI.
- Permisos adecuados.
- Configuración de puntos de montaje.

No modificar discos físicos del usuario.

Todas las operaciones de particionado deben ejecutarse exclusivamente sobre archivos de imagen de prueba.

---

# 5. PAQUETES DEL SISTEMA

Crear un manifiesto de paquetes esenciales.

Evaluar como mínimo:

- base-files.
- systemd.
- systemd-sysv.
- udev.
- dbus.
- sudo.
- ca-certificates.
- locales.
- tzdata.
- initramfs-tools.
- grub-efi-amd64.
- grub2-common.
- linux-image-generic.
- NetworkManager.
- iproute2.
- iputils-ping.
- util-linux.
- e2fsprogs.
- dosfstools.
- nano o editor de diagnóstico equivalente.

Los nombres y la disponibilidad exacta deben comprobarse en Ubuntu 26.04.

No asumir que todos los paquetes mantienen el mismo nombre entre versiones.

No instalar aplicaciones de escritorio en esta fase.

Crear un manifiesto separado para:
- Paquetes base obligatorios.
- Paquetes de diagnóstico.
- Paquetes opcionales.

Registrar las versiones efectivamente instaladas.

No incluir contraseñas, tokens ni credenciales en los manifiestos.

---

# 6. IDENTIDAD DE ORION OS

Preparar la identidad inicial:

/etc/os-release

Debe identificar ORION OS y registrar que su base técnica procede de Ubuntu.

Crear:
- Nombre de producto.
- Versión de desarrollo.
- Identificador de distribución.
- Identificador de versión.
- Información de soporte.
- Información de la base.

No falsificar la procedencia de paquetes ni eliminar los avisos legales y de copyright de los componentes originales.

No utilizar marcas registradas de Ubuntu de una forma que sugiera una certificación o aprobación inexistente.

La identidad visual y el branding completo corresponden a fases posteriores.

---

# 7. CONSTRUCCIÓN AUTOMATIZADA

Implementar un proceso reproducible de construcción.

Ubicación sugerida:

platform/system-base/
  README.md
  config/
    packages-base.txt
    packages-diagnostics.txt
    os-release.in/
  scripts/
    bootstrap-rootfs.sh
    configure-rootfs.sh
    install-kernel.sh
    configure-initramfs.sh
    configure-bootloader.sh
    create-disk-image.sh

tools/build/
  build-base-image.sh

tools/testing/
  test-base-image.sh

tests/
  integration/
    test-base-layout.py
    test-base-manifest.py

Adaptar la estructura si el repositorio ya tiene convenciones mejores.

El proceso debe permitir:

1. Comprobar dependencias del host.
2. Descargar paquetes de fuentes configuradas.
3. Crear root filesystem.
4. Instalar paquetes.
5. Configurar identidad.
6. Configurar usuarios y permisos.
7. Configurar systemd.
8. Configurar red.
9. Preparar initramfs.
10. Crear imagen de disco.
11. Crear GPT.
12. Formatear EFI y root.
13. Instalar GRUB EFI.
14. Verificar archivos y configuraciones.
15. Generar manifiesto de construcción.

Cada etapa debe devolver un código de error correcto.

Si una operación falla, no continuar como si hubiera terminado correctamente.

Implementar limpieza segura de archivos temporales.

No ejecutar comandos destructivos sobre dispositivos físicos.

---

# 8. REPRODUCIBILIDAD Y CADENA DE SUMINISTRO

El sistema de construcción debe registrar:

- Distribución base.
- Codename.
- Arquitectura.
- Fuentes APT.
- Versiones de paquetes.
- Herramienta de bootstrap.
- Versiones de herramientas del host.
- Fecha y parámetros de construcción.
- Hash SHA-256 del artefacto final.

Fijar las entradas de construcción tanto como sea posible.

No afirmar que una imagen es bit-for-bit reproducible si no se ha demostrado mediante construcciones independientes y comparación de hashes.

No utilizar descargas sin verificar procedencia e integridad.

No ejecutar scripts externos descargados sin inspección.

Preparar documentación para una futura estrategia de snapshots de repositorios.

---

# 9. ARRANQUE EN QEMU

Preparar un procedimiento de arranque virtual con firmware UEFI.

Usar:
- QEMU.
- OVMF.
- Disco virtual generado.
- CPU virtual x86-64.
- Memoria configurable.
- Consola serial de diagnóstico.

Configurar un perfil de prueba inicial:
- 2 vCPU.
- 4 GiB de RAM.
- Disco virtual de 16 GiB.
- Firmware UEFI.
- Red virtual opcional.

No exigir aceleración KVM si el entorno no la soporta.

Documentar alternativas según el sistema anfitrión.

Si el entorno de desarrollo es Windows:
- Inspeccionar si existe WSL2.
- Comprobar compatibilidad de montaje y chroot.
- Comprobar disponibilidad de QEMU y OVMF.
- Si WSL2 no permite construir o probar correctamente, utilizar una máquina virtual Linux dedicada.
- No asumir que WSL2 equivale a un arranque UEFI de hardware físico.

El sistema debe llegar a una consola de inicio de sesión sin entrar en emergency mode.

No habilitar autologin ni contraseñas predeterminadas inseguras.

No dejar la cuenta root con contraseña conocida.

---

# 10. CONFIGURACIÓN DE RED

Implementar conectividad básica de red.

Requisitos:
- NetworkManager instalado y funcional.
- Interfaz de red detectada.
- DHCP configurable.
- Resolución DNS.
- Herramientas de diagnóstico.
- Estado de conexión consultable.

Verificar conectividad en el entorno virtual cuando la red esté disponible.

No asumir que una prueba de ping aislada demuestra toda la funcionalidad de red.

Documentar cualquier limitación del entorno de pruebas.

---

# 11. SEGURIDAD INICIAL

Implementar medidas mínimas:

- Cuenta root bloqueada para acceso directo por contraseña.
- No incluir contraseñas predeterminadas.
- Permisos correctos en archivos críticos.
- Servicios innecesarios desactivados.
- Repositorios APT oficiales y autenticados.
- Verificación de paquetes.
- Firewall preparado para configuración posterior.
- Registro de eventos del sistema.
- Separación entre privilegios de usuario y administrador.

No implementar todavía una arquitectura de seguridad completa.

No habilitar operaciones administrativas automáticas sin autorización.

No implementar actualizaciones automáticas destructivas.

---

# 12. PRUEBAS OBLIGATORIAS

Crear pruebas para comprobar:

## A. Root filesystem
- Existe /etc/os-release.
- Identidad ORION OS correcta.
- Existe /sbin/init.
- systemd está instalado.
- Kernel disponible.
- Initramfs generado.
- Manifiesto de paquetes válido.

## B. Disco virtual
- Tabla GPT válida.
- Partición EFI presente.
- Partición raíz presente.
- Sistema FAT32 correcto.
- Sistema ext4 correcto.
- UUID disponibles.
- fstab consistente.

## C. Bootloader
- GRUB EFI instalado.
- Archivos EFI presentes.
- Configuración apunta al kernel correcto.
- Initramfs referenciado correctamente.

## D. Arranque
- QEMU inicia con firmware UEFI.
- GRUB aparece o el arranque se realiza correctamente.
- Kernel inicia.
- systemd alcanza el objetivo multi-user.
- No hay emergency mode.
- Aparece el prompt de inicio de sesión.

## E. Servicios
- systemd operativo.
- udev operativo.
- journald operativo.
- getty disponible.
- NetworkManager instalado y activo cuando corresponda.

## F. Seguridad
- No existen contraseñas predeterminadas.
- root está bloqueado para login directo.
- No se encuentran secretos en los artefactos.
- No hay servicios remotos habilitados sin necesidad.

No sustituir las pruebas de arranque por comprobaciones de archivos.

---

# 13. INTEGRACIÓN CONTINUA

Ampliar la CI de GitHub creada en la Fase 1.

En las ejecuciones normales:
- Validar scripts.
- Validar manifiestos.
- Ejecutar pruebas unitarias.
- Ejecutar análisis estático.
- Validar documentación.

La construcción completa de imágenes puede ejecutarse manualmente o en un workflow separado.

No bloquear cada pull request con una construcción pesada si no aporta una validación útil.

No publicar imágenes automáticamente.

No subir imágenes de disco a releases sin autorización.

---

# 14. DOCUMENTACIÓN OBLIGATORIA

Crear o actualizar:

docs/architecture/BASE-SYSTEM-ARCHITECTURE.md

docs/development/BASE-SYSTEM-BUILD.md

docs/development/QEMU-TESTING.md

docs/security/BASE-SYSTEM-SECURITY.md

docs/decisions/ADR-0002-linux-base.md

platform/system-base/README.md

Documentar:
- Decisiones.
- Herramientas.
- Dependencias.
- Versiones.
- Procedimiento de construcción.
- Procedimiento de arranque.
- Limitaciones.
- Problemas conocidos.
- Pruebas realizadas.

---

# 15. RESTRICCIONES DE ALCANCE

No construir:
- ORION Shell.
- ORION Dock.
- ORION Launcher.
- ORION Files.
- Centro de control gráfico.
- Compositor personalizado.
- Navegador ORION.
- Asistente ORIÓN AI.
- Instalador USB definitivo.
- Gestor gráfico de actualizaciones.
- Kernel personalizado desde cero.

No instalar ORION OS en el disco físico del usuario.

No modificar particiones reales.

No realizar operaciones de escritura sobre discos físicos.

No publicar ni distribuir imágenes sin autorización.

---

# 16. CRITERIOS DE ACEPTACIÓN

La fase solo se acepta si:

1. Existe un proceso automatizado de construcción.
2. La raíz Linux se genera correctamente.
3. El kernel está instalado.
4. El initramfs está generado.
5. La imagen de disco tiene GPT válida.
6. La partición EFI funciona.
7. La raíz ext4 funciona.
8. GRUB EFI está instalado correctamente.
9. El sistema arranca mediante UEFI en QEMU.
10. systemd alcanza multi-user.target.
11. El sistema llega al prompt de inicio de sesión.
12. No se entra en emergency mode.
13. La identidad ORION OS está configurada.
14. Las pruebas automatizadas pasan.
15. La documentación está completa.
16. Los riesgos y limitaciones están registrados.

Clasificar cada criterio como:

- PASS
- FAIL
- BLOCKED
- NOT APPLICABLE

No declarar terminada la fase si no se ha demostrado un arranque real en QEMU.

---

# 17. INFORME FINAL

Entregar:

1. Diagnóstico inicial.
2. Distribución y versión seleccionadas.
3. Justificación de la herramienta de bootstrap.
4. Árbol de archivos actualizado.
5. Manifiesto de paquetes.
6. Versiones del kernel y herramientas.
7. Procedimiento de construcción.
8. Ruta y tamaño de la imagen generada.
9. Hash SHA-256.
10. Resultado de pruebas de disco.
11. Resultado de pruebas UEFI.
12. Evidencia del arranque.
13. Resultado de pruebas systemd.
14. Resultado de pruebas de red.
15. Resultado de pruebas de seguridad.
16. Resultado de CI.
17. Problemas encontrados.
18. Deuda técnica.
19. Riesgos pendientes.
20. Veredicto final.

No inventar rutas, hashes, versiones ni resultados.

Si no se pudo ejecutar QEMU, indicar BLOCKED y explicar la causa.

**REGLA FINAL: ORION OS no se considera un sistema base funcional hasta que su imagen real arranque mediante UEFI y alcance correctamente el entorno multi-user de systemd.**
