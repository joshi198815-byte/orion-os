"""Pruebas del wrapper del shell ORION y del contrato layer-shell (Fase 4).

Cubren las dos causas raiz medidas en el guest (ver
docs/evidence/phase4-virgl/guest-session-report.txt):

1. `zwlr_layer_surface_v1: error 1: the layer surface has a width of 0 but its
   anchor doesn't include the left and the right screen edge` -> KWin mata el
   cliente (shell 255) y con el la sesion. El codigo no debe anunciar nunca un
   eje en 0: lo garantizan completeAnchors()/ensureSized() y las ventanas QML.
2. El wrapper del shell propagaba el estado del crash a `--exit-with-session`,
   asi que CUALQUIER fallo del shell dejaba `orion login:`. Ahora relanza y, si
   se agota, mantiene la sesion viva.

Son pruebas de contrato sobre el texto/estructura del shell script y del codigo
C++/QML: no requieren Qt, ni Wayland, ni un guest.
"""
from __future__ import annotations

import os
import re
import subprocess
import unittest
from pathlib import Path
from shutil import which

REPO = Path(__file__).resolve().parents[2]
SESSION_SHELL = REPO / "desktop" / "session" / "orion-session-shell"
ORION_SESSION = REPO / "desktop" / "session" / "orion-session"
SHELL_DIR = REPO / "desktop" / "shell" / "orion-shell"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def shell_linter() -> str | None:
    for name in ("sh", "bash"):
        found = which(name)
        if found:
            return found
    for candidate in ("/bin/sh", "/usr/bin/sh", "C:/Program Files/Git/bin/bash.exe"):
        if Path(candidate).is_file():
            return candidate
    return None

def shell_syntax_args(sh: str, script: Path) -> list[str]:
    """Argumentos de `sh -n` que funcionan con cualquier bash de Windows.

    Git bash resuelve `C:\\...`, pero el bash de WSL
    (`C:\\Windows\\System32\\bash.exe`) NO: sólo entiende /mnt/<drive>/... y sin
    la traducción sale con "No such file or directory", un falso negativo.
    Tampoco sirve pasar el script por stdin: el pipe desde Python/Node en
    Windows entrega CR en cada final de línea y bash reporta el falso
    `syntax error near unexpected token '${\\r''` aunque el archivo esté en LF.
    """
    normalized = sh.replace("\\", "/").lower()
    if os.name == "nt" and "system32" in normalized:
        resolved = script.resolve()
        target = "/mnt/" + resolved.drive.rstrip(":").lower() + "/"
        target += resolved.as_posix().split(":", 1)[1].lstrip("/")
        return [sh, "-n", target]
    return [sh, "-n", str(script)]


