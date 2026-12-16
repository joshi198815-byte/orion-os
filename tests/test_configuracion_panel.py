#!/usr/bin/env python3
"""Contrato del panel de Configuración (plasmoid org.orion.configuracion).

Qué se exige, y por qué:
  1. El plasmoid existe como applet de Plasma 6 válido (metadata + main.qml).
  2. Cada fila declara `leer` y `aplicar` con un binario orion-* REAL del perfil.
  3. Cada flag usado (--estado, --activar, --listar, ...) aparece en el script que
     se invoca: el panel no puede llamar a una opción que el script no acepta.
  4. La lectura pasa por el motor `executable` de Plasma (backend real): el panel
     no guarda estados fijos ni placeholders tipo mock/ejemplo.

Si un test falla, es porque una fila del panel promete algo que el sistema no tiene.
"""
import json
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PLASMOID = (
    RAIZ
    / "orion-profile/airootfs/usr/share/plasma/plasmoids/org.orion.configuracion"
)
QML = PLASMOID / "contents/ui/main.qml"
METADATA = PLASMOID / "metadata.json"
BIN_DIR = RAIZ / "orion-profile/airootfs/usr/local/bin"

SECCION_RE = re.compile(r"\{(?P<cuerpo>[^{}]*?\"id\"\s*:\s*\"[^\"]+\"[^{}]*?)\}", re.S)
CAMPO_RE = re.compile(r"\"(?P<k>id|titulo|icono|leer|aplicar|accion)\"\s*:\s*\"(?P<v>[^\"]*)\"")


def secciones():
    """Extrae las filas de `secciones` del QML (lista de objetos con id...)."""
    texto = QML.read_text(encoding="utf-8")
    filas = []
    for m in SECCION_RE.finditer(texto):
        campos = {c.group("k"): c.group("v") for c in CAMPO_RE.finditer(m.group("cuerpo"))}
        if "id" in campos:
            filas.append(campos)
    return filas


class PanelConfiguracionTest(unittest.TestCase):
    def test_plasmoid_es_applet_plasma6(self):
        self.assertTrue(QML.is_file(), f"falta {QML}")
        meta = json.loads(METADATA.read_text(encoding="utf-8"))
        self.assertEqual(meta["KPlugin"]["Id"], "org.orion.configuracion")
        self.assertEqual(meta["KPackageStructure"], "Plasma/Applet")
        self.assertIn("6.0", meta["X-Plasma-API-Minimum-Version"])
        texto = QML.read_text(encoding="utf-8")
        self.assertIn("PlasmoidItem", texto)
        self.assertIn("org.kde.plasma.plasmoid", texto)

    def test_hay_secciones_suficientes(self):
        filas = secciones()
        self.assertGreaterEqual(len(filas), 5, "el panel quedó sin secciones")
        self.assertEqual(len({f["id"] for f in filas}), len(filas), "id duplicado")

    def test_cada_fila_tiene_lectura_y_accion(self):
        for f in secciones():
            with self.subTest(seccion=f["id"]):
                for campo in ("titulo", "icono", "leer", "aplicar", "accion"):
                    self.assertTrue(f.get(campo, "").strip(), f"{f['id']} sin `{campo}`")

    def test_cada_comando_apunta_a_un_binario_real(self):
        for f in secciones():
            for campo in ("leer", "aplicar"):
                partes = f[campo].split()
                if partes and partes[0] in ("pkexec", "sudo"):
                    partes = partes[1:]
                self.assertTrue(partes, f"{f['id']}.{campo} vacío")
                self.assertTrue(
                    partes[0].startswith("orion-"),
                    f"{f['id']}.{campo}: `{partes[0]}` no es un comando orion-*",
                )
                self.assertTrue(
                    (BIN_DIR / partes[0]).is_file(),
                    f"{f['id']}.{campo}: {partes[0]} no existe en el perfil",
                )

    def test_cada_flag_existe_en_el_script(self):
        for f in secciones():
            for campo in ("leer", "aplicar"):
                partes = f[campo].split()
                if partes and partes[0] in ("pkexec", "sudo"):
                    partes = partes[1:]
                binario = BIN_DIR / partes[0]
                guiones = [p for p in partes[1:] if p.startswith("-")]
                script = binario.read_text(encoding="utf-8")
                for flag in guiones:
                    with self.subTest(seccion=f["id"], flag=flag):
                        self.assertIn(
                            flag,
                            script,
                            f"{f['id']}.{campo}: {binario.name} no acepta {flag}",
                        )

    def test_lectura_usa_backend_real_no_mock(self):
        texto = QML.read_text(encoding="utf-8")
        self.assertIn('engine: "executable"', texto)
        self.assertIn("connectSource(", texto)
        for prohibido in ("mock", "Mock", "estadoEjemplo", "placeholder"):
            self.assertNotIn(prohibido, texto, f"el panel no puede tener `{prohibido}`")

    def test_estado_por_defecto_no_inventa(self):
        """Sin lectura previa se avisa; no se pinta un estado ficticio."""
        texto = QML.read_text(encoding="utf-8")
        self.assertIn("Sin leer todavía", texto)

    def test_el_panel_se_instancia_de_verdad_en_la_barra(self):
        """El plasmoid existia en disco pero el layout nunca lo agregaba: en el
        live no habia boton de Configuracion (deuda declarada en 1.0.0)."""
        layout = (RAIZ / "orion-profile/airootfs/usr/share/orion/escritorio/layout.js")
        texto = layout.read_text(encoding="utf-8")
        self.assertIn("var CONFIG = 'org.orion.configuracion'", texto)
        self.assertIn("arriba.addWidget(CONFIG)", texto)
        self.assertIn("hay(CONFIG)", texto)

    def test_el_click_abre_el_popup_con_tamano_explicito(self):
        """En el live 1.0.0 el click dejaba tooltip sin panel: el MouseArea
        garantiza el click y fullRepresentation declara su tamano."""
        texto = QML.read_text(encoding="utf-8")
        self.assertIn("onClicked: raiz.expanded = !raiz.expanded", texto)
        self.assertIn("MouseArea", texto)
        self.assertIn("implicitWidth: 440", texto)
        self.assertIn("implicitHeight: 540", texto)


if __name__ == "__main__":
    unittest.main()
