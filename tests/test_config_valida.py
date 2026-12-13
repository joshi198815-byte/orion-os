"""Validez estructural de los archivos de configuracion de la imagen.

Un `.conf` mal formado no rompe el build: mkarchiso lo copia igual y el problema
aparece cuando el sistema arranca sin wallpaper, sin red o sin login. Es el tipo
de defecto que solo se ve con la ISO delante, y la ISO necesita host Arch.

Estos tests lo agarran antes: cada archivo KDE/XDG se valida linea por linea con
la regla del formato (seccion, clave=valor, comentario). No usa configparser
porque las secciones de KDE pueden anidar corchetes
(`[Containments][1][Wallpaper][org.kde.image][General]`) y configparser las
rechaza aunque KDE las acepte.
"""

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"

# Archivos INI con secciones (formato KDE/XDG).
ARCHIVOS_INI = (
    AIROOT / "etc" / "skel" / ".config" / "kdeglobals",
    AIROOT / "etc" / "skel" / ".config" / "plasma-org.kde.plasma.desktop-appletsrc",
    AIROOT / "root" / ".config" / "kdeglobals",
    AIROOT / "root" / ".config" / "plasma-org.kde.plasma.desktop-appletsrc",
    AIROOT / "etc" / "xdg" / "plasmarc",
    AIROOT / "etc" / "sddm.conf.d" / "orion.conf",
    AIROOT / "usr" / "share" / "sddm" / "themes" / "orion" / "theme.conf",
    AIROOT / "usr" / "share" / "color-schemes" / "ORION.colors",
)

# Archivos systemd: `CLAVE=valor` suelto, sin secciones. Aplicarles la regla de
# los INI daria un falso fallo.
ARCHIVOS_SIN_SECCION = (
    AIROOT / "etc" / "locale.conf",
    AIROOT / "etc" / "vconsole.conf",
)


def problemas_sin_seccion(texto: str) -> list:
    """Valida el formato `CLAVE=valor` de los archivos systemd."""
    problemas = []
    for numero, cruda in enumerate(texto.splitlines(), start=1):
        linea = cruda.strip()
        if not linea or linea.startswith(("#", ";")):
            continue
        if "=" not in linea:
            problemas.append(f"linea {numero}: sin '=': {linea!r}")
            continue
        if not linea.partition("=")[0].strip():
            problemas.append(f"linea {numero}: clave vacia: {linea!r}")
    return problemas


def problemas_ini(texto: str) -> list:
    """Devuelve la lista de lineas que no son seccion, clave=valor ni comentario."""
    problemas = []
    en_seccion = False
    for numero, cruda in enumerate(texto.splitlines(), start=1):
        linea = cruda.strip()
        if not linea or linea.startswith("#") or linea.startswith(";"):
            continue
        if linea.startswith("[") and linea.endswith("]"):
            en_seccion = True
            continue
        if "=" not in linea:
            problemas.append(f"linea {numero}: sin '=' y no es seccion: {linea!r}")
            continue
        clave, _, valor = linea.partition("=")
        if not clave.strip():
            problemas.append(f"linea {numero}: clave vacia: {linea!r}")
            continue
        if not en_seccion:
            problemas.append(f"linea {numero}: clave antes de cualquier seccion")
    return problemas


class FormatoIniTest(unittest.TestCase):
    def test_los_archivos_declarados_existen(self):
        for path in ARCHIVOS_INI + ARCHIVOS_SIN_SECCION:
            self.assertTrue(path.is_file(), f"falta {path.relative_to(REPO)}")

    def test_todos_tienen_secciones_y_claves_validas(self):
        for path in ARCHIVOS_INI:
            problemas = problemas_ini(path.read_text(encoding="utf-8"))
            self.assertEqual(problemas, [],
                             f"{path.name}: {problemas[:3]}")

    def test_los_archivos_systemd_tienen_clave_valor(self):
        for path in ARCHIVOS_SIN_SECCION:
            problemas = problemas_sin_seccion(path.read_text(encoding="utf-8"))
            self.assertEqual(problemas, [],
                             f"{path.name}: {problemas[:3]}")

    def test_no_hay_claves_duplicadas_dentro_de_una_seccion(self):
        # Un duplicado en kdeglobals hace que Plasma use el ultimo valor: si
        # alguien agrega `ColorScheme=BreezeDark` al final, gana ese.
        for path in ARCHIVOS_INI:
            seccion = None
            vistas = {}
            for numero, cruda in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                linea = cruda.strip()
                if not linea or linea.startswith(("#", ";")):
                    continue
                if linea.startswith("[") and linea.endswith("]"):
                    seccion = linea
                    continue
                clave = linea.partition("=")[0].strip()
                marca = (seccion, clave)
                self.assertNotIn(marca, vistas,
                                 f"{path.name}: {clave!r} duplicada en {seccion} "
                                 f"(lineas {vistas.get(marca)} y {numero})")
                vistas[marca] = numero


