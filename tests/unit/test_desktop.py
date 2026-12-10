"""Pruebas de la capa grafica de ORION OS (Fase 4).

Verifican lo que puede comprobarse sin GPU, sin root y sin QEMU:
  - el shell Qt 6/QML existe, declara sus fuentes y no ejecuta comandos privilegiados;
  - los tokens visuales salen del brand kit y del paquete Desktop Visual Final;
  - assets.map declara solo archivos que existen y destinos absolutos distintos;
  - la sesion grafica no corre como root, registra logs y tiene ruta de recuperacion;
  - las unidades systemd no habilitan el modo grafico por defecto;
  - install-graphical.sh / verify-graphical.sh tienen sintaxis valida y fallan
    de forma segura cuando el rootfs no existe;
  - packages-graphical.txt declara compositor, Wayland, Qt 6 y XWayland sin duplicados.

Las pruebas de sesion real (compositor activo, ventana abierta, cambio de ventana)
se ejecutan en QEMU con tools/graphical/verify-graphical-session.sh y se reportan
aparte como BLOCKED si el entorno no lo permite.
"""
from __future__ import annotations

import os
import re
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GRAPHICAL = REPO / "tools" / "graphical"
SHELL = REPO / "desktop" / "shell" / "orion-shell"
SESSION = REPO / "desktop" / "session"
COMPOSITOR = REPO / "desktop" / "compositor" / "kwin"
BRAND = REPO / "desktop" / "ORION_OS_Brand_Kit"
VISUAL = REPO / "desktop" / "ORION_OS_Desktop_Visual_Final"
CONFIG = REPO / "platform" / "system-base" / "config"

QML_FILES = ("Main.qml", "Theme.qml", "TopBar.qml", "Dock.qml", "Launcher.qml",
             "OrionPanel.qml", "SessionMenu.qml")
CXX_FILES = ("main.cpp", "applauncher.cpp", "sessionmanager.cpp", "shellbridge.cpp",
             "layershell.cpp", "layershell_qml.cpp")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def posix_sh() -> str | None:
    for candidate in ("sh", "/bin/sh", "/usr/bin/sh"):
        if os.path.sep in candidate:
            if Path(candidate).is_file():
                return candidate
        else:
            from shutil import which

            found = which(candidate)
            if found:
                return found
    return None


def sh_available() -> str | None:
    from shutil import which

    for name in ("bash", "/bin/bash", "/usr/bin/bash", "sh"):
        found = which(name)
        if found:
            return found
    return None


def to_shell_path(value: str) -> str:
    """Traduce una ruta absoluta de Windows a su forma POSIX.

    En el host de desarrollo el shell disponible es el ``bash.exe`` de WSL. WSL
    NO hereda variables de entorno con valores estilo ``C:\\...``: la variable
    llega vacia y el script cae a su valor por defecto (que en WSL existe), con
    lo cual un test de "rootfs inexistente" pasaba en verde midiendo otro rootfs.
    Se traduce ``C:\\x`` -> ``/mnt/c/x`` para que la ruta viaje de verdad.
    """
    if os.name != "nt" or not value or len(value) < 3:
        return value
    if not (value[1] == ":" and value[2] in ("\\", "/")):
        return value
    drive = value[0].lower()
    rest = value[3:].replace("\\", "/")
    return f"/mnt/{drive}/{rest}"


def wsl_infra_error(proc: subprocess.CompletedProcess) -> bool:
    """True si el fallo lo produjo el transporte de WSL, no el script.

    ``bash.exe`` de WSL aborta de forma intermitente al spawneárselo con
    ``RPC_S_SYSTEM_HANDLE_TYPE_MISMATCH`` (UTF-16 en stdout). Eso no es un
    veredicto sobre el script y no debe contar ni como PASS ni como FAIL.
    """
    blob = f"{proc.stdout or ''}{proc.stderr or ''}".replace("\x00", "").replace(" ", "")
    return "Wsl/Service/" in blob or "RPC_S_" in blob


