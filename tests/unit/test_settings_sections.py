"""T3.2 - filas del panel de Configuracion (P1-P8).

El panel crecio en `d3e0f44` / `f58dd76` / `e078ec7` sin una matriz que dijera,
seccion por seccion, contra que backend esta cableada. Este test fija ese
contrato y falla cuando una seccion:

* se lee de una propiedad que el backend no expone (el binding queda en
  `undefined` en silencio, como paso con `zoneIndex` en la captura 07);
* es decorativa: muestra un valor pero no llama a ningun setter;
* declara un setter que no tiene definicion (header sin `.cpp`);
* trae dato mock (placeholder, TODO, dummy, mock, lorem).

Las aserciones van sobre el **bloque de la fila**, no sobre el archivo entero:
si una fila se borra, su ancla desaparece y el test falla. El caso negativo que
prueba que esto detecta de verdad esta versionado en `MatrizDetectaTest`.

Se verifica por texto porque el panel es QML y no hay runtime Qt en el host de
CI (misma decision que `test_settings_service.py`).
"""

from __future__ import annotations

import re
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"
PANEL = SHELL / "SettingsPanel.qml"
SERVICE_H = SHELL / "src" / "settingsservice.h"
SERVICE_CPP = SHELL / "src" / "settingsservice.cpp"


@dataclass(frozen=True)
class Section:
    """Una fila del panel y el backend contra el que esta cableada.

    `anchor` es el texto unico que abre la fila en el QML: es lo que permite
    recortar el bloque y evitar que una mencion suelta en otra parte del
    archivo haga pasar la asercion.
    """

    spec: str
    anchor: str
    prop: str
    # `setter` vacio = fila de solo lectura (M14): se exige `source` en su lugar.
    setter: str = ""
    # 7.1 y 7.2 editan un borrador (`draftName`/`draftZone`) declarado en la
    # raiz del panel; la lectura vive ahi, no dentro de la fila. `read_binding`
    # fija esa declaracion EXACTA: buscar el nombre "en cualquier parte del
    # panel" dejaria pasar la fila aunque su binding se hubiera roto.
    read_scope: str = "block"  # "block" | "panel"
    read_binding: str = ""
    # Textos exactos que deben leerse dentro de la fila cuando es de solo lectura
    # (ej. `OrionVersion`). Nunca se acepta texto escrito a mano, y se exigen
    # TODAS las fuentes: si el bloque muestra version y kernel, ambos se miden.
    source: tuple[str, ...] = ()


# Matriz vigente. Si se agrega una seccion al panel, entra aca con su setter.
SECTIONS: tuple[Section, ...] = (
    Section(
        "P1 identidad del equipo",
        "id: applyName",
        "staticHostname",
        "setHostname",
        "panel",
        "property string draftName: Settings.staticHostname",
    ),
    Section(
        "P2 zona horaria",
        "id: applyZone",
        "timezone",
        "setTimezone",
        "panel",
        "property string draftZone: Settings.timezone",
    ),
    Section("P3 hora automatica (NTP)", 'label: qsTr("Sincronizar hora por NTP")', "ntpEnabled", "setNtp"),
    Section("P4 formato de hora", 'label: qsTr("Reloj en formato 24 h")', "time24h", "setTime24h"),
    Section("P5 animaciones", 'label: qsTr("Animaciones")', "animationsEnabled", "setAnimationsEnabled"),
    Section(
        "P6 dock autooculto",
        'label: qsTr("Ocultar el dock automáticamente")',
        "dockAutohide",
        "setDockAutohide",
    ),
    Section("P7 tamano del dock", 'label: qsTr("Tamaño del dock")', "dockScale", "setDockScale"),
    Section("P8 espaciado del dock", 'label: qsTr("Espaciado del dock")', "dockSpacing", "setDockSpacing"),
    # 5.3: posicion del dock. El backend solo acepta bottom/top (el dock es un
    # Row horizontal); la fila alterna y muestra lo realmente aplicado.
    Section(
        "P14 posicion del dock",
        'label: qsTr("Posición del dock")',
        "dockPosition",
        "setDockPosition",
    ),
    # Solo lectura: no se configura nada, pero lo que muestra son valores reales
    # (`OrionVersion` de main.cpp:478 y el kernel de systemservices.cpp:390).
    Section(
        "P9 informacion de orion",
        "id: orionInfo",
        "",
        "",
        "block",
        "",
        ("OrionVersion", "SystemServices.hardwareState.kernel"),
    ),
    # Solo lectura (M7, 8.1 / T3.1): inventario real de CPU/RAM/GPU/discos leido
    # de /proc/cpuinfo, /proc/meminfo, /sys/class/drm y /sys/block.
    Section(
        "P21 dispositivos",
        "id: devicesSection",
        "",
        "",
        "block",
        "",
        (
            "SystemServices.hardwareState.inventory",
            "SystemServices.hardwareState.disks",
            "SystemServices.hardwareState.kernel",
        ),
    ),
    # T2.3 (5.1): selector de fondo. Las variantes se enumeran de la carpeta de
    # fondos (`AssetPaths.wallpapers`); elegir una persiste en las preferencias.
    Section(
        "P22 fondo de escritorio",
        "id: wallpaperSection",
        "wallpaper",
        "setWallpaper",
    ),
)

