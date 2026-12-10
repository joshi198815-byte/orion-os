"""Contrato de las guardas del instalador y del E2E por dispositivo de bloque (H2).

Estos tests son estáticos a propósito: el E2E real necesita root, qemu y minutos
de reloj, así que no puede correr en la suite. Lo que sí se puede blindar es que
el código no vuelva atrás:

  - `e2e-install.sh --disk-kind loop` debe seguir existiendo y usar el loop en
    los tres puntos donde antes se usaba el archivo (instalar, verificar, bootear).
  - `guard_target` no puede volver a tener el bloque muerto `findmnt … then : ; fi`.
  - El script de guardas negativas debe cubrir los cinco casos y cortar con
    exit != 0 cuando alguno falle (si sale 0 siempre, no verifica nada).

Corren con `python3 -m unittest discover tests`, igual que el resto del repo
(no hay pytest en la máquina de build).
"""

import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def read(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8", errors="replace")


def code_only(text: str) -> str:
    """Descarta comentarios para que un ejemplo en prosa no cuente como código."""
    out = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        out.append(line.split("  #", 1)[0] if "  #" in line else line)
    return "\n".join(out)


class TestE2EInstallDiskKind(unittest.TestCase):
    """--disk-kind loop: el mismo E2E, pero sobre /dev/loopN."""

    def test_flag_parseada(self):
        code = code_only(read("tools/build/e2e-install.sh"))
        self.assertIn("--disk-kind)", code)
        self.assertIn("DISK_KIND=${2:-file}", code)

    def test_default_es_file(self):
        code = code_only(read("tools/build/e2e-install.sh"))
        self.assertIn('DISK_KIND="file"', code)

    def test_tres_puntos_usan_el_target(self):
        code = code_only(read("tools/build/e2e-install.sh"))
        # instalar, verificar y arrancar tienen que apuntar al mismo destino
        self.assertIn('inst_args=( --disk "$TARGET"', code)
        self.assertIn('verify-installed-system.sh" --disk "$TARGET"', code)
        self.assertIn("file=${TARGET}", code)
        # y no quedar restos apuntando al archivo
        self.assertNotIn("file=${DISK}", code)
        self.assertNotIn('--disk "$DISK"', code)

    def test_loop_se_libera(self):
        code = code_only(read("tools/build/e2e-install.sh"))
        self.assertIn('losetup --find --show "$DISK"', code)
        self.assertIn("losetup -d", code)

    def test_kind_invalido_no_sigue(self):
        code = code_only(read("tools/build/e2e-install.sh"))
        self.assertIn('disk_kind" "valor inválido', code)


class TestBootChecks(unittest.TestCase):
    """El check de systemd no puede volver a exigir sólo su banner en ttyS0.

    Con `quiet` en la cmdline el banner `systemd[1]` no se imprime: la corrida
    del 2026-12-10 llegó a `orion login:` y aun así reportaba "systemd no arrancó".
    """

    def test_systemd_acepta_evidencia_indirecta(self):
        raw = read("tools/build/e2e-install.sh")
        # la nota vive en un comentario: code_only() la borra, se busca en crudo
        self.assertIn("# OJO: con `quiet`", raw, "se perdió la nota del motivo")
        code = code_only(raw)
        inicio = code.find('report PASS "systemd"')
        fin = code.find('report FAIL "systemd" "systemd no arrancó')
        self.assertNotEqual(inicio, -1)
        self.assertNotEqual(fin, -1, "se perdió el FAIL de último recurso")
        bloque = code[inicio:fin]
        self.assertIn("login:", bloque, "el check volvió a exigir sólo systemd[1]")
        self.assertIn("if clean | grep -qa 'systemd\\[1\\]'; then", code)

    def test_target_no_queda_skipped_con_login(self):
        code = code_only(read("tools/build/e2e-install.sh"))
        inicio = code.find('report PASS "systemd_target"')
        fin = code.find('report SKIPPED "systemd_target"')
        self.assertNotEqual(inicio, -1)
        self.assertNotEqual(fin, -1)
        self.assertIn("login:", code[inicio:fin], "multi-user se omite aunque haya prompt")


class TestAttachPartAceptaBloque(unittest.TestCase):
    """attach_part no puede rechazar un /dev/loopN como si fuera un archivo perdido.

    Con `--disk-kind loop` el destino es un dispositivo de bloque; `[ -f ]` da NO
    sobre él, y la corrida del 2026-12-10 moría con "la imagen de disco
    desapareció antes del losetup" aunque el loop existía.
    """

    def test_acepta_archivo_o_bloque(self):
        code = code_only(read("installer/lib/common.sh"))
        self.assertIn('[ -f "$img" ] || [ -b "$img" ]', code,
                      "attach_part volvió a exigir archivo regular")
        self.assertNotIn('[ -f "$img" ] || die "la imagen de disco desapareció', code)

    def test_realpath_sigue_comprobado(self):
        code = code_only(read("installer/lib/common.sh"))
        self.assertIn("no pude resolver la imagen de disco", code)


class TestPuntoDeMontajeFueraDeMnt(unittest.TestCase):
    """`/mnt` en WSL2 se desmonta bajo carga: mount(2) devuelve ENOENT sobre un
    directorio que existía (medido en la corrida del 2026-12-10, tres intentos)."""

    def test_e2e_usa_ext4(self):
        code = code_only(read("tools/build/e2e-install.sh"))
        self.assertIn('export MNT_TARGET="${WORK}/mnt-destino"', code)

    def test_no_queda_el_default_bajo_mnt(self):
        code = code_only(read("tools/build/e2e-install.sh"))
        self.assertIn("report PASS \"mnt_target\"", code)

    def test_mount_dev_recrea_el_dir(self):
        code = code_only(read("installer/lib/partition.sh"))
        self.assertIn('[ -d "$dir" ] || mkdir -p "$dir"', code,
                      "mount_dev volvió a abortar si el punto de montaje desaparece")

    def test_no_hay_cwd_sobre_drvfs(self):
        """getcwd() falla cuando /mnt/c se desmonta: los hijos no deben heredarlo."""
        e2e = code_only(read("tools/build/e2e-install.sh"))
        self.assertIn("cd / || cd /", e2e, "el instalador puede heredar un cwd sobre drvfs")
        bg = code_only(read(".jarvis/scripts/e2e-bg.sh"))
        self.assertIn("cd /var/tmp || cd /", bg, "el runner del E2E quedó con cwd en drvfs")


class TestGuardTarget(unittest.TestCase):
    """guard_target no puede volver a tener el chequeo que no hacía nada."""

    def test_sin_bloque_muerto(self):
        code = code_only(read("installer/lib/common.sh"))
        self.assertNotIn('if findmnt -no SOURCE -T "$target" >/dev/null 2>&1; then', code)
        self.assertNotIn("      :\n    fi", code)

    def test_compara_el_rootfs_en_uso(self):
        code = code_only(read("installer/lib/common.sh"))
        self.assertIn("findmnt -no SOURCE -T /", code)
        self.assertIn("contiene el sistema en uso", code)

    def test_sigue_rechazando_lo_de_antes(self):
        code = code_only(read("installer/lib/common.sh"))
        self.assertIn("selección ambigua", code)
        self.assertIn("el destino no existe", code)
        self.assertIn("disco físico", code)
        self.assertIn("destino no soportado", code)
        self.assertIn("particiones montadas", code)


class TestComodinAntesDeRealpath(unittest.TestCase):
    """La guarda de comodines tiene que ser alcanzable (se medía inalcanzable)."""

    def test_comodin_antes_de_realpath(self):
        code = code_only(read("installer/orion-install.sh"))
        pos_comodin = code.find("*'*'*")
        pos_realpath = code.find('DISK=$(realpath -e -- "$DISK"')
        self.assertNotEqual(pos_comodin, -1, "se perdió la guarda de comodines")
        self.assertNotEqual(pos_realpath, -1, "se perdió la resolución de --disk")
        self.assertLess(
            pos_comodin,
            pos_realpath,
            "la guarda de comodines quedó después de realpath (inalcanzable)",
        )

    def test_existencia_antes_de_realpath(self):
        code = code_only(read("installer/orion-install.sh"))
        pos_existe = code.find('[ -e "$DISK" ] || die "el destino no existe')
        pos_realpath = code.find('DISK=$(realpath -e -- "$DISK"')
        self.assertNotEqual(pos_existe, -1)
        self.assertLess(pos_existe, pos_realpath)


class TestGuardsScript(unittest.TestCase):
    """El script de pruebas negativas tiene que poder fallar."""

    def test_cinco_guardas(self):
        code = code_only(read("tools/build/e2e-install-guards.sh"))
        for caso in ("G1_sin_yes", "G2_comodin", "G3_inexistente",
                     "G4_no_soportado", "G5_loop_montado"):
            self.assertIn(caso, code, f"falta el caso {caso}")

    def test_no_es_verde_por_defecto(self):
        code = code_only(read("tools/build/e2e-install-guards.sh"))
        self.assertIn('[ "$fail" -eq 0 ] || exit 1', code)
        self.assertIn("GUARDAS_OK", code)

    def test_comprueba_que_el_disco_quedo_intacto(self):
        code = code_only(read("tools/build/e2e-install-guards.sh"))
        self.assertIn("HASH_BEFORE", code)
        self.assertIn("HASH_AFTER", code)
        self.assertIn("sha256sum", code)

    def test_rechazo_rc0_cuenta_como_fallo(self):
        code = code_only(read("tools/build/e2e-install-guards.sh"))
        self.assertIn("rc=0: el instalador ACEPTÓ", code)


class TestSessionE2E(unittest.TestCase):
    """El E2E de sesión no puede dar PASS sin haber mirado la pantalla."""

    def test_exige_framebuffer(self):
        code = code_only(read("tools/build/e2e-session.sh"))
        self.assertIn("screendump", code)
        self.assertIn("framebuffer", code)
        self.assertTrue("no negro" in code or "no negras" in code)

    def test_timeout_no_es_pass(self):
        code = code_only(read("tools/build/e2e-session.sh"))
        self.assertIn('report FAIL "target_grafico"', code)
        self.assertIn('report FAIL "sesion_iniciada"', code)

    def test_limpia_loop_y_qemu(self):
        code = code_only(read("tools/build/e2e-session.sh"))
        self.assertIn("kill -TERM", code)
        self.assertIn("losetup -d", code)


if __name__ == "__main__":
    unittest.main()
