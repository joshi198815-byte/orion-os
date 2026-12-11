"""T3.2 (parte 2) - las 14 secciones del maestro contra el shell de hoy.

`real arquitectura/REALARQUITECTURA.MD:682-695` pide 14 secciones de Configuracion,
cada una con API real. El panel solo puede mostrar lo que el backend expone, asi que
este contrato mide tres cosas distintas y no las mezcla:

* **cubierta** - la seccion tiene fila en el panel (`P1`..`P12` de
  `test_settings_sections.SECTIONS`), o sea lectura + setter reales.
* **parcial** - existe el backend (un simbolo real en el shell) pero la seccion no
  tiene fila propia en el panel.
* **ausente** - ni fila ni backend: se declara y se prohibe fingir que existe.

Nomenclatura: `M1`..`M14` son las secciones del maestro; `P1`..`P8` son las filas del
panel. Antes ambos usaban "7.x" y una auditoria podia confundir la fila 7.1 del panel
con la seccion 7.1 del maestro.

`M` no se inventa: los nombres se parsean del documento maestro y el test falla si
el documento y esta matriz divergen.
"""

from __future__ import annotations

import re
import unittest
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"
PANEL = SHELL / "SettingsPanel.qml"
MASTER = REPO / "real arquitectura" / "REALARQUITECTURA.MD"


@dataclass(frozen=True)
class MasterSection:
    """Una seccion del maestro y lo que hoy la sostiene (si algo la sostiene)."""

    number: int
    name: str
    # Filas del panel que la cubren (prefijos `P1`..`P8`).
    rows: tuple[str, ...] = ()
    # Simbolos reales del backend/shell que la sostienen sin fila propia.
    symbols: tuple[str, ...] = ()
    # Solo para ausentes: palabras que NO pueden aparecer como fila del panel.
    absent_keywords: tuple[str, ...] = ()


MASTER_SECTIONS: tuple[MasterSection, ...] = (
    MasterSection(1, "Apariencia", rows=("P4", "P5", "P6", "P7", "P8", "P14", "P22")),
    MasterSection(2, "Pantalla", rows=("P12",), symbols=("hardwareState",)),
    MasterSection(
        3,
        "Sonido",
        rows=("P11",),
        symbols=("audioState", "toggleAudioMute", "adjustAudioVolume"),
    ),
    MasterSection(4, "Red e Internet", rows=("P10",), symbols=("networkState", "setNetworkEnabled")),
    MasterSection(
        5,
        "Bluetooth",
        rows=("P17",),
        symbols=("bluetoothState", "setBluetoothEnabled"),
    ),
    MasterSection(6, "Energía", rows=("P13",), symbols=("powerState",)),
    MasterSection(7, "Dispositivos", rows=("P21",), symbols=("hardwareState",)),
    MasterSection(
        8,
        "Teclado y ratón",
        rows=("P15",),
        symbols=("inputState", "setKeyboardLayout"),
    ),
    MasterSection(9, "Usuarios", rows=("P18",), symbols=("accountsState",)),
    MasterSection(
        10,
        "Seguridad y privacidad",
        rows=("P19",),
        symbols=("securityState",),
    ),
    MasterSection(11, "Aplicaciones", rows=("P20",), symbols=("applicationsState",)),
    MasterSection(
        12,
        "Actualizaciones",
        rows=("P16",),
        symbols=("updatesState", "refreshUpdates"),
    ),
    MasterSection(13, "Sistema", rows=("P1", "P2", "P3"), symbols=("systemSummary", "availableTimezones")),
    MasterSection(14, "Información de ORION", rows=("P9",), symbols=("OrionVersion",)),
)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def master_declared(text: str) -> list[tuple[int, str]]:
    """Secciones numeradas del capitulo 7 del maestro, en orden."""
    start = text.find("# 7. SISTEMA DE CONFIGURACIÓN")
    end = text.find("# 8. SERVICIOS DEL SISTEMA")
    if start < 0 or end < 0 or end <= start:
        raise AssertionError("no se encontro el capitulo 7 en REALARQUITECTURA.MD")
    chapter = text[start:end]
    return [
        # El maestro escribe "1. Apariencia." con punto final: se descarta para
        # que el nombre del codigo y el del documento sean comparables.
        (int(number), name.strip().rstrip(".").strip())
        for number, name in re.findall(r"^\s*(\d+)\.\s+(.+?)\s*$", chapter, flags=re.M)
    ]


