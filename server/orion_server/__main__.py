"""CLI `orion-server`: valida el manifiesto del perfil y muestra el plan.

    python -m orion_server validate
    python -m orion_server plan --manifest server/orion_server/manifests/server.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .profile import ProfileError, load_manifest, plan

DEFAULT_MANIFEST = Path(__file__).resolve().parent / "manifests" / "server.json"


def cmd_validate(args) -> int:
    data = load_manifest(args.manifest)
    print(f"OK perfil {data['name']} v{data['version']} válido")
    return 0


def cmd_plan(args) -> int:
    data = load_manifest(args.manifest)
    steps = plan(data)
    if args.json:
        print(json.dumps([{"id": s.id, "description": s.description} for s in steps],
                         indent=2, ensure_ascii=False))
    else:
        for step in steps:
            print(f"{step.id}: {step.description}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="orion-server")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("validate", help="valida el manifiesto")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("plan", help="lista los pasos de aplicación")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_plan)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ProfileError as exc:
        print(f"orion-server: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