def run_sh(script: Path, *args: str, flags: tuple = (), env: dict | None = None,
           attempts: int = 4) -> subprocess.CompletedProcess:
    """Ejecuta un script con bash resolviendo rutas POSIX.

    En el host de desarrollo (Windows) bash no entiende rutas estilo
    ``C:\\ORION OS\\...`` con espacios. Se invoca el script desde su propio
    directorio con el nombre relativo, que es lo mismo que hace systemd en el
    sistema real y no altera lo que el script prueba.
    """
    sh = sh_available()
    if not sh:
        raise unittest.SkipTest("sin shell disponible")
    if env is not None:
        # WSL aborta (RPC_S_SYSTEM_HANDLE_TYPE_MISMATCH) si bash.exe arranca con
        # un bloque de entorno armado a mano: necesita el entorno completo del
        # host. Se parte de os.environ y se superponen sólo las claves pedidas.
        # Ojo: sólo se traduce el valor de las claves que NO vienen de os.environ.
        # Traducir todo (SystemRoot, PATH, TEMP -> /mnt/c/...) deja a bash.exe un
        # entorno inválido para el host y aborta con el mismo RPC_S_...; el
        # síntoma parecía intermitente y en realidad era determinista.
        overrides = {
            k: (to_shell_path(v) if k not in os.environ else v)
            for k, v in env.items()
        }
        env = {**os.environ, **overrides}
        if os.name == "nt":
            # `bash.exe` NO hereda el entorno del proceso padre: WSL sólo copia
            # las variables listadas en WSLENV. Sin esto el script nunca ve R ni
            # ORION_SHELL_BIN, cae a su valor por defecto (que en el guest
            # existe) y un test de "rootfs inexistente" medía otro rootfs.
            # WSLENV va sin flag `/p` porque el valor ya está traducido a POSIX:
            # con `/p` WSL intenta convertirlo de nuevo y descarta la variable.
            compartidas = {
                e.split("/")[0]
                for e in env.get("WSLENV", "").split(":")
                if e
            }
            claves = sorted(k for k in overrides if k not in compartidas)
            env["WSLENV"] = ":".join(
                [e for e in (env.get("WSLENV", ""), *claves) if e]
            )
    for intento in range(attempts):
        proc = subprocess.run(
            [sh, *flags, script.name, *args],
            cwd=str(script.parent), capture_output=True, text=True,
            env=env, timeout=60,
        )
        if not wsl_infra_error(proc):
            return proc
        # El fallo de transporte es una ventana transitoria del servicio WSL:
        # reintentar en el mismo instante cae dentro de ella. Backoff lineal.
        if intento + 1 < attempts:
            time.sleep(0.75 * (intento + 1))
    raise unittest.SkipTest(
        f"WSL no pudo ejecutar {script.name} tras {attempts} intentos "
        "(RPC_S_SYSTEM_HANDLE_TYPE_MISMATCH); no es un veredicto del script"
    )


def is_executable(path: Path) -> bool:
    if not path.is_file():
        return False
    if os.name == "nt":
        # El bit de ejecucion no se conserva en NTFS: basta con que exista y
        # que tenga shebang, que es lo que exige systemd.
        return read(path).startswith("#!")
    return bool(path.stat().st_mode & stat.S_IXUSR)


def parse_asset_map() -> list[tuple[str, str]]:
    rows = []
    for line in read(GRAPHICAL / "assets.map").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        src, _, dst = line.partition("|")
        rows.append((src.strip(), dst.strip()))
    return rows


def parse_packages() -> list[str]:
    out = []
    for line in read(CONFIG / "packages-graphical.txt").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


