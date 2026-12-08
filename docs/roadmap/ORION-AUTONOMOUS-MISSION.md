# ORION OS — Misión autónoma: estado real y backlog maestro

- **Fecha de auditoría:** 2026-12-07 (revisión T3 ese mismo día: §2, §3.3, §5 y §10 actualizados)
- **HEAD auditado:** `969c325` — `notifications: comentario del clic en toast resident y tipo consistente en el test`
- **Rama:** `main` · **Árbol:** limpio (sin staged/unstaged al inicio de la auditoría)
- **Alcance de esta tarea:** auditoría y documentación. **No se modificó código funcional.**
  La revisión T3 (2026-12-07) tampoco: sólo `docs/roadmap/*.md`.
- **Regla de clasificación (heredada del brief):** una función no es IMPLEMENTADO porque exista un
  archivo QML, un botón o un commit. Se exige camino real hasta el sistema (sysfs / `/proc` /
  D-Bus / systemd / PAM / KWin) y evidencia en `docs/evidence/` o un test ejecutable que lo sostenga.

---

## 1. Estado general

El repositorio entrega hoy un **escritorio propio funcional sobre una imagen Ubuntu construida por
scripts, con compositor KWin y shell Qt 6/QML**, y una cadena de build/instalación verificada hasta
disco GPT/UEFI. Lo que no existe todavía: **ISO instalable**, **perfil servidor**, **servicios
ORION propios** (red/energía/actualizaciones/seguridad como servicios), **asistente AI** y
**actualizaciones firmadas con rollback**.

Cadena verificada de punta a punta:

```
systemd → orion-graphical.target → orion-session@ → kwin_wayland → orion-session-shell → orion-shell
```

`orion-shell` dibuja seis superficies `wlr-layer-shell`: `desktop`, `Top Bar`, `Dock`, `Overlay`,
`Toast`, `Lock`. **No hay KDE Plasma como escritorio**: KWin se usa sólo como compositor.

Distancia al objetivo de producto: el **MVP de escritorio está cerrado al ~87 % de sus 15
componentes** (13 verificados o verificados con deuda menor), pero **la plataforma alrededor del
escritorio está en ~30 %**: kernel y boot son del sistema base (no propios), no hay ISO, no hay
perfil servidor, no hay servicios de sistema ORION y no hay canal de actualización.

---

## 2. Correcciones al `DESKTOP-MVP-STATUS.md` (stale detectado)

El documento tiene fecha 2026-12-02 y quedó desactualizado por commits posteriores. Lo que se
corrigió (sólo lo sostenible con evidencia del árbol):

| Sección | Decía | Real (evidencia) | Commit que lo cambió |
|---|---|---|---|
| §2 Dock | `PARCIAL` — "sin fuente de verdad para ventanas" | La fuente existe: `Dock.qml` consume `WindowTracker` (`runningApps`, `countForApp`, `isAppActive`, `isAppMinimized`, `activateApp`), backend `src/kwinwindows.*` + `src/windowtracker.*` + script `kwin/orion-windows/`. **Cerrado en IMPLEMENTADO por T1** (2026-12-07): gate duro sobre el frame del guest con kate + konsole reales (`DOCK_ACTIVITY=SI`, `DOCK_DOTS=48`, `WINDOWS_TRACKED_MARK=1`, `T1_DOCK=CAPTURADO`). | `5ca9b44` + T1 |
| §6 Gestión de ventanas | `BLOQUEADO` — "scripting previsto, **no implementado**" | **Implementado**: proveedor dentro de KWin (`metadata.json` + `contents/code/main.js`) publicado por `org.orion.WindowTracker` sobre D-Bus; `test-kwin-script-provider` evalúa el `main.js` real en un `QJSEngine`. Queda **IMPLEMENTADO PARCIALMENTE** (falta taskbar/lista de ventanas en la Top Bar), ya no por falta de captura in-guest. | `5ca9b44` + T1 |
| §8 Notificaciones | cerrada el 2026-12-07 sólo como servidor | Toast transitorio con pila de hasta 3, acciones por notificación y `default` implícita ya entregados. `test-notifications` tiene hoy **99 checks** (el doc decía 58). | `ce1abfe`, `41fc55c`, `969c325` |
| §10 Configuración | no existía en la tabla original de 5 filas | Componente #10 con backend real (`settingsservice.*`), 21 comprobaciones y capturas en `docs/evidence/desktop-mvp/settings/`. | `3e1d787` |
| §4 Buscador | ranking literal | Nivel difuso por token (Levenshtein acotada + subsecuencia compacta), transliteración de acentos, acciones del sistema (`kind=action`) y motivo de bloqueo en la propia fila. Medido hoy: `test-applauncher` = 76 checks, 14 de acciones, 17 de acentos, 13 de difuso. | `634dd1a`, `0efb086`, `fb779f7`, `25b3ddb`, `2a05687` |
| "Evidencia y verificación" | `Ran 216 tests` (2026-12-02) | Regenerado por T3 (2026-12-07): `python -m unittest discover tests` → **`Ran 294 tests in 85.912s` / `OK (skipped=10)`** (exit=0) y suite C++ de escritorio → **392 checks, 0 fallos, `RESULTADO=PASS`**. +78 tests por `test_notifications`, `test_settings_service` y `test_layer_surface`. | varios |

