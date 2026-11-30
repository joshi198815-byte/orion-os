#!/usr/bin/env python3
"""Escribe texto y teclas en la VM del laboratorio (Fase 4 / Escenario C).

Uso:
    python3 tools/testing/lab-type.py "orion"            # texto
    python3 tools/testing/lab-type.py --key ret          # una tecla
    python3 tools/testing/lab-type.py --delay 0.08 "ls"  # texto con retardo

Cada caracter se envia como un send-key independiente con pausa: los getty de
consola descartan entrada cuando llega un lote completo en un mismo byte de
tiempo.
"""

from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from importlib.machinery import SourceFileLoader

QMP_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qemu-lab-qmp.py")
QMP = SourceFileLoader("orion_qmp", QMP_PATH).load_module().QMP

SPECIAL = {
    " ": "spc", "-": "minus", "_": "shift-minus", ".": "dot", "/": "slash",
    "'": "apostrophe", "=": "equal", ":": "shift-semicolon", ";": "semicolon",
    "@": "shift-2", "|": "shift-backslash", ">": "shift-dot", "<": "shift-comma",
    ",": "comma", "*": "shift-8", "$": "shift-4", "(": "shift-9", ")": "shift-0",
    "#": "shift-3", "!": "shift-1", "%": "shift-5", "&": "shift-7", '"': "shift-apostrophe",
}


def key_for(ch: str) -> str | None:
    if ch.isalnum():
        return ch.lower()
    return SPECIAL.get(ch)


def send(qmp, name: str) -> None:
    qmp.cmd("send-key", keys=[{"type": "qcode", "data": name}], **{"hold-time": 40})


def main() -> int:
    args = sys.argv[1:]
    delay = 0.06
    sock = "/var/tmp/orion-lab/runtime/qmp.sock"
    keys: list[str] = []
    if "--key" in args:
        i = args.index("--key")
        keys = args[i + 1:]
        args = args[:i]
    if "--delay" in args:
        i = args.index("--delay")
        delay = float(args[i + 1])
        args = args[:i] + args[i + 2:]
    if "--sock" in args:
        i = args.index("--sock")
        sock = args[i + 1]
        args = args[:i] + args[i + 2:]

    qmp = QMP(sock)
    try:
        if keys:
            for k in keys:
                send(qmp, k)
                time.sleep(delay)
            print(f"teclas enviadas: {keys}")
        else:
            text = " ".join(args)
            for ch in text:
                k = key_for(ch)
                if k is None:
                    print(f"AVISO: caracter sin mapping: {ch!r}")
                    continue
                send(qmp, k)
                time.sleep(delay)
            print(f"texto enviado: {text!r} ({len(text)} chars, delay {delay}s)")
    finally:
        qmp.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
