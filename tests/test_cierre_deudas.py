"""Contrato del cierre de deudas de 1.0.0 (captura del panel y volumenes CI).

Dos deudas declaradas en la evidencia de 1.0.0:
- el panel de Configuracion no se podia probar en el live: los verificadores
  solo capturaban el escritorio. Ahora clickean el boton de la barra con
  virtio-tablet (QMP) y suben `configuracion.png` como evidencia;
- el primer cache MISS de la ISO murio con ENOSPC porque los workflows
  ignoraban WORK/OUT y todo caia en `/`. Ahora build.sh respeta las variables,
  construir-iso.sh pasa la ruta de salida y los tres workflows usan un volumen
  en /mnt con rutas absolutas de cache.
"""

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CI = REPO / "tools" / "ci"
WF = REPO / ".github" / "workflows"


def leer(p: Path) -> str:
    return p.read_text(encoding="utf-8")


class CapturaPanelConfiguracionTest(unittest.TestCase):
    def test_los_verificadores_abren_y_capturan_el_panel(self):
        for nombre in ("verificar-escritorio.py", "verificar-instalacion.py"):
            txt = leer(CI / nombre)
            with self.subTest(script=nombre):
                self.assertIn("virtio-tablet-pci", txt)
                self.assertIn("input-send-event", txt)
                self.assertIn('"configuracion.png"', txt)
                self.assertIn("def capturar_configuracion", txt)
                self.assertIn("CONFIGURACION=OK evidencia=", txt)
                self.assertIn("CONFIGURACION=FAIL motivo=", txt)
                self.assertIn("capturar_configuracion(qmp, outdir, medidor, datos)", txt)
                # el tooltip (~2%) no puede aprobar como panel abierto
                self.assertIn("umbral = 0.05", txt)

    def test_la_captura_del_panel_se_sube_como_evidencia(self):
        iso = leer(WF / "iso-vm-test.yml")
        for ruta in ("evidencia/configuracion.png", "evidencia-uefi/configuracion.png"):
            self.assertIn(ruta, iso, "el workflow del live no sube %s" % ruta)
        inst = leer(WF / "instalacion-vm-test.yml")
        self.assertIn("evidencia-instalacion-${{ matrix.firmware }}/*.png", inst,
                      "el artefacto de instalacion ya no incluye capturas *.png")


class VolumenesCiTest(unittest.TestCase):
    def test_build_respeta_work_y_out(self):
        build = leer(REPO / "orion-profile" / "build.sh")
        self.assertIn('OUT_DIR="${1:-${OUT:-', build)
        self.assertIn('WORK_DIR="${WORK:-', build)
        construir = leer(CI / "construir-iso.sh")
        self.assertIn('bash "$BUILD" "$OUT"', construir)

    def test_build_limpia_work_sin_borrar_el_punto_de_montaje(self):
        """En CI WORK_DIR es un bind-mount: `rm -rf` del directorio falla con
        'Device or resource busy' (run 49871868691)."""
        build = leer(REPO / "orion-profile" / "build.sh")
        self.assertNotIn('rm -rf "$WORK_DIR"\n', build)
        self.assertIn('find "$WORK_DIR" -mindepth 1 -maxdepth 1 -exec rm -rf', build)

    def test_los_workflows_usan_el_volumen_grande_y_montan_los_tres(self):
        for nombre in ("iso-vm-test.yml", "instalacion-vm-test.yml", "release-iso.yml"):
            txt = leer(WF / nombre)
            with self.subTest(workflow=nombre):
                self.assertIn("/mnt/orion-ci", txt)
                for var in ("WORKHOST", "PACCACHE", "OUTHOST", "VOLUMEN_CI="):
                    self.assertIn(var, txt, "falta %s en %s" % (var, nombre))
                self.assertIn('-v "$WORKHOST":/tmp/orion-build', txt)
                self.assertIn('-v "$PACCACHE":/var/cache/pacman/pkg', txt)
                self.assertIn('-v "$OUTHOST":/out', txt)
                self.assertIn("-e WORK=/tmp/orion-build", txt)
                self.assertIn("-e OUT=/out", txt)
                self.assertIn('"$OUTHOST"/*.iso', txt)
                # caches con rutas absolutas (misma clave/rama en todos)
                self.assertNotIn("path: orion-profile/work", txt)
                self.assertNotIn("path: orion-profile/out", txt)
                self.assertNotIn("path: .paccache", txt)


if __name__ == "__main__":
    unittest.main()