# Dato inventado. Con fronteras de palabra: `placeholderText` es un control
# real y `TODOS` no es un TODO.
MOCK_PATTERNS: tuple[str, ...] = (
    r"\bTODO\b",
    r"\bFIXME\b",
    r"\bplaceholder(?!Text)\b",
    r"\bdummy\b",
    r"\bmock\b",
    r"\blorem\b",
)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def strip_comments_qml(text: str) -> str:
    """Quita comentarios `//` y `/* */` respetando los literales de comillas.

    Sin esto, un `text: "a /* b"` borraria codigo real y la auditoria mediria
    otra cosa que la que se muestra en pantalla.
    """
    out: list[str] = []
    i = 0
    n = len(text)
    in_string = False
    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if text.startswith("//", i):
            newline = text.find("\n", i)
            if newline < 0:
                break
            i = newline
            continue
        if text.startswith("/*", i):
            close = text.find("*/", i + 2)
            i = n if close < 0 else close + 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def read_properties(header: str) -> set[str]:
    return set(re.findall(r"Q_PROPERTY\(\s*[\w:<>, *]+?\b(\w+)\s+READ", header))


def row_slices(panel: str, anchors: Sequence[str]) -> dict[str, str]:
    """Bloque de cada fila: desde su ancla hasta el inicio de la fila siguiente."""
    found: list[tuple[int, str]] = []
    for anchor in anchors:
        index = panel.find(anchor)
        if index >= 0:
            found.append((index, anchor))
    found.sort()
    slices: dict[str, str] = {}
    for position, (index, anchor) in enumerate(found):
        end = found[position + 1][0] if position + 1 < len(found) else len(panel)
        slices[anchor] = panel[index:end]
    return slices


def check_sections(
    panel: str,
    header: str,
    cpp: str,
    sections: Sequence[Section] = SECTIONS,
) -> list[str]:
    """Devuelve los problemas del contrato. Lista vacia = cableado real."""
    problems: list[str] = []
    if not sections:
        # Matriz vacia = verde vacuo: ningun cableado queda verificado.
        return ["la matriz esta vacia: no hay ninguna seccion que verificar"]
    properties = read_properties(header)
    slices = row_slices(panel, [section.anchor for section in sections])

    for section in sections:
        block = slices.get(section.anchor)
        if block is None:
            problems.append(f"{section.spec}: la fila no existe en el panel ({section.anchor!r})")
            continue
        if not section.setter:
            # Fila de solo lectura: no hay nada que configurar, pero todo lo que
            # muestra tiene que salir de una fuente real del shell.
            if not section.source:
                problems.append(f"{section.spec}: fila de solo lectura sin fuente declarada")
            for source in section.source:
                if source not in block:
                    problems.append(f"{section.spec}: la fila no lee {source}")
            continue
        if section.prop not in properties:
            problems.append(f"{section.spec}: {section.prop} no es Q_PROPERTY del backend")
        if section.read_binding:
            # Lectura en la raiz del panel: se exige el binding exacto.
            if section.read_binding not in panel:
                problems.append(
                    f"{section.spec}: falta el binding {section.read_binding!r} en el panel"
                )
        else:
            if not re.search(rf"Settings\.{section.prop}\b", block):
                problems.append(f"{section.spec}: la fila no lee Settings.{section.prop}")
        if not re.search(rf"Settings\.{section.setter}\s*\(", block):
            problems.append(f"{section.spec}: la fila no invoca Settings.{section.setter}()")
        if not re.search(rf"Q_INVOKABLE[^\n]*\b{section.setter}\s*\(", header):
            problems.append(f"{section.spec}: {section.setter} no esta declarado Q_INVOKABLE")
        if not re.search(rf"\bSettingsService::{section.setter}\s*\(", cpp):
            problems.append(f"{section.spec}: {section.setter} no esta definido en settingsservice.cpp")

    for duplicate in _duplicate_anchors(sections):
        problems.append(f"ancla repetida en la matriz: {duplicate!r}")

    return problems


def _duplicate_anchors(sections: Sequence[Section]) -> list[str]:
    seen: dict[str, int] = {}
    for section in sections:
        seen[section.anchor] = seen.get(section.anchor, 0) + 1
    return [anchor for anchor, count in seen.items() if count > 1]


def mock_hits(panel: str) -> list[str]:
    return [pattern for pattern in MOCK_PATTERNS if re.search(pattern, panel)]