def shell_code() -> str:
    """Codigo real del shell (QML + C++) para verificar los simbolos citados."""
    parts: list[str] = []
    for pattern in ("*.qml", "*.h", "*.cpp"):
        parts.extend(read(path) for path in sorted(SHELL.rglob(pattern)))
    return "\n".join(parts)


def backend_surface() -> str:
    """Superficie del backend C++: nombres de archivo y declaraciones expuestas.

    Es lo que delata que una seccion declarada **ausente** dejo de estarlo sin
    agregar fila al panel: aparece un `bluetoothservice.h` o un
    `Q_PROPERTY(... btState ...)`. No se mira el QML porque ahi las palabras
    clave viven en `qsTr()` y dan falsos positivos.
    """
    parts: list[str] = []
    for path in sorted((SHELL / "src").rglob("*")):
        if path.suffix in (".h", ".cpp"):
            parts.append(path.name)
            parts.extend(
                line
                for line in read(path).splitlines()
                if "Q_PROPERTY" in line or "Q_INVOKABLE" in line or "Q_SLOT" in line
            )
    return "\n".join(parts)


def panel_labels(panel: str) -> list[str]:
    return re.findall(r'label:\s*qsTr\("([^"]*)"\)', panel)


def master_problems(
    sections: tuple[MasterSection, ...] | list[MasterSection],
    master_text: str,
    code: str,
    panel: str,
    panel_specs: set[str],
    backend: str = "",
) -> list[str]:
    """Problemas del mapa. Lista vacia = el mapa coincide con el codigo de hoy."""
    problems: list[str] = []
    if not sections:
        return ["el mapa esta vacio: ninguna seccion del maestro queda verificada"]

    declared = master_declared(master_text)
    expected = [(section.number, section.name) for section in sections]
    if declared != expected:
        problems.append(
            "el mapa no coincide con el maestro: declara "
            f"{declared!r} y el codigo dice {expected!r}"
        )

    numbers = [section.number for section in sections]
    duplicates = sorted({number for number in numbers if numbers.count(number) > 1})
    if duplicates:
        problems.append(f"secciones duplicadas en el mapa: {duplicates}")
    missing = sorted(set(range(1, 15)) - set(numbers))
    if missing:
        problems.append(f"faltan secciones del maestro en el mapa: {missing}")

    labels = panel_labels(panel)
    owners: dict[str, list[str]] = {}

    for section in sections:
        tag = f"M{section.number} {section.name}"
        for spec in section.rows:
            owners.setdefault(spec, []).append(tag)
            if spec not in panel_specs:
                problems.append(f"{tag}: la fila {spec} no existe en SECTIONS del panel")
        for symbol in section.symbols:
            if symbol not in code:
                problems.append(f"{tag}: el simbolo {symbol!r} no existe en el shell")
        if not section.rows and not section.symbols:
            if not section.absent_keywords:
                problems.append(
                    f"{tag}: seccion ausente sin palabras clave que la delaten"
                )
            for keyword in section.absent_keywords:
                hit = [label for label in labels if keyword in label.casefold()]
                if hit:
                    problems.append(
                        f"{tag}: se declara ausente pero el panel ya tiene {hit!r}"
                    )
                if keyword in backend.casefold():
                    problems.append(
                        f"{tag}: se declara ausente pero el backend ya expone "
                        f"{keyword!r}: el mapa esta desactualizado"
                    )

    for spec, tags in sorted(owners.items()):
        if len(tags) > 1:
            problems.append(f"la fila {spec} se atribuye a varias secciones: {tags}")
    orphans = sorted(panel_specs - set(owners))
    if orphans:
        problems.append(f"filas del panel sin seccion del maestro: {orphans}")

    return problems


