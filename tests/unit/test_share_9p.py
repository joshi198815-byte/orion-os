"""virtio-9p: iterar QML en el guest sin reconstruir la imagen.

Sugerencia 1 del plan. Cada verificación visual costaba ~13 min porque el binario
y los assets viajaban dentro de una imagen de 3.5 GB. Compartiendo el repo del
host por 9p, editar QML en `C:\\ORION OS` y verlo en el guest tarda segundos.

Dos piezas, con contratos distintos:

* `tools/testing/lab-boot-c.sh` con `ORION_SHARE=1` agrega
  `-virtfs local,path=...,mount_tag=orionrepo`. Sin la variable el arranque queda
  igual que antes (las otras sondas no cambian).
* `tools/lab/guest-mount-share.sh` corre DENTRO del guest: monta el tag, valida
  que sea el repo ORION, y reinicia la sesión apuntando `ORION_ASSET_ROOT` al
  share mediante un drop-in de systemd (sin editar la unidad del repo).

Los casos verifican lo que puede romperse en silencio: que la opción sea opt-in,
que el tag coincida entre las dos puntas, y que el guest no arranque "OK" con un
share que no es el repo.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BOOT = ROOT / "tools" / "testing" / "lab-boot-c.sh"
GUEST = ROOT / "tools" / "lab" / "guest-mount-share.sh"
TAG = "orionrepo"


def _bash_n(path: Path) -> None:
    bash = shutil.which("bash")
    if not bash:
        raise unittest.SkipTest("bash no disponible")
    with path.open("rb") as fh:
        r = subprocess.run([bash, "-n"], stdin=fh, capture_output=True, text=True)
    assert r.returncode == 0, f"{path.name}: {r.stderr}"


class ArranqueConShareTest(unittest.TestCase):
    def setUp(self):
        self.src = BOOT.read_text(encoding="utf-8")

    def test_sintaxis(self):
        _bash_n(BOOT)

    def test_es_opt_in(self):
        """Sin ORION_SHARE=1 el arranque no cambia: las otras sondas dependen de eso."""
        self.assertIn('if [ "${ORION_SHARE:-0}" = "1" ]', self.src)
        # Los argumentos viven en un array vacío por defecto.
        self.assertRegex(self.src, r"SHARE_ARGS=\(\)")
        self.assertIn('${SHARE_ARGS[@]+"${SHARE_ARGS[@]}"}', self.src)

    def test_define_el_tag_que_espera_el_guest(self):
        self.assertIn(f"mount_tag={TAG}", self.src)

    def test_falla_si_la_ruta_no_existe(self):
        # Compartir una ruta inexistente hace que QEMU arranque sin el share y el
        # guest falle más tarde con un error confuso.
        self.assertIn("no existe $SHARE_PATH para compartir", self.src)

    def test_permite_override_de_la_ruta(self):
        self.assertIn("ORION_SHARE_PATH", self.src)

    def test_usa_multidevs_remap(self):
        # Sin multidevs, 9p se niega a exportar un árbol con dispositivos
        # distintos (drvfs + subvolúmenes) y el mount falla.
        self.assertIn("multidevs=remap", self.src)
        self.assertIn("security_model=none", self.src)


class GuestMountTest(unittest.TestCase):
    def setUp(self):
        self.src = GUEST.read_text(encoding="utf-8")

    def test_sintaxis(self):
        _bash_n(GUEST)

    def test_usa_el_mismo_tag(self):
        self.assertIn(f"TAG=${{ORION_SHARE_TAG:-{TAG}}}", self.src)

    def test_exige_root(self):
        self.assertIn('id -u', self.src)
        self.assertIn("correr como root dentro del guest", self.src)

    def test_valida_que_sea_el_repo_orion(self):
        # Sin esta guarda, un mount vacío o de otra ruta seguía como OK.
        self.assertIn("src/main.cpp", self.src)
        self.assertIn("el share no parece el repo ORION", self.src)

    def test_monta_virtio_9p(self):
        self.assertIn("-t 9p -o trans=virtio", self.src)

    def test_apunta_los_assets_al_share(self):
        self.assertIn("ORION_ASSET_ROOT", self.src)
        self.assertIn("Desktop_Visual_Final/assets", self.src)

    def test_reinicia_por_drop_in_sin_editar_la_unidad(self):
        self.assertIn("/etc/systemd/system/orion-session@orion.service.d", self.src)
        self.assertIn("daemon-reload", self.src)
        # No debe pisar la unidad del repo.
        self.assertNotRegex(self.src, r">\s*/usr/lib/systemd/system/")

    def test_permite_no_reiniciar(self):
        self.assertIn("--no-restart", self.src)

    def test_reporta_el_estado_de_la_sesion(self):
        self.assertIn("systemctl is-active", self.src)

    def test_no_deja_el_shell_corriendo_como_root(self):
        """El binario aborta con 'orion-shell: no se ejecuta como root'."""
        self.assertNotIn("orion-shell &\n", self.src)


if __name__ == "__main__":
    unittest.main()
