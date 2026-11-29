# ORION OS — Arquitectura Maestra

- **Versión del documento:** 1.0 (Fase 1)
- **Estado:** propuesta congelada para desarrollo; toda decisión marcada como *pendiente* requiere prototipo y ADR antes de considerarse definitiva.
- **Fuente canónica:** `ARQUITECTURA.md` (raíz del repositorio). Este documento lo deriva sin contradecirlo y agrega el registro explícito de lo que falta validar.

## 1. Identidad del producto

ORION OS es un sistema operativo basado en Linux, con escritorio, servicios y ecosistema de aplicaciones propios. No es una personalización visual de otra distribución: la experiencia de usuario (shell, launcher, explorador, centro de control, asistente) y los servicios de plataforma son implementaciones ORION.

Dos perfiles sobre la misma base tecnológica:

| Perfil | Foco |
| --- | --- |
| ORION Desktop | Estaciones de trabajo y laptops: desarrollo, contenido, IA local/remota. |
| ORION Server | Servidores, hosting, bases de datos, infraestructura de IA, administración remota. |

## 2. Plataforma tecnológica

| Componente | Tecnología | Estado |
| --- | --- | --- |
| Arquitectura | x86-64 | Decidida (Fase 1) |
| Firmware | UEFI | Decidida (Fase 1) |
| Base Linux | Ubuntu 26.04 LTS minimal | **Candidata** — validar disponibilidad y soporte |
| Kernel | Linux (no se escribe kernel propio en fases iniciales) | Decidida |
| Init | systemd | Decidida |
| Paquetes del sistema | APT / dpkg | Decidida |
| Aplicaciones | Flatpak | Decidida |
| Arranque | GRUB | Propuesta |
| Sistema de archivos | ext4 | Propuesta |
| Red | NetworkManager | Decidida |
| Audio | PipeWire | Decidida |
| Bluetooth | BlueZ | Decidida |
| Impresión | CUPS | Decidida |

**Decisión arquitectónica fundacional:** ORION OS no desarrolla kernel propio ni gestor de paquetes propio en esta etapa. Se construye sobre componentes maduros y el valor diferencial se concentra en experiencia, servicios, integración de IA, hardware support y ciclo de actualización.

## 3. Capas del sistema

```
┌──────────────────────────────────────────────────────────────┐
│ Aplicaciones ORION / Flatpak / XWayland                       │
├──────────────────────────────────────────────────────────────┤
│ ORION Shell (Qt 6 / QML) sobre compositor Wayland (KWin*)     │
│   barra de estado · dock · launcher · explorador · control     │
├──────────────────────────────────────────────────────────────┤
│ Servicios ORION: hardware · red · energía · updates · seguridad│
│ ORIÓN AI: core · interfaces · permisos (opcional, apagable)   │
├──────────────────────────────────────────────────────────────┤
│ Servicios de plataforma Linux: systemd, D-Bus, PipeWire, NM   │
├──────────────────────────────────────────────────────────────┤
│ Base Ubuntu 26.04 LTS minimal + kernel Linux + drivers        │
└──────────────────────────────────────────────────────────────┘
* KWin es candidato, sujeto a prototipo (ver §7).
```

Reglas de capa:

1. El shell no habla con el kernel ni con drivers: consume D-Bus y APIs de servicios ORION.
2. Los servicios ORION exponen contratos versionados por D-Bus; ningún consumidor depende de detalles internos.
3. La IA nunca es un requisito de arranque ni de sesión: el sistema debe iniciar y operar completa sin ORIÓN AI.
4. La interfaz no contiene lógica de negocio: la lógica vive en C++/Rust con interfaces QML explícitas.

## 4. Subsistemas

### 4.1 Hardware y GPU
Intel (DRM + Mesa), AMD (amdgpu + Mesa/RADV), NVIDIA (propietario o módulos abiertos según generación), así como GPUs virtuales (QEMU/KVM con virtio-gpu, VMware). La compatibilidad se publica como matriz de dispositivos probados con limitaciones explícitas ([HARDWARE-COMPATIBILITY.md](HARDWARE-COMPATIBILITY.md)).