class ShellStructureTests(unittest.TestCase):
    def test_cmake_declara_qt6_y_qml(self):
        cmake = read(SHELL / "CMakeLists.txt")
        self.assertIn("find_package(Qt6", cmake)
        self.assertIn("Quick", cmake)
        for f in QML_FILES:
            self.assertIn(f, cmake, f"{f} no esta en qt_add_qml_module")
        self.assertIn("install(TARGETS orion-shell", cmake)

    def test_archivos_qml_y_fuentes_existen(self):
        for f in QML_FILES:
            self.assertTrue((SHELL / f).is_file(), f"falta {f}")
        for f in CXX_FILES:
            self.assertTrue((SHELL / "src" / f).is_file(), f"falta src/{f}")

    def test_qml_importa_qtquick(self):
        for f in QML_FILES:
            text = read(SHELL / f)
            self.assertTrue(
                "import QtQuick" in text,
                f"{f} no importa QtQuick",
            )

    def test_theme_usa_paleta_oficial(self):
        theme = read(SHELL / "Theme.qml")
        self.assertIn("pragma Singleton", theme)
        # Paleta del Desktop Visual Final 1.0 y acentos del Brand Kit.
        for color in ("#050A18", "#39A9FF", "#8D73FF", "#16A8FF"):
            self.assertIn(color.lower(), theme.lower(), f"falta el color {color}")
        self.assertIn("/usr/share/orion/assets", theme)

    def test_theme_apunta_a_assets_declarados(self):
        # Desde P1 las rutas viven en AssetPaths (una sola resolucion probada:
        # instalado -> repo -> brand kit). Theme.qml no repite rutas literales,
        # las consume; el literal se valida en src/assetpaths.cpp.
        theme = read(SHELL / "Theme.qml")
        for token in ("AssetPaths.wallpaper", "AssetPaths.symbol", "AssetPaths.appIcon"):
            self.assertIn(token, theme, f"Theme.qml no consume {token}")
        paths = read(SHELL / "src" / "assetpaths.cpp")
        for needle in ("wallpapers/ORION_OS_Wallpaper_Base.svg",
                       "logos/ORION_Simbolo.svg"):
            self.assertIn(needle, paths, f"assetpaths.cpp no resuelve {needle}")
        # El simbolo y el fondo deben estar efectivamente en el mapa de assets.
        destinos = {dst for _, dst in parse_asset_map()}
        self.assertIn("/usr/share/orion/assets/logos/ORION_Simbolo.svg", destinos)
        self.assertIn("/usr/share/orion/assets/wallpapers/ORION_OS_Wallpaper_Base.svg", destinos)

    def test_shell_no_ejecuta_comandos_privilegiados(self):
        for f in CXX_FILES:
            code = read(SHELL / "src" / f)
            for banned in ("system(", "popen(", "sudo ", "pkexec"):
                self.assertNotIn(
                    banned, code,
                    f"src/{f} contiene '{banned}': el shell no debe escalar privilegios",
                )

    def test_shell_no_corre_como_root(self):
        main = read(SHELL / "src" / "main.cpp")
        self.assertIn("getuid", main, "main.cpp debe rechazar la ejecucion como root")
        self.assertIn("geteuid", main.replace("getuid()", "getuid()"))