class SettingsSectionsTest(unittest.TestCase):
    """Matriz por seccion sobre el panel de hoy: lectura real, escritura real, sin mock."""

    @classmethod
    def setUpClass(cls) -> None:
        missing = [path for path in (PANEL, SERVICE_H, SERVICE_CPP) if not path.is_file()]
        if missing:
            # Falla ruidoso: un archivo del contrato ausente no puede pasar como skip.
            raise AssertionError(
                "faltan archivos del contrato: "
                + ", ".join(str(path.relative_to(REPO)) for path in missing)
            )
        cls.panel = strip_comments_qml(read(PANEL))
        cls.header = read(SERVICE_H)
        cls.cpp = read(SERVICE_CPP)

    def test_el_contrato_del_panel_esta_cumplido(self) -> None:
        problems = check_sections(self.panel, self.header, self.cpp)
        self.assertEqual(problems, [], "fallos de la matriz T3.2:\n" + "\n".join(problems))

    def test_todo_identificador_settings_del_panel_resuelve(self) -> None:
        """Red general: ningun `Settings.foo` del QML queda colgado."""
        properties = read_properties(self.header)
        backend = self.header + "\n" + self.cpp
        unknown: list[str] = []
        for name, call in sorted(set(re.findall(r"Settings\.(\w+)(\s*\()?", self.panel))):
            if name in properties:
                continue
            if re.search(rf"\b{name}\s*\(", backend):
                continue
            unknown.append(name + ("()" if call else ""))
        self.assertEqual(
            unknown,
            [],
            "el panel usa miembros que el backend no tiene: " + ", ".join(unknown),
        )

    def test_el_panel_no_usa_datos_mock(self) -> None:
        hits = mock_hits(self.panel)
        self.assertEqual(
            hits,
            [],
            "SettingsPanel.qml contiene marcadores de dato inventado: " + ", ".join(hits),
        )

    def test_la_matriz_cubre_las_nueve_secciones_implementadas(self) -> None:
        """Un `SECTIONS` recortado no puede pasar verde."""
        specs = {section.spec.split()[0] for section in SECTIONS}
        expected = {f"P{index}" for index in range(1, 10)}
        self.assertEqual(
            sorted(expected - specs),
            [],
            "la matriz perdio filas implementadas en el panel",
        )

    def test_las_anclas_del_contrato_apuntan_a_una_sola_fila(self) -> None:
        for section in SECTIONS:
            with self.subTest(section=section.spec):
                self.assertEqual(
                    self.panel.count(section.anchor),
                    1,
                    f"el ancla {section.anchor!r} no es unico: el bloque seria ambiguo",
                )


