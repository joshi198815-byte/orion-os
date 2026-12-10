# ORION OS — Auditoría end-to-end (2026-12-10)

> Metodología: lectura directa del código (shell Qt/QML+C++, pipeline de build, instalador,
> servicios, tests) + ejecución real de la suite y del validador en esta máquina.
> Todo hallazgo cita ruta exacta. Nada se afirma sin verlo en el repo o en una corrida de esta sesión.

## Evidencia de esta sesión (lo que se corrió)

- `python -m unittest discover tests` → **`Ran 410 tests … OK (skipped=10)`** (exit 0).
- `python tools/testing/validate_repo.py --no-tests` → **`RESUMEN 7/7 categorias PASS`** (exit 0).

Conclusión de entrada: **los "semáforos en verde" sólo cubren Python + estructura.** No tocan
el código real del producto (shell C++/QML) ni construyen la imagen. Ver §3.

---

## 1. Resumen ejecutivo

ORION OS **no es un proyecto vacío ni un castillo de naipes**: tiene un shell de escritorio real
(24 archivos QML + 29 C++/H), un pipeline de imagen de disco real (mmdebstrap → rootfs Ubuntu,
GPT/UEFI, GRUB standalone), un instalador que particiona y despliega, y un servicio de hardware
con checks. La calidad del código implementado es **buena y honesta** (D-Bus real, sysfs real,
`hostnamectl`/`timedatectl` reales, allowlist de verbos, sin `system()`/inyección de shell).

Pero el proyecto está **muy lejos de ser un producto**: de los 10 pilares de la visión sólo ~3
están implementados de verdad (shell Desktop, build de imagen, instalador esqueleto). El perfil
**Server está vacío**, **ORIÓN AI está vacío**, no hay **compositor propio** (se usa KWin), no hay
**kernel propio** (se usa el de Ubuntu), no hay **empaquetado DEB/ISO ni canal de actualizaciones**,
y el **CI no compila ni prueba el código del shell**.

**Veredicto: SEGUIR, no reiniciar** (justificación en §6). El fundamento técnico es sólido y es
el camino correcto; el problema no es arquitectónico sino de **alcance incompleto y verificación
que no cubre el producto**. Reiniciar tiraría a la basura lo único que ya funciona.

---

## 2. Estado real por subsistema

Leyenda: **[REAL]** implementado y con lógica real · **[ESQUELETO]** existe y funciona parcial ·
**[VACÍO]** sólo README/placeholder · **[DELEGADO]** se apoya en componente de Ubuntu/KDE.

| Subsistema | Estado | Evidencia |
|---|---|---|
| Shell de escritorio (QML+C++) | **[REAL]** | `desktop/shell/orion-shell/` — 53 archivos; backends reales §2.1 |
| Servicio de hardware | **[REAL]** | `services/hardware/orion-hardware/`; 39 checks (`tools/build/build-hardware-service.sh`) |
| Build de rootfs base | **[REAL]** | `tools/build/build-base-image.sh` (mmdebstrap) |
| Imagen de disco GPT/UEFI | **[REAL]** | `tools/build/build-disk-image.sh` (parted, FAT32 ESP, ext4, GRUB standalone) |
| Instalador | **[ESQUELETO]** | `installer/orion-install.sh` — GPT/UEFI+GRUB+usuario+firewall; sólo disco virtual/loop |
| Sesión gráfica | **[REAL]/[FRÁGIL]** | `tools/graphical/`, `desktop/session/`; sin display-manager (ADR-0007) |
| Compositor | **[DELEGADO]** | `desktop/compositor/` vacío; se usa **KWin** |
| Kernel | **[DELEGADO]** | `platform/kernel/` vacío; kernel de Ubuntu |
| Boot | **[DELEGADO]** | `platform/boot/` vacío; GRUB de paquetes |
| Empaquetado DEB/ISO | **[VACÍO]** | `packaging/` placeholder |
| Servicios red/energía/energía/updates | **[VACÍO]/[DELEGADO]** | `services/{networking,power,updates}/README.md` = placeholder |
| Perfil **Server** | **[VACÍO]** | `server/README.md` = placeholder |
| **ORIÓN AI** | **[VACÍO]** | `ai/{core,interfaces,permissions}/README.md` = placeholder |
| Aplicaciones propias | **[VACÍO]** | `desktop/applications/` placeholder (se lanzan apps del sistema) |
| Temas | **[VACÍO]** | `desktop/themes/` placeholder |
| Tests integración/sistema | **[VACÍO]** | `tests/{integration,system}/README.md` = placeholder |

### 2.1 Backends del shell — sí son reales (verificado leyendo el código)