class AssetMapTests(unittest.TestCase):
    def test_origenes_existen(self):
        rows = parse_asset_map()
        self.assertTrue(rows, "assets.map esta vacio")
        for src, _dst in rows:
            self.assertTrue((REPO / src).is_file(), f"asset inexistente: {src}")

    def test_destinos_absolutos_y_unicos(self):
        rows = parse_asset_map()
        destinos = [dst for _, dst in rows]
        for dst in destinos:
            self.assertTrue(dst.startswith("/usr/share/"), f"destino no absoluto ni de sistema: {dst}")
        self.assertEqual(len(destinos), len(set(destinos)), "hay destinos duplicados en assets.map")

    def test_cubre_brand_kit_y_visual_final(self):
        rows = parse_asset_map()
        srcs = " ".join(src for src, _ in rows)
        self.assertIn("ORION_OS_Brand_Kit/01_Logos/", srcs, "faltan logos del brand kit")
        self.assertIn("ORION_OS_Brand_Kit/02_Iconos/", srcs, "faltan iconos del brand kit")
        self.assertIn("ORION_OS_Brand_Kit/03_Sistema/", srcs, "faltan splash y fondo del brand kit")
        self.assertIn("ORION_OS_Desktop_Visual_Final/assets/", srcs, "falta el fondo oficial")

    def test_hicolor_cubre_todos_los_tamanos(self):
        destinos = [dst for _, dst in parse_asset_map()]
        apps = ("orion", "orion-shell", "orion-asistente", "orion-browser", "orion-center")
        for app in apps:
            for size in ("32", "48", "64", "128", "256", "512"):
                esperado = f"/usr/share/icons/hicolor/{size}x{size}/apps/{app}.png"
                self.assertIn(esperado, destinos, f"falta el icono {app} a {size}px")

    def test_mapa_cubre_todo_el_runtime_de_los_paquetes(self):
        # El mapa debe ser exactamente el runtime de los dos paquetes oficiales:
        # ni falta un asset (test_origenes_existen cubre el otro sentido).
        # La guia de identidad y los LEEME no se instalan.
        esperados = set()
        for sub in ("01_Logos", "02_Iconos", "03_Sistema"):
            for p in (BRAND / sub).rglob("*"):
                if p.is_file():
                    esperados.add(p.relative_to(REPO).as_posix())
        for p in (VISUAL / "assets").rglob("*"):
            if p.is_file():
                esperados.add(p.relative_to(REPO).as_posix())
        declarados = {src for src, _ in parse_asset_map()}
        self.assertEqual(sorted(esperados - declarados), [], "assets del paquete sin destino")
        self.assertEqual(sorted(declarados - esperados), [], "assets declarados que no son del paquete")

    def test_cada_icono_del_brand_kit_tiene_destino(self):
        # Ningun icono del paquete original queda sin instalar: si se agrega uno
        # nuevo al brand kit, este test obliga a declararlo en assets.map.
        origenes = {src for src, _ in parse_asset_map()}
        faltantes = [
            f"desktop/ORION_OS_Brand_Kit/02_Iconos/{p.name}"
            for p in sorted((BRAND / "02_Iconos").iterdir())
            if p.is_file()
            and f"desktop/ORION_OS_Brand_Kit/02_Iconos/{p.name}" not in origenes
        ]
        self.assertEqual(faltantes, [], f"iconos del brand kit sin destino: {faltantes}")

    def test_logos_splash_y_fondo_en_todas_sus_resoluciones(self):
        origenes = {src for src, _ in parse_asset_map()}
        for rel in (
            "desktop/ORION_OS_Brand_Kit/01_Logos/ORION_OS_Logo_Principal_1600px.png",
            "desktop/ORION_OS_Brand_Kit/01_Logos/ORION_Simbolo_Monocromatico_1200px.png",
            "desktop/ORION_OS_Brand_Kit/03_Sistema/ORION_OS_Boot_Splash_1920x1080.png",
            "desktop/ORION_OS_Brand_Kit/03_Sistema/ORION_OS_Wallpaper_1920x1080.jpg",
        ):
            self.assertIn(rel, origenes, f"asset sin destino en assets.map: {rel}")

    def test_assets_declarados_existen_en_disco(self):
        for rel in ("ORION_OS_Brand_Kit/01_Logos/ORION_Simbolo.svg",
                    "ORION_OS_Brand_Kit/02_Iconos/ORION_OS_Icono_64px.png",
                    "ORION_OS_Desktop_Visual_Final/assets/ORION_OS_Wallpaper_Base.svg"):
            self.assertTrue((REPO / "desktop" / rel).is_file(), f"falta desktop/{rel}")
        # Los paquetes originales se conservan intactos (no se editan a mano).
        self.assertTrue(BRAND.is_dir())
        self.assertTrue(VISUAL.is_dir())


