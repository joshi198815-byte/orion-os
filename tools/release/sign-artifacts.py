"""Firma y verificacion de artefactos de release (hito H4).

Firma la ISO / imagenes / paquetes con Ed25519 y deja un `.sig` al lado. Es la
misma primitiva que usa el canal de updates (`services/updates/orion_update`),
para que una sola clave de confianza cubra updates y artefactos.

Uso:
    python tools/release/sign-artifacts.py keygen
    python tools/release/sign-artifacts.py sign   build/out/orion-os-0.1.0-amd64.iso --seed HEX
    python tools/release/sign-artifacts.py verify build/out/orion-os-0.1.0-amd64.iso \
        --sig build/out/orion-os-0.1.0-amd64.iso.sig --trusted KEY1[,KEY2]
"""

from __future__ import annotations

import argparse
import hashlib
import secrets
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "services" / "updates"))

from orion_update import ed25519  # noqa: E402  (import tras ajustar sys.path)


class ArtifactError(Exception):
    """Firma ausente, corrupta o de un firmante no confiable."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sign_artifact(path: Path | str, seed_hex: str, out: Path | str | None = None) -> Path:
    """Firma el artefacto y escribe `<path>.sig` (hex). Devuelve la ruta del .sig."""
    artifact = Path(path)
    if not artifact.is_file():
        raise ArtifactError(f"no existe el artefacto {artifact}")
    try:
        seed = bytes.fromhex(seed_hex.strip())
    except ValueError as exc:
        raise ArtifactError("seed debe ser hex de 32 bytes") from exc
    if len(seed) != 32:
        raise ArtifactError("seed debe ser hex de 32 bytes")
    public = ed25519.publickey(seed)
    signature = ed25519.sign(artifact.read_bytes(), seed, public)
    sig_path = Path(out) if out else artifact.with_name(artifact.name + ".sig")
    sig_path.write_text(signature.hex() + "\n", encoding="ascii")
    return sig_path


def verify_artifact(
    path: Path | str, sig_path: Path | str, trusted_keys
) -> str:
    """Verifica firma + confianza. Devuelve `sha256` del artefacto si es valido.

    Lanza `ArtifactError` si el firmante no es confiable o la firma no valida.
    """
    artifact = Path(path)
    if not artifact.is_file():
        raise ArtifactError(f"no existe el artefacto {artifact}")
    sig_file = Path(sig_path)
    if not sig_file.is_file():
        raise ArtifactError(f"no existe la firma {sig_file}")
    if isinstance(trusted_keys, str):
        trusted_keys = trusted_keys.split(",")
    trusted = {k.strip().lower() for k in trusted_keys if k.strip()}
    if not trusted:
        raise ArtifactError("no hay claves de confianza")

    # El .sig es la firma; el firmante se deduce probando las claves de confianza.
    try:
        signature = bytes.fromhex(sig_file.read_text(encoding="ascii").strip())
    except ValueError as exc:
        raise ArtifactError("la firma no es hex valido") from exc
    if len(signature) != 64:
        raise ArtifactError(f"firma con longitud invalida: {len(signature)} bytes")

    data = artifact.read_bytes()
    for key in trusted:
        if len(key) != 64:
            continue
        try:
            public = bytes.fromhex(key)
        except ValueError:
            continue
        if ed25519.verify(signature, data, public):
            return sha256_file(artifact)
    raise ArtifactError("firma invalida: ningun firmante de confianza la valida")


def _cmd_keygen(_args) -> int:
    seed = secrets.token_bytes(32)
    print(f"seed   {seed.hex()}")
    print(f"public {ed25519.publickey(seed).hex()}")
    return 0


def _cmd_sign(args) -> int:
    for path in args.artifacts:
        sig_path = sign_artifact(path, args.seed, args.out if len(args.artifacts) == 1 else None)
        print(f"signed {path} -> {sig_path}")
    return 0


def _cmd_verify(args) -> int:
    digest = verify_artifact(args.artifact, args.sig, args.trusted.split(","))
    print(f"OK sha256={digest}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sign-artifacts")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("keygen")
    p.set_defaults(func=_cmd_keygen)

    p = sub.add_parser("sign")
    p.add_argument("artifacts", nargs="+")
    p.add_argument("--seed", required=True)
    p.add_argument("--out")
    p.set_defaults(func=_cmd_sign)

    p = sub.add_parser("verify")
    p.add_argument("artifact")
    p.add_argument("--sig", required=True)
    p.add_argument("--trusted", required=True, help="claves publicas separadas por coma")
    p.set_defaults(func=_cmd_verify)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ArtifactError as exc:
        print(f"sign-artifacts: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