- `desktop/shell/orion-shell/src/systemstatus.cpp` (527 L): consulta D-Bus `org.orion.Hardware1`
  vía `org.freedesktop.DBus.Properties`; cae a `/sys/class/backlight`, `readFirstLine(...)`; no simula.
- `.../settingsservice.cpp` (398 L): nombre ← `QSysInfo::machineHostName()` + `/etc/hostname`;
  zona ← `timedatectl show`; NTP ← `timedatectl`; escribe con `hostnamectl`/`timedatectl`;
  `runCommand()` **sin shell** (argv como lista, sin inyección). Reporta el stderr REAL.
- `.../sessionmanager.cpp` (83 L): allowlist cerrada `{reboot, poweroff}`; `startDetached`.
- `.../notifications.cpp`, `windowtracker.cpp`, `kwinwindows.cpp`, `kwindesktops.cpp`,
  `virtualdesktops.cpp`, `applauncher.cpp`, `lockmanager.cpp`, `layershell*.cpp` presentes.

---

## 3. Bugs y hallazgos reales (por severidad)

### S1 — El CI no prueba el producto
`.github/workflows/ci.yml` (42 L) corre **sólo** `validate_repo.py` + `unittest discover tests`
+ chequeo de artefactos. **No compila** el shell C++, **no ejecuta** `tests/cpp/`, **no construye**
la imagen, **no corre** QEMU. Los 53 archivos del shell y 60 scripts de build podrían estar rotos
y el CI seguiría verde. → El "verde" de esta sesión no dice nada del shell.

### S1 — Los 410 tests Python son de contrato, no de comportamiento
Verifican que un `.qml`/script **contiene** un texto/regex (p. ej. `test_taskbar.py` exige
`"Popup {"`, `OrionMenuRow`; `test_layer_surface.py` cuenta superficies). Pasarían con el runtime
completamente roto. Es útil como *ratchet* anti-regresión, pero **no es cobertura funcional**.

### S2 — Bug real: detección de privilegios por variable de entorno
`desktop/shell/orion-shell/src/sessionmanager.cpp:29`
```cpp
return qgetenv("EUID").toInt() == 0 || qgetenv("UID").toInt() == 0;
```
`EUID`/`UID` **no son variables de entorno** en una sesión gráfica (son variables de shell, no
exportadas). `privilegedSession()` devolverá casi siempre `false`. Debe usarse `geteuid()` de
`<unistd.h>`. Impacto: gate de acciones privilegiadas mal evaluado.

### S2 — Documentación de estado desfasada (engaña sobre el avance)
`README.md` dice **"Fase 1 de 10 — Project Foundation (en curso)"** y *"todavía no existe shell,
instalador ni imagen"*. Falso: hay shell, instalador e imagen (Fase 2–4). `VERSION` = `0.1.0`.
Cualquiera que lea el README subestima/desconoce lo construido.

### S2 — Artefactos basura en la raíz del repo
Existen `$M`, `$LOG`, `.tmp_log.txt`, `.tmp_test.txt`, `.tmp_v.txt` (restos de comandos cmd.exe
con `$VAR` mal escapado). `git status` los muestra como untracked. Ensucia el árbol y delata
que se trabaja en Windows sobre un proyecto Linux.

### S3 — Deuda de laboratorio documentada (real, viva) — `.jarvis/memory.md`
Estas no son "teoría": están registradas como fallos repetidos del pipeline:
- `boot-prepare` puede copiar una imagen **vieja** → *kernel panic* (`LABEL=ORIONROOT does not exist`).
- `p7-taskbar-prove.sh` llamaba `sergrep` indefinida → `|| echo 0` enmascaraba fallos del serial.
- **Brillo no validable en QEMU**: `brightnessctl set` → *Permission denied*; sin `/sys/class/backlight`.
- Invitado vuelve a fbcon ~1 min tras arrancar la sesión (`session=DOWN`) — **deuda abierta**.
- Sin `loginctl enable-linger` + `libspa-0.2-modules`, el audio falla (ya resuelto, T4).

### S3 — Sin display-manager (ADR-0007)
v0.1 arranca la sesión sin DM (autologin/script). Es una decisión consciente, pero deja sin
resolver el select+greeter multi-usuario que un producto necesita.

---

## 4. Qué FALTA para que ORION OS sea un producto

Los 10 pilares de `ARQUITECTURA.md` §13 vs. realidad:

