"""CLI `orion-ai-policy`: explica y verifica capacidades contra una política.

    python -m orion_ai explain --capability filesystem.read --resource /home/orion/x
    python -m orion_ai check --capability process.exec --rules policy.json
    python -m orion_ai audit --rules policy.json --capability network.egress

Códigos de salida: 0 = permitido, 3 = requiere aprobación, 4 = denegado,
2 = política o capacidad mal formada.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .policy import ApprovalRequired, PermissionDenied, PolicyEngine, PolicyError

EXIT_ALLOWED, EXIT_POLICY, EXIT_ASK, EXIT_DENY = 0, 2, 3, 4


def load_engine(path: str | None) -> PolicyEngine:
    if not path:
        return PolicyEngine()
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        return PolicyEngine.from_dicts(
            data.get("rules", []), default_effect=data.get("default_effect", "deny")
        )
    return PolicyEngine.from_dicts(data)


def _print_decision(decision) -> None:
    print(json.dumps(decision.as_dict(), indent=2, sort_keys=True, ensure_ascii=False))


def cmd_explain(args) -> int:
    engine = load_engine(args.rules)
    _print_decision(engine.explain(args.capability, args.resource))
    return EXIT_ALLOWED


def cmd_check(args) -> int:
    engine = load_engine(args.rules)
    try:
        engine.check(args.capability, args.resource, approved=args.approved)
    except PermissionDenied as exc:
        print(str(exc), file=sys.stderr)
        _print_decision(exc.decision)
        return EXIT_DENY
    except ApprovalRequired as exc:
        print(str(exc), file=sys.stderr)
        _print_decision(exc.decision)
        return EXIT_ASK
    print(f"OK permitido: {args.capability}")
    return EXIT_ALLOWED


def cmd_audit(args) -> int:
    engine = load_engine(args.rules)
    if args.capability:
        engine.explain(args.capability, args.resource)
    print(json.dumps([d.as_dict() for d in engine.audit], indent=2, ensure_ascii=False))
    return EXIT_ALLOWED


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="orion-ai-policy")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, func, help_text in (
        ("explain", cmd_explain, "decide sin lanzar excepción"),
        ("check", cmd_check, "exige allow (o aprobación para ask)"),
        ("audit", cmd_audit, "muestra las decisiones registradas"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--capability")
        p.add_argument("--resource")
        p.add_argument("--rules", help="JSON con reglas (o {\"rules\": [...]})")
        if name == "check":
            p.add_argument("--approved", action="store_true",
                           help="confirmación humana para reglas 'ask'")
        p.set_defaults(func=func)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except PolicyError as exc:
        print(f"orion-ai-policy: {exc}", file=sys.stderr)
        return EXIT_POLICY


if __name__ == "__main__":
    raise SystemExit(main())
