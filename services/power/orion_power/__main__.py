"""CLI `orion-power`: muestra el estado leído de sysfs y la decisión tomada.

    python -m orion_power state
    python -m orion_power decide
    python -m orion_power decide --root /ruta/a/sysfs/falso --json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import policy as policy_mod
from . import state as state_mod


def cmd_state(args) -> int:
    st = state_mod.read_state(args.root)
    if args.json:
        print(json.dumps(st.as_dict(), indent=2, sort_keys=True))
    else:
        print(f"batería={st.battery_name or 'ninguna'} presente={st.battery_present}")
        print(f"porcentaje={st.percent} cargando={st.charging} ac={st.on_ac}")
    return 0


def cmd_decide(args) -> int:
    st = state_mod.read_state(args.root)
    policy = policy_mod.PowerPolicy(
        notify_below=args.notify_below,
        critical_below=args.critical_below,
        suspend_below=args.suspend_below,
        performance_above=args.performance_above,
    )
    decision = policy_mod.decide(st, policy)
    if args.json:
        print(json.dumps(
            {"profile": decision.profile, "action": decision.action, "reason": decision.reason},
            indent=2, sort_keys=True,
        ))
    else:
        print(f"perfil={decision.profile} accion={decision.action}")
        print(f"motivo={decision.reason}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="orion-power")
    parser.add_argument("--root", default=str(state_mod.DEFAULT_ROOT),
                        help="raíz de power_supply (para pruebas)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("state", help="estado energético actual")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_state)

    p = sub.add_parser("decide", help="perfil y acción aplicables")
    p.add_argument("--json", action="store_true")
    p.add_argument("--notify-below", type=int, default=20)
    p.add_argument("--critical-below", type=int, default=10)
    p.add_argument("--suspend-below", type=int, default=3)
    p.add_argument("--performance-above", type=int, default=50)
    p.set_defaults(func=cmd_decide)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except policy_mod.PolicyError as exc:
        print(f"orion-power: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