class ValoresCriticosTest(unittest.TestCase):
    """Mas alla del formato: los valores que, si estan mal, dejan el sistema inutil."""

    def test_locale_conf_define_lang(self):
        texto = (AIROOT / "etc" / "locale.conf").read_text(encoding="utf-8")
        self.assertIn("LANG=es_AR.UTF-8", texto)

    def test_vconsole_conf_define_keymap(self):
        texto = (AIROOT / "etc" / "vconsole.conf").read_text(encoding="utf-8")
        self.assertRegex(texto, r"(?m)^KEYMAP=la-latin1$")

    def test_sddm_declara_sesion_existente(self):
        # `Session=plasma` tiene que corresponder a un archivo de
        # /usr/share/xsessions o /usr/share/wayland-sessions. Si no, SDDM
        # arranca y no ofrece ninguna sesion.
        sddm = (AIROOT / "etc" / "sddm.conf.d" / "orion.conf").read_text(encoding="utf-8")
        self.assertIn("Session=plasma", sddm)

    def test_el_tema_de_sddm_declarado_existe(self):
        sddm = (AIROOT / "etc" / "sddm.conf.d" / "orion.conf").read_text(encoding="utf-8")
        self.assertIn("Current=orion", sddm)
        tema = AIROOT / "usr" / "share" / "sddm" / "themes" / "orion"
        self.assertTrue((tema / "theme.conf").is_file())
        self.assertTrue((tema / "Main.qml").is_file())

    def test_el_esquema_de_color_declarado_existe(self):
        # `ColorScheme=ORION` se resuelve contra /usr/share/color-schemes/ORION.colors
        kdeglobals = (AIROOT / "etc" / "skel" / ".config" / "kdeglobals").read_text(encoding="utf-8")
        self.assertIn("ColorScheme=ORION", kdeglobals)
        self.assertTrue((AIROOT / "usr" / "share" / "color-schemes" / "ORION.colors").is_file())

    def test_las_rutas_de_wallpaper_apuntan_a_archivos_presentes(self):
        # Un file:/// a una ruta inexistente deja el escritorio en negro sin error.
        appsrc = (AIROOT / "etc" / "skel" / ".config"
                  / "plasma-org.kde.plasma.desktop-appletsrc").read_text(encoding="utf-8")
        rutas = [t for t in appsrc.split("\n") if t.startswith(("Image=", "PreviewImage="))]
        self.assertGreaterEqual(len(rutas), 1)
        for linea in rutas:
            valor = linea.split("=", 1)[1].strip()
            self.assertTrue(valor.startswith("file:///"), valor)
            relativa = valor[len("file:///"):]
            self.assertTrue((AIROOT / relativa).is_file(),
                            f"el wallpaper declarado no existe: {relativa}")

    def test_el_esquema_de_color_tiene_las_secciones_que_plasma_usa(self):
        texto = (AIROOT / "usr" / "share" / "color-schemes" / "ORION.colors").read_text(encoding="utf-8")
        for seccion in ("[Colors:Window]", "[Colors:View]", "[Colors:Button]",
                        "[Colors:Selection]", "[Colors:Tooltip]", "[WM]"):
            self.assertIn(seccion, texto, f"falta {seccion}")


class AntiVacuidadTest(unittest.TestCase):
    def test_el_validador_detecta_una_linea_sin_igual(self):
        self.assertTrue(problemas_ini("[A]\nclave_sin_valor\n"))

    def test_el_validador_detecta_clave_antes_de_seccion(self):
        self.assertTrue(problemas_ini("clave=valor\n[A]\n"))

    def test_el_validador_acepta_secciones_anidadas_de_kde(self):
        self.assertEqual(problemas_ini("[Containments][1][Wallpaper][General]\nImage=x\n"), [])

    def test_el_validador_ignora_comentarios(self):
        self.assertEqual(problemas_ini("# comentario\n; otro\n[A]\nk=v\n"), [])


if __name__ == "__main__":
    unittest.main()