class SessionTests(unittest.TestCase):
    def test_scripts_de_sesion_ejecutables(self):
        for name in ("orion-session", "orion-session-shell", "orion-session-fallback",
                     "orion-graphical-mode"):
            path = SESSION / name
            self.assertTrue(is_executable(path), f"{name} no es ejecutable")
            self.assertTrue(read(path).startswith("#!"), f"{name} sin shebang")

    def test_sesion_no_corre_como_root(self):
        text = read(SESSION / "orion-session")
        self.assertIn('id -u', text)
        self.assertIn("root", text)
        self.assertIn("exit 1", text)

    def test_sesion_registra_log_y_reintenta(self):
        text = read(SESSION / "orion-session")
        self.assertIn("session.log", text)
        self.assertIn("ORION_MAX_ATTEMPTS", text)
        self.assertIn("orion-session-fallback", text)
        self.assertIn("kwin_wayland", text)
        self.assertIn("--xwayland", text)

    def test_sesion_fija_dispositivo_drm_para_kwin(self):
        # En QEMU/virtio-gpu KWin no encuentra el DRM por udev aunque /dev/dri
        # exista: la sesion debe fijarlo con KWIN_DRM_DEVICES.
        text = read(SESSION / "orion-session")
        self.assertIn("KWIN_DRM_DEVICES", text)
        self.assertIn("/dev/dri/card*", text)
        unit = read(SESSION / "units" / "orion-session@.service")
        self.assertIn("PrivateDevices=no", unit)
        # Regresion: declarar DevicePolicy/DeviceAllow en una sesion de logind
        # pasa el cgroup de dispositivos a modo closed y produce EPERM en
        # /dev/dri/card0 aunque el nodo sea root:video 0660.
        self.assertNotRegex(unit, r"(?m)^(DeviceAllow|DevicePolicy)=")
        # card0 es root:video 0660 y la sesion arranca antes de que logind
        # aplique ACLs al seat: sin el grupo, el open() da EPERM.
        self.assertIn("SupplementaryGroups=video", unit)
        # Sin VT/seat no hay master DRM: KWin no enumera el dispositivo.
        self.assertIn("StandardInput=tty", unit)
        self.assertIn("TTYPath=/dev/tty1", unit)
        self.assertIn("XDG_SEAT=seat0", unit)

    def test_sesion_diagnostica_negativa_de_buffers_gem(self):
        # En virtualizacion con GPU paravirtualizada el nodo DRM se abre pero el
        # kernel niega los buffers GEM (CREATE_DUMB EACCES). El log debe nombrar
        # ese motivo, no confundirlo con "no hay dispositivo DRM".
        text = read(SESSION / "orion-session")
        self.assertIn("DRM_IOCTL_MODE_CREATE_DUMB", text)
        self.assertIn("No suitable DRM devices", text)
        self.assertIn("ORION_FORCE_VIRTUAL", text)

    def test_shell_runer_falla_si_no_hay_binario(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Sin hold acotado el wrapper mantiene la sesion viva a proposito
            # (no cae a consola): para medir el codigo de salida se limita la
            # retencion a 0s, que sale con 2 de inmediato.
            env = dict(
                os.environ,
                ORION_SHELL_BIN=str(Path(tmp) / "no-existe"),
                ORION_SHELL_HOLD_SECONDS="1",
            )
            proc = run_sh(SESSION / "orion-session-shell", env=env)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)

    def test_units_systemd_correctas(self):
        unit = read(SESSION / "units" / "orion-session@.service")
        self.assertIn("User=%i", unit)
        self.assertNotIn("User=root", unit)
        self.assertIn("ExecStart=/usr/bin/orion-session", unit)
        self.assertIn("WantedBy=orion-graphical.target", unit)
        target = read(SESSION / "units" / "orion-graphical.target")
        self.assertIn("[Unit]", target)

    def test_modo_grafico_no_es_default(self):
        # El target grafico existe pero no se instala como default: el sistema
        # debe poder arrancar en consola.
        self.assertTrue((SESSION / "units" / "orion-graphical.target").is_file())
        installer = read(SESSION / "orion-graphical-mode")
        self.assertIn("set-default multi-user.target", installer)
        self.assertIn("set-default orion-graphical.target", installer)

    def test_entrada_wayland_apunta_a_la_sesion(self):
        entry = read(SESSION / "wayland-sessions" / "orion.desktop")
        self.assertIn("Exec=/usr/bin/orion-session", entry)
        self.assertIn("DesktopNames=ORION", entry)

    def test_kwin_configurado_para_orion(self):
        kwinrc = read(COMPOSITOR / "kwinrc")
        self.assertIn("[Compositing]", kwinrc)
        rules = read(COMPOSITOR / "kwinrulesrc")
        self.assertIn("[General]", rules)