**Aviso de honestidad sobre la evidencia P4/P6:** `docs/evidence/desktop-mvp/p6-dock/{frame-verify.ppm,
serial-windows.log,guest-probe.txt}` provienen de una corrida donde el guest **no tenía runtime QML**
(`PROBE: P4=SKIP no hay runtime QML`). El propio `README.md` del directorio lo aclara. **No son prueba
visual de P4**; sí lo son `tests.log` (suite C++) y la corrida headless. La captura in-guest con una
ventana real **ya existe** desde T1 (`p6-dock/dock-ventanas.png` + `in-guest/serial-c.log`), calificada
por `tools/lab/t1-dock-gate.sh`.

---

## 3. Inventario clasificado (36 ítems enumerados)

### 3.1 Conteo por categoría

Recalculado a mano el 2026-12-07 (T3) contra las dos tablas de abajo: `§3.2` = 21 ítems
(P1–P21), `§3.3` = 15 componentes. La cuenta anterior decía **42 ítems** con
`17 / 11 / 1 / 10 / 1 / 2 / 0`; esa suma no reconcilia contra lo que enumeran las tablas
(36), ni contra los estados reales: los 3 ítems que figuraban como BLOQUEADO eran el Dock
(§6 en la tabla vieja) y el par de limitaciones del laboratorio que hoy están en §6 de este
documento, no como ítems del inventario.

| Categoría | Ítems | Cuáles |
|---|---|---|
| IMPLEMENTADO Y VERIFICADO | 18 | P1, P2, P5, P9, P20 · #1, #2, #3, #4, #5, #7, #8, #10, #11, #12, #13, #14, #15 |
| IMPLEMENTADO PARCIALMENTE | 10 | P3, P7, P8, P10, P11, P12, P13, P19, P21 · #6 |
| IMPLEMENTADO SIN PRUEBA REAL | 1 | #9 (es el `PARCIAL` del `DESKTOP-MVP-STATUS.md`: mismo ítem, dos nombres) |
| PENDIENTE | 7 | P4, P6, P14, P15, P16, P17, P18 |
| BLOQUEADO | 0 | ninguno: los bloqueos transversales (taskbar, polkit, greeter, `session=DOWN`) están en §6 |
| **Total enumerado** | **36** | 21 de plataforma + 15 de escritorio |

Si se suman los cuatro bloqueos transversales de §6 como ítems, el total vuelve a 40, no a
42: el número original tenía además ítems ya absorbidos por otros. Se deja 36 y se corrige
el encabezado en vez de mantener una suma que no cierra.

### 3.2 Plataforma y sistema

