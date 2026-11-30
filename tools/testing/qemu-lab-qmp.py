#!/usr/bin/env python3
"""Cliente QMP mínimo para el laboratorio de arranque gráfico (Fase 4 — Escenario C).

Uso:
    python3 tools/testing/qemu-lab-qmp.py --sock SOCK status
    python3 tools/testing/qemu-lab-qmp.py --sock SOCK screendump /ruta/shot.png
    python3 tools/testing/qemu-lab-qmp.py --sock SOCK key ret
"""

from __future__ import annotations

import argparse
import json
import socket


class QMP:
    def __init__(self, path: str) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(path)
        self.stream = self.sock.makefile("rwb")
        self._read()  # greeting
        self.cmd("qmp_capabilities")

    def _read(self) -> dict:
        while True:
            line = self.stream.readline()
            if not line:
                raise RuntimeError("QMP cerrado")
            msg = json.loads(line)
            if "event" in msg:
                continue
            return msg

    def cmd(self, name: str, **args) -> dict:
        payload: dict = {"execute": name}
        if args:
            payload["arguments"] = args
        self.stream.write((json.dumps(payload) + "\n").encode())
        self.stream.flush()
        return self._read()

    def close(self) -> None:
        try:
            self.stream.close()
            self.sock.close()
        except OSError:
            pass


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sock", default="/var/tmp/orion-lab/runtime/qmp.sock")
    ap.add_argument("op", choices=["status", "screendump", "key", "powerdown"])
    ap.add_argument("args", nargs="*")
    ns = ap.parse_args()

    qmp = QMP(ns.sock)
    try:
        if ns.op == "status":
            print(json.dumps(qmp.cmd("query-status")))
        elif ns.op == "powerdown":
            print(json.dumps(qmp.cmd("system_powerdown")))
        elif ns.op == "screendump":
            print(json.dumps(qmp.cmd("screendump", filename=ns.args[0], format="png")))
        else:
            keys = [{"type": "qcode", "data": k} for k in ns.args]
            print(json.dumps(qmp.cmd("send-key", keys=keys, **{"hold-time": 100})))
    finally:
        qmp.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