class ScriptTests(unittest.TestCase):
    def test_scripts_tienen_sintaxis_valida(self):
        for name in ("install-graphical.sh", "verify-graphical.sh"):
            path = GRAPHICAL / name
            self.assertTrue(path.is_file(), f"falta {name}")
            proc = run_sh(path, flags=("-n",))
            self.assertEqual(proc.returncode, 0, f"{name}: {proc.stderr}")

    def test_print_packages_expone_la_lista(self):
        proc = run_sh(GRAPHICAL / "install-graphical.sh", "--print-packages")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lista = proc.stdout.split()
        self.assertIn("kwin-wayland", lista)
        self.assertIn("xwayland", lista)
        self.assertGreaterEqual(len(lista), 10)

    def test_verify_falla_con_rootfs_inexistente(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, R=str(Path(tmp) / "rootfs-inexistente"))
            proc = run_sh(GRAPHICAL / "verify-graphical.sh", env=env)
        self.assertNotEqual(proc.returncode, 0, "verify-graphical.sh debe fallar sin rootfs")

    def test_verify_reporta_fail_en_rootfs_vacio(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, R=tmp)
            proc = run_sh(GRAPHICAL / "verify-graphical.sh", env=env)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("FAIL", proc.stdout)
        self.assertNotIn("PASS binario orion-shell", proc.stdout)

    def test_installer_requiere_root_y_usa_el_mapa(self):
        text = read(GRAPHICAL / "install-graphical.sh")
        self.assertIn("assets.map", text)
        self.assertIn("packages-graphical.txt", text)
        self.assertIn("chroot", text)
        self.assertIn("graphical-install.conf", text)
        # Toda instalacion de paquetes ocurre dentro del chroot del rootfs.
        self.assertIn('chroot "$R"', text)


