"""Contratos de H3 (canal de updates firmado) y H4 (firma de artefactos).

Corren con `python -m unittest` y sin dependencias externas: la criptografia es
stdlib puro. La prueba de cierre de H3 es explicita: `orion-hello` pasa de 1.0 a
1.1 desde un repositorio propio y una firma ajena se rechaza.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
UPDATES_DIR = REPO_ROOT / "services" / "updates"
if str(UPDATES_DIR) not in sys.path:
    sys.path.insert(0, str(UPDATES_DIR))

from orion_update import channel, ed25519  # noqa: E402

SIGN_TOOL = REPO_ROOT / "tools" / "release" / "sign-artifacts.py"

SEED_A = "11" * 32
SEED_B = "22" * 32
PUB_A = ed25519.publickey(bytes.fromhex(SEED_A)).hex()
PUB_B = ed25519.publickey(bytes.fromhex(SEED_B)).hex()

# RFC 8032, seccion 7.1, caso 1 (mensaje vacio).
RFC_SEED = "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
RFC_PUB = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
RFC_SIG = (
    "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc"
    "61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
)


def load_sign_tool():
    spec = importlib.util.spec_from_file_location("sign_artifacts", str(SIGN_TOOL))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"no se pudo cargar {SIGN_TOOL}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class Ed25519Test(unittest.TestCase):
    def test_rfc8032_vector_1(self):
        seed = bytes.fromhex(RFC_SEED)
        self.assertEqual(ed25519.publickey(seed).hex(), RFC_PUB)
        signature = ed25519.sign(b"", seed, bytes.fromhex(RFC_PUB))
        self.assertEqual(signature.hex(), RFC_SIG)
        self.assertTrue(ed25519.verify(signature, b"", bytes.fromhex(RFC_PUB)))

    def test_mensaje_alterado_no_verifica(self):
        seed = bytes.fromhex(SEED_A)
        public = ed25519.publickey(seed)
        signature = ed25519.sign(b"v1.1", seed, public)
        self.assertFalse(ed25519.verify(signature, b"v1.2", public))
        self.assertFalse(ed25519.verify(signature[:-1] + b"\x00", b"v1.1", public))


class UpdateChannelTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.pkg = self.repo / "orion-hello" / "orion-hello"
        self.pkg.parent.mkdir(parents=True)
        self.pkg.write_text("#!/bin/sh\necho orion-hello 1.1\n", encoding="utf-8")
        self.out = self.root / "signed"
        self.client = self.root / "client"

    def tearDown(self):
        self._tmp.cleanup()

    def _signed_manifest(self, *, to_version="1.1", seed=SEED_A, from_version="1.0"):
        manifest = channel.build_manifest(
            self.repo,
            {"orion-hello": {"version": to_version, "file": "orion-hello/orion-hello"}},
            from_version=from_version,
            to_version=to_version,
        )
        manifest_path, sig_path = channel.persist_manifest(self.out, manifest, seed)
        return (
            channel.load_manifest(manifest_path),
            sig_path.read_text(encoding="ascii"),
        )

    def _install_client(self, version):
        self.client.mkdir(parents=True, exist_ok=True)
        state = {"version": version, "packages": {}}
        (self.client / "state.json").write_text(json.dumps(state), encoding="utf-8")

    def test_orion_hello_pasa_de_1_0_a_1_1(self):
        self._install_client("1.0")
        manifest, signature = self._signed_manifest()

        state = channel.apply_update(
            self.client, self.repo, manifest, signature, [PUB_A]
        )

        self.assertEqual(state["version"], "1.1")
        installed = self.client / "packages" / "orion-hello" / "orion-hello"
        self.assertTrue(installed.is_file())
        self.assertIn("orion-hello 1.1", installed.read_text(encoding="utf-8"))
        self.assertEqual(
            state["packages"]["orion-hello"]["sha256"],
            channel.sha256_file(installed),
        )

    def test_firma_ajena_se_rechaza(self):
        self._install_client("1.0")
        manifest, signature = self._signed_manifest(seed=SEED_B)  # firmado por B

        with self.assertRaises(channel.UntrustedSigner):
            channel.apply_update(self.client, self.repo, manifest, signature, [PUB_A])
        # No se toco el cliente.
        self.assertEqual(channel.read_state(self.client)["version"], "1.0")

    def test_paquete_alterado_tras_firmar_se_rechaza(self):
        self._install_client("1.0")
        manifest, signature = self._signed_manifest()
        self.pkg.write_text("#!/bin/sh\necho MALICIOSO\n", encoding="utf-8")

        with self.assertRaises(channel.HashMismatch):
            channel.apply_update(self.client, self.repo, manifest, signature, [PUB_A])

    def test_firma_corrupta_se_rechaza(self):
        self._install_client("1.0")
        manifest, _signature = self._signed_manifest()
        corrupted = "00" * 64  # hex valido, firma invalida

        with self.assertRaises(channel.BadSignature):
            channel.apply_update(self.client, self.repo, manifest, corrupted, [PUB_A])

    def test_no_permite_degradar_salvo_bandera(self):
        self._install_client("1.2")
        manifest, signature = self._signed_manifest(to_version="1.1", from_version="1.2")

        with self.assertRaises(channel.DowngradeRefused):
            channel.apply_update(self.client, self.repo, manifest, signature, [PUB_A])

        state = channel.apply_update(
            self.client,
            self.repo,
            manifest,
            signature,
            [PUB_A],
            allow_downgrade=True,
        )
        self.assertEqual(state["version"], "1.1")


class ArtifactSigningTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.iso = self.root / "orion-os.iso"
        self.iso.write_bytes(b"ORION-ISO-BYTES\x00" * 1024)
        self.tool = load_sign_tool()

    def tearDown(self):
        self._tmp.cleanup()

    def test_firma_y_verifica_artefacto(self):
        sig = self.tool.sign_artifact(self.iso, SEED_A)
        digest = self.tool.verify_artifact(self.iso, sig, [PUB_A])
        self.assertEqual(digest, self.tool.sha256_file(self.iso))

    def test_firma_ajena_se_rechaza(self):
        sig = self.tool.sign_artifact(self.iso, SEED_B)
        with self.assertRaises(self.tool.ArtifactError):
            self.tool.verify_artifact(self.iso, sig, [PUB_A])

    def test_artefacto_alterado_se_rechaza(self):
        sig = self.tool.sign_artifact(self.iso, SEED_A)
        self.iso.write_bytes(b"otro contenido")
        with self.assertRaises(self.tool.ArtifactError):
            self.tool.verify_artifact(self.iso, sig, [PUB_A])


if __name__ == "__main__":
    unittest.main()