| # | Componente | Estado | Evidencia / deuda |
|---|---|---|---|
| P1 | Rootfs base (debootstrap) | IMPLEMENTADO Y VERIFICADO | `tools/build/build-base-image.sh`; `tests/unit/test_build_scripts.py` |
| P2 | Imagen disco GPT/UEFI | IMPLEMENTADO Y VERIFICADO | `tools/build/build-disk-image.sh`, `tests/unit/test_disk_image.py`, evidencia `docs/evidence/phase4-verify/` |
| P3 | Kernel / boot propios | IMPLEMENTADO PARCIALMENTE | Arranque UEFI real por scripts de build, pero `platform/kernel/` y `platform/boot/` son **README placeholder**: kernel es el stock de la base, sin config propia versionada |
| P4 | Imagen ISO instalable | PENDIENTE | Sólo `build-base-image.sh` menciona ISO; no hay receta `xorriso`/`live-build` |
| P5 | Instalador | IMPLEMENTADO Y VERIFICADO | `installer/orion-install.sh` (156 L) + `lib/{common,partition,system,hardening}.sh`; 26 tests en `tests/unit/test_installer.py`; `tools/build/e2e-install.sh` |
| P6 | Recuperación / rollback | PENDIENTE | Declarado como no implementado en `IMPLEMENTATION-ROADMAP.md` (Fase 6) |
| P7 | Servicios systemd propios | IMPLEMENTADO PARCIALMENTE | Sólo `orion-graphical.target` + `orion-session@.service` + `orion.desktop` (`desktop/session/units`, `wayland-sessions`); `services/*` son placeholders |
| P8 | Sesión gráfica | IMPLEMENTADO PARCIALMENTE | Cadena real verificada in-guest; **deuda viva**: el guest vuelve a `fbcon` ~1 min tras arrancar la sesión (`session=DOWN`) con el shell reportando sus superficies |
| P9 | Compositor KWin | IMPLEMENTADO Y VERIFICADO | KWin 4:6.6.7 con API de escritorios y de ventanas medida in-guest (`docs/roadmap/P5-ESCRITORIOS-VIRTUALES.md`, `docs/desktop/kwin-window-tracking.md`) |
| P10 | Drivers / GPU en el laboratorio | IMPLEMENTADO PARCIALMENTE | `-device virtio-gpu-pci,edid=on,xres=1280,yres=800` es la referencia (`LAB-CONFIG-REFERENCIA.md`); `virtio-vga` fija 640x480 y `-vga std` no tiene scanout. Sin aceleración real medida por caso |
| P11 | Red | IMPLEMENTADO PARCIALMENTE | La Top Bar lee `/proc/net/route` + `operstate` (`src/systemstatus.cpp`); `orion-network-ui` **no existe** (`services/networking` placeholder) |
| P12 | Audio | IMPLEMENTADO PARCIALMENTE | Lectura por `wpctl`/`pactl` en la barra; **los binarios no están en la imagen** → controles deshabilitados con motivo |
| P13 | Seguridad | IMPLEMENTADO PARCIALMENTE | `platform/system-base/config/security/{99-orion-hardening.conf,nftables-*.nft,sshd-orion.conf}` + helper PAM setuid `orion-lock` + `installer/lib/hardening.sh`; `services/security` placeholder, sin baseline de tests de seguridad in-guest automatizado |
| P14 | Actualizaciones | PENDIENTE | `services/updates` placeholder; sin cadena firmada ni rollback (Fase 9 del roadmap) |
| P15 | Almacenamiento | PENDIENTE | Sólo `ext4` en `installer/lib/partition.sh`; sin LUKS, btrfs, subvolúmenes ni snapshots |
| P16 | Compatibilidad | PENDIENTE | Sin XWayland verificado ni matriz de hardware; sólo el laboratorio QEMU |
| P17 | Perfil servidor | PENDIENTE | `server/README.md` placeholder; `installer/profiles/server.conf` existe pero sin verificación propia |
| P18 | Asistente AI | PENDIENTE | `ai/{core,interfaces,permissions}` placeholders |
| P19 | Paquetes | IMPLEMENTADO PARCIALMENTE | `platform/system-base/config/packages-{base,diagnostics,graphical,optional}.txt` (69 L base); sin lockfile de versiones ni verificación de paridad con la imagen |
| P20 | Documentación | IMPLEMENTADO Y VERIFICADO | `tools/testing/validate_repo.py` 7/7; `docs/{architecture,building,decisions,desktop,development,evidence,graphical,roadmap}` |
| P21 | Automatización de pruebas | IMPLEMENTADO PARCIALMENTE | Suite unidad (`python -m unittest discover tests`) + suite C++ (`tools/testing/orion-desktop-cpp-tests.sh`) + `validate_repo.py`; **la verificación in-guest es manual** (~4-5 min por corrida QEMU) y no corre en CI |

### 3.3 Los 15 componentes del Desktop MVP (al día de hoy)