class MatrizDetectaTest(unittest.TestCase):
    """Caso negativo versionado: la matriz tiene que fallar cuando debe.

    Se corre sobre QML sintetico, sin depender del panel real. Antes esto vivia
    en `.jarvis/scripts/` (no versionado), asi que un contrato degradado pasaba
    verde en un clon limpio.
    """

    HEADER = (
        "class SettingsService : public QObject {\n"
        "    Q_PROPERTY(QString timezone READ timezone NOTIFY changed)\n"
        "    Q_INVOKABLE bool setTimezone(const QString &zone);\n"
        "};\n"
    )
    CPP = "bool SettingsService::setTimezone(const QString &zone) { return true; }\n"

    def _panel(self, body: str) -> str:
        return 'import QtQuick\nItem {\n    id: root\n' + body + "\n}\n"

    def test_contrato_minimo_valido_no_reporta_problemas(self) -> None:
        panel = self._panel(
            '    OrionMenuRow {\n'
            '        label: qsTr("Zona")\n'
            "        detail: Settings.timezone\n"
            "        onActivated: Settings.setTimezone(Settings.timezone)\n"
            "    }"
        )
        section = Section("7.2 zona horaria", 'label: qsTr("Zona")', "timezone", "setTimezone", "block")
        self.assertEqual(check_sections(panel, self.HEADER, self.CPP, (section,)), [])

    def test_detecta_propiedad_que_el_backend_no_expone(self) -> None:
        panel = self._panel(
            '    OrionMenuRow {\n'
            '        label: qsTr("Zona")\n'
            "        detail: Settings.zoneIndex\n"
            "        onActivated: Settings.setTimezone(\"UTC\")\n"
            "    }"
        )
        section = Section("7.2 zona horaria", 'label: qsTr("Zona")', "zoneIndex", "setTimezone")
        problems = check_sections(panel, self.HEADER, self.CPP, (section,))
        self.assertTrue(any("no es Q_PROPERTY" in problem for problem in problems), problems)

    def test_detecta_fila_decorativa_sin_setter(self) -> None:
        panel = self._panel(
            '    OrionMenuRow {\n'
            '        label: qsTr("Zona")\n'
            "        detail: Settings.timezone\n"
            "    }"
        )
        section = Section("7.2 zona horaria", 'label: qsTr("Zona")', "timezone", "setTimezone")
        problems = check_sections(panel, self.HEADER, self.CPP, (section,))
        self.assertTrue(any("no invoca Settings.setTimezone()" in problem for problem in problems), problems)

    def test_detecta_fila_borrada(self) -> None:
        panel = self._panel('    Text { text: qsTr("otra cosa") }')
        section = Section("7.2 zona horaria", 'label: qsTr("Zona")', "timezone", "setTimezone")
        problems = check_sections(panel, self.HEADER, self.CPP, (section,))
        self.assertTrue(any("la fila no existe" in problem for problem in problems), problems)

    def test_detecta_setter_sin_definicion_en_el_cpp(self) -> None:
        """Header con la declaracion y `.cpp` sin el cuerpo: no es invocable."""
        panel = self._panel(
            '    OrionMenuRow {\n'
            '        label: qsTr("Zona")\n'
            "        detail: Settings.timezone\n"
            "        onActivated: Settings.setTimezone(Settings.timezone)\n"
            "    }"
        )
        section = Section("7.2 zona horaria", 'label: qsTr("Zona")', "timezone", "setTimezone")
        problems = check_sections(panel, self.HEADER, "# nada\n", (section,))
        self.assertTrue(any("no esta definido" in problem for problem in problems), problems)

    def test_matriz_vacia_no_pasa_verde(self) -> None:
        problems = check_sections(self._panel(""), self.HEADER, self.CPP, ())
        self.assertTrue(any("matriz esta vacia" in problem for problem in problems), problems)

    def test_detecta_binding_de_lectura_roto_en_la_raiz(self) -> None:
        """7.1/7.2 leen un borrador de la raiz: si ese binding cambia, debe fallar."""
        panel = self._panel(
            "    property string draftZone: Settings.otraCosa\n"
            "    OrionIconButton {\n"
            "        id: applyZone\n"
            "        onActivated: Settings.setTimezone(settingsPanel.draftZone)\n"
            "    }"
        )
        section = Section(
            "7.2 zona horaria",
            "id: applyZone",
            "timezone",
            "setTimezone",
            "panel",
            "property string draftZone: Settings.timezone",
        )
        problems = check_sections(panel, self.HEADER, self.CPP, (section,))
        self.assertTrue(any("falta el binding" in problem for problem in problems), problems)

    def test_fila_de_solo_lectura_exige_fuente_real(self) -> None:
        """Una fila informativa sin binding seria texto escrito a mano."""
        panel = self._panel(
            '    Text {\n        id: orionInfo\n        text: qsTr("ORION 1.0")\n    }'
        )
        section = Section("P9 informacion", "id: orionInfo", "", "", "block", "", ("OrionVersion",))
        problems = check_sections(panel, self.HEADER, self.CPP, (section,))
        self.assertTrue(any("no lee OrionVersion" in problem for problem in problems), problems)

    def test_fila_de_solo_lectura_exige_todas_sus_fuentes(self) -> None:
        """Si el bloque muestra version y kernel, borrar el kernel tiene que fallar."""
        panel = self._panel(
            '    Text {\n        id: orionInfo\n'
            '        text: qsTr("ORION %1").arg(OrionVersion)\n    }'
        )
        section = Section(
            "P9 informacion",
            "id: orionInfo",
            "",
            "",
            "block",
            "",
            ("OrionVersion", "SystemServices.hardwareState.kernel"),
        )
        problems = check_sections(panel, self.HEADER, self.CPP, (section,))
        self.assertTrue(
            any("no lee SystemServices.hardwareState.kernel" in problem for problem in problems),
            problems,
        )

    def test_fila_de_solo_lectura_con_fuente_valida_no_reporta(self) -> None:
        panel = self._panel(
            '    Text {\n        id: orionInfo\n'
            '        text: qsTr("ORION %1").arg(OrionVersion)\n    }'
        )
        section = Section("P9 informacion", "id: orionInfo", "", "", "block", "", ("OrionVersion",))
        self.assertEqual(check_sections(panel, self.HEADER, self.CPP, (section,)), [])

    def test_detecta_mock_con_fronteras_de_palabra(self) -> None:
        self.assertTrue(mock_hits('text: "TODO: cablear"'))
        self.assertTrue(mock_hits('text: "valor dummy"'))
        # No son mock: control real y plural.
        self.assertEqual(mock_hits('placeholderText: qsTr("host")'), [])
        self.assertEqual(mock_hits('text: qsTr("TODOS los servicios")'), [])

    def test_el_strip_respeta_los_literales(self) -> None:
        """Un `/*` dentro de un string no puede comerse el codigo siguiente."""
        source = 'Text { text: "a /* b"; visible: Settings.timezone } // fin\n'
        self.assertIn("Settings.timezone", strip_comments_qml(source))
        self.assertIn('"a /* b"', strip_comments_qml(source))
        self.assertNotIn("fin", strip_comments_qml(source))


# --- Servicios del sistema: M2 (pantalla), M3 (sonido), M4 (red) ----------
# Estas filas no pasan por `SettingsService`: escriben contra el sistema
# (wpctl/pactl/brightnessctl/nmcli) via `SystemServices`. Misma regla: lectura
# real, setter Q_INVOKABLE con cuerpo en el .cpp, y todo dentro del bloque.
SYSTEM_H = SHELL / "src" / "systemservices.h"
SYSTEM_CPP = SHELL / "src" / "systemservices.cpp"
SESSION_H = SHELL / "src" / "sessionmanager.h"
SESSION_CPP = SHELL / "src" / "sessionmanager.cpp"
MAIN_QML = SHELL / "Main.qml"


