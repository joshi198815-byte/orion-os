#!/usr/bin/env python3
"""T12 — baseline de seguridad in-guest: contrato estático de los scripts.

No arranca QEMU. Verifica lo que se puede afirmar sin laboratorio:

1. El baseline del guest es bash válido y **read-only** (no instala, no habilita
   servicios, no escribe en /etc ni en /proc/sys).
2. Emite el formato `T12|<ID>|<PASS|FAIL|SKIP>|<detalle>` para los 12 controles
   y sale !=0 cuando hay FAIL.
3. Un sshd ausente se reporta SKIP, nunca PASS (no hay veredicto falso).
4. El runner inyecta el baseline + su unit en la copia de trabajo, habilita la
   unit en multi-user y orion-graphical, y refresca el sidecar del sha.
5. El build instala la configuración declarada del repo
   (platform/system-base/config/security/) — sin eso el baseline no puede pasar.
6. Si existe la evidencia, tiene la tabla y el resultado del guest.

Ejecución: python -m unittest tests.unit.test_security_baseline -v
"""

from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUEST = ROOT / "tools/lab/guest-t12-security-baseline.sh"
RUNNER = ROOT / "tools/lab/t12-run-baseline.sh"
BUILD = ROOT / "tools/build/build-base-image.sh"
SEC_DIR = ROOT / "platform/system-base/config/security"
EVIDENCE = ROOT / "docs/evidence/security/t12-baseline"

