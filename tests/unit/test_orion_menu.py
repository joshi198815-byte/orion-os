"""ORION OS — contrato del Menú ORION (P3).

El menu tiene que ser un lanzador real, no una lista de resultados sin
estructura. Contrato:

  * AppLauncher clasifica cada .desktop en una categoria XDG canonica
    (`Categories=`), expone `categories()` con conteos reales, ordena la
    busqueda por relevancia y trata los favoritos como entradas fijadas.
  * `favorites()` reutiliza el almacen del dock: un favorito es una entrada
    fijada, no un segundo estado persistido en paralelo.
  * `Launcher.qml` filtran por categoria, muestran favoritos, abren con Enter
    y con clic, cierran con Esc y fijan/quitan con clic derecho.

Ejecutar: python -m unittest discover tests
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHELL = REPO / "desktop" / "shell" / "orion-shell"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


class AppLauncherCategoriesTest(unittest.TestCase):
    """Backend: categorias, ranking y favoritos."""

    def setUp(self):
        self.header = read(SHELL / "src" / "applauncher.h")
        self.impl = read(SHELL / "src" / "applauncher.cpp")

    def test_api_publica(self):
        for signature in (
            "Q_INVOKABLE QVariantList categories() const;",
            "Q_INVOKABLE QVariantList favorites() const;",
            "Q_INVOKABLE bool togglePin(const QString &id);",
        ):
            self.assertIn(signature, self.header, f"falta en applauncher.h: {signature}")
        self.assertRegex(self.header, r"Q_PROPERTY\(int count READ count NOTIFY countChanged\)")

    def test_categorias_xdg_canonicas(self):
        for xdg in ("Development", "Graphics", "Network", "AudioVideo", "Office",
                    "System", "Settings", "Utility", "Game", "Education"):
            self.assertIn('{"%s"' % xdg, self.impl,
                          f"la tabla de categorias no cubre {xdg}")
        self.assertIn("canonicalCategory", self.impl)
        self.assertIn("categoryLabel", self.impl)

    def test_parsea_la_clave_categories(self):
        self.assertIn('QStringLiteral("Categories")', self.impl)
        self.assertIn('QStringLiteral("Keywords")', self.impl)

    def test_categories_devuelve_conteos_reales(self):
        body = self.impl.split("QVariantList AppLauncher::categories() const", 1)[1]
        body = body.split("\n}", 1)[0]
        self.assertIn("canonicalCategory(entry)", body)
        self.assertIn("counts.value(id)", body)
        self.assertIn('QStringLiteral("todos")', body)

    def test_busqueda_ordena_por_relevancia(self):
        body = self.impl.split("QVariantList AppLauncher::searchEntries", 1)[1]
        body = body.split("\nQString AppLauncher::canonicalCategory", 1)[0]
        self.assertIn("stable_sort", body)
        self.assertIn("score +=", body)
        for key in ("category", "categoryLabel", "pinned", "score"):
            self.assertIn('QStringLiteral("%s")' % key, body,
                          f"los resultados no llevan el campo {key}")

    def test_busqueda_difusa_solo_como_ultimo_recurso(self):
        body = self.impl.split("QVariantList AppLauncher::searchEntries", 1)[1]
        body = body.split("\nQString AppLauncher::canonicalCategory", 1)[0]
        # El puntaje difuso se consulta SOLO en el else de la cadena literal.
        self.assertIn("fuzzyScore(", body)
        # Nivel literal mas bajo = comentario (ya plegado, ver transliteracion).
        tail = body.split("foldedComment.contains(needle)", 1)[1]
        before, after = tail.split("fuzzyScore(", 1)
        self.assertIn("else {", before,
                      "fuzzyScore debe colgar del else final, no de un nivel literal")
        self.assertIn("continue;", after.split("scored.append", 1)[0],
                      "sin match difuso la entrada se descarta, no se puntua 0")

        # El techo difuso tiene que quedar por debajo del nivel literal mas bajo.
        ceiling = re.search(r"constexpr int kFuzzyCeiling = (\d+);", self.impl)
        self.assertIsNotNone(ceiling, "falta el techo del puntaje difuso")
        self.assertLess(int(ceiling.group(1)), 20,
                        "un match difuso nunca debe superar el nivel 'comentario' (20)")

        # Tolerancia acotada: consultas cortisimas no entran al difuso.
        self.assertIn("kFuzzyMinNeedle", self.impl)
        self.assertIn("boundedDistance", self.impl)
        self.assertIn("isLooseSubsequence", self.impl)

    def test_busqueda_filtra_por_categoria(self):
        body = self.impl.split("QVariantList AppLauncher::searchEntries", 1)[1]
        body = body.split("\nQString AppLauncher::canonicalCategory", 1)[0]
        self.assertIn("filterCategory", body)
        self.assertIn("canonicalCategory(entry) != wanted", body)

    def test_transliteracion_de_acentos_es_simetrica(self):
        self.assertIn("QString foldForSearch(const QString &text)", self.impl,
                      "falta el plegado de acentos")
        body = self.impl.split("QVariantList AppLauncher::searchEntries", 1)[1]
        body = body.split("\nQString AppLauncher::canonicalCategory", 1)[0]
        self.assertIn("const QString needle = foldForSearch(query.trimmed());", body,
                      "la consulta debe plegarse igual que los campos")
        for field in ("foldedName", "foldedKeywords", "foldedId", "foldedComment"):
            self.assertIn("const QString %s = foldForSearch(" % field, body,
                          f"{field} no se pliega antes de comparar")
        # Los niveles literales comparan sobre el texto plegado: ya no hace falta
        # CaseInsensitive (el plegado incluye el case folding).
        for call in ("foldedName == needle", "foldedName.startsWith(needle)",
                     "foldedName.contains(needle)", "foldedKeywords.contains(needle)",
                     "foldedId.contains(needle)", "foldedComment.contains(needle)"):
            self.assertIn(call, body, f"el nivel literal perdió el plegado: {call}")
        self.assertNotIn("entry.name.compare(needle, Qt::CaseInsensitive)", body)
        # El difuso compara tambien sobre el texto plegado.
        fuzzy = self.impl.split("int fuzzyScore(", 1)[1].split("\n}", 1)[0]
        self.assertIn("foldForSearch(needle)", fuzzy)
        self.assertIn("foldForSearch(name)", fuzzy)
        # filter() usa el mismo criterio (no hay dos normalizaciones distintas).
        filt = self.impl.split("QStringList AppLauncher::filter(", 1)[1].split("\n}", 1)[0]
        self.assertIn("foldForSearch(query.trimmed())", filt)
        self.assertIn("foldForSearch(entry.name)", filt)

    def test_enie_no_se_pliega_pero_la_dieresis_si(self):
        fold = self.impl.split("QChar foldChar(QChar ch)", 1)[1].split("\n}", 1)[0]
        # Acentos y dieresis -> letra base.
        self.assertIn("case 0x00E1:", fold, "falta á -> a")
        self.assertIn("case 0x00FC:", fold, "falta ü -> u (dieresis explícita)")
        self.assertIn("0x00E7", fold, "falta ç -> c (cedilla)")
        # La enie es letra propia: se mapea a si misma, nunca a 'n'.
        enye = fold.split("case 0x00F1:", 1)[1].split("default:", 1)[0]
        self.assertIn("QChar(0x00F1)", enye, "la ñ debe conservarse como ñ")
        self.assertNotIn("QLatin1Char('n')", enye, "la ñ no puede convertirse en n")
        # Un diacrítico suelto (NFD) sobre 'n' se recompone como ñ.
        helper = self.impl.split("QString foldForSearch(const QString &text)", 1)[1]
        helper = helper.split("\n}", 1)[0]
        self.assertIn("0x0303", helper, "falta recomponer la tilde suelta sobre n")

    def test_favoritos_reutilizan_el_almacen_del_dock(self):
        body = self.impl.split("QVariantList AppLauncher::favorites() const", 1)[1]
        body = body.split("\n}", 1)[0]
        self.assertIn("dockEntries()", body,
                      "favorites() debe reutilizar dockEntries(), no duplicar el estado")
        self.assertNotIn("m_pinned.clear", body)


class OrionMenuUiTest(unittest.TestCase):
    """UI: el menu tiene busqueda, categorias, favoritos y teclado."""

    def setUp(self):
        self.qml = read(SHELL / "Launcher.qml")

    def test_titulo_y_campo_de_busqueda(self):
        self.assertIn("Menú ORION", self.qml)
        self.assertIn("OrionTextField", self.qml)
        self.assertIn("placeholderText", self.qml)

    def test_busqueda_pasa_la_categoria_activa(self):
        self.assertIn("AppLauncherModel.searchEntries(", self.qml)
        self.assertIn("launcher.activeCategory", self.qml)

    def test_chips_de_categoria_con_conteo(self):
        self.assertIn("AppLauncherModel.categories()", self.qml)
        self.assertIn("OrionChip", self.qml)
        self.assertIn("modelData.count", self.qml)

    def test_favoritos_visibles(self):
        self.assertIn("AppLauncherModel.favorites()", self.qml)
        self.assertIn("FAVORITOS", self.qml)

    def test_apertura_y_cierre_por_interaccion(self):
        self.assertIn("Keys.onEscapePressed: launcher.closeRequested()", self.qml)
        self.assertIn("onAccepted", self.qml)
        self.assertIn("launcher.openItem(", self.qml)
        self.assertIn("AppLauncherModel.launch(", self.qml)

    def test_clic_derecho_fija_y_quita(self):
        self.assertIn("AppLauncherModel.pinToDock(parent.modelData.id)", self.qml)
        self.assertIn("AppLauncherModel.unpinFromDock(parent.modelData.id)", self.qml)
        self.assertIn("acceptedButtons: Qt.LeftButton | Qt.RightButton", self.qml)

    def test_navegacion_por_teclado(self):
        for handler in ("Keys.onDownPressed", "Keys.onUpPressed"):
            self.assertIn(handler, self.qml)

    def test_empty_state_dice_el_motivo_real(self):
        self.assertIn("AppLauncherModel.count === 0", self.qml)

    def test_sin_geometria_rigida(self):
        self.assertEqual(re.findall(r"\bwidth:\s*(\d{3,})\b", self.qml), [])
        self.assertIn("Theme.launcherWidth", self.qml)


class MainMenuWiringTest(unittest.TestCase):
    """Main.qml abre y cierra el menu con atajos e interaccion de puntero."""

    def setUp(self):
        self.main = read(SHELL / "Main.qml")

    def test_atajos_de_apertura(self):
        self.assertIn('sequences: ["Ctrl+K", "Meta+K"]', self.main)
        self.assertIn("root.launcherOpen = !wasOpen", self.main)

    def test_escape_cierra_overlays(self):
        self.assertIn('sequence: "Escape"', self.main)
        self.assertIn("root.closeOverlays()", self.main)

    def test_el_menu_vive_en_el_overlay(self):
        self.assertIn("Launcher {", self.main)
        self.assertIn("visible: root.launcherOpen", self.main)


if __name__ == "__main__":
    unittest.main()