| # | Componente | Estado | Evidencia principal |
|---|---|---|---|
| 1 | Top Bar | IMPLEMENTADO Y VERIFICADO | `TopBar.qml` + `src/systemstatus.cpp`; `docs/evidence/desktop-mvp/1280x800/guest-probe.txt` |
| 2 | Dock | IMPLEMENTADO Y VERIFICADO | favoritos persistidos (`dock.json`) + `WindowTracker`; captura in-guest con dos ventanas reales (T1, `p6-dock/`) |
| 3 | Menú ORION | IMPLEMENTADO Y VERIFICADO | `Launcher.qml`, `src/applauncher.cpp`, `tests/unit/test_orion_menu.py` |
| 4 | Buscador | IMPLEMENTADO Y VERIFICADO | ranking + difuso + acentos + acciones; `tests/cpp/test_applauncher.cpp` |
| 5 | Lanzamiento de apps | IMPLEMENTADO Y VERIFICADO | `launchExec` con allowlist por construcción + `launchFailed` a la UI |
| 6 | Gestión de ventanas | IMPLEMENTADO PARCIALMENTE | proveedor KWin (`kwin/orion-windows`), `src/kwinwindows.*`, `src/windowtracker.*`, `test-kwin-script-provider`; sin lista de ventanas en la barra |
| 7 | Escritorios virtuales | IMPLEMENTADO Y VERIFICADO | `src/virtualdesktops.*` + `src/kwindesktops.*`; `guest-p5.txt`; deuda: frame in-guest con selector abierto |
| 8 | Notificaciones | IMPLEMENTADO Y VERIFICADO | `src/notifications.*`, toast + pila de 3 + acciones; `test_notifications.cpp` |
| 9 | Controles rápidos | IMPLEMENTADO SIN PRUEBA REAL | `QuickSettings.qml` completo, pero el camino activo (volumen/brillo) nunca se ejercitó: faltan `wpctl`/`pactl`/`brightnessctl` en la imagen |
| 10 | Configuración del sistema | IMPLEMENTADO Y VERIFICADO | `src/settingsservice.*`, `tests/unit/test_settings_service.py` (21 checks), capturas `settings/` |
| 11 | Bloqueo de pantalla | IMPLEMENTADO Y VERIFICADO | `LockScreen.qml` + `lockmanager.*` + `/usr/bin/orion-lock` 4755 + `/etc/pam.d/orion-lock` |
| 12 | Cierre de sesión | IMPLEMENTADO Y VERIFICADO | `SessionManager::logout()` con allowlist de verbos |
| 13 | Reinicio y apagado | IMPLEMENTADO Y VERIFICADO | `reboot()`/`powerOff()` por la misma allowlist, error real en UI |
| 14 | Resolución y escalado | IMPLEMENTADO Y VERIFICADO | `Theme.qml` (`uiScale` 0.75–1.6) con tabla medida 1280x800/1024x768/1920x1080/640x480 |
| 15 | Identidad visual | IMPLEMENTADO Y VERIFICADO | 8 componentes `Orion*` + `test_design_system.py`; T6 (2026-12-08) cierra la deuda tipográfica: `fonts-inter` ya estaba en el manifiesto y la regla `60-orion-inter.conf` la vuelve familia por defecto (`fc-match sans-serif` → Inter), `OrionButton.qml`/`OrionSliderRow` pintan los controles que dependían del estilo y `main.cpp` fija `QT_QUICK_CONTROLS_STYLE=Basic`. Evidencia: `docs/evidence/desktop-mvp/t6-fuente/` |

---

## 4. Fases de la misión (§4–§13)

Se conserva la numeración de fases del roadmap de implementación (10 fases) mapeada a las secciones
§4–§13 de la misión.

| § | Fase | Estado verificado | Qué falta para cerrarla |
|---|---|---|---|
| §4 | Project Foundation | **Completada** | Nada; mantener `validate_repo.py` en verde |
| §5 | Base Image | **Completada** (rootfs + disco GPT/UEFI) | Falta empaquetado ISO (§8) |
| §6 | Boot & Graphics Session | **Parcial** | Arranque UEFI OK; sesión gráfica arranca y dibuja, pero **el guest cae a `fbcon` ~1 min** → falta causa raíz |
| §7 | ORION Shell | **Completada con deudas** | 13/15 componentes verificados; faltan captura in-guest del dock con ventana y controles de audio/brillo reales |
| §8 | System Services | **No iniciada** | `services/*` son placeholders (hardware, red, energía, seguridad, updates) |
| §9 | Installer | **Implementada** | Sin recuperación/rollback ni modo live con interfaz |
| §10 | ORION AI | **No iniciada** | `ai/*` placeholders; requiere permisos + auditoría |
| §11 | Server Profile | **No iniciada** | `server/` placeholder; `profiles/server.conf` sin verificación |
| §12 | Security & Updates | **Parcial** | Hardening y PAM existen; no hay actualizaciones firmadas ni rollback |
| §13 | Integration & First Release | **No iniciada** | Sin matriz de hardware, sin ISO, sin versionado de release |

---

## 5. Backlog técnico priorizado (orden ejecutable)

