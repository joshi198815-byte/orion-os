"""Contratos de H8: permisos de ORION AI y manifiesto del perfil Server.

Lo que se prueba acá es lo que no se puede dejar para después: que la política
falle cerrada, que un `deny` no se pueda ablandar, y que un perfil "server" no
pueda generarse con la seguridad abierta.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for rel in ("ai", "server"):
    path = str(REPO / rel)
    if path not in sys.path:
        sys.path.insert(0, path)

from orion_ai import ApprovalRequired, PermissionDenied, PolicyEngine, PolicyError, Rule  # noqa: E402
from orion_server import ProfileError, plan, validate_manifest  # noqa: E402

SERVER_MANIFEST = REPO / "server" / "orion_server" / "manifests" / "server.json"


def base_manifest(**overrides) -> dict:
    data = {
        "schema": 1,
        "name": "orion-server",
        "version": "0.1.0",
        "packages": ["openssh-server"],
        "services": ["ssh.service"],
        "firewall": {"default": "deny", "allow": ["22/tcp"]},
        "ssh": {"permit_root_login": False, "password_auth": False},
        "updates": {"security_auto": True},
    }
    data.update(overrides)
    return data


class PolicyEngineTest(unittest.TestCase):
    def test_default_es_deny(self):
        engine = PolicyEngine()
        decision = engine.explain("filesystem.read", "/etc/shadow")
        self.assertEqual(decision.effect, "deny")
        self.assertIsNone(decision.rule_id)
        self.assertFalse(decision.allowed)

    def test_default_allow_prohibido(self):
        # Una política que concede todo por defecto no es una política.
        with self.assertRaises(PolicyError):
            PolicyEngine(default_effect="allow")

    def test_allow_explicito(self):
        engine = PolicyEngine(rules=(
            Rule("r1", "allow", "filesystem.read", "/home/orion/*"),
        ))
        self.assertTrue(engine.explain("filesystem.read", "/home/orion/nota.txt").allowed)

    def test_allow_no_cubre_otra_ruta(self):
        engine = PolicyEngine(rules=(
            Rule("r1", "allow", "filesystem.read", "/home/orion/*"),
        ))
        self.assertEqual(engine.explain("filesystem.read", "/etc/shadow").effect, "deny")

    def test_deny_gana_en_igual_especificidad(self):
        engine = PolicyEngine(rules=(
            Rule("allow-wide", "allow", "filesystem.read", "*"),
            Rule("deny-secrets", "deny", "filesystem.read", "*"),
        ))
        self.assertEqual(engine.explain("filesystem.read", "/etc/shadow").rule_id, "deny-secrets")

    def test_regla_mas_especifica_gana(self):
        engine = PolicyEngine(rules=(
            Rule("deny-all", "deny", "filesystem.*"),
            Rule("allow-home", "allow", "filesystem.read", "/home/orion/*"),
        ))
        # 'filesystem.read' es más específica que 'filesystem.*'
        self.assertTrue(engine.explain("filesystem.read", "/home/orion/x").allowed)
        self.assertEqual(engine.explain("filesystem.write", "/home/orion/x").effect, "deny")

    def test_ask_exige_aprobacion(self):
        engine = PolicyEngine(rules=(Rule("ask-exec", "ask", "process.exec", "*"),))
        self.assertEqual(engine.explain("process.exec", "/usr/bin/ls").effect, "ask")
        with self.assertRaises(ApprovalRequired):
            engine.check("process.exec", "/usr/bin/ls")
        # con confirmación humana explícita, pasa
        self.assertTrue(engine.check("process.exec", "/usr/bin/ls", approved=True).effect == "ask")

    def test_deny_no_se_ablanda_con_approved(self):
        engine = PolicyEngine(rules=(Rule("no-root", "deny", "process.exec", "/usr/bin/sudo"),))
        with self.assertRaises(PermissionDenied):
            engine.check("process.exec", "/usr/bin/sudo", approved=True)

    def test_check_devuelve_decision_para_allow(self):
        engine = PolicyEngine(rules=(Rule("ok", "allow", "network.egress", "*.debian.org"),))
        decision = engine.check("network.egress", "cdn.debian.org")
        self.assertEqual(decision.rule_id, "ok")

    def test_auditoria_registra_todo_incluso_denegaciones(self):
        engine = PolicyEngine(rules=(Rule("ok", "allow", "network.egress", "*"),))
        engine.explain("network.egress", "example.com")
        engine.explain("filesystem.write", "/etc/passwd")
        self.assertEqual(len(engine.audit), 2)
        self.assertEqual([d.effect for d in engine.audit], ["allow", "deny"])
        self.assertIsInstance(engine.audit, tuple, "la auditoría no debe ser mutable")

    def test_capacidad_mal_formada_rechazada(self):
        engine = PolicyEngine()
        for bad in ("", "Filesystem.Read", "filesystem..read", "filesystem"):
            with self.assertRaises(PolicyError, msg=bad):
                engine.explain(bad)

    def test_reglas_invalidas_rechazadas(self):
        for kwargs in (
            {"id": "", "effect": "allow", "capability": "filesystem.read"},
            {"id": "x", "effect": "maybe", "capability": "filesystem.read"},
            {"id": "x", "effect": "allow", "capability": "Filesystem Read"},
        ):
            with self.assertRaises(PolicyError, msg=str(kwargs)):
                Rule(**kwargs)

    def test_ids_duplicados_rechazados(self):
        with self.assertRaises(PolicyError):
            PolicyEngine(rules=(
                Rule("same", "allow", "filesystem.read"),
                Rule("same", "deny", "filesystem.write"),
            ))

    def test_from_dicts(self):
        engine = PolicyEngine.from_dicts([
            {"id": "r1", "effect": "allow", "capability": "process.exec", "resource": "/usr/bin/*"},
        ])
        self.assertTrue(engine.explain("process.exec", "/usr/bin/ls").allowed)
        self.assertEqual(engine.explain("process.exec", "/usr/sbin/reboot").effect, "deny")


class ServerManifestTest(unittest.TestCase):
    def test_manifiesto_del_repo_es_valido(self):
        data = json.loads(SERVER_MANIFEST.read_text(encoding="utf-8"))
        validate_manifest(data)  # no lanza
        steps = plan(data)
        self.assertGreater(len(steps), 3)
        self.assertEqual(steps[0].id, "firewall.default-deny")
        self.assertIn("services.enable-ssh.service", [s.id for s in steps])

    def test_plan_es_determinista(self):
        data = base_manifest()
        self.assertEqual([s.id for s in plan(data)], [s.id for s in plan(data)])

    def test_firewall_abierto_rechazado(self):
        data = base_manifest(firewall={"default": "accept", "allow": []})
        with self.assertRaises(ProfileError) as ctx:
            validate_manifest(data)
        self.assertIn("deny", str(ctx.exception))

    def test_root_por_ssh_rechazado(self):
        data = base_manifest(ssh={"permit_root_login": True, "password_auth": False})
        with self.assertRaises(ProfileError):
            validate_manifest(data)

    def test_password_ssh_rechazado(self):
        data = base_manifest(ssh={"permit_root_login": False, "password_auth": True})
        with self.assertRaises(ProfileError):
            validate_manifest(data)

    def test_updates_apagadas_rechazado(self):
        data = base_manifest(updates={"security_auto": False})
        with self.assertRaises(ProfileError):
            validate_manifest(data)

    def test_clave_desconocida_es_error(self):
        # Un typo silencioso ('permit_root_logins') dejaría la política abierta.
        data = base_manifest(ssh={
            "permit_root_login": False, "password_auth": False, "permit_root_logins": True,
        })
        with self.assertRaises(ProfileError) as ctx:
            validate_manifest(data)
        self.assertIn("desconocidas", str(ctx.exception))

    def test_servicio_duplicado_rechazado(self):
        with self.assertRaises(ProfileError):
            validate_manifest(base_manifest(services=["ssh.service", "ssh.service"]))

    def test_unidad_sin_sufijo_rechazada(self):
        with self.assertRaises(ProfileError):
            validate_manifest(base_manifest(services=["ssh"]))

    def test_puerto_fuera_de_rango_rechazado(self):
        with self.assertRaises(ProfileError):
            validate_manifest(base_manifest(firewall={"default": "deny", "allow": ["70000/tcp"]}))

    def test_puerto_basura_rechazado(self):
        with self.assertRaises(ProfileError):
            validate_manifest(base_manifest(firewall={"default": "deny", "allow": ["ssh"]}))

    def test_schema_incorrecto_rechazado(self):
        with self.assertRaises(ProfileError):
            validate_manifest(base_manifest(schema=99))

    def test_packages_vacio_rechazado(self):
        with self.assertRaises(ProfileError):
            validate_manifest(base_manifest(packages=[]))

    def test_manifest_inexistente_da_error_claro(self):
        from orion_server import load_manifest

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                load_manifest(Path(tmp) / "no-existe.json")


if __name__ == "__main__":
    unittest.main()