@dataclass(frozen=True)
class ServiceRow:
    spec: str
    anchor: str
    prop: str
    setters: tuple[str, ...]
    # Quien ejecuta la accion. Las filas de `Settings` no llegan aca: estas
    # escriben al sistema y pueden repartirse entre dos objetos QML.
    owner: str = "SystemServices"
    reader: str = "SystemServices"
    # Verbos que el backend tiene que aceptar en su allowlist cerrada. Hoy solo
    # `SessionManager`: sin esto, sacar "suspend" de `allowedVerbs()` dejaba
    # `suspend()` compilando, el contrato verde y el boton muerto en runtime
    # ("verbo systemctl no permitido").
    verbs: tuple[str, ...] = ()
    # Fila de solo lectura: muestra estado real pero no escribe. Se exige igual
    # que lea la `Q_PROPERTY` de su backend; lo unico que no se puede pedir es un
    # setter, porque no hay ninguno (crear cuentas, cambiar el cortafuegos o
    # instalar apps no son acciones de este panel hoy).
    readonly: bool = False


# Matriz de servicios vigente (P10-P13 del panel).
SERVICE_ROWS: tuple[ServiceRow, ...] = (
    ServiceRow("P10 red", "id: networkSection", "networkState", ("setNetworkEnabled",)),
    ServiceRow(
        "P11 audio",
        "id: audioSection",
        "audioState",
        ("adjustAudioVolume", "toggleAudioMute"),
    ),
    ServiceRow("P12 brillo", "id: brightnessSection", "hardwareState", ("setBrightness",)),
    # M6 energia: el estado sale de `SystemServices.powerState` (logind/sysfs) y
    # la accion de `SessionManager`, que ya apagaba y reiniciaba el equipo.
    # M8 teclado y raton: dispositivos reales de /proc/bus/input/devices y
    # layout real de `localectl`. El setter escribe con `localectl
    # set-x11-keymap` (por polkit fuera de root) y devuelve false con el stderr
    # real cuando el sistema lo rechaza.
    ServiceRow("P15 teclado y raton", "id: inputSection", "inputState", ("setKeyboardLayout",)),
    ServiceRow(
        "P13 energia",
        "id: energySection",
        "powerState",
        ("suspend", "powerOff"),
        "SessionManager",
        verbs=("suspend", "poweroff"),
    ),
    # M12 actualizaciones: el conteo sale de la simulacion real de apt
    # (`apt-get -s upgrade`, sin root) y el refresco del indice va por polkit
    # (`apt-get update`). Si el sistema lo rechaza, el mensaje es el stderr real.
    ServiceRow("P16 actualizaciones", "id: updatesSection", "updatesState", ("refreshUpdates",)),
    # M5 bluetooth: adaptadores de /sys/class/bluetooth + estado de rfkill. El
    # setter escribe con `rfkill block|unblock bluetooth` (por pkexec fuera de
    # root) y devuelve false si el adaptador sigue bloqueado por hardware.
    ServiceRow(
        "P17 bluetooth",
        "id: bluetoothSection",
        "bluetoothState",
        ("setBluetoothEnabled",),
    ),
    # M9/M10/M11: filas de solo lectura. Sus datos salen de /etc/passwd+logind,
    # del kernel/ufw/polkit y de los *.desktop instalados; no hay setter porque
    # el panel no crea cuentas, no cambia el cortafuegos ni instala apps.
    ServiceRow("P18 usuarios", "id: accountsSection", "accountsState", (), readonly=True),
    ServiceRow("P19 seguridad", "id: securitySection", "securityState", (), readonly=True),
    ServiceRow(
        "P20 aplicaciones",
        "id: applicationsSection",
        "applicationsState",
        (),
        readonly=True,
    ),
)


def check_service_rows(
    panel: str,
    header: str,
    cpp: str,
    rows: Sequence[ServiceRow] = SERVICE_ROWS,
    extra: dict[str, tuple[str, str]] | None = None,
) -> list[str]:
    """Contrato de las filas que escriben al sistema. Lista vacia = cableado real.

    `header`/`cpp` son siempre los de `SystemServices`, que es quien expone el
    estado (`Q_PROPERTY`). `extra` trae el backend de las filas cuyo `owner` no
    es `SystemServices` (hoy `SessionManager`), con su header y su `.cpp`.
    """
    problems: list[str] = []
    if not rows:
        return ["la matriz de servicios esta vacia: no hay ninguna fila que verificar"]
    properties = read_properties(header)
    slices = row_slices(panel, [row.anchor for row in rows])
    backends = {"SystemServices": (header, cpp)}
    backends.update(extra or {})

    for row in rows:
        block = slices.get(row.anchor)
        if block is None:
            problems.append(f"{row.spec}: la fila no existe en el panel ({row.anchor!r})")
            continue
        if row.prop not in properties:
            problems.append(f"{row.spec}: {row.prop} no es Q_PROPERTY de systemservices.h")
        if not re.search(rf"{re.escape(row.reader)}\.{row.prop}\b", block):
            problems.append(f"{row.spec}: la fila no lee {row.reader}.{row.prop}")
        if not row.setters and not row.readonly:
            problems.append(f"{row.spec}: fila de servicios sin setter declarado")
        backend = backends.get(row.owner)
        if backend is None:
            problems.append(f"{row.spec}: no hay backend declarado para {row.owner}")
            continue
        owner_header, owner_cpp = backend
        for setter in row.setters:
            if not re.search(rf"{re.escape(row.owner)}\.{setter}\s*\(", block):
                problems.append(f"{row.spec}: la fila no invoca {row.owner}.{setter}()")
            if not re.search(rf"Q_INVOKABLE[^\n]*\b{setter}\s*\(", owner_header):
                problems.append(f"{row.spec}: {setter} no esta declarado Q_INVOKABLE")
            if not re.search(rf"\b{re.escape(row.owner)}::{setter}\s*\(", owner_cpp):
                problems.append(
                    f"{row.spec}: {setter} no esta definido en el .cpp de {row.owner}"
                )
        for verb in row.verbs:
            # El verbo tiene que estar en la allowlist que el .cpp declara.
            if not re.search(rf'QStringLiteral\("{re.escape(verb)}"\)', owner_cpp):
                problems.append(
                    f"{row.spec}: el verbo {verb!r} no esta en la allowlist de {row.owner}"
                )

    for duplicate in _duplicate_anchors(rows):
        problems.append(f"ancla repetida en la matriz de servicios: {duplicate!r}")
    return problems