Criterio: primero lo que **desbloquea más trabajo** y se puede cerrar con lo que ya existe en el
laboratorio; después lo que requiere decisiones de producto.

### P0 — Cierra deudas del MVP con lo que ya está en el árbol

| ID | Tarea | Depende de | Verificación |
|---|---|---|---|
| **T1** | **Captura in-guest del Dock con una ventana real** (Dolphin) usando el pipeline existente `desktop-visible-run.sh` + `orion-p5-visual.service`, y cerrar el §2/§6 del STATUS | Nada (scripting KWin ya implementado, `5ca9b44`) | PNG del framebuffer con el dock mostrando punto de actividad + `docs/evidence/desktop-mvp/p6-dock/` actualizado con evidencia real |

**Estado T1: CAPTURADO (recaptura 2026-12-07T20:21:48Z por RTC del guest → ~20:26Z).**
`bash tools/lab/desktop-prove.sh` (pipeline versionado) →
`DESKTOP_PROVE=DONE desktop=PASS_DOCK session=UP_POR_MARCAS`.
Gate duro `tools/lab/t1-dock-gate.sh` sobre el frame de esa corrida:

```
DOCK_PEAK=2.82%
DOCK_ACTIVITY=SI
DOCK_DOTS=48
WINDOWS_TRACKED_MARK=1
T1_DOCK=CAPTURADO
```

`docs/evidence/desktop-mvp/p6-dock/dock-ventanas.png` (el recorte 4x `dock-zoom-x4.png`
sólo existe en las corridas archivadas): dos
ventanas reales en pantalla (kate + konsole; la sonda `orion-p6-dock.service` lanza
kate + konsole, no Dolphin) y el Dock con dos tiles y sus dos puntos de actividad.
El serial crudo de esa misma corrida tiene `P6MARK tracker_pre` →
`windows_opened` → `windows_tracked` (20:25:40Z) → `activated`
(`in-guest/serial-c.log`, `in-guest/serial-marks.txt` congeladas al calificar).

Corrida previa (18:49:38Z): había quedado `T1_DOCK=AUSENTE` con el gate duro
porque los archivos de marcas se copiaban cortados (2 marcas, sin
`windows_tracked`) y la serie capturaba antes de la marca. Corrección aplicada al
pipeline: la serie **espera** `windows_tracked` antes de capturar y **congela** las
marcas en el instante de calificación; el cierre ya no pisa el snapshot y copia el
`serial-c.log` completo. Criterio intacto: `DOCK_ACTIVITY=SI` + `DOCK_DOTS>0` +
marca presente. Criterio de medición del frame: `tools/lab/dock-activity.py`
(firmas de color + geometría de los puntos), porque el peak de luminancia del
veredicto genérico (2.82% vs ruido 1.72%) no distingue Dock de fondo y marca
`DOCK_AUSENTE` sobre el mismo frame que sí tiene Dock.
B1 no se reprodujo en esta corrida (`session=UP_POR_MARCAS` hasta el veredicto).
| T2 | **Causa raíz del `session=DOWN`**: el guest vuelve a `fbcon` ~1 min después de arrancar la sesión, con el shell reportando sus superficies | Nada | **PARCIAL 2026-12-08**: veredicto corregido — `desktop-prove.sh` exigía marcas P5 para no marcar `DOWN` y confundía el prompt de `serial-getty@ttyS0` con una caída; ahora `DOWN` requiere parada positiva de `orion-session` (`UP_POR_SERVICIO` si arrancó y nadie la detuvo). Sigue abierto: en la corrida T5 del 2026-12-08 no hubo `orion-shell` ni `kwin_wayland` vivos (la sesión existe, sin compositor) |
| T3 | **Regenerar `docs/roadmap/DESKTOP-MVP-STATUS.md`** contra la suite vigente (números reales, no los de 2026-12-02) | T1 | **HECHO 2026-12-07**: `Ran 294 tests in 85.912s` / `OK (skipped=10)` y suite C++ `392 checks` / `RESULTADO=PASS`, ambos pegados en el doc con su comando |
| T4 | **Copia de los binarios de audio/brillo a la imagen** (`wpctl`/`pactl` e `brightnessctl`) y ejercitar los controles rápidos | Nada | **HECHO 2026-12-07 (audio)**: in-guest `VOLUME_BEFORE=0.40 → 0.42 → 0.73 → RESTORED 0.42`, `MUTE_TOGGLED=SI`, `T4_VERDICT=AUDIO_OK` (`docs/evidence/desktop-mvp/t4-audio-brightness/guest-t4.txt`). Brillo sigue bloqueado por el laboratorio: QEMU no expone `/sys/class/backlight` (`BRIGHTNESS_BACKLIGHT_DEVICES=0`) |