class SessionShellWrapperTest(unittest.TestCase):
    def setUp(self) -> None:
        self.text = read(SESSION_SHELL)

    def test_existe_y_es_sh(self) -> None:
        self.assertTrue(SESSION_SHELL.is_file(), "falta desktop/session/orion-session-shell")
        self.assertTrue(self.text.startswith("#!/bin/sh"), "el wrapper debe ser POSIX sh")

    def test_sintaxis_valida(self) -> None:
        sh = shell_linter()
        if not sh:
            self.skipTest("no hay sh/bash disponible para validar sintaxis")
        # Se pasa la ruta traducida: en Windows el bash de WSL no entiende
        # "C:\..." y stdin agrega CR (ver shell_syntax_args).
        proc = subprocess.run(
            shell_syntax_args(sh, SESSION_SHELL), capture_output=True, text=True
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_no_propaga_el_codigo_de_crash(self) -> None:
        # La causa raiz: `exit "$status"` hacia que KWin cerrara la sesion en
        # cada fallo del shell. Nunca debe volver.
        self.assertNotIn('exit "$status"', self.text)
        self.assertIsNone(
            re.search(r"^\s*exit \$\{?status\}?\s*$", self.text, re.MULTILINE),
            "el wrapper no debe salir con el estado del crash",
        )

    def test_relanza_con_tope(self) -> None:
        self.assertIn("ORION_SHELL_MAX_RESPAWN", self.text)
        self.assertRegex(self.text, r"while :; do")
        self.assertRegex(self.text, r"respawn=\$\(\(respawn \+ 1\)\)")
        # El relanzamiento tiene espera explicita (evita bucle caliente).
        self.assertIn("ORION_SHELL_RESPAWN_DELAY", self.text)

    def test_salida_limpia_solo_con_estado_0(self) -> None:
        self.assertRegex(
            self.text,
            r'if \[ "\$status" -eq 0 \]; then\s*\n\s*log "cierre de sesion solicitado por el shell"\s*\n\s*exit 0',
        )

    def test_agotado_mantiene_la_sesion(self) -> None:
        # Tras agotar relanzamientos no se sale: se queda durmiendo para que
        # KWin conserve la sesion en vez de tirar al usuario a consola.
        self.assertIn("CRITICAL: sesion mantenida viva sin shell", self.text)
        cola = self.text.split("CRITICAL: sesion mantenida viva sin shell", 1)[1]
        self.assertTrue(
            re.search(r"^\s*hold_session\s*$", cola, re.MULTILINE),
            "debe retener la sesion via hold_session",
        )
        self.assertNotRegex(cola, r"^\s*exit 1\s*$")

    def test_binario_ausente_no_tira_la_sesion(self) -> None:
        bloque = self.text.split("no existe el binario del shell", 1)[1]
        self.assertIn("CRITICAL: sesion mantenida sin shell", bloque)
        self.assertTrue(
            re.search(r"^\s*hold_session\s*$", bloque, re.MULTILINE),
            "sin binario tambien se retiene la sesion",
        )

    def test_retencion_acotada_por_entorno(self) -> None:
        # La retencion es configurable para poder medir un codigo de salida
        # real (tests/diagnostico) sin cambiar el contrato de produccion.
        hold = self.text.split("hold_session() {", 1)[1].split("\n}", 1)[0]
        self.assertIn("ORION_SHELL_HOLD_SECONDS", hold)
        self.assertIn("while :; do sleep 3600; done", hold)
        self.assertIn("exit 2", hold)


class OrionSessionInvocationTest(unittest.TestCase):
    """El ciclo de vida shell/KWin lo lleva este script, no el flag de KWin.

    `--exit-with-session=` se midio roto en la imagen (anunciaba el socket y se
    quedaba sin shell, docs/evidence/desktop-mvp/t2-sesion/guest-t2.txt), asi
    que el contrato vigente es: `run_kwin` espera `wayland-0`, lanza el wrapper
    y cierra KWin cuando el shell muere. Ambos backends pasan por ahi.
    """

    def test_usa_el_wrapper_para_ambos_backends(self) -> None:
        text = read(ORION_SESSION)
        self.assertNotIn(
            "\n        --exit-with-session=", text,
            "el flag de KWin no puede volver: se midio sin shell",
        )
        llamadas = re.findall(r"^\s*run_kwin\s+\S", text, re.MULTILINE)
        self.assertEqual(
            len(llamadas), 2,
            "el backend DRM y el virtual deben pasar por run_kwin",
        )
        # El wrapper se lanza dentro de run_kwin, y solo despues del socket.
        cuerpo = text.split("run_kwin() {", 1)[1].split("\n}", 1)[0]
        socket = cuerpo.index('wayland-0" ]')
        lanzamiento = cuerpo.index("orion-session-shell &")
        self.assertLess(socket, lanzamiento,
                        "el shell se lanza despues de que wayland-0 exista")
        self.assertIn('wait "$shell_pid"', cuerpo)
        self.assertIn('kill "$kwin_pid"', cuerpo.split('wait "$shell_pid"', 1)[1],
                      "si el shell muere, KWin se cierra")
        # Sin backend virtual no hay red de seguridad en VM: se exige el flag.
        self.assertIn("run_kwin --virtual", text)


class LayerShellProtocolTest(unittest.TestCase):
    """El protocolo wlr-layer-shell mata la sesion con un eje en 0 sin anclaje."""

    def test_qml_declara_tamano_antes_de_configurar(self) -> None:
        qml = read(SHELL_DIR / "Main.qml")
        self.assertNotIn("width: 0", qml, "ninguna ventana puede anunciar ancho 0")
        self.assertNotIn("height: 0", qml)
        # Cada superficie layer-shell se configura con visible:false explicito y
        # se muestra despues de configure(). Son seis: fondo, barra, dock,
        # overlay, toast de notificaciones y bloqueo.
        self.assertEqual(qml.count("visible: false"), 6,
                         "las seis superficies layer-shell nacen ocultas")
        for name in ("desktopWindow", "topBarWindow", "dockWindow",
                     "overlayWindow", "lockWindow", "toastWindow"):
            self.assertRegex(qml, rf"LayerShell\.configure\(\s*{name}")
            self.assertRegex(qml, rf"{name}(\.|->)show\(\)")

    def test_cpp_nunca_anuncia_cero(self) -> None:
        headers = read(SHELL_DIR / "src" / "layershell_qml.cpp")
        impl = read(SHELL_DIR / "src" / "layershell.cpp")
        self.assertIn("quickWindow->setWidth(targetWidth)", headers)
        self.assertIn("quickWindow->setHeight", headers)
        # completeAnchors complementa el anclaje cuando un eje queda en 0.
        self.assertIn("completeAnchors", impl)
        self.assertRegex(impl, r"anchors \|= kLeft \| kRight")
        self.assertRegex(impl, r"anchors \|= kTop \| kBottom")
        # La traza que permite identificar la superficie culpable.
        self.assertIn('qInfo("orion layerv1:', impl)

    def test_background_y_overlay_no_reservan_espacio(self) -> None:
        headers = read(SHELL_DIR / "src" / "layershell_qml.cpp")
        # exclusiveZone = -1: ninguna de las dos reserva espacio como una banda.
        # Background sigue anunciandose sin anclajes; Overlay paso a anclarse a
        # los cuatro bordes porque sin anclajes KWin no lo componia (medido
        # in-guest 2026-12-09: syncOverlay wanted=true y frame sin panel). Lo que
        # se exige ahora es que ambas sigan con zona exclusiva -1 y que Overlay
        # no reclame teclado.
        self.assertGreaterEqual(headers.count(", -1,"), 2)
        overlay = headers.split("case Overlay:", 1)[1].split("break;", 1)[0]
        self.assertIn("kAnchorsFull", overlay)
        self.assertIn("false", overlay)
        # Paneles anclados a tres bordes: izquierda+derecha para ancho completo.
        self.assertIn("kAnchorsTop", headers)
        self.assertIn("kAnchorsDock", headers)


if __name__ == "__main__":
    unittest.main()
