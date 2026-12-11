"""ORION OS — contrato de Configuración del sistema (componente #10 del Desktop MVP).

El componente estaba PENDIENTE en `docs/roadmap/DESKTOP-MVP-STATUS.md`. La regla
que este contrato hace ejecutable es la del brief: *una función no es
IMPLEMENTADO porque exista un archivo QML o un botón*. Para pasar, el panel tiene
que estar enchufado a una fuente real del sistema y el shell tiene que consumir
lo que ese backend publica.

  * `src/settingsservice.{h,cpp}` publica hoy nombre/zona/NTP leídos de
    `hostnamectl`/`timedatectl`/`/etc`, y escribe por el camino real.
  * Toda escritura privilegiada va por comando con lista de argumentos (sin
    shell), valida antes de invocar y propaga el stderr real.
  * `SettingsPanel.qml` usa el sistema de diseño compartido y no inventa estado.
  * El panel se abre desde los controles rápidos y el shell aplica de verdad las
    preferencias (reloj 24 h en la barra, autoocultado del dock).

Ejecutar: python -m unittest discover tests
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"

HEADER = SHELL / "src" / "settingsservice.h"
SOURCE = SHELL / "src" / "settingsservice.cpp"
PANEL = SHELL / "SettingsPanel.qml"
CMAKE = SHELL / "CMakeLists.txt"
MAIN_CPP = SHELL / "src" / "main.cpp"
MAIN_QML = SHELL / "Main.qml"
QUICK = SHELL / "QuickSettings.qml"
TOPBAR = SHELL / "TopBar.qml"
DOCK = SHELL / "Dock.qml"
SLIDER = SHELL / "OrionSliderRow.qml"

# Propiedades que la UI lee y que deben existir como Q_PROPERTY.
PROPERTIES = [
    "machineName",
    "staticHostname",
    "timezone",
    "ntpEnabled",
    "systemSummary",
    "availableTimezones",
    "time24h",
    "animationsEnabled",
    "dockAutohide",
    "dockScale",
    "dockSpacing",
    "wallpaper",
    "lastError",
    "lastAction",
    "capabilities",
]

# Operaciones invocables desde QML.
INVOKABLES = [
    "refresh",
    "setHostname",
    "setTimezone",
    "setWallpaper",
    "setNtp",
    "setTime24h",
    "setAnimationsEnabled",
    "setDockAutohide",
    "setDockScale",
    "setDockSpacing",
    "preferencesPath",
    "isValidHostname",
]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


class SettingsBackendTest(unittest.TestCase):
    """El backend existe y habla con el sistema real."""

    def setUp(self):
        self.header = read(HEADER)
        self.source = read(SOURCE)

    def test_archivos_existen(self):
        self.assertTrue(HEADER.is_file(), "falta src/settingsservice.h")
        self.assertTrue(SOURCE.is_file(), "falta src/settingsservice.cpp")

    def test_propiedades_publicadas(self):
        for name in PROPERTIES:
            with self.subTest(property=name):
                self.assertRegex(
                    self.header,
                    r"Q_PROPERTY\([^)]*\b" + name + r"\b",
                    f"falta Q_PROPERTY {name}",
                )
                self.assertIn(name + "()", self.header)

    def test_operaciones_invocables(self):
        for name in INVOKABLES:
            with self.subTest(invokable=name):
                self.assertIn("Q_INVOKABLE", self.header)
                self.assertRegex(self.header, r"Q_INVOKABLE[^;]*\b" + name + r"\b")

    def test_lee_el_sistema_de_verdad(self):
        # Fuentes reales, no constantes de ejemplo.
        for token in ["/etc/hostname", "timedatectl", "zoneinfo", "QSysInfo"]:
            with self.subTest(token=token):
                self.assertIn(token, self.source)

    def test_escribe_por_el_camino_real(self):
        for command in ["hostnamectl", "set-timezone", "set-ntp"]:
            with self.subTest(command=command):
                self.assertIn(command, self.source)

    def test_sin_shell_de_por_medio(self):
        # Un hostname con `;` no puede inyectar: los comandos se lanzan con lista
        # de argumentos (QProcess::setProgram/setArguments), nunca vía sh -c.
        for forbidden in ["sh -c", "bash -c", "system(", "popen("]:
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, self.source)

    def test_valida_antes_de_invocar(self):
        # isValidHostname es RFC 1123 y setHostname lo usa antes de hostnamectl.
        self.assertIn("isValidHostname", self.source)
        self.assertRegex(self.source, r"isValidHostname\(trimmed\)")
        self.assertIn("set-timezone", self.source)
        self.assertRegex(self.source, r"zoneinfo/\"\)\s*\+\s*trimmed|zoneinfo\"/\s*\+\s*trimmed")

    def test_errores_reales_propagados(self):
        # El stderr del comando es lo que ve el usuario: no hay success optimista.
        self.assertIn("lastError", self.source)
        self.assertIn("readAllStandardError", self.source)
        # savePreferences devuelve false y llama a fail() en vez de fingir éxito.
        self.assertRegex(self.source, r"file\.commit\(\)")
        self.assertIn("QSaveFile", self.source)

    def test_preferencias_persisten(self):
        self.assertIn("AppConfigLocation", self.source)
        self.assertIn("settings.json", self.source)


class SettingsPanelTest(unittest.TestCase):
    """El panel usa el backend y el sistema de diseño compartido."""

    def setUp(self):
        self.panel = read(PANEL)
        self.main_qml = read(MAIN_QML)
        self.cmake = read(CMAKE)

    def test_panel_existe_y_se_empaqueta(self):
        self.assertTrue(PANEL.is_file(), "falta SettingsPanel.qml")
        self.assertIn("SettingsPanel.qml", self.cmake)

    def test_backend_registrado_en_cmake_y_en_el_contexto(self):
        self.assertIn("src/settingsservice.cpp", self.cmake)
        self.assertIn("src/settingsservice.h", self.cmake)
        self.assertIn("settingsservice.h", read(MAIN_CPP))
        self.assertIn('setContextProperty(QStringLiteral("Settings")', read(MAIN_CPP))

    def test_panel_lee_del_backend(self):
        self.assertIn("OrionSurface {", self.panel)
        for binding in ["Settings.systemSummary", "Settings.timezone", "Settings.ntpEnabled",
                        "Settings.time24h", "Settings.dockAutohide"]:
            with self.subTest(binding=binding):
                self.assertIn(binding, self.panel)

    def test_panel_escribe_por_el_backend(self):
        for call in ["Settings.setHostname", "Settings.setTimezone", "Settings.setNtp",
                     "Settings.setTime24h"]:
            with self.subTest(call=call):
                self.assertIn(call, self.panel)

    def test_muestra_el_motivo_del_fallo(self):
        self.assertIn("Settings.lastError", self.panel)
        self.assertIn("Settings.capabilities", self.panel)

    def test_no_reinventa_estado_ni_colores(self):
        # Estado del sistema: lo publica el backend. Color: Theme.*.
        self.assertNotIn("nmcli", self.panel)
        self.assertNotRegex(self.panel, r"#[0-9A-Fa-f]{6}\b",
                            "el panel no debe fijar colores: usa Theme")

    def test_abierto_desde_la_raiz(self):
        self.assertIn("property bool settingsOpen", self.main_qml)
        self.assertIn("SettingsPanel {", self.main_qml)
        self.assertIn("visible: root.settingsOpen", self.main_qml)
        self.assertIn("settingsOpen", self.main_qml.split("function syncOverlay")[1].split("}")[0],
                      "syncOverlay debe considerar settingsOpen")

    def test_accesible_desde_controles_rapidos(self):
        quick = read(QUICK)
        self.assertIn("signal settingsRequested", quick)
        self.assertIn("settingsRequested()", quick)
        self.assertIn("onSettingsRequested", self.main_qml)

    def test_escape_cierra_el_panel(self):
        # El bloque de Escape enumera los paneles: si falta settingsOpen, Esc no
        # lo cierra aunque la raiz lo abra.
        escape_block = self.main_qml.split('sequence: "Escape"')[1]
        self.assertIn("root.settingsOpen", escape_block)

    def test_zona_es_editable_y_confirmada(self):
        # Regresion real (captura 07): los bindings de la zona referenciaban un
        # identificador no resoluble y Qt dejaba el texto vacio con
        # `ReferenceError: zoneIndex is not defined`. El panel debe tener campo
        # propio y boton de aplicar, no estado implicito.
        self.assertIn("property string draftZone", self.panel)
        self.assertIn("id: zoneField", self.panel)
        self.assertIn("Settings.setTimezone(settingsPanel.draftZone)", self.panel)
        # Sólo código: el comentario que documenta el fallo menciona el nombre.
        code = "\n".join(
            line for line in self.panel.splitlines() if not line.lstrip().startswith("//")
        )
        self.assertNotRegex(code, r"\bzoneIndex\b",
                            "no se puede depender de un identificador fuera del alcance del binding")


class SettingsConsumptionTest(unittest.TestCase):
    """Las preferencias se aplican en el escritorio, no solo se guardan."""

    def test_reloj_respeta_24h(self):
        topbar = read(TOPBAR)
        self.assertIn("Settings.time24h", topbar)
        self.assertIn("h:mm AP", topbar)

    def test_dock_respeta_autoocultado(self):
        dock = read(DOCK)
        self.assertIn("Settings.dockAutohide", dock)
        self.assertRegex(dock, r"onExited:\s*if \(Settings\.dockAutohide\)")

    def test_dock_aplica_tamano_y_espaciado_reales(self):
        """5.3: el dock deriva su geometria de la preferencia, no de una constante.

        Si `Theme.dockHeight` quedara fijo, el ajuste del panel seria decorativo.
        """
        dock = read(DOCK)
        for token in ["Settings.dockScale", "Settings.dockSpacing"]:
            with self.subTest(token=token):
                self.assertIn(token, dock)
        self.assertNotRegex(dock, r"height:\s*Theme\.dockHeight\b",
                            "el dock debe usar la altura derivada, no el token fijo")

    def test_dock_escala_y_espaciado_acotados_y_persistidos(self):
        source = read(SOURCE)
        for token in ["kDockScaleMin", "kDockScaleMax", "kDockSpacingMin",
                      "kDockSpacingMax", "qBound"]:
            with self.subTest(token=token):
                self.assertIn(token, source)
        for key in ["dockScale", "dockSpacing"]:
            with self.subTest(key=key):
                # Sin escritura y lectura no sobrevive al reinicio de la sesion.
                self.assertIn('object.insert(QStringLiteral("%s")' % key, source)
                self.assertIn('object.contains(QStringLiteral("%s")' % key, source)

    def test_panel_de_configuracion_senala_el_contenido_fuera_de_vista(self):
        """Evidencia 1920x1080 (commit f58dd76): el panel se acota a
        Theme.sidePanelMaxHeight y, con la seccion Escritorio completa, los
        deslizadores del dock quedaban fuera del marco sin ninguna senal de scroll."""
        panel = read(PANEL)
        self.assertIn("id: scrollHint", panel)
        self.assertRegex(panel, r"visible:\s*flick\.contentHeight\s*>\s*viewport")
        self.assertIn("contentHeight: column.implicitHeight", panel)
        self.assertIn("clip: true", panel)
        # Sin dependencia nueva: el panel no importa QtQuick.Controls hoy.
        self.assertNotIn("ScrollBar", panel.split("OrionSurface")[0])

    def test_fila_de_deslizador_no_recorta_la_etiqueta_del_valor(self):
        """Regresion visual (captura 07-configuracion): el hueco entre label y valor
        era `row.width - scale(150)` y el texto salia como "1(" en vez de "100 %".

        El hueco tiene que calcularse con los anchos implicitos de los textos.
        """
        slider = read(SLIDER)
        self.assertNotIn("Theme.scale(150)", slider)
        self.assertRegex(slider, r"- labelText\.implicitWidth")
        self.assertRegex(slider, r"- valueText\.implicitWidth")
        for ident in ["id: labelText", "id: valueText", "id: trailingText"]:
            with self.subTest(ident=ident):
                self.assertIn(ident, slider)

    def test_deslizador_resincroniza_el_valor_recortado(self):
        """Review 2026-12-11: arrastrar rompe el binding de `value` en Slider.

        Si el consumidor recorta (el backend acota el tamano del dock a 70..160 %),
        sin re-sincronizar el control seguia mostrando el numero pedido y no el
        aplicado. `SettingsPanel` afirma que muestra el valor real: esto lo sostiene.
        """
        slider = read(SLIDER)
        moved = slider.split("onMoved:", 1)
        self.assertEqual(len(moved), 2, "OrionSliderRow debe tener un onMoved")
        body = moved[1][:400]
        self.assertIn("row.moved(value)", body)
        self.assertRegex(body, r"slider\.value\s*=\s*row\.value")

    def test_setters_del_dock_emiten_una_sola_vez_y_reportan_lo_aplicado(self):
        source = read(SOURCE)
        for name in ["setDockScale", "setDockSpacing"]:
            with self.subTest(setter=name):
                start = source.index("SettingsService::%s(" % name)
                end = source.index("\n}\n", start)
                body = source[start:end]
                # Un unico camino de salida hacia la UI: si hay dos `emit changed()`
                # sueltos la UI puede leer un estado intermedio.
                self.assertEqual(body.count("emit changed();"), 1,
                                 "%s debe emitir changed() una sola vez" % name)
                self.assertIn("return applied;", body)
                self.assertIn("qBound", body)

    def test_deslizador_declara_rango_y_paso(self):
        """Regresion: `from`/`to`/`stepSize` se fijaban en SettingsPanel sin que
        OrionSliderRow las declarara -> propiedad inexistente en QML y rango 0..100."""
        slider = read(SLIDER)
        for prop in ["property real from", "property real to", "property real stepSize"]:
            with self.subTest(prop=prop):
                self.assertIn(prop, slider)
        for binding in ["from: row.from", "to: row.to", "stepSize: row.stepSize"]:
            with self.subTest(binding=binding):
                self.assertIn(binding, slider)

    def test_panel_ajusta_el_dock_con_el_rango_del_backend(self):
        panel = read(PANEL)
        for call in ["Settings.setDockScale", "Settings.setDockSpacing"]:
            with self.subTest(call=call):
                self.assertIn(call, panel)
        # El rango del deslizador no puede salirse del que recorta el backend.
        for bound in ["from: 70", "to: 160", "from: 50", "to: 200"]:
            with self.subTest(bound=bound):
                self.assertIn(bound, panel)

    def test_paneles_usan_el_sistema_de_diseno(self):
        panel = read(PANEL)
        self.assertIn("OrionMenuRow {", panel)
        self.assertIn("OrionIconButton {", panel)
        # Ningun glifo suelto: la iconografia sale de Theme.glyph.
        self.assertIn("Theme.glyph.", panel)


if __name__ == "__main__":
    unittest.main()