### 4.2 Escritorio
Wayland + Qt 6 / QML. Componentes de experiencia: escritorio despejado, barra superior de estado, dock flotante, launcher central, explorador de archivos propio, centro de control, notificaciones, espacios de trabajo y ORIÓN AI integrado.

### 4.3 Servicios ORION
Definidos por dominio: hardware (perfiles, energía, drivers), networking (perfiles de red, firewall de escritorio), power (gestión de batería y suspensión), updates (canales, rollback, delta), seguridad (políticas, permisos, integridad).

### 4.4 ORIÓN AI
`ai/core` (motor y orquestación), `ai/interfaces` (contratos con shell y servicios), `ai/permissions` (capacidades, consentimiento, auditoría de acciones). Principio: capacidades locales y remotas explícitamente autorizadas, con registro auditable de acciones sobre el sistema.

### 4.5 Instalador y actualizaciones
Instalador UEFI con perfiles Desktop/Server, particionado guiado y manual, verificación de integridad de imagen y recuperación. Estrategia de actualización con canales y rollback (backend del instalador y mecanismo de rollback: pendientes).

## 5. Flujo de arranque (objetivo)

1. UEFI → GRUB (Secure Boot validado o firmado) → kernel Linux + initramfs.
2. systemd levanta unidades base y servicios ORION de plataforma.
3. Gestor de sesión ORION inicia la sesión Wayland con el compositor candidato.
4. El shell ORION arranca la UI en QML y reconcilia estado por D-Bus.
5. ORIÓN AI se inicia sólo si está habilitado por el usuario.

Cada paso debe ser observable y fallar de forma recuperable; el paso 4 no debe poder bloquear la sesión gráfica.

## 6. Requisitos no funcionales

| Atributo | Criterio verificable |
| --- | --- |
| Seguridad | Secure Boot y firmas de módulos no degradados; actualizaciones verificadas; permisos de IA auditables. |
| Rendimiento | Métricas de arranque, consumo y latencia de UI medidas por fase, no estimadas. |
| Compatibilidad | Matriz pública de hardware probado; ninguna promesa sin prueba registrada. |
| Mantenibilidad | Módulos con responsabilidad única, interfaces documentadas, pruebas por componente. |
| Recuperación | Actualización fallida debe poder revertirse sin reinstalar. |
| Privacidad | IA y telemetría opt-in; sin envío de datos por defecto. |

## 7. Decisiones pendientes de validación

| Decisión | Estado | Cómo se valida |
| --- | --- | --- |
| Base Ubuntu 26.04 LTS minimal | Candidata | Verificar disponibilidad, soporte y tamaño de imagen base. |
| KWin como compositor | Prototipo Fase 4 implementado (ADR-0006) | Sesión real en QEMU/hardware: composición, multi-monitor, XWayland, HiDPI. Sin GPU en el host de desarrollo ⇒ BLOCKED. |
| Qt 6 / QML | Adoptada para el shell en Fase 4 (ADR-0006) | Medición de rendimiento y consumo del shell en hardware real. |
| ext4 como FS por defecto | Propuesta | Comparar con alternativas en instalador UEFI. |
| Secure Boot | Pendiente | Prueba de arranque firmado y firma de módulos NVIDIA. |
| Estrategia de rollback | Pendiente | Definir snapshot vs A/B vs restauración de paquetes. |
| Backend del instalador | Pendiente | Evaluación de Calamares-like vs instalador propio. |
| API de ORIÓN AI | Pendiente de especificación | Contratos en `ai/interfaces` antes de implementar core. |
| Matriz de GPU | Pendiente de pruebas | Protocolo de §HARDWARE-COMPATIBILITY aplicado por familia. |
| Idioma de servicios críticos (C++ vs Rust) | Pendiente | ADR por servicio con justificación técnica. |

## 8. Política de cambios

Ninguna decisión de esta tabla se convierte en definitiva sin: (a) prototipo o medición reproducible, (b) ADR en `docs/decisions/`, (c) revisión documentada. Cambiar la arquitectura maestra sin ADR es un error de proceso, no una decisión técnica.