class MasterSectionsTest(unittest.TestCase):
    """El mapa del maestro se contrasta contra el maestro y contra el shell real."""

    @classmethod
    def setUpClass(cls) -> None:
        missing = [path for path in (MASTER, PANEL) if not path.is_file()]
        if missing:
            raise AssertionError(
                "faltan archivos del contrato: "
                + ", ".join(str(path.relative_to(REPO)) for path in missing)
            )
        from tests.unit import test_settings_sections as panel_contract

        cls.master_text = read(MASTER)
        cls.code = shell_code()
        cls.backend = backend_surface()
        cls.panel = read(PANEL)
        # Filas del panel = las de `Settings` (P1-P9) mas las de servicios del
        # sistema (P10-P12), que escriben al sistema via `SystemServices`.
        cls.panel_specs = {
            section.spec.split()[0] for section in panel_contract.SECTIONS
        } | {row.spec.split()[0] for row in panel_contract.SERVICE_ROWS}

    def test_el_mapa_cumple_el_contrato(self) -> None:
        problems = master_problems(
            MASTER_SECTIONS, self.master_text, self.code, self.panel, self.panel_specs, self.backend
        )
        self.assertEqual(
            problems, [], "fallos del mapa T3.2:\n" + "\n".join(problems)
        )

    def test_el_mapa_discrimina_los_estados(self) -> None:
        """Un mapa que marca todo igual no mide nada.

        Al cerrar T3.2 (2026-12-11) las 14 secciones tienen backend: `ausentes=0`
        es el resultado del avance, no un mapa vacio. Lo que se exige es que el
        mapa siga distinguiendo cubiertas de parciales y que cada seccion caiga
        en exactamente un estado.
        """
        cubiertas = [s for s in MASTER_SECTIONS if s.rows]
        parciales = [s for s in MASTER_SECTIONS if not s.rows and s.symbols]
        ausentes = [s for s in MASTER_SECTIONS if not s.rows and not s.symbols]
        self.assertGreater(len(cubiertas), 0, "no hay secciones cubiertas")
        self.assertEqual(
            len(cubiertas) + len(parciales) + len(ausentes),
            14,
            "cada seccion del maestro debe caer en exactamente un estado",
        )
        # T3.2 cerrada el 2026-12-11: las 14 tienen backend y fila. Si alguna
        # vuelve a parcial o ausente es una regresion, no una eleccion.
        self.assertEqual(
            [s.name for s in parciales], [], "hay secciones que volvieron a 'parcial'"
        )
        self.assertEqual(
            [s.name for s in ausentes], [], "hay secciones que volvieron a 'ausente'"
        )

    def test_una_seccion_ausente_no_puede_declarar_fila(self) -> None:
        """Regla aislada: M5 no tiene backend, asi que no puede reclamar una fila.

        Se altera solo M5 sobre el mapa completo para que el maestro siga
        coincidiendo: si el test fallara por el mismatch de nombres no estaria
        probando la regla de atribucion.
        """
        altered = tuple(
            MasterSection(
                section.number, section.name, rows=("P1",), symbols=("systemSummary",)
            )
            if section.number == 5
            else section
            for section in MASTER_SECTIONS
        )
        problems = master_problems(
            altered, self.master_text, self.code, self.panel, self.panel_specs, self.backend
        )
        self.assertFalse(
            any("no coincide con el maestro" in p for p in problems),
            f"el maestro no deberia divergir: {problems}",
        )
        self.assertTrue(
            any("P1 se atribuye a varias secciones" in p for p in problems),
            problems,
        )

    def test_seccion_ausente_que_gana_backend_deja_de_ser_ausente(self) -> None:
        """Si el backend expone la senal, la seccion no puede seguir declarandose ausente."""
        altered = tuple(
            MasterSection(7, "Dispositivos", absent_keywords=("hardwarestate",))
            if section.number == 7
            else section
            for section in MASTER_SECTIONS
        )
        problems = master_problems(
            altered, self.master_text, self.code, self.panel, self.panel_specs, self.backend
        )
        self.assertTrue(
            any("M7 Dispositivos" in p and "mapa esta desactualizado" in p for p in problems),
            problems,
        )

    def test_matriz_vacia_no_pasa_verde(self) -> None:
        problems = master_problems((), self.master_text, self.code, self.panel, set(), self.backend)
        self.assertTrue(any("mapa esta vacio" in p for p in problems), problems)

    def test_el_master_del_repo_declara_catorce_secciones(self) -> None:
        declared = master_declared(self.master_text)
        self.assertEqual(len(declared), 14, declared)
        self.assertEqual([number for number, _ in declared], list(range(1, 15)))


if __name__ == "__main__":
    unittest.main()
