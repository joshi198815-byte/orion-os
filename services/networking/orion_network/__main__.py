"""CLI `orion-network`: valida un perfil y escupe el keyfile de NetworkManager.

    python -m orion_network render --name oficina --iface eth0 --mode static \
        --address 192.168.1.50/24 --gateway 192.168.1.1 --dns 1.1.1.1
    python -m orion_network validate --name lan --iface eth0
"""

from __future__ import annotations

import argparse
import sys

from .profiles import (
    NetworkProfile,
    ProfileError,
    render_keyfile,
    validate,
)


def _profile_from_args(args) -> NetworkProfile:
    return NetworkProfile(
        name=args.name,
        interface=args.iface,
        mode=args.mode,
        address=args.address,
        gateway=args.gateway,
        dns=tuple(args.dns or ()),
        mtu=args.mtu,
    )


def cmd_validate(args) -> int:
    validate(_profile_from_args(args))
    print(f"OK perfil {args.name} ({args.mode}) válido para {args.iface}")
    return 0


def cmd_render(args) -> int:
    text = render_keyfile(_profile_from_args(args))
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        print(f"escrito {args.out}")
    else:
        sys.stdout.write(text)
    return 0


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--name", required=True)
    parser.add_argument("--iface", required=True)
    parser.add_argument("--mode", default="dhcp", choices=("dhcp", "static"))
    parser.add_argument("--address")
    parser.add_argument("--gateway")
    parser.add_argument("--dns", action="append")
    parser.add_argument("--mtu", type=int)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="orion-network")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("validate", help="valida un perfil")
    _common(p)
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("render", help="emite el .nmconnection")
    _common(p)
    p.add_argument("--out", help="ruta de salida (por defecto stdout)")
    p.set_defaults(func=cmd_render)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ProfileError as exc:
        print(f"orion-network: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
