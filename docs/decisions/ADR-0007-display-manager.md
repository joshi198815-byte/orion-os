# ADR-0007 — Login gráfico: modelo `target` como definitivo en v0.1 y greeter propio para v0.2

- **Estado:** Propuesto (ratifica el usuario; mientras no se acepte rige de facto la opción A, ya medida)
- **Fecha:** 2026-12-10
- **Decisores:** producto ORION OS + mantenedor del escritorio
- **Reemplaza a:** ninguno

## Contexto

La imagen no tiene display-manager. Medido, no inferido:

- `ls /etc/systemd/system/display-manager.service` → *No such file or directory*
  (`docs/evidence/phase4-verify/VERIFICACIONES.md:81`), repetido en
  `docs/evidence/desktop-mvp/edid-test/guest-probe.txt:64`.
- No hay SDDM, GDM ni greetd instalado; `kscreenlocker_greeter` **MISS** en el
  rootfs (`docs/evidence/phase4-virgl/probe-lockscreen.txt:222`).
- La sesión entra por `systemd.unit=orion-graphical.target` →
  `orion-session@orion.service` → `kwin_wayland` → `orion-session-shell` →
  `orion-shell` (`docs/roadmap/LAB-CONFIG-REFERENCIA.md:33`).
- `orion.desktop` es la única sesión Wayland ofrecida
  (`docs/roadmap/DESKTOP-MVP-REPORT.md:231`).
- El bloqueo de pantalla propio ya existe y se apoya en PAM (componente 11 del
  MVP, `docs/roadmap/DESKTOP-MVP-STATUS.md:549`): hay pantalla de bloqueo real,
  y corresponde a una sesión ya iniciada.

El backlog lo deja como dependencia de decisión de producto, no técnica
(`docs/roadmap/ORION-AUTONOMOUS-MISSION.md:246`, B3). Sin decisión escrita, cada
verificación in-guest asume un modelo de login distinto y el criterio de salida de
la auditoría end-to-end no se puede cerrar
(`docs/roadmap/AUDIT-END-TO-END-2026-12-09.md:221`).

## Problema

¿ORION OS arranca en una sesión de usuario fija vía `orion-graphical.target`
(modelo *kiosk/single-user*) o incorpora un display-manager propio que autentique
antes de arrancar Wayland?

## Opciones evaluadas

| Opción | Ventajas | Costos | Riesgos |
| --- | --- | --- | --- |
| **A. `orion-graphical.target` definitivo** (autologin de `orion` vía systemd, sin DM) | Cero binarios nuevos en la imagen; el pipeline in-guest ya verificado sigue siendo válido (`T2_SESSION=UP_STABLE`, 19/19 muestras); el bloqueo PAM cubre el caso "máquina desatendida" | No hay selección de usuario ni de sesión; multiusuario real imposible; apagado/logout vuelve a consola o reinicia la unidad | Equipo compartido queda sin autenticación al encender; si se filtra el laboratorio a hardware de terceros, es un agujero de producto |
| **B. Greeter propio `orion-greeter`** (Wayland + layer-shell + greetd como lanzador) | Autenticación antes de la sesión; selección de usuario; coherente con el design system; no arrastra Qt/KDE extra | Un binario y una unidad más que construir, versionar y probar in-guest; greetd añade un contrato (`IPC`/PAM) que hoy no está en el árbol; +1 corrida QEMU por release | Duplicar el bloqueo (greeter + lockscreen) con dos caminos PAM distintos; riesgo de romper `T2` al insertar un proceso antes de KWin |
| **C. Reusar SDDM con tema ORION** | DM maduro, multiusuario gratis | Mete Qt5/QML de KDE en la imagen base que hoy no lo tiene; rompe la premisa "sin Plasma"; tema propio que mantener contra upstream | Dependencia pesada justo donde el proyecto decidió no depender de KDE como escritorio |

## Decisión

Se adopta **A para v0.1** y **B como camino de v0.2**, en este orden y con este alcance:

