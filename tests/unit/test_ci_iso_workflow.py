"""Contrato del job de CI que arranca la ISO (hito H5).

El riesgo real de un E2E en CI no es que falle: es que **pase sin probar nada**
(ISO de 0 bytes, KVM ausente y emulación que nunca llega a init, `|| true` en el
paso de arranque, artefacto que no se sube). Estos tests fijan las condiciones
que hacen que el job signifique algo.

No ejecutan QEMU ni construyen la ISO: eso lo hace el runner de GitHub con KVM.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "ci-iso.yml"
SCRIPT = REPO / "tools" / "ci" / "iso-boot.sh"
E2E = REPO / "tools" / "build" / "e2e-iso.sh"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def code_only(text: str) -> str:
    out = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        out.append(line.split("  #", 1)[0] if "  #" in line else line)
    return "\n".join(out)


class TestWorkflowExiste(unittest.TestCase):
    def test_archivos_presentes(self):
        for path in (WORKFLOW, SCRIPT, E2E):
            self.assertTrue(path.is_file(), f"falta {path.relative_to(REPO)}")

    def test_sintaxis_shell(self):
        import subprocess

        # En Windows `bash` suele ser el de WSL, que no entiende rutas "C:\...".
        # Se intenta con ruta relativa y, si el intérprete no puede abrir el
        # archivo, se salta: en el runner Linux (que es donde corre el job) sí
        # se ejecuta, y `bash -n` se corre también a mano antes de commitear.
        result = subprocess.run(
            ["bash", "-n", "tools/ci/iso-boot.sh"],
            cwd=str(REPO),
            capture_output=True,
            text=True,
        )
        if result.returncode != 0 and "No such file" in (result.stderr or ""):
            self.skipTest("el bash local no puede leer rutas de Windows")
        self.assertEqual(result.returncode, 0, result.stderr)


class TestWorkflowNoEsDecorativo(unittest.TestCase):
    def setUp(self):
        self.text = read(WORKFLOW)
        self.code = code_only(self.text)

    def test_dispara_en_push_y_pr(self):
        self.assertIn("push:", self.code)
        self.assertIn("pull_request:", self.code)
        self.assertIn("workflow_dispatch:", self.code)

    def test_tiene_timeout(self):
        self.assertIn("timeout-minutes:", self.code)

    def test_habilita_kvm(self):
        # Sin este paso /dev/kvm es ilegible y el arranque no puede usar KVM.
        self.assertIn("udev/rules.d", self.code)
        self.assertIn("chmod 666 /dev/kvm", self.code)

    def test_instala_ovmf_para_uefi(self):
        self.assertIn("ovmf", self.code, "sin OVMF no se puede probar UEFI")

    def test_deps_del_build_completas(self):
        # build-iso.sh require_cmd: mmdebstrap mksquashfs xorriso cpio gzip
        # grub-mkrescue mtools file. grub-mkrescue viene en grub2-common.
        for pkg in ("grub2-common", "file", "squashfs-tools", "xorriso"):
            self.assertIn(pkg, self.code, f"falta el paquete {pkg}")

    def test_pr_filtra_por_paths(self):
        # Sin filtro, cada PR gasta hasta 60 min de runner con KVM.
        pr_block = self.code.split("pull_request:", 1)
        self.assertEqual(len(pr_block), 2, "no hay bloque pull_request")
        self.assertIn("paths:", pr_block[1].split("workflow_dispatch:", 1)[0])

    def test_arranca_la_iso_con_el_script(self):
        self.assertIn("tools/ci/iso-boot.sh", self.code,
                      "el job no invoca el arranque real")

    def test_no_oculta_fallos(self):
        # `|| true`, `continue-on-error` o `if: success() || true` convierten el
        # job en verde siempre. Sólo se permite ignorar el paso de evidencia.
        for line in self.code.splitlines():
            if "iso-boot.sh" in line:
                self.assertNotIn("|| true", line)
                self.assertNotIn("|| :", line)
        self.assertNotIn("continue-on-error: true", self.code)

    def test_sube_evidencia_siempre(self):
        self.assertIn("upload-artifact", self.code)
        self.assertIn("if: always()", self.code)
        self.assertIn("build/ci-evidence", self.code)


class TestScriptFallaHonestamente(unittest.TestCase):
    def setUp(self):
        self.code = code_only(read(SCRIPT))

    def test_exige_kvm_antes_de_construir(self):
        pos_kvm = self.code.find("/dev/kvm")
        pos_build = self.code.find("build-iso.sh --from-rootfs")
        self.assertNotEqual(pos_kvm, -1, "no verifica /dev/kvm")
        self.assertNotEqual(pos_build, -1, "no construye la ISO")
        self.assertLess(pos_kvm, pos_build,
                        "construye primero y descubre la falta de KVM después")

    def test_el_modo_estricto_vive_en_el_e2e(self):
        """La sonda funcional de KVM está en e2e-iso.sh, no duplicada acá."""
        e2e = code_only(read(E2E))
        self.assertIn("kvm_usable", e2e)
        self.assertIn("ORION_REQUIRE_KVM", e2e)
        self.assertIn("se niega a arrancar en TCG", e2e)

    def test_rechaza_iso_diminuta(self):
        # Un xorriso que muere a mitad deja un .iso de pocos KB: arrancarlo y
        # reportar PASS sería un falso verde.
        self.assertIn("10485760", self.code)

    def test_corre_los_dos_firmwares(self):
        self.assertIn('FW_LIST="bios uefi"', self.code)

    def test_exige_veredicto_del_e2e(self):
        # rc=0 no alcanza: el E2E tiene que haber impreso su PASS.
        self.assertIn("grep -q 'RESULTADO: PASS'", self.code)

    def test_propaga_el_fallo(self):
        self.assertIn('exit "$rc_total"', self.code)
        self.assertIn("ISO_BOOT=PASS", self.code)
        self.assertIn("ISO_BOOT=FAIL", self.code)

    def test_usa_el_e2e_del_repo(self):
        self.assertIn("tools/build/e2e-iso.sh --iso", self.code,
                      "el CI dejó de usar el mismo E2E que se corre a mano")

    def test_set_euo_pipefail(self):
        # sin -e el preflight (KVM, herramientas, ISO) se traga fallos
        self.assertIn("set -euo pipefail", self.code)
        self.assertNotIn("set +e", self.code, "no puede apagar errexit a mitad del script")

    def test_construye_desde_rootfs_no_desde_img(self):
        """`build-base-image.sh` deja un rootfs, NO un `.img`.

        La primera versión de este script asumía que dejaba un `.img` y después
        exigía uno: el job habría muerto siempre con "no dejó ningún .img".
        La cadena real es rootfs → `build-iso.sh --from-rootfs`.
        """
        self.assertIn("build-base-image.sh", self.code)
        self.assertIn("--from-rootfs", self.code)
        self.assertLess(
            self.code.find("build-base-image.sh"),
            self.code.find("build-iso.sh --from-rootfs"),
            "llama build-iso.sh sin haber generado el rootfs",
        )
        # Sin --from-rootfs, build-iso.sh autodetecta un .img que no existe.
        self.assertIn('build-iso.sh --from-rootfs "$ROOTFS"', self.code)

    def test_rootfs_se_pregunta_a_common_sh(self):
        """La ruta del rootfs la define lib/common.sh: no se repite la fórmula."""
        self.assertIn("source tools/build/lib/common.sh", self.code)
        self.assertIn('"$ORION_ROOTFS"', self.code)
        self.assertNotIn("build/work/rootfs", self.code,
                         "ruta de rootfs hardcodeada: puede divergir de common.sh")

    def test_eleva_privilegios_para_el_build(self):
        # build-iso.sh llama require_root y muere sin root.
        self.assertIn("sudo -n", self.code)
        self.assertIn("bash tools/build/build-iso.sh --from-rootfs", self.code)

    def test_pasa_el_entorno_a_traves_de_sudo(self):
        """`sudo` descarta el entorno: ORION_WORK/ORION_OUT se perderían.

        Sin esto, apuntar ORION_WORK a ext4 (por disco) se ignora en silencio y
        el build escribe en el default.
        """
        self.assertIn("$SUDO env ORION_WORK=", self.code)
        self.assertIn("ORION_OUT=", self.code)

    def test_falla_si_common_sh_no_da_rutas(self):
        # Set -e aborta con rc!=0 pero sin mensaje: hay que decirlo.
        self.assertIn("no pude leer ORION_ROOTFS/ORION_OUT", self.code)
        self.assertIn("no definió ORION_ROOTFS/ORION_OUT", self.code)

    def test_parsea_rutas_por_etiqueta_no_por_linea(self):
        """Si common.sh emite algo al sourcearse, `sed -n 1p` devuelve basura."""
        self.assertIn("ROOTFS=%s", self.code)
        self.assertIn("s/^ROOTFS=//p", self.code)
        self.assertIn("s/^OUT=//p", self.code)
        self.assertNotIn("sed -n 1p", self.code)
        self.assertNotIn("sed -n 2p", self.code)

    def test_help_no_usa_rango_fijo_de_lineas(self):
        """Un rango fijo se desincroniza en cuanto crece el header."""
        self.assertNotIn("sed -n '2,25p'", self.code)
        self.assertIn("/^set -euo pipefail$/p", self.code)

    def test_valida_que_el_rootfs_este_completo(self):
        """Un rootfs de un build abortado pasa build-iso.sh (sólo mira apt-get)."""
        self.assertIn("rootfs_ok", self.code)
        self.assertIn("lib/modules", self.code)
        self.assertIn("rootfs quedó incompleto", self.code)

    def test_elige_la_iso_mas_reciente_por_mtime(self):
        # `sort | tail` elige el path mayor, no la ISO recién construida.
        self.assertIn("ls -1t", self.code)
        self.assertNotIn("compgen -G", self.code)

    def test_no_hace_chown_de_todo_build(self):
        """`chown -R build` rompe el rootfs (setuid de su/sudo/passwd)."""
        self.assertIn('chown -R "$(id -u):$(id -g)" "$OUT_DIR"', self.code)
        self.assertNotIn('chown -R "$(id -u):$(id -g)" build', self.code)

    def test_la_consola_serial_va_al_directorio_de_evidencia(self):
        """Un FAIL sin la consola obliga a reproducir el problema a ciegas."""
        self.assertIn('ORION_BOOT_LOG_DIR="$EVIDENCE_DIR"', self.code)
        e2e = code_only(read(E2E))
        self.assertIn("ORION_BOOT_LOG_DIR:-", e2e,
                      "el E2E ignora ORION_BOOT_LOG_DIR: el log queda fuera del artifact")

    def test_exige_kvm_en_modo_estricto(self):
        """El E2E cae a TCG en silencio; en CI eso es un timeout, no un PASS."""
        self.assertIn('export ORION_REQUIRE_KVM="$REQUIRE_KVM"', self.code)
        # La sonda funcional vive en e2e-iso.sh: acá no se duplica.
        self.assertNotIn("KVM_CHECK=", self.code,
                         "sonda de KVM duplicada: puede divergir de kvm_usable()")

    def test_modo_estricto_tiene_escape_para_laboratorio(self):
        """El header documenta --iso/--skip-build: deben seguir siendo usables."""
        self.assertIn("--allow-tcg", self.code)
        self.assertIn("REQUIRE_KVM=0", self.code)
        self.assertIn('if [ "$REQUIRE_KVM" = "1" ]', self.code)

    def test_verifica_que_existe_kvm_legible(self):
        self.assertIn("[ -e /dev/kvm ]", self.code)
        self.assertIn("[ -r /dev/kvm ]", self.code)

    def test_herramientas_antes_de_construir(self):
        self.assertLess(
            self.code.find("for cmd in qemu-system-x86_64"),
            self.code.find("build-iso.sh"),
            "usa qemu/xorriso antes de verificar que existen",
        )

    def test_no_hay_and_and_que_aborte_con_errexit(self):
        self.assertNotIn('[ -n "$ONLY" ] && FW_LIST', self.code)


class TestE2EISOSigueExigiendoLogin(unittest.TestCase):
    """El E2E del que depende el CI no puede haberse ablandado."""

    def test_busca_login(self):
        text = read(E2E)
        self.assertIn("login", text.lower())

    def test_falla_con_exit_1(self):
        self.assertIn("exit 1", code_only(read(E2E)))

    def test_sondea_kvm_de_verdad_y_no_solo_el_nodo(self):
        # /dev/kvm puede existir y no funcionar (WSL2 sin nested virt).
        code = code_only(read(E2E))
        self.assertIn("kvm_usable()", code)
        self.assertIn("-accel kvm", code)

    def test_modo_estricto_no_cae_a_tcg(self):
        """Con ORION_REQUIRE_KVM=1 debe morir, no degradar a TCG."""
        code = code_only(read(E2E))
        pos = code.find('ORION_REQUIRE_KVM:-0')
        self.assertNotEqual(pos, -1, "el E2E no conoce el modo estricto del CI")
        bloque = code[pos:pos + 700]
        self.assertIn("die", bloque, "en modo estricto no falla: cae a TCG")
        # El fallback a TCG queda en la rama else, después del die estricto.
        self.assertIn('ACCEL="tcg"', bloque,
                      "se perdió el fallback a TCG para hosts de laboratorio")


if __name__ == "__main__":
    unittest.main()