# Secciones que corren procesos externos con espera: apt (8 s), rfkill (3 s),
# loginctl (3 s) y leer cientos de *.desktop. Si alguna vuelve a `refresh()`,
# cada cambio de volumen/brillo paga esos procesos y el arranque del shell
# tambien (regresion real del commit 109917e, corregida en 21ba1a0).
EXPENSIVE_READS: tuple[str, ...] = (
    "readUpdates",
    "readBluetooth",
    "readAccounts",
    "readSecurity",
    "readApplications",
)


def section_refresh_problems(cpp: str, main_qml: str) -> list[str]:
    """Las lecturas caras no pueden colgarse de `refresh()` ni del constructor."""
    problems: list[str] = []
    match = re.search(r"void SystemServices::refresh\(\)\s*\{(.*?)\n\}", cpp, re.S)
    if not match:
        return ["no se encontro SystemServices::refresh() en systemservices.cpp"]
    body = match.group(1)
    for read in EXPENSIVE_READS:
        if re.search(rf"\b{read}\s*\(\s*\)", body):
            problems.append(
                f"refresh() llama {read}(): cada setter y el arranque pagan sus procesos"
            )
    constructor = re.search(
        r"SystemServices::SystemServices\(QObject \*parent\).*?\n\}", cpp, re.S
    )
    if constructor and any(re.search(rf"\b{read}\s*\(\s*\)", constructor.group(0))
                           for read in EXPENSIVE_READS):
        problems.append("el constructor llama lecturas caras: bloquea el arranque del shell")
    if not re.search(r"QTimer::singleShot\(0, this, &SystemServices::refreshSections\)",
                     constructor.group(0) if constructor else ""):
        problems.append("el constructor no encola refreshSections(): las secciones no cargarian")
    if not re.search(r"SystemServices\.refreshSections\s*\(\s*\)", main_qml):
        problems.append("Main.qml no refresca las secciones al abrir el panel")
    problems.extend(updates_async_problems(cpp))
    problems.extend(updates_failure_state_problems(cpp))
    return problems


def _function_body(cpp: str, name: str) -> str | None:
    """Cuerpo de `SystemServices::<name>(...)`, delimitado por su primer `}` en columna 0."""
    match = re.search(
        r"SystemServices::" + re.escape(name) + r"\([^)]*\)\s*\n?\s*\{(.*?)\n\}",
        cpp,
        re.S,
    )
    return match.group(1) if match else None


def _strip_comments(body: str) -> str:
    """Quita comentarios de linea, incluso los de cola (`... // texto`).

    Sin esto, un comentario que explica por que NO se usa `waitForFinished`
    hace fallar el chequeo aunque el codigo sea correcto.
    """
    return "\n".join(line.split("//")[0].rstrip() for line in body.split("\n"))


def updates_async_problems(cpp: str) -> list[str]:
    """Ni `apt-get update` ni el conteo pueden esperarse en el hilo del GUI.

    Regresion real de 109917e (`waitForFinished(120000)` en `refreshUpdates`) y
    del mismo patron en `readUpdates` (`waitForFinished(8000)`, que se disparaba
    al abrir el panel y justo despues de refrescar): en ambos casos el shell
    quedaba sin repintar y sin poder cancelar.
    """
    problems: list[str] = []

    refresh = _function_body(cpp, "refreshUpdates")
    if refresh is None:
        problems.append("no se encontro SystemServices::refreshUpdates()")
    else:
        code = _strip_comments(refresh)
        if "waitForFinished" in code:
            problems.append(
                "refreshUpdates() espera el proceso en el hilo del GUI (waitForFinished)"
            )
        if not re.search(r"&QProcess::finished", code):
            problems.append(
                "refreshUpdates() no conecta QProcess::finished: no publicaria el resultado"
            )

    # El puntero de `refreshUpdates` se limpia en finishUpdates(); se exige que
    # ese cuerpo lo haga, no que la cadena aparezca en cualquier parte del archivo.
    finish = _function_body(cpp, "finishUpdates")
    if finish is None:
        problems.append("no se encontro SystemServices::finishUpdates()")
    elif not re.search(r"m_updatesProcess\s*=\s*nullptr", _strip_comments(finish)):
        problems.append(
            "finishUpdates() no limpia m_updatesProcess: updatesRefreshing quedaria en true"
        )

    scan = _function_body(cpp, "readUpdates")
    if scan is None:
        problems.append("no se encontro SystemServices::readUpdates()")
    else:
        code = _strip_comments(scan)
        if "waitForFinished" in code:
            problems.append(
                "readUpdates() espera el proceso en el hilo del GUI (waitForFinished)"
            )
        if not re.search(r"&QProcess::finished", code):
            problems.append("readUpdates() no conecta QProcess::finished: nunca publicaria el conteo")
        clears = len(re.findall(r"m_scanProcess\s*=\s*nullptr", code))
        if clears < 2:
            problems.append(
                f"readUpdates() limpia m_scanProcess en {clears} camino(s): "
                "el error de arranque o el timeout lo dejarian trabado"
            )
    return problems