### P1 — Plataforma que falta para que el escritorio sea un sistema

| ID | Tarea | Depende de | Verificación |
|---|---|---|---|
| T5 | Reglas polkit para `timedatectl`/`hostnamectl` en el grupo administrador (deuda declarada del §10) | Nada | **HECHO 2026-12-08**: `polkitd` en `packages-graphical.txt` + regla `50-orion-settings.rules` por grupo `sudo`/`wheel`. In-guest: `SET_TIMEZONE=OK` / `SET_HOSTNAME=OK` / `SET_NTP=OK`, `FUERA_GRUPO=BLOQUEADO`, y las reglas de diagnóstico midieron `ATRIBUTO_Local=NO` / `ATRIBUTO_Active=NO` / `ATRIBUTO_Session=NO` (`docs/evidence/desktop-mvp/t2-t5/guest-t5.txt`). El criterio `local && active` resultó inviable: la sesión del escritorio no es una sesión de logind con asiento |
| T6 | Empaquetado de la fuente Inter + hoja de estilo `QtQuick.Controls` ORION | Nada | **HECHO 2026-12-08**: el paquete `fonts-inter` ya estaba en `packages-graphical.txt` — la deuda real era que fontconfig no lo promovía; nueva regla `platform/system-base/config/fontconfig/60-orion-inter.conf` + paso de instalación en `build-base-image.sh`; `OrionButton.qml` nuevo y `OrionSliderRow` pintan lo que el estilo decidía; `QT_QUICK_CONTROLS_STYLE=Basic` fijado en `main.cpp`; `test_design_system.py` de 9 a 16 tests |
| T7 | Servicio `orion-hardware` real (batería/brillo/sensores) sustituyendo la lectura directa de sysfs | T4 | **HECHO 2026-12-08**: `services/hardware/orion-hardware/` publica `org.orion.Hardware1` en el bus de sistema (propiedades `Battery{Avaliable,Percentage,State,Reason}`, `Brightness{Available,Percent,Reason}`, `BacklightDevice`, `Sensors`, `LastError`; métodos `Refresh`, `SetBrightness`, `SensorNames`, `Summary`), unidad `orion-hardware.service` (`User=orion`, `Group=video`) + política `org.orion.Hardware1.conf` instaladas por `build-base-image.sh`. El shell lo consume con fallback `sysfs` documentado. In-guest: `SYSTEMCTL_IS_ACTIVE=active`, `PROP BrightnessAvailable -> b false`, `PROP BrightnessReason -> s "sin /sys/class/backlight (QEMU no expone backlight)"`, `T7_VERDICT=SERVICE_OK` (`docs/evidence/desktop-mvp/t7-hardware/guest-t7.txt`); `test-hardware-service` 39 checks `RESULTADO=PASS`); cierre de verificación 2026-12-08: `tools/build/build-hardware-service.sh` (build + 39 checks reproducible, `RESULTADO=PASS`), `HardwareServiceInstallTest` fija la instalación en imagen (binario + unidad + política + wants, sin root) y `pytest` → suite completa en verde (0 failed). Brillo: escritura verificada sobre backlight falso, no sobre panel físico (declarado en `docs/desktop/orion-hardware-service.md` §Límites) |
| T8 | **ISO instalable** (`xorriso`/`live-build` sobre la imagen ya validada) | T2 (sesión estable) | Arranque desde ISO en QEMU y `e2e-install.sh` completo |
| T9 | Recuperación/rollback del instalador (snapshot del rootfs previo) | T8 | Instalación → modificación → rollback verificado |

### P2 — Servicios de sistema y seguridad

