"""ORION OS — contrato de escritorios virtuales (P5).

Regla del brief: KWin es el UNICO responsable de administrar los escritorios.
El shell lee el estado real y pide cambios; no crea escritorios, no mantiene
listas paralelas y no dibuja un escritorio que el compositor no confirma.

La API quedo verificada in-guest (`docs/evidence/desktop-mvp/p5-escritorios/
guest-p5.txt`, KWin 6.6.7): `/VirtualDesktopManager` publica `count` (u),
`current` (s uuid), `desktops` (a(iss)) y `navigationWrappingAround` (b), y
**no existe `setCurrent()`**: el cambio se hace con `Properties.Set` sobre
`current`. Este test fija ese contrato para que no se reintroduzca la API
supuesta:

  * El backend C++ escribe `current` con `org.freedesktop.DBus.Properties.Set`
    y no llama a un metodo `setCurrent` de KWin.
  * El modulo no crea ni destruye escritorios (`createDesktop`/`removeDesktop`
    no se usan: eso le corresponde al usuario en la configuracion de KWin).
  * La lectura es por eventos: `currentChanged` y `countChanged` estan
    suscriptos y no hay temporizadores de sondeo.
  * La QML usa el objeto real (`VirtualDesktops`) y no un texto fijo.
  * El cambio de escritorio existe en las dos vias: anterior/siguiente y
    seleccion directa.

Ejecutar: python -m unittest discover tests
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"
SRC = SHELL / "src"

CPP = SRC / "kwindesktops.cpp"
HEADER = SRC / "kwindesktops.h"
POLICY = SRC / "virtualdesktops.cpp"
POLICY_HEADER = SRC / "virtualdesktops.h"
MAIN = SRC / "main.cpp"
TOP_BAR = SHELL / "TopBar.qml"
SWITCHER = SHELL / "DesktopSwitcher.qml"
SHELL_MAIN = SHELL / "Main.qml"
EVIDENCE = REPO / "docs" / "evidence" / "desktop-mvp" / "p5-escritorios"
VISUAL = EVIDENCE / "fake-kwin"
BRIDGE = SRC / "shellbridge.cpp"


def read(path: Path) -> str:
    assert path.is_file(), f"falta {path.relative_to(REPO)}"
    return path.read_text(encoding="utf-8", errors="replace")


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


class ApiContractTest(unittest.TestCase):
    """La API usada es la que responde el KWin instalado, no la documentada."""

    @classmethod
    def setUpClass(cls):
        cls.cpp = strip_comments(read(CPP))
        cls.header = strip_comments(read(HEADER))

    def test_no_inventa_set_current(self):
        self.assertNotIn('"setCurrent"', self.cpp,
                         "KWin 6 no publica setCurrent(): se escribe la propiedad current")

    def test_cambia_con_properties_set(self):
        self.assertIn("org.freedesktop.DBus.Properties", self.header + self.cpp)
        self.assertRegex(self.cpp, r'QStringLiteral\("Set"\)',
                         "el cambio de escritorio se hace con Properties.Set")

    def test_escribe_la_propiedad_current(self):
        self.assertRegex(self.cpp, r'"current"',
                         "Properties.Set debe apuntar a la propiedad current")

    def test_kwin_administra_los_escritorios(self):
        for method in ("createDesktop", "removeDesktop", "setDesktopName"):
            self.assertNotIn(f'"{method}"', self.cpp,
                             f"el shell no administra escritorios ({method})")

    def test_lee_las_propiedades_medidas(self):
        for prop in ("desktops", "count", "current", "navigationWrappingAround"):
            self.assertIn(f'"{prop}"', self.cpp,
                          f"falta la lectura de la propiedad {prop}")

    def test_suscribe_senales_y_no_sondea(self):
        for signal in ("currentChanged", "countChanged"):
            self.assertIn(signal, self.cpp, f"falta la suscripcion a {signal}")
        for timer in ("QTimer", "setInterval"):
            self.assertNotIn(timer, self.cpp,
                             "los escritorios se leen por eventos, no por temporizador")
        self.assertNotIn("QTimer", strip_comments(read(POLICY)))

    def test_detecta_desconexion_del_compositor(self):
        # La desaparicion del nombre org.kde.KWin tiene que llegar como evento del
        # bus (QDBusServiceWatcher o la senal ServiceOwnerChanged), no por sondeo.
        hay_watcher = "QDBusServiceWatcher" in self.cpp
        hay_senal = ("NameOwnerChanged" in (self.header + self.cpp)
                     or "ServiceOwnerChanged" in (self.header + self.cpp))
        self.assertTrue(hay_watcher or hay_senal,
                        "la desaparicion de org.kde.KWin debe llegar como evento")
        self.assertIn("availabilityChanged", read(POLICY_HEADER))


class PolicyContractTest(unittest.TestCase):
    """Politica del modulo: errores reales, sin estado ficticio."""

    @classmethod
    def setUpClass(cls):
        cls.cpp = strip_comments(read(POLICY))
        cls.header = strip_comments(read(POLICY_HEADER))

    def test_expone_el_estado_real_a_qml(self):
        for prop in ("available", "count", "current", "currentName", "names",
                     "lastError", "backend"):
            self.assertIn(f"Q_PROPERTY", self.header)
            self.assertRegex(self.header, rf"{prop}\b",
                             f"falta la propiedad {prop} para QML")

    def test_acciones_pedidas_por_el_brief(self):
        for method in ("next", "previous", "activate", "activateId", "refresh"):
            self.assertIn(f"{method}(", self.header,
                          f"falta {method}() en la API del modulo")

    def test_un_rechazo_no_mueve_el_estado(self):
        # El unico punto que escribe m_currentId tras pedir el cambio tiene que
        # estar despues del chequeo de exito del backend.
        m = re.search(r"setCurrent\(id, &error\)(.{0,600})", self.cpp, re.S)
        self.assertIsNotNone(m, "no se encontro la llamada al backend")
        tail = m.group(1)
        fail = tail.find("return false")
        assign = tail.find("m_currentId = id")
        self.assertNotEqual(assign, -1, "el estado no se actualiza al confirmar")
        self.assertLess(fail, assign,
                        "el estado local no puede cambiar si el compositor rechaza")


class WiringTest(unittest.TestCase):
    """El objeto real llega a QML y la barra no inventa datos."""

    @classmethod
    def setUpClass(cls):
        cls.main = read(MAIN)
        cls.top = strip_comments(read(TOP_BAR))
        cls.switcher = strip_comments(read(SWITCHER))
        cls.shell_main = strip_comments(read(SHELL_MAIN))

    def test_backend_y_politica_instanciados(self):
        self.assertIn("KWinDesktopBackend", self.main)
        self.assertIn("VirtualDesktops", self.main)
        self.assertRegex(self.main, r'setContextProperty\(QStringLiteral\("VirtualDesktops"\)',
                         "el objeto tiene que estar expuesto a QML")

    def test_barra_usa_el_estado_real(self):
        self.assertIn("VirtualDesktops.available", self.top)
        self.assertIn("VirtualDesktops.count", self.top.replace("VirtualDesktops.count\"", "X"))
        self.assertIn("VirtualDesktops.current", self.top)
        self.assertNotRegex(self.top, r'text:\s*"Escritorio 1"',
                            "el indicador no puede ser un texto fijo")

    def test_barra_permite_cambiar_de_escritorio(self):
        self.assertIn("VirtualDesktops.previous()", self.top)
        self.assertIn("VirtualDesktops.next()", self.top)

    def test_switcher_selecciona_escritorio_concreto(self):
        self.assertIn("VirtualDesktops.activate", self.switcher,
                      "la seleccion directa usa la API del modulo")
        self.assertIn("VirtualDesktops.names", self.switcher)

    def test_switcher_sin_ventanas_ni_estado_ficticio(self):
        for forbidden in ("Window {", "ApplicationWindow", "fake", "dummy", "mock"):
            self.assertNotIn(forbidden, self.switcher,
                             f"el selector es una superficie del shell, no {forbidden}")

    def test_switcher_integrado_en_el_shell(self):
        self.assertIn("DesktopSwitcher", self.shell_main)
        self.assertIn("desktopSwitcherOpen", self.shell_main)

    def test_sin_temporizadores_de_refresco_en_qml(self):
        # Un Timer puede existir (el reloj), pero ninguno puede consultar al
        # compositor: la unica fuente de actualizacion son sus senales.
        for name, text in (("TopBar.qml", self.top), ("DesktopSwitcher.qml", self.switcher)):
            for block in re.findall(r"Timer\s*\{(?:[^{}]|\{[^{}]*\})*\}", text, re.S):
                self.assertNotIn("VirtualDesktops", block,
                                 f"{name}: ningun Timer debe consultar los escritorios")


class EvidenceTest(unittest.TestCase):
    """La evidencia in-guest existe y sostiene lo que se afirma."""

    def test_evidencia_de_la_api(self):
        probe = EVIDENCE / "guest-p5.txt"
        text = read(probe)
        self.assertIn("org.kde.KWin.VirtualDesktopManager", text)
        self.assertIn('name="count"', text)
        self.assertIn('name="current"', text)
        self.assertIn("currentChanged", text)
        # La sonda dejo constancia de que setCurrent NO existe en esta version.
        self.assertIn("No such method 'setCurrent'", text)

    def test_version_de_kwin_registrada(self):
        text = read(EVIDENCE / "guest-p5.txt")
        m = re.search(r"kwin_pkg=(\S+)", text)
        self.assertIsNotNone(m, "la sonda debe registrar la version de KWin medida")
        self.assertTrue(m.group(1).startswith("4:6."), m.group(1))


class VisualEvidenceTest(unittest.TestCase):
    """El selector se puede abrir desde fuera de QML y hay captura del binario.

    El brief pide "preparar una interaccion visual para cambiar entre
    escritorios": el canal de control del shell (`ShellBridge`) acepta la palabra
    `desktops`, y la corrida con un KWin con la firma medida deja tres hechos
    comprobables: una sola lectura, una escritura real y el estado movido por
    senal.
    """

    def test_canal_de_control_abre_el_selector(self):
        bridge = read(BRIDGE)
        self.assertIn('QStringLiteral("desktops")', bridge,
                      "ShellBridge debe aceptar la palabra 'desktops'")
        self.assertIn("toggleDesktops", bridge)
        self.assertIn("--toggle-desktops", read(MAIN),
                      "el binario debe poder dispararlo: orion-shell --toggle-desktops")
        self.assertIn("onToggleDesktops", read(SHELL_MAIN),
                      "Main.qml debe reaccionar al disparador del bridge")

    def test_captura_del_selector_con_el_binario(self):
        for name in ("05-bar-escritorios.png", "05-selector-escritorios.png"):
            path = VISUAL / name
            self.assertTrue(path.is_file(), f"falta {path.relative_to(REPO)}")
            self.assertGreater(path.stat().st_size, 2000,
                               f"{name} no puede ser una captura vacia")

    def test_kwin_simulado_respeta_la_firma_medida(self):
        log = read(VISUAL / "fake-kwin.log")
        # Una sola lectura al arrancar: si el modulo sondease habria mas GetAll.
        self.assertEqual(log.count("GetAll("), 1, log)
        # El cambio lo pidio el shell con Properties.Set sobre `current`.
        self.assertIn("Set(org.kde.KWin.VirtualDesktopManager, current, ", log)
        # Y el estado nuevo llego por senal (2: la del arranque y la del cambio).
        self.assertEqual(log.count("emit currentChanged("), 2, log)
        # Nunca se intento la API que esta version no publica.
        self.assertNotIn("setCurrent", log)


if __name__ == "__main__":
    unittest.main()
