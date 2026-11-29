# ORION OS — Diseño del Sistema

- **Versión:** 1.0 (Fase 1)
- **Alcance:** diseño de componentes, interfaces y despliegue. Complementa [MASTER-ARCHITECTURE.md](MASTER-ARCHITECTURE.md); no redefine decisiones maestras.

## 1. Principio de diseño

El sistema se organiza en **componentes con responsabilidad única** que se comunican por contratos versionados. Todo componente declara:

1. Responsabilidad (qué posee y qué no).
2. Interfaz (D-Bus, biblioteca C++/Rust, o proceso con stdio).
3. Estado que administra y dónde lo persiste.
4. Modo de fallo y comportamiento degradado.
5. Criterio de aceptación verificable.

Un componente sin esos cinco puntos no entra al árbol.

## 2. Componentes y contratos

| Componente | Ruta | Responsabilidad | Interfaz prevista |
| --- | --- | --- | --- |
| Kernel y drivers | `platform/kernel` | Configuración del kernel, módulos y parámetros de arranque. | Paquete + `/etc/modprobe.d` |
| Arranque | `platform/boot` | GRUB, entradas UEFI, initramfs, verificación de Secure Boot. | Configuración de bootloader |
| Base del sistema | `platform/system-base` | Lista de paquetes base, preseed, configuración de sistema mínimo. | Metapaquetes APT |
| Paquetes | `platform/packages` | Empaquetado propio y repositorio local ORION. | Debian packaging / repo APT |
| Configuración | `platform/configuration` | Defaults del sistema, presets por perfil (desktop/server). | Archivos + drop-ins |
| Compositor | `desktop/compositor` | Composición Wayland, gestión de ventanas, XWayland. | Wayland + D-Bus |
| Shell | `desktop/shell` | Barra, dock, launcher, notificaciones, centro de control, espacios. | QML sobre C++ (`Interface` classes) |
| Aplicaciones | `desktop/applications` | Aplicaciones propias (explorador de archivos, terminal, ajustes). | Qt 6 / Flatpak |
| Temas | `desktop/themes` | Tokens visuales, iconografía, tipografía. | Recursos QML |
| Hardware | `services/hardware` | Detección, perfiles de energía, estado de dispositivos. | D-Bus `os.orion.Hardware1` |
| Redes | `services/networking` | Perfiles de red, VPN, firewall de escritorio. | D-Bus `os.orion.Networking1` (envoltura de NetworkManager) |
| Energía | `services/power` | Suspensión, batería, políticas térmicas. | D-Bus `os.orion.Power1` |
| Actualizaciones | `services/updates` | Canales, descarga, verificación, rollback. | D-Bus `os.orion.Updates1` |
| Seguridad | `services/security` | Permisos de aplicaciones, integridad, auditoría. | D-Bus `os.orion.Security1` |
| IA — core | `ai/core` | Orquestación de modelos, herramientas y contexto. | Biblioteca + servicio |
| IA — interfaces | `ai/interfaces` | Contratos entre IA, shell y servicios. | Esquemas versionados |
| IA — permisos | `ai/permissions` | Capacidades, consentimiento, registro de acciones. | D-Bus `os.orion.AI1` |
| Server | `server` | Preset de servidor: servicios, hardening, administración remota. | Metapaquetes + presets |
| Instalador | `installer` | Instalación UEFI, particionado, perfiles, recuperación. | Ejecutable + UI |

Los nombres de bus D-Bus son **propuesta de Fase 1**: se fijan por ADR antes de la primera implementación de servicios.

## 3. Flujo de datos entre UI y sistema

```
QML (shell)  ──modelos──▶  Shell C++  ──D-Bus──▶  Servicios ORION  ──▶  systemd/NM/PipeWire
     ▲                          │
     └──── señales/propiedades──┘
```

Reglas:

1. QML no ejecuta comandos de shell ni accede a archivos del sistema directamente: siempre a través de objetos C++ expuestos.
2. Cada servicio publica propiedades con cambio notificado; la UI nunca hace polling agresivo.
3. Las operaciones privilegiadas pasan por Polkit: el shell pide, el servicio valida, polkit autoriza.
4. Toda llamada D-Bus que modifica estado devuelve resultado explícito (éxito/error tipado), no sólo `void`.

## 4. Persistencia y configuración

| Dato | Ubicación | Propietario |
| --- | --- | --- |
| Configuración de sistema | `/etc/orion/` | `platform/configuration` |
| Estado de servicios | `/var/lib/orion/<servicio>/` | Servicio correspondiente |
| Preferencias de usuario | `$XDG_CONFIG_HOME/orion/` | Shell y aplicaciones |
| Logs | journald (systemd) | systemd-journald |
| Documentos de usuario | `$XDG_*` estándar (Freedesktop) | Usuario |

Regla: ningún componente escribe fuera de su ruta declarada; el formato debe ser inspeccionable (texto o binario documentado) y versionado por campo de esquema.

## 5. Logging y observabilidad

- Formato estructurado por `journald`, con `SYSLOG_IDENTIFIER=orion-<componente>`.
- Niveles: `error`, `warning`, `info`, `debug`; `debug` sólo activable por variable de entorno o archivo de configuración, nunca por defecto.
- Sin datos personales en logs por defecto; contenido de usuario se redacta.
- Métricas de arranque y de sesión medibles (`systemd-analyze`, marcas propias del shell) para criterios de rendimiento por fase.

## 6. Gestión de errores y degradación

| Fallo | Comportamiento esperado |
| --- | --- |
| Servicio ORION no disponible | Shell muestra estado degradado y reintenta con backoff; la sesión sigue usable. |
| Compositor no arranca | Fallback a sesión de recuperación documentada; nunca pantalla negra sin salida. |
| ORIÓN AI caído | El escritorio opera completo; el asistente aparece deshabilitado. |
| Actualización fallida | Rollback al estado previo verificado; el sistema no queda inarrancable. |
| Driver GPU problemático | Arranque con parámetros seguros documentados (`nomodeset` u equivalente). |

Un fallo en una capa nunca debe propagarse como corrupción de datos de usuario.

## 7. Empaquetado y despliegue

- Fase 1: repositorio monorepo, sin artefactos binarios versionados.
- Componentes del sistema: paquetes Debian bajo `packaging/`.
- Aplicaciones de usuario: Flatpak cuando el ciclo de vida sea independiente de la imagen base.
- Imágenes: construidas por pipeline reproducible (Fase 2), nunca a mano.

## 8. Fuera de alcance en Fase 1

Kernel propio, gestor de paquetes propio, shell funcional, instalador funcional, ISO, integración real de IA. Este documento define el diseño objetivo; el estado real de cada componente se declara en su `README.md` y en el roadmap.