1. **Repositorios y entorno** — ✅ hecho.
2. **Imagen base** — ✅ rootfs real; ⚠️ depende de lab Linux (no reproducible en CI).
3. **Arranque y sesión gráfica** — ⚠️ funciona en QEMU; **frágil** (fbcon a 1 min, sin DM).
4. **ORION Shell** — ✅ núcleo real; ⚠️ falta endurecer y probar comportamiento (no sólo contrato).
5. **Servicios del sistema** — ❌ red/energía/updates vacíos; sólo hardware real.
6. **Instalador** — ⚠️ esqueleto sobre disco virtual; **falta ISO *live* arrancable + instalación desde USB**.
7. **ORIÓN AI** — ❌ **vacío por completo** (era un pilar central de la visión).
8. **Perfil Server** — ❌ **vacío**.
9. **Seguridad y actualizaciones** — ⚠️ `firewall`/`AppArmor` en el instalador; ❌ **sin canal de updates ni repo de paquetes**.
10. **Pruebas integrales + primera versión publicable** — ❌ CI no cubre el producto; ❌ sin empaquetado DEB/ISO.

**Bloqueadores duros para "producto" (no para "proyecto"):**
- **ISO live arrancable** e instalable desde USB (hoy sólo `.img` de disco + instalador por loop).
- **Repositorio de paquetes + mecanismo de actualización** (sin esto no hay OS sostenible).
- **Matriz de compatibilidad hardware real** (`docs/architecture/HARDWARE-COMPATIBILITY.md` existe,
  pero no hay validación en máquinas físicas — sólo QEMU).
- **Servidor y AI**: si el producto promete Desktop+Server+AI, hoy 2 de 3 son humo.
- **CI que compile el shell, corra `tests/cpp` y construya la imagen** (hoy verde = engañoso).

---

## 5. ¿Es factible seguir así?

Sí. Los cimientos son **los correctos y están bien hechos**:
- Elegir **KWin como compositor** y **kernel de Ubuntu** en vez de escribir un compositor/kernel
  desde cero es la decisión **sensata** (así nació KDE neon, Pop!_OS, elementary). No es "menos OS".
- El shell es propio y real; el build y el instalador existen.
- La calidad del código C++/scripts es alta (sin inyecciones, sin `system()`, reporte honesto de errores).

El riesgo **no es técnico, es de foco**: se está construyendo el *escritorio* con mucho detalle
(audio, tipografía, taskbar, brillo) mientras pilares enteros (Server, AI, packaging, updates)
son placeholders y el CI no valida el producto.

---

## 6. Recomendación: SEGUIR (no reiniciar)

**No reiniciar.** Un reinicio descartaría el shell, el build y el instalador —lo único que ya
funciona— sin resolver ninguno de los huecos reales (que son de alcance, no de arquitectura).

**Reordenar hacia un "Desktop beta instalable", en este orden:**

1. **CI honesto**: job Linux que compile `orion-shell` (qmake/cmake + Qt6/KWin dev), corra
   `tests/cpp/` y `build-base-image.sh` en contenedor; veredicto en cada PR. *(cierra S1)*
2. **ISO live** con Calamares o instalador propio, arrancable desde USB, instalable a disco real. *(cierra bloqueador #1)*
3. **Pilar de actualizaciones + repo de paquetes** (apt propio o repo firmado + `orion-update`). *(cierra #9/#10)*
4. **Endurecer la sesión**: eliminar el fallback a fbcon a 1 min; DM minimal o autologin robusto. *(cierra S3)*
5. **Tests de comportamiento** del shell (arrancar en QEMU headless, verificar superficies por
   D-Bus/JSON, no por strings en QML). *(sube la cobertura real)*
6. **Decidir producto**: si Server y AI son parte del pitch, arrancarlos; si no, **quitarlos del
   README/ARQUITECTURA** para no vender humo. Estado honesto = confianza.
7. **Higiene**: actualizar `README.md` al estado real; borrar `$M`, `$LOG`, `.tmp_*`; sacar del
   repo los restos de `.jarvis/` que no deban versionarse.

Con esto, en 2–3 hitos se pasa de "proyecto con escritorio real en QEMU" a "beta que se instala
en un equipo y se actualiza" — que es la primera definición defendible de "producto".

---

## 7. Anexo — rutas verificadas

- Shell: `desktop/shell/orion-shell/` (Main.qml 622 L; src/ 29 archivos; kwin/).
- Backends reales: `src/systemstatus.cpp`, `src/settingsservice.cpp`, `src/sessionmanager.cpp`.
- Bug: `src/sessionmanager.cpp:29` (EUID/UID por env).
- Build: `tools/build/{build,build-base-image,build-disk-image,e2e-install}.sh`.
- Instalador: `installer/orion-install.sh` (157 L).
- CI: `.github/workflows/ci.yml` (42 L).
- Vacíos: `ai/*`, `server/`, `packaging/`, `desktop/{compositor,themes,applications}/`,
  `services/{networking,power,updates}/`, `tests/{integration,system}/`, `platform/{kernel,boot}/`.
- Artefactos basura: `$M`, `$LOG`, `.tmp_log.txt`, `.tmp_test.txt`, `.tmp_v.txt`.