def updates_failure_state_problems(cpp: str) -> list[str]:
    """Un fallo o timeout no puede dejar el panel mostrando "el sistema esta al dia"."""
    helper = _function_body(cpp, "updatesUnavailable")
    if helper is None:
        return ["no existe updatesUnavailable(): el fallo no publicaria estado honesto"]
    code = _strip_comments(helper)
    problems: list[str] = []
    if not re.search(r'insert\(QStringLiteral\("available"\),\s*false\)', code):
        problems.append("updatesUnavailable() no marca available=false")
    if not re.search(r'insert\(QStringLiteral\("detail"\),\s*detail\)', code):
        problems.append("updatesUnavailable() no publica el motivo en detail")

    # Los caminos de fallo deben pasar por el helper, no por fail() directo:
    # fail() solo toca lastError y dejaria updatesState con el conteo viejo.
    for name in ("finishUpdates", "readUpdates"):
        body = _function_body(cpp, name)
        if body is None:
            continue
        body_code = _strip_comments(body)
        if re.search(r'\bfail\(QStringLiteral\("actualizaciones"\)', body_code):
            problems.append(
                f"{name} llama fail() directo en un camino de fallo: "
                "updatesState seguiria mostrando el conteo viejo"
            )
        if "updatesUnavailable(" not in body_code:
            problems.append(f"{name} no publica estado honesto al fallar (updatesUnavailable)")
    return problems