| ID | Tarea | Depende de | Verificación |
|---|---|---|---|
| T10 | `orion-network-ui` sobre NetworkManager (expone el estado que la barra ya lee) | — | Servicio + test D-Bus, sin `sh -c` |
| T11 | Actualizaciones firmadas (repo propio + verificación de firma) y rollback | T9 | Actualización real firmada aplicada y revertida |
| T12 | Baseline de seguridad in-guest automatizada (nftables activo, sshd endurecido, sysctl) | — | **HECHO 2026-12-08**: `tools/lab/guest-t12-security-baseline.sh` (read-only, 12 controles FW-01/SSH-01/SYS-01..05/USR-01..02/NET-01/SEC-01..02 con evidencia literal comando+salida) + `tools/lab/t12-run-baseline.sh` (inyecta script y unit en la copia de trabajo, arranca el guest, recupera el log, actualiza el sidecar sha). In-guest: `T12_TOTAL=12 T12_PASS=10 T12_FAIL=0 T12_SKIP=2`, `T12_RESULT=PASS` (`docs/evidence/security/t12-baseline/guest-t12.txt`); SKIP con motivo real: `openssh-server` ausente de la imagen y `/etc/ssl/private` sin claves. Config declarada en `platform/system-base/config/security/` (nftables desktop/server, `99-orion-hardening.conf`, `sshd-orion.conf`) verificada contra el guest. Regresión fijada en `tests/unit/test_security_baseline.py` (27 tests): el patrón de FW-01 marcaba FAIL falso sobre un ruleset correcto porque `nft` imprime `... priority filter; policy drop;` |

### P3 — Alcance de producto

| ID | Tarea | Depende de | Verificación |
|---|---|---|---|
| T13 | Perfil servidor verificado end-to-end | T8, T12 | `e2e-install.sh --profile server` + arranque sin sesión gráfica |
| T14 | Asistente AI con permisos y auditoría | T12 | Casos de permiso denegado/concedido auditados |
| T15 | Matriz de hardware / compatibilidad (XWayland incluido) | T8 | Tabla de equipos × resultado |

### La primera tarea ejecutable

**T1 — captura in-guest del Dock con una ventana real.** Va primera porque:

1. **No tiene dependencias**: el scripting de KWin ya está implementado y probado (`5ca9b44`), el
   pipeline de captura ya existe y la sonda ya está instalada en la imagen.
2. **Cierra la única deuda de evidencia que hoy hace dudar de dos componentes** (§2 y §6), sin
   escribir código nuevo.
3. **Es un bucle corto**: una corrida QEMU de ~4-5 min produce el PNG y el `guest-probe.txt`.
4. Si la corrida falla, el fallo **es** el hallazgo de T2 (la caída a `fbcon`), así que avanza dos
   tareas a la vez.

---

## 6. Bloqueos (con causa)

| # | Bloqueo | Causa real | Tipo | Salida |
|---|---|---|---|---|
| B1 | **Captura in-guest del Dock/selector con contenido vivo** | El guest vuelve a `fbcon` ~1 min tras arrancar la sesión (`desktop=FAIL session=DOWN`) aunque el shell reporte sus superficies; el pipeline de captura depende de la sesión viva | LIMITACIÓN DEL LABORATORIO | T2 (causa raíz) → T1 |
| B2 | **Controles de audio y brillo activos** | Audio RESUELTO 2026-12-07 (pila PipeWire+WirePlumber con linger, medido 0.40→0.42→0.73→0.42 in-guest). Brillo: binarios y regla udev presentes, pero QEMU no expone `/sys/class/backlight` | CERRADO (audio) / DEPENDENCIA DE LAB (brillo) | T7 (brillo real) |
| B3 | **Login/greeter gráfico** | La imagen no tiene display-manager; la sesión entra por `orion-graphical.target` y `orion.desktop` es la única sesión Wayland | DEPENDENCIA (decisión de producto) | Empaquetar display-manager propio o declarar el modelo `target` como definitivo |
| B4 | **Volumen sin aceleración gráfica real** | `virtio-vga` fija 640x480 por el head VGA legacy del firmware y `-vga std` no publica `/dev/dri/renderD128`; con `virtio-gpu-pci` el render cae a `kms_swrast` (CPU) | LIMITACIÓN DEL LABORATORIO | Corridas VirGL documentadas (`docs/roadmap/PHASE4-WSL2-LAB-REPORT.md`) |
| B5 | **Sin aceleración GPU de hardware ni perfil servidor** | No hay matriz de hardware ni equipos de prueba; todo lo verificado es QEMU | HARDWARE (fuera del lab) | T15 |

---

## 7. Commits recientes relevantes

