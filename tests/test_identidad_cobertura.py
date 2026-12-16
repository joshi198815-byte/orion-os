"""Cobertura de la identidad: lo que es marca ORION no puede quedar sin copiar.

Este test cierra la familia de huecos que aparecieron uno por uno:
  - usr/share/wallpapers/orion: el tema SDDM lo referencia (theme.conf y
    Main.qml apuntan a ORION_OS_Wallpaper_Interfaz.jpg / _Base.svg) y
    orion-identidad no lo copiaba -> login negro en el instalado;
  - etc/xdg/plasma-workspace/env/orion-vm.sh: workaround de DRM para
    VirtualBox/VMware, sin el el instalado en esas VMs puede quedar negro.

Regla: todo archivo del airootfs que sea de marca ORION (nombre o carpeta con
'orion') tiene que estar cubierto por la lista IDENTIDAD, salvo los que son
explicitamente del live (se listan abajo y se explica por que).
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
AIROOT = REPO / "orion-profile" / "airootfs"
SCRIPT = AIROOT / "usr" / "local" / "bin" / "orion-identidad"

# Archivos de marca que SON del live y no se copian al instalado.
SOLO_LIVE = {
    "usr/local/bin/orion-live-setup": "prepara el live (enmascara sddm, autologin tty1)",
    "etc/systemd/system/orion-live-setup.service": "unit del live",
    "etc/systemd/system-preset/99-orion.preset": "preset del live",
    "etc/sddm.conf.d/orion.conf": "conf de sddm del live (autologin/Sin display manager)",
    # El live autologuea a `orion`, no a root: este autostart de root es resto
    # del esquema viejo (root con autologin). El del usuario ya va por
    # etc/skel/.config, que SI se copia.
    "root/.config/autostart/orion-wallpaper.desktop": "autostart de root del live",
    # Instalador desatendido: solo tiene sentido corriendo desde el live (es
    # quien INSTALA el disco). En el sistema instalado no hay nada que instalar.
    "usr/local/bin/orion-instalar-auto": "instalador desatendido: solo existe en el live",
}


def leer(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def copiadas() -> list:
    texto = leer(SCRIPT)
    m = re.search(r"(?ms)^IDENTIDAD=\(\n(.*?)^\)", texto)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else []


def archivos_de_marca() -> list:
    salida = []
    for p in sorted(AIROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(AIROOT)).replace("\\", "/")
        if "orion" in p.name.lower() or "orion" in rel.lower():
            salida.append(rel)
    return salida


class CoberturaDeIdentidadTest(unittest.TestCase):
    def setUp(self):
        self.lista = copiadas()
        self.marca = archivos_de_marca()

    def test_la_lista_tiene_rutas(self):
        self.assertGreaterEqual(len(self.lista), 20, self.lista)

    def test_todo_archivo_de_marca_esta_cubierto_o_es_del_live(self):
        def cubierta(rel):
            return any(rel == c or rel.startswith(c.rstrip("/") + "/")
                       for c in self.lista)

        sin_cubrir = [r for r in self.marca
                      if not cubierta(r) and r not in SOLO_LIVE]
        self.assertEqual(
            sin_cubrir, [],
            "estos archivos de marca no llegan al sistema instalado: %s" % sin_cubrir)

    def test_lo_del_live_no_esta_en_la_lista(self):
        """No se copia lo del live; el autologin del instalado se GENERA aparte
        (sddm enmascarado + getty@tty1 + .bash_profile, ver
        test_identidad_instalado/test_identidad_funcional)."""
        for rel in SOLO_LIVE:
            self.assertNotIn(rel, self.lista, "no se copia al instalado: " + rel)

    def test_la_carpeta_de_wallpapers_de_marca_se_copia(self):
        """El tema SDDM la referencia: sin ella el login del instalado es negro."""
        self.assertIn("usr/share/wallpapers/orion", self.lista)
        tema = leer(AIROOT / "usr/share/sddm/themes/orion/theme.conf")
        self.assertIn("file:///usr/share/wallpapers/orion/", tema,
                      "el tema SDDM referencia wallpapers/orion")

    def test_el_workaround_de_vm_por_sesion_se_copia(self):
        self.assertIn("etc/xdg/plasma-workspace/env/orion-vm.sh", self.lista)

    def test_todas_las_rutas_de_la_lista_existen_en_el_perfil(self):
        faltan = [c for c in self.lista if not (AIROOT / c).exists()]
        self.assertEqual(faltan, [], "la lista nombra rutas inexistentes: %s" % faltan)


if __name__ == "__main__":
    unittest.main()