class ServiceSectionsTest(unittest.TestCase):
    """M2/M3/M4: las filas que escriben al sistema no pueden ser decorativas."""

    @classmethod
    def setUpClass(cls) -> None:
        missing = [
            path
            for path in (PANEL, SYSTEM_H, SYSTEM_CPP, SESSION_H, SESSION_CPP)
            if not path.is_file()
        ]
        if missing:
            raise AssertionError(
                "faltan archivos del contrato: "
                + ", ".join(str(path.relative_to(REPO)) for path in missing)
            )
        cls.panel = strip_comments_qml(read(PANEL))
        cls.header = read(SYSTEM_H)
        cls.cpp = read(SYSTEM_CPP)
        cls.session = {"SessionManager": (read(SESSION_H), read(SESSION_CPP))}

    def test_el_contrato_de_servicios_esta_cumplido(self) -> None:
        problems = check_service_rows(self.panel, self.header, self.cpp, extra=self.session)
        self.assertEqual(
            problems, [], "fallos de la matriz de servicios:\n" + "\n".join(problems)
        )

    def test_las_cuatro_secciones_estan_en_la_matriz(self) -> None:
        specs = {row.spec.split()[0] for row in SERVICE_ROWS}
        self.assertEqual(sorted({"P10", "P11", "P12", "P13"} - specs), [])

    def test_detecta_fila_decorativa(self) -> None:
        """Sin la invocacion del setter, la fila solo muestra: tiene que fallar."""
        panel = (
            "Item {\n    Text {\n        id: audioSection\n"
            "        text: SystemServices.audioState.volumePercent\n    }\n}\n"
        )
        row = ServiceRow("P11 audio", "id: audioSection", "audioState", ("adjustAudioVolume",))
        problems = check_service_rows(panel, self.header, self.cpp, (row,))
        self.assertTrue(
            any("no invoca SystemServices.adjustAudioVolume()" in problem for problem in problems),
            problems,
        )

    def test_detecta_setter_sin_cuerpo_en_el_cpp(self) -> None:
        panel = (
            "Item {\n    Text {\n        id: audioSection\n"
            "        text: SystemServices.audioState.volumePercent\n"
            "        onClicked: SystemServices.adjustAudioVolume(5)\n    }\n}\n"
        )
        row = ServiceRow("P11 audio", "id: audioSection", "audioState", ("adjustAudioVolume",))
        problems = check_service_rows(panel, self.header, "", (row,))
        self.assertTrue(
            any("no esta definido en el .cpp de SystemServices" in problem for problem in problems),
            problems,
        )

    def test_detecta_accion_de_energia_sin_cuerpo_en_sessionmanager(self) -> None:
        """P13 apunta a otro backend: borrar `suspend` del .cpp tiene que fallar."""
        panel = (
            "Item {\n    Text {\n        id: energySection\n"
            "        text: SystemServices.powerState.detail\n"
            "        onClicked: SessionManager.suspend()\n    }\n}\n"
        )
        row = ServiceRow(
            "P13 energia",
            "id: energySection",
            "powerState",
            ("suspend",),
            "SessionManager",
        )
        extra = {"SessionManager": (read(SESSION_H), "")}
        problems = check_service_rows(panel, self.header, self.cpp, (row,), extra)
        self.assertTrue(
            any("suspend no esta definido en el .cpp de SessionManager" in p for p in problems),
            problems,
        )

    def test_detecta_verbo_fuera_de_la_allowlist(self) -> None:
        """`suspend()` existe pero sin el verbo el boton muere en runtime."""
        panel = (
            "Item {\n    Text {\n        id: energySection\n"
            "        text: SystemServices.powerState.detail\n"
            "        onClicked: SessionManager.suspend()\n    }\n}\n"
        )
        row = ServiceRow(
            "P13 energia",
            "id: energySection",
            "powerState",
            ("suspend",),
            "SessionManager",
            verbs=("suspend",),
        )
        # Header y .cpp reales, pero la allowlist solo con reboot/poweroff.
        cpp_sin_suspend = read(SESSION_CPP).replace(
            'QStringLiteral("suspend")', 'QStringLiteral("reboot")'
        )
        problems = check_service_rows(
            panel, self.header, self.cpp, (row,), {"SessionManager": (read(SESSION_H), cpp_sin_suspend)}
        )
        self.assertTrue(
            any("no esta en la allowlist de SessionManager" in p for p in problems), problems
        )

    def test_detecta_energia_que_no_usa_al_session_manager(self) -> None:
        """Si la fila muestra la bateria pero no ofrece suspender, es decorativa."""
        panel = (
            "Item {\n    Text {\n        id: energySection\n"
            "        text: SystemServices.powerState.detail\n    }\n}\n"
        )
        row = ServiceRow(
            "P13 energia",
            "id: energySection",
            "powerState",
            ("suspend",),
            "SessionManager",
        )
        problems = check_service_rows(panel, self.header, self.cpp, (row,), self.session)
        self.assertTrue(
            any("no invoca SessionManager.suspend()" in p for p in problems), problems
        )

    def test_las_lecturas_caras_no_cuelgan_del_refresh(self) -> None:
        """Regresion de 109917e: `refresh()` hacia `apt-get -s` en cada accion."""
        problems = section_refresh_problems(self.cpp, read(MAIN_QML))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_el_contrato_detecta_lecturas_caras_en_refresh(self) -> None:
        """El test de arriba no puede pasar por vacio: se le inyecta la regresion."""
        roto = self.cpp.replace(
            "    readInput();\n    m_capabilities = buildCapabilities();",
            "    readInput();\n    readUpdates();\n    m_capabilities = buildCapabilities();",
        )
        self.assertNotEqual(roto, self.cpp, "no se pudo inyectar la regresion")
        problems = section_refresh_problems(roto, read(MAIN_QML))
        self.assertTrue(
            any("refresh() llama readUpdates()" in p for p in problems), problems
        )

    def test_el_contrato_detecta_el_conteo_sincrono(self) -> None:
        """readUpdates() no puede volver a esperar apt-get en el hilo del GUI."""
        roto = self.cpp.replace(
            "    process->start(aptGet,\n"
            '                   {QStringLiteral("-s"), QStringLiteral("-q"), '
            'QStringLiteral("upgrade")});',
            "    process->waitForFinished(8000);\n"
            "    process->start(aptGet, {});",
        )
        self.assertNotEqual(roto, self.cpp, "no se pudo inyectar la regresion del conteo")
        problems = updates_async_problems(roto)
        self.assertTrue(
            any("readUpdates() espera el proceso" in p for p in problems), problems
        )

    def test_el_contrato_exige_estado_honesto_al_fallar(self) -> None:
        """Si el fallo deja de publicar available=false, el panel mentiria."""
        roto = self.cpp.replace(
            '    state.insert(QStringLiteral("available"), false);\n'
            '    state.insert(QStringLiteral("detail"), detail);',
            '    state.insert(QStringLiteral("detail"), detail);',
        )
        self.assertNotEqual(roto, self.cpp, "no se pudo inyectar la regresion de estado")
        problems = updates_failure_state_problems(roto)
        self.assertTrue(
            any("no marca available=false" in p for p in problems), problems
        )

    def test_el_contrato_ignora_comentarios_de_cola(self) -> None:
        """Un comentario que menciona waitForFinished no puede hacer fallar el check."""
        con_comentario = self.cpp.replace(
            "    if (m_scanProcess)\n        return;",
            "    if (m_scanProcess)\n        return; // no usa waitForFinished a proposito",
        )
        self.assertNotEqual(con_comentario, self.cpp, "no se pudo inyectar el comentario")
        self.assertEqual(updates_async_problems(con_comentario), [])


if __name__ == "__main__":
    unittest.main()
