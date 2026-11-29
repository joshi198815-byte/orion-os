# ORION OS — Pruebas de la capa gráfica

Herramientas oficiales: `tools/graphical/`, suite general: `tools/testing/run-checks.sh`
y `tools/testing/validate_repo.py`.

---

## 1. Pruebas automatizadas (sin GPU, sin root, sin QEMU)

`tests/unit/test_desktop.py` — 31 pruebas (5 clases) dentro de la suite general.

| Grupo | Qué verifica |
|---|---|
| `ShellStructureTests` | CMake declara Qt6 + Quick y todos los QML; QML importa QtQuick; `Theme.qml` usa la paleta oficial y apunta a assets declarados; ninguna fuente C++ contiene `system(`, `popen(`, `sudo `, `pkexec`; `main.cpp` rechaza root (`getuid`/`geteuid`) |
| `AssetMapTests` | todo origen de `assets.map` existe; destinos absolutos bajo `/usr/share/` y únicos; cubre brand kit (logos, iconos y `03_Sistema`) y Desktop Visual Final; las 5 familias de iconos en los 6 tamaños hicolor; ningún icono del brand kit queda sin destino |
| `SessionTests` | scripts de sesión con shebang y ejecutables; `orion-session` rechaza root, registra `session.log`, reintenta (`ORION_MAX_ATTEMPTS`), arranca `kwin_wayland --xwayland` y cae a `orion-session-fallback`; `orion-session-shell` sale con 2 si falta el binario; unidad systemd usa `User=%i`; el modo gráfico no es default (`set-default multi-user.target`) |
| `PackagesTests` | `packages-graphical.txt` declara compositor, Wayland, XWayland y Qt 6 sin duplicados; `build-base-image.sh` integra `ORION_WITH_GRAPHICAL` |

Ejecución:

```
python3 -m pytest -q            # o
python3 -m unittest discover -s tests -t .
```

## 2. Verificación estática del rootfs

```
tools/graphical/verify-graphical.sh                 # rootfs por defecto
R=/ruta/rootfs tools/graphical/verify-graphical.sh  # rootfs explícito
```

Comprueba que el rootfs contiene el binario del shell, la sesión, las unidades
systemd, la configuración de KWin y cada asset de `assets.map`.

Salida: una línea `PASS`/`FAIL` por chequeo, `# resumen: N PASS / M FAIL`.
Exit 0 solo si no hay ningún FAIL. Rootfs ausente ⇒ `FAIL rootfs ausente` y
exit 1 (falla de forma segura, nunca da PASS por compilar).

## 3. Instalación en el rootfs

```
sudo R=/ruta/rootfs tools/graphical/install-graphical.sh
tools/graphical/install-graphical.sh --print-packages   # sin root, sin tocar nada
```

Instala paquetes dentro del chroot, compila e instala el shell, la sesión y los
assets, y registra `/etc/orion/graphical-install.conf` con versiones de
referencia (Qt 6.8, KWin 6.3, Wayland 1.23) como evidencia.

## 4. Pruebas de sesión real (QEMU)

Procedimiento (§7.2 de Fase 4): arrancar ORION en QEMU, llegar a la entrada de
sesión, iniciar la sesión, comprobar compositor activo, shell visible, abrir una
aplicación gráfica real (konsole o kwrite), enfocar, cerrar, cerrar sesión y
reabrir.

**Estado en este entorno:** BLOCKED. No hay GPU ni aceleración gráfica
disponible en QEMU desde el host Windows, por lo que no se puede demostrar la
sesión real ni capturar evidencia visual. No se declara PASS: se reporta BLOCKED
con motivo en `docs/roadmap/PHASE4-FINAL-REPORT.md`.

## 5. Pruebas de regresión

Fases 1–3 siguen cubiertas por la misma suite (94 pruebas en total, 1 skip por
ausencia de shell POSIX en el host) y por `tools/testing/validate_repo.py`
(7/7 categorías PASS). `build-base-image.sh` fue modificado únicamente para
integrar la capa gráfica opcional.
