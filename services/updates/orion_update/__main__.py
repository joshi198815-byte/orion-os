"""CLI `orion-update` — firma, verifica y aplica actualizaciones de ORION OS.

Uso:
    python -m orion_update keygen
    python -m orion_update sign  --repo DIR --from 1.0 --to 1.1 \
        --package orion-hello=1.1:orion-hello/orion-hello --seed HEX --out DIR
    python -m orion_update verify --manifest DIR/manifest.json --sig DIR/manifest.sig \
        --trusted KEY1[,KEY2...]
    python -m orion_update apply  --client DIR --repo DIR --manifest DIR/manifest.json \
        --sig DIR/manifest.sig --trusted KEY1
    python -m orion_update status --client DIR
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
from pathlib import Path

from . import channel


def _parse_packages(values) -> dict:
    packages = {}
    for raw in values or []:
        # "nombre=version:ruta/relativa"
        if "=" not in raw or ":" not in raw:
            raise SystemExit(f"--package invalido {raw!r}; formato nombre=version:ruta")
        name, rest = raw.split("=", 1)
        version, file_path = rest.split(":", 1)
        packages[name.strip()] = {"version": version.strip(), "file": file_path.strip()}
    if not packages:
        raise SystemExit("se requiere al menos un --package")
    return packages


def cmd_keygen(_args) -> int:
    seed = secrets.token_bytes(32)
    from . import ed25519

    print(f"seed   {seed.hex()}")
    print(f"public {ed25519.publickey(seed).hex()}")
    return 0


def cmd_sign(args) -> int:
    manifest = channel.build_manifest(
        args.repo,
        _parse_packages(args.package),
        from_version=args.from_version,
        to_version=args.to_version,
        channel=args.channel,
    )
    manifest_path, sig_path = channel.persist_manifest(args.out, manifest, args.seed)
    print(f"manifest {manifest_path}")
    print(f"sig      {sig_path}")
    print(f"signer   {manifest['signer']}")
    return 0


def cmd_verify(args) -> int:
    manifest = channel.load_manifest(args.manifest)
    signature = Path(args.sig).read_text(encoding="ascii")
    signer = channel.verify_manifest(manifest, signature, args.trusted.split(","))
    print(f"OK firmante confiable {signer}")
    return 0


def cmd_apply(args) -> int:
    manifest = channel.load_manifest(args.manifest)
    signature = Path(args.sig).read_text(encoding="ascii")
    state = channel.apply_update(
        args.client,
        args.repo,
        manifest,
        signature,
        args.trusted.split(","),
        allow_downgrade=args.allow_downgrade,
    )
    print(json.dumps(state, indent=2, sort_keys=True))
    return 0


def cmd_status(args) -> int:
    print(json.dumps(channel.read_state(args.client), indent=2, sort_keys=True))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="orion-update")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("keygen", help="genera seed + clave publica")
    p.set_defaults(func=cmd_keygen)

    p = sub.add_parser("sign", help="firma un manifiesto a partir del repositorio")
    p.add_argument("--repo", required=True)
    p.add_argument("--from", dest="from_version", required=True)
    p.add_argument("--to", dest="to_version", required=True)
    p.add_argument("--channel", default="stable")
    p.add_argument("--package", action="append", help="nombre=version:ruta (repetible)")
    p.add_argument("--seed", required=True, help="seed secreta en hex (32 bytes)")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_sign)

    p = sub.add_parser("verify", help="verifica firma y confianza")
    p.add_argument("--manifest", required=True)
    p.add_argument("--sig", required=True)
    p.add_argument("--trusted", required=True, help="claves publicas separadas por coma")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("apply", help="aplica el manifiesto al cliente")
    p.add_argument("--client", required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--manifest", required=True)
    p.add_argument("--sig", required=True)
    p.add_argument("--trusted", required=True)
    p.add_argument("--allow-downgrade", action="store_true")
    p.set_defaults(func=cmd_apply)

    p = sub.add_parser("status", help="estado instalado del cliente")
    p.add_argument("--client", required=True)
    p.set_defaults(func=cmd_status)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except channel.UpdateError as exc:
        print(f"orion-update: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