class PackagesTests(unittest.TestCase):
    def test_dependencias_graficas_declaradas(self):
        pkgs = parse_packages()
        for required in ("kwin-wayland", "libwayland-server0", "xwayland",
                         "qt6-base-dev", "libqt6quick6", "libqt6waylandclient6",
                         "qml6-module-qtquick"):
            self.assertIn(required, pkgs, f"falta {required} en packages-graphical.txt")

    def test_integracion_kwin_declarada(self):
        """El compositor no puede cargar decoraciones/overview/cursor sin estos.

        PHASE4-ROOT-CAUSE-REPORT.md §7.2 demuestra que `--no-install-recommends`
        los deja fuera; §8 exige declararlos explicitamente. Se usan los nombres
        reales del indice de Ubuntu 26.04: `kcmutils` NO es paquete (lo es
        `qml6-module-org-kde-kcmutils`) y no existe `qml6-module-org-kde-milou`.
        """
        pkgs = parse_packages()
        for required in ("breeze", "breeze-cursor-theme", "milou", "kwin-addons",
                         "qml6-module-org-kde-kcmutils"):
            self.assertIn(required, pkgs, f"falta {required} en packages-graphical.txt")
        # Nombres inexistentes en apt: declararlos rompe la instalacion del chroot.
        for fantasma in ("kcmutils", "qml6-module-org-kde-milou",
                         "breeze-cursor", "kwin-decorations"):
            self.assertNotIn(fantasma, pkgs,
                             f"{fantasma} no existe en apt; usá el nombre real")

    def test_sin_duplicados(self):
        pkgs = parse_packages()
        self.assertEqual(len(pkgs), len(set(pkgs)), "paquetes duplicados")

    def test_build_integra_la_capa_opcional(self):
        build = read(REPO / "tools" / "build" / "build-base-image.sh")
        self.assertIn("ORION_WITH_GRAPHICAL", build)
        self.assertIn("packages-graphical.txt", build)

    def test_audio_declarado_en_el_manifiesto(self):
        """T4: sin estos paquetes los controles de audio del shell se deshabilitan.

        Medido in-guest el 2026-12-07 (docs/evidence/desktop-mvp/t4-audio-brightness/
        guest-t4.txt): `libspa-0.2-modules` es el que publica el sink de ALSA
        (`spa-0.2/alsa/libspa-alsa.so`); sin él `wpctl get-volume
        @DEFAULT_AUDIO_SINK@` sale rc=2 "no default sink". `wireplumber` provee
        `wpctl`, `pulseaudio-utils` provee `pactl` y el servidor es `pipewire-bin`
        con su compatibilidad `pipewire-pulse`. El daemon `pulseaudio` no va: el
        servidor es PipeWire.
        """
        pkgs = parse_packages()
        for required in ("pipewire-bin", "pipewire-pulse", "wireplumber",
                         "pulseaudio-utils", "libspa-0.2-modules", "brightnessctl"):
            self.assertIn(required, pkgs, f"falta {required} en packages-graphical.txt")
        self.assertNotIn("pulseaudio", pkgs,
                         "el servidor de audio es PipeWire; no declares el daemon pulseaudio")

    def test_audio_de_sesion_habilitado_en_el_build(self):
        """Sin linger no existe /run/user/1000 y la pila de audio no arranca.

        Evidencia: primera corrida T4 (guest-t4-audio-ok.txt archivado) fallaba con
        `Failed to create secure directory (/run/user/1000/pulse)`. La corrección
        son el fichero de linger y las unidades de usuario en default.target.wants,
        que se escriben en el chroot porque ahí no corre systemd.
        """
        build = read(REPO / "tools" / "build" / "build-base-image.sh")
        self.assertIn("var/lib/systemd/linger", build)
        for unit in ("pipewire.socket", "pipewire-pulse.socket", "wireplumber.service"):
            self.assertIn(unit, build)
        self.assertIn("default.target.wants", build)

    def test_regla_udev_de_brillo_instalada(self):
        rule = REPO / "platform" / "system-base" / "config" / "90-orion-backlight.rules"
        self.assertTrue(rule.is_file(), "falta la regla udev de backlight")
        text = read(rule)
        self.assertIn('SUBSYSTEM=="backlight"', text)
        # El nodo va al grupo `video` (el usuario de sesión pertenece a él): sin
        # grupo, `brightnessctl set` falla con "Permission denied" aunque exista
        # el dispositivo (evidencia T4 §6).
        self.assertIn("chgrp video", text)
        build = read(REPO / "tools" / "build" / "build-base-image.sh")
        self.assertIn("90-orion-backlight.rules", build)

    def test_regla_polkit_de_configuracion_instalada(self):
        """T5: Settings cambia hora/hostname sin autenticación interactiva.

        `SettingsPanel` llama a `org.freedesktop.timedate1` y
        `org.freedesktop.hostname1`; sus políticas de serie son `auth_admin` y la
        sesión ORION no tiene agente polkit, así que la llamada D-Bus moría con
        "Interactive authentication required" (deuda §10 del STATUS).
        """
        rule = (REPO / "platform" / "system-base" / "config" / "polkit"
                / "50-orion-settings.rules")
        self.assertTrue(rule.is_file(), "falta la regla polkit de configuración")
        text = read(rule)
        for action in ("org.freedesktop.timedate1.set-timezone",
                       "org.freedesktop.timedate1.set-ntp",
                       "org.freedesktop.hostname1.set-hostname"):
            self.assertIn(action, text, f"la regla no cubre {action}")
        # El grupo de administración de la imagen es `sudo` (Debian/Ubuntu), no
        # `wheel`: la regla tiene que aceptar el que existe de verdad.
        self.assertIn('isInGroup("sudo")', text)
        self.assertIn('isInGroup("wheel")', text)
        self.assertIn("polkit.Result.YES", text)
        # T5 (2026-12-08): el criterio es SOLO grupo. La sesión de escritorio de
        # la imagen no es `local`/`active` para polkit (sesión 1 con seat vacío,
        # ControlGroup vacío y Type=unspecified; medido in-guest en
        # docs/evidence/desktop-mvp/t2-t5/guest-t5.txt), así que exigir sesión
        # niega también el camino legítimo del panel. Si alguien vuelve a atar
        # la regla a una sesión, este test lo tiene que frenar.
        self.assertNotIn("subject.local", text)
        self.assertNotIn("subject.active", text)
        self.assertIn("grupo administrador", text)
        # Instalación en la imagen y demonio que evalúa la regla.
        build = read(REPO / "tools" / "build" / "build-base-image.sh")
        self.assertIn("50-orion-settings.rules", build)
        self.assertIn("/etc/polkit-1/rules.d", build)
        self.assertIn("polkitd", read(REPO / "platform" / "system-base" / "config"
                                      / "packages-graphical.txt"))


if __name__ == "__main__":
    unittest.main()