CONTROLES = [
    "FW-01",
    "SSH-01",
    "SYS-01",
    "SYS-02",
    "SYS-03",
    "SYS-04",
    "SYS-05",
    "USR-01",
    "USR-02",
    "NET-01",
    "SEC-01",
    "SEC-02",
]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def bash_syntax_ok(path: Path) -> tuple[bool, str]:
    # `bash -n` lee de stdin cuando no recibe archivo: asi el chequeo no depende
    # de traducir la ruta (C:\ con espacios) al shell que este en el PATH.
    # bytes, no texto: en Windows el modo texto del pipe traduce \n -> \r\n y
    # bash reportaria un error de sintaxis que el archivo no tiene.
    try:
        proc = subprocess.run(
            ["bash", "-n"],
            input=read(path).encode("utf-8"),
            capture_output=True,
            timeout=60,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:  # pragma: no cover
        return False, f"no se pudo ejecutar bash -n: {exc}"
    return proc.returncode == 0, proc.stderr.decode("utf-8", "replace").strip()


class GuestBaselineStaticTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(GUEST.is_file(), f"falta {GUEST.relative_to(ROOT)}")
        self.src = read(GUEST)

    def test_es_script_bash_con_shebang(self):
        self.assertTrue(self.src.startswith("#!/usr/bin/env bash"), "shebang esperado")

    def test_sintaxis_valida(self):
        ok, err = bash_syntax_ok(GUEST)
        self.assertTrue(ok, f"bash -n fallo: {err}")

    def test_fw01_acepta_la_salida_real_de_nft(self):
        """Regresion: nft imprime la politica despues del ';'.

        `nft list ruleset` real => `type filter hook input priority filter; policy drop;`.
        El primer patron cortaba en ';' y marcaba FAIL sobre un ruleset correcto.
        """
        m = re.search(r"grep -Eq '([^']*hook input[^']*)'", self.src)
        self.assertIsNotNone(m, "no se encontro el patron de FW-01 en el baseline")
        patron = m.group(1)
        muestra = (
            "table inet orion {\n"
            "\tchain entrada {\n"
            "\t\ttype filter hook input priority filter; policy drop;\n"
            "\t\tiifname \"lo\" accept\n"
            "\t}\n"
            "}\n"
        )
        proc = subprocess.run(
            ["bash", "-c", f"grep -Eq '{patron}'"], input=muestra.encode("utf-8"),
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 0, f"FW-01 no reconoce policy drop en la salida real de nft (patron: {patron})")

    def test_serial_duplica_a_la_consola(self):
        """--serial existe de verdad: el flag no puede quedar declarado y sin efecto."""
        self.assertIn("/dev/console", self.src)
        self.assertRegex(self.src, r'if \[ "\$SERIAL" = "1" \]')

    def test_es_read_only(self):
        """El baseline audita; no corrige. Cualquier mutación es un fallo de diseño."""
        prohibidos = {
            "apt-get": r"\bapt-get\b",
            "apt": r"(^|\s)apt\s+(install|remove|purge)",
            "systemctl mutante": r"systemctl\s+(start|stop|enable|disable|restart|mask)",
            "sysctl -w": r"sysctl\s+(-w|--write)",
            "nft mutante": r"nft\s+(add|delete|flush|insert|replace)\b",
            "escritura en /etc": r">\s*/etc/",
            "escritura en /proc/sys": r">\s*/proc/sys/",
            "escritura en /usr": r">\s*/usr/",
            "chmod/chown sobre el sistema": r"\b(chmod|chown)\s+[0-7a-z:]+\s+/(etc|usr|proc)",
            "useradd/usermod": r"\b(useradd|usermod|groupadd)\b",
            "linea shadow": r"\b(chpasswd|passwd\s+-)\b",
            "ufw/iptables": r"\b(ufw|iptables|ip6tables)\b\s",
        }
        for nombre, patron in prohibidos.items():
            with self.subTest(control=nombre):
                self.assertIsNone(
                    re.search(patron, self.src, re.MULTILINE),
                    f"el baseline no debe mutar el sistema ({nombre})",
                )

    def test_declara_los_doce_controles(self):
        # Los controles con sysctl se declaran por tabla (sysctl_check) para no
        # repetir el mismo bloque cinco veces; el resto pasa por verdict() directo.
        via_tabla = {"SYS-01", "SYS-02", "SYS-03", "SYS-04", "SYS-05"}
        for cid in CONTROLES:
            with self.subTest(control=cid):
                if cid in via_tabla:
                    self.assertRegex(
                        self.src,
                        rf"sysctl_check\s+{cid}\s",
                        f"{cid} no se declara por la tabla sysctl_check",
                    )
                else:
                    self.assertIn(
                        f"verdict {cid}", self.src,
                        f"{cid} no pasa por verdict() (sin PASS/FAIL auditable)",
                    )

    def test_formato_de_linea_y_resumen(self):
        self.assertIn('T12|$id|$st|', self.src, "formato T12|ID|estado|detalle esperado")
        self.assertIn("T12_TOTAL=", self.src)
        self.assertIn("T12_RESULT=PASS", self.src)
        self.assertIn("T12_RESULT=FAIL", self.src)

    def test_sale_distinto_de_cero_con_fail(self):
        # RC=1 en la rama de FAIL y exit "$RC" al final
        self.assertRegex(self.src, r"T12_RESULT=FAIL[\s\S]{0,80}RC=1")
        self.assertRegex(self.src, r"exit \"\$RC\"")

    def test_sshd_ausente_no_es_pass(self):
        # desde el control SSH hasta la primera comprobacion sysctl (SYS-01 aparece
        # antes en el encabezado del archivo, por eso se ancla en sysctl_check).
        bloque = self.src[self.src.index("section \"SSH-01"):]
        bloque = bloque[: bloque.index("sysctl_check SYS-01")]
        self.assertIn("SKIP", bloque, "sshd ausente debe reportarse SKIP, no PASS")
        # sshd ausente => rama propia con SKIP, antes de cualquier PASS
        self.assertIn("verdict SSH-01 SKIP", bloque)
        self.assertLess(
            bloque.index("verdict SSH-01 SKIP"),
            bloque.index("verdict SSH-01 PASS"),
            "el SKIP de 'sshd ausente' va antes del PASS de 'sshd auditado'",
        )
        self.assertRegex(
            bloque,
            r'if \[ -z "\$SSHD_BIN" \]; then[\s\S]*?verdict SSH-01 SKIP',
            "el SKIP tiene que estar guardado por la ausencia de sshd",
        )
        self.assertIn("sshd -T", self.src, "debe usar la configuracion efectiva")

    def test_sysctl_se_lee_de_proc_sys(self):
        for f in (
            "/proc/sys/kernel/randomize_va_space",
            "/proc/sys/fs/protected_hardlinks",
            "/proc/sys/fs/protected_symlinks",
            "/proc/sys/kernel/dmesg_restrict",
            "/proc/sys/net/ipv4/conf/all/rp_filter",
        ):
            with self.subTest(archivo=f):
                self.assertIn(f, self.src, f"{f} debe leerse, no asumirse")

    def test_listeners_se_clasifican_contra_allowlist(self):
        self.assertIn("ss -tulnp", self.src)
        self.assertIn("UNEXPECTED", self.src)
        self.assertIn("ALLOW =>", self.src)


class RunnerStaticTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(RUNNER.is_file(), f"falta {RUNNER.relative_to(ROOT)}")
        self.src = read(RUNNER)

    def test_sintaxis_valida(self):
        ok, err = bash_syntax_ok(RUNNER)
        self.assertTrue(ok, f"bash -n fallo: {err}")

    def test_inyecta_baseline_y_unit(self):
        self.assertIn("/usr/local/bin/orion-t12-baseline.sh", self.src)
        self.assertIn("orion-t12-baseline.service", self.src)
        self.assertIn("tools/lab/guest-t12-security-baseline.sh", self.src)

    def test_unit_corre_tambien_sin_sesion_grafica(self):
        self.assertIn("WantedBy=multi-user.target orion-graphical.target", self.src)

    def test_unit_no_bloquea_arranque(self):
        self.assertIn("SuccessExitStatus=0 1", self.src)

    def test_refresca_sidecar_del_sha(self):
        self.assertIn("$IMG.sha256", self.src)
        self.assertIn("ORION_EXPECT", self.src)

    def test_recupera_el_log_del_guest(self):
        self.assertIn("/var/log/orion/security-baseline.log", self.src)
        self.assertIn("docs/evidence/security/t12-baseline", self.src)

    def test_tiene_fallback_noload(self):
        self.assertIn("noload", self.src)


class ConfiguracionDeclaradaTests(unittest.TestCase):
    """El baseline solo puede pasar si el build instala la config del repo."""

    def setUp(self):
        self.build = read(BUILD)

    def test_existe_la_config_de_seguridad(self):
        for f in (
            "nftables-desktop.nft",
            "nftables-server.nft",
            "nftables.service",
            "99-orion-hardening.conf",
            "sshd-orion.conf",
        ):
            with self.subTest(archivo=f):
                self.assertTrue((SEC_DIR / f).is_file(), f"falta {f}")

    def test_build_copia_nftables(self):
        self.assertIn("nftables/orion.nft", self.build)
        self.assertRegex(self.build, r"nftables-\$\{ORION_PROFILE_SAFE\}\.nft")

    def test_build_copia_sysctl(self):
        self.assertIn("/etc/sysctl.d/99-orion-hardening.conf", self.build)

    def test_sshd_declarado_cumple_el_control_ssh01(self):
        """La config que se instala no puede contradecir el control que la audita."""
        conf = read(SEC_DIR / "sshd-orion.conf")
        for linea in (
            "PermitRootLogin no",
            "PasswordAuthentication no",
            "PermitEmptyPasswords no",
        ):
            with self.subTest(linea=linea):
                self.assertIn(linea, conf)

    def test_build_copia_sshd(self):
        self.assertIn("sshd_config.d", self.build)

    def test_politica_declara_drop_en_input(self):
        nft = read(SEC_DIR / "nftables-desktop.nft")
        self.assertRegex(nft, r"hook input[^\n]*policy drop")
        self.assertIn("flush ruleset", nft)

    def test_sysctl_declarado_coincide_con_el_baseline(self):
        conf = read(SEC_DIR / "99-orion-hardening.conf")
        for linea in (
            "kernel.randomize_va_space = 2",
            "fs.protected_hardlinks = 1",
            "fs.protected_symlinks = 1",
            "kernel.dmesg_restrict = 1",
            "net.ipv4.conf.all.rp_filter = 1",
        ):
            with self.subTest(linea=linea):
                self.assertIn(linea, conf)


class EvidenciaTests(unittest.TestCase):
    """Solo corre si la corrida in-guest dejo evidencia en el repo."""

    def setUp(self):
        self.log = EVIDENCE / "guest-t12.txt"
        if not self.log.is_file():
            self.skipTest("sin evidencia in-guest todavia (correr tools/lab/t12-run-baseline.sh)")

    def test_tiene_tabla_de_controles(self):
        txt = read(self.log)
        for cid in CONTROLES:
            with self.subTest(control=cid):
                self.assertRegex(txt, rf"T12\|{cid}\|(PASS|FAIL|SKIP)\|")

    def test_tiene_resumen_coherente(self):
        txt = read(self.log)
        m = re.search(r"T12_TOTAL=(\d+) T12_PASS=(\d+) T12_FAIL=(\d+) T12_SKIP=(\d+)", txt)
        self.assertIsNotNone(m, "falta el resumen T12_TOTAL=...")
        total, p, f, s = (int(x) for x in m.groups())
        self.assertEqual(total, len(CONTROLES), "el total debe ser el de controles")
        self.assertEqual(total, p + f + s)
        resultado = "PASS" if f == 0 else "FAIL"
        self.assertIn(f"T12_RESULT={resultado}", txt, "T12_RESULT incoherente con los FAIL")


if __name__ == "__main__":
    unittest.main(verbosity=2)