- **Dentro de v0.1:** `orion-graphical.target` es el modelo de arranque
  definitivo. La sesión se inicia con `orion-session@orion.service` y el acceso
  físico queda gobernado por la pantalla de bloqueo PAM existente. No se
  empaqueta display-manager, ni SDDM, ni greetd.
- **Fuera de v0.1:** selección de usuario, sesión multiusuario concurrente,
  autologin configurable desde la UI de Configuración.
- **Dentro de v0.2:** `orion-greeter` como binario propio sobre layer-shell y
  `greetd` como lanzador, con el mismo backend PAM del bloqueo; el diseño
  detallado va en su propio ADR antes de escribir código.

Criterio de revisión: si v0.1 sale de un único usuario `orion`, A se mantiene; en
cuanto exista requisito de segundo usuario o de equipo compartido, se abre el ADR
de implementación del greeter y este pasa a *Reemplazado*.

## Consecuencias

**Positivas**

- El criterio de salida "decisión escrita sobre display-manager" queda cumplido
  con un documento que cita la medición, no con una suposición.
- Ninguna verificación in-guest cambia: `T2` sigue siendo el umbral válido
  porque el camino de arranque no se toca.
- No se agregan dependencias Qt/KDE a la imagen base.

**Negativas y mitigaciones**

| Consecuencia | Mitigación |
| --- | --- |
| Multiusuario no soportado en v0.1 | Declarado como fuera de alcance acá y en el STATUS; el requisito dispara el ADR del greeter |
| Equipo encendido entra sin pedir credenciales hasta el bloqueo | `orion-session` mantiene el bloqueo PAM activo al inicio de sesión y `logind` con `IdleAction=lock`; verificar en la próxima corrida in-guest |
| Riesgo de divergencia si alguien instala SDDM "para probar" | El build falla si aparece `display-manager.service` en el rootfs (chequeo a agregar en `tools/build/build-base-image.sh`) |

## Verificación

1. **Medición de partida (hecha):** ausencia de `display-manager.service` y de
   `kscreenlocker_greeter` en la imagen vigente
   (`docs/evidence/phase4-verify/VERIFICACIONES.md:81`,
   `docs/evidence/phase4-virgl/probe-lockscreen.txt:222`).
2. **Guard de build (implementado en este cambio):** `tools/build/build-base-image.sh`
   (bloque *guard de display-manager*, tras los lanzadores de sesión) imprime
   `DM_ABSENT=SI` y **falla el build** si
   `$ROOTFS/etc/systemd/system/display-manager.service` existe; si hay sólo
   binarios (`/usr/sbin/sddm`, `/usr/sbin/gdm3`, `/usr/bin/greetd`,
   `/usr/sbin/lightdm`) sin symlink, avisa con `DM_ABSENT=NO` sin cortar.
   Verificado con `bash tools/testing/check-dm-guard.sh` →
   `RESULTADO=PASS (guard DM: 3/3 casos)` (sin DM / con symlink / solo binario).
3. **Umbral de v0.1:** `T2_SESSION=UP_STABLE` sobre la imagen vigente y
   `session=UP` con `systemctl is-active orion-graphical.target` en cada corrida
   de release.
4. **Umbral de v0.2:** `orion-greeter` autentica por PAM y entrega la sesión sin
   que `T2` baje de `UP_STABLE` en 3 corridas consecutivas.

## Referencias

- `docs/roadmap/AUDIT-END-TO-END-2026-12-09.md` §4-B3 y §5 (criterio de salida).
- `docs/roadmap/ORION-AUTONOMOUS-MISSION.md:246` (B3, dependencia de producto).
- `docs/roadmap/DESKTOP-MVP-STATUS.md:678` (bloqueo 3: greeter/login gráfico).
- `docs/roadmap/LAB-CONFIG-REFERENCIA.md:33` (camino de arranque del laboratorio).
- `docs/evidence/phase4-verify/VERIFICACIONES.md:81,93,116-117`.
- `docs/evidence/desktop-mvp/t4-audio-brightness/guest-t4.txt` y la corrida
  `T2_SESSION=UP_STABLE` de `tools/lab/t2-run-journal.sh`.