| Commit | Tema |
|---|---|
| `969c325` | notifications: comentario del clic en toast resident y tipo consistente en el test |
| `41fc55c` | notifications: apilar hasta 3 toasts con vida y descarte independientes |
| `ce1abfe` | feat(notifications): toast transitorio y acciones en el centro (§8) |
| `2a05687` | fix(shell): acción bloqueada muestra su motivo en la fila |
| `25b3ddb` | feat(shell): acciones del sistema en el buscador del menú ORION |
| `fb779f7` / `940ad81` | transliteración de acentos en la búsqueda (+ tests) |
| `0efb086` / `634dd1a` | búsqueda difusa tolerante a typos por token |
| `3e1d787` | feat(settings): componente #10 Configuración con backend real |
| `5ca9b44` | P4: dock con ventanas reales vía KWin scripting (D-Bus + modelo C++ + `Dock.qml`) |
| `563a1bf` | cierre P5 in-guest: veredicto medido de escritorios reales |
| `6fc5398` / `ff34678` | P5: escritorios virtuales de KWin en el shell + evidencia visual |
| `51d0397` | sistema de diseño compartido + menú ORION con categorías y favoritos |
| `bcbdd92` | dock de favoritos, estado real del sistema, notificaciones D-Bus, bloqueo PAM |

---

## 8. Evidencias existentes

- `docs/evidence/desktop-mvp/{1280x800,1024x768,dock-favs,dock-favs-1280,edid-test,geo-1280,menu-orion,p5-escritorios,p6-dock,settings}/`
- `docs/evidence/desktop-mvp/p5-escritorios/guest-p5.txt` — API real de `org.kde.KWin.VirtualDesktopManager` (KWin 6.6.7).
- `docs/evidence/desktop-mvp/p6-dock/tests.log` — suite C++ completa (`TEST_EXIT_WINDOWS=0`, `TEST_EXIT_WINDOWS_DBUS=0`, `TEST_EXIT_KWIN_SCRIPT=0`, `RESULTADO=PASS`).
- `docs/evidence/phase4-{verify,desktop,session,rootfix,virgl}/` — arranque, sesión y sondas read-only.
- `docs/evidence/RECORRIDO-VISUAL.html` — recorrido visual del escritorio.

---

## 9. Riesgos conocidos

1. **Evidencia falsa-positiva**: los archivos `frame-verify.ppm`/`serial-windows.log`/`guest-probe.txt`
   de `p6-dock/` son de una corrida sin runtime QML (`P4=SKIP`). Cualquier afirmación de "P4 verificado
   in-guest" apoyada en ellos es incorrecta.
2. **Suite lenta**: `python -m unittest discover tests` tarda ~75 s y `test_lab` simula QEMU con
   `sleep` (~50 s). Un timeout por módulo menor a 60 s reporta "TIMEOUT" falso.
3. **Documentación stale**: `DESKTOP-MVP-STATUS.md` acumuló 4 secciones desactualizadas en 5 días de
   commits; sin un paso de regeneración por corrida, volverá a driftear.
4. **Verificación in-guest no automatizada**: cada corrida es manual (~4-5 min) y no está en CI, así
   que una regresión de session/graphics se detecta tarde.
5. **Placeholders que parecen módulos**: `services/*`, `server/`, `ai/*` existen como directorios con
   README vacío. Un lector apresurado puede leerlos como "en progreso" cuando no tienen una línea de
   código.
6. **Toolchain del host**: la compilación C++ se ejecuta en WSL/QEMU, no en CI; `multi_edit` con
   payloads grandes falla en este workspace (usar `apply_diff` por bloque).
7. **Autoría del commit**: el autor por defecto es el placeholder `Tu Nombre`.

---

## 10. Próxima tarea

**T2 — Causa raíz del `session=DOWN`.**

T4 quedó cerrado en su parte medible el 2026-12-07: la imagen lleva la pila de
audio, el sink HDA existe y el control mueve el volumen real
(`0.40 → 0.42 → 0.73 → 0.42`, `T4_VERDICT=AUDIO_OK`). El brillo no se puede
ejercitar en QEMU (no hay `/sys/class/backlight`): pasa a T7, que necesita un
servicio `orion-hardware` con fuente propia.

Con T1, T3 y T4 cerrados, la siguiente de P0 es T2: el guest vuelve a `fbcon`
~1 min después de arrancar la sesión aunque el shell reporte sus superficies.

Criterio de cierre de T2:

1. Journal del guest con el motivo exacto (OOM, timeout de logind, kill de kwin,
   caída de la unidad de sesión) capturado con `tools/lab/lab-units.sh`.
2. `session=UP` estable durante toda la ventana de la sonda (hoy la corrida T4
   sí se mantuvo: el informe sella a los 150 s con `T4=DONE`).
3. El §4 y el bloqueo nº4 del STATUS se actualizan con el número medido.

Deuda arrastrada de T4 (no bloquea): la regla udev
`platform/system-base/config/90-orion-backlight.rules` sólo se puede validar con
un dispositivo de backlight real; en QEMU queda instalada y sin nodo que la
dispare.
